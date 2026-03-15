# Post-Quantum Cryptography & DICE Architecture

## ST33KTPM-IDevID (Q1 2026 — Gateway Tier)
- Based on ST33KTPM2X: **first TPM certified to FIPS 140-3**
- **IDevID** (IEEE 802.1AR): factory-provisioned certificate-backed hardware identity
- Zero-touch provisioning via IDevID
- Targets gateway/server tier — Orange Pi 5 Plus, NOT ESP32
- Production volumes available 2026

## DICE Architecture (ESP32 Tier)
**Device Identifier Composition Engine** by TCG:
- Each firmware layer derives a unique CDI from hardware secret + measurement hash
- Implementable on ESP32-S3 + ATECC608B (ATECC provides hardware secret, DICE is the software layer)
- Android adopted DICE in AOSP; source published Q2/Q4 2026

## Post-Quantum Timeline
- **NIST FIPS-203 ML-KEM** (lattice key encapsulation) and **FIPS-204 ML-DSA** (lattice signatures) finalized August 2024
- Current ATECC608B and TPM 2.0 have **NO hardware support for ML-DSA**
- NIST IR 8547 deprecates quantum-vulnerable algorithms by 2035
- **Crypto Quantique**: first PQC IoT security platform compliant with NIST PQC standards

## Acropolis Action Items
1. Current ECDSA P-256 JWT pipeline is safe through at least 2030
2. **Abstract the signing primitive NOW** in provisioning-service to allow ML-DSA swap
3. Plan SE051 or ST33KTPM-IDevID evaluation for gateway tier by 2028
4. Implement DICE layered identity on ESP32 firmware for stronger boot attestation
