"""Tests for Multi-Model Intelligence: UnifiedModelRegistry, CapabilityRegistry, ResourceScheduler & ModelRouter."""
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
sys.path.insert(0, str(ROOT / "tools" / "asset-tools"))

from ngs_graphics import GraphicsProviderRegistry  # noqa: E402
from ngs_server import create_server  # noqa: E402
from services.model_gateway_bridge import (  # noqa: E402
    CapabilityEvaluation,
    CapabilityRegistry,
    HardwareSnapshot,
    ModelEntry,
    ModelRouter,
    REQUIRED_CAPABILITIES,
    ResourceScheduler,
    UnifiedModelRegistry,
)


class TestMultiModelRouter(unittest.TestCase):
    def setUp(self) -> None:
        self.hw = HardwareSnapshot("NVIDIA GeForce GTX 1650", 4096, 3900, 16235, 8000, True)

    def test_from_config_honestly_flags_graphics_interfaces_unavailable(self) -> None:
        ureg = UnifiedModelRegistry.from_config(graphics_registry=GraphicsProviderRegistry())
        cap_reg = CapabilityRegistry(ureg)
        summary = cap_reg.summary()
        for cap in REQUIRED_CAPABILITIES:
            self.assertIn(cap, summary)
        router = ModelRouter(ureg)
        # Image, vision, animation have no live configured providers -> must fail loudly
        for cap in ("image", "vision", "animation"):
            decision = router.route(cap, allow_template_fallback=False, hardware=self.hw)
            self.assertFalse(decision.ok)
            self.assertIsNone(decision.selected_model_id)

    def test_multi_capability_routing_and_benchmark_selection(self) -> None:
        ureg = UnifiedModelRegistry()
        ureg.register(
            ModelEntry(
                model_id="local:fast-1.5b",
                provider_id="local_inference",
                version="q4_k_m",
                capabilities=["coding", "reasoning"],
                min_vram_mb=1200,
                min_ram_mb=2000,
                adapter_status="implemented_adapter",
                available=True,
                is_local=True,
            )
        )
        ureg.register(
            ModelEntry(
                model_id="local:balanced-3b",
                provider_id="local_inference",
                version="q4_k_m",
                capabilities=["coding", "reasoning"],
                min_vram_mb=2200,
                min_ram_mb=3500,
                adapter_status="implemented_adapter",
                available=True,
                is_local=True,
            )
        )
        ureg.record_evaluation(
            CapabilityEvaluation("local:fast-1.5b", "coding", 0.45, 0.6, 1200, 80.0, 1165, 2000, 0.95)
        )
        ureg.record_evaluation(
            CapabilityEvaluation("local:balanced-3b", "coding", 0.72, 0.8, 2400, 44.0, 2107, 3500, 0.95)
        )

        router = ModelRouter(ureg)
        d = router.route("coding", hardware=self.hw, min_quality_score=0.6)
        self.assertTrue(d.ok)
        self.assertEqual(d.selected_model_id, "local:balanced-3b")
        self.assertFalse(d.fallback_used)

    def test_resource_scheduler_sequential_unload_on_4gb_vram(self) -> None:
        sched = ResourceScheduler(max_vram_mb=3800, max_ram_mb=12000)
        m_img = ModelEntry("img:gen", "comfyui", "v1", ["image"], min_vram_mb=2400, min_ram_mb=4000, adapter_status="implemented_adapter", available=True)
        m_vis = ModelEntry("vis:qa", "vlm", "v1", ["vision"], min_vram_mb=2400, min_ram_mb=4000, adapter_status="implemented_adapter", available=True)
        m_anim = ModelEntry("anim:seq", "anim", "v1", ["animation"], min_vram_mb=2400, min_ram_mb=4000, adapter_status="implemented_adapter", available=True)

        ureg = UnifiedModelRegistry()
        for m in (m_img, m_vis, m_anim):
            ureg.register(m)
        router = ModelRouter(ureg, scheduler=sched)

        # Simulate: Image -> Vision -> Image (rev) -> Animation -> Vision QA sequentially on 4 GB VRAM
        d1 = router.route("image", hardware=self.hw)
        self.assertEqual(d1.selected_model_id, "img:gen")
        d2 = router.route("vision", hardware=self.hw)
        self.assertEqual(d2.selected_model_id, "vis:qa")
        self.assertIn("img:gen", d2.unloaded_models)
        d3 = router.route("image", hardware=self.hw)
        self.assertIn("vis:qa", d3.unloaded_models)
        d4 = router.route("animation", hardware=self.hw)
        self.assertIn("img:gen", d4.unloaded_models)
        d5 = router.route("vision", hardware=self.hw)
        self.assertIn("anim:seq", d5.unloaded_models)
        self.assertEqual(sched.state()["loaded_models"], ["vis:qa"])

    def test_never_silently_replaces_real_model_with_template_fallback(self) -> None:
        ureg = UnifiedModelRegistry()
        ureg.register(
            ModelEntry(
                model_id="template:det",
                provider_id="deterministic_local",
                version="v1",
                capabilities=["reasoning"],
                adapter_status="implemented_local_fallback",
                available=True,
                is_local=True,
                is_fallback_template=True,
            )
        )
        router = ModelRouter(ureg)
        denied = router.route("reasoning", allow_template_fallback=False, hardware=self.hw)
        self.assertFalse(denied.ok)
        self.assertEqual(denied.attempts[0]["reason"], "TEMPLATE_FALLBACK_DISALLOWED")

        allowed = router.route("reasoning", allow_template_fallback=True, hardware=self.hw)
        self.assertTrue(allowed.ok)
        self.assertTrue(allowed.fallback_used)

    def test_api_models_router_endpoint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tpath = Path(tmp)
            (tpath / "game-workspace" / "MONSTERBOUND").mkdir(parents=True)
            server = create_server(host="127.0.0.1", port=0, db_path=tpath / "r.sqlite3", repo_root=tpath)
            port = server.server_address[1]
            th = threading.Thread(target=server.serve_forever, daemon=True)
            th.start()
            try:
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/api/models/router", timeout=5)
                self.assertEqual(ctx.exception.code, 401)

                tok = server.ngs_state.auth_token  # type: ignore[attr-defined]
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/models/router",
                    headers={"Authorization": f"Bearer {tok}"},
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    payload = json.loads(resp.read().decode("utf-8"))
                    for cap in REQUIRED_CAPABILITIES:
                        self.assertIn(cap, payload["capabilities"])
            finally:
                server.shutdown()
                server.server_close()
                server.ngs_state.store.close()  # type: ignore[attr-defined]


if __name__ == "__main__":
    unittest.main()
