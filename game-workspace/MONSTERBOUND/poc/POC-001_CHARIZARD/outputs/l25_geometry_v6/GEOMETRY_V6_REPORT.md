# POC-001 — V6 Head & Muzzle Geometry Verification + Internal Landmark Restoration

- **Branch:** `fix/live-llm-pipeline`
- **Source (v5 baseline, preserved untouched):** `game-workspace/MONSTERBOUND/poc/POC-001_CHARIZARD/outputs/l25_color_v5/CREATURE-006_CHARIZARD_L25_color_v5.png` (`sha256: 522bd3312956f4c37f538cbff6c61009b7402abf8d06cf017ddb331b6f3c3cf9`)
- **Output (v6):** `CREATURE-006_CHARIZARD_L25_geometry_v6.png` (`sha256: 4979e442bfa1d433d92bdc00c848be2dc8e2c87c01a9107ea206e41ec94ea699`)
- **Originals verified untouched:** `L25`, `V3`, `V4`, `V5` (`originals_unchanged = true`)
- **Status:** `REVIEW` — **PENDING_HUMAN_AND_GPT_REVIEW** (NOT approved; alpha extraction and animation remain paused)

---

## 1. Key Data-Driven Discovery (Why We Did NOT Warp the Outer Silhouette)

Before editing any pixels, we generated `silhouette_grid_bench_vs_v5.png` overlaying dark navy outlines of **Benchmark (green)** vs **V5 (magenta)**:

| Metric (Head Box `110..280, 50..242`) | Value |
|---|---|
| Head foreground IoU | **`0.8517`** |
| Outline pixels aligned within `≤2 px` | **`95.98%`** |

Scanline left-edge deltas (`Benchmark - V5`):
- `y=120`: `-1 px` | `y=140`: `0 px` | `y=160`: `0 px` | `y=175`: `+1 px` | `y=185`: `-2 px` | `y=195`: `0 px` | `y=205`: `+1 px` | `y=215`: `+2 px` | `y=225`: `-2 px`

**Finding:** Because V5 descended from ControlNet Lineart (`L25`), the **outer silhouette of the head, horns, muzzle, and jaw is already aligned within 0–2 px of Benchmark**. Blindly warping the head/muzzle would have destroyed that alignment.

What actually created the perception of a "longer/narrower/less chibi" face was **missing/faint internal facial landmarks**:
1. Faint straight brow ticks instead of rounded cel-shaded brow curves.
2. Pale smudged nostrils instead of crisp dark navy teardrops (making the muzzle look blank and elongated).
3. Muddy brownish mouth interior & short faded smile line instead of a crisp dark navy smile curve, coral-pink tongue, and crisp white fangs.

---

## 2. Surgical Edit Applied (Non-SD, Zero Silhouette Warp)

Three separate tight internal masks (explicitly excluding V4 eye masks):

| Mask | Pixels | Purpose |
|---|---:|---|
| `mask_v6_brows.png` | `1,359 px` | Restores rounded brow curves & subtle warm cel-shade brow crease framing both eyes |
| `mask_v6_nostrils.png` | `340 px` | Restores crisp dark navy teardrop nostrils anchored at Benchmark coordinates |
| `mask_v6_mouth.png` | `1,326 px` | Restores navy smile corner line, dark mouth cavity, coral-pink tongue, and white fangs |
| **Combined** | **`3,025 px`** | `~1.15%` of `512×512` image |

**Strict immutability verification:**
- `outside_mask_diff_channels_vs_v5 = 0` (outer head silhouette, horns, neck, wing, belly, tail, flame, body bit-identical to V5)
- `eyes_diff_channels_vs_v5 = 0` (V4 eyes bit-identical)
- `L25`, `V3`, `V4`, `V5` SHA-256 unchanged

---

## 3. Honest Visual QA

| Area | Status | Notes |
|---|---|---|
| Outer silhouette (head, horns, muzzle, jaw) | **Preserved** | Confirmed `95.98%` within `2 px` of Benchmark; zero warp applied. |
| Brow curves & expression | **Restored** | Soft rounded cel-shaded brows frame eyes warmly; matches chibi friendliness. |
| Nostrils & perceived muzzle shape | **Restored** | Crisp navy teardrop nostrils anchor the muzzle so it no longer looks stretched. |
| Mouth, smile line, tongue & fangs | **Restored** | High-contrast coral tongue, crisp fangs, and clean dark navy smile curve. |
| V4 eyes | **Bit-identical** | `0` diff channels. |
| Neck, wings, belly, flame, body | **Bit-identical** | `0` diff channels outside the 3 internal masks. |
| Minor seam note (zoomed QA) | **Minor** | At 4× zoom, a tiny sliver of lighter background edge sits along the outer lower-left lip curve (`x~146..155, y~225..232`); barely visible at `512×512`. |
| Remaining macro difference | **Not edited** | Body/torso proportions & subtle background tone (`#F3F4F6` vs `#F5FAFF`) unchanged by design; outer silhouette of face already matches Benchmark. |

---

## 4. Artifacts in This Directory

- `silhouette_grid_bench_vs_v5.png` — 3-panel coordinate grid (`BENCHMARK | V5 | GREEN=BENCH, MAGENTA=V5 OVERLAP`)
- `mask_v6_brows.png`, `mask_v6_nostrils.png`, `mask_v6_mouth.png` — 3 separate internal feature masks
- `CREATURE-006_CHARIZARD_L25_geometry_v6.png` — full `512×512` V6 output
- `comparison_geometry_v5_vs_v6.png` — 2-row `2048×994` comparison strip with zoomed face & silhouette overlay

---

## 5. Next Gate

- AI does **not** self-mark this asset as `approved`.
- Ready for PO/GPT full static-asset review (V6 vs Benchmark) before deciding on **alpha extraction** (background removal) and **Godot/animation prep**.
