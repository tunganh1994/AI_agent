"""Read-only importer that registers verifiable MONSTERBOUND references into NGS manifest.

Never modifies, copies, or deletes original files under D:\\MONSTERBOUND_project.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools" / "asset-tools"))

from ngs_graphics import ReferenceManager, inspect_image, validate_asset_directory  # noqa: E402


def main() -> None:
    base = Path(r"D:\MONSTERBOUND_project")
    manifest = ROOT / "game-workspace" / "MONSTERBOUND" / "references_manifest.json"
    if not base.exists():
        print(json.dumps({"ok": False, "error": f"Source project not found: {base}"}))
        sys.exit(1)

    rm = ReferenceManager(manifest)
    core_refs = [
        ("REF-STYLE-GUIDE-001", "ENV-MASTER-001", "style_guide", base / "docs/art/MONSTERBOUND_VISUAL_STYLE_GUIDE.md", True),
        ("REF-CHAR-REG-001", "CHAR-001_ARIS", "registry", base / "docs/art/CHARACTER_ASSET_REGISTRY.md", True),
        ("REF-CRT-REG-001", "CREATURE-001_EMBERCUB", "registry", base / "docs/art/CREATURE_ASSET_REGISTRY.md", True),
        ("REF-CHAR-MASTER-001", "CHAR-001_ARIS", "character_master", base / "docs/art/references/MASTER_CHARACTER_REFERENCE.png", True),
        ("REF-ENV-MASTER-001", "ENV-MASTER-001", "environment_master", base / "docs/art/references/MASTER_ENVIRONMENT_REFERENCE.png", True),
        ("REF-VIS-CHAR-001", "CHAR-001_ARIS", "visual_reference", base / "docs/design/visual_references/characters/aris_primary_style_reference.jpg", False),
        ("REF-VIS-WORLD-001", "ENV-MASTER-001", "visual_reference", base / "docs/design/visual_references/scenes/world_primary_style_reference.jpg", False),
    ]

    for rid, aid, cat, p, mand in core_refs:
        if not p.is_file():
            print(f"MISSING | {rid} | {p}")
            continue
        meta = inspect_image(p) if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") else {}
        rec = rm.register_reference(rid, aid, cat, p, mandatory=mand, metadata=meta)
        dim = f"{meta.get('width', '-')}x{meta.get('height', '-')}"
        print(f"OK | {rid} | {cat} | {rec.sha256[:12]} | bytes={rec.bytes} | fmt={meta.get('format', 'MD')} | dim={dim} | alpha={meta.get('has_alpha', '-')}")

    approved_dir = base / "assets/art/characters/region_01/CHAR-001_ARIS/approved"
    for idx, img in enumerate(sorted(approved_dir.glob("*.png")), start=1):
        meta = inspect_image(img)
        rid = f"REF-ARIS-APPR-{idx:03d}"
        rec = rm.register_reference(rid, "CHAR-001_ARIS", "approved_asset", img, mandatory=False, metadata=meta)
        print(f"OK | {rid} | approved_asset | {rec.sha256[:12]} | {img.name} | {meta.get('width')}x{meta.get('height')} | alpha={meta.get('has_alpha')}")

    print("CHAR_DIR:", json.dumps(validate_asset_directory(base / "assets/art/characters/region_01/CHAR-001_ARIS")))
    print("CRT_DIR:", json.dumps(validate_asset_directory(base / "assets/art/creatures/region_01/CREATURE-001_EMBERCUB")))
    print("MANDATORY_VALIDATION:", json.dumps(rm.validate_mandatory_references()))


if __name__ == "__main__":
    main()
