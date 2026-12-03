import argparse
import json
import math
import os
import random

import config as cfg
from akku import Akku, SZIGMA_T
from felugyelet import Felugyelet

MAPPA = "eredmenyek"
MINTA_ORA = 3600 * cfg.MINTAVETEL_HZ


def phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def meres_uzenet(seq, ts, t_ntc, u=3.8):
    return {"seg": 0, "seq": seq, "tick": seq, "ts": ts, "u_V": [u], "t_C": [t_ntc]}


def teves_riasztas(orak, seed):
    rnd = random.Random(seed)
    sorok = []
    for delta in (1.0, 0.5):
        t_valodi = cfg.T_MAX - delta
        p = 1 - phi((cfg.T_MAX + 0.05 - t_valodi) / SZIGMA_T)
        for n in range(1, 7):
            f = Felugyelet(n_hom=n)
            db = 0
            volt = False
            minta = int(orak * MINTA_ORA)
            for i in range(minta):
                t = round(t_valodi + rnd.gauss(0, SZIGMA_T), 1)
                f.meres(meres_uzenet(i, i * 0.1, t), i * 0.1)
                van = any("tulmelegedes" in k for k in f.aktiv)
                if van and not volt:
                    db += 1
                volt = van
            elmeleti = MINTA_ORA * (1 - p) * p ** n
            sorok.append({"delta_C": delta, "N": n, "p_minta": p, "mc_ora": orak, "mc_riasztas": db,
                          "mc_per_ora": db / orak, "elmeleti_per_ora": elmeleti,
                          "plusz_keses_ms": (n - 1) * 1000 / cfg.MINTAVETEL_HZ})
            print(f"delta={delta} N={n}: MC {db / orak:.4g}/h, elmeleti {elmeleti:.4g}/h")
    return sorok


def halozat(orak, seed):
    rnd = random.Random(seed)
    sorok = []
    for timeout in (300, 450, 500, 550):
        m = timeout // 100
        for p in (0.05, 0.1, 0.2, 0.3, 0.4):
            f = Felugyelet(meresvesztes_ms=timeout)
            db = 0
            volt = False
            ticks = int(orak * MINTA_ORA)
            kov_ell = rnd.uniform(0, 0.02)
            for i in range(ticks):
                t_kuld = i * 0.1 + rnd.gauss(0, 0.001)
                if rnd.random() >= p:
                    erk = t_kuld + abs(rnd.gauss(0.002, 0.0005))
                    while kov_ell < erk:
                        f.ellenoriz(kov_ell)
                        van = "seg0 meresvesztes" in f.aktiv
                        if van and not volt:
                            db += 1
                        volt = van
                        kov_ell += 0.02
                    f.meres(meres_uzenet(i + 1, t_kuld, 30.0), erk)
                    volt = "seg0 meresvesztes" in f.aktiv
            elmeleti = MINTA_ORA * (1 - p) * p ** m
            sorok.append({"timeout_ms": timeout, "veszteseg": p, "mc_ora": orak, "mc_per_ora": db / orak,
                          "elmeleti_per_ora": elmeleti})
            print(f"timeout={timeout} p={p}: MC {db / orak:.4g}/h, elmeleti {elmeleti:.4g}/h")
    return sorok


def r_becsles(futasok):
    sorok = []
    hibak = []
    for seed in range(1, futasok + 1):
        rnd = random.Random(seed)
        gyenge = (rnd.randrange(cfg.SZEGMENSEK), rnd.randrange(cfg.CELLA_PER_SZEGMENS))
        akku = Akku(seed=seed, gyenge=gyenge)
        f = Felugyelet()
        eszlelve = None
        for tick in range(1, 601):
            akku.lepes(0.1)
            ts = tick * 0.1
            f.pack({"tick": tick, "ts": ts, "t_sim": akku.t_sim, "i_A": akku.aram_meres(),
                    "u_V": akku.pack_fesz()}, ts)
            for s in range(cfg.SZEGMENSEK):
                u, t = akku.meres(s)
                f.meres({"seg": s, "seq": tick, "tick": tick, "ts": ts, "u_V": u, "t_C": t}, ts)
            if tick % 10 == 0:
                f.r_szamol()
                if eszlelve is None and f"seg{gyenge[0]} cella{gyenge[1]}" in f.gyanus:
                    eszlelve = ts
        hamis = [c for c in f.gyanus if c != f"seg{gyenge[0]} cella{gyenge[1]}"]
        for (s, c), r in f.r_becsles.items():
            if (s, c) != gyenge:
                hibak.append((r - akku.cellak[s][c].r) / akku.cellak[s][c].r)
        sorok.append({"seed": seed, "gyenge": f"seg{gyenge[0]} cella{gyenge[1]}", "eszlelve_s": eszlelve,
                      "teves_jelzes": len(hamis)})
        print(sorok[-1])
    n = len(hibak)
    atl = sum(hibak) / n
    sd = math.sqrt(sum((x - atl) ** 2 for x in hibak) / (n - 1))
    hibak.sort(key=abs)
    return {"futasok": sorok, "rel_hiba_atlag": atl, "rel_hiba_szoras": sd,
            "rel_hiba_abs_p99": abs(hibak[int(n * 0.99)]), "cellak": n,
            "eszlelt": sum(1 for s in sorok if s["eszlelve_s"] is not None),
            "teves_jelzes_ossz": sum(s["teves_jelzes"] for s in sorok)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="offline elemzesek a felugyeleti logikan")
    ap.add_argument("--orak", type=float, default=10)
    ap.add_argument("--futasok", type=int, default=20)
    args = ap.parse_args()
    os.makedirs(MAPPA, exist_ok=True)
    eredmeny = {
        "teves_riasztas": teves_riasztas(args.orak, 11),
        "halozat": halozat(args.orak, 12),
        "r_becsles": r_becsles(args.futasok),
    }
    with open(os.path.join(MAPPA, "elemzes.json"), "w", encoding="utf-8") as f:
        json.dump(eredmeny, f, indent=2, ensure_ascii=False)
