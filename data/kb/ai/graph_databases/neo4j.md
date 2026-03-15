# Neo4j

**Rank:** 1 — Incumbent, current Acropolis stack
**Version:** 2026.x LTS / 5.x series (active LTS)

## Cutting-Edge Features (Early 2026)
- **Native vector index (HNSW)** (Neo4j 2026.01): multi-label, multi-relationship-type, additional property filtering directly in index definition — topology queries + semantic device embedding similarity in a single Cypher statement
- **Cypher AI Procedures** (December 2025): `apoc.ai.*` style procedures integrated natively — call LLMs directly from Cypher for automated device classification and GraphRAG enrichment
- **Graph Data Science (GDS)**: in-memory projected graph with centrality, community detection, similarity algorithms, ML pipelines
  - Identify hub nodes (most-connected gateways)
  - Detect community clusters of devices
  - Write computed features as node properties for downstream RL policy
- **v5 LTS designation**: multi-year production stability

## Acropolis Relevance
Mature ecosystem, stable for current device count. GDS feature extraction pipeline
feeds RL policy with graph-derived device features (centrality, cluster membership).
Cypher AI procedures enable LLM-assisted anomaly detection on topology.
