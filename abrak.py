import csv
import json
import math
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

import config as cfg

E = "eredmenyek"
KI = os.path.join(E, "abrak")
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "figure.dpi": 150})


def ment(nev):
    plt.tight_layout()
    plt.savefig(os.path.join(KI, nev), dpi=200)
    plt.close()


def doboz(ax, x, y, w, h, szoveg, szin="#ffffff", vastag=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=szin, ec="black", lw=1.6 if vastag else 1.0))
    ax.text(x + w / 2, y + h / 2, szoveg, ha="center", va="center", fontsize=8.5)


def nyil(ax, x1, y1, x2, y2, szoveg="", stilus="-|>", szaggatott=False, dx=0, dy=0.12):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle=stilus, mutation_scale=12, lw=1.1,
                                 ls="--" if szaggatott else "-", color="black"))
    if szoveg:
        ax.text((x1 + x2) / 2 + dx, (y1 + y2) / 2 + dy, szoveg, ha="center", va="bottom", fontsize=7,
                family="DejaVu Sans Mono")


def architektura():
    fig, ax = plt.subplots(figsize=(10, 5.2))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 5.4)
    ax.axis("off")
    ax.add_patch(FancyBboxPatch((0.1, 2.35), 3.6, 2.9, boxstyle="round,pad=0.02", fc="none", ec="gray",
                                ls="--", lw=1))
    ax.text(0.2, 5.05, "szimulator.py: szimulált fizikai folyamat és mérőlánc", fontsize=7.5, color="dimgray")
    doboz(ax, 0.3, 3.9, 1.5, 0.9, "Fizikai folyamat\n140 cella, hőmodell\nmenetprofil", "#e8e8e8")
    doboz(ax, 2.05, 3.9, 1.5, 0.9, "Jelátalakítók\ncellafesz.-mérő ADC\nNTC, áramszenzor", "#d9d9d9")
    doboz(ax, 0.3, 2.55, 3.25, 0.9, "Publikálók: 5 szegmens-kliens (LWT) + pack-kliens\n10 Hz, JSON, QoS 0", "#f2f2f2")
    doboz(ax, 4.3, 2.55, 1.6, 0.9, "MQTT broker\n(amqtt, TCP 1883)", "#ffffff", vastag=True)
    doboz(ax, 6.6, 3.9, 3.1, 0.9, "Feldolgozó (feliratkozó)\nmegerősítés, elavulás, LWT,\nR-becslés, teljesítménykorlát", "#f2f2f2")
    doboz(ax, 6.6, 1.2, 3.1, 0.9, "Műszerfal (feliratkozó)\nFlask + böngésző", "#f2f2f2")
    doboz(ax, 6.6, 0.05, 3.1, 0.75, "Ember: akkufelelős / pilóta\nnyugtázás", "#e8e8e8")
    doboz(ax, 0.3, 0.6, 3.25, 1.0, "Beavatkozás (szimulált CCU)\nteljesítménykorlát, SDC nyitása\n→ áram 0 A", "#d9d9d9")
    nyil(ax, 1.8, 4.35, 2.05, 4.35)
    nyil(ax, 2.8, 3.9, 2.8, 3.45)
    nyil(ax, 3.55, 3.0, 4.3, 3.0)
    ax.text(3.92, 3.08, "fs/akku/seg/\nn/meres", fontsize=6.5, family="DejaVu Sans Mono", ha="center", va="bottom")
    nyil(ax, 5.9, 3.2, 6.6, 4.2, "meres, pack,\nallapot", dx=-0.25, dy=0.0)
    nyil(ax, 6.6, 4.0, 5.9, 3.05, "", )
    ax.text(6.35, 3.35, "dontes,\nosszegzes", fontsize=7, family="DejaVu Sans Mono", ha="left")
    nyil(ax, 5.9, 2.75, 6.6, 1.75, "osszegzes", dx=0.55, dy=-0.1)
    nyil(ax, 8.15, 1.2, 8.15, 0.8, stilus="<|-|>")
    nyil(ax, 4.6, 2.55, 3.55, 1.1)
    ax.text(4.25, 1.55, "fs/akku/dontes", fontsize=7, family="DejaVu Sans Mono", ha="left")
    nyil(ax, 1.9, 1.6, 1.9, 2.35, szaggatott=True)
    ax.text(2.0, 1.95, "áramkorlát, HV ki", fontsize=7, ha="left")
    nyil(ax, 6.6, 1.45, 5.6, 2.55, "nyugta", dx=0.2, dy=-0.3, szaggatott=True)
    ment("abra1_architektura.png")


