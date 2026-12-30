"""Start the live NEXUS GAME STUDIO server (REST API + built-in Studio Web UI)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "services" / "agent-orchestrator"))

from ngs_server import create_server  # noqa: E402


def main() -> None:
    host = os.environ.get("NGS_HOST", "127.0.0.1")
    port = int(os.environ.get("NGS_PORT", "8787"))
    server = create_server(host=host, port=port)
    print(f"NEXUS GAME STUDIO running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
        server.server_close()


if __name__ == "__main__":
    main()
