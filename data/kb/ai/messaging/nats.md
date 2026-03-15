# NATS.io

**Rank:** 1 — Current leader for Acropolis
**Latest stable:** v2.12.x (Jepsen-validated correctness)

## NATS 2.11 Features
- **Per-Message TTL** (`Nats-TTL` header): individual message expiry independent of stream limits — useful for short-lived ESP32 sensor readings
- **Distributed Message Tracing** (`Nats-Trace-Dest`): traces traversal across gateways, leaf nodes, account boundaries — critical for hub-and-spoke debugging
- **Priority Groups on Pull Consumers**: regional-awareness, higher-priority workers drain first — models Jetson vs Orange Pi compute tiers
- **Consumer Pause API**: suspend delivery with heartbeats continuing — useful for power-cycling edge nodes
- **SparkplugB MQTT Compliance**: NBIRTH/NDEATH native support, MQTT bridge is first-class industrial IoT
- **Ingest Rate Limiting**: `max_buffered_size` (128 MB) and `max_buffered_msgs` (10,000) protect from ESP32 burst events

## NATS 2.12 Features
- **Atomic Batch Publish** (`AllowAtomicPublish`): N messages published atomically with per-message consistency — transactional sensor batch uploads
- **Distributed Counter CRDT** (`AllowMsgCounter`): increment/decrement counter semantics, mirrorable across sources — distributed state tracking without external consensus
- **Delayed Message Scheduling** (`AllowMsgSchedules`): schedule message publishing through stream config
- **Stream Promotion**: mirrors can be promoted to primary — disaster recovery if Orange Pi gateway fails
- **Strict Mode default**: invalid JetStream requests rejected at server level
- **Async flushing for replicated streams**: significant throughput boost

## Acropolis Relevance
Strongest fit. Leaf node topology mirrors hub-and-spoke exactly. JetStream KV store replaces Redis-style session cache. SparkplugB MQTT bridge lets ESP32 devices speak MQTT while hub sees NATS subjects.
