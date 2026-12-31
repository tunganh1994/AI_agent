# POC-001 — V5 Local Color & Shading Correction Report

- **Branch:** `fix/live-llm-pipeline`
- **Source (v4 baseline, preserved untouched):** `game-workspace/MONSTERBOUND/poc/POC-001_CHARIZARD/outputs/l25_eyes_v4/CREATURE-006_CHARIZARD_L25_eyes_v4.png` (`sha256: 2c3829e5e4d2931a498af920343bee33b3c7921da856605a5844a408a47d9300`)
- **Output (v5):** `CREATURE-006_CHARIZARD_L25_color_v5.png` (`sha256: 522bd3312956f4c37f538cbff6c61009b7402abf8d06cf017ddb331b6f3c3cf9`)
- **Originals verified untouched:** `L25`, `V3`, `V4` (`originals_unchanged = true`)
- **Status:** `REVIEW` — **PENDING_HUMAN_AND_GPT_REVIEW** (NOT approved; head/muzzle geometry, alpha extraction, and animation remain paused)

---

## 1. Method

- **Deterministic local HSV shading-preserving color grading** — **NO Stable Diffusion / NO redrawing**.
- Measured objective RGB/HSV medians & quartiles of **Benchmark vs V4** across two disjoint region masks:
  - `mask_orange_skin.png`: **`48,361 px`** (`H∈[15,42], S∈[0.42,0.96], V>=0.45`, excluding flame, mouth interior, and non-orange eye pixels).
  - `mask_wing_teal.png`: **`24,470 px`** (`H∈[145,210], S∈[0.25,0.98], V>=0.25`, excluding non-orange eye pixels and flame).
- Applied highlight-damped HSV adjustments strictly inside each mask:
  - **Orange skin:** `ΔH = +0.63°`, `S_gain = 1.098`, `V_gain = 1.057`
  - **Wing teal:** `ΔH = -3.33°`, `S_gain = 1.261`, `V_gain = 1.063` (brightened toward vivid turquoise while keeping cel-shading contrast intact)
- **Strict immutability checks:**
  - `outside_mask_diff_channels_vs_v4 = 0` (navy outlines, cream belly, claws, mouth, flame, background, shadow bit-identical to V4)
  - `eyes_diff_channels_vs_v4 = 0` (non-orange eye pixels bit-identical to V4)

---

## 2. Objective Palette Comparison (Median RGB & HSV)

### Orange Skin
| Image | Median RGB | Median HSV (`H°`, `S`, `V`) |
|---|---|---|
| Benchmark (target) | `[253, 159, 57]` | `30.9°`, `0.772`, `0.992` |
| V4 (before) | `[238, 156, 71]` | `30.2°`, `0.696`, `0.933` |
| **V5 (after)** | **`[252, 162, 67]`** | **`31.0°`, `0.730`, `0.988`** |

### Wing Teal Membrane
| Image | Median RGB | Median HSV (`H°`, `S`, `V`) |
|---|---|---|
| Benchmark (target) | `[28, 135, 136]` | `179.4°`, `0.792`, `0.541` |
| V4 (before) | `[49, 144, 139]` | `183.1°`, `0.614`, `0.565` |
| **V5 (after)** | **`[29, 153, 140]`** | **`180.0°`, `0.774`, `0.600`** |

---

## 3. Honest Visual QA

### Note on Intermediate Fix
- First test draft excluded a rectangular box around the eyes, leaving a faint paler square seam on the orange face, and clipped a tiny edge of the upper tail curve near the flame.
- Both were fixed immediately before committing: masks now follow only the actual **non-orange eye pixels** and the **tight flame silhouette**, leaving zero seam around the eyes and grading the tail smoothly.

### Result Checklist
| Area | Status | Notes |
|---|---|---|
| Orange body/face warmth | **Improved** | Matches benchmark brightness & warm orange much more closely; shading gradients intact. |
| Wing teal vibrancy | **Improved** | Shifted from muted slate-teal to brighter vivid turquoise matching benchmark hue (`180.0°` vs `179.4°`) and saturation (`0.774` vs `0.792`). |
| Navy outlines & cel-shading | **Preserved** | Zero outline shift; internal shadow folds remain crisp. |
| Eyes (from V4) | **Bit-identical** | `0` diff channels on all non-orange eye pixels; no rectangular seam on surrounding orange skin. |
| Belly (from V3), flame, mouth, claws, bg | **Bit-identical** | `0` diff channels outside the two region masks. |
| Head/muzzle geometry | **Unchanged** | Still slightly taller/longer than benchmark (deferred per review plan). |
| Brow/forehead crease shading | **Unchanged** | Still softer than benchmark's sharper warm crease. |

---

## 4. Artifacts in This Directory

- `mask_orange_skin.png` — binary orange skin region mask (`48,361 px`)
- `mask_wing_teal.png` — binary teal wing membrane mask (`24,470 px`)
- `CREATURE-006_CHARIZARD_L25_color_v5.png` — full `512×512` V5 output
- `comparison_color_v4_vs_v5.png` — 2-row `2048×968` strip (`BENCHMARK | V4 | V5 | MASKS` + zoomed wing & changed-pixel heatmap)

---

## 5. Next Gate

- AI does **not** self-mark this asset as `approved`.
- Ready for PO/GPT review before deciding whether to address head/muzzle geometry, alpha extraction, or further refinement.
