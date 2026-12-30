"""Start the live NEXUS GAME STUDIO server (REST API + built-in Studio Web UI)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "agent-orchestrator"))

from ngs_server import create_server  # noqa: E402
from services.ngs_config import load_dotenv_file, resolve_db_path  # noqa: E402


def main() -> None:
    load_dotenv_file()
    host = os.environ.get("NGS_HOST") or "127.0.0.1"
    port = int(os.environ.get("NGS_PORT") or 8787)
    # A wildcard bind address is not something a client can connect to.
    url = f"http://{'127.0.0.1' if host == '0.0.0.0' else host}:{port}"
    if "--print-url" in sys.argv[1:]:
        print(url)
        return
    server = create_server(host=host, port=port, db_path=resolve_db_path())
    print(f"NEXUS GAME STUDIO running at {url}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
        server.server_close()


if __name__ == "__main__":
    main()
