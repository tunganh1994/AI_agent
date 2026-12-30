# Model Independence Strategy

Status: **Strategy & Benchmark Plan (`2026-12-30`)**
Target Hardware: **Windows 11 Pro · 16 GB RAM · NVIDIA GTX 1650 (4 GB VRAM) · 500 GB External SSD**

## 1. Investigation of `192.168.50.222:8317`

### Evidence Collected
- **Where it came from**: Defined only as a test endpoint reference in the initial project directive, then temporarily placed as `default_base_url` in `config/models.yaml` and `NGS_PRIMARY_BASE_URL` in `.env.example`. As of commit `93fc2a4`, it has been demoted to `optional_remote_openai_compatible` using `NGS_REMOTE_OPENAI_BASE_URL` / `NGS_REMOTE_OPENAI_API_KEY`, and `default_provider` is `deterministic_local`.
- **Code coupling**: `services/model-gateway/ngs_gateway/gateway.py` does **not** hardcode this IP or port anywhere in Python code.
- **Network probe (verified)**:
  - TCP `192.168.50.222:8317`: **Reachable (`True`)**.
  - HTTP `GET /v1/models`: **`401 Unauthorized`** (requires Bearer API key).
- **Unknowns (cannot verify locally)**: What server software runs on `192.168.50.222:8317` (e.g., LiteLLM, proxy gateway, CLI wrapper, self-hosted inference), which models are actually served, and whether `gpt-image-2.6` supports `/v1/images/generations` or `/v1/chat/completions`.

### Architectural Decision
- **`192.168.50.222:8317` is strictly OPTIONAL.** It must never be a mandatory runtime dependency for NGS.
- Any remote self-hosted endpoint must pass a **live authenticated capability probe** before any model on it is marked `verified` for `text_reasoning`, `coding`, `vision`, or `image_generation`.

## 2. Capability Separation Matrix

Every model entry in the Model Intelligence Registry must declare **verified** capabilities separately:

| Capability | Purpose in NGS | Can Be Handled by GTX 1650 (4 GB) Locally? | Optional Escalation |
| --- | --- | --- | --- |
| `fast_classify` | Routing, tagging, JSON extraction, triage | **Yes** — 1B–3B quantized SLM (Q4_K_M) | Remote / Cloud cheap tier |
| `text_reasoning` | Planning, GDD/TDD drafting, design review | **Limited** — 3B–4B Q4_K_M (moderate quality, slow CPU offload for 7B–8B) | Optional self-hosted GPU / Cloud |
| `coding` | GDScript / Python / TS helper edits, unit test drafting | **Limited** — 3B–7B Coder Q4_K_M (7B uses hybrid GPU+RAM offload) | Optional self-hosted GPU / Cloud |
| `vision` | Screenshot / sprite visual QA | **Very Limited** — tiny VLMs only; slow | Optional self-hosted GPU / Cloud |
| `image_generation` | Concept art, textures, sprites | **Poor on 4 GB VRAM** (CPU/low-VRAM SD1.5 slow; SDXL/Flux impractical) | Optional dedicated GPU server / Cloud |
| `deterministic` | Schema checks, SHA-256, file stats, DAG rules, test execution | **Yes (Instant, Zero Cost, 100% Reliable)** | N/A — always preferred over LLM |

## 3. Compatible Local Inference Options (Research — NOT Installed Yet)

Per hardware constraints (**16 GB system RAM, GTX 1650 4 GB VRAM**), **do not install any model yet**. Evaluate in a controlled benchmark first:

| Option | Runtime Footprint | Windows 11 GTX 1650 Fit | Pros | Cons |
| --- | --- | --- | --- | --- |
| **llama.cpp (`llama-server`)** | Single native binary (~50 MB), OpenAI-compatible HTTP | **Best fit** — explicit `--n-gpu-layers` control, zero Python bloat | Exact VRAM control, low overhead, portable to external SSD | Manual model management |
| **Ollama** | Lightweight service (~100–200 MB), OpenAI-compatible HTTP | **Good fit** — easy pull/tag/unload | Fast DX, simple model switching | Less fine-grained layer tuning |
| **ONNX Runtime (already installed in global Python)** | Lightweight CPU/DirectML | Useful for tiny classifiers/embeddings only | Already present | Not ideal for general chat/code LLMs |
| **vLLM / PyTorch Transformers** | Multi-GB CUDA/Python stack | **Poor fit** on Windows + 4 GB VRAM | High throughput on datacenter GPUs | Heavy, poor Windows GTX 1650 fit |

### Candidate Model Sizes to Benchmark (NOT Installed)
- **Tier A — Fast Local (fits fully in 4 GB VRAM at Q4_K_M)**: `1.5B–3B` instruct/coder models (~1.0–2.2 GB VRAM).
- **Tier B — Balanced Local (partial GPU + 16 GB RAM offload)**: `7B` coder/instruct at Q4_K_M (~4.5–5.0 GB total memory; slower tokens/sec).
- **Not Recommended on This Laptop**: `14B+` LLMs, `SDXL` / `Flux` image generation.

## 4. Proposed Pre-Installation Benchmark Protocol

Before permanently adopting any local model in NGS:
1. Pick 1 runtime (`llama-server` or `Ollama`) stored on the **500 GB external SSD** so `C:` (48.69 GB free) stays clean.
2. Benchmark 1 Tier-A model (`~3B Q4_K_M`) and 1 Tier-B coder model (`~7B Q4_K_M`) on **5 NGS game-dev prompts**:
   - Structured JSON task decomposition
   - GDScript function generation + syntax validity
   - Acceptance-criteria checklist extraction
   - Defect triage from mock test log
   - Tool-call JSON argument formatting
3. Measure: cold load time, peak VRAM (`<= 3.8 GB`), peak RAM (`<= 12 GB`), tokens/sec, JSON validity rate, and deterministic test pass rate.
4. Only register the model as `verified_status: benchmarked_local` after it passes the benchmark.
