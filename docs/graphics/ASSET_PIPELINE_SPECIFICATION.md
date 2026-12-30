# Asset Pipeline Specification — MONSTERBOUND (Phase G0)

## 1. End-to-End Production Stages

```mermaid
flowchart LR
    S1["SPECIFICATION"] --> S2["CONCEPT"]
    S2 --> S3["CHARACTER_SHEET"]
    S3 --> S4["SPRITE"]
    S4 --> S5["ANIMATION"]
    S5 --> S6["QA"]
    S6 --> S7["GODOT_INTEGRATION"]
    S7 --> S8["HUMAN_APPROVAL"]
    S6 -- FAIL --> REJ["REJECTED / REVISION (new version)"]
    REJ --> S2
```

1. **SPECIFICATION**: Stable ID assigned (`CHR-*`, `CRT-*`, `ENV-*`, `PRP-*`, `UI-*`, `VFX-*`), dimensions, format, reference images, and MONSTERBOUND style anchors defined.
2. **CONCEPT**: Initial visual exploration candidate generated/authored (non-destructive versioned path).
3. **CHARACTER_SHEET**: Multi-angle / expression / proportion sheet anchored to approved concept & master references.
4. **SPRITE**: Production-ready 2D character/creature sprite matching HD-2D cel-shaded style and transparent background.
5. **ANIMATION**: Frame sequences or rig data derived from the base sprite (only after base sprite passes QA).
6. **QA**: Independent deterministic + optional vision QA check; produces PASS / FAIL / NEEDS_REVISION report.
7. **GODOT_INTEGRATION**: Staged in `game-workspace/MONSTERBOUND/assets/` with `.import` / scene validation (requires Godot 4.x).
8. **HUMAN_APPROVAL**: Final human sign-off transitions status to `APPROVED` (locked immutable).

## 2. Canonical Asset ID & Metadata Schema

Implemented in `tools/asset-tools/ngs_graphics/schemas.py` and `asset_tools.py`:
- **ID Patterns (both supported for G0 compatibility + real MONSTERBOUND assets)**:
  - G0 canonical: `^(CHR|CRT|ENV|PRP|UI|VFX)-[A-Z0-9]{2,16}-\d{3}$` (e.g., `CRT-EMBERFOX-001`)
  - MONSTERBOUND real: `^(CHAR|CREATURE|ENV|PROP|UI|VFX)-\d{3}_[A-Z0-9_]+$` (e.g., `CHAR-001_ARIS`, `CREATURE-001_EMBERCUB`)
- **Mandatory Reference Gate**: Generation/editing must pass `ReferenceManager.validate_mandatory_references()` (`ref.validate_mandatory` MCP tool) before proceeding.
- **Required Fields**: `asset_id`, `entity_id`, `project_id`, `name`, `category`, `stage`, `version`, `file_path`, `file_format`, `dimensions`, `sha256`, `provenance`, `reference_images`, `qa_status`, `approval_status`, `style_anchors`, `rejection_reason`.
- **Governance Rules Enforced by `GraphicsAssetMetadata.validate()`**:
  - `version >= 1`
  - `sha256` must be a valid 64-char hex digest when present
  - `APPROVED` requires `qa_status == PASS`
  - `REJECTED` requires non-empty `rejection_reason`
  - `can_mutate_asset()` blocks any mutation of an `APPROVED` asset without human approval

## 3. Failure Handling & Rejected Asset Management

- Rejected candidates are **never silently reused as approved** and **never deleted automatically**.
- Every retry increments `version` and records a new `asset_history` entry with actor, timestamp, previous/new status, and SHA-256.
- After max revision attempts (default 2), escalate to Human Approval Queue instead of looping indefinitely.
