"""Automated tests for Graphics Agent Phase G1 (Deterministic Tools, References & Agent Integration)."""
from __future__ import annotations

import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "asset-tools"))

from memory.ngs_memory import MemoryStore  # noqa: E402
from ngs_graphics import (  # noqa: E402
    ApprovalStatus,
    AssetCategory,
    AssetProvenance,
    GraphicsAssetMetadata,
    PipelineStage,
    QAStatus,
    ReferenceManager,
    detect_duplicates,
    inspect_image,
    validate_asset_directory,
    validate_asset_naming,
    validate_metadata_object,
    validate_stable_id,
)
from services.ngs_config import get_agents_catalog  # noqa: E402
from tools.mcp.ngs_mcp import MCPToolRegistry, ToolPermissionError  # noqa: E402


def _make_png(width: int, height: int, rgba: bool = True) -> bytes:
    """Build a valid minimal PNG file in memory using stdlib struct + zlib."""
    def chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    color_type = 6 if rgba else 2
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    bpp = 4 if rgba else 3
    pixel = b"\xff\x80\x20\xff" if rgba else b"\xff\x80\x20"
    raw = b"".join(b"\x00" + pixel * width for _ in range(height))
    idat = zlib.compress(raw)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def _png_from_raw(width: int, height: int, raw: bytes, parts: int = 1) -> bytes:
    """8-bit RGB PNG from already filtered scanlines, with the pixel data split over several IDAT chunks."""
    def chunk(ctype: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data))

    z = zlib.compress(raw)
    size = max(1, -(-len(z) // parts))
    idat = b"".join(chunk(b"IDAT", z[i : i + size]) for i in range(0, len(z), size))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + idat + chunk(b"IEND", b"")


def _make_jpeg(width: int, height: int) -> bytes:
    """Build a minimal valid JPEG header with SOF0 dimensions."""
    sof0_payload = struct.pack(">BHHB", 8, height, width, 3) + b"\x01\x11\x00\x02\x11\x00\x03\x11\x00"
    sof0 = b"\xff\xc0" + struct.pack(">H", len(sof0_payload) + 2) + sof0_payload
    return b"\xff\xd8" + sof0 + b"\xff\xda\x00\x08\x03\x01\x00\x02\x00\x03\x00\x00\xff\xd9"


def _make_webp_vp8l(width: int, height: int, alpha: bool = True) -> bytes:
    """Build a minimal valid WebP VP8L header with dimensions and alpha flag."""
    bits = ((width - 1) & 0x3FFF) | (((height - 1) & 0x3FFF) << 14) | ((1 if alpha else 0) << 28)
    payload = b"\x2f" + bits.to_bytes(4, "little") + b"\x00" * 8
    vp8l = b"VP8L" + struct.pack("<I", len(payload)) + payload
    return b"RIFF" + struct.pack("<I", 4 + len(vp8l)) + b"WEBP" + vp8l


class TestGraphicsG1(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        (self.tmp / "game-workspace" / "MONSTERBOUND").mkdir(parents=True, exist_ok=True)
        self.store = MemoryStore(self.tmp / "ngs_g1.sqlite3")
        self.store.upsert_project("MONSTERBOUND", "MONSTERBOUND", "Action RPG", "godot")

    def tearDown(self) -> None:
        self.store.close()
        self._tmp.cleanup()

    def test_png_jpeg_webp_inspection_and_alpha(self) -> None:
        png_path = self.tmp / "sprite.png"
        png_path.write_bytes(_make_png(16, 8, rgba=True))
        res_png = inspect_image(png_path)
        self.assertTrue(res_png["ok"])
        self.assertEqual(res_png["format"], "PNG")
        self.assertEqual((res_png["width"], res_png["height"]), (16, 8))
        self.assertEqual(res_png["aspect_ratio"], "2:1")
        self.assertTrue(res_png["has_alpha"])
        self.assertEqual(len(res_png["sha256"]), 64)
        self.assertTrue(len(res_png["palette"]) >= 1)

        jpg_path = self.tmp / "ref.jpg"
        jpg_path.write_bytes(_make_jpeg(32, 16))
        res_jpg = inspect_image(jpg_path)
        self.assertTrue(res_jpg["ok"])
        self.assertEqual(res_jpg["format"], "JPEG")
        self.assertEqual((res_jpg["width"], res_jpg["height"]), (32, 16))
        self.assertFalse(res_jpg["has_alpha"])

        webp_path = self.tmp / "card.webp"
        webp_path.write_bytes(_make_webp_vp8l(24, 24, alpha=True))
        res_webp = inspect_image(webp_path)
        self.assertTrue(res_webp["ok"])
        self.assertEqual(res_webp["format"], "WEBP")
        self.assertEqual((res_webp["width"], res_webp["height"]), (24, 24))
        self.assertTrue(res_webp["has_alpha"])

    def test_missing_empty_and_corrupted_images(self) -> None:
        self.assertEqual(inspect_image(self.tmp / "nope.png")["error_code"], "FILE_NOT_FOUND")
        empty = self.tmp / "empty.png"
        empty.write_bytes(b"")
        self.assertEqual(inspect_image(empty)["error_code"], "EMPTY_FILE")
        corrupt = self.tmp / "corrupt.png"
        corrupt.write_bytes(b"\x89PNG\r\n\x1a\nBAD")
        self.assertFalse(inspect_image(corrupt)["ok"])

    def test_png_palette_is_real_colour_for_every_filter(self) -> None:
        width, height, colour = 40, 40, (0xC8, 0x28, 0x50)
        row = bytes(colour) * width

        def encode(kind: int) -> bytes:
            out, prev = b"", bytes(len(row))
            for _ in range(height):
                line = bytearray()
                for i, value in enumerate(row):
                    left, corner = (row[i - 3], prev[i - 3]) if i >= 3 else (0, 0)
                    up = prev[i]
                    p = left + up - corner
                    paeth = min((left, up, corner), key=lambda n: abs(p - n))
                    line.append((value - (0, left, up, (left + up) // 2, paeth)[kind]) & 0xFF)
                out += bytes([kind]) + bytes(line)
                prev = row
            return out

        for kind in range(5):
            for parts in (1, 9):
                with self.subTest(filter=kind, idat_chunks=parts):
                    path = self.tmp / "p.png"
                    path.write_bytes(_png_from_raw(width, height, encode(kind), parts))
                    self.assertEqual(inspect_image(path)["palette"], ["#c02050"])

    def test_png_with_damaged_pixels_is_rejected(self) -> None:
        good = _make_png(16, 16)
        path = self.tmp / "p.png"
        flipped = bytearray(good)
        flipped[good.index(b"IDAT") + 10] ^= 0xFF
        rows = b"\x00" + bytes(48)
        cases = {
            "CORRUPTED_PNG_CRC": bytes(flipped),
            "CORRUPTED_PNG_DATA": _png_from_raw(16, 16, rows * 9),
            "PNG_TOO_LARGE": _png_from_raw(60000, 60000, b""),
        }
        for code, data in cases.items():
            with self.subTest(code):
                path.write_bytes(data)
                self.assertEqual(inspect_image(path)["error_code"], code)
        path.write_bytes(_png_from_raw(16, 16, rows * 17))
        self.assertFalse(inspect_image(path)["ok"])

    def test_duplicate_detection_naming_and_directory_structure(self) -> None:
        a = self.tmp / "CHAR-001_ARIS_front_v01.png"
        b = self.tmp / "CHAR-001_ARIS_copy_v01.png"
        c = self.tmp / "CRT-EMBERFOX-001.png"
        data = _make_png(8, 8, rgba=True)
        a.write_bytes(data)
        b.write_bytes(data)
        c.write_bytes(_make_png(8, 8, rgba=False))

        dup = detect_duplicates([a, b, c])
        self.assertTrue(dup["ok"])
        self.assertEqual(dup["duplicate_count"], 1)
        self.assertTrue(validate_asset_naming(a.name)["ok"])
        self.assertTrue(validate_asset_naming(c.name)["ok"])
        self.assertFalse(validate_asset_naming("random file.png")["ok"])
        self.assertTrue(validate_stable_id("CHAR-001_ARIS"))
        self.assertTrue(validate_stable_id("CREATURE-001_EMBERCUB"))

        char_dir = self.tmp / "CHAR-001_ARIS"
        for sub in ("approved", "concept", "review", "rejected"):
            (char_dir / sub).mkdir(parents=True)
        self.assertTrue(validate_asset_directory(char_dir)["ok"])

    def test_metadata_validation_errors(self) -> None:
        meta = GraphicsAssetMetadata(
            asset_id="bad",
            entity_id="bad",
            project_id="MONSTERBOUND",
            name="Bad",
            category=AssetCategory.CREATURE,
            stage=PipelineStage.CONCEPT,
            version=0,
            file_path="",
            file_format="png",
            dimensions="0x0",
            sha256="short",
            provenance=AssetProvenance("art_generation_agent", "none", "none", "unconfigured"),
            approval_status=ApprovalStatus.APPROVED,
            qa_status=QAStatus.PENDING,
        )
        res = validate_metadata_object(meta)
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_code"], "INVALID_METADATA")
        self.assertGreaterEqual(len(res["violations"]), 4)

    def test_reference_manager_integrity_and_traceability(self) -> None:
        ref_file = self.tmp / "style.md"
        ref_file.write_text("# Style Guide v1\n", encoding="utf-8")
        manifest = self.tmp / "game-workspace" / "MONSTERBOUND" / "references_manifest.json"
        rm = ReferenceManager(manifest)

        # No mandatory references fails gate
        self.assertFalse(rm.validate_mandatory_references()["ok"])

        rec = rm.register_reference("REF-SG-001", "ENV-MASTER-001", "style_guide", ref_file, mandatory=True)
        self.assertEqual(rec.version, 1)
        self.assertTrue(rm.validate_mandatory_references()["ok"])

        # Traceability
        self.assertTrue(rm.record_traceability("CRT-EMBERFOX-001", ["REF-SG-001"])["ok"])
        self.assertEqual(len(rm.get_traceability("CRT-EMBERFOX-001")), 1)

        # Modify file -> hash mismatch detected
        ref_file.write_text("# Style Guide TAMPERED\n", encoding="utf-8")
        check = rm.validate_mandatory_references()
        self.assertFalse(check["ok"])
        self.assertEqual(check["failures"][0]["error_code"], "REF_HASH_MISMATCH")

        # Delete file -> missing detected
        ref_file.unlink()
        self.assertEqual(rm.verify_reference("REF-SG-001")["error_code"], "REF_MISSING")

    def test_graphics_agents_and_mcp_tools_integration(self) -> None:
        catalog = get_agents_catalog()
        by_id = {a["id"]: a for a in catalog}
        for role in ("design_agent", "art_generation_agent", "animation_agent", "art_qa_agent", "asset_integration_agent"):
            self.assertIn(role, by_id)
            self.assertFalse(by_id[role]["can_approve_own_work"])

        perms = {a["id"]: list(a.get("allowed_tools", [])) for a in catalog}
        reg = MCPToolRegistry(store=self.store, agent_permissions=perms, repo_root=self.tmp)

        img_path = self.tmp / "game-workspace" / "MONSTERBOUND" / "CHAR-001_ARIS_front_v01.png"
        img_path.write_bytes(_make_png(12, 12, rgba=True))

        # art_qa_agent can run asset.validate_image & asset.validate_naming
        out = reg.invoke(
            "art_qa_agent",
            "asset.validate_image",
            {"path": "game-workspace/MONSTERBOUND/CHAR-001_ARIS_front_v01.png"},
            project_id="MONSTERBOUND",
        )
        self.assertTrue(out["ok"])
        self.assertTrue(out["has_alpha"])

        # design_agent cannot call image.generate (least privilege)
        with self.assertRaises(ToolPermissionError):
            reg.invoke("design_agent", "image.generate", {"prompt": "x", "asset_id": "CRT-001"}, project_id="MONSTERBOUND")

        # art_qa_agent can validate canonical asset directories; design_agent cannot
        asset_root = self.tmp / "game-workspace" / "MONSTERBOUND" / "CHAR-001_ARIS"
        for sub in ("approved", "concept", "review", "rejected"):
            (asset_root / sub).mkdir(parents=True)
        dir_res = reg.invoke(
            "art_qa_agent",
            "asset.validate_directory",
            {"path": "game-workspace/MONSTERBOUND/CHAR-001_ARIS"},
            project_id="MONSTERBOUND",
        )
        self.assertTrue(dir_res["ok"])
        with self.assertRaises(ToolPermissionError):
            reg.invoke(
                "design_agent",
                "asset.validate_directory",
                {"path": "game-workspace/MONSTERBOUND/CHAR-001_ARIS"},
                project_id="MONSTERBOUND",
            )

        inv = self.store.list_tool_invocations(project_id="MONSTERBOUND")
        statuses = {i["status"] for i in inv}
        self.assertIn("OK", statuses)
        self.assertIn("DENIED", statuses)

    def test_verify_all_references_reports_missing_and_mismatch(self) -> None:
        ok_file = self.tmp / "ok.md"
        ok_file.write_text("# OK\n", encoding="utf-8")
        tampered = self.tmp / "tampered.md"
        tampered.write_text("# Original\n", encoding="utf-8")
        gone = self.tmp / "gone.md"
        gone.write_text("# Gone\n", encoding="utf-8")

        rm = ReferenceManager(self.tmp / "game-workspace" / "MONSTERBOUND" / "all_refs.json")
        rm.register_reference("REF-OK-1", "ENV-MASTER-001", "style_guide", ok_file, mandatory=True)
        rm.register_reference("REF-BAD-1", "CHAR-001_ARIS", "visual_reference", tampered, mandatory=False)
        rm.register_reference("REF-MISS-1", "CREATURE-001_EMBERCUB", "visual_reference", gone, mandatory=False)

        tampered.write_text("# Changed\n", encoding="utf-8")
        gone.unlink()

        summary = rm.verify_all_references()
        self.assertFalse(summary["ok"])
        self.assertEqual(summary["error_code"], "REFERENCE_INTEGRITY_FAILED")
        self.assertEqual(summary["checked"], 3)
        self.assertEqual(summary["verified"], 1)
        self.assertEqual(summary["missing"], 1)
        self.assertEqual(summary["hash_mismatch"], 1)


if __name__ == "__main__":
    unittest.main()