def allapotgep():
    fig, ax = plt.subplots(figsize=(8, 3.2))
    ax.set_xlim(0, 8)
    ax.set_ylim(0, 3.2)
    ax.axis("off")
    doboz(ax, 0.2, 1.2, 1.5, 0.8, "VÁRAKOZÁS\nSDC nyitva", "#e8e8e8")
    doboz(ax, 2.6, 2.1, 1.5, 0.8, "OK\nSDC zárt, 80 kW", "#ffffff")
    doboz(ax, 2.6, 0.3, 1.5, 0.8, "KORLÁTOZÁS\nSDC zárt, <80 kW", "#f2f2f2")
    doboz(ax, 5.6, 1.2, 1.9, 0.8, "HIBA (reteszelt)\nSDC nyitva, 0 kW", "#cfcfcf", vastag=True)
    nyil(ax, 1.7, 1.75, 2.6, 2.4, "minden szegmens\nfriss", dx=-0.45, dy=0.05)
    nyil(ax, 3.2, 2.1, 3.2, 1.1, "T > 50 °C\nvagy U < 3,3 V", dx=-0.75, dy=-0.25)
    nyil(ax, 3.5, 1.1, 3.5, 2.1, stilus="-|>")
    nyil(ax, 4.1, 2.5, 5.6, 1.8, "kritikus hiba\n(megerősítve)", dx=0.1, dy=0.08)
    nyil(ax, 4.1, 0.7, 5.6, 1.4)
    nyil(ax, 5.6, 1.55, 4.1, 2.3, "", szaggatott=True)
    ax.text(4.55, 1.55, "nyugta, ha\nnincs aktív hiba", fontsize=7, family="DejaVu Sans Mono")
    ment("abra2_allapotgep.png")


def keses():
    sor = []
    with open(os.path.join(E, "kesleltetes", "minta.csv")) as f:
        for r in csv.DictReader(f):
            sor.append((float(r["ts_erkezes"]) - float(r["ts_kuldes"])) * 1000)
    sor.sort()
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 3.4))
    a1.hist(sor, bins=80, range=(0, max(10, sor[int(len(sor) * 0.999)])), color="gray", edgecolor="black", lw=0.3)
    a1.set_xlabel("végponttól végpontig tartó késés [ms]")
    a1.set_ylabel("üzenetek száma")
    n = len(sor)
    a2.plot(sor, [1 - i / n for i in range(n)], color="black")
    a2.set_yscale("log")
    a2.set_xlabel("késés [ms]")
    a2.set_ylabel("P(késés > x)")
    a2.grid(alpha=0.3, which="both")
    for p, ls in ((0.5, ":"), (0.99, "--"), (0.999, "-.")):
        x = sor[min(int(n * p), n - 1)]
        a2.axvline(x, color="gray", ls=ls, label=f"p{p * 100:g} = {x:.2f} ms")
    a2.legend(fontsize=7)
    ment("abra3_keses.png")


