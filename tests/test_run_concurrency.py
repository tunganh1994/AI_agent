"""Only one executor per run, across threads and processes; crashed runs stay resumable."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "agent-orchestrator"))

from memory.ngs_memory import MemoryStore  # noqa: E402
from ngs_orchestrator import AgentOrchestrator  # noqa: E402
from ngs_orchestrator.orchestrator import DuplicateRunError  # noqa: E402

P = "MONSTERBOUND"
HOLD_LOCK = """
import sys
from memory.ngs_memory import MemoryStore
with MemoryStore(sys.argv[1]).exclusive_run(sys.argv[2]) as ok:
    print(ok, flush=True)
    sys.stdin.read()
"""


class TestRunConcurrency(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = MemoryStore(self.root / "t.sqlite3")
        self.addCleanup(self.store.close)
        self.orch = AgentOrchestrator(store=self.store, repo_root=self.root)

    def _race(self, action) -> list[str]:
        barrier, results = threading.Barrier(4), []

        def go() -> None:
            barrier.wait()
            try:
                action()
                results.append("ran")
            except DuplicateRunError:
                results.append("refused")

        threads = [threading.Thread(target=go) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return results

    def test_concurrent_resume_never_duplicates_work(self) -> None:
        run_id = self.store.create_run(P, "Quest log")["run_id"]
        self.assertIn("ran", self._race(lambda: self.orch.resume_run(run_id)))
        self.assertEqual(len(self.store.list_tasks(run_id=run_id)), 5)
        self.assertEqual(self.store.get_run(run_id)["status"], "COMPLETED")

    def test_resume_refused_while_run_is_executing(self) -> None:
        seen: list[str] = []
        invoke = self.orch.gateway.invoke

        def resume_from_inside(**kwargs):
            if not seen:
                seen.append("resumed")  # set first, so a missing lock fails the test instead of recursing forever
                try:
                    self.orch.resume_run(kwargs["run_id"])
                except DuplicateRunError:
                    seen[0] = "refused"
            return invoke(**kwargs)

        self.orch.gateway.invoke = resume_from_inside
        self.orch.run_vertical_slice(P, "Quest log")
        self.assertEqual(seen, ["refused"])

    def test_duplicate_check_and_creation_are_atomic(self) -> None:
        # Hold every started run open so that all four requests really overlap.
        gate = threading.Event()
        invoke = self.orch.gateway.invoke
        self.orch.gateway.invoke = lambda **kw: (gate.wait(10), invoke(**kw))[1]
        threading.Timer(1.0, gate.set).start()
        results = self._race(lambda: self.orch.run_vertical_slice(P, "Quest log"))
        self.assertEqual(sorted(results), ["ran", "refused", "refused", "refused"])
        self.assertEqual(len(self.store.list_runs()), 1)

    def test_other_process_blocks_resume_until_it_dies(self) -> None:
        run_id = self.store.create_run(P, "Quest log")["run_id"]
        proc = subprocess.Popen(
            [sys.executable, "-c", HOLD_LOCK, str(self.root / "t.sqlite3"), run_id],
            cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
        )
        try:
            self.assertEqual(proc.stdout.readline().strip(), "True")
            with self.assertRaises(DuplicateRunError):
                self.orch.resume_run(run_id)
        finally:
            proc.kill()
            proc.communicate()
        self.assertEqual(self.orch.resume_run(run_id)["run"]["status"], "COMPLETED")

    def test_error_is_cleared_once_run_completes(self) -> None:
        run_id = self.store.create_run(P, "Quest log")["run_id"]
        self.store.update_run(run_id, status="FAILED", error="model offline")
        self.assertIsNone(self.orch.resume_run(run_id)["run"]["error"])

    def test_unknown_project_is_reported(self) -> None:
        with self.assertRaisesRegex(KeyError, "Project not found"):
            self.orch.run_vertical_slice("NOPE", "x")


if __name__ == "__main__":
    unittest.main()
