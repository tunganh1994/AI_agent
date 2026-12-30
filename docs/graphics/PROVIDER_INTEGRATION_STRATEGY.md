# Graphics Provider Integration Strategy — Hybrid Local/Cloud

Status: **Phase G0 Interfaces Implemented — Zero Live Providers Configured**

## 1. Replaceable Provider Interfaces (`tools/asset-tools/ngs_graphics/providers.py`)

| Interface | Method | Default G0 Implementation |
| --- | --- | --- |
| `ImageGenerationProvider` | `generate(ImageGenerationRequest) -> ProviderResult` | `UnconfiguredImageGenerationProvider` (`available=False`) |
| `ImageEditingProvider` | `edit(ImageEditRequest) -> ProviderResult` | `UnconfiguredImageEditingProvider` (`available=False`) |
| `AnimationGenerationProvider` | `generate_animation(AnimationGenerationRequest) -> ProviderResult` | `UnconfiguredAnimationProvider` (`available=False`) |
| `VisionQAProvider` | `inspect(VisionQARequest) -> VisionQAResult` | `UnconfiguredVisionQAProvider` (`available=False`, `passed=None`) |

All four are registered inside `GraphicsProviderRegistry`, keeping local and cloud adapters completely replaceable with zero vendor hardcoding.

## 2. Local Hardware Reality (Windows 11 · GTX 1650 · 4 GB VRAM)

- Measured idle free VRAM on this machine: **`3294 MiB` (~3.2 GB)**.
- **Do NOT assume** GTX 1650 4 GB can run SDXL, Flux, high-res video/animation models, or large VLMs locally.
- **No image-generation model weights or large ML packages are installed in G0.**
- Practical hybrid split:
  - **Local (Zero/Low Cost)**: Metadata schemas, SHA-256 verification, image dimension/alpha checks, sprite sheet slicing/packing, Git/Godot staging, and small text/planning SLMs via `llama.cpp` (once benchmarked).
  - **Optional Remote / Cloud Providers**: High-quality concept art, character sheets, cel-shaded sprites, and vision QA — only enabled when a real API key and verified provider adapter are configured.

## 3. Capability Verification Rule

- Never assume an image model supports editing, transparency, sprite sheets, animation, or `/chat/completions`.
- Each future provider adapter must pass a capability probe and be registered with accurate `is_available() == True` status before use.
