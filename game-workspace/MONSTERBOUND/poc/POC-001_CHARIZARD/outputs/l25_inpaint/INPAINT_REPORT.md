# POC-001 — L25 Local Inpainting Report

- **Branch:** `fix/live-llm-pipeline`
- **Baseline (untouched):** `game-workspace/MONSTERBOUND/poc/POC-001_CHARIZARD/outputs/lineart_sweep/CREATURE-006_CHARIZARD_lineart_L25.png`
- **Status:** `REVIEW` — **PENDING_HUMAN_AND_GPT_REVIEW** (NOT approved; no alpha extraction or animation started)

---

## 1. Purpose & Scope

Following GPT review of commit `492c7a9`:
- ControlNet **Lineart** is selected.
- **`L25` (`denoise=0.25`)** is the baseline (preserved untouched, never overwritten).
- Local inpainting targets **only** two minimal masked regions:
  1. **Belly region** (`mask_belly_refined.png`, `2685 px`, bbox `[182, 270, 254, 320]` — `223 px` of orange chest excluded so the border cannot bleed).
  2. **Face defects** (`mask_face.png`, `581 px`, 2 connected components: brow dot between eyes + extra upper-right eyelash tips).
- Whole head/body were **not** masked. Outside-mask pixels are bit-identical to `L25` (`outside_mask_diff_channels = 0`).

---

## 2. Method & Failure Note (v1 vs v2)

### v1 Attempt (Rejected — Gray/Teal Artifact)
- Used ComfyUI `VAEEncodeForInpaint` (`grow_mask_by=2`, `denoise=0.45`, `steps=24`, `cfg=7.0`, `seed=2026`) on `DreamShaper_8_pruned.safetensors` (a non-inpaint checkpoint).
- **Result:** Because `VAEEncodeForInpaint` fills masked regions with mid-gray before denoising, `denoise=0.45` was insufficient to repaint flat cream/orange cleanly, leaving a **grayish-teal smudge on the belly** and a **teal blob on the right eyelid**.

### v2 Run (Committed Output)
- **Step 1 — Color-matched harmonic prefill:** Laplace interpolation inside each mask using only tone-matched untouched neighbors (`cream` for belly, `orange` separately for each face component) to eliminate outline/eye/chest color bleed.
- **Step 2 — ComfyUI `VAEEncode` img2img polish (not gray-fill):** `DreamShaper_8_pruned.safetensors`, `--lowvram --fp32-vae`, `seed=2026`, `steps=20`, `cfg=7.0`, `denoise=0.22`, `euler`/`normal`.
- **Step 3 — Strict masked composite:** Only pixels inside the refined binary masks were written onto untouched `L25` (`0` diff channels outside masks).

---

## 3. Telemetry

| Metric | Value |
|---|---|
| ComfyUI startup | `8.14 s` |
| Pass 1 (belly polish) | `22.47 s`, `2685 px` composited, VRAM `1703 / 4096 MiB` |
| Pass 2 (face polish) | `22.32 s`, `581 px` composited, VRAM `1703 / 4096 MiB` |
| Idle VRAM | `0 MiB` used (`3935 MiB` free) |
| Outside-mask diff channels | **`0`** (bit-identical to `L25`) |
| Server cleanup | Terminated cleanly after run |

---

## 4. Honest Visual QA

### Local Defects — Status
| Defect | Result | Notes |
|---|---|---|
| Dot between eyes (brow dot) | **Fixed** | Removed completely; blends smoothly with surrounding orange cel-shading. |
| Extra upper-right eyelash tips | **Mostly fixed** | Heavy curled lash tips removed without teal bleed; minor natural corner eyelid taper remains. |
| Belly V-line & top tick | **Partially fixed** | Gray smudge from v1 is gone and V-line is strongly softened, but **faint residual seam** along the lower edge of the belly polygon, a **tiny white specular dot** in the belly center (from SD polish), and a **small top vertical tick** near the chest border remain visible. |

### Structural Differences — NOT Fixed (Out of Scope for Minimal Inpainting)
| Feature | Benchmark Target | L25 After Inpaint |
|---|---|---|
| Eyes | Large, round, bright blue | Smaller, more teal |
| Head shape | Wide, round chibi | Slightly taller/narrower |
| Muzzle | Short, wide | Slightly longer |
| Torso | Short, sturdy | Slightly longer/slimmer |
| Wing teal | Bright turquoise, higher contrast | Slightly darker, lower contrast |

---

## 5. Artifacts in This Directory

- `mask_belly.png` — original belly mask polygon
- `mask_belly_refined.png` — interior belly mask excluding orange chest/border
- `mask_face.png` — minimal brow dot + upper-right eyelash mask
- `mask_overlay_preview.png` — visual overlay of exact masks used (red=belly, blue=face)
- `CREATURE-006_CHARIZARD_L25_inpaint_belly.png` — intermediate output after Pass 1 (belly)
- `CREATURE-006_CHARIZARD_L25_inpaint_final.png` — final output after Pass 1 + Pass 2
- `comparison_l25_before_after.png` — 4-panel `2048×548` strip (`BENCHMARK | L25 BEFORE | MINIMAL MASKS | L25 AFTER INPAINT (V2)`)

---

## 6. Governance & Next Gate

- AI does **not** self-mark this asset as `approved`.
- `CREATURE-006_CHARIZARD_lineart_L25.png` remains untouched.
- **Alpha extraction** and **animation** remain **paused** pending PO/GPT review of `comparison_l25_before_after.png`.
- If PO wants a cleaner belly before deciding on structural adjustments, a tiny follow-up harmonic-only patch (skipping SD polish on the flat cream belly) can remove the residual polygon seam, white dot, and top tick in seconds.
