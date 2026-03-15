import asyncio
import os
import json
import nats
from neo4j import GraphDatabase

class SystemGraph:
    def __init__(self, uri, user, password):
        self.driver = GraphDatabase.driver(uri, auth=(user, password))

    def update_hardware(self, data):
        with self.driver.session() as session:
            session.execute_write(self._create_nodes, data)

    @staticmethod
    def _create_nodes(tx, data):
        # Map SBCs
        for sbc in data.get('sbc', []):
            tx.run("MERGE (c:SBC {name: $name, role: $role, ip: $ip})", **sbc)
        
        # Map USB Devices
        for usb in data.get('usb', []):
            tx.run("""
                MERGE (h:Hardware {label: $label}) 
                SET h.vid = $vid, h.pid = $pid
            """, **usb)

        # Map ESP32 Fleet
        for node in data.get('fleet', []):
            tx.run("""
                MERGE (e:ESP32 {id: $id})
                SET e.chip = $chip, e.crypto = $crypto, e.status = $status
            """, **node)

async def main():
    graph = SystemGraph(os.getenv("NEO4J_URI"), os.getenv("NEO4J_USER"), os.getenv("NEO4J_PASSWORD"))
    nc = await nats.connect(os.getenv("NATS_URL"))

    async def handler(msg):
        graph.update_hardware(json.loads(msg.data.decode()))
        print("Graph updated with full BOM hardware.")

    await nc.subscribe("system.discovery.results", cb=handler)
    while True:
        await asyncio.sleep(1)

if __name__ == "__main__":
    asyncio.run(main())
