# ONNX Runtime

**Rank:** 2 — Cross-platform bridge for Orange Pi + Khadas VIM4
**Latest stable:** v1.23.2 (October 2025), v1.24 scheduled January 2026

## Cutting-Edge Features
- **QNN Execution Provider** (ARM64x): targets Mali GPU in Orange Pi 5 Plus (RK3588) and Khadas VIM4 ARM-native inference
- **CUDA 12.x default** in PyPI packages since v1.19
- **MatMulNBits**: 8-bit weight-only quantization for memory-constrained edge inference
- **Multi-EP fallback**: single codebase runs TensorRT EP on Jetson and QNN EP on Orange Pi — exactly what Acropolis heterogeneous pipeline requires

## CRITICAL: Google Coral / PyCoral
**pycoral repository was ARCHIVED July 3, 2025 — read-only, no longer maintained.**
PyCoral is Python 3.9-only. For Coral USB accelerators:
- Use raw `libedgetpu` C++ API directly
- Monitor ONNX Runtime for upcoming Edge TPU EP
- Do NOT build new Acropolis code on PyCoral

## Acropolis Relevance
One codebase for all non-Jetson inference. QNN EP ARM64x is the key unlock for
Orange Pi and Khadas without NVIDIA-specific tooling.
