"""Start-up scripts honour .env. Runs them from a copy so the real .env and data/ are never touched."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestEntryScripts(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name) / "repo"
        for name in ("agents", "config", "memory", "scripts", "services", "tools"):
            shutil.copytree(ROOT / name, self.repo / name, ignore=shutil.ignore_patterns("__pycache__"))
        (self.repo / "game-workspace/MONSTERBOUND").mkdir(parents=True)

    def _run(self, *args: str) -> subprocess.CompletedProcess[str]:
        env = {k: v for k, v in os.environ.items() if not k.startswith("NGS_")}
        # Run from elsewhere: relative paths in .env must not depend on the current directory.
        return subprocess.run(
            [sys.executable, str(self.repo / args[0]), *args[1:]], env=env, cwd=self.repo.parent, capture_output=True, text=True
        )

    def test_studio_uses_host_and_port_from_env_file(self) -> None:
        self.assertEqual(self._run("scripts/start_studio.py", "--print-url").stdout.strip(), "http://127.0.0.1:8787")
        (self.repo / ".env").write_text("NGS_HOST=0.0.0.0\nNGS_PORT=9123\n")
        self.assertEqual(self._run("scripts/start_studio.py", "--print-url").stdout.strip(), "http://127.0.0.1:9123")

    def test_cli_uses_env_file(self) -> None:
        (self.repo / ".env").write_text("NGS_DB_PATH=data/custom.sqlite3\n")
        out = json.loads(self._run("scripts/run_vertical_slice.py").stdout)
        self.assertEqual((out["status"], out["execution_mode"]), ("COMPLETED", "deterministic_fallback"))
        self.assertTrue((self.repo / "data/custom.sqlite3").exists())

        # Live mode with nothing listening must fail, which proves the setting was read.
        (self.repo / ".env").write_text(
            "NGS_ENABLE_LIVE_LLM=true\nNGS_PRIMARY_PROVIDER=local_inference\nNGS_LOCAL_INFERENCE_URL=http://127.0.0.1:9/v1\n"
        )
        self.assertNotEqual(self._run("scripts/run_vertical_slice.py", "--temp-db").returncode, 0)


if __name__ == "__main__":
    unittest.main()
