# Tier D — Damage / Hit Reaction, Knock-Out (KO) & Area2D Combat Lifecycle Report

- **Status:** `REVIEW` (Prototype — pending human/PO visual & technical approval; **NOT** self-approved)
- **Asset ID:** `CREATURE-006` (MONSTERBOUND Chibi Charizard)
- **Source Asset:** Immutable `V8` RGBA (`sha256: 9c13566abb26628d563189426d2f0b26dfc203694c57abed9374570f49a9ff8d` — verified unchanged) via approved QA-patched layers (`l25_anim_wing_flap_v3_patched/`).
- **Previous Versions Preserved:** `V8`, `Idle V3`, `Wing Flap V1/V2/V3/V3-Patched`, and `Attack V1` all 100% untouched.

---

## 1. Complete 5-Animation Suite From One Immutable `V8` Asset

| Animation | Frames | FPS | Loop | Spritesheet SHA-256 | Lifecycle Role |
|---|---:|---:|---|---|---|
| `idle` | 12 | 12.0 | `true` | `Idle V3` (approved) | Base combat stance |
| `wing_flap` | 12 | 12.0 | `true` | `Wing Flap V3 Patched` (approved) | Active hover/flight |
| `attack` | 14 | 12.0 | `false` | `Attack V1` (approved prototype) | Ranged attack (`F05` release event) |
| **`hit`** | **8** | **12.0** | **`false`** | `61ed660a82cba08036c845fa4a7b47a4b91a87ca40c6c526080272576bdb57bf` | Non-fatal knockback, `> <` pain wince, wing whip, returns to `idle` |
| **`ko`** | **12** | **12.0** | **`false`** | `61950a6a60d0f304740da1595b9194cb19e8adab46115429b43705fa0a7a8e3a` | Fatal knockback, dizzy `× ×` faint, ground collapse (`F08` thud), holds `F11` |

### Iterative Visual Self-QA Fixes Applied Before Godot Integration
1. **Eliminated right-edge canvas clipping on `ko` `F06–F11`:** Padded rotation canvas (`768×768`) + automatic horizontal recentering and gentle fit scaling (`>= 14 px` clean margin on all 4 edges, `max_y = 470` ground-snapped on all 12 frames).
2. **Eliminated rectangular orange eyelid artifact on `hit` `F03–F04`:** Strictly masked recovering half-lids to harmonic-filled `eye_mask` pixels (`y <= 165`), preserving eyebrows and facial shading seamlessly.
3. **Eliminated dark outline bleed near left eye (`hit`/`ko`) & mechanical tooth grid:** Eroded `eye_mask` `>= 5 px` inside face outline and switched to clean curved anime pain grimace.
4. **Upgraded `ko` ground thud dust (`F08–F10`):** Replaced uniform ellipses with overlapping cel-shaded anime cloud dust clusters hugging the ground contact line.

---

## 2. Quantitative Asset QA Metrics

| Animation | Ground `max_y` | Steady Color Drift (vs clean `V8`) | Notes |
|---|---|---|---|
| `hit` (`8f`, `4096×512`) | `470` constant (`0` vertical float) | Orange `<= 1.00 RGB`, Teal `<= 1.41 RGB` (`F02..F07`) | `F00–F01` intentionally blend warm hit-impact flash (`28%` / `12%`); `1` connected foreground component on all 8 frames |
| `ko` (`12f`, `6144×512`) | `470` constant (`0` vertical float) | Orange `<= 1.00 RGB`, Teal `<= 8.12 RGB` (wings folded/downsampled at `78°`) | Tail flame shrinks `0.78× → 0.18×` dying ember; `2–3` components reflect intentional detached dimming ember & ground dust puffs |

---

## 3. Live Godot 4.8 Vulkan Real `Area2D` Hitbox/Hurtbox Combat Lifecycle

Directly addresses the Tier C review critique by replacing coordinate-threshold hit tests with native **Godot 4.8 `Area2D` + `CollisionShape2D` physics collision (`area_entered` signal)**, single-hit guard per `attack_id`, mid-attack interruption, and post-KO Hurtbox disabling.

Executed live on **Godot Engine `4.8-stable (official)`**, **Vulkan 1.4.357 Forward+**, **NVIDIA GeForce GTX 1650** (`res://scenes/charizard_combat_lifecycle_test.tscn -- --run-lifecycle-bench`).

### Real 4-Stage Runtime Verification Log (`godot_combat_lifecycle_metrics.json`)

| Stage | Event (`elapsed_ms`) | Collision / State Result | Pass |
|---|---|---|---:|
| **Stage 1** | `3 ms` → `351 ms` → `1017 ms` | Enemy `Area2D` Hitbox #1 (`-40 DMG`) hits Defender `Area2D` Hurtbox via **`Area2D.area_entered`** → HP `100 → 60`, plays `hit` (`8/8` frames `[0..7]`), recovers cleanly to `idle` | PASS |
| **Stage 2** | `1166 ms` → `1434 ms` → `2102 ms` | Charizard starts `attack`, struck at **`F04`** by `Area2D` Hitbox #2 (`-35 DMG`) **BEFORE `F05` release** → `stage2_attack_interrupted = true`, **`stage2_pending_release_cancelled = true`**, HP `60 → 25`, switches immediately to `hit` → recovers to `idle` | PASS |
| **Stage 3** | `2194 ms` → `2536 ms` → `3194 ms` → `3527 ms` | Fatal `Area2D` Hitbox #3 (`-40 DMG`) drops HP `25 → 0` → `ko` plays `12/12` frames (`[0..11]`), fires `ko_ground_impact` at `F08`, disables `Hurtbox` (`monitorable = false`), holds `F11` (`ko_complete_holding_f11`) | PASS |
| **Stage 4** | `3636 ms+` | Post-KO `Area2D` Hitbox #4 (`-50 DMG`) flies straight across knocked-out Charizard → **`stage4_post_ko_hits_received = 0`**, total collisions strictly `3`, stays frozen in `KO` (`F11`, HP `0`) | PASS |

### Runtime Performance Telemetry (All 5 Animations Loaded Simultaneously)
- **Animations loaded in single `SpriteFrames`:** `["attack", "hit", "idle", "ko", "wing_flap"]` (`5` animations)
- **Average FPS:** **`108.3 FPS`**
- **Max Draw Calls:** **`11`** (includes live `Line2D` Hitbox/Hurtbox debug wireframes, HP bars, labels, and enemy emitter)
- **Texture Memory (all 5 spritesheets + projectile):** **`63.47 MB`** (`100.07 MB` Video Mem)
- **Script Errors / Warnings:** `0`

---

## 4. Honest Limitations (Prototype vs Production)
1. **Rigid-body collapse rotation in `ko`:** The collapse (`F05–F11`) rotates the multi-layer composited sprite cleanly with drooping wings, shrinking tail flame, `× ×` eyes, and ground dust, which is readable and solid for a 2D/HD-2D prototype, though a hand-animated production KO would re-draw limbs folding independently against the floor perspective.
2. **Texture memory footprint (`63.47 MB` for 1 creature's 5 sheets at Lossless `512×512`):** Fine on desktop GTX 1650, but for mobile deployment (`10–20` distinct creatures in memory) NGS will need trimmed sprite atlas packing (`trim_transparent` + `256×256` mobile LOD or VRAM compressed textures) in the production Asset Integration phase.
3. **Approval status:** Marked **`REVIEW`** pending visual inspection by PO/reviewer.
