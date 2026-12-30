"""Unit tests for Graphics Agent Phase G0 foundation schemas and provider interfaces."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSET_TOOLS_DIR = ROOT / "tools" / "asset-tools"
if str(ASSET_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(ASSET_TOOLS_DIR))

from ngs_graphics import (  # noqa: E402
    AnimationGenerationRequest,
    ApprovalStatus,
    AssetCategory,
    AssetProvenance,
    GraphicsAssetMetadata,
    GraphicsProviderRegistry,
    ImageEditRequest,
    ImageGenerationRequest,
    MONSTERBOUND_VISUAL_BASELINE,
    PipelineStage,
    QAStatus,
    VisionQARequest,
    can_mutate_asset,
    compute_sha256_bytes,
    validate_stable_id,
)


class TestGraphicsFoundation(unittest.TestCase):
    def test_stable_id_validation(self) -> None:
        self.assertTrue(validate_stable_id("CRT-EMBERFOX-001"))
        self.assertTrue(validate_stable_id("CHR-HERO-001"))
        self.assertTrue(validate_stable_id("ENV-FOREST-012"))
        self.assertFalse(validate_stable_id("emberfox_1"))
        self.assertFalse(validate_stable_id("CRT-1"))
        self.assertFalse(validate_stable_id("BAD-HERO-001"))

    def test_visual_baseline_preserves_monsterbound_style(self) -> None:
        self.assertEqual(MONSTERBOUND_VISUAL_BASELINE["style"], "Cute Stylized Anime Fantasy")
        self.assertEqual(MONSTERBOUND_VISUAL_BASELINE["rendering"], "Cel Shading")
        self.assertEqual(MONSTERBOUND_VISUAL_BASELINE["presentation"], "HD-2D")
        self.assertEqual(MONSTERBOUND_VISUAL_BASELINE["characters_and_creatures"], "2D characters and creatures")
        self.assertEqual(MONSTERBOUND_VISUAL_BASELINE["environments"], "Stylized 3D environments")
        self.assertEqual(MONSTERBOUND_VISUAL_BASELINE["external_references_status"], "verified_local_manifest_imported")

    def test_metadata_validation_and_immutability(self) -> None:
        digest = compute_sha256_bytes(b"sample sprite bytes")
        prov = AssetProvenance(
            created_by_agent="art_generation",
            provider_id="unconfigured_image_gen",
            model_id="none",
            execution_mode="unconfigured",
        )
        asset = GraphicsAssetMetadata(
            asset_id="CRT-EMBERFOX-001",
            entity_id="CRT-EMBERFOX-001",
            project_id="MONSTERBOUND",
            name="Emberfox Idle Concept",
            category=AssetCategory.CREATURE,
            stage=PipelineStage.CONCEPT,
            version=1,
            file_path="game-workspace/MONSTERBOUND/assets/CRT-EMBERFOX-001_v1.png",
            file_format="png",
            dimensions="1024x1024",
            sha256=digest,
            provenance=prov,
        )
        self.assertEqual(asset.validate(), [])

        # APPROVED requires QA PASS
        asset.approval_status = ApprovalStatus.APPROVED
        asset.qa_status = QAStatus.PENDING
        self.assertTrue(any("qa_status == PASS" in e for e in asset.validate()))
        self.assertFalse(can_mutate_asset(ApprovalStatus.APPROVED, has_human_approval=False))
        self.assertTrue(can_mutate_asset(ApprovalStatus.APPROVED, has_human_approval=True))

        # REJECTED requires rejection_reason
        asset.approval_status = ApprovalStatus.REJECTED
        asset.rejection_reason = ""
        self.assertTrue(any("rejection_reason" in e for e in asset.validate()))

    def test_unconfigured_providers_never_fake_success_or_qa_pass(self) -> None:
        reg = GraphicsProviderRegistry()
        summary = reg.summary()
        for cap_list in summary.values():
            self.assertTrue(all(not item["available"] for item in cap_list))

        gen = reg.image_gen["unconfigured_image_gen"].generate(
            ImageGenerationRequest(asset_id="CRT-EMBERFOX-001", prompt="cute cel-shaded fox")
        )
        self.assertFalse(gen.available)
        self.assertFalse(gen.succeeded)

        edit = reg.image_edit["unconfigured_image_edit"].edit(
            ImageEditRequest(asset_id="CRT-EMBERFOX-001", source_image_path="a.png", instruction="fix tail")
        )
        self.assertFalse(edit.available)
        self.assertFalse(edit.succeeded)

        anim = reg.animation["unconfigured_animation"].generate_animation(
            AnimationGenerationRequest(asset_id="CRT-EMBERFOX-001", source_sprite_path="a.png", action_name="idle")
        )
        self.assertFalse(anim.available)
        self.assertFalse(anim.succeeded)

        qa = reg.vision_qa["unconfigured_vision_qa"].inspect(
            VisionQARequest(asset_id="CRT-EMBERFOX-001", image_path="a.png")
        )
        self.assertFalse(qa.available)
        self.assertIsNone(qa.passed)


if __name__ == "__main__":
    unittest.main()
