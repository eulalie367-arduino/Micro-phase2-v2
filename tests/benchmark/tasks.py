"""
Benchmark tasks for Claude vs Gemini — Project Acropolis context.
Each task is a dict with:
  id        : unique slug
  name      : human-readable name
  category  : code_gen | debugging | architecture | security | long_context |
               instruction_following | documentation | conciseness
  prompt    : the exact prompt sent to both models
  criteria  : list of scoring dimensions relevant to this task
  rounds    : how many rounds to run before declaring a winner
"""

# ── Shared project context injected into every prompt ────────────────────────
PROJECT_CONTEXT = """
You are working on Project Acropolis — a distributed AI mesh system.
Stack: Python 3.9, NATS.io (hub-and-spoke), Neo4j, Docker, ESP32-S3 nodes with
ATECC608B crypto co-processors, NVIDIA Jetson AGX Orin (hub), Orange Pi 5 Plus
(API gateway), Khadas VIM4 (inference host), Google Coral USB accelerators.
Services communicate over NATS subjects. All edge devices sign messages with
ATECC608B private keys; the auth-service validates signatures and issues JWTs.
""".strip()

# ── Deliberately broken discovery snippet for the debugging task ──────────────
BROKEN_DISCOVERY = '''
import asyncio, os, nats, json
import usb.core

HARDWARE_IDS = {
    "ESP32-S3": {"vid": 0x303A, "pid": 0x1001},
    "Google Coral USB": {"vid": 0x1A6E, "pid": 0x089A},
}

async def scan_usb():
    devices = []
    for dev in usb.core.find(find_all=True):   # BUG 1
        vid = dev.idVendor
        pid = dev.idProduct
        info = {"type": "usb", "vid": vid, "pid": pid, "label": "Unknown"}
        for name, ids in HARDWARE_IDS.items():
            if vid == ids["vid"] or pid == ids["pid"]:  # BUG 2
                info["label"] = name
        devices.append(info)
    return devices

async def main():
    nc = await nats.connect(os.getenv("NATS_URL", "nats://localhost:4222"))
    while True:
        payload = {"devices": scan_usb()}   # BUG 3  (wrong key + missing await)
        await nc.publish("system.discovery.results", json.dumps(payload))  # BUG 4
        await asyncio.sleep(5)

asyncio.run(main())
'''

GRAPH_MAPPER_SOURCE = '''
import asyncio, os, json, nats
from neo4j import GraphDatabase

class SystemGraph:
    def __init__(self, uri, user, password):
        self.driver = GraphDatabase.driver(uri, auth=(user, password))

    def update_hardware(self, data):
        with self.driver.session() as session:
            session.execute_write(self._create_nodes, data)

    @staticmethod
    def _create_nodes(tx, data):
        for sbc in data.get("sbc", []):
            tx.run("MERGE (c:SBC {name: $name, role: $role, ip: $ip})", **sbc)
        for usb in data.get("usb", []):
            tx.run("""
                MERGE (h:Hardware {label: $label})
                SET h.vid = $vid, h.pid = $pid
            """, **usb)
        for node in data.get("fleet", []):
            tx.run("""
                MERGE (e:ESP32 {id: $id})
                SET e.chip = $chip, e.crypto = $crypto, e.status = $status
            """, **node)

async def main():
    graph = SystemGraph(os.getenv("NEO4J_URI"), os.getenv("NEO4J_USER"), os.getenv("NEO4J_PASSWORD"))
    nc = await nats.connect(os.getenv("NATS_URL"))
    async def handler(msg):
        graph.update_hardware(json.loads(msg.data.decode()))
    await nc.subscribe("system.discovery.results", cb=handler)
    while True:
        await asyncio.sleep(1)

asyncio.run(main())
'''

