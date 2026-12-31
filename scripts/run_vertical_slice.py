"""CLI runner for the NEXUS GAME STUDIO vertical slice workflow."""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "agent-orchestrator"))

from memory.ngs_memory import MemoryStore  # noqa: E402
from ngs_orchestrator import AgentOrchestrator  # noqa: E402
from services.ngs_config import load_dotenv_file, resolve_db_path  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Execute NGS vertical slice workflow.")
    parser.add_argument("--project", default="MONSTERBOUND")
    parser.add_argument("--request", default="Design creature capture stamina and recovery system")
    parser.add_argument("--temp-db", action="store_true", help="Use temporary SQLite DB and workspace (for CI smoke tests).")
    args = parser.parse_args()
    load_dotenv_file()

    if args.temp_db:
        with tempfile.TemporaryDirectory() as tmp:
            ws_root = Path(tmp)
            (ws_root / "game-workspace" / args.project).mkdir(parents=True, exist_ok=True)
            store = MemoryStore(ws_root / "ngs.sqlite3")
            orch = AgentOrchestrator(store=store, repo_root=ws_root)
            result = orch.run_vertical_slice(args.project, args.request)
            store.close()
    else:
        store = MemoryStore(resolve_db_path())
        orch = AgentOrchestrator(store=store, repo_root=ROOT)
        result = orch.run_vertical_slice(args.project, args.request)
        store.close()

    print(
        json.dumps(
            {
                "run_id": result["run"]["run_id"],
                "status": result["run"]["status"],
                "qa_passed": result["qa_passed"],
                "execution_mode": result["execution_mode"],
                "tasks": len(result["tasks"]),
                "executions": len(result["executions"]),
                "artifacts": len(result["artifacts"]),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
