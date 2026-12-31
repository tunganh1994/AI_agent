# Tier D.1.1 — Cross-Platform Texture Validation, Post-Release Projectile Survival & 5-Anim Shared Atlas Report (POC-001)

- **Status:** `REVIEW` (final closing validation for POC-001 creature pipeline — pending PO/reviewer approval; **NOT** self-approved)
- **Asset ID:** `CREATURE-006` (MONSTERBOUND Chibi Charizard — 5 animations, 58 frames total)
- **Immutability Guarantee:** `V8`, `Idle V3`, `Wing Flap V1–V3 Patched`, `Attack V1`, `Hit V1`, `KO V1`, and `charizard_multi_anim_frames.tres` remain **100% unchanged**.

---

## 1. Cross-Platform GPU Texture Compression Benchmark (`ASTC 4×4`, `ETC2`, `BC7` vs `Lossless`)

Measured using **Godot 4.8 (`4.8-stable`) native built-in GPU texture encoders & decoders** directly on the `4000×3036` mobile-safe shared atlas (`charizard_all5_trimmed_atlas_lossless.png`, packing all 5 animations / 58 frames):

| Format | Target Platform | Compressed GPU Buffer | Reduction vs Untrimmed (`58.00 MB`) | Encode Time (Godot 4.8) | Foreground RGB PSNR | Alpha-Edge MAE (0–255) | Alpha-Edge Max Err | Visual QA Verdict |
|---|---|---:|---:|---:|---:|---:|---:|---|
| **Lossless RGBA8** (`FORMAT_RGBA8`) | Reference | `46.33 MB` | `-20.1%` | `0 ms` | `∞ dB` | `0.000` | `0` | Reference |
| **ASTC 4×4** (`FORMAT_ASTC_4x4`, enum `35`) | **Modern Mobile (Android / iOS)** | **`11.58 MB`** | **`-80.03%`** | `13,392 ms` | **`38.16 dB`** | `3.275` | `92` | **Best visual quality (sharper than BC7, zero white halo); slower CI import** |
| **BC7 / BPTC** (`FORMAT_BPTC_RGBA`, enum `22`) | **Desktop (Vulkan / DX12)** | **`11.58 MB`** | **`-80.03%`** | `2,692 ms` | **`35.05 dB`** | `3.605` | `46` | **Clean desktop default, fast import, zero white halo** |
| **ETC2 RGBA8** (`FORMAT_ETC2_RGBA8`, enum `31`) | **Legacy Android Fallback** | **`11.58 MB`** | **`-80.03%`** | **`190 ms`** | `29.35 dB` | **`2.976`** | **`29`** | **Ultra-fast import, clean alpha edge, visible 4×4 color blockiness at 3× zoom (acceptable fallback)** |

### Technical Notes & Hardware Honesty
1. **Recommended Export Strategy for MONSTERBOUND:** Use **ASTC 4×4** for modern Android/iOS builds, **ETC2 RGBA8** only for legacy Android fallback devices, and **BC7/BPTC** for Windows/Desktop builds (all sharing the exact same trimmed `4000×3036` atlas source).
2. **ASTC 8×8 Observation:** When calling `Image.compress(COMPRESS_ASTC, COMPRESS_SOURCE_SRGB, ASTC_FORMAT_8x8)` on `4000×3036` (height `3036` is divisible by 4, not 8), Godot 4.8 resolved to `FORMAT_ASTC_4x4` (`11.58 MB`). If 8×8 ultra-compact mobile compression (`~2.9 MB`) is tested in future mobile builds, atlas height must be padded to a multiple of `8` (`3040`) and validated for cel-shaded outline sharpness.
3. **Hardware Honesty Disclaimer:** Encoding times, exact compressed byte buffers (`11.58 MB`), and decoded pixel/alpha-edge quality were measured via Godot 4.8's real native encoders/decoders on Windows desktop (GTX 1650). Real on-device Android/iOS GPU frame timing still requires physical mobile device testing when moving to mobile production builds.

---

## 2. Post-Release (`F05`) Interrupt — Independent Projectile Survival Verification

Executed live in **Godot 4.8 Vulkan** (`res://scenes/charizard_d11_validation.tscn -- --run-d11`, `godot_d11_runtime_metrics.json`):

| Event (`elapsed_ms`) | Charizard State / Frame | Independent Fireball | Target Dummy HP |
|---:|---|---|---:|
| `0 ms` | `ATTACK (F00)` | — | `100 / 100` |
| `409 ms` | `ATTACK (F05)` — `f05_attack_release_emitted` | Spawned under `Arena` (decoupled from Charizard!) | `100 / 100` |
| **`442 ms`** | **Interrupted by Enemy `Area2D` (`-30 DMG`, HP `100 → 70`) → switches immediately to `HIT (F00)`** | **`projectile_still_alive = true` (continues flying left!)** | `100 / 100` |
| **`833 ms`** | **Still in `HIT (F04)`** | **Collides via `Area2D.area_entered` → deals `-35 DMG` & despawns** | **`65 / 100`** |
| `1116 ms` | `IDLE (F00)` (`charizard_recovered_to_idle = true`) | Despawned cleanly | `65 / 100` |

- **Result:** **`d11_runtime_all_pass = true`** — confirms that interrupting `attack` into `hit` immediately after `F05` release NEVER deletes or cancels an already-spawned independent projectile.

---

## 3. 5-Animation Shared Atlas — Exact Pivot Alignment, Zero Bleeding & Batching Proof

1. **Mathematical Verification Across All `58/58` Packed Frames (`cross_platform_compression_report.json`):**
   - `frames_verified = 58` (`idle 12`, `wing_flap 12`, `attack 14`, `hit 8`, `ko 12`)
   - **`max_pivot_drift_x_px = 0.0`**, **`max_pivot_drift_y_px = 0.0`** (exact `512×512` coordinate reconstruction via `AtlasTexture.margin`)
   - **`max_lossless_reconstruction_diff_rgba = 0`**
   - **`gutter_bleed_pixels_across_all_58_cells = 0`** (`4 px` transparent gutter around every cell verified 100% clean)
2. **Live Godot 4.8 Vulkan Single-Batch Draw Call Proof (`d11_runtime_verification_summary.png` Panels 3 & 4):**
   - Rendering all 5 animations simultaneously from `charizard_atlas_trimmed_vram.tres` with UI labels cleanly separated into `CanvasLayer`:
   - **Total Draw Calls:** dropped from `12` (interleaved labels) → **`3` Total Draw Calls** (`1` background + **`1` single batched draw call for ALL 5 animations** + `1` UI layer)!
   - **Godot `TextureMem`:** **`17.06 MB`** (down from `63.28 MB` baseline = **`-73.0%`** total, `-80.0%` sprite-only VRAM).
   - **Dark Background (`#121620`) Alpha QA:** Zero white halo, zero neighbor-cell texture bleeding across `IDLE`, `WING FLAP`, `ATTACK`, `HIT`, and `KO`.
