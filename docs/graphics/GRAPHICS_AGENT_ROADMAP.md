# Graphics Agent Roadmap — MONSTERBOUND

## Phase G0 — Foundation *(Current: **Completed**)*
- Inspect workspace for MONSTERBOUND style/registry files (recorded as not yet imported).
- Define 5 Graphics Agent roles integrated with existing `AgentOrchestrator`.
- Implement `schemas.py` (stable IDs, metadata validation, SHA-256, baseline style anchors, immutability helper) and `providers.py` (4 abstract interfaces + honest `Unconfigured*` defaults + `GraphicsProviderRegistry`).
- Author 5 specification docs under `docs/graphics/`.
- Unit tests verifying schema rules, ID validation, immutability, and honest unavailable provider responses.

## Phase G1 — Deterministic Asset Tools & Reference Import
- Import actual `MONSTERBOUND_VISUAL_STYLE_GUIDE.md`, `character_master`, `environment_master`, and registries once provided by user.
- Implement deterministic image inspection (dimensions, format, alpha channel, SHA-256) using lightweight imaging library.
- Wire Graphics Agent profiles into `agents/catalog.yaml` and `MCPToolRegistry`.

## Phase G2 — First Verified Image Generation & Editing Provider
- Connect one verified replaceable provider (cloud API or external GPU host) behind `ImageGenerationProvider` / `ImageEditingProvider`.
- Add cost tracking, prompt provenance hashing, and human approval gate.

## Phase G3 — Vision QA & Revision Loop
- Connect verified `VisionQAProvider` implementing the MONSTERBOUND style checklist.
- Add capped revision loop (`NEEDS_REVISION` -> new version -> re-QA -> escalate after max retries).

## Phase G4 — Sprite & Animation Pipeline
- Add deterministic sprite-sheet packing/slicing + frame consistency checks.
- Connect verified `AnimationGenerationProvider` (or human-in-the-loop frame workflow).

## Phase G5 — Godot HD-2D Integration
- Integrate approved 2D characters/creatures into stylized 3D Godot 4.x test scenes with automated import checks and screenshot capture (requires Godot 4.x).
