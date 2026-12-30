"""Integration tests for executable Graphics Studio Ops (real PNG outputs + MCP integration)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "asset-tools"))

from memory.ngs_memory import MemoryStore  # noqa: E402
from ngs_graphics import inspect_image  # noqa: E402
from ngs_graphics.studio_ops import (  # noqa: E402
    apply_cel_shading_and_outline,
    composite_sprite,
    decode_png_rgba,
    encode_png_rgba,
    generate_idle_animation,
    run_style_experiments,
)
from services.ngs_config import get_agents_catalog  # noqa: E402
from tools.mcp.ngs_mcp import MCPToolRegistry, ToolPermissionError  # noqa: E402


def _make_creature_sprite(path: Path, size: int = 32) -> None:
    """Create a real stylized creature silhouette PNG with shading gradient and alpha transparency."""
    rgba = bytearray(size * size * 4)
    cx, cy = size // 2, size // 2
    for y in range(size):
        for x in range(size):
            dx, dy = x - cx, y - cy
            if dx * dx + dy * dy <= (size // 3) ** 2:
                idx = (y * size + x) * 4
                rgba[idx] = min(255, 180 + (cx - x) * 5)
                rgba[idx + 1] = min(255, 120 + (cy - y) * 6)
                rgba[idx + 2] = 40
                rgba[idx + 3] = 255
    encode_png_rgba(path, size, size, rgba)


class TestGraphicsStudioOps(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.ws = self.tmp / "game-workspace" / "MONSTERBOUND"
        self.ws.mkdir(parents=True, exist_ok=True)
        self.store = MemoryStore(self.tmp / "gops.sqlite3")
        self.store.upsert_project("MONSTERBOUND", "MONSTERBOUND", "Action RPG", "godot")

    def tearDown(self) -> None:
        self.store.close()
        self._tmp.cleanup()

    def test_cel_shading_outline_compositing_and_experiment_selection(self) -> None:
        src = self.ws / "source_creature.png"
        _make_creature_sprite(src, 32)

        shaded = self.ws / "shaded.png"
        cel_res = apply_cel_shading_and_outline(src, shaded, levels=4, add_outline=True)
        self.assertTrue(cel_res["ok"])
        self.assertTrue(inspect_image(shaded)["has_alpha"])

        comp = self.ws / "comp.png"
        comp_res = composite_sprite(shaded, src, comp, offset_x=2, offset_y=1)
        self.assertTrue(comp_res["ok"])

        exp_dir = self.ws / "experiments"
        gen_dir = self.ws / "generated"
        report = run_style_experiments(src, exp_dir, gen_dir, "CREATURE-025_PIKACHU")
        self.assertTrue(report["ok"])
        self.assertEqual(len(report["experiments"]), 3)
        self.assertTrue(Path(report["promoted_to_generated"]).is_file())
        self.assertTrue(Path(report["report_path"]).is_file())

        # Verify generated candidate PNG decodes cleanly and preserves alpha
        w, h, _ = decode_png_rgba(report["promoted_to_generated"])
        self.assertEqual((w, h), (32, 32))

    def test_animation_spritesheet_and_mcp_execution(self) -> None:
        src = self.ws / "source.png"
        _make_creature_sprite(src, 24)

        catalog = get_agents_catalog()
        perms = {a["id"]: list(a.get("allowed_tools", [])) for a in catalog}
        reg = MCPToolRegistry(store=self.store, agent_permissions=perms, repo_root=self.tmp)

        exp_res = reg.invoke(
            "art_generation_agent",
            "graphics.run_experiment",
            {
                "source_path": "game-workspace/MONSTERBOUND/source.png",
                "experiments_dir": "game-workspace/MONSTERBOUND/experiments",
                "generated_dir": "game-workspace/MONSTERBOUND/generated",
                "asset_id": "CREATURE-025_PIKACHU",
            },
            project_id="MONSTERBOUND",
        )
        self.assertTrue(exp_res["ok"])

        anim_res = reg.invoke(
            "animation_agent",
            "graphics.generate_animation",
            {
                "base_sprite_path": "game-workspace/MONSTERBOUND/generated/CREATURE-025_PIKACHU_candidate.png",
                "output_dir": "game-workspace/MONSTERBOUND/generated/anim",
                "asset_id": "CREATURE-025_PIKACHU",
                "action_name": "idle",
                "frame_count": 4,
            },
            project_id="MONSTERBOUND",
        )
        self.assertTrue(anim_res["ok"])
        sheet_info = inspect_image(anim_res["spritesheet"])
        self.assertTrue(sheet_info["ok"])
        self.assertEqual((sheet_info["width"], sheet_info["height"]), (96, 24))
        self.assertTrue(sheet_info["has_alpha"])
        atlas = json.loads(Path(anim_res["atlas"]).read_text(encoding="utf-8"))
        self.assertEqual(atlas["frame_count"], 4)
        tres = Path(anim_res["godot_spriteframes"]).read_text(encoding="utf-8")
        self.assertIn('type="SpriteFrames" load_steps=5 format=3', tres)

        # Least privilege: art_qa_agent cannot execute graphics.generate_animation
        with self.assertRaises(ToolPermissionError):
            reg.invoke(
                "art_qa_agent",
                "graphics.generate_animation",
                {"base_sprite_path": "game-workspace/MONSTERBOUND/source.png", "output_dir": "game-workspace/MONSTERBOUND/generated", "asset_id": "X"},
                project_id="MONSTERBOUND",
            )


if __name__ == "__main__":
    unittest.main()
