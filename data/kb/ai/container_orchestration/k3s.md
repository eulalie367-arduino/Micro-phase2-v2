# K3s

**Rank:** 1 — Leader for Acropolis gateway/hub container orchestration
**Version:** v1.35.x (tracks Kubernetes 1.35.x); v1.33.x and v1.34.x as LTS tracks

## Specs
- **Binary size:** under 70 MB — bundles containerd, Flannel CNI, CoreDNS, Traefik, local storage
- **RAM minimum:** 512 MB vs 2 GB for vanilla Kubernetes
- **ARM64 and ARMv7 native binaries**: first-class support — runs on Orange Pi 5 Plus (RK3588, Cortex-A76) and Khadas VIM4 (Cortex-A73)
- **Patch release:** within 1 week of upstream Kubernetes; new minor within 30 days

## 2025 Benchmarks (Academic Study)
- Lowest resource consumption of all tested lightweight Kubernetes distributions
- K3s + ARM edge described as "the hottest true edge computing combination in 2025"
- Outperforms MicroK8s and MicroShift under heavy stress

## Acropolis Deployment Model
- K3s server: Jetson AGX Orin (hub)
- K3s workers: Orange Pi 5 Plus (gateway), Khadas VIM4 (inference)
- Deployed as Kubernetes manifests: NATS JetStream, Neo4j, Python microservices
- CNI: Cilium replaces Flannel for zero-trust mTLS between services
