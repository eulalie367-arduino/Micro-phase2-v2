import asyncio
import os
import nats
import usb.core
import usb.util
import serial.tools.list_ports
import json

# Common USB IDs for Project Acropolis hardware
HARDWARE_IDS = {
    "ESP32-S3": {"vid": 0x303A, "pid": 0x1001},
    "Google Coral USB": {"vid": 0x1A6E, "pid": 0x089A},
    "Google Coral USB (Configured)": {"vid": 0x18D1, "pid": 0x9302},
}

# Accurate Simulation of the Acropolis BOM
SIMULATED_HARDWARE = {
    "sbc": [
        {"name": "NVIDIA Jetson AGX Orin", "role": "Hub / AI Brain", "ip": "192.168.10.20"},
        {"name": "Orange Pi 5 Plus", "role": "Web / API Gateway", "ip": "192.168.10.21"},
        {"name": "Khadas VIM4", "role": "Inference Host", "ip": "192.168.10.22"}
    ],
    "usb": [
        {"type": "usb", "label": "Google Coral USB Accelerator 01", "vid": "0x1a6e", "pid": "0x089a"},
        {"type": "usb", "label": "Google Coral USB Accelerator 02", "vid": "0x1a6e", "pid": "0x089a"},
        {"type": "usb", "label": "ESP32-S3 DevKit", "vid": "0x303a", "pid": "0x1001"}
    ],
    "fleet": [
        {"id": f"acropolis-esp32-{i:02d}", "chip": "ESP32-S3", "crypto": "ATECC608B", "status": "online"} 
        for i in range(1, 11)
    ]
}

async def scan_usb():
    devices = []
    try:
        for dev in usb.core.find(find_all=True):
            vid = dev.idVendor
            pid = dev.idProduct
            device_info = {"type": "usb", "vid": hex(vid), "pid": hex(pid), "label": "Unknown Device"}
            for name, ids in HARDWARE_IDS.items():
                if vid == ids["vid"] and pid == ids["pid"]:
                    device_info["label"] = name
                    break
            devices.append(device_info)
    except Exception: pass
    return devices

async def main():
    nats_url = os.getenv("NATS_URL", "nats://nats:4222")
    simulated = os.getenv("SIMULATED", "false").lower() == "true"
    
    nc = await nats.connect(nats_url)
    print(f"Connected to NATS (Simulated: {simulated})")

    while True:
        if simulated:
            payload = SIMULATED_HARDWARE
        else:
            payload = {
                "usb": await scan_usb(),
                "serial": [{"device": p.device, "label": "Serial"} for p in serial.tools.list_ports.comports()]
            }
        
        await nc.publish("system.discovery.results", json.dumps(payload).encode())
        print(f"Published hardware: {len(payload.get('sbc', []))} SBCs, {len(payload.get('fleet', []))} ESP32s.")
        await asyncio.sleep(5)

if __name__ == "__main__":
    asyncio.run(main())
