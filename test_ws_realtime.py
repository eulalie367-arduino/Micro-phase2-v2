"""Test WebSocket real-time streaming from NATS to frontend."""
import asyncio
import json
import websockets
import httpx


async def test_websocket_streaming():
    """Connect to WebSocket, publish via NATS, verify real-time delivery."""
    ws_url = "ws://localhost:3000/ws/telemetry"
    api_url = "http://localhost:3000"

    # Step 1: Connect to WebSocket (set origin to match server)
    headers = {"Origin": "http://localhost:3000"}
    async with websockets.connect(ws_url, additional_headers=headers) as ws:
        # Step 2: Publish a unique telemetry message via NATS
        unique_id = "WS_REALTIME_TEST_61"
        payload = json.dumps({"value": unique_id, "source": "ws-test-agent"})

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{api_url}/api/nats/publish",
                json={"subject": "telemetry.ws_test", "payload": payload},
            )
            resp.raise_for_status()

        # Step 3: Wait for WebSocket message (with timeout)
        try:
            raw = await asyncio.wait_for(ws.recv(), timeout=5.0)
            data = json.loads(raw)

            assert data["type"] == "telemetry", f"Expected type=telemetry, got {data['type']}"
            assert data["subject"] == "telemetry.ws_test", f"Wrong subject: {data['subject']}"
            assert unique_id in data["payload"], f"Payload missing unique_id"
            assert data["id"] is not None, "Missing record ID"
            assert data["timestamp"] is not None, "Missing timestamp"

            # Step 4: Verify keepalive works
            await ws.send("ping")
            pong = await asyncio.wait_for(ws.recv(), timeout=5.0)
            assert pong == "pong", f"Expected pong, got {pong}"

        except asyncio.TimeoutError:
            raise AssertionError("WebSocket did not receive message within 5s")

    # Step 5: Verify it was stored in DB too
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{api_url}/api/telemetry")
        records = resp.json()
        found = any(unique_id in r.get("payload", "") for r in records)
        assert found, "Telemetry not found in database"

    return True


if __name__ == "__main__":
    result = asyncio.run(test_websocket_streaming())
    if result:
        with open("ws_test_result.txt", "w") as f:
            f.write("PASS: WebSocket real-time streaming works end-to-end\n")
            f.write("- WebSocket connection established\n")
            f.write("- NATS message published via API\n")
            f.write("- Message received via WebSocket in real-time\n")
            f.write("- Keepalive ping/pong works\n")
            f.write("- Message persisted in database\n")
