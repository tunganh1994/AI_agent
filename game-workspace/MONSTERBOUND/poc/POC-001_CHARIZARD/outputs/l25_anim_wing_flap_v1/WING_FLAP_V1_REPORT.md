# POC-001 — Tier B Wing Flap Animation V1 + Live Godot 4.8 Verification Report

- **Branch:** `fix/live-llm-pipeline`
- **Source (V8 RGBA, preserved untouched):** `game-workspace/MONSTERBOUND/poc/POC-001_CHARIZARD/outputs/l25_alpha_v8/CREATURE-006_CHARIZARD_L25_v8_rgba.png` (`sha256: 9c13566abb26628d563189426d2f0b26dfc203694c57abed9374570f49a9ff8d`)
- **Status:** `REVIEW` — **PENDING_HUMAN_AND_GPT_REVIEW** (NOT self-marked approved; Attack animation remains paused)

---

## 1. Architecture — Multi-Layer Articulated Wings + Rigid Body Plate

To avoid torso stretching and img2img temporal drift, `V8` was segmented into **4 independent RGBA layers** (strict back-to-front Z-order):

1. `layer_left_wing.png` (`4,771 px` + clean interior teal bridge behind skull): Far wing articulated at back pivot **`(248, 210)`** (`+4.5°` upstroke → `-5.5°` downstroke).
2. `layer_right_wing.png` (`30,807 px` + clean orange shoulder root & teal inner overlap): Main wing articulated at shoulder joint **`(278, 220)`** (`-14.0°` high upstroke → `+19.5°` power downstroke) with quadratic tip lag flex (`±7°`) and slight downstroke perspective foreshortening (`scale_y = 0.89`).
3. `layer_body_base.png` (`68,042 px`): **100% RIGID** head, face, eyes, horns, neck, torso, belly, arms, legs, and tail (**0% mesh deformation**; pure integer rigid aerodynamic lift reaction `-3 px` at peak downstroke `F06`).
4. `layer_flame.png` (`7,493 px`): Independent flame flicker at tail tip `(73, 308)` + subtle downstroke breeze draft.

### 4 Flap Phases (`12` frames @ `12 FPS`, `1.0 s` seamless loop)
- **`F00–F03` (`OPEN → UPSTROKE → HIGH PEAK`):** `-1.5° → -14.0°`
- **`F04–F07` (`DOWNSTROKE → LOW PEAK → HOLD`):** `-4.0° → +19.5° → +16.5°` (with `-3 px` rigid body lift)
- **`F08–F09` (`RECOVERY`):** `+8.0° → 0.0°`
- **`F10–F11` (`RETURN`):** `-4.5° → -3.0°` wrapping seamlessly to `F00`

---

## 2. Temporal Consistency Metrics

| Metric | Value |
|---|---|
| `source_v8_unchanged` | **`true`** |
| `max_orange_drift_rgb` | **`0.00`** |
| `max_teal_drift_rgb` | **`1.00`** |
| Body / torso / head / leg stretching | **`0%`** (pure rigid integer shift) |
| Spritesheet SHA-256 | `E79FFFFABA8264CD3E50F927414FC61A984736832441854A2208AFBA4AA11112` |

---

## 3. Live Godot 4.8 Vulkan Runtime Verification (`godot_project/`)

Imported `res://assets/spritesheet_wing_flap_12f.png` (`compress/mode=0` Lossless, `process/fix_alpha_border=true`, `mipmaps/generate=false`) into `res://resources/charizard_multi_anim_frames.tres` alongside **`idle`** (`Idle V3`), proving **two distinct animations from the same `V8` asset**:

| Metric (Godot 4.8.stable · Vulkan 1.4.357 · GTX 1650) | Value |
|---|---|
| `animations_loaded` | `["idle", "wing_flap"]` (`12` frames each @ `12.0 FPS`, `loop=true`) |
| `observed_wing_flap_frames` | **`[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]`** (full loop verified) |
| Single `wing_flap` FPS / Draw Calls | **`107.7 FPS`** / **`3` draws** |
| Side-by-side `idle` + `wing_flap` Draw Calls | **`4` draws** (1 bg + 2 atlases + 1 HUD) |
| Stress `25` creatures `wing_flap` FPS / Draw Calls | **`101.8 FPS`** / **`3` draws** (25 sprites batched into 1 draw call) |
| TextureMem / VideoMem (both atlases loaded) | **`29.28 MB`** / **`60.38 MB`** |

---

## 4. Honest Visual QA & Minor Defects Noted

- **Passed:** Clear 4-phase wing flap around shoulder joint, zero torso/head/face/leg stretching, crisp identity match side-by-side with `Idle V3`, zero alpha halo on dark `#121620` and grass `#3D8B40`, zero texture bleeding.
- **Minor visual defects to note honestly (for V2 polish if requested):**
  1. On `F06` (`LOW PEAK`), a tiny 2–3 px stray dark outline speck sits faintly above the right horn (`x~270, y~48`, left on `body_base` from the original wing-horn silhouette edge) and a small notch is visible where the far-left wing horn tucks behind the left ear horn.
  2. When the right wing lifts `-14°` on `F03`, an open background gap naturally appears between the lifted lower wing scallop and the curled tail top.

---

## 5. Artifacts Committed

- `outputs/l25_anim_wing_flap_v1/`: `charizard_wing_flap_12f.gif`, `charizard_wing_flap_12f_rgba.webp`, `spritesheet_wing_flap_12f.png`, `wing_flap_12f_contact_sheet.png`, `wing_flap_shoulder_qa.png`, `layer_body_base.png`, `layer_right_wing.png`, `layer_left_wing.png`, `wing_flap_metadata.json`
- `godot_project/`: `assets/spritesheet_wing_flap_12f.png` (+ `.import`), `resources/charizard_multi_anim_frames.tres`, `scenes/charizard_wing_flap_test.tscn`, `scripts/test_wing_flap.gd`, `benchmark_output/wing_flap/{godot_wing_flap_summary.png, 01..05*.png, godot_wing_flap_metrics.json}`
