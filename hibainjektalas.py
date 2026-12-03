import argparse
import json

import paho.mqtt.client as mqtt

import config as cfg

HIBAK = ["tulmelegedes", "szakadas", "befagyas", "kieses", "lefagyas", "visszaallit", "nyugta"]

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="hiba injektalasa a szimulatorba")
    ap.add_argument("hiba", choices=HIBAK)
    ap.add_argument("--seg", type=int, default=0)
    ap.add_argument("--cella", type=int, default=0)
    ap.add_argument("--host", default=cfg.BROKER_HOST)
    ap.add_argument("--port", type=int, default=cfg.BROKER_PORT)
    args = ap.parse_args()

    if args.hiba == "nyugta":
        topic, adat = cfg.TOPIC_NYUGTA, {"ki": "parancssor"}
    else:
        topic, adat = cfg.TOPIC_SIM_PARANCS, {"hiba": args.hiba, "seg": args.seg, "cella": args.cella}
    k = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    k.connect(args.host, args.port)
    k.loop_start()
    k.publish(topic, json.dumps(adat), qos=1).wait_for_publish(2)
    k.disconnect()
    k.loop_stop()
    print("elkuldve:", topic, adat)
