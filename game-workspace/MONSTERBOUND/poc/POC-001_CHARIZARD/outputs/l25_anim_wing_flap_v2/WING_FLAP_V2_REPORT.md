# POC-001 — Tier B Wing Flap V2 + Live Godot 4.8 Verification Report

- **Branch:** `fix/live-llm-pipeline`
- **Source (V8 RGBA, preserved untouched):** `game-workspace/MONSTERBOUND/poc/POC-001_CHARIZARD/outputs/l25_alpha_v8/CREATURE-006_CHARIZARD_L25_v8_rgba.png` (`sha256: 9c13566abb26628d563189426d2f0b26dfc203694c57abed9374570f49a9ff8d`)
- **Wing Flap V1 preserved untouched:** `game-workspace/MONSTERBOUND/poc/POC-001_CHARIZARD/outputs/l25_anim_wing_flap_v1/`
- **Status:** `REVIEW` — **PENDING_HUMAN_AND_GPT_REVIEW** (NOT self-marked approved; Attack animation remains paused)

---

## 1. Fixes Addressing Wing Flap V1 Review (`7587b0d`)

1. **Eliminated ALL 45 stray floating pixel islands (`58 px` total) on `layer_body_base.png`:**
   - Enforced single-largest-component filtering across all 4 layers:
     - `body_base_components = 1`
     - `right_wing_components = 1`
     - `left_wing_components = 1`
     - `flame_components = 1`
   - Completely removed the `19 px` stray outline speck above the right horn (`[298,57,302,66]`) and all 1–33 px residual outline specks.
2. **Cleaned far-left wing horn boundary:**
   - Replaced V1's axis-aligned cut with a diagonal boundary matching the left ear horn's outer navy edge and tucked the stem strictly below `y = 72`.
3. **Reduced downstroke foreshortening (`scale_y: 0.93` vs V1's `0.89`):**
   - Preserves full cel-shaded wingtip volume during power downstroke without abnormal shrinkage.
4. **Verified zero face distortion:**
   - `max_opaque_face_diff_channels_vs_v8 = 0` across all 12 frames (100% bit-identical opaque face pixels).

---

## 2. Temporal Consistency & Godot 4.8 Runtime Metrics

| Metric | Value |
|---|---|
| `source_v8_unchanged` | **`true`** |
| `spritesheet_wing_flap_v2_12f.png` SHA-256 | `4E9E641F5FBFFB0DB3C7D6A7DA73C0045AFE4128AC77680488F92CA31409B695` |
| `max_orange_drift_rgb` / `max_teal_drift_rgb` | **`0.00`** / **`1.41`** |
| `max_opaque_face_diff_channels_vs_v8` | **`0`** |
| Godot 4.8 `animations_loaded` | `["idle", "wing_flap"]` (`12` frames @ `12.0 FPS`, `loop=true`) |
| `observed_wing_flap_frames` | **`[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]`** |
| Single `wing_flap` FPS / Draw Calls | **`121.2 FPS`** / **`3` draws** |
| Dual `idle` + `wing_flap` Draw Calls / TexMem | **`4` draws** / **`29.28 MB`** |
| Stress `25` creatures `wing_flap` FPS / Draw Calls | **`93.0 FPS`** / **`3` draws** (`60.38 MB` VideoMem) |

---

## 3. Honest Visual QA Notes

- **Fixed:** Zero stray speck above right horn; clean shoulder articulation; zero torso/head/face/leg stretching; full wingtip volume preserved on downstroke; zero alpha halo on dark `#121620` and grass `#3D8B40`.
- **Minor remaining detail at zoom:** At extreme downstroke (`F06`), a tiny 1–2 px gap appears right where the moving far-left wing horn separates from the stationary left ear horn tip (negligible at normal game scale).

---

## 4. Three Key Images Ready for Direct GPT Review

1. **Contact sheet 12 frame:** `outputs/l25_anim_wing_flap_v2/wing_flap_v2_12f_contact_sheet.png`
2. **Shoulder & head QA:** `outputs/l25_anim_wing_flap_v2/wing_flap_v2_shoulder_qa.png`
3. **Godot 4.8 runtime summary:** `godot_project/benchmark_output/wing_flap/godot_wing_flap_summary.png`
