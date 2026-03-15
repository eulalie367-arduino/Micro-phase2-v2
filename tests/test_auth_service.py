"""
Unit tests for auth-service — fully in-process, no NATS required.
"""

import asyncio
import base64
import json
import os
import sys
import tempfile

import jwt
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

# Allow importing from the service directory
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parents[1] / "services" / "auth-service"))

os.environ.setdefault("JWT_SECRET", "test-secret-key")

from auth_service import make_handler, _issue_jwt, _verify_signature
from key_registry import register_key, get_key


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def key_pair():
    private_key = ec.generate_private_key(ec.SECP256R1())
    public_key  = private_key.public_key()
    pub_der = public_key.public_bytes(
        serialization.Encoding.DER,
        serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return private_key, pub_der


@pytest.fixture
def db(tmp_path):
    return tmp_path / "keys.db"


@pytest.fixture
def device_id():
    return "acropolis-esp32-01"


def _sign(private_key, challenge_hex: str) -> str:
    challenge = bytes.fromhex(challenge_hex)
    sig = private_key.sign(challenge, ec.ECDSA(hashes.SHA256()))
    return base64.b64encode(sig).decode()


# ── Fake NATS client ──────────────────────────────────────────────────────────

class FakeMsg:
    def __init__(self, payload: dict, subject="auth.challenge.response"):
        self.data    = json.dumps(payload).encode()
        self.subject = subject


class FakeNC:
    def __init__(self):
        self.published = []

    async def publish(self, subject, data):
        self.published.append((subject, json.loads(data.decode())))


# ── Tests ─────────────────────────────────────────────────────────────────────

def test_verify_signature_valid(key_pair):
    private_key, pub_der = key_pair
    challenge = "deadbeef1234"
    sig_b64   = _sign(private_key, challenge)
    assert _verify_signature(pub_der, challenge, sig_b64) is True


def test_verify_signature_wrong_key(key_pair):
    _, pub_der = key_pair
    other_key  = ec.generate_private_key(ec.SECP256R1())
    challenge  = "deadbeef1234"
    sig_b64    = _sign(other_key, challenge)
    assert _verify_signature(pub_der, challenge, sig_b64) is False


def test_issue_jwt_contains_device_id(device_id):
    token  = _issue_jwt(device_id)
    claims = jwt.decode(token, os.environ["JWT_SECRET"], algorithms=["HS256"])
    assert claims["device_id"] == device_id


def test_issue_jwt_has_expiry(device_id):
    import time
    token  = _issue_jwt(device_id)
    claims = jwt.decode(token, os.environ["JWT_SECRET"], algorithms=["HS256"])
    assert claims["exp"] > time.time()


@pytest.mark.asyncio
async def test_handler_valid_auth(key_pair, db, device_id):
    private_key, pub_der = key_pair
    register_key(device_id, pub_der, db_path=db)

    nc      = FakeNC()
    handler = make_handler(nc, db_path=db)
    challenge = "cafebabe0001"
    msg = FakeMsg({
        "device_id":     device_id,
        "challenge":     challenge,
        "signature_b64": _sign(private_key, challenge),
    })

    await handler(msg)

    assert len(nc.published) == 1
    subject, payload = nc.published[0]
    assert subject == f"auth.token.{device_id}"
    assert "token" in payload
    claims = jwt.decode(payload["token"], os.environ["JWT_SECRET"], algorithms=["HS256"])
    assert claims["device_id"] == device_id


@pytest.mark.asyncio
async def test_handler_invalid_signature(key_pair, db, device_id):
    _, pub_der  = key_pair
    other_key   = ec.generate_private_key(ec.SECP256R1())
    register_key(device_id, pub_der, db_path=db)

    nc      = FakeNC()
    handler = make_handler(nc, db_path=db)
    msg = FakeMsg({
        "device_id":     device_id,
        "challenge":     "cafebabe0002",
        "signature_b64": _sign(other_key, "cafebabe0002"),
    })

    await handler(msg)

    _, payload = nc.published[0]
    assert payload == {"error": "invalid_signature"}


@pytest.mark.asyncio
async def test_handler_unknown_device(db):
    nc      = FakeNC()
    handler = make_handler(nc, db_path=db)
    msg = FakeMsg({
        "device_id":     "ghost-device-99",
        "challenge":     "00000000",
        "signature_b64": "AAAA",
    })

    await handler(msg)

    _, payload = nc.published[0]
    assert payload == {"error": "unknown_device"}


@pytest.mark.asyncio
async def test_handler_bad_json():
    nc      = FakeNC()
    handler = make_handler(nc)

    class BadMsg:
        data    = b"not json {{{"
        subject = "auth.challenge.response"

    await handler(BadMsg())
    assert nc.published == []   # nothing published, no crash
