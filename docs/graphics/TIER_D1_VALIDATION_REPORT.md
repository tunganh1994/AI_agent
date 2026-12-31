# Tier D.1 — Combat & Asset Integration Validation Report (POC-001)

- **Status:** `REVIEW` (pending PO/reviewer visual & technical sign-off; **NOT** self-approved)
- **Asset ID:** `CREATURE-006` (MONSTERBOUND Chibi Charizard)
- **Immutability Guarantee:** All existing animations (`V8`, `Idle V3`, `Wing Flap V1–V3 Patched`, `Attack V1`, `Hit V1`, `KO V1`) and `charizard_multi_anim_frames.tres` remain **100% untouched**. All Tier D.1 optimized atlases and test harnesses are stored separately for clean Before/After auditing.

---

## 1. Forensic Investigation — Reported "Ghost Silhouette" in Stage 1 & Stage 2

### Method
1. **Runtime Scene-Tree & Ownership Audit (`godot_d1_combat_suite.json`):** Verified live in Godot 4.8 across all 5 animations (`idle`, `wing_flap`, `attack`, `hit`, `ko`):
   - `animated_sprite_count = 1` (strictly one `AnimatedSprite2D` node in the entire scene tree while playing every clip)
   - `sprite_visible = true`, `sprite_modulate_rgba = [1.0, 1.0, 1.0, 1.0]`
   - Zero unreleased sprites, zero duplicate nodes, zero transition ghosting.
2. **Pixel-Level Outside-Silhouette Diff (`ghost_silhouette_forensic_proof.png`, `ghost_forensic_audit.json`):** Compared the exact Godot Vulkan capture (`01_stage1_area2d_hit_f00.png`, `1280×720`) directly against source `spritesheet_hit_v1_8f.png` Frame `0` composited on identical `BG_GRASS` (`#3D8B40`) at scale `0.86`:
   - Total non-background pixels outside exact `F00` silhouette: `8,409 px`
   - Pixels accounted for by expected overlays (green `Line2D` Hurtbox wireframe + HP bar/damage label + incoming enemy projectile): **`8,409 px`**
   - **Unexplained ghost pixels outside silhouette:** **`0 px`**

### Root Cause & Architectural Takeaway
- **Not a Godot rendering or animation-transition bug.**
- The visual impression of a "faded/semi-transparent silhouette" in the downscaled Stage 1/Stage 2 summary was caused by the **`28%` warm white-pink impact flash baked directly into `hit F00`** (`navy (44,40,62)` outline softened to lavender-gray `(103,89,99)`), combined with the bright green `Line2D` Hurtbox debug box overlaid across the torso.
- **Production Recommendation (preserving current `hit_v1` unchanged):** Keep future production spritesheets free of baked flash tints and apply hit-flash dynamically via a Godot `CanvasItem` shader uniform (`flash_amount`), preserving crisp dark outlines at all times.

---

## 2. Exhaustive Godot 4.8 `Area2D` Combat Edge-Case Validation (`godot_d1_combat_suite.json`)

Executed live on **Godot Engine `4.8-stable (official)`**, **Vulkan 1.4.357 Forward+**, **NVIDIA GeForce GTX 1650** (`res://scenes/charizard_combat_d1_validation.tscn -- --run-d1-suite`).

### A. Exhaustive Attack Interruption Matrix (`F00..F13` — All 14 Frames)

| Interrupt Frame Window | Tested Frames | `state_after_hit` | `release_fired_count` | Expected | Recovered to `idle` | Result |
|---|---|---|---:|---:|---|---|
| Pre-Release (`F00–F04`) | `F00, F01, F02, F03, F04` | `HIT` (`hit`) | **`0`** | `0` | `true` | **5/5 PASS** |
| Same-Tick Pre-Dispatch Race (`F04→F05`) | Preempts `F05` | `HIT` (`hit`) | **`0`** | `0` | `true` | **PASS** |
| At Release (`F05`) | `F05` (post-dispatch) | `HIT` (`hit`) | **`1`** | `1` | `true` | **PASS** |
| Active / Recovery / Settle (`F06–F13`) | `F06..F13` (8 frames) | `HIT` (`hit`) | **`1`** | `1` | `true` | **8/8 PASS** |

- Clearing `_active_cast_id = -1` immediately on `HIT`/`KO` guarantees **0 dangling callbacks** and **0 double-fires** across all 14 frames.

### B. Multi-Collider, Simultaneous Multi-Projectile & Post-KO Stress Tests