def eszleles():
    adat = {}
    for nev in ("javitott", "naiv"):
        ut = os.path.join(E, "hibainjektalas_" + nev, "eredmenyek.csv")
        if os.path.exists(ut):
            with open(ut, encoding="utf-8") as f:
                adat[nev] = list(csv.DictReader(f))
    tipusok = ["szakadas", "befagyas", "lefagyas", "kieses", "tulmelegedes"]
    cimke = {"szakadas": "mérővezeték-\nszakadás", "befagyas": "befagyott\nmérés", "lefagyas": "csendes\nleállás",
             "kieses": "kapcsolat-\nbontás", "tulmelegedes": "túl-\nmelegedés"}
    kov = {"tulmelegedes": cfg.KOV_HOM_MS, "szakadas": cfg.KOV_FESZ_MS, "befagyas": cfg.KOV_KIESES_MS,
           "lefagyas": cfg.KOV_KIESES_MS, "kieses": cfg.KOV_KIESES_MS}
    fig, ax = plt.subplots(figsize=(9, 3.8))
    for i, t in enumerate(tipusok):
        for j, (nev, jel, szin) in enumerate((("naiv", "x", "dimgray"), ("javitott", "o", "black"))):
            sorok = [r for r in adat.get(nev, []) if r["tipus"] == t]
            ertek = [float(r["eszlelesi_ido_ms"]) for r in sorok if r["eszlelesi_ido_ms"]]
            x0 = i + (j - 0.5) * 0.35
            ax.scatter([x0 + (k % 7 - 3) * 0.02 for k in range(len(ertek))], ertek, marker=jel, s=14,
                       color=szin, facecolors="none" if jel == "o" else None, lw=0.8,
                       label=("naiv" if nev == "naiv" else "javított") if i == 0 else None)
            nem = len(sorok) - len(ertek)
            if nem:
                ax.text(x0, 2300, f"{nem}/{len(sorok)}\nnem\nészlelt", ha="center", fontsize=6.5)
        ax.plot([i - 0.45, i + 0.45], [kov[t]] * 2, color="black", ls="--", lw=1)
    ax.plot([], [], color="black", ls="--", label="követelmény")
    ax.set_xticks(range(len(tipusok)))
    ax.set_xticklabels([cimke[t] for t in tipusok], fontsize=8)
    ax.set_ylabel("észlelési idő [ms]")
    ax.set_ylim(-50, 2700)
    ax.grid(axis="y", alpha=0.3)
    ax.legend(fontsize=8, loc="upper left")
    ment("abra4_eszleles.png")


def teves_es_halozat():
    with open(os.path.join(E, "elemzes.json"), encoding="utf-8") as f:
        el = json.load(f)
    fig, ax = plt.subplots(figsize=(6.5, 3.6))
    for delta, jel in ((0.5, "s"), (1.0, "o")):
        s = [r for r in el["teves_riasztas"] if r["delta_C"] == delta]
        ax.plot([r["N"] for r in s], [r["elmeleti_per_ora"] for r in s], color="black",
                ls="-" if delta == 1.0 else "--", label=f"elméleti, {cfg.T_MAX - delta:.1f} °C".replace(".", ","))
        mc = [r for r in s if r["mc_per_ora"] > 0]
        ax.scatter([r["N"] for r in mc], [r["mc_per_ora"] for r in mc], marker=jel, color="black",
                   facecolors="none", label=f"Monte Carlo, {cfg.T_MAX - delta:.1f} °C".replace(".", ","))
    ax.axvline(cfg.N_HOM, color="gray", ls=":", label=f"választott N = {cfg.N_HOM}")
    ax.set_yscale("log")
    ax.set_xlabel("megerősítéshez szükséges egymást követő minták száma (N)")
    ax.set_ylabel("téves riasztás / óra / érzékelő")
    ax.grid(alpha=0.3, which="both")
    ax.legend(fontsize=7)
    ment("abra5_teves_riasztas.png")

    fig, ax = plt.subplots(figsize=(6.5, 3.6))
    for timeout, ls, jel in ((300, ":", "^"), (450, "-", "o"), (500, "-.", "v"), (550, "--", "s")):
        s = [r for r in el["halozat"] if r["timeout_ms"] == timeout]
        ax.plot([r["veszteseg"] * 100 for r in s], [r["elmeleti_per_ora"] for r in s], color="black", ls=ls,
                label=f"elméleti, {timeout} ms")
        mc = [r for r in s if r["mc_per_ora"] > 0]
        ax.scatter([r["veszteseg"] * 100 for r in mc], [r["mc_per_ora"] for r in mc], marker=jel,
                   color="black", facecolors="none", label=f"Monte Carlo, {timeout} ms")
    ax.set_yscale("log")
    ax.set_xlabel("csomagvesztés [%]")
    ax.set_ylabel("téves SDC-nyitás / óra / szegmens")
    ax.grid(alpha=0.3, which="both")
    ax.legend(fontsize=7, ncol=2)
    ment("abra6_halozat.png")


