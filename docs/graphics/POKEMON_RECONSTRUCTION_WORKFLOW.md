# Pokémon-to-MONSTERBOUND Style Reconstruction Workflow

## Objective
Reconstruct **existing Pokémon** into the approved **MONSTERBOUND** visual style (`Cute Stylized Anime Fantasy`, `Cel Shading`, `HD-2D`, `2D characters and creatures`, `Stylized 3D environments`) — **not** inventing brand-new Pokémon-inspired creatures.

## Recommended Existing Tools & Workflows (No Training From Scratch)

| Stage | Recommended Existing Tools / Models | Where It Runs | Status on Current Laptop (GTX 1650 · 4 GB VRAM) |
| --- | --- | --- | --- |
| **Reference & Style Analysis** | `ngs_graphics.inspect_image` + `ReferenceManager` (SHA-256, dims, alpha, palette) + Vision LLM | Local Python (deterministic) + optional VLM | **Deterministic part implemented** (`references_manifest.json` verified 5/5) |
| **Image Reconstruction (img2img / style transfer)** | **ComfyUI** workflow: `ControlNet Lineart/Canny` (locks Pokémon silhouette) + `IP-Adapter` (transfers MONSTERBOUND cel-shaded style from `CHAR-001_ARIS` / master refs) — OR cloud image-edit API (`OpenAI` / `Gemini` / `FLUX-Kontext`) | External GPU (>= 8–12 GB VRAM) or Cloud API | **Blocked — no live `ImageEditingProvider` configured yet** |
| **Background Removal / Alpha Cutout** | `rembg` (`U2Net`/`BiRefNet` small) or deterministic alpha mask cleanup | Local CPU/GPU | Ready to add once live reconstruction output exists |
| **Animation Generation** | **ControlNet + AnimateDiff** / **ToonCrafter** / **Spine/Live2D** or frame-by-frame img2img consistency | External GPU / Cloud API | **Blocked — no live `AnimationGenerationProvider` configured yet** |
| **Visual QA & Auto-Revision** | Deterministic checks (`asset.validate_image`, alpha, dims, SHA-256) + Vision LLM (`VisionQAProvider`) checking silhouette fidelity & cel-shading | Local deterministic + optional VLM | **Deterministic implemented; Vision QA awaiting provider** |
| **Godot 4 Integration** | `generate_godot4_spriteframes_tres()` produces valid Godot 4 `SpriteFrames` `.tres` (format=3) | Local Python + Godot 4.x CLI | **`.tres` generator implemented; Godot 4.x not installed locally** |

## Implemented Module
- `tools/asset-tools/ngs_graphics/reconstruction.py` (`PokemonReconstructionPipeline`, `build_style_profile_from_manifest`, `generate_godot4_spriteframes_tres`)
- Built strictly on top of G0/G1 (`ReferenceManager`, `inspect_image`, `GraphicsProviderRegistry`).
- Never fakes generated images, animations, or QA verdicts: returns `BLOCKED_NO_PROVIDER` explicitly when no live provider is attached.

## Remaining Blockers for Acceptance Test
1. Configure one live `ImageEditingProvider` (e.g., remote ComfyUI API or cloud image-edit API key in `.env`).
2. Configure one live `VisionQAProvider` for automated style/silhouette checking.
3. Configure one live `AnimationGenerationProvider` for multi-frame idle/walk sprites.
4. Install **Godot 4.x** locally (`GODOT_BIN`) to load the generated `.tres` `SpriteFrames` scene and verify in-engine playback.
