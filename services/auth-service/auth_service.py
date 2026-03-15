"""
Auth Service — Project Acropolis Phase 1

NATS subjects:
  SUB  auth.challenge.response   — ESP32 posts signed challenge
  PUB  auth.token.<device_id>    — JWT issued on success, error on failure

Message format (inbound):
  {
    "device_id":      str,   # e.g. "acropolis-esp32-01"
    "challenge":      str,   # hex string the device signed
    "signature_b64":  str,   # base64-encoded DER signature (ECDSA P-256)
  }
"""

import asyncio
import base64
import json
import logging
import os
import time

import jwt
import nats
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.exceptions import InvalidSignature

from key_registry import get_key

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)s  %(message)s")
log = logging.getLogger("auth-service")

JWT_SECRET  = os.environ["JWT_SECRET"]
NATS_URL    = os.getenv("NATS_URL", "nats://localhost:4222")
JWT_TTL     = int(os.getenv("JWT_TTL", "3600"))


def _verify_signature(public_key_der: bytes, challenge_hex: str, signature_b64: str) -> bool:
    public_key = serialization.load_der_public_key(public_key_der)
    challenge  = bytes.fromhex(challenge_hex)
    signature  = base64.b64decode(signature_b64)
    try:
        public_key.verify(signature, challenge, ec.ECDSA(hashes.SHA256()))
        return True
    except InvalidSignature:
        return False


def _issue_jwt(device_id: str) -> str:
    now = int(time.time())
    return jwt.encode(
        {"device_id": device_id, "iat": now, "exp": now + JWT_TTL},
        JWT_SECRET,
        algorithm="HS256",
    )


def make_handler(nc, db_path=None):
    kwargs = {"db_path": db_path} if db_path else {}

    async def handler(msg):
        try:
            data = json.loads(msg.data.decode())
        except json.JSONDecodeError:
            log.warning("bad json on %s", msg.subject)
            return

        device_id    = data.get("device_id", "unknown")
        challenge    = data.get("challenge", "")
        sig_b64      = data.get("signature_b64", "")
        reply_subject = f"auth.token.{device_id}"

        try:
            public_key_der = get_key(device_id, **kwargs)
            if public_key_der is None:
                log.warning("auth DENIED  device=%s  reason=unknown_device", device_id)
                await nc.publish(reply_subject, json.dumps({"error": "unknown_device"}).encode())
                return

            if not _verify_signature(public_key_der, challenge, sig_b64):
                log.warning("auth DENIED  device=%s  reason=invalid_signature", device_id)
                await nc.publish(reply_subject, json.dumps({"error": "invalid_signature"}).encode())
                return

            token = _issue_jwt(device_id)
            log.info("auth OK      device=%s", device_id)
            await nc.publish(reply_subject, json.dumps({"token": token}).encode())

        except Exception as e:
            log.error("auth ERROR   device=%s  error=%s", device_id, e)
            await nc.publish(reply_subject, json.dumps({"error": "internal_error"}).encode())

    return handler


async def main():
    nc = await nats.connect(NATS_URL)
    log.info("connected to NATS at %s", NATS_URL)
    await nc.subscribe("auth.challenge.response", cb=make_handler(nc))
    log.info("subscribed to auth.challenge.response")
    try:
        while True:
            await asyncio.sleep(1)
    except asyncio.CancelledError:
        await nc.drain()


if __name__ == "__main__":
    asyncio.run(main())
