"""NATS client for subscribing to telemetry and storing in database."""

import asyncio
import json
import logging
import os

import nats
from nats.errors import ConnectionClosedError, TimeoutError, NoServersError

from database import get_connection

logger = logging.getLogger(__name__)

NATS_URL = os.environ.get("NATS_URL", "nats://localhost:4222")

# Global NATS connection
_nc = None
_subscription = None


async def _handle_telemetry(msg):
    """Handle incoming telemetry messages from NATS and store in database."""
    subject = msg.subject
    try:
        data = msg.data.decode("utf-8")
    except Exception:
        data = str(msg.data)

    logger.info("NATS telemetry received: subject=%s data=%s", subject, data)

    # Try to parse as JSON to extract source
    source = "nats"
    try:
        parsed = json.loads(data)
        if isinstance(parsed, dict) and "source" in parsed:
            source = parsed["source"]
    except (json.JSONDecodeError, TypeError):
        pass

    # Store in database
    try:
        conn = get_connection()
        try:
            conn.execute(
                "INSERT INTO telemetry (subject, payload, source) VALUES (?, ?, ?)",
                (subject, data, source),
            )
            conn.commit()
            logger.info("Telemetry stored in DB: subject=%s", subject)
        finally:
            conn.close()
    except Exception as e:
        logger.error("Failed to store telemetry in DB: %s", e)


async def connect_nats():
    """Connect to NATS and subscribe to telemetry subjects."""
    global _nc, _subscription

    try:
        _nc = await nats.connect(NATS_URL)
        logger.info("Connected to NATS at %s", NATS_URL)

        # Subscribe to all telemetry subjects (telemetry.>)
        _subscription = await _nc.subscribe("telemetry.>", cb=_handle_telemetry)
        logger.info("Subscribed to telemetry.> on NATS")

        return True
    except (NoServersError, ConnectionClosedError, TimeoutError, OSError) as e:
        logger.warning("Could not connect to NATS at %s: %s", NATS_URL, e)
        _nc = None
        _subscription = None
        return False


async def disconnect_nats():
    """Disconnect from NATS gracefully."""
    global _nc, _subscription

    if _subscription:
        try:
            await _subscription.unsubscribe()
        except Exception:
            pass
        _subscription = None

    if _nc and _nc.is_connected:
        try:
            await _nc.drain()
        except Exception:
            pass
        _nc = None
        logger.info("Disconnected from NATS")


async def publish_message(subject: str, payload: str) -> bool:
    """Publish a message to a NATS subject."""
    global _nc

    if not _nc or not _nc.is_connected:
        logger.warning("NATS not connected, cannot publish to %s", subject)
        return False

    try:
        await _nc.publish(subject, payload.encode("utf-8"))
        await _nc.flush()
        logger.info("Published to NATS: subject=%s", subject)
        return True
    except Exception as e:
        logger.error("Failed to publish to NATS: %s", e)
        return False


def is_connected() -> bool:
    """Check if NATS connection is active."""
    return _nc is not None and _nc.is_connected
