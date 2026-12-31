# Multi-Model Intelligence & Routing Report

Date: `2026-12-31` · Branch: `fix/live-llm-pipeline` (not merged into `develop` or `main`)

## 1. Architecture Components Status (Honest Classification)

| Component | Status | Location | Notes |
| --- | --- | --- | --- |
| **Model Registry** (`UnifiedModelRegistry`) | `IMPLEMENTED & VERIFIED` | `services/model-gateway/ngs_gateway/router.py` | Aggregates `config/models.yaml` providers, `local_model_registry` GGUF candidates, and `GraphicsProviderRegistry`. |
| **Capability Registry** (`CapabilityRegistry`) | `IMPLEMENTED & VERIFIED` | `services/model-gateway/ngs_gateway/router.py` | Maps canonical capabilities (`coding`, `image`, `vision`, `animation`, `reasoning`) to compatible models without hiding unavailable adapters. |
| **Model Router** (`ModelRouter`) | `IMPLEMENTED & VERIFIED` | `services/model-gateway/ngs_gateway/router.py` | Ranks by real vs template, quality score, stability, locality, latency; rejects unavailable adapters; tested via unit + `GET /api/models/router`. |
| **Resource Scheduler** (`ResourceScheduler`) | `IMPLEMENTED & VERIFIED` | `services/model-gateway/ngs_gateway/router.py` | Enforces GTX 1650 `4 GB VRAM` / `16 GB RAM` budgets with sequential unload → load. |
| **Hardware-Aware Local Selector** (`ModelSelector`) | `IMPLEMENTED & VERIFIED` | `services/model-gateway/ngs_gateway/selector.py` | Detects GPU VRAM + RAM, verifies SHA-256, checks license/source, filters by workload. |
| **Fallback Policy** | `IMPLEMENTED & VERIFIED` | `router.py` + `gateway.py` | Never silently replaces a failed real model with deterministic output; explicit `fallback_used` and `attempts[]` audit trail. |
| **Coding & Reasoning (Local `llama.cpp`)** | `IMPLEMENTED & VERIFIED` | `gateway.py` + `D:\NexusGameStudio\Active\Models\` | Tested against real `Qwen2.5-Coder-1.5B` (68–85 tok/s) and `3B` (39–47 tok/s). Note: both models have quality/security limits documented in [MODEL_COMPARISON_1.5B_VS_3B.md](MODEL_COMPARISON_1.5B_VS_3B.md). |
| **Coding & Reasoning (Remote OpenAI / `192.168.50.222:8317`)** | `IMPLEMENTED BUT NOT VERIFIED` | `gateway.py` | HTTP adapter implemented; no valid API key configured (`401 Unauthorized`). |
| **Anthropic / Gemini Adapters** | `BLOCKED / NOT AVAILABLE` | `config/models.yaml` | Config-only entries; no native HTTP invocation adapter implemented. |
| **Image Generation & Editing (Generative AI)** | `INTERFACE ONLY` | `tools/asset-tools/ngs_graphics/providers.py` | Abstract interface + `Unconfigured*` stub; no live generative provider connected. *(Deterministic cel-shading/compositing in `studio_ops.py` is real image processing, NOT generative AI.)* |
| **Vision QA (Generative VLM)** | `INTERFACE ONLY` | `tools/asset-tools/ngs_graphics/providers.py` | Abstract interface + `Unconfigured*` stub returning `passed=None`; deterministic PNG/JPEG/WebP checks are operational. |
| **Animation Generation (Generative AI)** | `INTERFACE ONLY` | `tools/asset-tools/ngs_graphics/providers.py` | Abstract interface + `Unconfigured*` stub. *(Deterministic idle bob + spritesheet packing + Godot 4 `.tres` in `studio_ops.py` is operational.)* |
| **Godot 4 In-Engine Playback** | `BLOCKED / NOT AVAILABLE` | `reconstruction.py` + `studio_ops.py` | `.tres` `SpriteFrames` generator works; Godot 4.x binary is not installed locally. |

## 2. Verification Evidence

- `.\.venv\Scripts\python.exe -m unittest tests/test_multi_model_router.py -v`: verifies registry, capability lookup, benchmark-based routing, sequential unload/load (`Image → Vision → Image (rev) → Animation → Vision QA`), transparent fallback denial, and authenticated `GET /api/models/router`.
- Full regression suite result recorded in handoff commit message.

## 3. MONSTERBOUND Constraints Preserved

- References indexed read-only in `game-workspace/MONSTERBOUND/references_manifest.json` (`MONSTERBOUND_VISUAL_STYLE_GUIDE.md`, `MASTER_CHARACTER_REFERENCE.png`, `MASTER_ENVIRONMENT_REFERENCE.png`, `CHARACTER_ASSET_REGISTRY.md`, `CREATURE_ASSET_REGISTRY.md`).
- Approved assets remain immutable (`APPROVED` overwrite/delete blocked with HTTP `409`).
- Reconstructs existing Pokémon identity into approved MONSTERBOUND style (`Cute Stylized Anime Fantasy`, `Cel Shading`, `HD-2D`) without rewriting G0/G1 modules.
