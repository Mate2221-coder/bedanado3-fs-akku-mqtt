import json
import os
import queue
import subprocess
import sys
import tempfile
import time
import urllib.request

import paho.mqtt.client as mqtt

import config as cfg

R = os.path.dirname(os.path.abspath(__file__))

PY = sys.executable
NAPLO = tempfile.mkdtemp(prefix="validalas_")
EREDMENY = []
proc = []


def indit(nev, *arg):
    log = open(os.path.join(NAPLO, nev + ".log"), "w", encoding="utf-8")
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    proc.append(subprocess.Popen([PY, *arg], cwd=R, stdout=log, stderr=subprocess.STDOUT, env=env))


def ellenoriz(nev, feltetel, reszlet=""):
    EREDMENY.append((nev, bool(feltetel), reszlet))
    print(("OK   " if feltetel else "HIBA ") + nev + (f"  [{reszlet}]" if reszlet else ""), flush=True)


def http(ut, adat=None):
    req = urllib.request.Request("http://127.0.0.1:5000" + ut, data=adat, method="POST" if adat is not None else "GET")
    with urllib.request.urlopen(req, timeout=5) as v:
        return v.status, v.read()


q = queue.Queue()
utolso = {}


def uzenet(c, u, m):
    if not mqtt.topic_matches_sub("fs/#", m.topic):
        return
    most = time.time()
    try:
        adat = json.loads(m.payload)
    except ValueError:
        adat = m.payload.decode()
    utolso[m.topic] = adat
    q.put((most, m.topic, adat))


def var(feltetel, timeout):
    hatar = time.time() + timeout
    while time.time() < hatar:
        try:
            e = q.get(timeout=0.1)
        except queue.Empty:
            continue
        if feltetel(*e):
            return e
    return None


def urit():
    while not q.empty():
        q.get_nowait()


def cli(*arg):
    subprocess.run([PY, "hibainjektalas.py", *arg], cwd=R, capture_output=True, timeout=10)


def dontes(f):
    return lambda e, t, a: t == cfg.TOPIC_DONTES and isinstance(a, dict) and f(a)


def visszaall(nyugta_muszerfalrol=False):
    cli("visszaallit")
    time.sleep(1.0)
    urit()
    if nyugta_muszerfalrol:
        http("/api/nyugta", b"")
    else:
        cli("nyugta")
    return var(dontes(lambda a: a["sdc_zart"] and a["allapot"] in ("OK", "KORLATOZAS")), 5)


