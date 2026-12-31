# Tier C — Attack Animation V1 & Event-Driven Godot 4.8 Combat Report

- **Status:** `REVIEW` (Prototype — pending human/PO visual approval; **NOT** self-approved)
- **Asset ID:** `CREATURE-006` (MONSTERBOUND Chibi Charizard)
- **Source Asset:** Immutable `V8` RGBA (`sha256: 9c13566abb26628d563189426d2f0b26dfc203694c57abed9374570f49a9ff8d` — verified unchanged) via approved QA-patched layers (`l25_anim_wing_flap_v3_patched/`).
- **Previous Versions Preserved:** `V8`, `Idle V3`, `Wing Flap V1/V2/V3/V3-Patched` all untouched.

---

## 1. Action Architecture & Provenance

| Property | Value |
|---|---|
| Animation name | `attack` (co-located with `idle` and `wing_flap` in `charizard_multi_anim_frames.tres`) |
| Frame count / FPS / Duration | `14` frames @ `12.0 FPS` (`1.167 s`) |
| Loop mode | **`loop = false`** (action clip, returns cleanly to `idle` on `animation_finished`) |
| Spritesheet | `spritesheet_attack_v1_14f.png` (`7168×512` RGBA, SHA-256 `4ae7b9a18dad52a9dfef2dce618d5cb9bc1ab24d90ff8917901f67b24ee4f293`) |
| Standalone Projectile VFX | `vfx_fireball_projectile.png` (`128×128` RGBA, SHA-256 `7eb38e4112db7a736339063661f4e5473b21ef359afa9b2d64b5ac8c822e178e`) |
| Grounded lean kinematics | Feet planted (`y >= 428`, **`0 px` foot slide**, `foot_max_y = 470` on all 14 frames); rigid upper body/head/wings (`y <= 320`) shift `+2 → +7 px` (windup) → `-8 px` (release lunge) → `0 px` (settle) |

### Iterative Visual Self-QA Fixes Applied Before Godot Verification
1. **Replaced geometric/angular flame polygons with 4×-supersampled Catmull-Rom spline curves** for both the muzzle fire jet (`F05–F08`) and `vfx_fireball_projectile.png`, matching Charizard's tail flame palette and cel-shaded outline style.
2. **Unified the F02–F04 charge orb** into a single cohesive glowing core nested inside the open mouth with 3 subtle inward sparks (removing an early prototype double-ring artifact).
3. **Eliminated horizontal foot sliding** by switching from whole-body shift (`16 px` jump) to a grounded C1 cosine hip-lean (`foot_slide_px = 0`).
4. **Fixed PIL font missing-glyph box (`□`)** on contact sheet headers (`RELEASE [EVENT]`, `SETTLE -> IDLE`).
5. **Fixed 1-frame HUD lag** in Godot capture callbacks (`_on_charizard_frame_changed`) so every screenshot's HUD frame index matches the rendered sprite frame.

---

## 2. Temporal & Visual Consistency Metrics (14 Frames)

| Metric | Measured Result | Assessment |
|---|---|---|
| Orange body color drift (max RGB) | **`1.00`** | Stable across all 14 frames |
| Teal wing color drift (max RGB) | **`2.24`** | Matches approved Wing Flap V3 Patched baseline |
| Foot bottom Y (`foot_max_y`) | **`470` constant (`0 px` slide)** | Feet planted throughout recoil & lunge |
| Alpha coverage range | `42.24%` – `43.94%` | Consistent silhouette + VFX expansion |
| Foreground connected components | `1` (body/release/settle), `2–3` on `F02/F03/F09/F10` | Expected intentional floating charge sparks / fading recovery embers |

---

## 3. Live Godot 4.8 Vulkan Event-Driven Combat Verification

Executed live on **Godot Engine `4.8-stable (official)`**, **Vulkan 1.4.357 Forward+**, **NVIDIA GeForce GTX 1650** (`res://scenes/charizard_attack_test.tscn -- --run-attack-bench`).

### Real Runtime Event Log (`godot_attack_metrics.json`)

| Event | Elapsed (`ms`) | Animation | Frame | Notes |
|---|---:|---|---:|---|
| `attack_started` | `0` | `attack` | `0` | Triggered cleanly from `idle` after warmup |
| `charge_start` | `251` | `attack` | `3` | Windup charge orb active |
| **`attack_release_event`** | **`406`** | **`attack`** | **`5`** | **`frame_changed` fires custom signal `attack_release_triggered` strictly once (`muzzle_world_pos: [107.6, -20.0]`)** |
| **`projectile_spawned`** | **`406`** | **`attack`** | **`5`** | **0 ms dispatch latency — independent `Sprite2D` fireball spawned** |
| **`target_hit`** | **`725`** | **`attack`** | **`8`** | **Live projectile hit dummy (`-35 DMG`, HP `100 → 65`) while `attack_still_playing_at_hit == true` (`442 ms` BEFORE `animation_finished`)!** |
| `recovery_start` | `798` | `attack` | `9` | Muzzle embers fading |
| `cancel_window_open` | `909` | `attack` | `11` | Early action-cancel window exposed |
| `attack_animation_finished` | `1167` | `attack` | `13` | Non-looping clip terminates naturally |
| `returned_to_idle` | `1167` | `idle` | `0` | Seamless transition back to `idle` |

### Runtime Telemetry Summary
- **Animations loaded in single `SpriteFrames`:** `["attack", "idle", "wing_flap"]` (all 3 driven from immutable `V8`)
- **Observed Attack Frames:** `14/14` (`[0..13]`), `attack_loop = false`, `attack_fps = 12.0`
- **Hit decoupled from `animation_finished`:** **`true`** (hit occurs at `F08`, `t = 725 ms`; clip ends at `F13`, `t = 1167 ms`)
- **Average FPS:** **`102.4 FPS`**
- **Max Draw Calls:** **`5`** (Background + Dummy/UI + Charizard + Live Projectile + Labels)
- **Texture Memory (all 3 sheets + projectile loaded):** **`43.34 MB`** (`75.94 MB` Video Mem)

---

## 4. Honest Limitations & Open Items (Not Production-Approved Yet)
1. **Localized 2D jaw overlay & procedural cel-shaded VFX:** The wider-open jaw and muzzle flame cone are deterministic procedural overlays calibrated to `V8` — readable and consistent for a 2D/HD-2D RPG prototype, though a full production pass could add secondary head-tilt / cheek glow lighting or multi-frame animated projectile frames.
2. **Single-target horizontal test arena:** The Godot combat harness verifies event-driven timing, projectile flight, hit detection, and state handoff (`idle → attack → idle`), not full battle AI, hurtboxes, sound effects (WASAPI falls back to dummy audio in non-interactive shells), or mobile GPU performance.
3. **Approval status:** Marked **`REVIEW`** pending visual inspection of contact sheet, zoomed mouth/VFX QA strip, GIF, and Godot 4.8 summary screenshots by PO/reviewer.
