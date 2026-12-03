import argparse
import csv
import json
import os
import queue
import random
import statistics
import subprocess
import sys
import threading
import time

import paho.mqtt.client as mqtt

import config as cfg

PY = sys.executable
PORT = 18833
HIBATIPUSOK = ["tulmelegedes", "szakadas", "befagyas", "lefagyas", "kieses"]
KULCSSZO = {"tulmelegedes": "tulmelegedes", "szakadas": "merohiba", "befagyas": "befagyott",
            "lefagyas": "meresvesztes", "kieses": "offline"}
KOVETELMENY = {"tulmelegedes": cfg.KOV_HOM_MS, "szakadas": cfg.KOV_FESZ_MS,
               "befagyas": cfg.KOV_KIESES_MS, "lefagyas": cfg.KOV_KIESES_MS, "kieses": cfg.KOV_KIESES_MS}


class Lanc:
    def __init__(self, mappa, sim_args=(), feld_args=()):
        os.makedirs(mappa, exist_ok=True)
        self.mappa = mappa
        self.proc = []
        self.indit("broker", [PY, "broker.py", "--port", str(PORT)])
        time.sleep(2.0)
        self.indit("feldolgozo", [PY, "feldolgozo.py", "--port", str(PORT),
                                  "--naplo", os.path.join(mappa, "naplo"), *feld_args])
        time.sleep(1.0)
        self.indit("szimulator", [PY, "szimulator.py", "--port", str(PORT), *sim_args])

    def indit(self, nev, parancs):
        log = open(os.path.join(self.mappa, nev + ".log"), "w", encoding="utf-8")
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        self.proc.append(subprocess.Popen(parancs, stdout=log, stderr=subprocess.STDOUT, env=env))

    def leallit(self):
        for p in reversed(self.proc):
            p.terminate()
        for p in self.proc:
            p.wait(5)


class Gyujto:
    def __init__(self, topicok):
        self.q = queue.Queue()
        self.k = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"meres-{random.randint(0, 99999)}")
        self.topicok = topicok
        self.k.on_message = self.uzenet
        self.k.connect("127.0.0.1", PORT)
        self.k.subscribe([(t, 1) for t in topicok])
        self.k.loop_start()

    def uzenet(self, k, userdata, m):
        if any(mqtt.topic_matches_sub(t, m.topic) for t in self.topicok):
            self.q.put((time.time(), m.topic, m.payload))

    def kuld(self, topic, adat):
        self.k.publish(topic, json.dumps(adat), qos=1).wait_for_publish(2)

    def var(self, feltetel, timeout):
        hatar = time.time() + timeout
        while time.time() < hatar:
            try:
                erk, topic, payload = self.q.get(timeout=0.05)
            except queue.Empty:
                continue
            eredmeny = feltetel(erk, topic, payload)
            if eredmeny is not None:
                return eredmeny
        return None

    def urit(self):
        while not self.q.empty():
            self.q.get_nowait()

    def zar(self):
        self.k.disconnect()
        self.k.loop_stop()


