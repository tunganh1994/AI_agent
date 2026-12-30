# Graphics Agent Roadmap — MONSTERBOUND

## Phase G0 — Foundation *(Current: **Completed**)*
- Inspect workspace for MONSTERBOUND style/registry files (recorded as not yet imported).
- Define 5 Graphics Agent roles integrated with existing `AgentOrchestrator`.
- Implement `schemas.py` (stable IDs, metadata validation, SHA-256, baseline style anchors, immutability helper) and `providers.py` (4 abstract interfaces + honest `Unconfigured*` defaults + `GraphicsProviderRegistry`).
- Author 5 specification docs under `docs/graphics/`.
- Unit tests verifying schema rules, ID validation, immutability, and honest unavailable provider responses.

## Phase G1 — Deterministic Asset Tools & Reference Import *(Current: **Completed**)*
- Located & indexed 13 real MONSTERBOUND reference files read-only from `D:\MONSTERBOUND_project` into `game-workspace/MONSTERBOUND/references_manifest.json` (`validate_mandatory_references()` passes 5/5).
- Implemented pure-Python `asset_tools.py` (PNG/JPEG/WebP validation, dimensions, aspect ratio, alpha detection, best-effort PNG palette, SHA-256, duplicate detection, naming & directory checks).
- Implemented `reference_manager.py` (register, SHA-256 verify, mandatory gate, traceability).
- Integrated all 5 Graphics Agent roles into `agents/catalog.yaml` and 4 new MCP tools into `MCPToolRegistry`.
- Full test suite passing: **21/21 tests**.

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
