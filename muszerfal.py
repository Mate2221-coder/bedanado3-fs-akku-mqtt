import argparse
import json
import threading

import paho.mqtt.client as mqtt
from flask import Flask, jsonify, render_template

import config as cfg

app = Flask(__name__)
allapot = {"osszegzes": None, "dontes": None, "szegmensek": {}}
zar = threading.Lock()
kliens = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="muszerfal")


def uzenet(k, userdata, msg):
    with zar:
        if msg.topic == cfg.TOPIC_OSSZEGZES:
            allapot["osszegzes"] = json.loads(msg.payload)
        elif msg.topic == cfg.TOPIC_DONTES:
            allapot["dontes"] = json.loads(msg.payload)
        elif mqtt.topic_matches_sub("fs/akku/seg/+/allapot", msg.topic):
            allapot["szegmensek"][msg.topic.split("/")[3]] = msg.payload.decode()


@app.route("/")
def fooldal():
    return render_template("muszerfal.html", szegmensek=cfg.SZEGMENSEK,
                           t_korl=cfg.T_KORLATOZAS, t_max=cfg.T_MAX)


@app.route("/api/allapot")
def api_allapot():
    with zar:
        return jsonify(allapot)


@app.route("/api/nyugta", methods=["POST"])
def api_nyugta():
    kliens.publish(cfg.TOPIC_NYUGTA, json.dumps({"ki": "muszerfal"}), qos=1)
    return jsonify({"ok": True})


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="muszerfal (Flask + MQTT feliratkozo)")
    ap.add_argument("--host", default=cfg.BROKER_HOST)
    ap.add_argument("--port", type=int, default=cfg.BROKER_PORT)
    ap.add_argument("--web-port", type=int, default=5000)
    args = ap.parse_args()

    kliens.on_message = uzenet
    kliens.connect(args.host, args.port)
    kliens.subscribe([(cfg.TOPIC_OSSZEGZES, 0), (cfg.TOPIC_DONTES, 1), ("fs/akku/seg/+/allapot", 1)])
    kliens.loop_start()
    print(f"muszerfal: http://127.0.0.1:{args.web_port}/")
    app.run(port=args.web_port, debug=False)
