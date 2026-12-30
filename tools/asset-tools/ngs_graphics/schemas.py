"""Foundational Graphics Agent schemas, stable IDs, and asset metadata validation.

Preserves MONSTERBOUND's established visual direction without inventing new art rules
or modifying external registries.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class PipelineStage(str, Enum):
    SPECIFICATION = "SPECIFICATION"
    CONCEPT = "CONCEPT"
    CHARACTER_SHEET = "CHARACTER_SHEET"
    SPRITE = "SPRITE"
    ANIMATION = "ANIMATION"
    QA = "QA"
    GODOT_INTEGRATION = "GODOT_INTEGRATION"
    HUMAN_APPROVAL = "HUMAN_APPROVAL"


class AssetCategory(str, Enum):
    CHARACTER = "CHARACTER"
    CREATURE = "CREATURE"
    ENVIRONMENT = "ENVIRONMENT"
    PROP = "PROP"
    UI = "UI"
    VFX = "VFX"


class QAStatus(str, Enum):
    PENDING = "PENDING"
    PASS = "PASS"
    FAIL = "FAIL"
    NEEDS_REVISION = "NEEDS_REVISION"


class ApprovalStatus(str, Enum):
    CONCEPT = "CONCEPT"
    IN_PROGRESS = "IN_PROGRESS"
    REVIEW = "REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    DEPRECATED = "DEPRECATED"


STABLE_ID_PATTERN = re.compile(
    r"^((CHR|CRT|ENV|PRP|UI|VFX)-[A-Z0-9]{2,16}-\d{3}|(CHAR|CREATURE|ENV|PROP|UI|VFX)-\d{3}_[A-Z0-9_]+)$"
)

MONSTERBOUND_VISUAL_BASELINE: dict[str, Any] = {
    "style": "Cute Stylized Anime Fantasy",
    "rendering": "Cel Shading",
    "presentation": "HD-2D",
    "characters_and_creatures": "2D characters and creatures",
    "environments": "Stylized 3D environments",
    "consistency_rule": "Consistent art direction anchored to external master references",
    "external_references_status": "verified_local_manifest_imported",
}


def validate_stable_id(asset_id: str) -> bool:
    """Validate canonical ID format: <PREFIX>-<SLUG>-<NNN>, e.g. CRT-EMBERFOX-001."""
    return bool(STABLE_ID_PATTERN.match(asset_id))


def compute_sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass
class AssetProvenance:
    created_by_agent: str
    provider_id: str
    model_id: str
    execution_mode: str  # "local_provider" | "cloud_provider" | "human_authored" | "unconfigured"
    prompt_hash: str = ""
    source_asset_ids: list[str] = field(default_factory=list)
    notes: str = ""


@dataclass
class GraphicsAssetMetadata:
    asset_id: str
    entity_id: str
    project_id: str
    name: str
    category: AssetCategory
    stage: PipelineStage
    version: int
    file_path: str
    file_format: str
    dimensions: str
    sha256: str
    provenance: AssetProvenance
    reference_images: list[str] = field(default_factory=list)
    qa_status: QAStatus = QAStatus.PENDING
    approval_status: ApprovalStatus = ApprovalStatus.CONCEPT
    style_anchors: list[str] = field(
        default_factory=lambda: [
            "Cute Stylized Anime Fantasy",
            "Cel Shading",
            "HD-2D",
            "2D characters and creatures",
            "Stylized 3D environments",
        ]
    )
    rejection_reason: str = ""

    def validate(self) -> list[str]:
        """Return a list of schema/governance violations (empty list means valid)."""
        errors: list[str] = []
        if not validate_stable_id(self.asset_id):
            errors.append(f"Invalid asset_id '{self.asset_id}': expected <PREFIX>-<SLUG>-<NNN>.")
        if not validate_stable_id(self.entity_id):
            errors.append(f"Invalid entity_id '{self.entity_id}': expected <PREFIX>-<SLUG>-<NNN>.")
        if self.version < 1:
            errors.append("version must be >= 1.")
        if not self.file_path.strip():
            errors.append("file_path must be non-empty.")
        if self.approval_status == ApprovalStatus.APPROVED and self.qa_status != QAStatus.PASS:
            errors.append("APPROVED assets must have qa_status == PASS.")
        if self.approval_status == ApprovalStatus.REJECTED and not self.rejection_reason.strip():
            errors.append("REJECTED assets must record a non-empty rejection_reason.")
        if self.sha256 and len(self.sha256) != 64:
            errors.append("sha256 must be a 64-character hex digest when provided.")
        return errors

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["category"] = self.category.value
        data["stage"] = self.stage.value
        data["qa_status"] = self.qa_status.value
        data["approval_status"] = self.approval_status.value
        return data


def can_mutate_asset(current_status: ApprovalStatus, has_human_approval: bool = False) -> bool:
    """Enforce immutability of APPROVED assets."""
    if current_status == ApprovalStatus.APPROVED and not has_human_approval:
        return False
    return True
