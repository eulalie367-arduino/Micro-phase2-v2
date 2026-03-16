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

# WebSocket clients for real-time streaming
_ws_clients = set()


def register_ws_client(ws):
    """Register a WebSocket client for real-time telemetry."""
    _ws_clients.add(ws)
    logger.info("WebSocket client registered (total: %d)", len(_ws_clients))


def unregister_ws_client(ws):
    """Unregister a WebSocket client."""
    _ws_clients.discard(ws)
    logger.info("WebSocket client unregistered (total: %d)", len(_ws_clients))


async def _broadcast_to_ws(message_data: dict):
    """Broadcast a telemetry message to all connected WebSocket clients."""
    if not _ws_clients:
        return

    payload = json.dumps(message_data)
    disconnected = set()
    for ws in _ws_clients.copy():
        try:
            await ws.send_text(payload)
        except Exception:
            disconnected.add(ws)

    for ws in disconnected:
        _ws_clients.discard(ws)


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
    record_id = None
    timestamp = None
    try:
        conn = get_connection()
        try:
            cursor = conn.execute(
                "INSERT INTO telemetry (subject, payload, source) VALUES (?, ?, ?)",
                (subject, data, source),
            )
            conn.commit()
            record_id = cursor.lastrowid
            row = conn.execute(
                "SELECT timestamp FROM telemetry WHERE id = ?", (record_id,)
            ).fetchone()
            if row:
                timestamp = row["timestamp"]
            logger.info("Telemetry stored in DB: subject=%s id=%s", subject, record_id)
        finally:
            conn.close()
    except Exception as e:
        logger.error("Failed to store telemetry in DB: %s", e)

    # Broadcast to WebSocket clients in real-time
    ws_message = {
        "type": "telemetry",
        "id": record_id,
        "subject": subject,
        "payload": data,
        "source": source,
        "timestamp": timestamp,
    }
    await _broadcast_to_ws(ws_message)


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


async def publish_message(subject: str, payload: str, timeout: float = 5.0) -> bool:
    """Publish a message to a NATS subject with timeout handling.

    Args:
        subject: NATS subject to publish to.
        payload: Message payload string.
        timeout: Timeout in seconds for the publish+flush operation (default 5s).

    Returns:
        True if published successfully, False otherwise.

    Raises:
        asyncio.TimeoutError: If the operation exceeds the timeout.
    """
    global _nc

    if not _nc or not _nc.is_connected:
        logger.warning("NATS not connected, cannot publish to %s", subject)
        return False

    try:
        await asyncio.wait_for(
            _publish_with_flush(_nc, subject, payload),
            timeout=timeout,
        )
        logger.info("Published to NATS: subject=%s", subject)
        return True
    except asyncio.TimeoutError:
        logger.error("NATS publish timed out after %.1fs: subject=%s", timeout, subject)
        raise
    except Exception as e:
        logger.error("Failed to publish to NATS: %s", e)
        return False


async def _publish_with_flush(nc, subject: str, payload: str):
    """Internal helper: publish and flush as a single awaitable."""
    await nc.publish(subject, payload.encode("utf-8"))
    await nc.flush()


def is_connected() -> bool:
    """Check if NATS connection is active."""
    return _nc is not None and _nc.is_connected
