# Lineart Denoise Sweep Report — Charizard POC-001

Date: `2026-12-31` · Branch: `fix/live-llm-pipeline`
Fixed: `charizard_bench_512.png`, `hint_lineart.png`, `control_v11p_sd15_lineart_fp16.safetensors`, `strength=0.85`, `end_percent=0.90`, `seed=2026`, `steps=24`, `cfg=7.5`, `euler_ancestral`, `--lowvram --fp32-vae`

## Telemetry
- ComfyUI startup: `12.09s`
- `L25 (d=0.25)`: `37.45s` · VRAM `1703 MiB used / 2233 MiB free` · `290,233 B`
- `L35 (d=0.35)`: `32.51s` · VRAM `1705 MiB used / 2231 MiB free` · `276,076 B`
- `L45 (d=0.45)`: `32.65s` · VRAM `1705 MiB used / 2231 MiB free` · `278,093 B`

## Strict Honest Visual QA (vs Benchmark, 0–10)

| Variant | Identity | Anatomy | Silhouette | Color | Art Style | Total / 50 | Defects Observed |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | --- |
| **`L25 (d=0.25)`** | **8.5** | **8.5** | **9.5** | **8.5** | **8.5** | **43.5 / 50** | Closest to benchmark. Fixed blue-teal eyes, chibi proportions, horns, wings, vivid flame. Minor flaws: tiny added eyelash on eye corner, very faint V-line on top belly, tiny dot between eyebrows, slightly desaturated teal/bg. |
| `L35 (d=0.35)` | 8 | 8 | 9.5 | 8.5 | 8 | **42 / 50** | Same eye/proportion win, but faint scratch/zigzag on upper belly + added eyelash + small dot between eyes. |
| `L45 (d=0.45)` | 7.5 | 7.5 | 9 | 8 | 7.5 | **39.5 / 50** | Added eyelash + **garbled text-like squiggle on belly** + slight vertical line at top of belly. |

## Files
- `comparison_lineart_sweep.png` (`2048x548` — Benchmark | L25 | L35 | L45)
- `CREATURE-006_CHARIZARD_lineart_L25.png`
- `CREATURE-006_CHARIZARD_lineart_L35.png`
- `CREATURE-006_CHARIZARD_lineart_L45.png`

## Recommendation
**Do not move to animation yet until PO/GPT approves.** `L25` is clearly the strongest static candidate; remaining tiny defects (eyelash, belly V-line, brow dot) are better fixed via **localized inpainting/masking + alpha cutout** rather than further prompt changes.