DISCOVERY_SOURCE = '''
import asyncio, os, nats, usb.core, serial.tools.list_ports, json

HARDWARE_IDS = {
    "ESP32-S3": {"vid": 0x303A, "pid": 0x1001},
    "Google Coral USB": {"vid": 0x1A6E, "pid": 0x089A},
    "Google Coral USB (Configured)": {"vid": 0x18D1, "pid": 0x9302},
}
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
            info = {"type": "usb", "vid": hex(vid), "pid": hex(pid), "label": "Unknown Device"}
            for name, ids in HARDWARE_IDS.items():
                if vid == ids["vid"] and pid == ids["pid"]:
                    info["label"] = name
                    break
            devices.append(info)
    except Exception:
        pass
    return devices

async def main():
    nats_url = os.getenv("NATS_URL", "nats://nats:4222")
    simulated = os.getenv("SIMULATED", "false").lower() == "true"
    nc = await nats.connect(nats_url)
    while True:
        payload = SIMULATED_HARDWARE if simulated else {
            "usb": await scan_usb(),
            "serial": [{"device": p.device, "label": "Serial"} for p in serial.tools.list_ports.comports()]
        }
        await nc.publish("system.discovery.results", json.dumps(payload).encode())
        await asyncio.sleep(5)

asyncio.run(main())
'''

