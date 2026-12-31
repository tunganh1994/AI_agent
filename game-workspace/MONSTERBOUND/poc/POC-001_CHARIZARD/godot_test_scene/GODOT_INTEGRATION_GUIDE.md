# Godot 4 Integration Package — POC-001 Charizard Idle V3

## Environment Status (Honest)
- **Godot 4.x executable:** **NOT installed** on this Windows host (checked `PATH`, `C:\Program Files`, and `D:\NexusGameStudio`).
- Therefore, all Godot 4 scene/resource files are **authored and ready for import**, but **live engine execution & screenshot capture remain pending** until Godot 4.x is installed or opened.

## Included Files
- `charizard_idle_v3_frames.tres` — `SpriteFrames` cutting all `12` × `512×512` frames from `../outputs/l25_anim_idle_v3/spritesheet_idle_v3_12f.png` at **`12.0 FPS`**, **`loop = true`**.
- `charizard_idle_v3_test.tscn` — Test scene with `AnimatedSprite2D`, `Camera2D`, background switcher, and HUD.
- `stress_test_idle.gd` — Runtime verification & stress test (`[1-4]` spawn `1/9/25/50` creatures, `[B]` cycle Grass/Dark/Light backgrounds, `[F]` toggle Linear/Nearest filtering, live FPS + draw calls).

## Verification Checklist (Run Once Godot 4.x Is Available)
1. Confirm `spritesheet_idle_v3_12f.png` imports with **Lossless compression** and **Alpha Fix Border = enabled** (no texture bleeding).
2. Confirm `idle` animation runs at `12 FPS`, `12` frames, `loop = true`.
3. Press `[B]` across Grass (`#3D8B40`), Dark (`#121620`), and Light (`#F5F7FA`) backgrounds — verify the 4 cleaned pockets (hand-tail gap, right arm-body gap, right tail curl, under-chin) show pure background with **zero white halo**.
4. Press `[F]` to check both `LINEAR` and `NEAREST` filtering at game scale.
5. Press `[2]`, `[3]`, `[4]` (`9`, `25`, `50` instances) and record FPS & draw calls.
