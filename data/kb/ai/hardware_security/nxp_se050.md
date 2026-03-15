# NXP EdgeLock SE050

**Rank:** 1 — Best ESP32-S3 upgrade path from ATECC608B
**Certification:** Common Criteria EAL 6+ (OS level) + FIPS 140-2

## Capabilities Beyond ATECC608B
- RSA up to 4096-bit + wider ECC curve support (Brainpool, Koblitz, not just P-256)
- AES-128/192/256 with full key management
- **Secure attestation via X.509 certificates** (AN13254 application note)
- **AWS IoT Greengrass integration** documented and validated
- I2C interface — drop-in compatible with ESP32-S3 pinout

## Post-Quantum Path
SE050 product family's successor (SE051) being engineered with PQC support.
Current SE050 covers the ECDSA P-256 window safely through at least 2030.

## Acropolis Relevance
Drop-in hardware upgrade if stronger attestation is needed (EAL 6+ vs ATECC608B's EAL2+).
Relevant for higher-assurance deployment tiers or compliance requirements.
