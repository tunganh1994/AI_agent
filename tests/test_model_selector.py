"""Unit & API tests for ModelSelector (independent Model Gateway layer)."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "agent-orchestrator"))

from ngs_server import create_server  # noqa: E402
from services.model_gateway_bridge import HardwareSnapshot, ModelSelectionError, ModelSelector  # noqa: E402


def _write_fake_model(directory: Path, name: str, content: bytes) -> str:
    p = directory / name
    p.write_bytes(content)
    return hashlib.sha256(content).hexdigest()


class TestModelSelector(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.models_dir = self.tmp / "models"
        self.models_dir.mkdir(parents=True)
        self.sha_primary = _write_fake_model(self.models_dir, "primary.gguf", b"primary-model-bytes")
        self.sha_fallback = _write_fake_model(self.models_dir, "fallback.gguf", b"fallback-model-bytes")
        self.candidates = [
            {
                "id": "primary-1.5b",
                "priority": 1,
                "role": "primary",
                "filename": "primary.gguf",
                "license": "apache-2.0",
                "source_url": "https://example.invalid/primary.gguf",
                "sha256": self.sha_primary,
                "min_free_vram_mb": 1600,
                "min_free_ram_mb": 2000,
                "n_gpu_layers": 99,
                "context_size": 4096,
            },
            {
                "id": "fallback-0.5b",
                "priority": 2,
                "role": "fallback",
                "filename": "fallback.gguf",
                "license": "apache-2.0",
                "source_url": "https://example.invalid/fallback.gguf",
                "sha256": self.sha_fallback,
                "min_free_vram_mb": 800,
                "min_free_ram_mb": 1000,
                "n_gpu_layers": 99,
                "context_size": 4096,
            },
        ]

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_selects_primary_when_healthy(self) -> None:
        hw = HardwareSnapshot("GTX 1650", 4096, 3200, 16000, 9000, True)
        res = ModelSelector().select(
            candidates=self.candidates,
            hardware=hw,
            models_dir=self.models_dir,
            startup_probe=lambda _c, _p: (True, "ok"),
        )
        self.assertEqual(res.selected_id, "primary-1.5b")
        self.assertFalse(res.fallback_used)
        self.assertEqual(len(res.attempts), 1)
        self.assertTrue(res.attempts[0]["sha256_verified"])

    def test_falls_back_explicitly_when_vram_too_low(self) -> None:
        hw = HardwareSnapshot("GTX 1650", 4096, 1000, 16000, 9000, True)
        res = ModelSelector().select(candidates=self.candidates, hardware=hw, models_dir=self.models_dir)
        self.assertEqual(res.selected_id, "fallback-0.5b")
        self.assertTrue(res.fallback_used)
        self.assertEqual(len(res.attempts), 2)
        self.assertIn("INSUFFICIENT_VRAM", res.attempts[0]["reason"])
        self.assertTrue(res.attempts[1]["selected"])

    def test_rejects_bad_checksum_and_missing_metadata(self) -> None:
        bad = [
            {**self.candidates[0], "sha256": "0" * 64},
            {**self.candidates[1], "license": ""},
        ]
        hw = HardwareSnapshot("GTX 1650", 4096, 3200, 16000, 9000, True)
        with self.assertRaises(ModelSelectionError) as ctx:
            ModelSelector().select(candidates=bad, hardware=hw, models_dir=self.models_dir)
        self.assertEqual(len(ctx.exception.attempts), 2)
        self.assertIn("CHECKSUM_MISMATCH", ctx.exception.attempts[0]["reason"])
        self.assertEqual(ctx.exception.attempts[1]["reason"], "MISSING_SOURCE_LICENSE_OR_CHECKSUM")

    def test_records_benchmark_history(self) -> None:
        hist_path = self.tmp / "bench.json"
        sel = ModelSelector()
        sel.record_benchmark({"model": "primary-1.5b", "tok_per_sec": 84.6}, path=hist_path)
        sel.record_benchmark({"model": "fallback-0.5b", "tok_per_sec": 120.1}, path=hist_path)
        data = json.loads(hist_path.read_text(encoding="utf-8"))
        self.assertEqual(len(data), 2)
        self.assertEqual(data[0]["model"], "primary-1.5b")

    def test_selects_by_workload_and_capabilities_not_just_vram(self) -> None:
        cands = [
            {**self.candidates[0], "capabilities": ["chat", "coding", "reasoning"], "workloads": ["coding", "agent_planning"]},
            {**self.candidates[1], "capabilities": ["chat", "fast"], "workloads": ["helper_fast"]},
        ]
        # Low VRAM still cannot force helper_fast 0.5B for agent_planning!
        low_hw = HardwareSnapshot("GTX 1650", 4096, 1000, 16000, 9000, True)
        with self.assertRaises(ModelSelectionError) as ctx:
            ModelSelector().select(candidates=cands, hardware=low_hw, models_dir=self.models_dir, required_workload="agent_planning")
        self.assertIn("INSUFFICIENT_VRAM", ctx.exception.attempts[0]["reason"])
        self.assertIn("WORKLOAD_NOT_SUPPORTED", ctx.exception.attempts[1]["reason"])

        # helper_fast explicitly chooses the 0.5B model cleanly
        res = ModelSelector().select(candidates=cands, hardware=low_hw, models_dir=self.models_dir, required_workload="helper_fast")
        self.assertEqual(res.selected_id, "fallback-0.5b")

    def test_api_models_selection_endpoint_requires_auth(self) -> None:
        (self.tmp / "game-workspace" / "MONSTERBOUND").mkdir(parents=True)
        server = create_server(host="127.0.0.1", port=0, db_path=self.tmp / "s.sqlite3", repo_root=self.tmp)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            unauth = urllib.request.Request(f"http://127.0.0.1:{port}/api/models/selection")
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(unauth, timeout=5)
            self.assertEqual(ctx.exception.code, 401)
        finally:
            server.shutdown()
            server.server_close()
            server.ngs_state.store.close()  # type: ignore[attr-defined]


if __name__ == "__main__":
    unittest.main()
