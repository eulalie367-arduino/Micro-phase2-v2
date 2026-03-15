# Cilium

**Rank:** 1 — Leader (60%+ production Kubernetes market share)
**Version:** 1.19 (February 2026 — 10th anniversary release)

## Cutting-Edge Features in 1.19
- **Strict IPsec and WireGuard modes**: encryption shifts from best-effort to hard requirement — unencrypted inter-node traffic actively dropped; zero-trust enforcement
- **Ztunnel integration (beta)**: ambient mesh mode — transparent encryption and auth of TCP connections WITHOUT sidecar proxies; reduces resource overhead on ARM nodes
- **Hubble observability**: packet tracing via IP options, filtering by encryption status, drop events tagged with exact network policy cause
- **Sidecarless architecture**: eBPF handles L4 at kernel level; single per-node shared Envoy proxy handles L7 — no per-pod sidecar overhead

## Market Adoption
- 60%+ of production Kubernetes clusters
- 75%+ including managed (Azure CNI + Cilium, GKE Datapath V2)

## Acropolis-Specific Value
- Cilium + K3s is the canonical modern edge stack
- ATECC608B JWT device identities map to `CiliumNetworkPolicy` resources — only authenticated devices can reach specific microservices
- Hubble mesh telemetry feeds into RL loop as additional signal
- Strict WireGuard mode enforces zero-trust at network layer
