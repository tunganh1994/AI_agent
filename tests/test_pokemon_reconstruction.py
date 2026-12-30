"""Tests for PokemonReconstructionPipeline (built additively on G0/G1)."""
from __future__ import annotations

import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools" / "asset-tools"))

from ngs_graphics import (  # noqa: E402
    AnimationGenerationProvider,
    AnimationGenerationRequest,
    GraphicsProviderRegistry,
    ImageEditingProvider,
    ImageEditRequest,
    ProviderResult,
    ReferenceManager,
    VisionQAProvider,
    VisionQARequest,
    VisionQAResult,
)
from ngs_graphics.reconstruction import (  # noqa: E402
    PokemonReconstructionPipeline,
    generate_godot4_spriteframes_tres,
)


def _make_png(width: int, height: int) -> bytes:
    def chunk(ctype: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    raw = b"".join(b"\x00" + b"\xff\x80\x20\xff" * width for _ in range(height))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


class _MockEditProvider(ImageEditingProvider):
    provider_id = "mock_comfyui"

    def __init__(self, out_path: Path) -> None:
        self.out_path = out_path
        self.calls = 0

    def is_available(self) -> bool:
        return True

    def edit(self, request: ImageEditRequest) -> ProviderResult:
        self.calls += 1
        self.out_path.write_bytes(_make_png(16, 16))
        return ProviderResult(True, True, self.provider_id, "ipadapter-cel-v1", str(self.out_path))


class _MockVisionQA(VisionQAProvider):
    provider_id = "mock_vlm_qa"

    def __init__(self) -> None:
        self.calls = 0

    def is_available(self) -> bool:
        return True

    def inspect(self, request: VisionQARequest) -> VisionQAResult:
        self.calls += 1
        if self.calls == 1:
            return VisionQAResult(True, self.provider_id, "vlm-test", False, ["Fix cel-shading edge contrast"])
        return VisionQAResult(True, self.provider_id, "vlm-test", True, ["Matches MONSTERBOUND style"])


class _MockAnimProvider(AnimationGenerationProvider):
    provider_id = "mock_anim"

    def is_available(self) -> bool:
        return True

    def generate_animation(self, request: AnimationGenerationRequest) -> ProviderResult:
        return ProviderResult(
            True,
            True,
            self.provider_id,
            "anim-test",
            metadata={"frame_res_paths": [f"res://assets/{request.asset_id}_{request.action_name}_{i}.png" for i in range(request.frame_count)]},
        )


class TestPokemonReconstruction(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.style_md = self.tmp / "style.md"
        self.style_md.write_text("# MONSTERBOUND Style Guide\n", encoding="utf-8")
        self.pokemon_src = self.tmp / "pikachu_ref.png"
        self.pokemon_src.write_bytes(_make_png(32, 32))
        self.rm = ReferenceManager(self.tmp / "manifest.json")
        self.rm.register_reference("REF-STYLE-001", "ENV-MASTER-001", "style_guide", self.style_md, mandatory=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_blocks_honestly_without_live_provider(self) -> None:
        pipe = PokemonReconstructionPipeline(self.rm, GraphicsProviderRegistry())
        rep = pipe.run("PIKACHU", "CREATURE-025_PIKACHU", self.pokemon_src)
        self.assertEqual(rep.overall_status, "BLOCKED_NO_PROVIDER")
        self.assertEqual(rep.stages[-1]["stage"], "image_reconstruction")
        self.assertEqual(rep.stages[-1]["status"], "BLOCKED_NO_PROVIDER")

    def test_full_pipeline_with_auto_revision_and_godot_tres(self) -> None:
        reg = GraphicsProviderRegistry()
        editor = _MockEditProvider(self.tmp / "reconstructed.png")
        qa = _MockVisionQA()
        anim = _MockAnimProvider()
        reg.register_image_edit(editor)
        reg.register_vision_qa(qa)
        reg.register_animation(anim)

        pipe = PokemonReconstructionPipeline(self.rm, reg, max_revisions=2)
        rep = pipe.run("PIKACHU", "CREATURE-025_PIKACHU", self.pokemon_src, action_name="idle", frame_count=4)
        self.assertEqual(rep.overall_status, "READY_FOR_HUMAN_APPROVAL")
        self.assertEqual(rep.revisions_attempted, 1)
        self.assertEqual(editor.calls, 2)
        self.assertEqual(qa.calls, 2)
        self.assertIn('[gd_resource type="SpriteFrames" load_steps=5 format=3]', rep.spriteframes_tres)
        self.assertIn('"name": &"idle"', rep.spriteframes_tres)
        self.assertEqual(len(self.rm.get_traceability("CREATURE-025_PIKACHU")), 1)

    def test_godot4_spriteframes_generator(self) -> None:
        tres = generate_godot4_spriteframes_tres("walk", ["res://a.png", "res://b.png"], fps=10.0, loop=True)
        self.assertIn('load_steps=3 format=3', tres)
        self.assertIn('"speed": 10.0', tres)


if __name__ == "__main__":
    unittest.main()
