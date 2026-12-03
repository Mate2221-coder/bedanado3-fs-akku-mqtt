import json
import os
import queue
import subprocess
import sys
import time

import paho.mqtt.client as mqtt
import pytest

import config as cfg

PORT = 18840
GYOKER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(scope="module")
def lanc(tmp_path_factory):
    naplo = tmp_path_factory.mktemp("naplo")
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    p = [subprocess.Popen([sys.executable, "broker.py", "--port", str(PORT)], cwd=GYOKER, env=env,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)]
    time.sleep(2)
    p.append(subprocess.Popen([sys.executable, "feldolgozo.py", "--port", str(PORT), "--naplo", str(naplo)],
                              cwd=GYOKER, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    p.append(subprocess.Popen([sys.executable, "szimulator.py", "--port", str(PORT)],
                              cwd=GYOKER, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    q = queue.Queue()
    k = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="teszt")
    mintak = [cfg.TOPIC_DONTES, cfg.TOPIC_SIM_ESEMENY, "fs/akku/seg/+/meres"]
    k.on_message = lambda c, u, m: q.put((time.time(), m.topic, m.payload)) if any(
        mqtt.topic_matches_sub(t, m.topic) for t in mintak) else None
    k.connect("127.0.0.1", PORT)
    k.subscribe([(t, 1) for t in mintak])
    k.loop_start()
    yield k, q
    k.disconnect()
    k.loop_stop()
    for x in reversed(p):
        x.terminate()
        x.wait(5)


def var(q, feltetel, timeout):
    hatar = time.time() + timeout
    while time.time() < hatar:
        try:
            erk, topic, payload = q.get(timeout=0.1)
        except queue.Empty:
            continue
        if feltetel(erk, topic, payload):
            return erk, topic, payload
    return None


def dontes_sdc(ertek):
    return lambda e, t, p: t == cfg.TOPIC_DONTES and json.loads(p)["sdc_zart"] is ertek


def test_elindul_es_sdc_zar(lanc):
    k, q = lanc
    assert var(q, dontes_sdc(True), 15)


def test_meresek_megerkeznek_kis_kesessel(lanc):
    k, q = lanc
    kes = []
    hatar = time.time() + 3
    while time.time() < hatar:
        r = var(q, lambda e, t, p: t.endswith("/meres"), 1)
        if r:
            kes.append(r[0] - json.loads(r[2])["ts"])
    assert len(kes) > 100
    assert sorted(kes)[int(len(kes) * 0.99)] < 0.05


def test_szakadas_eszlelve_kovetelmenyen_belul(lanc):
    k, q = lanc
    while not q.empty():
        q.get()
    k.publish(cfg.TOPIC_SIM_PARANCS, json.dumps({"hiba": "szakadas", "seg": 1, "cella": 3}), qos=1)
    esemeny = var(q, lambda e, t, p: t == cfg.TOPIC_SIM_ESEMENY, 3)
    dontes = var(q, dontes_sdc(False), 3)
    assert esemeny and dontes
    adat = json.loads(dontes[2])
    assert any("seg1 cella3 merohiba" in o for o in adat["okok"])
    assert (adat["ts"] - json.loads(esemeny[2])["ts"]) * 1000 <= cfg.KOV_FESZ_MS


def test_helyreallitas_nyugtaval(lanc):
    k, q = lanc
    k.publish(cfg.TOPIC_SIM_PARANCS, json.dumps({"hiba": "visszaallit"}), qos=1)
    time.sleep(1.0)
    k.publish(cfg.TOPIC_NYUGTA, json.dumps({"ki": "teszt"}), qos=1)
    assert var(q, dontes_sdc(True), 5)
