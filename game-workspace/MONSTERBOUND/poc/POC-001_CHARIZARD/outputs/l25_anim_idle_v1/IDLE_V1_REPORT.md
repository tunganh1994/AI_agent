# POC-001 — Tier A Hybrid Idle Animation (8 Frames) Report

- **Branch:** `fix/live-llm-pipeline`
- **Source (V7 RGBA, preserved untouched):** `game-workspace/MONSTERBOUND/poc/POC-001_CHARIZARD/outputs/l25_alpha_v7/CREATURE-006_CHARIZARD_L25_v7_rgba.png` (`sha256: 97a9e61062594c7d66b8a62c037d52fef433a4119dae4628bd3fed49ae9e3eeb`)
- **Architecture Doc:** `docs/graphics/HYBRID_ANIMATION_PIPELINE.md`
- **Status:** `REVIEW` — **PENDING_HUMAN_AND_GPT_REVIEW** (NOT approved; Tier B Wing Flap, Tier C Attack, and Godot integration remain paused)

---

## 1. Method (Zero Per-Frame img2img)

Implemented **Hybrid 2D Part Rigging** directly on top of immutable `V7` RGBA:

1. **Tail Flame Layer (`layer_flame.png`):** Segmented independently above the narrow tail-tip neck pivot **`(73, 308)`**. Tracks the tail sway and adds faster independent `2× / 3×` harmonic flicker, vertical stretch (`±6.5%`), top wave shear, and subtle warm brightness pulse (`±5.5%`).
2. **Right Wing Joint:** Smooth subtle breathing rotation (`±1.9°` with phase lag `-0.35 rad`) anchored at shoulder pivot **`(276, 198)`**.
3. **Body Breathing (Feet Pinned):** Smooth sinusoidal chest/head breathing (`±2.2 px` lift, `±1.4%` horizontal torso expansion) with a smoothstep pin mask locking feet firmly at **`y >= 442`**.
4. **Eye Blink (Strict V4/V7 Eye Masks):** Applied **before** the body warp so eyelids lock 1:1 to head motion. Uses native orange skin fill + curved dark navy `[46, 42, 64]` closed-eyelid strokes:
   - `F0–F4`: open eyes
   - `F5`: half-closed blink (`0.55`)
   - `F6`: full closed smiling blink (`1.00`)
   - `F7`: opening transition (`0.50`)

Loop parameters: **`8` frames @ `8 fps`** (`125 ms/frame`, `1.0 s` seamless periodic loop).

---

## 2. Temporal Consistency Metrics (All 8 Frames)

| Frame | Blink | Alpha Coverage | Foot `max_y` | Orange Median Drift (RGB) | Teal Median Drift (RGB) |
|---|---:|---:|---:|---:|---:|
| `F0` | `0.00` | `43.04%` | `470` | `0.00` | `0.00` |
| `F1` | `0.00` | `43.49%` | `470` | `0.00` | `1.00` |
| `F2` | `0.00` | `43.44%` | `470` | `0.00` | `1.41` |
| `F3` | `0.00` | `43.29%` | `470` | `0.00` | `1.00` |
| `F4` | `0.00` | `42.93%` | `470` | `0.00` | `1.00` |
| `F5` | `0.55` | `42.94%` | `470` | `0.00` | `1.00` |
| `F6` | `1.00` | `42.86%` | `470` | `0.00` | `0.00` |
| `F7` | `0.50` | `42.74%` | `470` | `0.00` | `1.00` |

- **`max_orange_drift_rgb`:** **`0.00`**
- **`max_teal_drift_rgb`:** **`1.41`** (sub-LSB rounding)
- **`foot_max_y_range`:** **`[470, 470]`** (`0 px` foot sliding across entire cycle)
- **`source_v7_unchanged`:** **`true`**

---

## 3. Honest Visual QA

| Check | Result | Notes |
|---|---|---|
| Identity across 8 frames | **Excellent** | Zero shape, horn, muzzle, belly, or outline flicker. |
| Breathing motion | **Clean** | Smooth natural rise/fall with chest expand; feet locked firmly on ground. |
| Tail flame independence | **Clean** | Flickers and leans independently at tail-tip pivot with no detachment gap. |
| Eye blink (`F5–F7`) | **Good** | Cute expressive blink cleanly locked inside eye bounds; at 4× zoom the closed lid orange fill is slightly flatter than surrounding cel-shading. |
| Minor inherited V7 artifact | **Noted** | Tiny muted-gray enclosed edge near left tail/thigh gap and claw tips inherited unchanged from V7 (keep in Godot zoom QA). |

---

## 4. Artifacts in This Directory

- `charizard_idle_8f.gif` — looping animated preview (`8 fps`, dark slate bg `#182030`)
- `charizard_idle_8f_rgba.webp` — lossless transparent looping animated WebP
- `spritesheet_idle_8f.png` — `4096×512` horizontal RGBA spritesheet (Godot 4 ready)
- `idle_8f_contact_sheet.png` — 2×4 contact sheet on grass green `#3D8B40`
- `idle_blink_zoom_strip.png` — zoomed eye blink strip (`F0, F5, F6, F7`) on dark `#121620`
- `layer_flame.png` — isolated RGBA tail flame part layer
- `idle_metadata.json` — frame timings, pivots, SHA-256 provenance, temporal QA metrics

---

## 5. Next Gate

- AI does **not** self-mark this animation as `approved`.
- Ready for PO/GPT review of `charizard_idle_8f.gif` and `idle_8f_contact_sheet.png` before proceeding to **Tier B (Wing Flap)** or **Godot 4 integration**.
