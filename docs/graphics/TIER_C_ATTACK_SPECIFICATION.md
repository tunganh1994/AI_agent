# Tier C — Attack Animation & Event-Driven Combat Specification (POC-001)

- **Status:** Prototype Implementation (`l25_anim_attack_v1/`)
- **Source Asset:** Immutable `V8` RGBA (`sha256: 9c13566abb26628d563189426d2f0b26dfc203694c57abed9374570f49a9ff8d`) via approved QA-patched layers (`l25_anim_wing_flap_v3_patched/`).
- **Target Engine:** Godot 4.8 (`AnimatedSprite2D` + decoupled `attack_release` signal + independent projectile node).

---

## 1. Action Structure (14 Frames @ 12 FPS = 1.167 s, `loop = false`)

| Frames | Time (s) | Phase | Body / Wings / Mouth / VFX |
|---|---:|---|---|
| `F00–F02` | `0.000–0.250` | **Anticipation** | Grounded upper-body recoil back-right (`+2 → +5 px` X, `+1 → +2 px` Y, feet planted `0 px` slide), wings lift back (`-5° → -14°`), tail flame flares. |
| `F03–F04` | `0.250–0.417` | **Windup** | Peak charge recoil (`+6 → +7 px` X, feet planted `max_y = 470`), wings poised high (`-16° → -17°`), mouth opens wide with organic cel-shaded fire charge core + inward sparks. |
| **`F05`** | **`0.417`** | **Release (`[EVENT] HIT/SPAWN`)** | Crisp forward upper-body lunge (`-8 px` X toward left target, feet planted), wings sweep down (`+15°` aero billow), organic curved muzzle flame jet, **emits `attack_release_triggered(muzzle_world_pos)` → spawns live projectile**. |
| `F06–F08` | `0.500–0.750` | **Active / Follow-Through** | Sustained forward stance (`-8 → -6 px` X) with curved cel-shaded muzzle flame cone while independent projectile flies and hits target mid-animation (`F08`). |
| `F09–F11` | `0.750–1.000` | **Recovery** | Muzzle flame breaks into fading embers, jaw closes smoothly back to smile, wings & body return smoothly to neutral. |
| `F12–F13` | `1.000–1.167` | **Settle → Idle** | Matches `Idle V3 F00` stance cleanly; `animation_finished` hands off seamlessly to `idle` with zero pop. |

---

## 2. Event-Driven Combat Contract (Decoupled from Animation Completion)

Combat logic **must NOT** wait for `animation_finished` to deal damage or spawn projectiles:

```json
{
  "animation": "attack",
  "loop": false,
  "fps": 12.0,
  "frame_count": 14,
  "events": [
    { "frame": 3, "name": "charge_start", "time_s": 0.250 },
    { "frame": 5, "name": "attack_release", "time_s": 0.417, "spawn_projectile": true, "muzzle_px": [134, 206] },
    { "frame": 9, "name": "recovery_start", "time_s": 0.750 },
    { "frame": 11, "name": "cancel_window_open", "time_s": 0.917 }
  ],
  "returns_to": "idle"
}
```

- `AnimatedSprite2D.frame_changed` fires `attack_release` strictly when `frame == 5` (guarded once per attack cast so it never double-fires).
- Independent `FireballProjectile` travels toward the target dummy, detects hit impact, and triggers target hit flash **while Charizard is still in `Active / Recovery` (`F06–F10`)**.
- When `animation_finished` fires at the end of `F13`, the state machine transitions cleanly back to `&"idle"`.
