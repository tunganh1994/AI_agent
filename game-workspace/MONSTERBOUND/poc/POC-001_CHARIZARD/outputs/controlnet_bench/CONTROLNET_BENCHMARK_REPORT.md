# Controlled ControlNet Benchmark Report — Charizard POC-001

Date: `2026-12-31` · Branch: `fix/live-llm-pipeline`
Hardware: **NVIDIA GeForce GTX 1650 (4096 MiB VRAM)** · Runtime: **ComfyUI `v0.50.0` (`--lowvram --fp32-vae`)** · Checkpoint: **`DreamShaper_8_pruned.safetensors`**

## Fixed Variables (Single-Variable Test)
- Input image: `inputs/charizard_bench_512.png` (`512x512`)
- Seed: `2026` · Steps: `24` · CFG: `7.5` · Sampler: `euler_ancestral` · Scheduler: `normal` · Denoise: `0.45`
- ControlNet strength: `0.85` · `start_percent: 0.0` · `end_percent: 0.90`
- Only variable changed: **ControlNet model** (`None` vs `control_v11p_sd15_canny_fp16` vs `control_v11p_sd15_lineart_fp16`)

## Telemetry
- ComfyUI startup: `10.07s`
- `canny_d45`: `38.75s` · VRAM `1703 MiB used / 2233 MiB free` · `281,835 B`
- `lineart_d45`: `34.22s` · VRAM `1705 MiB used / 2231 MiB free` · `234,594 B`

## Honest Visual QA Scoring (0–10 vs Benchmark)

| Variant | Identity | Anatomy | Silhouette | Color | Art Style | Total / 50 | Verdict |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | --- |
| `NO CN (d=0.45)` | 5 | 5 | 6 | 8 | 7 | **31 / 50** | Forehead spikes, mangled claws, wing frame drift |
| `CANNY (d=0.45)` | 7 | 7 | **9** | 8 | 4 | **35 / 50** | Locked silhouette well, but **jagged/dotted double-outline artifact** ruins line quality |
| **`LINEART (d=0.45)`** | **8** | **8** | **9.5** | **8.5** | **8.5** | **42.5 / 50** | **Clear winner.** Zero spikes, clean navy contours, exact chibi proportions & flame shape. Minor misses: eyes turned amber/fiercer (not friendly blue-teal), faint abs lines on belly, slightly paler flame gradient. |

## Files Included
- `comparison_benchmark_vs_controlnets.png` (`2048x548` side-by-side: Benchmark | No CN | Canny | Lineart)
- `CREATURE-006_CHARIZARD_canny_d45.png`
- `CREATURE-006_CHARIZARD_lineart_d45.png`
- `hint_canny.png` & `hint_lineart.png` (exact control maps used)

## Decision
**Awaiting GPT / PO review before moving to animation.** Recommended next tweak if approved: keep `Lineart` (`strength=0.90`), lower `denoise` to `0.35`, and prompt explicitly for **smooth cream belly (no abs lines)** and **big friendly blue-teal eyes**.
