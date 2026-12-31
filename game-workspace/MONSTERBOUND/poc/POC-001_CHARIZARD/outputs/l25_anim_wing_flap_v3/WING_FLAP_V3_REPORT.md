# POC-001 — Tier B Wing Flap V3 (Aerodynamic Membrane Deformation) + Godot 4.8 Report

- **Branch:** `fix/live-llm-pipeline`
- **Source (V8 RGBA, preserved untouched):** `game-workspace/MONSTERBOUND/poc/POC-001_CHARIZARD/outputs/l25_alpha_v8/CREATURE-006_CHARIZARD_L25_v8_rgba.png` (`sha256: 9c13566abb26628d563189426d2f0b26dfc203694c57abed9374570f49a9ff8d`)
- **Prior versions preserved untouched:** `V8`, `Idle V3`, `Wing Flap V1`, `Wing Flap V2`
- **Status:** `REVIEW` — **PENDING_HUMAN_AND_GPT_REVIEW** (NOT self-marked approved; Attack animation remains paused)

---

## 1. Key Upgrade Over V2 — Eliminating "Rotating Flat Cardboard"

Parameterized the right wing in local anatomical coordinates (`u` = spanwise from shoulder `0→1`, `v` = chordwise from leading orange wing bone `0` down to trailing teal scallops `1`) to add **3 physical aerodynamic effects**:

1. **2-Segment Wrist Articulation (`wrist_bend_deg` for `u > 0.25`):**
   - **`F01–F02` (`UP FOLD / UPSTROKE`):** Wrist folds (`+6.5°..+8.5°`), span narrows (`0.95×`) to slice upward through air cleanly.
   - **`F03` (`HIGH SNAP`):** Outer wing snaps wide open (`-3.5°` counter-flex, `1.02×` span) at top apex.
2. **Air-Resistance Membrane Billowing (`membrane_billow_px` along `sin(πu) · v^1.15`):**
   - **`F04–F06` (`DOWN POWER / LOW WHIP`):** Wing spreads wide (`1.07×`) and the mid/trailing teal membrane bows **UPWARD (`+16.5 px` dome)** catching air resistance, driving a crisp rigid **`-4 px` body lift reaction** (`0%` torso/head/face stretch!).
3. **Trailing-Edge Overlapping Wave (`trailing_lag_px` along `u^1.2 · v^1.35`):**
   - **`F07–F09` (`LOW REBOUND / RECOVERY`):** Leading orange bone lifts first while trailing teal scallops whip and lag organically behind (`-9.5 px`).

---

## 2. Answering GPT's Two V2 Visual Questions (Checkerboard Proof)

1. **"Dark area under wing root at F03/F06" (`wing_flap_v3_qa_checkerboard.png`, Row 0):**
   - Rendering the shoulder QA on **bright checkerboard** proves that the dark area in V2's `#121620` preview was **legitimate transparent background** opening above the curled tail (`F03`) and above the lowered wing arm (`F05/F06`), NOT a black compositing artifact.
   - Also expanded the right wing's tucked teal padding (`y=218..272, x=268..336`) to seal a tiny 3px gap at the shoulder crest on `F03`.
2. **"1–2 px horn/wing seam" (`wing_flap_v3_qa_checkerboard.png`, Row 2 — 6× zoom):**
   - Replaced the stem with a smooth navy-outlined capsule behind the left ear horn and provided an explicit **6× macro checkerboard zoom** (`F00 | F03 | F06 | F09`). `F00` and `F09` are seamless; at extreme downstroke `F06`, a tiny ~1–2 px micro-notch remains visible only at 6× magnification (invisible at `512×512` and game scale).

---

## 3. Temporal Consistency & Live Godot 4.8 Vulkan Metrics

| Metric | Value |
|---|---|
| `source_v8_unchanged` | **`true`** |
| `spritesheet_wing_flap_v3_12f.png` SHA-256 | `3BCA1EACF57E0EAB1E664B91F24DDDEFF1BD71215A69E5253F1E07E88F7FAABA` |
| Connected components (body / R-wing / L-wing / flame) | **`1 / 1 / 1 / 1`** (`58 px` stray debris removed) |
| `max_opaque_face_diff_channels_vs_v8` | **`0`** (100% rigid face preservation) |
| `max_orange_drift_rgb` / `max_teal_drift_rgb` | **`0.00`** / **`2.24`** (subtle ±2% sky-tilt shading) |
| Godot 4.8 `animations_loaded` | `["idle", "wing_flap"]` (`12` frames @ `12.0 FPS`, `loop=true`) |
| `observed_wing_flap_frames` | **`[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]`** |
| Single `wing_flap` FPS / Draw Calls | **`105.3 FPS`** / **`3` draws** |
| Dual `idle` + `wing_flap` Draw Calls / TexMem | **`4` draws** / **`29.28 MB`** |
| Stress `25` creatures `wing_flap` FPS / Draw Calls | **`94.0 FPS`** / **`3` draws** (`60.38 MB` VideoMem) |

---

## 4. Key Review Images

1. **12-Frame Contact Sheet:** `outputs/l25_anim_wing_flap_v3/wing_flap_v3_12f_contact_sheet.png`
2. **3-Row Checkerboard QA (Shoulder + 4-Phase Membrane Deform + 6× Horn Seam):** `outputs/l25_anim_wing_flap_v3/wing_flap_v3_qa_checkerboard.png`
3. **Godot 4.8 Runtime Summary:** `godot_project/benchmark_output/wing_flap/godot_wing_flap_summary.png`
4. **Looping GIF (12 fps on Grass):** `outputs/l25_anim_wing_flap_v3/charizard_wing_flap_v3_12f.gif`