def statisztika(x):
    x = sorted(x)
    n = len(x)
    if n == 0:
        return {"n": 0}
    atl = statistics.mean(x)
    sd = statistics.stdev(x) if n > 1 else 0.0
    return {"n": n, "atlag": atl, "szoras": sd, "ci95": 1.96 * sd / n ** 0.5,
            "min": x[0], "p50": x[n // 2], "p95": x[min(int(n * 0.95), n - 1)],
            "p99": x[min(int(n * 0.99), n - 1)], "p999": x[min(int(n * 0.999), n - 1)], "max": x[-1]}


def kesleltetes(args):
    mappa = os.path.join("eredmenyek", "kesleltetes")
    lanc = Lanc(mappa, sim_args=["--veszteseg", str(args.veszteseg)])
    g = None
    try:
        time.sleep(3)
        g = Gyujto(["fs/akku/seg/+/meres", cfg.TOPIC_DONTES, cfg.TOPIC_OSSZEGZES])
        minta = []
        dontesek = []
        utolso_o = None
        vege = time.time() + args.hossz
        print(f"kesleltetes meres {args.hossz} s ...")
        while time.time() < vege:
            try:
                erk, topic, payload = g.q.get(timeout=0.2)
            except queue.Empty:
                continue
            if topic == cfg.TOPIC_DONTES:
                dontesek.append(json.loads(payload))
            elif topic == cfg.TOPIC_OSSZEGZES:
                utolso_o = json.loads(payload)
            elif topic.endswith("/meres"):
                adat = json.loads(payload)
                minta.append((adat["seg"], adat["seq"], adat["ts"], erk))
    finally:
        if g:
            g.zar()
        lanc.leallit()

    with open(os.path.join(mappa, "minta.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["seg", "seq", "ts_kuldes", "ts_erkezes"])
        w.writerows(minta)
    kes = [(e - t) * 1000 for _, _, t, e in minta]
    jitter = []
    vesztes = 0
    for n in range(cfg.SZEGMENSEK):
        sor = sorted((s, e) for seg, s, _, e in minta if seg == n)
        for (s1, e1), (s2, e2) in zip(sor, sor[1:]):
            if s2 == s1 + 1:
                jitter.append((e2 - e1) * 1000 - 1000 / cfg.MINTAVETEL_HZ)
            else:
                vesztes += s2 - s1 - 1
    hibak = [d for d in dontesek if d["allapot"] == "HIBA"]
    osszeg = {
        "hossz_s": args.hossz, "uzenetek": len(minta), "veszteseg_beallitva": args.veszteseg,
        "keses_ms": statisztika(kes), "erkezesi_jitter_ms": statisztika(jitter),
        "elveszett_uzenet": vesztes, "teves_sdc_nyitas": len(hibak),
        "rendelkezesre_allas": utolso_o["rendelkezesre_allas"] if utolso_o else None,
        "csomagvesztes_feldolgozo": utolso_o["csomagvesztes"] if utolso_o else None,
    }
    with open(os.path.join(mappa, "osszegzes.json"), "w", encoding="utf-8") as f:
        json.dump(osszeg, f, indent=2, ensure_ascii=False)
    print(json.dumps(osszeg, indent=2, ensure_ascii=False))


def hibak(args):
    nev = "naiv" if args.naiv else "javitott"
    mappa = os.path.join("eredmenyek", "hibainjektalas_" + nev)
    lanc = Lanc(mappa, sim_args=["--seed", str(args.seed)], feld_args=["--naiv"] if args.naiv else [])
    rnd = random.Random(args.seed)
    eredmenyek = []
    g = None
    try:
        time.sleep(3)
        g = Gyujto([cfg.TOPIC_DONTES, cfg.TOPIC_SIM_ESEMENY])
        tipusok = args.tipus or HIBATIPUSOK
        for tipus in tipusok:
            for r in range(args.ismetles):
                g.kuld(cfg.TOPIC_SIM_PARANCS, {"hiba": "visszaallit"})
                time.sleep(1.2)
                g.urit()
                g.kuld(cfg.TOPIC_NYUGTA, {"ki": "meres"})
                ok = g.var(lambda e, t, p: True if t == cfg.TOPIC_DONTES and json.loads(p)["sdc_zart"] else None, 5)
                if not ok:
                    print("nem allt helyre, ujra")
                    time.sleep(2)
                    continue
                time.sleep(rnd.uniform(0.3, 1.3))
                seg = rnd.randrange(cfg.SZEGMENSEK)
                cella = rnd.randrange(cfg.CELLA_PER_SZEGMENS)
                g.urit()
                g.kuld(cfg.TOPIC_SIM_PARANCS, {"hiba": tipus, "seg": seg, "cella": cella, "p_W": 3000.0})

                allapot = {"t_hiba": None, "t_dontes": None, "okok": None}

                teves = []

                def figyel(erk, topic, payload):
                    adat = json.loads(payload)
                    if topic == cfg.TOPIC_SIM_ESEMENY and adat["hiba"] == tipus:
                        allapot["t_hiba"] = adat["ts"]
                    elif topic == cfg.TOPIC_DONTES and not adat["sdc_zart"] and allapot["t_dontes"] is None:
                        if any(o.startswith(f"seg{seg} ") for o in adat["okok"]):
                            allapot["t_dontes"] = adat["ts"]
                            allapot["okok"] = adat["okok"]
                        elif adat["okok"] and not teves:
                            teves.append("; ".join(adat["okok"]))
                    if allapot["t_hiba"] and allapot["t_dontes"]:
                        return True
                    return None

                g.var(figyel, 15 if tipus == "tulmelegedes" else 4)
                ido = None
                if allapot["t_hiba"] and allapot["t_dontes"]:
                    ido = (allapot["t_dontes"] - allapot["t_hiba"]) * 1000
                sor = {"tipus": tipus, "ismetles": r, "seg": seg, "cella": cella,
                       "eszlelesi_ido_ms": None if ido is None else round(ido, 1),
                       "helyes_ok": bool(allapot["okok"]) and any(KULCSSZO[tipus] in o for o in allapot["okok"]),
                       "ok": "; ".join(allapot["okok"] or []),
                       "teves_leallas": teves[0] if teves else ""}
                eredmenyek.append(sor)
                print(nev, tipus, r, sor["eszlelesi_ido_ms"], sor["ok"])
    finally:
        if g:
            g.zar()
        lanc.leallit()

    with open(os.path.join(mappa, "eredmenyek.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(eredmenyek[0].keys()))
        w.writeheader()
        w.writerows(eredmenyek)
    osszeg = {}
    for tipus in sorted({e["tipus"] for e in eredmenyek}):
        sorok = [e for e in eredmenyek if e["tipus"] == tipus]
        idok = [e["eszlelesi_ido_ms"] for e in sorok if e["eszlelesi_ido_ms"] is not None]
        kov = KOVETELMENY[tipus]
        osszeg[tipus] = {"ismetles": len(sorok), "eszlelve": len(idok),
                         "helyes_ok": sum(1 for e in sorok if e["helyes_ok"]),
                         "teves_leallas": sum(1 for e in sorok if e["teves_leallas"]),
                         "kovetelmeny_ms": kov, "teljesult": sum(1 for x in idok if x <= kov),
                         **{k: round(v, 1) if isinstance(v, float) else v for k, v in statisztika(idok).items()}}
    with open(os.path.join(mappa, "osszegzes.json"), "w", encoding="utf-8") as f:
        json.dump(osszeg, f, indent=2, ensure_ascii=False)
    print(json.dumps(osszeg, indent=2, ensure_ascii=False))


def korlatozas(args):
    eredmeny = []
    for korl in (True, False):
        for seed in range(1, args.seedek + 1):
            nev = f"{'korlatozassal' if korl else 'korlatozas_nelkul'}_{seed}"
            mappa = os.path.join("eredmenyek", "korlatozas", nev)
            lanc = Lanc(mappa,
                        sim_args=["--seed", str(seed), "--gyorsitas", "20", "--t-korny", "40", "--hutes", "0.3",
                                  "--hossz", str(1500 / 20 + 5)],
                        feld_args=[] if korl else ["--nincs-korlatozas"])
            sorok = []
            g = None
            try:
                time.sleep(2)
                g = Gyujto([cfg.TOPIC_PACK, cfg.TOPIC_DONTES, cfg.TOPIC_OSSZEGZES])
                dontes = {"allapot": "?", "p_limit_kW": 0, "sdc_zart": False}
                t_max = None
                hiba_t = None
                energia = 0.0
                elozo_t = None
                while True:
                    try:
                        _, topic, payload = g.q.get(timeout=3)
                    except queue.Empty:
                        break
                    adat = json.loads(payload)
                    if topic == cfg.TOPIC_DONTES:
                        dontes = adat
                        continue
                    if topic == cfg.TOPIC_OSSZEGZES:
                        t_max = adat["t_max"]
                        continue
                    if topic != cfg.TOPIC_PACK:
                        continue
                    t = adat["t_sim"]
                    if elozo_t is not None:
                        energia += adat["p_kW"] * (t - elozo_t) / 3600
                    elozo_t = t
                    if dontes["allapot"] == "HIBA" and hiba_t is None:
                        hiba_t = t
                    sorok.append([t, adat["p_kW"], dontes["p_limit_kW"], dontes["allapot"], t_max])
                    if t >= 1500:
                        break
            finally:
                if g:
                    g.zar()
                lanc.leallit()
            naplo = os.path.join(mappa, "naplo", "meres.csv")
            with open(os.path.join(mappa, "pack.csv"), "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["t_sim", "p_kW", "p_limit_kW", "allapot", "t_max"])
                w.writerows(sorok)
            sor = {"korlatozas": korl, "seed": seed, "sdc_nyitas_t_sim": hiba_t,
                   "teljesitette": hiba_t is None and elozo_t is not None and elozo_t >= 1490,
                   "energia_kWh": round(energia, 3), "naplo": naplo}
            eredmeny.append(sor)
            print(sor)
    with open(os.path.join("eredmenyek", "korlatozas", "osszegzes.json"), "w", encoding="utf-8") as f:
        json.dump(eredmeny, f, indent=2, ensure_ascii=False)


def csomagvesztes(args):
    m = int(cfg.MERESVESZTES_MS // (1000 / cfg.MINTAVETEL_HZ))
    eredmeny = []
    for p in args.szintek:
        mappa = os.path.join("eredmenyek", "csomagvesztes", f"p{round(p * 100):02d}")
        lanc = Lanc(mappa, sim_args=["--veszteseg", str(p), "--seed", str(args.seed)])
        g = None
        minta, leallasok, utolso_o = [], [], None
        try:
            time.sleep(3)
            g = Gyujto(["fs/akku/seg/+/meres", cfg.TOPIC_DONTES, cfg.TOPIC_OSSZEGZES])
            elozo = set()
            utolso_nyugta = 0.0
            vege = time.time() + args.hossz
            print(f"p = {p}, {args.hossz} s ...")
            while time.time() < vege:
                try:
                    erk, topic, payload = g.q.get(timeout=0.2)
                except queue.Empty:
                    continue
                adat = json.loads(payload)
                if topic == cfg.TOPIC_DONTES:
                    okok = {o for o in adat["okok"] if "meresvesztes" in o}
                    for o in sorted(okok - elozo):
                        leallasok.append((adat["ts"], o.split()[0]))
                    elozo = okok
                    if adat["allapot"] == "HIBA" and erk - utolso_nyugta > 0.3:
                        g.kuld(cfg.TOPIC_NYUGTA, {"ki": "meres"})
                        utolso_nyugta = erk
                elif topic == cfg.TOPIC_OSSZEGZES:
                    utolso_o = adat
                else:
                    minta.append((adat["seg"], adat["seq"]))
        finally:
            if g:
                g.zar()
            lanc.leallit()

        hosszu = 0
        kapott = 0
        elveszett = 0
        for n in range(cfg.SZEGMENSEK):
            sor = sorted(s for seg, s in minta if seg == n)
            kapott += len(sor)
            for s1, s2 in zip(sor, sor[1:]):
                elveszett += s2 - s1 - 1
                if s2 - s1 - 1 >= m:
                    hosszu += 1
        ora = args.hossz / 3600
        varhato = cfg.SZEGMENSEK * cfg.MINTAVETEL_HZ * 3600 * (1 - p) * p ** m * ora
        with open(os.path.join(mappa, "leallasok.csv"), "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["ts", "szegmens"])
            w.writerows(leallasok)
        sor = {"p": p, "hossz_s": args.hossz, "mert_vesztes": round(elveszett / max(kapott + elveszett, 1), 4),
               "leallas": len(leallasok), "leallas_per_ora": round(len(leallasok) / ora, 2),
               "legalabb_m_egymas_utan": hosszu, "elmeleti_leallas": round(varhato, 2),
               "elmeleti_per_ora": round(varhato / ora, 2),
               "rendelkezesre_allas": utolso_o["rendelkezesre_allas"] if utolso_o else None,
               "elmeleti_rendelkezesre_allas": round(1 - p ** 3, 4)}
        eredmeny.append(sor)
        print(sor)
    with open(os.path.join("eredmenyek", "csomagvesztes", "osszegzes.json"), "w", encoding="utf-8") as f:
        json.dump(eredmeny, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="meresek a teljes MQTT lancon")
    al = ap.add_subparsers(dest="mit", required=True)
    a = al.add_parser("kesleltetes")
    a.add_argument("--hossz", type=float, default=300)
    a.add_argument("--veszteseg", type=float, default=0.0)
    a = al.add_parser("hibak")
    a.add_argument("--ismetles", type=int, default=30)
    a.add_argument("--naiv", action="store_true")
    a.add_argument("--seed", type=int, default=7)
    a.add_argument("--tipus", nargs="*", choices=HIBATIPUSOK)
    a = al.add_parser("korlatozas")
    a.add_argument("--seedek", type=int, default=3)
    a = al.add_parser("csomagvesztes")
    a.add_argument("--szintek", type=float, nargs="+", default=[0.1, 0.2, 0.3])
    a.add_argument("--hossz", type=float, default=600)
    a.add_argument("--seed", type=int, default=3)
    args = ap.parse_args()
    {"kesleltetes": kesleltetes, "hibak": hibak, "korlatozas": korlatozas,
     "csomagvesztes": csomagvesztes}[args.mit](args)
