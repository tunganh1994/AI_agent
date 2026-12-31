# POC-001 — Targeted QA Pass & Minimal Localized Patch on Wing Flap V3

- **Branch:** `fix/live-llm-pipeline`
- **Preserved Unmodified Baselines (SHA-256 Verified):**
  - `V8 RGBA`: `9c13566abb26628d563189426d2f0b26dfc203694c57abed9374570f49a9ff8d` (`v8_unchanged = true`)
  - `Wing Flap V3`: `3bca1eacf57e0eab1e664b91f24dddeff1bd71215a69e5253f1e07e88f7faaba` (`v3_unchanged = true`)
  - `Wing Flap V1`, `Wing Flap V2`, `Idle V3`: untouched
- **Patched Output (`spritesheet_wing_flap_v3_patched_12f.png`):** `B759AD5FE89B573897DB528D373E32FCE96D1873917F3C398619D08D842D7313`
- **Animation Motion / Deformer Redesign:** **NONE** (exact V3 deformer and 12-frame schedule reused verbatim)
- **Status:** `REVIEW` — **PENDING_VISUAL_QA_AND_HUMAN_APPROVAL** (NOT self-marked approved)

---

## 1. Forensic Findings on Wing Flap V3 (Before Patch)

### 1.1 Wing Root Alpha Masks (`F03` & `F05` — see `qa_f03_f05_wingroot_alpha.png`)
Topology classification (`GREEN = exterior border-connected open air`, `RED = enclosed interior hole`):

| Frame | Exterior Open Air (Intentional) | Unintended Enclosed Hole (Confirmed Defect) |
|---|---|---|
| **`F03` (`HIGH SNAP`)** | `1,145 px` — legitimate open sky above the curled tail as the right wing lifts `-16°`. | **`61 px` at `[280, 231, 295, 242]` + `4 px` at `[295, 243, 296, 245]`** — confirmed unintended transparent slit along the shoulder crest where the right wing's tucked teal padding pulled away from the shoulder ridge. |
| **`F05` (`DOWN POWER`)** | `582 px` — legitimate open sky above the lowered wing arm. Also `114 px` at `[330, 259, 366, 272]` — narrow open air space between the upward-billowing lower wing scallop and the top of the curled orange tail (pinched closed at right by wingtip scallop). | `1 px` AA dot at `[277, 210]` and `[268, 221]`. |

### 1.2 Horn-Wing Seam at `F06` (`6×` & `8×` — see `qa_f06_horn_6x_8x_ownership.png`)
Exact layer ownership analysis (`body_base` shifted `-4 px` vs `left_wing` rotated `-3.2°`):
- **Primary Owner = `layer_body_base.png`:** A **`46 px` frozen orange wing-horn shard** (`x=162..170, y=58..73`, sitting strictly to the **left** of the left ear horn's dark navy outline) had remained on `body_base`. When `left_wing` rotated downward at `F06`, that frozen shard stayed stationary on `body_base`, creating a visible double-horn step and a **`6 px` compositing gap (`RED`)** at `[[158,64], [159,64], [159,65], [160,66], [161,66], [161,67]]` where both layers had `A <= 20`.

### 1.3 Full 12-Frame Sweep (`F00..F11`)
- **Detached pixels (`fg_components > 1`):** **`0` frames** (`fg_components == 1` across all 12 frames).
- **Unintended defect hole pixels across all 12 frames (excluding intentional V8 pockets & pinched sky):** **`354 px` total** (including the `61 px` F03 shoulder hole, `28 px` crown hole at F01, `12 px` ear hole, `6 px` F06 horn hole, and a `1 px` V8 foot pinhole at `[156, 446]`).
- **Temporal color drift:** `orange_drift_rgb = 0.00`, `teal_drift_rgb <= 2.24`.

---

## 2. Minimal Localized Patch Applied (3 Targeted Layer Fixes Only)

1. **Patch A (`layer_body_base_patched.png`):**
   - Traced the exact left dark-navy outline of the left ear horn directly on `V8` (`y=60..92`) and removed the **`46 px` frozen orange wing-horn shard** strictly left of that outline.
   - Sealed the `1 px` pinhole at `[156, 446]`.
2. **Patch B (`layer_left_wing_patched.png`):**
   - Reclaimed the exact `46 px` original `V8` pixels onto `left_wing` and extended smooth tucked teal/orange backing behind the ear horn & crown (`x=154..254, y=60..120`, strictly inside V8 envelope + 2px horn-junction bridge).
3. **Patch C (`layer_right_wing_patched.png`):**
   - Extended clean interior teal shoulder padding behind the orange shoulder crest (`x=260..312, y=218..264`, `max_dist=28`) to seal the **`61 px` F03 shoulder-crest hole**.

### Before vs After Defect Summary (All 12 Frames — see `comparison_v3_before_vs_patched.png`)
| Metric | V3 (Before) | V3 Patched (After) |
|---|---:|---:|
| Detached foreground islands (`F00..F11`) | `0` | **`0`** (`fg_components = 1` on all 12 frames) |
| `F03` shoulder-crest unintended hole | **`65 px`** | **`1 px`** (single sub-pixel AA dot at `[271, 224]`) |
| `F06` frozen orange shard on `body_base` | **`46 px`** (double-horn artifact) | **`0 px`** (eliminated) |
| Total defect hole px across all 12 frames | **`354 px`** | **`26 px`** (**`-92.7%`**, only isolated `1–3 px` sub-pixel AA dots) |
| Orange / Teal median RGB drift | `0.00` / `2.24` | **`0.00` / `2.24`** (unchanged) |

*(Honest macro note: at `8×` magnification on `F06`, `7` isolated 1–3 px AA dots remain along `[163..169, 64..67]`; invisible at `512×512` and game scale.)*

---

## 3. Godot 4.8 Runtime Validation (Vulkan 1.4.357 · GTX 1650)

- Imported `res://assets/spritesheet_wing_flap_v3_patched_12f.png` (`compress/mode=0` Lossless, `process/fix_alpha_border=true`, `mipmaps/generate=false`) — `Import exit: 0`.
- `animations_loaded = ["idle", "wing_flap"]` (`12` frames @ `12.0 FPS`, `loop = true`).
- `observed_wing_flap_frames = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]`.
- Single `wing_flap`: **`102.2 FPS`**, **`3` draw calls**.
- Dual `Idle V3` + `Wing Flap V3 (QA Patched)`: **`4` draw calls**, **`29.28 MB` TexMem**.
- Stress `25` creatures `wing_flap`: **`102.0 FPS`**, **`3` draw calls**, **`60.38 MB` VideoMem**.

---

## 4. Artifacts Committed

- `outputs/l25_anim_wing_flap_v3_patched/`:
  - `qa_f03_f05_wingroot_alpha.png` — F03 & F05 wing-root alpha topology (Checker / Alpha / Green-Red Topo / Magenta)
  - `qa_f06_horn_6x_8x_ownership.png` — F06 6× & 8× horn-wing seam with exact pixel ownership map
  - `comparison_v3_before_vs_patched.png` — 3-row Before vs After comparison (F03 shoulder, F06/F03 8× horn, F05 wing root)
  - `spritesheet_wing_flap_v3_patched_12f.png`, `charizard_wing_flap_v3_patched_12f.gif`, `qa_patch_audit.json`, patched layers
- `godot_project/`: updated `charizard_multi_anim_frames.tres`, `assets/spritesheet_wing_flap_v3_patched_12f.png`, `benchmark_output/wing_flap/{godot_wing_flap_summary.png, 01..05*.png, godot_wing_flap_metrics.json}`
