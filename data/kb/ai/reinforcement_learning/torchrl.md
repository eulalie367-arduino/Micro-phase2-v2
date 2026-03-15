# TorchRL

**Rank:** 2 — Research-cutting-edge alternative
**Version:** v0.11.1 (February 2026)

## Most Recent Advances
- **GRPO** (Group Relative Policy Optimization): same algorithm used in DeepSeek-R1 training
- **LLM API**: full post-training loop for LLMs, HuggingFace wrappers, vLLM integration with `AsyncVLLM` service
- **AsyncVLLM load balancing**: prefix-aware and KV-cache load balancing strategies
- **RayDataLoadingPrimer**: distributed data loading integrated with Ray — can feed into RLlib pipeline

## When to Use Over RLlib
- Implementing novel RL algorithms (e.g. custom graph-topology-aware policy)
- Research-oriented work where algorithmic currency matters more than ops maturity
- LLM-in-the-loop RL scenarios (GRPO for language-based reward modeling)

## Acropolis Relevance
Better choice for Phase 4 experimental work. Combine with RLlib for production deployment:
use TorchRL to prototype the graph-topology-aware policy, then export to RLlib for distributed training.