def korlatozas():
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(8, 5), sharex=True)
    for nev, ls, cimke in (("korlatozassal_1", "-", "korlátozással"), ("korlatozas_nelkul_1", "--", "korlátozás nélkül")):
        ut = os.path.join(E, "korlatozas", nev, "pack.csv")
        if not os.path.exists(ut):
            continue
        with open(ut) as f:
            sor = [r for r in csv.DictReader(f) if r["t_max"] not in ("", "None")]
        t = [float(r["t_sim"]) / 60 for r in sor]
        a1.plot(t, [float(r["t_max"]) for r in sor], color="black", ls=ls, label=cimke)
        a2.plot(t, [float(r["p_kW"]) for r in sor], color="gray" if ls == "--" else "black", ls=ls, lw=0.6,
                label=cimke)
    a1.axhline(cfg.T_MAX, color="gray", ls=":")
    a1.axhline(cfg.T_KORLATOZAS, color="gray", ls=":")
    a1.text(0.2, cfg.T_MAX + 0.4, "lekapcsolási határ", fontsize=7)
    a1.text(0.2, cfg.T_KORLATOZAS + 0.4, "korlátozás kezdete", fontsize=7)
    a1.set_ylabel("max. NTC-hőm. [°C]")
    a1.legend(fontsize=8)
    a1.grid(alpha=0.3)
    a2.set_ylabel("akkuteljesítmény [kW]")
    a2.set_xlabel("szimulált idő [perc]")
    a2.grid(alpha=0.3)
    ment("abra7_korlatozas.png")


def poisson_cdf(k, mu):
    if k < 0:
        return 0.0
    tag = math.exp(-mu)
    ossz = tag
    for i in range(1, k + 1):
        tag *= mu / i
        ossz += tag
    return ossz


def poisson_ci(n, alfa=0.05):
    def kereses(feltetel):
        a, b = 0.0, n + 20 * math.sqrt(n + 1) + 20
        for _ in range(100):
            m = (a + b) / 2
            if feltetel(m):
                a = m
            else:
                b = m
        return (a + b) / 2
    also = 0.0 if n == 0 else kereses(lambda mu: 1 - poisson_cdf(n - 1, mu) < alfa / 2)
    felso = kereses(lambda mu: poisson_cdf(n, mu) > alfa / 2)
    return also, felso


def csomagvesztes():
    with open(os.path.join(E, "csomagvesztes", "osszegzes.json"), encoding="utf-8") as f:
        sorok = json.load(f)
    m = int(cfg.MERESVESZTES_MS // (1000 / cfg.MINTAVETEL_HZ))
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 3.6))
    p = [x / 1000 for x in range(20, 361, 5)]
    a1.plot([x * 100 for x in p],
            [cfg.SZEGMENSEK * cfg.MINTAVETEL_HZ * 3600 * (1 - x) * x ** m for x in p],
            color="black", label=f"elméleti (m = {m})")
    for r in sorok:
        ora = r["hossz_s"] / 3600
        also, felso = poisson_ci(r["leallas"])
        y = r["leallas"] / ora
        a1.errorbar(r["mert_vesztes"] * 100, max(y, 0.5), yerr=[[max(y, 0.5) - max(also / ora, 0.5)],
                    [felso / ora - max(y, 0.5)]], fmt="o", color="black", mfc="white", capsize=3)
    a1.plot([], [], "o", color="black", mfc="white", label="mért, teljes lánc (95% CI)")
    a1.set_yscale("log")
    a1.set_xlabel("mért csomagvesztés [%]")
    a1.set_ylabel("téves SDC-nyitás / óra (5 szegmens)")
    a1.grid(alpha=0.3, which="both")
    a1.legend(fontsize=7)
    a2.plot([x * 100 for x in p], [100 * (1 - x ** 3) for x in p], color="black", label="elméleti: 1 − p³")
    for r in sorok:
        ra = r["rendelkezesre_allas"]
        a2.errorbar(r["mert_vesztes"] * 100, 100 * sum(ra) / len(ra),
                    yerr=[[100 * (sum(ra) / len(ra) - min(ra))], [100 * (max(ra) - sum(ra) / len(ra))]],
                    fmt="o", color="black", mfc="white", capsize=3)
    a2.plot([], [], "o", color="black", mfc="white", label="mért (átlag, min–max)")
    a2.set_xlabel("mért csomagvesztés [%]")
    a2.set_ylabel("rendelkezésre állás [%]")
    a2.grid(alpha=0.3)
    a2.legend(fontsize=7)
    ment("abra8_csomagvesztes.png")


