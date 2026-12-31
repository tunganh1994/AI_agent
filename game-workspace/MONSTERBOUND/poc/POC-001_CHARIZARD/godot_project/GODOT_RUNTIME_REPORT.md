# POC-001 — Godot 4.8 Runtime Verification & Stress-Test Report

- **Branch:** `fix/live-llm-pipeline`
- **Status:** `REVIEW` — **PENDING_HUMAN_AND_GPT_REVIEW** (NOT self-marked approved; Wing Flap and Attack remain paused)
- **Verified Pipeline Chain:** `PNG RGBA (V8) → Spritesheet (Idle V3 6144×512) → Godot Asset Importer → SpriteFrames (12f @ 12 FPS, loop) → AnimatedSprite2D → Live Vulkan Runtime`

---

## 1. Godot Installation & Environment

| Item | Verified Value |
|---|---|
| Engine binary | `Godot_v4.8-stable_win64_console.exe` (`4.8.stable.official.6b1d9928d`) |
| Install path | `D:\NexusGameStudio\Active\Runtime\Godot\` (outside Git repo) |
| Download source | `https://github.com/godotengine/godot/releases/download/4.8-stable/Godot_v4.8-stable_win64.exe.zip` |
| ZIP SHA-256 | `A7E86C1DCBF8A1846F5F26C3D35A2BDD222459B5FC74C52F13F4422941E38001` |
| GPU / Renderer | `NVIDIA GeForce GTX 1650` — `Vulkan 1.4.357` (`Forward+`) |
| Standalone project | `game-workspace/MONSTERBOUND/poc/POC-001_CHARIZARD/godot_project/project.godot` |

---

## 2. Asset Import Verification (`--headless --import`)

- **Command:** `Godot_v4.8-stable_win64_console.exe --headless --path .../godot_project --import` → **Exit code `0`**
- **Spritesheet SHA-256 (`res://assets/spritesheet_idle_v3_12f.png`):** `7145F0DABF59E87700DD7F06E930D863AE99153EC529E4EDA722BEFF55FACCE1` (bit-identical copy of `outputs/l25_anim_idle_v3/spritesheet_idle_v3_12f.png`; originals untouched)
- **Verified `.import` parameters:**
  - `compress/mode=0` (**Lossless**)
  - `process/fix_alpha_border=true` (**Alpha Fix Border enabled**)
  - `mipmaps/generate=false` (prevents cross-frame atlas mipmap bleed)
  - Generated `.ctex`: `res://.godot/imported/spritesheet_idle_v3_12f.png-64f033f8071a3f3362d9a6fc80eca62e.ctex`
- **Verified `SpriteFrames` (`res://resources/charizard_idle_v3_frames.tres`):**
  - `animations`: `["idle"]`
  - `idle_frame_count`: `12` (`frame0_size: [512, 512]`)
  - `idle_fps`: `12.0`
  - `idle_loop`: `true`
  - **GDScript typing:** `var c: int = i % cols`, `@warning_ignore("integer_division") var r: int = i / cols` — **0 script errors, 0 parser warnings**.

---

## 3. Runtime Benchmark & Stress Test (`1 / 9 / 25 / 50` Creatures)

Executed live via `Godot_v4.8-stable_win64_console.exe --path .../godot_project -- --run-benchmark` (Exit code `0`). Full metrics in `benchmark_output/godot_runtime_metrics.json`:

