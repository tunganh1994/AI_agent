# NGS POC-001 Report — Charizard (MONSTERBOUND Style)

Date: `2026-12-31` · Branch: `fix/live-llm-pipeline`
**POC Verdict: `BLOCKED / NOT COMPLETE` — Honest Local Prerequisite Blocker (NO fake image, animation, or Godot pass claimed)**

## 1. Capability Status Matrix

| Capability | Status | Evidence / Blocker |
| --- | --- | --- |
| Reference & Style Audit (`MONSTERBOUND_VISUAL_STYLE_GUIDE.md`, master refs, registries) | `IMPLEMENTED & VERIFIED` | Read directly from `D:\MONSTERBOUND_project\docs\art\`. Mandatory 5/5 SHA-256 manifest verified. |
| Visual Brief & Provenance (`brief.json`) | `IMPLEMENTED & VERIFIED` | `game-workspace/MONSTERBOUND/poc/POC-001_CHARIZARD/brief.json` |
| Local `ComfyUILocalProvider` Adapter (`/system_stats`, `/prompt`, `/history`, `/view`) | `IMPLEMENTED & VERIFIED` | `tools/asset-tools/ngs_graphics/comfyui_provider.py` — verified against loopback mock HTTP server (`test_comfyui_provider.py`). Real probe to `127.0.0.1:8188` truthfully returns `UNAVAILABLE`. |
| Real Local Generative Image Production (Charizard PNG) | `BLOCKED / NOT AVAILABLE` | **ComfyUI is NOT installed** locally (`D:\ComfyUI`, `C:\ComfyUI`, `D:\NexusGameStudio\Active\Runtime\ComfyUI` absent; port `8188` closed) and **no SD 1.5 anime checkpoint (`.safetensors`)** is present on disk. No remote fallback was used. |
| Transparent Cutout / Alpha Refinement | `IMPLEMENTED BUT NOT VERIFIED` | Deterministic PNG decode/encode/outline/compositing ready in `studio_ops.py`; awaiting real generative source Charizard PNG. |
| AI-Generated Idle / Attack Animation | `BLOCKED / NOT AVAILABLE` | No live `AnimationGenerationProvider` (AnimateDiff / ToonCrafter / Spine) installed. Deterministic bobbing in `studio_ops.py` is **not** reported as AI-generated animation. |
| Godot 4 Test Scene & Artifacts | `IMPLEMENTED BUT NOT VERIFIED` | Created `godot_test_scene/charizard_poc_test.tscn` + `play_idle.gd`. **Godot 4.x is NOT installed locally** (`D:\Godot`, `C:\Godot`, PATH missing), so runtime playback could not be tested. |

## 2. Actual Hardware Telemetry (Measured `2026-12-31`)

- **OS**: Windows 11 Pro (`10.0.26300`, 64-bit)
- **CPU**: Intel Core i7-9750H (6 cores / 12 threads)
- **RAM**: `15.85 GB`
- **GPU**: `NVIDIA GeForce GTX 1650` — **`0 MiB` used / `3935 MiB` free / `4096 MiB` total**
- **Storage `D:`**: **`96.98 GB` free** / `44.62 GB` used (plenty of room for ComfyUI + SD 1.5 checkpoint)
- **Local Ports**: `8188` (`False`), `7860` (`False`), `8080` (`False`), `11434` (`False`)

## 3. MONSTERBOUND Governance & `STYLE-11` Note

- All POC deliverables live in isolated `game-workspace/MONSTERBOUND/poc/POC-001_CHARIZARD/` (zero writes to `D:\MONSTERBOUND_project` or `approved/`).
- **Important Conflict Flag**: `MONSTERBOUND_VISUAL_STYLE_GUIDE.md` section `1.3` explicitly flags third-party Pokémon motifs (`STYLE-11`). Charizard is prepared strictly as a **POC-001 style-reconstruction benchmark** per user request, not as a production asset for `approved/`.

## 4. Exact Deliverables Created

- `tools/asset-tools/ngs_graphics/comfyui_provider.py` — real HTTP provider adapter with truthful states (`AVAILABLE`, `UNAVAILABLE`, `NOT_CONFIGURED`, `FAILED`)
- `tests/test_comfyui_provider.py` — unit & loopback HTTP integration tests
- `game-workspace/MONSTERBOUND/poc/POC-001_CHARIZARD/brief.json`
- `game-workspace/MONSTERBOUND/poc/POC-001_CHARIZARD/comfyui_workflow_lowvram.json` (tuned for GTX 1650 `--lowvram --fp16-vae`, `512x768`, SD 1.5)
- `game-workspace/MONSTERBOUND/poc/POC-001_CHARIZARD/godot_test_scene/charizard_poc_test.tscn`
- `game-workspace/MONSTERBOUND/poc/POC-001_CHARIZARD/godot_test_scene/play_idle.gd`

## 5. Minimum Prerequisites to Complete Live POC-001 Execution

1. **Install ComfyUI** under `D:\NexusGameStudio\Active\Runtime\ComfyUI\` (portable Windows CUDA build) and launch with:
   `--listen 127.0.0.1 --port 8188 --lowvram --fp16-vae`
2. **Download one verified SD 1.5 anime/cel-shaded checkpoint** (~2.0 GB `.safetensors`, **not** SDXL/Flux on 4 GB VRAM) and set `NGS_COMFYUI_CHECKPOINT=<filename>.safetensors`.
3. **Install Godot 4.x** (portable zip is ~120 MB) to open `godot_test_scene/charizard_poc_test.tscn` and verify live `AnimatedSprite2D` playback.