def idovonal():
    from akku import Akku
    from felugyelet import Felugyelet
    akku = Akku(seed=5)
    f = Felugyelet()
    s, c = 2, 4
    k = c // 2
    sor = []
    t_atlep = t_dontes = t_hiba = None
    for tick in range(1, 200):
        ts = tick * 0.1
        if tick == 50:
            akku.cellak[s][c].p_hiba = 3000.0
            t_hiba = ts
        t_elozo = akku.cellak[s][c].t
        akku.lepes(0.1)
        t_most = akku.cellak[s][c].t
        if t_atlep is None and t_elozo < cfg.T_MAX <= t_most:
            t_atlep = ts - 0.1 + 0.1 * (cfg.T_MAX - t_elozo) / (t_most - t_elozo)
        for n in range(cfg.SZEGMENSEK):
            u, t = akku.meres(n)
            f.meres({"seg": n, "seq": tick, "tick": tick, "ts": ts, "u_V": u, "t_C": t}, ts)
            if n == s:
                mert = t[k]
        f.ellenoriz(ts)
        sor.append((ts, t_most, akku.ntc[s][k], mert))
        if t_dontes is None and f.dontes(ts)["allapot"] == "HIBA":
            t_dontes = ts
            break
    elso = next(ts for ts, _, _, m in sor if m > cfg.T_MAX and ts >= t_atlep)
    fig, ax = plt.subplots(figsize=(8, 3.8))
    x = [(r[0] - t_atlep) * 1000 for r in sor]
    ax.plot(x, [r[1] for r in sor], color="black", label="valós cellahőmérséklet")
    ax.plot(x, [r[2] for r in sor], color="black", ls="--", label="NTC (τ = 0,3 s)")
    ax.plot(x, [r[3] for r in sor], "o", color="black", mfc="white", ms=4, label="mért minták (10 Hz)")
    ax.axhline(cfg.T_MAX, color="gray", ls=":")
    for t, szoveg in ((t_atlep, "valós átlépés"), (elso, "első mért túllépés"), (t_dontes, "HIBA-döntés")):
        ax.axvline((t - t_atlep) * 1000, color="gray", lw=0.8)
        ax.text((t - t_atlep) * 1000 + 8, 41, szoveg, rotation=90, fontsize=7, va="bottom")
    ax.axvspan((elso - t_atlep) * 1000, (t_dontes - t_atlep) * 1000, color="#e0e0e0", zorder=0,
               label=f"megerősítés (N = {cfg.N_HOM})")
    ax.set_xlim(-1500, (t_dontes - t_atlep) * 1000 + 300)
    ax.set_ylim(40, 75)
    ax.set_xlabel("idő a valós határátlépéshez képest [ms]")
    ax.set_ylabel("hőmérséklet [°C]")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=7, loc="upper left")
    ment("abra9_idovonal.png")
    with open(os.path.join(E, "idovonal.json"), "w", encoding="utf-8") as fj:
        json.dump({"t_hiba": t_hiba, "t_atlepes": t_atlep, "t_elso_mert": elso, "t_dontes": t_dontes,
                   "ntc_kesesi_ms": (elso - t_atlep) * 1000, "megerosites_ms": (t_dontes - elso) * 1000,
                   "osszes_ms": (t_dontes - t_atlep) * 1000}, fj, indent=2)


if __name__ == "__main__":
    os.makedirs(KI, exist_ok=True)
    architektura()
    allapotgep()
    for f in (keses, eszleles, teves_es_halozat, korlatozas, csomagvesztes, idovonal):
        try:
            f()
        except FileNotFoundError as e:
            print("kimarad:", f.__name__, e)
    print("abrak kesz:", KI)
