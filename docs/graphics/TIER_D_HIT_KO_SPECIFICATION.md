# Tier D — Damage / Hit Reaction, Knock-Out (KO) & Area2D Combat Lifecycle Specification (POC-001)

- **Status:** Prototype Implementation (`l25_anim_hit_v1/`, `l25_anim_ko_v1/`)
- **Asset ID:** `CREATURE-006` (MONSTERBOUND Chibi Charizard)
- **Source Asset:** Immutable `V8` RGBA (`sha256: 9c13566abb26628d563189426d2f0b26dfc203694c57abed9374570f49a9ff8d`) via approved QA-patched layers (`l25_anim_wing_flap_v3_patched/`).
- **Target Engine:** Godot 4.8 (`AnimatedSprite2D` with 5 animations + real `Area2D`/`CollisionShape2D` hitbox/hurtbox physics + HP/interrupt/KO state machine).

---

## 1. Complete Creature Animation Set (Single `V8` Source)

| Animation | Frames | FPS | Loop | Post-Finish State | Purpose |
|---|---:|---:|---|---|---|
| `idle` | 12 | 12.0 | `true` | `idle` | Neutral combat stance (approved prototype) |
| `wing_flap` | 12 | 12.0 | `true` | `wing_flap` | Flight / active hover (approved QA-patched baseline) |
| `attack` | 14 | 12.0 | `false` | `idle` | Ranged fire attack with `F05` release event (approved prototype) |
| **`hit`** | **8** | **12.0** | **`false`** | **`idle`** | Non-fatal damage knockback, pain wince, wing whip, recovery |
| **`ko`** | **12** | **12.0** | **`false`** | **`ko` (hold `F11`)** | Fatal knockback, dizzy faint (`× ×` eyes), collapse to ground, rest |

---

## 2. Tier D-1: `hit` — Damage / Hit Reaction (`8` Frames @ `12 FPS` = `0.667 s`, `loop = false`)

| Frame | Time (s) | Phase | Body / Wings / Expression / VFX |
|---|---:|---|---|
| **`F00`** | `0.000` | **IMPACT `[EVENT: hit_impact]`** | Sudden knockback right (`+14 px` torso lean, `+5 px` foot skid, `max_y = 470`), `> <` cel-shaded pain wince + grimace, wings whip back (`-22°`), crisp cel-shaded impact burst + brief warm hit flash |
| `F01` | `0.083` | **PEAK KNOCKBACK** | Max recoil (`+18 px` torso, `+7 px` foot skid), full `> <` wince, wings flung open (`-26°`), tail flame jolts |
| `F02` | `0.167` | **RECOIL HOLD** | Hang-time (`+15 px` torso, `+6 px` foot skid), wince held, wings catch air (`-17°`), impact sparks fade |
| `F03–F04` | `0.250–0.333` | **STAGGER RECOVERY** | Pulls back toward neutral (`+10 → +5 px`), wings sweep forward to stabilize (`-6° → +5°`), eyes recover from wince |
| `F05–F06` | `0.417–0.500` | **BALANCE CATCH** | Counter-balance (`+2 → -1 px`), wings settle (`+3° → -1°`), full `V8` eyes & expression restored |
| `F07` | `0.583` | **SETTLE → IDLE** | Neutral `0 px` stance matching `Idle V3 F00` for clean `animation_finished → idle` handoff |

---

## 3. Tier D-2: `ko` — Knock-Out / Faint (`12` Frames @ `12 FPS` = `1.000 s`, `loop = false`, hold `F11`)

| Frame | Time (s) | Phase | Body / Wings / Expression / VFX |
|---|---:|---|---|
| **`F00–F01`** | `0.000–0.083` | **FATAL IMPACT `[EVENT: ko_start]`** | Heavy impact knockback (`+14 → +18 px`), `> <` pain wince, wings flung back (`-24°`), impact burst, tail flame shrinks (`0.72×`) |
| `F02–F04` | `0.167–0.333` | **STAGGER & DIZZY FAINT** | Tilts backward (`+6° → +16°`), eyes switch to classic anime fainted `× ×` expression, slack open mouth, wings droop heavily (`+10° → +28°`), tail flame dims (`0.45×`) |
| `F05–F07` | `0.417–0.583` | **COLLAPSE FALL** | Tips backward-right onto ground plane (`+30° → +62°`) while keeping lowest body point anchored cleanly at ground (`y = 470`), wings limp, tail flame tiny weak ember (`0.25×`) |
| **`F08`** | `0.667` | **GROUND THUD `[EVENT: ko_ground_impact]`** | Lands on ground (`+76°`), cel-shaded contact dust puffs at ground line (`y = 468`) + slight squash settle |
| `F09–F10` | `0.750–0.833` | **SETTLE BOUNCE** | Micro-rebound (`+74° → +78°`), dust puffs fade, `× ×` fainted eyes steady |
| **`F11`** | `0.917` | **KNOCKED OUT `[EVENT: ko_complete]`** | Resting defeated pose (`+78°`, `max_y ~ 470`), tiny dim tail ember (`0.18×`). Holds indefinitely (`Hurtbox` disabled; never returns to `idle`) |

---

## 4. Real Godot 4.8 `Area2D` Hitbox/Hurtbox Combat Lifecycle Contract

Replaces the POC coordinate-threshold hit test with real Godot physics collision:

- **Defender `Hurtbox` (`Area2D` + `CollisionShape2D`):** `collision_layer = 2`, `collision_mask = 0`, `monitorable = true`. Disabled (`set_deferred("monitorable", false)`) immediately on `KO`.
- **Incoming Attack `Hitbox` (`Area2D` + `CollisionShape2D`):** `collision_layer = 4`, `collision_mask = 2`, `monitoring = true`. Moves in `_physics_process(delta)` and detects impact strictly via native `area_entered` signal.
- **Single-Hit Guard:** Each projectile holds an `attack_id` + `consumed` flag and disables its `CollisionShape2D` immediately upon `area_entered`, preventing duplicate damage.
- **Verified Runtime Scenarios:**
  1. `IDLE` → `Area2D` Hit #1 (`-40 DMG`, HP `100 → 60`) → `hit` plays `8/8` frames → returns cleanly to `idle`.
  2. `ATTACK` interrupted mid-windup (`F03`) by `Area2D` Hit #2 (`-35 DMG`, HP `60 → 25`) → cancels pending `F05` release event (`attack_release_cancelled = true`) → plays `hit` → returns to `idle`.
  3. Fatal `Area2D` Hit #3 (`-40 DMG`, HP `25 → 0`) → enters `ko` (`12/12` frames), fires `ko_ground_impact` (`F08`), disables `Hurtbox`, holds `F11`.
  4. Post-KO `Area2D` Projectile #4 passes through knocked-out creature → `0` collision / `0` damage, remains in `ko` (`F11`).
