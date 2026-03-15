"""
Unit tests for provisioning-service — fully in-process, no NATS required.
"""

import json
import os
import sys
import time

import jwt
import pytest

sys.path.insert(0, str(__import__("pathlib").Path(__file__).parents[1] / "services" / "provisioning-service"))

os.environ.setdefault("JWT_SECRET", "test-secret-key")

from provisioning_service import make_handler, _device_config

SECRET = os.environ["JWT_SECRET"]


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_token(device_id: str, expired=False) -> str:
    now = int(time.time())
    exp = now - 10 if expired else now + 3600
    return jwt.encode({"device_id": device_id, "iat": now, "exp": exp}, SECRET, algorithm="HS256")


class FakeMsg:
    def __init__(self, payload: dict):
        self.data    = json.dumps(payload).encode()
        self.subject = "provisioning.request"


class FakeNC:
    def __init__(self):
        self.published = []

    async def publish(self, subject, data):
        self.published.append((subject, json.loads(data.decode())))


# ── Tests ─────────────────────────────────────────────────────────────────────

def test_device_config_contains_topics():
    cfg = _device_config("acropolis-esp32-05")
    assert cfg["telemetry_topic"] == "telemetry.acropolis-esp32-05"
    assert cfg["command_topic"]   == "command.acropolis-esp32-05"


def test_device_config_has_required_keys():
    cfg = _device_config("acropolis-esp32-01")
    for key in ("nats_url", "report_interval", "firmware_version"):
        assert key in cfg


@pytest.mark.asyncio
async def test_handler_valid_token():
    device_id = "acropolis-esp32-03"
    nc      = FakeNC()
    handler = make_handler(nc)
    msg = FakeMsg({"device_id": device_id, "token": _make_token(device_id)})

    await handler(msg)

    assert len(nc.published) == 1
    subject, payload = nc.published[0]
    assert subject == f"provisioning.config.{device_id}"
    assert payload["telemetry_topic"] == f"telemetry.{device_id}"
    assert payload["command_topic"]   == f"command.{device_id}"
    assert "nats_url" in payload


@pytest.mark.asyncio
async def test_handler_expired_token():
    device_id = "acropolis-esp32-04"
    nc      = FakeNC()
    handler = make_handler(nc)
    msg = FakeMsg({"device_id": device_id, "token": _make_token(device_id, expired=True)})

    await handler(msg)

    _, payload = nc.published[0]
    assert payload == {"error": "token_expired"}


@pytest.mark.asyncio
async def test_handler_invalid_token():
    nc      = FakeNC()
    handler = make_handler(nc)
    msg = FakeMsg({"device_id": "acropolis-esp32-02", "token": "not.a.jwt"})

    await handler(msg)

    _, payload = nc.published[0]
    assert payload == {"error": "invalid_token"}


@pytest.mark.asyncio
async def test_handler_token_device_mismatch():
    nc      = FakeNC()
    handler = make_handler(nc)
    # token says esp32-01, but request claims esp32-99
    msg = FakeMsg({"device_id": "acropolis-esp32-99", "token": _make_token("acropolis-esp32-01")})

    await handler(msg)

    _, payload = nc.published[0]
    assert payload == {"error": "token_mismatch"}


@pytest.mark.asyncio
async def test_handler_bad_json():
    nc      = FakeNC()
    handler = make_handler(nc)

    class BadMsg:
        data    = b"{bad json"
        subject = "provisioning.request"

    await handler(BadMsg())
    assert nc.published == []