| Test Case | Scenario (Exact Same Physics Tick) | Observed Result | Pass |
|---|---|---|---:|
| **M1 — Multi-Collider Same `attack_id`** | 2 overlapping `Area2D` hitboxes sharing `attack_id = 500` (`30 DMG` each) | `hits_applied = 1`, `HP: 100 → 70` (single-hit guard blocked 2nd collider) | **PASS** |
| **M2 — 3 Distinct Projectiles Simultaneous** | 3 `Area2D` projectiles (`attack_id = 601, 602, 603`, `20 DMG` each) | `hits_applied = 3`, `HP: 100 → 40` (each unique ID applied strictly once) | **PASS** |
| **M3 — Simultaneous Lethal Overkill** | 3 `Area2D` projectiles (`30 DMG` each) on `HP = 40` | `hits_applied_before_ko = 2`, `HP = 0`, **`ko_triggers = 1`** (3rd hit blocked immediately on same tick; `Hurtbox.monitorable = false`) | **PASS** |
| **M4 — Post-KO Disabled Hurtbox** | New `Area2D` hitbox (`attack_id = 801`, `50 DMG`) overlapping knocked-out Charizard | **`post_ko_area_entries = 0`**, `HP = 0`, remains locked on `ko (F11)` | **PASS** |

- **Overall D.1 Combat Suite:** **`all_d1_combat_tests_pass = true`** (`0` script errors/warnings).
- **Server-Authoritative Note:** As aligned with Architecture, this `Area2D` layer validates client/local combat presentation and deterministic state transitions; online MONSTERBOUND will keep authoritative HP/damage resolution strictly on the game server.

---

## 3. Texture Memory Optimization Benchmark (Before vs After in Godot 4.8 Vulkan)

All 5 animations (`58` frames total: `idle 12`, `wing_flap 12`, `attack 14`, `hit 8`, `ko 12`) packed into a separate mobile-safe (`<= 4096×4096`) shared atlas (`4000×3036`, `4 px` gutter, `AtlasTexture.margin` preserving exact `512×512` virtual anchor) and benchmarked in **3 isolated Godot 4.8 Vulkan processes** (`res://scenes/charizard_atlas_benchmark.tscn`):

| Configuration | Texture Count & Size | Godot `TextureMem` | Reduction vs Baseline | Sprite-Only Est. VRAM* | Sprite Visual Quality (PSNR / MAE vs Baseline) |
|---|---|---:|---:|---:|---|
| **Baseline** (`charizard_multi_anim_frames.tres`) | 5 sheets (`58 × 512×512`, Lossless) | **`63.28 MB`** | — | `~58.0 MB` | Reference (`∞ dB`) |
| **Opt A — Trimmed Shared Atlas (Lossless)** | 1 atlas (`4000×3036`, `compress/mode=0`) | **`52.16 MB`** | **`-17.57%`** | `~46.3 MB` | **`68.19 dB`** (`MAE = 0.006 RGB`, zero visible diff) |
| **Opt B — Trimmed Shared Atlas (GPU VRAM BC7)** | 1 atlas (`4000×3036`, `compress/mode=2`, `high_quality=true`) | **`17.00 MB`** | **`-73.14%`** | **`~11.6 MB` (`-80.0%`)** | **`45.55 dB`** (`MAE = 0.348 RGB`, zero visible halo/bleed) |

*\*Godot Forward+ base viewport/render-target overhead is ~5.3–5.4 MB across all 3 runs; subtracting that baseline shows sprite-only VRAM drops from `~58.0 MB` → **`~11.6 MB`** (`-80.0%`) at full native `512×512` resolution.*

### Honest Observations on Optimization
1. **Frame Deduplication (`0/58` exact duplicates):** Because every frame across the 5 animations has subtle continuous motion (breathing, tail flame flicker, wing motion), byte-exact SHA-256 deduplication found `0` identical cells. Frame sharing can be unlocked later if `Attack F13` and `Hit F07` explicitly reference `Idle F00` in animation metadata instead of exporting separate settle frames.
2. **Draw Calls in Showcase (`12` across all 3 runs):** In the 5-creature showcase scene, `Label` nodes were added interleaved with `AnimatedSprite2D` nodes (`spr0, lbl0, spr1, lbl1...`), which breaks Godot 2D batching between sprites. Moving labels onto a separate `CanvasLayer` / UI group allows all 5 animations sharing Opt A/B's single atlas to batch into `1` sprite draw call.
3. **Mobile Scaling Projection:** At `~11.6 MB` per creature (full `512×512` BC7/ASTC) — and `~2.9 MB` per creature if exported at `256×256` mobile LOD — a full party + enemy roster (`12–20` distinct creatures) stays comfortably inside mobile GPU budgets.
