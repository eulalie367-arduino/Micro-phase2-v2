# Linkerd

**Rank:** 2 — Lightweight alternative, best for non-K8s node mesh expansion
**Version:** 2.18 (April 23, 2025); edge releases near-weekly (latest edge-26.3.1)

## Advantages
- **Rust micro-proxy** (not Envoy): 25–50 GB less RAM than Istio in 500-service cluster
- **SPIFFE/SPIRE native** (since 2.15): SPIFFE IDs for non-Kubernetes workloads (VMs, physical machines)
- **Mesh expansion**: VMs and physical machines included with uniform mTLS
- **mTLS AES preference**: prefers AES-GCM over ChaCha20 — hardware AES on ARM Cortex-A76 (Orange Pi RK3588) makes this faster in practice
- **Windows mesh expansion** via named pipe for SPIRE

## When to Choose Linkerd Over Cilium for Acropolis
- Service mesh must extend to non-Kubernetes bare-metal nodes (Orange Pi without K3s)
- SPIFFE mesh expansion needed for physical machines — more mature than Cilium ztunnel beta
- Memory is the primary constraint
- Non-K8s workloads need the same mTLS guarantees as containerized services
