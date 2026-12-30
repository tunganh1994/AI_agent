"""Asset approval binding, database write protection, and foreign-request blocking."""
from __future__ import annotations

import http.client
import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "agent-orchestrator"))

from memory.ngs_memory import AssetGovernanceError, MemoryStore, sha256_file  # noqa: E402
from ngs_orchestrator import AgentOrchestrator  # noqa: E402
from ngs_server import create_server  # noqa: E402

P = "MONSTERBOUND"


class TestAssetGovernance(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = MemoryStore(self.root / "t.sqlite3")
        self.addCleanup(self.store.close)
        self.tools = AgentOrchestrator(store=self.store, repo_root=self.root).tools

    def _register(self, asset_id: str) -> None:
        path = self.root / f"game-workspace/{asset_id}.txt"
        path.parent.mkdir(exist_ok=True)
        path.write_text("v1")
        self.store.register_asset(P, asset_id, asset_id, "sprite", f"game-workspace/{asset_id}.txt")

    def _approval(self, asset_id: str, action: str, decision: str | None = "APPROVED") -> str:
        aid = self.store.create_approval(P, action, "producer", "t", "d", asset_id=asset_id)["approval_id"]
        if decision:
            self.store.decide_approval(aid, decision)
        return aid

    def _approve(self, asset_id: str, approval_id: str | None, qa: str | None = "PASS") -> dict:
        return self.store.transition_asset_status(asset_id, "APPROVED", "human", approval_id=approval_id, qa_status=qa)

    def test_agent_cannot_register_approved_asset(self) -> None:
        args = {"asset_id": "A", "name": "n", "file_path": "game-workspace/a.png", "status": "APPROVED"}
        with self.assertRaises(AssetGovernanceError):
            self.tools.invoke("concept_artist", "asset.register", args, project_id=P)
        self.assertIsNone(self.store.get_asset("A"))

    def test_promotion_needs_qa_pass_and_matching_approval(self) -> None:
        self._register("A")
        self._register("B")
        good = self._approval("A", "approve_asset")
        refused = {
            "no approval": (None, "PASS"),
            "qa pending": (good, None),
            "undecided": (self._approval("A", "approve_asset", None), "PASS"),
            "rejected": (self._approval("A", "approve_asset", "REJECTED"), "PASS"),
            "other asset": (self._approval("B", "approve_asset"), "PASS"),
            "other action": (self._approval("A", "delete_approved_asset"), "PASS"),
        }
        for name, (approval_id, qa) in refused.items():
            with self.subTest(name), self.assertRaises(AssetGovernanceError):
                self._approve("A", approval_id, qa)
        self.assertEqual(self._approve("A", good)["status"], "APPROVED")

    def test_approval_does_not_cover_later_version(self) -> None:
        self._register("A")
        old = self._approval("A", "approve_asset")
        self._register("A")
        with self.assertRaisesRegex(AssetGovernanceError, "older version"):
            self._approve("A", old)

    def test_approval_covers_only_the_file_content_that_was_reviewed(self) -> None:
        self._register("A")
        approval = self._approval("A", "approve_asset")
        path = self.root / "game-workspace/A.txt"
        self.tools.invoke("gameplay_developer", "fs.write", {"path": "game-workspace/A.txt", "content": "swapped"})
        with self.assertRaisesRegex(AssetGovernanceError, "file changed"):
            self._approve("A", approval)
        path.unlink()
        with self.assertRaisesRegex(AssetGovernanceError, "does not exist"):
            self._approve("A", self._approval("A", "approve_asset"))
        path.write_text("v1")
        self.assertEqual(self._approve("A", approval)["sha256"], sha256_file(path))

    def test_old_database_gets_approval_hash_column(self) -> None:
        db = self.root / "old.sqlite3"
        MemoryStore(db).close()
        conn = sqlite3.connect(db)
        conn.execute("ALTER TABLE approvals DROP COLUMN asset_sha256")
        conn.commit()
        conn.close()
        store = MemoryStore(db)
        self.addCleanup(store.close)
        self.assertEqual(store.create_approval(P, "general", "u", "t", "d")["asset_sha256"], "")

    def test_approval_is_single_use_and_action_bound(self) -> None:
        self._register("A")
        promote = self._approval("A", "approve_asset")
        self._approve("A", promote)
        with self.assertRaises(AssetGovernanceError):
            self.store.delete_asset("A", "bot", promote)
        unlock = self._approval("A", "overwrite_approved_asset")
        self.store.transition_asset_status("A", "REVIEW", "human", approval_id=unlock)
        with self.assertRaisesRegex(AssetGovernanceError, "already been used"):
            self._approve("A", promote)

        self._approve("A", self._approval("A", "approve_asset"))
        self.store.delete_asset("A", "human", self._approval("A", "delete_approved_asset"))
        self.assertIsNone(self.store.get_asset("A"))

    def test_fs_write_cannot_touch_database_or_approved_file(self) -> None:
        for path in ("data/ngs_studio.sqlite3", "game-workspace/../data/ngs_studio.sqlite3"):
            with self.subTest(path), self.assertRaises(PermissionError):
                self.tools.invoke("gameplay_developer", "fs.write", {"path": path, "content": "x"})
        self.assertFalse((self.root / "data").exists())

        self._register("A")
        write = {"path": "game-workspace/A.txt", "content": "v1"}
        self.tools.invoke("gameplay_developer", "fs.write", write)
        self._approve("A", self._approval("A", "approve_asset"))
        with self.assertRaises(AssetGovernanceError):
            self.tools.invoke("gameplay_developer", "fs.write", {**write, "content": "v2"})
        self.assertEqual((self.root / "game-workspace/A.txt").read_text(), "v1")


class TestForeignRequests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.server = create_server(port=0, db_path=root / "h.sqlite3", repo_root=root)
        self.store = self.server.ngs_state.store
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.store.close)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def _status(self, method: str, path: str, headers: dict[str, str], body: dict | None = None) -> int:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request(method, path, body=json.dumps(body) if body else None, headers=headers)
            return conn.getresponse().status
        finally:
            conn.close()

    def test_other_sites_cannot_decide_approvals(self) -> None:
        aid = self.store.create_approval(P, "general", "user", "t", "d")["approval_id"]
        path, body = f"/api/approvals/{aid}/decide", {"decision": "APPROVED"}
        for headers in (
            {"Origin": "https://evil.example", "Content-Type": "text/plain"},
            {"Origin": "null"},
            {"Origin": "http://localhost:3000"},
            {"Host": "evil.example", "Origin": "http://evil.example"},
        ):
            with self.subTest(headers):
                self.assertEqual(self._status("POST", path, headers, body), 403)
        self.assertEqual(self.store.get_approval(aid)["status"], "PENDING")

        for host in (f"127.0.0.1:{self.port}", f"localhost:{self.port}"):
            self.assertEqual(self._status("POST", path, {"Host": host, "Origin": f"http://{host}"}, body), 200)

    def test_reads_need_local_host_and_scripts_still_work(self) -> None:
        self.assertEqual(self._status("GET", "/api/dashboard", {"Host": "evil.example"}), 403)
        self.assertEqual(self._status("GET", "/api/dashboard", {}), 200)
        self.assertEqual(self._status("POST", "/api/models/deterministic_local/health", {}), 200)


if __name__ == "__main__":
    unittest.main()
