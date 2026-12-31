"""CLI entrypoint to run the generic data-driven NGS Creature Production Pipeline on any creature_spec.json."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools" / "asset-tools"))

from ngs_graphics.creature_pipeline import run_creature_pipeline


def main() -> None:
    parser = argparse.ArgumentParser(description="Run NGS Reusable Creature Pipeline")
    parser.add_argument("--spec", required=True, help="Path to creature_spec.json")
    args = parser.parse_args()
    report = run_creature_pipeline(Path(args.spec).resolve())
    print(json.dumps({
        "asset_id": report["asset_id"],
        "alpha_stats": report["alpha_stats"],
        "secondary_parts_px": report["secondary_parts_px"],
        "animations_qa": report["animations_qa"],
        "atlas_summary": report["atlas_summary"],
        "timings_seconds": report["timings_seconds"],
    }, indent=2))


if __name__ == "__main__":
    main()
