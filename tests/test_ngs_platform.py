"""Comprehensive unit & integration tests for NEXUS GAME STUDIO."""
from __future__ import annotations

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

from memory.ngs_memory import AssetGovernanceError, MemoryStore  # noqa: E402
from ngs_orchestrator import AgentOrchestrator  # noqa: E402
from ngs_orchestrator.orchestrator import DependencyError, DuplicateRunError, _slugify  # noqa: E402
from ngs_server import create_server  # noqa: E402
from services.model_gateway_bridge import ModelGateway, ModelGatewayError  # noqa: E402
from services.ngs_config import redact_secrets, resolve_safe_path  # noqa: E402
from tools.mcp.ngs_mcp import MCPToolRegistry, ToolPermissionError  # noqa: E402


class TestNGSPlatform(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_root = Path(self._tmp.name)
        (self.tmp_root / "game-workspace" / "MONSTERBOUND").mkdir(parents=True, exist_ok=True)
        self.store = MemoryStore(self.tmp_root / "ngs_test.sqlite3", asset_root=self.tmp_root)
        self.store.upsert_project("MONSTERBOUND", "MONSTERBOUND", "Action RPG", "godot")

    def tearDown(self) -> None:
        self.store.close()
        self._tmp.cleanup()

    def test_asset_governance_immutability_and_approval(self) -> None:
        asset = self.store.register_asset(
            project_id="MONSTERBOUND",
            asset_id="AST-CHAR-001",
            name="Hero Sprite",
            category="sprite",
            file_path="game-workspace/MONSTERBOUND/assets/hero.png",
            sha256="abc123",
            status="REVIEW",
            actor="concept_artist",
        )
        self.assertEqual(asset["version"], 1)

        hero = self.tmp_root / "game-workspace/MONSTERBOUND/assets/hero.png"
        hero.parent.mkdir(parents=True)
        hero.write_bytes(b"hero")
        promote = self.store.create_approval(
            "MONSTERBOUND", "approve_asset", "concept_artist", "Approve hero", "Final art", asset_id="AST-CHAR-001"
        )
        self.store.decide_approval(promote["approval_id"], "APPROVED")
        approved = self.store.transition_asset_status(
            "AST-CHAR-001", "APPROVED", actor="human", qa_status="PASS", approval_id=promote["approval_id"]
        )
        self.assertEqual(approved["status"], "APPROVED")

        # Overwrite attempt must fail
        with self.assertRaises(AssetGovernanceError):
            self.store.register_asset(
                project_id="MONSTERBOUND",
                asset_id="AST-CHAR-001",
                name="Hero Sprite v2",
                category="sprite",
                file_path="game-workspace/MONSTERBOUND/assets/hero_v2.png",
                actor="concept_artist",
            )

        # Delete without approval must fail
        with self.assertRaises(AssetGovernanceError):
            self.store.delete_asset("AST-CHAR-001", actor="concept_artist")

        # Approve deletion explicitly
        appr = self.store.create_approval(
            project_id="MONSTERBOUND",
            action_type="delete_approved_asset",
            requested_by_agent="producer",
            title="Delete old hero asset",
            description="Replacing with new art direction",
            asset_id="AST-CHAR-001",
        )
        self.store.decide_approval(appr["approval_id"], "APPROVED", decided_by="human")
        self.store.delete_asset("AST-CHAR-001", actor="human", approval_id=appr["approval_id"])
        self.assertIsNone(self.store.get_asset("AST-CHAR-001"))

    def test_path_whitelist_and_secret_redaction(self) -> None:
        safe = resolve_safe_path("game-workspace/MONSTERBOUND/docs/test.md", root=self.tmp_root, require_write_whitelist=True)
        self.assertTrue(str(safe).endswith("test.md"))

        with self.assertRaises(PermissionError):
            resolve_safe_path("../outside.txt", root=self.tmp_root, require_write_whitelist=True)

        with self.assertRaises(PermissionError):
            resolve_safe_path(".env", root=self.tmp_root, require_write_whitelist=False)

        with self.assertRaises(PermissionError):
            resolve_safe_path("config/models.yaml", root=self.tmp_root, require_write_whitelist=True)

        masked = redact_secrets("Authorization: Bearer super_secret_token_123 and sk-1234567890abcdef")
        self.assertNotIn("super_secret_token_123", masked)
        self.assertNotIn("sk-1234567890abcdef", masked)

    def test_mcp_tool_permissions_and_audit(self) -> None:
        registry = MCPToolRegistry(
            store=self.store,
            agent_permissions={"researcher": ["fs.read"], "gameplay_developer": ["fs.write"]},
            repo_root=self.tmp_root,
        )
        with self.assertRaises(ToolPermissionError):
            registry.invoke("researcher", "fs.write", {"path": "game-workspace/MONSTERBOUND/x.md", "content": "hi"})

        out = registry.invoke(
            "gameplay_developer",
            "fs.write",
            {"path": "game-workspace/MONSTERBOUND/src/ok.md", "content": "hello world"},
            project_id="MONSTERBOUND",
        )
        self.assertIn("sha256", out)
        invocations = self.store.list_tool_invocations(project_id="MONSTERBOUND")
        statuses = {i["status"] for i in invocations}
        self.assertIn("OK", statuses)
        inv_all = self.store.list_tool_invocations()
        self.assertTrue(any(i["status"] == "DENIED" for i in inv_all))

    def test_model_gateway_health_and_fallback(self) -> None:
        gw = ModelGateway(store=self.store)
        health = gw.check_health("deterministic_local")
        self.assertTrue(health["healthy"])

        with self.assertRaises(ModelGatewayError):
            gw.invoke(agent_id="director", prompt="hi", allow_fallback=False)

        resp = gw.invoke(agent_id="director", prompt="hi", deterministic_output="PLAN_OK", project_id="MONSTERBOUND")
        self.assertTrue(resp.fallback_used)
        self.assertEqual(resp.content, "PLAN_OK")
        usage = self.store.get_usage_summary("MONSTERBOUND")
        self.assertEqual(usage["calls"], 1)

    def test_vertical_slice_workflow(self) -> None:
        orch = AgentOrchestrator(store=self.store, repo_root=self.tmp_root)
        result = orch.run_vertical_slice("MONSTERBOUND", "Design creature stamina recovery mechanic")
        self.assertEqual(result["run"]["status"], "COMPLETED")
        self.assertTrue(result["qa_passed"])
        self.assertEqual(len(result["tasks"]), 5)
        self.assertEqual(len(result["executions"]), 5)
        self.assertEqual(len(result["artifacts"]), 5)

        agents_used = {e["agent_id"] for e in result["executions"]}
        self.assertEqual(agents_used, {"director", "architect", "producer", "gameplay_developer", "qa"})

        for art in result["artifacts"]:
            if art["file_path"]:
                self.assertTrue((self.tmp_root / art["file_path"]).exists())

    def test_http_api_and_studio_ui(self) -> None:
        server = create_server(host="127.0.0.1", port=0, db_path=self.tmp_root / "http.sqlite3", repo_root=self.tmp_root)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{port}"
        opener = urllib.request.build_opener()
        opener.addheaders = [("Authorization", f"Bearer {server.ngs_state.auth_token}")]  # type: ignore[attr-defined]
        try:
            # Studio UI HTML
            with opener.open(f"{base}/", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                html = resp.read().decode("utf-8")
                self.assertIn("NEXUS GAME STUDIO", html)

            # Execute vertical slice via REST
            req = urllib.request.Request(
                f"{base}/api/runs",
                data=json.dumps({"project_id": "MONSTERBOUND", "request_text": "Create battle turn queue"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with opener.open(req, timeout=10) as resp:
                self.assertEqual(resp.status, 201)
                data = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(data["run"]["status"], "COMPLETED")

            # Dashboard reflects real persisted data
            with opener.open(f"{base}/api/dashboard", timeout=5) as resp:
                dash = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(dash["runs_count"], 1)
                self.assertEqual(dash["tasks_completed"], 5)

            # Asset governance returns HTTP 409 on APPROVED overwrite
            a_req = urllib.request.Request(
                f"{base}/api/assets",
                data=json.dumps({"project_id": "MONSTERBOUND", "asset_id": "AST-HTTP-1", "name": "Icon", "file_path": "game-workspace/MONSTERBOUND/assets/icon.png"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            opener.open(a_req, timeout=5).close()
            icon = self.tmp_root / "game-workspace/MONSTERBOUND/assets/icon.png"
            icon.parent.mkdir(parents=True)
            icon.write_bytes(b"icon")
            store = server.ngs_state.store  # type: ignore[attr-defined]
            appr = store.create_approval("MONSTERBOUND", "approve_asset", "user", "Approve icon", "", asset_id="AST-HTTP-1")
            store.decide_approval(appr["approval_id"], "APPROVED")
            s_req = urllib.request.Request(
                f"{base}/api/assets/AST-HTTP-1/status",
                data=json.dumps(
                    {"status": "APPROVED", "actor": "human", "qa_status": "PASS", "approval_id": appr["approval_id"]}
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            opener.open(s_req, timeout=5).close()
            try:
                opener.open(a_req, timeout=5)
                self.fail("Expected HTTP 409 for overwriting APPROVED asset")
            except urllib.error.HTTPError as exc:
                self.assertEqual(exc.code, 409)
        finally:
            server.shutdown()
            server.server_close()
            server.ngs_state.store.close()  # type: ignore[attr-defined]

    def test_capability_routing_blocks_image_model_for_chat(self) -> None:
        gw = ModelGateway(store=self.store)
        with self.assertRaises(ModelGatewayError):
            gw.select_model(
                required_capability="chat",
                preferred_provider="optional_remote_openai_compatible",
                preferred_model="gpt-image-2.6",
            )
        with self.assertRaises(ModelGatewayError):
            gw.select_model(
                required_capability="coding",
                preferred_provider="optional_remote_openai_compatible",
                preferred_model="gpt-image-2.6",
            )
        provider, model = gw.select_model(
            required_capability="image_generation",
            preferred_provider="optional_remote_openai_compatible",
        )
        self.assertEqual(provider, "optional_remote_openai_compatible")
        self.assertEqual(model, "gpt-image-2.6")

    def test_default_provider_no_remote_required_and_adapter_accuracy(self) -> None:
        gw = ModelGateway(store=self.store)
        self.assertEqual(gw.default_provider, "deterministic_local")
        providers = {p["provider_id"]: p for p in gw.list_providers()}
        self.assertEqual(providers["deterministic_local"]["adapter_status"], "implemented_local_fallback")
        self.assertTrue(providers["optional_remote_openai_compatible"]["optional"])
        self.assertEqual(providers["anthropic"]["adapter_status"], "config_only_not_implemented")
        self.assertEqual(providers["gemini"]["adapter_status"], "config_only_not_implemented")
        self.assertEqual(providers["local_inference"]["adapter_status"], "implemented_adapter")

        for unimpl in ("anthropic", "gemini", "local_inference"):
            with self.assertRaises(ModelGatewayError):
                gw.invoke(agent_id="director", prompt="hi", preferred_provider=unimpl, allow_fallback=False)

    def test_sqlite_persistence_survives_restart(self) -> None:
        db_file = self.tmp_root / "persist_check.sqlite3"
        s1 = MemoryStore(db_file)
        s1.upsert_project("TEST_GAME", "Test Game", "Puzzle", "godot")
        run = s1.create_run("TEST_GAME", "Persist test run")
        s1.close()

        s2 = MemoryStore(db_file)
        try:
            self.assertIsNotNone(s2.get_project("TEST_GAME"))
            self.assertIsNotNone(s2.get_run(run["run_id"]))
        finally:
            s2.close()

    def test_resume_run_duplicate_protection_and_execution_mode(self) -> None:
        orch = AgentOrchestrator(store=self.store, repo_root=self.tmp_root)
        # Duplicate active run protection
        active = self.store.create_run("MONSTERBOUND", "Build quest tracker")
        with self.assertRaises(DuplicateRunError):
            orch.run_vertical_slice("MONSTERBOUND", "Build quest tracker")

        # Resume from checkpoint completes all remaining stages cleanly
        resumed = orch.resume_run(active["run_id"])
        self.assertEqual(resumed["run"]["status"], "COMPLETED")
        self.assertEqual(resumed["execution_mode"], "deterministic_fallback")
        self.assertTrue(resumed["fallback_used"])
        self.assertEqual(resumed["qa_status"], "PASS")
        for ex in resumed["executions"]:
            self.assertEqual(ex["execution_mode"], "deterministic_fallback")
            self.assertEqual(ex["fallback_used"], 1)

    def test_different_requests_never_share_files(self) -> None:
        requests = [
            "Design creature capture stamina system for region one",
            "Design creature capture stamina system for boss fights",
            "戦闘",
            "捕獲",
            "Thiết kế hệ thống",
            "Thiet ke he thong",
        ]
        slugs = [_slugify(r) for r in requests]
        self.assertEqual(len(set(slugs)), len(requests))
        self.assertTrue(slugs[4].startswith("thiet_ke_he_thong_"))
        self.assertTrue(_slugify("Đấu trường").startswith("dau_truong_"))
        self.assertEqual(_slugify(" Stamina System "), _slugify("stamina system"))

        orch = AgentOrchestrator(store=self.store, repo_root=self.tmp_root)
        for text in requests[:2]:
            self.assertEqual(orch.run_vertical_slice("MONSTERBOUND", text)["run"]["status"], "COMPLETED")
        self.assertEqual(len(list((self.tmp_root / "game-workspace/MONSTERBOUND/src").iterdir())), 2)

    def test_dependency_validation_and_retry_exhaustion(self) -> None:
        orch = AgentOrchestrator(store=self.store, repo_root=self.tmp_root)
        t1 = self.store.create_task("MONSTERBOUND", "Parent", "director", status="READY")
        t2 = self.store.create_task("MONSTERBOUND", "Child", "architect", status="READY", dependencies=[t1["task_id"]])
        with self.assertRaises(DependencyError):
            orch._assert_dependencies_completed(t2["task_id"])

        # Retry exhaustion marks task FAILED after max_retries + 1 attempts
        t3 = self.store.create_task("MONSTERBOUND", "Bad Tool", "director", status="READY")
        with self.assertRaises(RuntimeError):
            orch._run_agent_step(
                run_id=None,  # type: ignore[arg-type]
                project_id="MONSTERBOUND",
                task_id=t3["task_id"],
                agent_id="director",
                prompt="Should fail",
                deterministic_output="never",
                tool_calls=[("fs.write", {"path": "game-workspace/MONSTERBOUND/x.md", "content": "denied"})],
                max_retries=1,
            )
        failed_task = self.store.get_task(t3["task_id"])
        self.assertEqual(failed_task["status"], "FAILED")
        self.assertEqual(failed_task["retry_count"], 1)


if __name__ == "__main__":
    unittest.main()
