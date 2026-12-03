import argparse
import asyncio
import logging

from amqtt.broker import Broker

import config as cfg


async def fut(host, port):
    broker = Broker({
        "listeners": {"default": {"type": "tcp", "bind": f"{host}:{port}"}},
        "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True}},
    })
    await broker.start()
    print(f"broker fut: {host}:{port}")
    try:
        await asyncio.Event().wait()
    finally:
        await broker.shutdown()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="helyi MQTT broker (amqtt)")
    ap.add_argument("--host", default=cfg.BROKER_HOST)
    ap.add_argument("--port", type=int, default=cfg.BROKER_PORT)
    args = ap.parse_args()
    logging.basicConfig(level=logging.WARNING)
    try:
        asyncio.run(fut(args.host, args.port))
    except KeyboardInterrupt:
        pass
