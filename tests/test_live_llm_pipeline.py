"""Live-LLM pipeline tests against a mock llama-server (OpenAI-compatible) endpoint."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "agent-orchestrator"))

from memory.ngs_memory import MemoryStore  # noqa: E402
from ngs_orchestrator import AgentOrchestrator  # noqa: E402
from ngs_orchestrator.orchestrator import _parse_verdict, _slugify  # noqa: E402
from services.model_gateway_bridge import ModelGateway, ModelGatewayError  # noqa: E402
from services.ngs_config import get_models_config  # noqa: E402

SLUG = _slugify("Stamina system")
REPLIES = {
    "Director": "BRIEF_FROM_LLM",
    "Architect": "ARCH_FROM_LLM",
    "Producer": "PLAN_FROM_LLM",
    "Gameplay Developer": "IMPL_FROM_LLM: a risk-reward stamina loop with task-based recovery.\r\nLine two.",
    "QA Engineer": "Looks complete.\nVERDICT: PASS",
}


class TestLiveLLMPipeline(unittest.TestCase):
    def setUp(self) -> None:
        self.replies: dict[str, str | list[str]] = dict(REPLIES)
        self.finish_reason = "stop"
        self.requests: dict[str, dict] = {}
        self.request_log: list[str] = []
        self.auth_headers: list[str | None] = []
        test = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:
                return

            def do_POST(self) -> None:  # noqa: N802
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                role = body["messages"][0]["content"].split("Role: ")[1].split(" Agent.")[0]
                test.requests[role] = body
                test.request_log.append(role)
                reply = test.replies[role]
                if isinstance(reply, list):
                    reply = reply.pop(0) if len(reply) > 1 else reply[0]
                test.auth_headers.append(self.headers.get("Authorization"))
                raw = json.dumps(
                    {"choices": [{"message": {"content": reply}, "finish_reason": test.finish_reason}]}
                ).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

        env = mock.patch.dict(
            os.environ,
            {
                "NGS_ENABLE_LIVE_LLM": "true",
                "NGS_PRIMARY_PROVIDER": "local_inference",
                "NGS_LOCAL_INFERENCE_URL": f"http://127.0.0.1:{self.server.server_address[1]}/v1",
            },
        )
        env.start()
        self.addCleanup(env.stop)

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "game-workspace" / "MONSTERBOUND").mkdir(parents=True)
        self.store = MemoryStore(self.root / "t.sqlite3")
        self.addCleanup(self.store.close)
        self.orch = AgentOrchestrator(store=self.store, repo_root=self.root)

    def _run(self) -> dict:
        return self.orch.run_vertical_slice("MONSTERBOUND", "Stamina system")

    def _file(self, rel: str) -> str:
        return (self.root / "game-workspace" / "MONSTERBOUND" / rel).read_text(encoding="utf-8")

    def _prompt(self, role: str) -> str:
        return self.requests[role]["messages"][1]["content"]

    def test_model_output_reaches_files_and_next_agents(self) -> None:
        result = self._run()
        self.assertEqual(result["run"]["status"], "COMPLETED")
        self.assertEqual(result["execution_mode"], "live_llm")
        self.assertEqual({e["provider"] for e in result["executions"]}, {"local_inference"})

        self.assertEqual(self._file(f"docs/{SLUG}_architecture.md"), "ARCH_FROM_LLM")
        self.assertIn("IMPL_FROM_LLM", self._file(f"src/{SLUG}_spec.md"))
        self.assertIn("Looks complete.", self._file(f"tests/{SLUG}_qa_report.md"))

        self.assertIn("BRIEF_FROM_LLM", self._prompt("Architect"))
        self.assertIn("ARCH_FROM_LLM", self._prompt("Producer"))
        self.assertIn("ARCH_FROM_LLM", self._prompt("Gameplay Developer"))
        self.assertIn("PLAN_FROM_LLM", self._prompt("Gameplay Developer"))
        self.assertIn("IMPL_FROM_LLM", self._prompt("QA Engineer"))

        self.assertEqual(self.requests["Director"]["max_tokens"], 2048)
        self.assertEqual(set(self.auth_headers), {None})

    def test_qa_rejection_or_missing_verdict_fails_run(self) -> None:
        for reply in ("Missing recovery rules.\nVERDICT: FAIL", "Seems fine to me."):
            with self.subTest(reply=reply):
                self.replies["QA Engineer"] = reply
                result = self._run()
                self.assertEqual(result["run"]["status"], "FAILED")
                self.assertEqual(result["qa_status"], "FAIL")
                self.assertIn("**Verdict**: `FAIL`", self._file(f"tests/{SLUG}_qa_report.md"))

    def test_automatic_checks_override_model_pass(self) -> None:
        self.replies["Gameplay Developer"] = "Too short"
        self.assertEqual(self._run()["qa_status"], "FAIL")

    def test_qa_detects_deliverable_changed_after_handover(self) -> None:
        self.replies["QA Engineer"] = ""  # QA crashes, leaving the developer stage completed
        with self.assertRaises(RuntimeError):
            self._run()
        run_id = self.store.list_runs()[0]["run_id"]
        self.replies["QA Engineer"] = "VERDICT: PASS"
        spec = self.root / f"game-workspace/MONSTERBOUND/src/{SLUG}_spec.md"
        spec.write_text("Another run replaced this file with unrelated content, long enough.", encoding="utf-8")
        self.orch.MAX_QA_REWORK = 0
        self.assertEqual(self.orch.resume_run(run_id)["qa_status"], "FAIL")

    def _count(self, role: str) -> int:
        return self.request_log.count(role)

    def test_developer_revises_after_qa_rejection(self) -> None:
        self.replies["Gameplay Developer"] = ["FIRST_VERSION without any recovery rules at all.", "SECOND_VERSION with the recovery rules added."]
        self.replies["QA Engineer"] = ["Recovery rules missing.\nVERDICT: FAIL", "VERDICT: PASS"]
        result = self._run()
        self.assertEqual((result["run"]["status"], result["qa_status"]), ("COMPLETED", "PASS"))
        self.assertIsNone(result["run"]["error"])
        self.assertIn("SECOND_VERSION", self._file(f"src/{SLUG}_spec.md"))
        self.assertIn("FIRST_VERSION", self._prompt("Gameplay Developer"))
        self.assertIn("Recovery rules missing.", self._prompt("Gameplay Developer"))
        self.assertIn("SECOND_VERSION", self._prompt("QA Engineer"))
        self.assertNotIn("FIRST_VERSION", self._prompt("QA Engineer"))
        self.assertEqual((self._count("Architect"), self._count("Gameplay Developer")), (1, 2))
        self.assertEqual({t["status"] for t in result["tasks"]}, {"COMPLETED"})
        self.assertEqual(len(result["tasks"]), 5)

    def test_rework_is_bounded_and_resume_revises_again(self) -> None:
        self.replies["QA Engineer"] = "Still wrong.\nVERDICT: FAIL"
        run = self._run()["run"]
        self.assertEqual(run["status"], "FAILED")
        self.assertEqual(self._count("Gameplay Developer"), 3)
        self.replies["QA Engineer"] = "VERDICT: PASS"
        self.assertEqual(self.orch.resume_run(run["run_id"])["run"]["status"], "COMPLETED")
        self.assertEqual(self._count("Gameplay Developer"), 4)

    def test_crash_during_rework_keeps_the_revision(self) -> None:
        self.replies["Gameplay Developer"] = ["FIRST_VERSION without any recovery rules at all.", "SECOND_VERSION with the recovery rules added."]
        self.replies["QA Engineer"] = ["VERDICT: FAIL", "", "", "VERDICT: PASS"]
        with self.assertRaises(RuntimeError):
            self._run()
        run_id = self.store.list_runs()[0]["run_id"]
        self.assertEqual(self.orch.resume_run(run_id)["run"]["status"], "COMPLETED")
        self.assertEqual(self._count("Gameplay Developer"), 2)
        self.assertIn("SECOND_VERSION", self._file(f"src/{SLUG}_spec.md"))

    def test_unusable_model_response_fails_run_instead_of_using_template(self) -> None:
        for content, finish, message in (("", "stop", "empty content"), ("half a plan", "length", "cut off")):
            with self.subTest(message=message):
                self.replies["Architect"], self.finish_reason = content, "stop"
                if finish == "length":
                    self.finish_reason = finish
                with self.assertRaisesRegex(RuntimeError, message):
                    self._run()
                self.assertEqual(self.store.list_runs()[0]["status"], "FAILED")
                self.assertFalse((self.root / f"game-workspace/MONSTERBOUND/docs/{SLUG}_architecture.md").exists())

    def test_provider_without_models_is_reported(self) -> None:
        config = get_models_config()
        config["providers"]["local_inference"]["models"] = {}
        gateway = ModelGateway(config=config)
        with self.assertRaisesRegex(ModelGatewayError, "no configured model"):
            gateway.invoke(agent_id="director", prompt="hi", allow_fallback=False)
        self.assertIn("no configured model", gateway.invoke(agent_id="director", prompt="hi").error)

    def test_secret_check_ignores_ordinary_words(self) -> None:
        def passed(text: str) -> bool:
            return self.orch.tools.invoke("qa", "test.run", {"content": text, "min_length": 1})["passed"]

        self.assertTrue(passed("risk-reward and task-based design"))
        self.assertFalse(passed("key = sk-1234567890abcdef"))

    def test_parse_verdict(self) -> None:
        self.assertEqual(_parse_verdict("**VERDICT: PASS**"), "PASS")
        self.assertEqual(_parse_verdict("## Verdict: **FAIL**"), "FAIL")
        self.assertIsNone(_parse_verdict("VERDICT: PASS or FAIL"))
        self.assertIsNone(_parse_verdict("no verdict here"))


if __name__ == "__main__":
    unittest.main()
