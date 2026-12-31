# POC-001 — V8 Enclosed-Pocket Alpha Cleanup Report

- **Branch:** `fix/live-llm-pipeline`
- **Source (V7 RGBA, preserved untouched):** `game-workspace/MONSTERBOUND/poc/POC-001_CHARIZARD/outputs/l25_alpha_v7/CREATURE-006_CHARIZARD_L25_v7_rgba.png` (`sha256: 97a9e61062594c7d66b8a62c037d52fef433a4119dae4628bd3fed49ae9e3eeb`)
- **Output (V8 RGBA):** `CREATURE-006_CHARIZARD_L25_v8_rgba.png` (`sha256: 9c13566abb26628d563189426d2f0b26dfc203694c57abed9374570f49a9ff8d`)
- **Status:** `REVIEW` — **PENDING_HUMAN_AND_GPT_REVIEW** (NOT self-marked approved)

---

## 1. Enclosed Background Pockets Removed (`607 px`)

Full-sprite neutral-white component scan of `V7` found **4 real enclosed background pockets** (all verified visually before & after):

| Pocket Region | BBox `[x0, y0, x1, y1]` | Removed Pixels |
|---|---|---:|
| Left hand / tail / leg gap (spotted in Idle V2 seam audit) | `[126, 303, 172, 362]` | `401 px` |
| Right tail curl gap | `[339, 291, 362, 323]` | `100 px` |
| Right arm / body gap | `[297, 289, 318, 322]` | `78 px` |
| Under-chin notch | `[171, 236, 185, 248]` | `28 px` |
| **Total** | | **`607 px`** |

- Applied AA color decontamination + dark-navy pull on the **`239 px`** new hole boundary ring.
- Zeroed RGB where `A = 0` (`RGB = 0`) to prevent bilinear bleed in Godot.
- **Alpha coverage:** **`42.39%`** (down cleanly from `42.62%`).

---

## 2. Internal White Protection Verified (`0` Diff vs V7)

| Protected Zone | Diff Channels vs V7 | `min_alpha` |
|---|---:|---:|
| Eyes (sclera & catchlights) | **`0`** | **`255`** |
| Mouth / fangs | **`0`** | **`255`** |
| Cream belly | **`0`** | **`255`** |
| Left foot claws | **`0`** | intact (bbox includes transparent toe gaps) |
| Right foot claws | **`0`** | intact (bbox includes transparent toe gaps) |

- **`source_v7_unchanged`:** **`true`** (Idle V2 also untouched).

---

## 3. Artifacts in This Directory

- `CREATURE-006_CHARIZARD_L25_v8_rgba.png` — clean `512×512` RGBA sprite
- `alpha_mask_v8.png` — grayscale alpha mask
- `comparison_alpha_v8.png` — 4-background QA (`CHECKER | LIGHT | DARK | GRASS`) + zoomed `V7 vs V8` pocket diffs

---

## 4. Next Step

Clean **12-frame Idle V3** spritesheet (`spritesheet_idle_v3_12f.png`) has been re-exported from `V8` and wired into `godot_test_scene/` (`charizard_idle_v3_frames.tres`, `charizard_idle_v3_test.tscn`, `stress_test_idle.gd`).
