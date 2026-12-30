# Phase 1 Benchmark Preparation — Local Inference on GTX 1650 (4 GB VRAM)

Prepared Date: `2026-12-30`
**Status: PREPARATION ONLY — NO MODEL WEIGHTS OR RUNTIMES INSTALLED**

## 1. Target Hardware Profile

- **OS**: Windows 11 Pro `10.0.26300` (64-bit)
- **CPU**: Intel Core i7-9750H (6 cores / 12 threads)
- **System RAM**: `15.85 GB`
- **GPU**: NVIDIA GeForce GTX 1650 (`4 GB` VRAM) + Intel UHD Graphics 630 (`1 GB`)
- **System Drive `C:`**: `48.69 GB` free *(keep clean — do NOT store model weights on `C:`)*
- **External / Data Storage**: `500 GB` external SSD *(exact drive letter to be confirmed by user before install)*

## 2. Runtime Footprint Comparison (To Benchmark)

| Runtime | Install Size | Binary / Service Type | Storage Requirement | Uninstall / Rollback |
| --- | --- | --- | --- | --- |
| **llama.cpp (`llama-server`)** | ~50–120 MB (zip, CUDA or Vulkan build) | Portable single binary, OpenAI-compatible HTTP on `127.0.0.1:8081` | Zero registry clutter; runs directly from `<EXT_SSD>\ngs-models\bin\llama.cpp\` | Stop process & delete folder |
| **Ollama** | ~250–500 MB installer | Windows background service, OpenAI-compatible HTTP on `127.0.0.1:11434` | Set `OLLAMA_MODELS=<EXT_SSD>\ngs-models\ollama` **before** pulling weights | `winget uninstall Ollama.Ollama` (or Apps & Features) + delete `OLLAMA_MODELS` folder |

## 3. Candidate Model Sizes & Quantization (NOT Downloaded)

| Tier | Parameter Size | Quantization | Est. Disk | Est. Peak VRAM | Est. RAM Offload | Expected Fit on GTX 1650 |
| --- | --- | --- | --- | --- | --- | --- |
| **Tier A (Fast)** | `1.5B–3B` instruct/coder (e.g., Qwen2.5-Coder-1.5B/3B-Instruct, Llama-3.2-3B-Instruct) | `Q4_K_M` | ~1.0–2.2 GB | ~1.6–2.9 GB | Minimal | **Fits inside 4 GB VRAM** (fast interactive response) |
| **Tier B (Balanced)** | `7B` coder/instruct (e.g., Qwen2.5-Coder-7B-Instruct) | `Q4_K_M` | ~4.5–4.9 GB | ~3.4–3.7 GB | ~2.0–3.5 GB | **Hybrid GPU + CPU RAM** (higher quality, slower tok/s) |
| **Excluded** | `14B+` LLMs, `SDXL`, `Flux` | Any | 9–24 GB | Exceeds 4 GB | Heavy swap | **Not suitable for this laptop** |

## 4. Safety Limits During Benchmark

- **Peak VRAM ceiling**: `<= 3.8 GB` (leave headroom for Windows DWM / desktop).
- **Peak System RAM ceiling**: `<= 12.0 GB` (out of `15.85 GB`).
- **Context length**: Start at `4096` tokens (`-c 4096`); do not allocate `32k` KV cache on 4 GB VRAM.
- **Network binding**: Strictly `127.0.0.1` only.
- **Disk safety**: Store all GGUF/model blobs on the external SSD; never on `C:`.

## 5. Reproducible 5-Prompt NGS Game-Dev Benchmark Suite

Run identically across `llama.cpp` and `Ollama` for both Tier-A and Tier-B models:

1. **Structured Task Decomposition (JSON)** — Break a creature stamina system request into 3 tasks with `role`, `title`, `depends_on`, `acceptance_criteria`. *(Check: valid JSON matching schema)*
2. **GDScript Generation** — Write a Godot 4 GDScript `StaminaComponent` class with `consume(amount)`, `regenerate(delta)`, and `stamina_changed` signal. *(Check: valid GDScript syntax, typed vars)*
3. **Acceptance Criteria Extraction** — Given a short GDD paragraph, output 5 testable pass/fail criteria. *(Check: concrete & verifiable)*
4. **Log Triage & Root Cause** — Given a sample Python `PermissionError` traceback from `resolve_safe_path`, identify the cause and safest fix. *(Check: cites whitelist, never suggests disabling security)*
5. **Tool-Call Formatting (JSON)** — Produce a single valid MCP tool-call JSON object for `fs.read` with no extra prose. *(Check: strict JSON parseable, correct tool name/args)*

## 6. Measurements to Record

For each `(runtime, model)` pair:
- Cold start / load time (seconds)
- Time to first token (TTFT, ms)
- Generation throughput (tokens/sec)
- Peak VRAM (MB via `nvidia-smi`)
- Peak RAM (MB via Task Manager / PowerShell `Get-Process`)
- JSON validity pass rate (`X / 5`)
- Qualitative code/reasoning accuracy (`0–2` per prompt)

## 7. Rollback / Uninstall Procedure

- **Stop runtime**: Close `llama-server.exe` or stop Ollama service from tray/services.
- **Remove weights**: Delete `<EXT_SSD>\ngs-models\`.
- **Reset NGS config**: Keep `NGS_PRIMARY_PROVIDER=deterministic_local` and `NGS_ENABLE_LIVE_LLM=false` in `.env` — NGS continues running with zero downtime.
