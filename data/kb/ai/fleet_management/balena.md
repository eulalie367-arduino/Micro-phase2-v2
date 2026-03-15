# Balena

**Rank:** 1 — Leader for Acropolis fleet management
**Investment:** Strategic growth round (January 2026) focused on Edge AI and security compliance

## Capabilities
- **178 device types**: Jetson AGX Orin, Orange Pi, Khadas VIM4, ARM SBCs — all supported
- **Container-based OTA updates** with delta compression — bandwidth-efficient for edge deployments
- **SBOM tracking and CRA compliance**: EU Cyber Resilience Act compliance per device
- **Balena Supervisor**: per-device container lifecycle manager, operates offline-first
- **Multi-container apps**: each Acropolis microservice as a separate container in a single fleet app
- **Fleet variables & per-device overrides**: different env vars per device type (different Neo4j endpoints)

## Gap
Does NOT manage bare-metal ESP32 firmware. ESP32-S3 nodes still require separate OTA:
- ESP-IDF OTA partition scheme, or
- AWS IoT Jobs for firmware delivery

## Acropolis Relevance
Manages gateway/hub tier (Orange Pi, Khadas, Jetson) as a unified fleet with container OTA.
SBOM tracking future-proofs for compliance requirements.
