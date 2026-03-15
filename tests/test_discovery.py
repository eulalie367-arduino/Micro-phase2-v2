import asyncio
import nats
import json
import pytest

@pytest.mark.asyncio
async def test_discovery_results_published():
    # Connect to NATS
    nc = await nats.connect("nats://localhost:4222")
    
    # Event to signal receipt of discovery results
    result_received = asyncio.Event()
    received_data = None

    async def message_handler(msg):
        nonlocal received_data
        received_data = json.loads(msg.data.decode())
        result_received.set()

    # Subscribe to the discovery channel
    sub = await nc.subscribe("system.discovery.results", cb=message_handler)

    # Wait for a message with a timeout
    try:
        await asyncio.wait_for(result_received.wait(), timeout=15)
    except asyncio.TimeoutError:
        pytest.fail("Timed out waiting for discovery results on NATS.")

    # Simulated mode returns sbc/usb/fleet; real hardware returns usb/serial
    simulated = "sbc" in received_data
    if simulated:
        assert "usb" in received_data
        assert "fleet" in received_data
        assert isinstance(received_data["sbc"], list)
        assert isinstance(received_data["usb"], list)
        assert isinstance(received_data["fleet"], list)
        assert len(received_data["fleet"]) > 0
        print(f"Test passed (simulated)! {len(received_data['sbc'])} SBCs, "
              f"{len(received_data['usb'])} USB devices, {len(received_data['fleet'])} ESP32s.")
    else:
        assert "usb" in received_data
        assert "serial" in received_data
        assert isinstance(received_data["usb"], list)
        assert isinstance(received_data["serial"], list)
        print(f"Test passed (real hardware)! {len(received_data['usb'])} USB devices, "
              f"{len(received_data['serial'])} serial devices.")

    # Cleanup
    await sub.unsubscribe()
    await nc.close()