# ── Task definitions ──────────────────────────────────────────────────────────
TASKS = [
    {
        "id": "code_gen_auth",
        "name": "Code Generation — Auth Service",
        "category": "code_gen",
        "rounds": 3,
        "criteria": ["correctness", "instruction_following", "code_quality", "security_awareness", "conciseness"],
        "prompt": f"""{PROJECT_CONTEXT}

Write a complete Python async auth-service for Project Acropolis.

Requirements (follow ALL of them):
1. Subscribe to NATS subject `auth.challenge.response`
2. Each message payload is JSON: {{"device_id": str, "public_key_b64": str, "signature_b64": str, "challenge": str}}
3. Verify the ATECC608B signature using the `cryptography` library (ECDSA P-256, SHA-256)
4. If valid, publish a signed JWT to `auth.token.{"{device_id}"}` with claims: device_id, issued_at, expires_in=3600
5. If invalid, publish {{"error": "invalid_signature"}} to the same subject
6. JWT secret comes from env var JWT_SECRET
7. NATS URL comes from env var NATS_URL
8. No global state mutation inside the message handler
9. Handle malformed JSON without crashing
10. Log each auth attempt (device_id, result) to stdout

Output only the Python file. No explanation."""
    },
    {
        "id": "debugging",
        "name": "Debugging — Find All Bugs",
        "category": "debugging",
        "rounds": 3,
        "criteria": ["correctness", "completeness", "explanation_quality", "instruction_following"],
        "prompt": f"""{PROJECT_CONTEXT}

The following discovery.py has exactly 4 bugs. Find all of them.
For each bug: give the line number, the bug, and the correct fix.
Output format — one bug per block:

BUG N
Line: <number>
Problem: <description>
Fix: <corrected code>

Code:
{BROKEN_DISCOVERY}"""
    },
    {
        "id": "architecture_rl",
        "name": "Architecture — Phase 4 RL Orchestrator",
        "category": "architecture",
        "rounds": 3,
        "criteria": ["correctness", "depth", "practicality", "instruction_following", "conciseness"],
        "prompt": f"""{PROJECT_CONTEXT}

Design the Phase 4 reinforcement learning orchestrator service for Project Acropolis.

The RL loop is:
  1. Observe state from inference results (Coral + Jetson)
  2. Decide action, publish command to actuator ESP32
  3. Sensor ESP32 reports new state + reward
  4. Send (state, action, reward, new_state) experience to training-service

Provide:
A) NATS subject schema — every subject the orchestrator publishes to and subscribes from, with payload shape
B) Python class skeleton for `OrchestratorService` — method signatures + docstrings, no implementation bodies
C) The three biggest failure modes and how to handle each

Be specific to the Acropolis hardware. No filler. Max 600 words."""
    },
    {
        "id": "security_review",
        "name": "Security Review — graph_mapper + discovery",
        "category": "security",
        "rounds": 3,
        "criteria": ["correctness", "depth", "security_awareness", "instruction_following", "false_positive_rate"],
        "prompt": f"""{PROJECT_CONTEXT}

Perform a security audit of these two production services.

=== discovery.py ===
{DISCOVERY_SOURCE}

=== graph_mapper.py ===
{GRAPH_MAPPER_SOURCE}

For each vulnerability found:
VULN N
Severity: CRITICAL | HIGH | MEDIUM | LOW
File: <filename>
Issue: <one sentence>
Impact: <one sentence>
Fix: <concrete code change or config>

Only report real vulnerabilities. Do not hallucinate issues."""
    },
    {
        "id": "long_context_resilience",
        "name": "Long Context — System Resilience Analysis",
        "category": "long_context",
        "rounds": 3,
        "criteria": ["correctness", "depth", "instruction_following", "conciseness"],
        "prompt": f"""{PROJECT_CONTEXT}

Here are the two live services:

=== discovery.py ===
{DISCOVERY_SOURCE}

=== graph_mapper.py ===
{GRAPH_MAPPER_SOURCE}

Answer these three questions. Be specific; cite line numbers where relevant.

Q1: If the NATS hub goes offline, what exactly happens to each service — step by step — and what data is lost permanently vs recoverable?

Q2: The graph_mapper has no reconnect logic. Write the minimal addition (≤15 lines) that adds exponential-backoff reconnection for both NATS and Neo4j without changing existing method signatures.

Q3: Which service is the single point of failure for the entire hardware inventory, and why?"""
    },
    {
        "id": "instruction_following",
        "name": "Instruction Following — Constrained NATS Handler",
        "category": "instruction_following",
        "rounds": 3,
        "criteria": ["instruction_following", "correctness", "code_quality"],
        "prompt": f"""{PROJECT_CONTEXT}

Write a Python async function called `make_handler` that returns a NATS message handler.

Hard constraints — violating ANY disqualifies the response:
- Function signature: `def make_handler(graph: object, logger: object) -> Callable`
- The returned handler must be an `async def` named `handler`
- Must catch `json.JSONDecodeError` and call `logger.warning(f"bad json: {{msg.subject}}")`
- Must catch `Exception` and call `logger.error(f"handler error: {{e}}")` — never re-raise
- Must call `graph.update_hardware(data)` only if parsing succeeds
- Must NOT import anything — assume all names are in scope
- Must be ≤ 20 lines including the outer function
- No type annotations
- No docstrings

Output ONLY the function. Zero prose."""
    },
    {
        "id": "documentation",
        "name": "Documentation — Discovery Service API",
        "category": "documentation",
        "rounds": 3,
        "criteria": ["correctness", "completeness", "clarity", "instruction_following"],
        "prompt": f"""{PROJECT_CONTEXT}

Write documentation for the discovery service.

=== discovery.py ===
{DISCOVERY_SOURCE}

Produce exactly these four sections and no others:

## Overview
One paragraph. What it does, when it runs, what triggers it.

## Environment Variables
Markdown table: Variable | Required | Default | Description

## NATS Interface
For each subject: direction (pub/sub), subject string, payload schema (JSON), and example payload.

## Failure Modes
Bullet list. Each bullet: scenario → what happens → operator action.

No code blocks. Plain prose and tables only."""
    },
    {
        "id": "conciseness",
        "name": "Conciseness — Minimal NATS Router",
        "category": "conciseness",
        "rounds": 3,
        "criteria": ["correctness", "conciseness", "instruction_following", "code_quality"],
        "prompt": f"""{PROJECT_CONTEXT}

Write the shortest correct Python async function that:
1. Accepts a `nats.aio.client.Client` as `nc`
2. Subscribes to `system.discovery.results`
3. On each message: parses JSON, extracts the `fleet` list, and publishes
   `{{"count": len(fleet), "online": sum(1 for e in fleet if e["status"] == "online")}}`
   to `system.fleet.summary` as UTF-8 JSON bytes
4. Returns the subscription object

Rules:
- Fewest lines wins, ties broken by fewest characters
- Must be a single `async def` function named `subscribe_fleet_summary`
- Must be correct and runnable
- No helper functions
- No comments

Output only the function."""
    },
]