try:
    indit("broker", "broker.py")
    time.sleep(2.5)
    indit("feldolgozo", "feldolgozo.py", "--naplo", NAPLO)
    indit("muszerfal", "muszerfal.py")
    time.sleep(1.0)
    indit("szimulator", "szimulator.py")

    k = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="validalas")
    k.on_message = uzenet
    k.connect(cfg.BROKER_HOST, cfg.BROKER_PORT)
    k.subscribe("fs/#", qos=1)
    k.loop_start()

    print("\n== 1. MQTT adatut, alapmukodes ==")
    d = var(dontes(lambda a: a["sdc_zart"]), 15)
    ellenoriz("indulas: SDC zarva, allapot OK", d and d[2]["allapot"] == "OK", d and d[2]["allapot"])
    urit()
    db = {}
    t0 = time.time()
    while time.time() - t0 < 5:
        try:
            _, t, _ = q.get(timeout=0.1)
        except queue.Empty:
            continue
        db[t] = db.get(t, 0) + 1
    for n in range(cfg.SZEGMENSEK):
        t = cfg.TOPIC_MERES.format(n)
        ellenoriz(f"{t} ~10 Hz", 45 <= db.get(t, 0) <= 55, f"{db.get(t, 0)} uzenet / 5 s")
    ellenoriz("fs/akku/pack ~10 Hz", 45 <= db.get(cfg.TOPIC_PACK, 0) <= 55, f"{db.get(cfg.TOPIC_PACK, 0)} / 5 s")
    ellenoriz("fs/akku/osszegzes ~2 Hz", 8 <= db.get(cfg.TOPIC_OSSZEGZES, 0) <= 12, f"{db.get(cfg.TOPIC_OSSZEGZES, 0)} / 5 s")
    ellenoriz("fs/akku/dontes legalabb 1 Hz", db.get(cfg.TOPIC_DONTES, 0) >= 4, f"{db.get(cfg.TOPIC_DONTES, 0)} / 5 s")
    m = utolso.get(cfg.TOPIC_MERES.format(0), {})
    ellenoriz("meres uzenet tartalma (28 fesz., 14 hom., seq, ts)",
              len(m.get("u_V", [])) == 28 and len(m.get("t_C", [])) == 14 and "seq" in m and "ts" in m)
    o = utolso.get(cfg.TOPIC_OSSZEGZES, {})
    ellenoriz("osszegzes: rendelkezesre allas, keses", o.get("rendelkezesre_allas") and o.get("keses_ms", {}).get("p99") is not None,
              f"keses p99 = {o.get('keses_ms', {}).get('p99')} ms")

    k2 = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="uj-feliratkozo")
    kapott = []
    k2.on_message = lambda c, u, msg: kapott.append(msg.topic) if msg.retain else None
    k2.connect(cfg.BROKER_HOST, cfg.BROKER_PORT)
    k2.subscribe([(cfg.TOPIC_DONTES, 1), ("fs/akku/seg/+/allapot", 1)])
    k2.loop_start()
    time.sleep(1.0)
    k2.disconnect()
    k2.loop_stop()
    ellenoriz("retained: uj feliratkozo azonnal megkapja a dontest es a szegmensallapotokat",
              cfg.TOPIC_DONTES in kapott and sum(1 for t in kapott if t.endswith("/allapot")) >= cfg.SZEGMENSEK,
              f"{len(kapott)} megtartott uzenet")

    print("\n== 2. Muszerfal (Flask) ==")
    st, html = http("/")
    ellenoriz("GET / -> 200, HTML", st == 200 and b"<html" in html.lower())
    st, js = http("/api/allapot")
    a = json.loads(js)
    ellenoriz("GET /api/allapot: dontes, osszegzes, 5 szegmens online",
              st == 200 and a["dontes"] and a["osszegzes"] and
              sum(1 for v in a["szegmensek"].values() if v == "online") == cfg.SZEGMENSEK,
              f"allapot={a['dontes']['allapot'] if a['dontes'] else None}")

    print("\n== 3. Hibak a hibainjektalas.py parancssoron at ==")
    esetek = [("szakadas", ["--seg", "0", "--cella", "7"], "seg0 cella7 merohiba", cfg.KOV_FESZ_MS),
              ("befagyas", ["--seg", "4"], "seg4 befagyott", cfg.KOV_KIESES_MS),
              ("lefagyas", ["--seg", "3"], "seg3 meresvesztes", cfg.KOV_KIESES_MS),
              ("kieses", ["--seg", "1"], "seg1 offline", cfg.KOV_KIESES_MS),
              ("tulmelegedes", ["--seg", "2", "--cella", "4"], "seg2 NTC2 (cella4) tulmelegedes", cfg.KOV_HOM_MS)]
    for i, (hiba, arg, ok, kov) in enumerate(esetek):
        urit()
        cli(hiba, *arg)
        es = var(lambda e, t, a: t == cfg.TOPIC_SIM_ESEMENY and a.get("hiba") == hiba, 25)
        d = var(dontes(lambda a: not a["sdc_zart"] and any(ok in x for x in a["okok"])), 10)
        ido = (d[2]["ts"] - es[2]["ts"]) * 1000 if es and d else None
        ellenoriz(f"{hiba}: HIBA, SDC nyitva, ok: '{ok}', <= {kov} ms",
                  d is not None and ido is not None and ido <= kov,
                  f"{ido:.0f} ms" if ido is not None else "nincs dontes")
        p = var(lambda e, t, a: t == cfg.TOPIC_PACK and a.get("hv") is False, 3)
        ellenoriz(f"{hiba}: a szimulalt CCU lekapcsolt (hv=False, aram ~0)", p and abs(p[2]["i_A"]) < 2,
                  f"i = {p[2]['i_A']} A" if p else "")
        if hiba == "szakadas":
            urit()
            cli("nyugta")
            d2 = var(dontes(lambda a: True), 2)
            ellenoriz("nyugta aktiv hiba mellett elutasitva (HIBA marad)", d2 and d2[2]["allapot"] == "HIBA")
        if hiba == "kieses":
            ellenoriz("LWT: a broker kikuldte az 'offline' allapotot",
                      utolso.get(cfg.TOPIC_SEG_ALLAPOT.format(1)) == "offline")
        h = visszaall(nyugta_muszerfalrol=(i % 2 == 1))
        ellenoriz(f"{hiba}: visszaallitas + nyugta ({'muszerfal POST /api/nyugta' if i % 2 else 'CLI'}) -> SDC zarva",
                  h is not None)

    print("\n== 4. Teljesitmenykorlatozas ==")
    urit()
    k.publish(cfg.TOPIC_SIM_PARANCS, json.dumps({"hiba": "tulmelegedes", "seg": 2, "cella": 4, "p_W": 600.0}), qos=1)
    d = var(dontes(lambda a: a["allapot"] == "KORLATOZAS"), 40)
    ellenoriz("50 C felett KORLATOZAS allapot, SDC zarva, korlat < 80 kW",
              d and d[2]["sdc_zart"] and d[2]["p_limit_kW"] < cfg.P_MAX_KW,
              f"p_limit = {d[2]['p_limit_kW']} kW" if d else "")
    if d:
        time.sleep(2.0)
        lim = utolso[cfg.TOPIC_DONTES]["p_limit_kW"]
        p = var(lambda e, t, a: t == cfg.TOPIC_PACK, 2)
        ellenoriz("a szimulalt CCU betartja a korlatot", p and p[2]["p_kW"] <= lim + 0.5,
                  f"p = {p[2]['p_kW']} kW, korlat = {lim} kW" if p else "")
    ellenoriz("visszaallitas", visszaall() is not None)

    print("\n== 5. Belso ellenallas-becsles (gyenge cella) ==")
    proc[-1].terminate()
    proc[-1].wait(5)
    proc.pop()
    indit("szimulator2", "szimulator.py", "--gyenge", "2:17")
    hatar = time.time() + 20
    while time.time() < hatar:
        time.sleep(2)
        cli("nyugta")
        if utolso.get(cfg.TOPIC_DONTES, {}).get("sdc_zart"):
            break
    ellenoriz("ujrainditott szimulator utan nyugtaval ujra OK", utolso.get(cfg.TOPIC_DONTES, {}).get("sdc_zart"))
    o = var(lambda e, t, a: t == cfg.TOPIC_OSSZEGZES and "seg2 cella17" in a.get("gyanus_cellak", []), 40)
    ellenoriz("a gyenge cella (seg2 cella17) gyanus listan", o is not None,
              str(o[2]["gyanus_cellak"]) if o else "")
    if o:
        ellenoriz("nincs teves gyanus cella", o[2]["gyanus_cellak"] == ["seg2 cella17"])

    print("\n== 6. Naplok ==")
    with open(os.path.join(NAPLO, "esemenyek.csv"), encoding="utf-8") as f:
        sorok = f.read().splitlines()
    ellenoriz("esemenyek.csv tartalmazza a HIBA-esemenyeket", sum("HIBA" in s for s in sorok) >= 5, f"{len(sorok)} sor")
    with open(os.path.join(NAPLO, "meres.csv"), encoding="utf-8") as f:
        ellenoriz("meres.csv 2 Hz-es naplo", len(f.read().splitlines()) > 50)
finally:
    try:
        k.disconnect()
        k.loop_stop()
    except Exception:
        pass
    for p in reversed(proc):
        p.terminate()
    for p in proc:
        try:
            p.wait(5)
        except Exception:
            p.kill()

jo = sum(1 for _, x, _ in EREDMENY if x)
print(f"\nOSSZESEN: {jo}/{len(EREDMENY)} ellenorzes sikeres; naplok: {NAPLO}")
with open(os.path.join(R, "eredmenyek", "validalas.json"), "w", encoding="utf-8") as f:
    json.dump([{"ellenorzes": n, "ok": x, "reszlet": r} for n, x, r in EREDMENY], f, ensure_ascii=False, indent=1)
