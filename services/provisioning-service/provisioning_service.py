"""
Provisioning Service — Project Acropolis Phase 1

NATS subjects:
  SUB  provisioning.request     — ESP32 requests config, sends JWT as auth
  PUB  provisioning.config.<device_id>  — returns static device config

Message format (inbound):
  {
    "device_id": str,
    "token":     str   # JWT issued by auth-service
  }

Config returned:
  {
    "nats_url":        str,
    "telemetry_topic": str,
    "command_topic":   str,
    "report_interval": int,   # seconds
    "firmware_version": str
  }
"""

import asyncio
import json
import logging
import os

import jwt
import nats

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)s  %(message)s")
log = logging.getLogger("provisioning-service")

JWT_SECRET = os.environ["JWT_SECRET"]
NATS_URL   = os.getenv("NATS_URL", "nats://localhost:4222")

# Static config handed to every authenticated ESP32
_BASE_CONFIG = {
    "nats_url":         os.getenv("SPOKE_NATS_URL", "nats://192.168.10.21:4222"),
    "report_interval":  int(os.getenv("REPORT_INTERVAL", "10")),
    "firmware_version": "1.0.0",
}


def _device_config(device_id: str) -> dict:
    return {
        **_BASE_CONFIG,
        "telemetry_topic": f"telemetry.{device_id}",
        "command_topic":   f"command.{device_id}",
    }


def make_handler(nc):
    async def handler(msg):
        try:
            data = json.loads(msg.data.decode())
        except json.JSONDecodeError:
            log.warning("bad json on %s", msg.subject)
            return

        device_id = data.get("device_id", "unknown")
        token     = data.get("token", "")
        reply     = f"provisioning.config.{device_id}"

        try:
            claims = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        except jwt.ExpiredSignatureError:
            log.warning("provision DENIED  device=%s  reason=token_expired", device_id)
            await nc.publish(reply, json.dumps({"error": "token_expired"}).encode())
            return
        except jwt.InvalidTokenError:
            log.warning("provision DENIED  device=%s  reason=invalid_token", device_id)
            await nc.publish(reply, json.dumps({"error": "invalid_token"}).encode())
            return

        if claims.get("device_id") != device_id:
            log.warning("provision DENIED  device=%s  reason=token_mismatch", device_id)
            await nc.publish(reply, json.dumps({"error": "token_mismatch"}).encode())
            return

        config = _device_config(device_id)
        log.info("provision OK  device=%s", device_id)
        await nc.publish(reply, json.dumps(config).encode())

    return handler


async def main():
    nc = await nats.connect(NATS_URL)
    log.info("connected to NATS at %s", NATS_URL)
    await nc.subscribe("provisioning.request", cb=make_handler(nc))
    log.info("subscribed to provisioning.request")
    try:
        while True:
            await asyncio.sleep(1)
    except asyncio.CancelledError:
        await nc.drain()


if __name__ == "__main__":
    asyncio.run(main())
