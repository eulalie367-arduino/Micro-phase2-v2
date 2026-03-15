# TensorRT Edge-LLM

**Rank:** 1 — Leader for Jetson AGX Orin inference
**Release:** JetPack 7.1 (January 2026) — replaces TensorRT-LLM as primary edge SDK

## Cutting-Edge Features
- **EAGLE-3 speculative decoding**: multi-token prediction, reduces autoregressive decode bottleneck on Orin
- **NVFP4 quantization**: Blackwell-class FP4 precision — dramatically reduces model memory footprint on Orin's 64 GB unified memory
- **Chunked prefill**: splits long-context prefill for real-time latency targets
- **C++ SDK** (not Python): eliminates GIL contention and GC pauses — critical for real-time inference loops
- **KV Cache Reuse API** (TensorRT 10.15.1): efficient reuse across requests for session-persistent inference
- **IAttention API**: fused attention operator for transformer models
- **Built-in RoPE Support**: `RotaryEmbedding` API layer

## Benchmarks
Best inference latency and throughput on Jetson vs ONNX Runtime and PyTorch baseline.
DeepStream + TensorRT achieves real-time multi-stream processing up to 4K.

## Acropolis Relevance
Primary inference choice for Phase 3/4. TensorRT-LLM v0.12.0-jetson supports AGX Orin specifically.
NVFP4 quantization is the key for fitting large RL policy networks in edge memory.
