import argparse
import csv
import json
import os
import threading
import time

import paho.mqtt.client as mqtt

import config as cfg
from felugyelet import Felugyelet


def main():
    ap = argparse.ArgumentParser(description="AMS feldolgozo: feliratkozik, ertekel, dont")
    ap.add_argument("--host", default=cfg.BROKER_HOST)
    ap.add_argument("--port", type=int, default=cfg.BROKER_PORT)
    ap.add_argument("--naiv", action="store_true", help="kiindulasi (naiv) valtozat")
    ap.add_argument("--nincs-korlatozas", action="store_true")
    ap.add_argument("--naplo", default="naplo")
    args = ap.parse_args()

    os.makedirs(args.naplo, exist_ok=True)
    esemeny_f = open(os.path.join(args.naplo, "esemenyek.csv"), "a", newline="", encoding="utf-8")
    esemeny_w = csv.writer(esemeny_f)
    meres_f = open(os.path.join(args.naplo, "meres.csv"), "a", newline="", encoding="utf-8")
    meres_w = csv.writer(meres_f)
    if meres_f.tell() == 0:
        meres_w.writerow(["ts", "allapot", "p_limit_kW", "u_min", "u_max", "t_max", "i_A", "soc", "keses_p99_ms"])

    f = Felugyelet(naiv=args.naiv, korlatozas=not args.nincs_korlatozas)
    zar = threading.Lock()
    elozo = {"kulcs": None, "ts": 0.0}

    def kozzetesz(kliens, most):
        d = f.dontes(most)
        allapot = (d["allapot"], d["sdc_zart"], tuple(d["okok"]))
        kulcs = allapot + (round(d["p_limit_kW"]),)
        if kulcs == elozo["kulcs"] and most - elozo["ts"] < 1.0:
            return
        kliens.publish(cfg.TOPIC_DONTES, json.dumps(d), qos=1, retain=True)
        if elozo["kulcs"] is None or allapot != elozo["kulcs"][:3]:
            esemeny_w.writerow([f"{most:.3f}", d["allapot"], d["sdc_zart"], d["p_limit_kW"], "; ".join(d["okok"])])
            esemeny_f.flush()
            print(time.strftime("%H:%M:%S"), d["allapot"], "SDC zart" if d["sdc_zart"] else "SDC nyitva", d["okok"])
        elozo["kulcs"] = kulcs
        elozo["ts"] = most

    feliratkozas = [("fs/akku/seg/+/meres", 0), ("fs/akku/seg/+/allapot", 1),
                    (cfg.TOPIC_PACK, 0), (cfg.TOPIC_NYUGTA, 1)]

    def uzenet(kliens, userdata, msg):
        if not any(mqtt.topic_matches_sub(t, msg.topic) for t, _ in feliratkozas):
            return
        most = time.time()
        with zar:
            if msg.topic == cfg.TOPIC_PACK:
                f.pack(json.loads(msg.payload), most)
                return
            if msg.topic == cfg.TOPIC_NYUGTA:
                print("nyugta:", "elfogadva" if f.nyugta() else "elutasitva, meg van aktiv hiba")
            elif msg.topic.endswith("/allapot"):
                n = int(msg.topic.split("/")[3])
                f.seg_allapot(n, msg.payload == b"online", most)
            else:
                f.meres(json.loads(msg.payload), most)
            kozzetesz(kliens, most)

    k = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="ams-feldolgozo")
    k.on_message = uzenet
    k.connect(args.host, args.port)
    k.subscribe(feliratkozas)
    k.loop_start()
    print("feldolgozo fut" + (" (NAIV)" if args.naiv else ""))

    utolso_osszegzes = 0.0
    utolso_r = 0.0
    try:
        while True:
            time.sleep(0.02)
            most = time.time()
            with zar:
                f.ellenoriz(most)
                kozzetesz(k, most)
                if most - utolso_r > 1.0:
                    f.r_szamol()
                    utolso_r = most
                if most - utolso_osszegzes > 0.5:
                    o = f.osszegzes(most)
                    d = f.dontes(most)
                    k.publish(cfg.TOPIC_OSSZEGZES, json.dumps(o), qos=0)
                    if o["u_min"] is not None:
                        meres_w.writerow([f"{most:.3f}", d["allapot"], d["p_limit_kW"], o["u_min"], o["u_max"],
                                          o["t_max"], o["i_A"], o["soc"], o["keses_ms"]["p99"]])
                        meres_f.flush()
                    utolso_osszegzes = most
    except KeyboardInterrupt:
        pass
    finally:
        k.disconnect()
        k.loop_stop()
        esemeny_f.close()
        meres_f.close()


if __name__ == "__main__":
    main()
