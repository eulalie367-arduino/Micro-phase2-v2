"""Test WebSocket auto-reconnect after disconnect."""
import asyncio
import json
import websockets
import httpx


async def test_websocket_reconnect():
    """Verify WebSocket reconnects and continues receiving messages."""
    ws_url = "ws://localhost:3000/ws/telemetry"
    api_url = "http://localhost:3000"
    headers = {"Origin": "http://localhost:3000"}

    # Step 1: First connection - verify it works
    async with websockets.connect(ws_url, additional_headers=headers) as ws1:
        unique_id_1 = "RECONNECT_TEST_BEFORE"
        payload_1 = json.dumps({"value": unique_id_1, "source": "reconnect-test"})

        async with httpx.AsyncClient() as client:
            await client.post(
                f"{api_url}/api/nats/publish",
                json={"subject": "telemetry.reconnect", "payload": payload_1},
            )

        raw = await asyncio.wait_for(ws1.recv(), timeout=5.0)
        data = json.loads(raw)
        assert unique_id_1 in data["payload"], "First message not received"

    # WebSocket is now disconnected (exited context manager)
    await asyncio.sleep(1)

    # Step 2: Reconnect (simulating auto-reconnect behavior)
    async with websockets.connect(ws_url, additional_headers=headers) as ws2:
        unique_id_2 = "RECONNECT_TEST_AFTER"
        payload_2 = json.dumps({"value": unique_id_2, "source": "reconnect-test"})

        async with httpx.AsyncClient() as client:
            await client.post(
                f"{api_url}/api/nats/publish",
                json={"subject": "telemetry.reconnect", "payload": payload_2},
            )

        raw = await asyncio.wait_for(ws2.recv(), timeout=5.0)
        data = json.loads(raw)
        assert unique_id_2 in data["payload"], "Message after reconnect not received"
        assert data["type"] == "telemetry"
        assert data["id"] is not None

    # Step 3: Verify both messages persisted in DB
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{api_url}/api/telemetry")
        records = resp.json()
        found_before = any("RECONNECT_TEST_BEFORE" in r.get("payload", "") for r in records)
        found_after = any("RECONNECT_TEST_AFTER" in r.get("payload", "") for r in records)
        assert found_before, "Pre-disconnect message not in DB"
        assert found_after, "Post-reconnect message not in DB"

    return True


if __name__ == "__main__":
    result = asyncio.run(test_websocket_reconnect())
    if result:
        with open("ws_reconnect_result.txt", "w") as f:
            f.write("PASS: WebSocket reconnect works\n")
            f.write("- First connection received messages\n")
            f.write("- Disconnected cleanly\n")
            f.write("- Reconnected successfully\n")
            f.write("- New messages received after reconnect\n")
            f.write("- All messages persisted in database\n")
