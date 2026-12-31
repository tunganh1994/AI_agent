# POC-001 — Tier A Hybrid Idle Animation V2 (12 Frames @ 12 fps) Report

- **Branch:** `fix/live-llm-pipeline`
- **Source (V7 RGBA, preserved untouched):** `game-workspace/MONSTERBOUND/poc/POC-001_CHARIZARD/outputs/l25_alpha_v7/CREATURE-006_CHARIZARD_L25_v7_rgba.png` (`sha256: 97a9e61062594c7d66b8a62c037d52fef433a4119dae4628bd3fed49ae9e3eeb`)
- **Idle V1 preserved untouched:** `game-workspace/MONSTERBOUND/poc/POC-001_CHARIZARD/outputs/l25_anim_idle_v1/`
- **Status:** `REVIEW` — **PENDING_HUMAN_AND_GPT_REVIEW** (NOT approved; Wing Flap & Godot integration remain paused)

---

## 1. Fixes Addressing GPT Review of Idle V1 (`1131107`)

### Fix 1 — Shading-Preserving Eyelid Blink + 5 Intermediate States
- Replaced Idle V1's flat RGB orange fill with **masked normalized harmonic (Laplace) interpolation** (`320` iterations) sampling **strictly clean orange skin** (`R>=222, G>=130, B<=95, R-B>=120`) around each eye.
  - Caught & fixed a dark-outline bleed artifact on the **left eyelid** during an intermediate run so both left and right closed lids now blend seamlessly into surrounding brow/cheek shading.
- Rendered curved upper eyelids with **4× supersampled anti-aliasing** in native navy ink `[44, 40, 62]`.
- Expanded loop to **`12` frames @ `12 fps`** (`1.0 s` seamless loop) with smooth intermediate blink curve:
  - `F00–F05`: `0.00` (open)
  - `F06`: `0.28` (closing)
  - `F07`: `0.62` (half-closed)
  - `F08`: `1.00` (full closed)
  - `F09`: `0.72` (reopening)
  - `F10`: `0.35` (almost open)
  - `F11`: `0.00` (open → seamless loop to `F00`)

### Fix 2 — Structured Breathing (Rigid Head, No Whole-Body Squish)
- **Head (`y <= 238`):** **pure rigid vertical translation** (`-1.6 px · sin(θ)`), **`0%` scale, `0%` distortion, `0%` neck stretch**.
- **Neck (`y ∈ [238, 272]`):** smooth C1 transition bridge.
- **Chest/belly (`y ∈ [265, 400]`):** reduced localized breathing swell (`±0.9%` vs V1's `±1.4%`).
- **Right wing:** subtle shoulder-pivot rotation (`±1.4°` at `(276, 198)`).
- **Tail flame:** independent `2× / 3×` harmonic flicker, stretch (`±5.5%`), and pulse (`±5%`) at tail tip `(73, 308)`.
- **Feet (`y >= 442`):** strictly pinned (`foot_max_y == 470` across ALL 12 frames).

---

## 2. Temporal Consistency Metrics (12 Frames)

| Metric | Idle V1 (8f) | Idle V2 (12f) |
|---|---:|---:|
| `max_orange_drift_rgb` | `0.00` | **`0.00`** |
| `max_teal_drift_rgb` | `1.41` | **`1.00`** |
| `foot_max_y_range` | `[470, 470]` | **`[470, 470]`** (`0 px` slide) |
| `source_v7_unchanged` | `true` | **`true`** |

---

## 3. Seam Audit (`idle_v2_seam_audit.png`)

Inspected 4 critical zones side-by-side at **`REST F00 | PEAK INHALE F03 | PEAK EXHALE F09`**:
1. **Wing shoulder (`250..325, 165..240`):** Smooth rotation, zero gap or tearing.
2. **Tail base (`90..180, 325..420`):** Continuous navy outline, zero tearing. *(Note: zoom revealed a tiny white enclosed gap right under the left hand fingers above the tail base — inherited unchanged from V7 alpha, recommended to clean before Godot final export.)*
3. **Tail-leg gap (`100..200, 370..455`):** Solid contact, zero seam artifacts.
4. **Belly-torso border (`165..285, 260..355`):** Crisp border, subtle natural breathing swell only.

---

## 4. Artifacts in This Directory

- `charizard_idle_v2_12f.gif` — looping animated GIF (`12 fps`, dark slate `#182030`)
- `charizard_idle_v2_12f_rgba.webp` — lossless transparent looping animated WebP (`12 fps`)
- `spritesheet_idle_v2_12f.png` — `6144×512` horizontal RGBA atlas (Godot 4 ready)
- `idle_v2_12f_contact_sheet.png` — 3×4 contact sheet on grass green `#3D8B40`
- `idle_v2_blink_zoom_strip.png` — 6-panel zoomed blink sequence (`F00, F06, F07, F08, F09, F10`)
- `idle_v2_seam_audit.png` — 4-zone × 3-state deformation seam audit
- `idle_v2_metadata.json` — frame timings, SHA-256 provenance, temporal QA metrics

---

## 5. Next Gate

- AI does **not** self-mark this animation as `approved`.
- Ready for PO/GPT continuous-motion review (`charizard_idle_v2_12f.gif`) and seam review (`idle_v2_seam_audit.png`) before proceeding to **Tier B (Wing Flap)** or **Godot 4 integration**.
