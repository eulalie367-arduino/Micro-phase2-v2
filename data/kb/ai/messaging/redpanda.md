# Redpanda

**Rank:** 2 — Runner-up (analytics workloads, not mesh backbone)
**Architecture:** Kafka-API-compatible, C++20, single binary, no ZooKeeper/JVM

## Cutting-Edge Features (2025-2026)
- **Agentic Data Plane** (February 2026): unified governance for AI agents, MCP servers, real-time enterprise data
- **Iceberg Topics GA**: Delta Lake-style changelog storage for long-term retention
- **Serverless on AWS/GCP GA**: 99.9% SLA, handles spikes to 100 MB/sec
- **Akamai Edge partnership** (December 2025): offered at edge PoPs for high-throughput edge streaming
- **Redpanda Connect** (built-in Benthos): MQTT as first-class citizen

## Why Not the Acropolis Leader
No native leaf node clustering, no built-in JetStream KV, no MQTT bridge as deep as NATS.
Better for analytics pipelines feeding the RL training service than for the mesh backbone.
