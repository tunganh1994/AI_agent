# POC-001 — V7 Alpha Extraction (RGBA Cutout) Report

- **Branch:** `fix/live-llm-pipeline`
- **Source (v6, preserved untouched):** `game-workspace/MONSTERBOUND/poc/POC-001_CHARIZARD/outputs/l25_geometry_v6/CREATURE-006_CHARIZARD_L25_geometry_v6.png` (`sha256: 4979e442bfa1d433d92bdc00c848be2dc8e2c87c01a9107ea206e41ec94ea699`)
- **Output (v7 RGBA):** `CREATURE-006_CHARIZARD_L25_v7_rgba.png` (`sha256: 97a9e61062594c7d66b8a62c037d52fef433a4119dae4628bd3fed49ae9e3eeb`)
- **Originals verified untouched:** `L25`, `V6` (`originals_unchanged = true`)
- **Status:** `REVIEW` — **PENDING_HUMAN_AND_GPT_REVIEW** (NOT approved; animation and Godot integration remain paused)

---

## 1. Method (NO Global White Deletion)

1. **Border-connected flood fill** against measured border background median (`[241.0, 242.0, 242.0]`), ensuring internal white/cream regions (**eyes/sclera/catchlights, fangs, cream belly, claws**) can **never** be deleted.
2. **Ground shadow removal:** Removes the baked pale cool blue-gray shadow oval below the feet (`y >= 400`, `B >= R-2`, `R>=170, G>=185, B>=200`) so the game engine can render dynamic shadows.
3. **Enclosed pocket check:** Verified no enclosed neutral background pockets remain unremoved (`enclosed_pockets_removed: []`).
4. **Anti-aliased edge matting & color decontamination:**
   - Solves `F = (C - (1 - α)·B) / α` on the 1–2 px semi-transparent boundary ring.
   - Ramps alpha smoothly for low-chroma navy-to-white AA pixels and blends faint neutral fringe pixels toward the median dark navy outline RGB to suppress white halos on dark/colored backgrounds.
   - Zeroes RGB of fully transparent pixels (`A = 0 → RGB = 0`) to prevent bilinear bleed in Godot/Unity.

---

## 2. Alpha Coverage & Edge Telemetry

| Metric | Value |
|---|---|
| Total pixels (`512×512`) | `262,144 px` |
| Transparent (`A = 0`) | `150,421 px` |
| Semi-transparent AA edge (`0 < A < 255`) | `1,680 px` |
| Fully opaque (`A = 255`) | `110,043 px` |
| **Alpha coverage** | **`42.62%`** |
| Bright white halo edge px (non-flame, on `#121620`) | **`0 px`** |
| Eyes (sclera + catchlights) | **`100.0%` opaque** (`min_alpha = 255`) |
| Mouth / fangs | **`100.0%` opaque** (`min_alpha = 255`) |
| Cream belly | **`100.0%` opaque** (`min_alpha = 255`) |
| Left/right feet boxes (incl. transparent toe gaps) | `73.04%` / `75.00%` opaque (claws visually intact) |

---

## 3. Honest Visual QA (4 Backgrounds + Dark Zoom)

Tested in `comparison_alpha_v7.png`:
- **Checkerboard:** Crisp cutout, all gaps around legs/tail/wing/flame transparent.
- **Light BG (`#F5F7FA`):** Clean, indistinguishable from original character silhouette.
- **Dark BG (`#121620`):** No white halo across head, horns, flame, wings, or feet; dark navy outline preserved cleanly.
- **Colored BG (Grass `#3D8B40`):** Clean integration ready for game scenes.
- **Minor zoomed note:** At extreme pixel zoom on `#121620`, a few isolated 1px muted-gray AA pixels remain barely visible right along the outermost pixel of the left claw tips and the curve under the tail, negligible at `512×512` and normal game scale.

---

## 4. Artifacts in This Directory

- `CREATURE-006_CHARIZARD_L25_v7_rgba.png` — `512×512` RGBA cutout
- `alpha_mask_v7.png` — grayscale alpha channel
- `comparison_alpha_v7.png` — 2-row `2048×968` QA strip (4 backgrounds + 4 dark-bg edge zooms)

---

## 5. Next Gate

- AI does **not** self-mark this asset as `approved`.
- Ready for PO/GPT review of the RGBA cutout before designing the **animation pipeline** and **Godot integration**.
