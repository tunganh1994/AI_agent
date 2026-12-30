# Reference Management Specification (Phase G1)

Implementation: `tools/asset-tools/ngs_graphics/reference_manager.py`
Importer script: `scripts/import_monsterbound_refs.py` (read-only against `D:\MONSTERBOUND_project`)
Manifest: `game-workspace/MONSTERBOUND/references_manifest.json`

## Real MONSTERBOUND References Found & Registered (13 Files, Read-Only)

All originals remain **unmodified** in `D:\MONSTERBOUND_project`:

| Ref ID | Category | Source Path (under `D:\MONSTERBOUND_project`) | Mandatory | SHA-256 (prefix) | Format / Dim |
| --- | --- | --- | --- | --- | --- |
| `REF-STYLE-GUIDE-001` | `style_guide` | `docs\art\MONSTERBOUND_VISUAL_STYLE_GUIDE.md` | Yes | `961b13172e30` | MD (`20957 B`) |
| `REF-CHAR-REG-001` | `registry` | `docs\art\CHARACTER_ASSET_REGISTRY.md` | Yes | `c5081fe815e3` | MD (`4701 B`) |
| `REF-CRT-REG-001` | `registry` | `docs\art\CREATURE_ASSET_REGISTRY.md` | Yes | `c6c58b059f4c` | MD (`3702 B`) |
| `REF-CHAR-MASTER-001` | `character_master` | `docs\art\references\MASTER_CHARACTER_REFERENCE.png` | Yes | `8d1d4555ac85` | PNG `180x392`, alpha=`False` |
| `REF-ENV-MASTER-001` | `environment_master` | `docs\art\references\MASTER_ENVIRONMENT_REFERENCE.png` | Yes | `42a3a0d1cfd9` | PNG `1280x588`, alpha=`False` |
| `REF-VIS-CHAR-001` | `visual_reference` | `docs\design\visual_references\characters\aris_primary_style_reference.jpg` | No | `6699f7028f82` | JPEG `180x392`, alpha=`False` |
| `REF-VIS-WORLD-001` | `visual_reference` | `docs\design\visual_references\scenes\world_primary_style_reference.jpg` | No | `ad3d8096af2f` | JPEG `1280x588`, alpha=`False` |
| `REF-ARIS-APPR-001..006` | `approved_asset` | `assets\art\characters\region_01\CHAR-001_ARIS\approved\CHAR-001_ARIS_*_v01.png` (6 files) | No | verified in manifest | PNG `832x1248` / `1248x832`, alpha=`False` |

### Notable Real-World Findings
- All **5 mandatory references** pass `validate_mandatory_references()` (`ok: true`, `checked: 5`, `failures: []`).
- Both `CHAR-001_ARIS` and `CREATURE-001_EMBERCUB` have all 4 canonical subdirectories (`approved`, `concept`, `review`, `rejected`).
- `CREATURE-001_EMBERCUB/approved/` is currently empty (candidates `front_v02.png` and `front_v03.png` exist in `review/`).
- All 6 approved `CHAR-001_ARIS` PNGs currently report `has_alpha: False` (solid background — note for future HD-2D sprite cutout / transparency QA).

## Implemented Capabilities
- `register_reference(...)` — verifies file existence, computes SHA-256, bumps `version` automatically if hash changes.
- `verify_reference(ref_id)` — returns `OK`, `REF_MISSING`, or `REF_HASH_MISMATCH`.
- `validate_mandatory_references()` — exposed as MCP tool `ref.validate_mandatory`; blocks generation if mandatory references are missing or tampered with.
- `record_traceability(asset_id, ref_ids)` / `get_traceability(asset_id)` — maintains source-reference lineage.
