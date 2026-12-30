# POC-001 — L25 Harmonic-Only Belly Patch (v3) Report

- **Branch:** `fix/live-llm-pipeline`
- **Source (v2, preserved untouched):** `game-workspace/MONSTERBOUND/poc/POC-001_CHARIZARD/outputs/l25_inpaint/CREATURE-006_CHARIZARD_L25_inpaint_final.png` (`sha256: dc656994bfb9d24101d68a21013c3d5b9ad6027cb9993a017e46a32e6003cbfe`)
- **Original L25 baseline (preserved untouched):** `game-workspace/MONSTERBOUND/poc/POC-001_CHARIZARD/outputs/lineart_sweep/CREATURE-006_CHARIZARD_lineart_L25.png` (`sha256: 2cf325e4308678f84a84accb72426fa493d4b03e1c99b743ed588b0b0ea4b7e8`)
- **Output (v3):** `CREATURE-006_CHARIZARD_L25_belly_v3.png` (`sha256: 67e95206b07d40abf54e52f0b573150fa7414c16d357c14838da88a41e97239d`)
- **Status:** `REVIEW` — **PENDING_HUMAN_AND_GPT_REVIEW** (NOT approved; no eye/head editing, alpha extraction, or animation started)

---

## 1. Method

- **Pure harmonic (Laplace) interpolation only** (`500` iterations) — **NO Stable Diffusion / NO model inference**.
- Source pixels restricted strictly to clean surrounding warm cream pixels (`R>=235, G>=215, B in [165, 215], R-B>=38`) so neither the white highlight, residual gray V-line, nor dark borders can bleed into the fill.
- **Minimal mask stats:**
  - Raw targeted mask: `911 px`
  - Protected outline / orange chest border excluded mathematically (2px safety margin below top chest curve and inside left/right outlines): `80 px`
  - Final applied mask: **`831 px`** (`bbox: [176, 269, 254, 323]`, ~0.32% of the `512×512` image)
- **Strict verification:**
  - `outside_mask_diff_channels_vs_v2 = 0` (bit-identical everywhere outside the `831 px` mask)
  - `l25_original_unchanged = true` (SHA-256 unchanged)

---

## 2. Visual QA (Honest)

| Region | Result | Notes |
|---|---|---|
| Belly center white dot | **Fixed** | Removed completely; smooth warm cream. |
| Belly residual V-line & lower seam | **Fixed** | Seam and V-line completely smoothed away with no gray/white artifacts. |
| Left faint streak near outline | **Fixed** | Cleaned without touching the navy outline. |
| Top vertical tick (below chest curve) | **Nearly invisible** | Vertical line removed; only a very faint anti-aliased shadow pixel sits immediately under the protected 2px chest border margin (barely visible at 6× zoom, invisible at `512×512`). |
| Navy outline & orange chest border | **Intact** | Zero border pixels modified (`80 px` protected). |
| Between eyes (from v2) | **Clean** | Brow dot remains completely gone. |
| Right eyelid (from v2) | **Unchanged** | Left untouched as instructed. |
| Structural differences (eyes, head, muzzle, wing teal) | **Unchanged** | Out of scope for this patch; deferred to reference-guided local eye experiment. |

---

## 3. Artifacts in This Directory

- `mask_belly_v3_minimal.png` — exact binary `831 px` mask applied
- `mask_overlay_belly_v3_zoom.png` — zoomed mask overlay over belly (`168..268, 260..340`)
- `CREATURE-006_CHARIZARD_L25_belly_v3.png` — full `512×512` result after harmonic-only belly patch
- `comparison_belly_v2_vs_v3.png` — 2-row comparison (`BENCHMARK | L25 ORIG | V2 BEFORE | V3 AFTER` + zoomed belly row)

---

## 4. Next Gate

- AI does **not** self-mark this asset as `approved`.
- Ready for PO/GPT review of belly cleanup before moving to **reference-guided local editing for the eyes** (preserving full character geometry, position, gaze, and expression).
- Alpha extraction, animation, and Godot integration remain **unapproved / paused**.
