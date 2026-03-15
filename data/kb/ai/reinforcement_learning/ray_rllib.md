# Ray RLlib

**Rank:** 1 — Leader for Acropolis RL pipeline
**Version:** Ray 2.54.0 (March 2026, active development)

## Cutting-Edge Features (New API Stack)
- **RLModule abstraction**: arbitrary neural architectures as first-class objects
- **EnvRunner actors**: distributed parallel environment stepping
- **Learner actors**: multi-GPU gradient computation, configurable GPU count (1.7x cost reduction demonstrated)
- **Multi-GPU DDP training**: combine different GPU types across Jetson / discrete GPU

## Multi-Agent RL (MARL) — Direct Acropolis Fit
- **Independent learning**: each agent trains own policy, treats others as environment
- **Collaborative**: shared or individual policy networks, shared value functions
- **Adversarial**: self-play and league-based self-play
- **Acropolis mapping**: Jetson = central coordinator, Orange Pi = gateway agent, Khadas = inference agent, ESP32 nodes = sensor agents

## Other Key Features
- **Offline RL via Ray Data**: behavior cloning pre-training from logged sensor data, then online fine-tuning with PPO — bootstraps RL from historical device telemetry
- **External TCP Environment Support**: simulators running independently connect via TCP, ONNX inference supported — enables external Acropolis topology simulation
- **Fault-tolerant training**: if Orange Pi drops, RLlib gracefully handles missing environment runner

## Acropolis Architecture Fit
Jetson AGX Orin runs RLlib training process. Distributed EnvRunner actors on Orange Pi and Khadas collect real device telemetry as environment observations.
