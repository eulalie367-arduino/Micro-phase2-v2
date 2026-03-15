# FalkorDB

**Rank:** 2 — High-performance challenger, future migration candidate
**Version:** v4.16.6 (March 13, 2026)
**Origin:** Only supported successor to RedisGraph (EOL January 2025)

## Architecture
- **GraphBLAS sparse matrix algebra**: relationships as sparse matrix multiplications — fundamentally different from Neo4j B-tree storage
- **Rust rewrite in progress**: next-gen engine expected to widen performance gap further
- **OpenCypher compatible**: Neo4j Cypher queries migrate with minimal changes

## Performance vs Neo4j
- **500x faster at p99 latency** for aggregate expansion operations
- **10x faster at p50**
- Sub-10ms query latency for production ML workloads

## Unique Features
- **Multi-graph / multi-tenant native**: 10,000+ isolated graphs, zero overhead — each Acropolis zone as a separate graph with cross-graph queries
- **GraphRAG-SDK**: built-in LLM integration and semantic graph queries
- **RedisGraph-compatible API**: Redis clients work unchanged

## When to Migrate from Neo4j
- Device topology grows to tens of thousands of nodes (many ESP32 deployments)
- RL loop requires sub-10ms graph queries for policy decisions
- Multi-zone isolation needed per deployment region
