# Graphics Agent Architecture — Phase G0 Foundation

Status: **Phase G1 Implemented (Deterministic Tools, Reference Import & Agent Registration — No Live Image/Animation Provider Yet)**
Project Scope: **MONSTERBOUND** (visual rules kept in workspace/config, not hardcoded in NGS core)

## 1. Mandatory Project Context Inspection (Updated in G1)

Real MONSTERBOUND project found read-only at `D:\MONSTERBOUND_project` and indexed into `game-workspace/MONSTERBOUND/references_manifest.json` via `scripts/import_monsterbound_refs.py`:
- `MONSTERBOUND_VISUAL_STYLE_GUIDE.md` — **Found & registered** (`REF-STYLE-GUIDE-001`, mandatory)
- `CHARACTER_ASSET_REGISTRY.md` — **Found & registered** (`REF-CHAR-REG-001`, mandatory)
- `CREATURE_ASSET_REGISTRY.md` — **Found & registered** (`REF-CRT-REG-001`, mandatory)
- `MASTER_CHARACTER_REFERENCE.png` — **Found & registered** (`REF-CHAR-MASTER-001`, mandatory, `180x392`)
- `MASTER_ENVIRONMENT_REFERENCE.png` — **Found & registered** (`REF-ENV-MASTER-001`, mandatory, `1280x588`)
- `CHAR-001_ARIS/approved/` — **6 PNGs found & registered** (all originals untouched)
- `CREATURE-001_EMBERCUB/approved/` — empty; `review/` has `front_v02.png` and `front_v03.png`

See [REFERENCE_MANAGEMENT_SPECIFICATION.md](REFERENCE_MANAGEMENT_SPECIFICATION.md) for full hashes and paths.

The preserved MONSTERBOUND visual direction is anchored in `tools/asset-tools/ngs_graphics/schemas.py` (`MONSTERBOUND_VISUAL_BASELINE`):
- **Cute Stylized Anime Fantasy**
- **Cel Shading**
- **HD-2D**
- **2D characters and creatures**
- **Stylized 3D environments**
- **Consistent art direction**

## 2. Five Specialized Graphics Agent Roles

All roles run **inside the existing `AgentOrchestrator`**, sharing `MemoryStore`, `MCPToolRegistry`, approval queues, and audit logs — **no competing orchestration system**.

```mermaid
flowchart LR
    DESIGN["Design Agent"] --> ARTGEN["Art Generation Agent"]
    ARTGEN --> ANIM["Animation Agent"]
    ANIM --> QA["Art QA Agent (Independent)"]
    QA -- PASS --> INT["Asset Integration Agent"]
    QA -- FAIL / NEEDS_REVISION --> ARTGEN
    INT --> HUMAN["Human Approval Gate"]
```

| Role | Responsibility | Cannot Do |
| --- | --- | --- |
| **Design Agent** | Translates GDD/concept into structured visual specification, palette notes, silhouette goals, and reference list. | Cannot generate or approve final assets. |
| **Art Generation Agent** | Calls `ImageGenerationProvider` / `ImageEditingProvider` to produce versioned concept, sheet, and sprite candidates. | Cannot overwrite `APPROVED` assets or self-approve. |
| **Animation Agent** | Calls `AnimationGenerationProvider` to produce action sequences (idle, walk, attack, hurt) from approved base sprites. | Cannot skip base sprite QA or overwrite `APPROVED` frames. |
| **Art QA Agent** | Independently runs deterministic checks (dimensions, alpha, SHA-256, format, watermark check) + optional `VisionQAProvider`. | Cannot generate the asset it inspects. |
| **Asset Integration Agent** | Places QA-passed candidates into staging paths for Godot import and opens a Human Approval request. | Cannot promote an asset to `APPROVED` without human sign-off. |

## 3. Integration with Existing NGS Runtime

- **State & Governance**: Reuses `MemoryStore` (`assets`, `asset_history`, `approvals`, `artifacts`, `tool_invocations`).
- **Immutability**: `APPROVED` assets raise `AssetGovernanceError` (HTTP `409`) on overwrite/downgrade/delete without an `APPROVED` human approval record.
- **Registered Agent Profiles (`agents/catalog.yaml`)**: `design_agent`, `art_generation_agent`, `animation_agent`, `art_qa_agent`, `asset_integration_agent` (all with `can_approve_own_work: false`).
- **Registered MCP Tools (`tools/mcp/ngs_mcp/registry.py`)**: `asset.validate_image`, `asset.check_duplicates`, `asset.validate_naming`, `ref.validate_mandatory` (enforced by least-privilege permissions & logged in SQLite `tool_invocations`).
- **Code Locations**:
  - `tools/asset-tools/ngs_graphics/schemas.py`
  - `tools/asset-tools/ngs_graphics/providers.py`
  - `tools/asset-tools/ngs_graphics/asset_tools.py`
  - `tools/asset-tools/ngs_graphics/reference_manager.py`
  - `tools/asset-tools/ngs_graphics/__init__.py`
