"""Integration tests for async workflow runs, GET /api/runs/<id>, and SSE /api/events/stream."""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "agent-orchestrator"))

from ngs_server import create_server  # noqa: E402


class TestAsyncRunsAndSSE(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        (self.tmp / "game-workspace" / "MONSTERBOUND").mkdir(parents=True, exist_ok=True)
        self.server = create_server(host="127.0.0.1", port=0, db_path=self.tmp / "async.sqlite3", repo_root=self.tmp)
        self.port = self.server.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.token = self.server.ngs_state.auth_token  # type: ignore[attr-defined]
        self.headers = {"Content-Type": "application/json", "Authorization": f"Bearer {self.token}"}

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.server.ngs_state.store.close()  # type: ignore[attr-defined]
        self._tmp.cleanup()

    def test_async_run_poll_and_sse_stream(self) -> None:
        # 1. Queue async workflow run (returns HTTP 202 immediately)
        req = urllib.request.Request(
            f"{self.base}/api/runs",
            data=json.dumps({"project_id": "MONSTERBOUND", "request_text": "Design async stamina bar", "async": True}).encode("utf-8"),
            headers=self.headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            self.assertEqual(resp.status, 202)
            accepted = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(accepted["async"])
            run_id = accepted["run"]["run_id"]
            poll_url = accepted["poll_url"]

        # 2. Poll GET /api/runs/<run_id> until COMPLETED
        final_snap = None
        for _ in range(50):
            p_req = urllib.request.Request(f"{self.base}{poll_url}", headers=self.headers)
            with urllib.request.urlopen(p_req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                snap = json.loads(resp.read().decode("utf-8"))
                if snap["run"]["status"] in ("COMPLETED", "FAILED"):
                    final_snap = snap
                    break
            time.sleep(0.1)

        self.assertIsNotNone(final_snap)
        self.assertEqual(final_snap["run"]["status"], "COMPLETED")
        self.assertEqual(len(final_snap["tasks"]), 5)
        self.assertEqual(len(final_snap["executions"]), 5)
        self.assertEqual(len(final_snap["artifacts"]), 5)

        # 3. Verify GET /api/events/stream returns real SSE frames
        sse_req = urllib.request.Request(
            f"{self.base}/api/events/stream?after_id=0&max_seconds=0.8",
            headers={"Authorization": f"Bearer {self.token}"},
        )
        with urllib.request.urlopen(sse_req, timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("text/event-stream", resp.headers.get("Content-Type", ""))
            body = resp.read().decode("utf-8")
            self.assertIn("event: run.created", body)
            self.assertIn(run_id, body)

        # 4. Unknown run_id returns 404
        miss_req = urllib.request.Request(f"{self.base}/api/runs/run_does_not_exist", headers=self.headers)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(miss_req, timeout=5)
        self.assertEqual(ctx.exception.code, 404)

    def test_async_run_requires_auth_and_rejects_duplicate_active_run(self) -> None:
        unauth = urllib.request.Request(
            f"{self.base}/api/runs/run_x",
            headers={"Host": f"127.0.0.1:{self.port}"},
        )
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(unauth, timeout=5)
        self.assertEqual(ctx.exception.code, 401)

        # Pre-create an active RUNNING run and ensure async POST returns 409
        self.server.ngs_state.store.create_run("MONSTERBOUND", "Active duplicate test")  # type: ignore[attr-defined]
        dup_req = urllib.request.Request(
            f"{self.base}/api/runs",
            data=json.dumps({"project_id": "MONSTERBOUND", "request_text": "active duplicate test", "async": True}).encode("utf-8"),
            headers=self.headers,
            method="POST",
        )
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(dup_req, timeout=5)
        self.assertEqual(ctx.exception.code, 409)


if __name__ == "__main__":
    unittest.main()