| Scenario | Count | BG | Filter | Avg FPS | Min FPS | Avg Frame (ms) | Max Draw Calls | Objects | Primitives | TexMem (MB) | VideoMem (MB) | Screenshot |
|---|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `single_grass_linear` | `1` | Grass | `LINEAR` | `108.6` | `95.0` | `8.33` | `3` | `101` | `202` | `17.28` | `52.13` | `01_single_grass_linear.png` (+ `02_single_grass_blink_f08.png`) |
| `single_dark_linear` | `1` | Dark | `LINEAR` | `109.8` | `108.0` | `8.30` | `3` | `100` | `200` | `17.28` | `52.13` | `03_single_dark_linear.png` |
| `single_dark_nearest` | `1` | Dark | `NEAREST` | `108.0` | `108.0` | `8.37` | `3` | `101` | `202` | `17.28` | `52.13` | `04_single_dark_nearest.png` |
| `single_light_linear` | `1` | Light | `LINEAR` | `108.0` | `108.0` | `8.33` | `3` | `101` | `202` | `17.28` | `52.13` | `05_single_light_linear.png` |
| `stress_9_creatures` | `9` | Grass | `LINEAR` | `110.8` | `108.0` | `8.33` | `3` | `109` | `218` | `17.28` | `52.13` | `06_stress_9_creatures.png` |
| `stress_25_creatures` | `25` | Grass | `LINEAR` | `112.3` | `111.0` | `8.34` | `3` | `126` | `252` | `17.28` | `52.13` | `07_stress_25_creatures.png` |
| `stress_50_creatures` | `50` | Grass | `LINEAR` | `111.3` | `111.0` | `8.25` | `3` | `151` | `302` | `17.28` | `52.13` | `08_stress_50_creatures.png` |

### Key Technical Observations
- **Loop verification:** `observed_sprite_frames` on `single_grass_linear` recorded **`[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]`** — confirming all 12 frames play sequentially and loop in `AnimatedSprite2D`.
- **Atlas batching & VRAM efficiency:** Scaling from **`1` → `50`** simultaneously animated creatures kept **Draw Calls constant at `3`** (1 ColorRect background + 1 batched atlas call for all 50 `AnimatedSprite2D` nodes + 1 HUD Label), **Texture Memory constant at `17.28 MB`**, **Video Memory constant at `52.13 MB`**, and **frame time locked at `~8.3 ms` (~120 Hz VSync ceiling)**.
- **Non-fatal console note:** Background Windows shell had no active audio output endpoint (`WASAPI: Initialize failed`), so Godot automatically fell back to the dummy audio driver without affecting graphics or animation.

---

## 4. Visual QA on Real Engine Captures

| Check | Result | Notes |
|---|---|---|
| Alpha halo on Dark `#121620` & Grass `#3D8B40` | **Clean** | Zero white halo around navy outline, wings, tail flame, or feet. |
| 4 cleaned enclosed pockets (V8) | **Clean** | Left hand-tail-leg gap, right arm-body gap, right tail curl, and under-chin show pure background color live in engine. |
| Texture bleeding across adjacent `512×512` frames | **None** | Verified in both `LINEAR` (`03_single_dark_linear.png`) and `NEAREST` (`04_single_dark_nearest.png`). |
| Blink playback (`F08`) | **Verified** | Captured directly from live `AnimatedSprite2D` (`02_single_grass_blink_f08.png`) and visible mid-blink across desynced 25/50-creature grids. |
| Filtering recommendation | **`LINEAR`** | Best match for MONSTERBOUND high-res cel-shaded 2D sprites (`NEAREST` introduces stair-stepping on diagonal navy outlines). |

---

## 5. Committed Artifacts (`godot_project/benchmark_output/`)

- `godot_runtime_summary_grid.png` — 2×3 summary grid (`1920×720`) of 6 key live engine screenshots
- `01_single_grass_linear.png`, `02_single_grass_blink_f08.png`, `03_single_dark_linear.png`, `04_single_dark_nearest.png`, `05_single_light_linear.png`
- `06_stress_9_creatures.png`, `07_stress_25_creatures.png`, `08_stress_50_creatures.png`
- `godot_runtime_metrics.json` — raw engine telemetry JSON

---

## 6. Next Gate

- AI does **not** self-mark POC-001 as fully `approved`.
- Ready for PO/GPT review of real Godot 4.8 captures and metrics before deciding whether to advance to **Tier B (Wing Flap)** or integrate into the main MONSTERBOUND project.
