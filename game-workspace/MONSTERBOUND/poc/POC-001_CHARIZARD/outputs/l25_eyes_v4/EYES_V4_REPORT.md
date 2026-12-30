# POC-001 — L25 Reference-Guided Eye Editing (v4) Report

- **Branch:** `fix/live-llm-pipeline`
- **Source (v3 clean-belly baseline, preserved untouched):** `game-workspace/MONSTERBOUND/poc/POC-001_CHARIZARD/outputs/l25_belly_v3/CREATURE-006_CHARIZARD_L25_belly_v3.png` (`sha256: 67e95206b07d40abf54e52f0b573150fa7414c16d357c14838da88a41e97239d`)
- **Original L25 baseline (preserved untouched):** `game-workspace/MONSTERBOUND/poc/POC-001_CHARIZARD/outputs/lineart_sweep/CREATURE-006_CHARIZARD_lineart_L25.png` (`sha256: 2cf325e4308678f84a84accb72426fa493d4b03e1c99b743ed588b0b0ea4b7e8`)
- **Output (v4):** `CREATURE-006_CHARIZARD_L25_eyes_v4.png` (`sha256: 2c3829e5e4d2931a498af920343bee33b3c7921da856605a5844a408a47d9300`)
- **Status:** `REVIEW` — **PENDING_HUMAN_AND_GPT_REVIEW** (NOT approved; no alpha extraction or animation started)

---

## 1. Provenance & Method (Transparent)

This edit is **deterministic reference-guided local editing** (NOT Stable Diffusion generation):

1. **Separate tight eye masks** aligned to the exact coordinates of both eyes on `charizard_bench_512.png` vs `v3`:
   - Left eye (`mask_eye_left.png`): **`441 px`**
   - Right eye (`mask_eye_right.png`): **`1171 px`**
   - Combined: **`1612 px`** (~0.61% of the `512×512` image)
2. **Harmonic stray-lash cleanup:** Old V3 spiky eyelash flicks and anti-aliased teal/dark fringes inside each tight ROI were cleared using harmonic Laplace interpolation from **native V3 orange skin** only (no benchmark orange skin patch copied, preventing color seams).
3. **Reference-guided eye transfer (shape + proportion + color):** Extracted anti-aliased non-orange eye pixels (`sclera`, `iris`, `pupil`, `catchlights`, `navy eye outline`) directly from `inputs/charizard_bench_512.png` and composited onto the cleaned native V3 skin strictly within each eye mask.
4. **Hard immutability verification:**
   - `outside_mask_diff_channels_vs_v3 = 0` (bit-identical everywhere outside the two eye masks)
   - `v3_unchanged = true`
   - `l25_original_unchanged = true`

---

## 2. Objective Color & Size Comparison (Right Eye Iris)

| Metric | Benchmark Target | V3 (Before) | V4 (After) |
|---|---|---|---|
| Blue iris pixels (`B > R+20, B > 60`) | `453 px` | `365 px` | **`453 px`** |
| Mean RGB of blue iris | `[66.2, 112.7, 138.5]` | `[56.8, 125.4, 133.2]` | **`[66.2, 112.7, 138.5]`** |
| Blueness (`B - G`) | `+25.7` | `+7.8` (teal) | **`+25.8`** (bright blue) |

---

## 3. Honest Visual QA

### Fixed in v4 (Eye Scope)
| Check | Result |
|---|---|
| Eye size & roundness | **Matched to benchmark** — right eye is visibly fuller/rounder at the bottom (`y=175` vs `171`) and wider on the inner edge. |
| Eye color | **Restored** from muddy teal (`B-G = +7.8`) to bright deep sapphire-blue/cyan gradient (`B-G = +25.8`) with crisp round white catchlight. |
| Stray eyelash flicks (left & right eyes) | **Removed completely** — smooth native V3 orange skin around upper lids. |
| Gaze direction, expression & eye position | **Preserved** — friendly forward-left chibi gaze matches benchmark. |
| Blending / orange skin seam | **Seamless** — no rectangular border or orange tone shift. |
| Horns, forehead, muzzle, mouth, belly, wings, head outline | **100% untouched** (`0` pixel diff outside eye masks). |

### Remaining Non-Eye Differences (For Full-Face Re-evaluation)
- **Brow ridge / forehead lines:** V3's brow crease lines are softer and paler than benchmark's warmer orange crease shading.
- **Head/muzzle silhouette:** Slightly taller/narrower than benchmark (unchanged by design in this eye-only step).
- **Wing membrane teal:** Slightly darker / lower contrast than benchmark's brighter turquoise.
- **Overall face saturation:** V3's orange skin is slightly softer/paler than benchmark's warmer saturated orange.

---

## 4. Artifacts in This Directory

- `mask_eye_left.png` — binary mask for left eye (`441 px`)
- `mask_eye_right.png` — binary mask for right eye (`1171 px`)
- `mask_overlay_eyes_v4_zoom.png` — zoomed overlay of both separate eye masks
- `CREATURE-006_CHARIZARD_L25_eyes_v4.png` — full `512×512` result
- `comparison_eyes_v3_vs_v4.png` — 2-row `2048×994` comparison strip including zoomed eyes & exact changed-pixel heatmap

---

## 5. Next Gate

- AI does **not** self-mark this asset as `approved`.
- Ready for PO/GPT full-face re-evaluation.
- Alpha extraction, animation, and Godot integration remain **paused / unapproved**.
