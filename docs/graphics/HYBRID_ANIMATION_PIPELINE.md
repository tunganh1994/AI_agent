# NGS Hybrid 2D Animation Pipeline

- **Status:** Active Design (Tier A Idle Prototype Implemented in `l25_anim_idle_v1/`)
- **Primary Source Baseline:** `CREATURE-006_CHARIZARD_L25_v7_rgba.png` (immutable — never overwritten)
- **Branch:** `fix/live-llm-pipeline`

---

## 1. Architectural Decision: Why Hybrid Rigging (NOT Per-Frame img2img)

Independent img2img generation per animation frame causes **temporal inconsistency**:
- Eyes, horns, belly contour, wing veins, and navy outline thickness drift between frames.
- Colors flicker frame-to-frame.
- Fixing 8–16 inconsistent frames costs more than building a clean rig.

NGS adopts a **Hybrid 2D Animation Pipeline**:
1. **Part Segmentation & Pivot Rigging:** Separate independently moving parts from the approved RGBA sprite (`flame`, `tail`, `wing`, `eyelids`, `torso/head`, `pinned feet`).
2. **Deterministic Deformation & Keyframing:** Drive smooth cyclic motion (breathing, tail sway, wing flap, flame flicker, blink) with exact mathematical curves and **zero palette/identity drift**.
3. **Targeted Local Generation/Inpainting (Only When Needed):** Reserve diffusion/inpainting strictly for extreme pose changes that cannot be deformed cleanly (e.g. open roaring mouth or extended claws in Attack).
4. **Automated Temporal QA:** Measure per-frame alpha coverage, palette drift (median RGB/HSV delta vs frame 0), foot-pin stability, and visual seam checks before human/PO review.

---

## 2. Three-Tier Production Roadmap

| Tier | Animation | Technique | Status |
|---|---|---|---|
| **Tier A** | **Idle** (4–8 frames, looping) | Breathing deformation (feet pinned), independent tail flame flicker + sway, subtle wing/tail breathing, crisp cel-shaded eye blink | **Prototype in `l25_anim_idle_v1/`** |
| **Tier B** | **Wing Flap** (6–8 frames, looping) | Articulated wing rotation + secondary membrane flex around shoulder joint; subtle torso bob; head/face/feet locked | Planned (after Tier A review) |
| **Tier C** | **Attack** (wind-up → roar → flame stream → recover) | Rigged body anticipation + targeted local inpaint for mouth/jaw pose + particle/VFX flame stream + return to Idle | Planned (after Tier B review) |

---

## 3. Layer Stack & Pivot Specification (Charizard POC-001, `512×512`)

1. **Back / Secondary Layer:** Far wing tip / tail loop background.
2. **Base Body & Head Layer:** Torso, legs, head, horns — **feet pinned at ground baseline** (`y >= 445`) so there is zero sliding/floating.
3. **Wing Membrane & Frame Layer:** Articulated at shoulder pivot; rotates independently with slight scale flex.
4. **Tail Flame Layer:** Segmented independently from tail tip (`~x=69, y=304`); flickers with independent vertical stretch, wave shear, and subtle warm tip pulse.
5. **Eyelid Blink Overlay:** Crisp native-orange cel-shaded lid fill + dark navy curved closed-lash stroke matching the V4/V7 eye bounds (`left eye` + `right eye` separately).

---

## 4. Temporal Consistency QA Gates

Every animation export must report:
- **Source SHA-256** (proving source `V7` is unmodified).
- **Palette Drift vs Frame 0:** Median RGB delta on orange skin and wing teal across all frames (target `< 2.0`).
- **Foot-Pin Stability:** Ground contact `max_y` delta across all frames (target `≤ 1 px`).
- **Loop Continuity:** Seamless periodic `sin(2π·t/T)` curves so frame `N-1 → 0` loops cleanly.
- **No Halo / No Lost Alpha:** Verified on dark and colored game backgrounds.
- **Human/PO Review Gate:** AI never self-marks animations as `approved`.

---

## 5. Godot 4 Export Contract

- Horizontal RGBA spritesheet: `spritesheet_<anim>_<N>f.png` (`512*N × 512`).
- Frame metadata JSON: `fps`, `frame_count`, `frame_size`, `loop`, `pivots`, `source_sha256`.
- Ready for Godot 4 `AnimatedSprite2D` (`SpriteFrames` atlas cut) once approved for integration.
