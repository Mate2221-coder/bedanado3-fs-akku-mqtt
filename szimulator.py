import argparse
import json
import queue
import random
import socket
import threading
import time

import paho.mqtt.client as mqtt

import config as cfg
from akku import Akku


def uj_kliens(nev):
    return mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=nev)


class Szegmens:
    def __init__(self, n, host, port):
        self.n = n
        self.host = host
        self.port = port
        self.seq = 0
        self.allapot = "fut"
        self.kliens = None
        self.csatlakozik()

    def csatlakozik(self):
        k = uj_kliens(f"akku-seg-{self.n}")
        k.will_set(cfg.TOPIC_SEG_ALLAPOT.format(self.n), "offline", qos=1, retain=True)
        k.connect(self.host, self.port, keepalive=2)
        k.loop_start()
        k.publish(cfg.TOPIC_SEG_ALLAPOT.format(self.n), "online", qos=1, retain=True)
        self.kliens = k
        self.allapot = "fut"

    def kuld(self, adat, eldob=False):
        self.seq += 1
        if self.allapot != "fut" or eldob:
            return
        adat["seq"] = self.seq
        self.kliens.publish(cfg.TOPIC_MERES.format(self.n), json.dumps(adat), qos=0)

    def kieses(self):
        if self.allapot == "kiesett":
            return
        self.allapot = "kiesett"
        k = self.kliens
        sock = k.socket()
        threading.Thread(target=k.loop_stop, daemon=True).start()
        time.sleep(0.005)
        if sock:
            sock.shutdown(socket.SHUT_RDWR)
            sock.close()

    def helyreall(self):
        if self.allapot == "kiesett":
            self.csatlakozik()
        self.allapot = "fut"


def main():
    ap = argparse.ArgumentParser(description="FS akku szimulator, MQTT publikalo")
    ap.add_argument("--host", default=cfg.BROKER_HOST)
    ap.add_argument("--port", type=int, default=cfg.BROKER_PORT)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--gyorsitas", type=float, default=1.0)
    ap.add_argument("--t-korny", type=float, default=25.0)
    ap.add_argument("--hutes", type=float, default=0.7)
    ap.add_argument("--soc", type=float, default=0.95)
    ap.add_argument("--gyenge", help="gyenge cella, pl. 2:17")
    ap.add_argument("--veszteseg", type=float, default=0.0, help="csomagvesztes valoszinusege")
    ap.add_argument("--hossz", type=float, default=0.0, help="ennyi mp utan leall (0 = vegtelen)")
    args = ap.parse_args()

    gyenge = tuple(int(x) for x in args.gyenge.split(":")) if args.gyenge else None
    akku = Akku(seed=args.seed, t_korny=args.t_korny, hutes=args.hutes, soc=args.soc, gyenge=gyenge)
    rnd = random.Random(args.seed + 100)
    parancsok = queue.Queue()

    def uzenet(kliens, userdata, msg):
        if msg.topic not in (cfg.TOPIC_SIM_PARANCS, cfg.TOPIC_DONTES):
            return
        try:
            adat = json.loads(msg.payload)
        except ValueError:
            return
        if msg.topic == cfg.TOPIC_DONTES:
            akku.p_limit_kw = adat.get("p_limit_kW", cfg.P_MAX_KW)
            akku.hv = adat.get("sdc_zart", True)
        else:
            parancsok.put(adat)

    vez = uj_kliens("akku-sim")
    vez.on_message = uzenet
    vez.connect(args.host, args.port)
    vez.subscribe([(cfg.TOPIC_SIM_PARANCS, 1), (cfg.TOPIC_DONTES, 1)])
    vez.loop_start()

    szegmensek = [Szegmens(n, args.host, args.port) for n in range(cfg.SZEGMENSEK)]
    figyelt = None
    periodus = 1.0 / cfg.MINTAVETEL_HZ
    kov = time.perf_counter()
    start = time.time()
    tick = 0
    print(f"szimulator fut, {cfg.SZEGMENSEK} szegmens, {cfg.MINTAVETEL_HZ} Hz, gyorsitas {args.gyorsitas}x")

    def esemeny(hiba, ts, **tobbi):
        vez.publish(cfg.TOPIC_SIM_ESEMENY, json.dumps({"hiba": hiba, "ts": ts, **tobbi}), qos=1)

    try:
        while True:
            ts = time.time()
            while not parancsok.empty():
                p = parancsok.get()
                hiba = p.get("hiba")
                s = int(p.get("seg", 0))
                c = int(p.get("cella", 0))
                if hiba == "tulmelegedes":
                    cella = akku.cellak[s][2 * (c // 2)]
                    cella.p_hiba = p.get("p_W", 1500.0)
                    figyelt = (cella, cella.t, ts)
                elif hiba == "szakadas":
                    akku.szakadas[s] = c
                    esemeny(hiba, ts, seg=s, cella=c)
                elif hiba == "befagyas":
                    akku.befagyott[s] = True
                    esemeny(hiba, ts, seg=s)
                elif hiba == "kieses":
                    szegmensek[s].kieses()
                    esemeny(hiba, ts, seg=s)
                elif hiba == "lefagyas":
                    szegmensek[s].allapot = "lefagyott"
                    esemeny(hiba, ts, seg=s)
                elif hiba == "visszaallit":
                    akku.visszaallit()
                    figyelt = None
                    for sz in szegmensek:
                        sz.helyreall()
                    esemeny(hiba, ts)
                if hiba:
                    print("parancs:", p)

            akku.lepes(periodus * args.gyorsitas)
            tick += 1

            if figyelt:
                cella, t_elozo, ts_elozo = figyelt
                if cella.t >= cfg.T_MAX > t_elozo:
                    arany = (cfg.T_MAX - t_elozo) / (cella.t - t_elozo)
                    esemeny("tulmelegedes", ts_elozo + arany * (ts - ts_elozo))
                    figyelt = None
                else:
                    figyelt = (cella, cella.t, ts)

            u_pack = akku.pack_fesz()
            vez.publish(cfg.TOPIC_PACK, json.dumps({
                "tick": tick, "ts": ts, "t_sim": round(akku.t_sim, 2),
                "i_A": akku.aram_meres(), "u_V": round(u_pack, 2),
                "p_kW": round(u_pack * akku.i / 1000.0, 2), "hv": akku.hv,
            }), qos=0)

            for sz in szegmensek:
                u, t = akku.meres(sz.n)
                eldob = args.veszteseg > 0 and rnd.random() < args.veszteseg
                sz.kuld({"seg": sz.n, "tick": tick, "ts": ts, "u_V": u, "t_C": t}, eldob)

            if args.hossz and time.time() - start > args.hossz:
                break
            kov += periodus
            varj = kov - time.perf_counter()
            if varj > 0:
                time.sleep(varj)
            else:
                kov = time.perf_counter()
    except KeyboardInterrupt:
        pass
    finally:
        for sz in szegmensek:
            if sz.allapot != "kiesett":
                sz.kliens.publish(cfg.TOPIC_SEG_ALLAPOT.format(sz.n), "offline", qos=1, retain=True)
                sz.kliens.disconnect()
                sz.kliens.loop_stop()
        vez.disconnect()
        vez.loop_stop()


if __name__ == "__main__":
    main()
