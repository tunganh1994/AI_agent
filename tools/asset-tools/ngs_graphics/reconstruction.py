"""Additive Pokémon-to-MONSTERBOUND Style Reconstruction Pipeline (built on G0/G1).

Reuses existing ReferenceManager, inspect_image, GraphicsProviderRegistry, and
GraphicsAssetMetadata without rewriting G0/G1 modules. Never fakes generated images,
animations, or Godot execution when live providers or Godot CLI are unavailable.
"""
from __future__ import annotations

import shutil
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .asset_tools import inspect_image
from .providers import (
    AnimationGenerationRequest,
    GraphicsProviderRegistry,
    ImageEditRequest,
    VisionQARequest,
)
from .reference_manager import ReferenceManager
from .schemas import MONSTERBOUND_VISUAL_BASELINE, compute_sha256_file


@dataclass
class ReconstructionStageResult:
    stage: str
    status: str  # "OK" | "BLOCKED_NO_PROVIDER" | "FAILED" | "NEEDS_REVISION"
    detail: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class ReconstructionReport:
    source_pokemon_id: str
    target_asset_id: str
    source_ref_path: str
    style_profile: dict[str, Any]
    stages: list[dict[str, Any]] = field(default_factory=list)
    overall_status: str = "PENDING"  # "READY_FOR_HUMAN_APPROVAL" | "BLOCKED_NO_PROVIDER" | "FAILED"
    revisions_attempted: int = 0
    godot_cli_available: bool = False
    spriteframes_tres: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_style_profile_from_manifest(ref_manager: ReferenceManager) -> dict[str, Any]:
    """Extract real deterministic style metrics from registered approved/master MONSTERBOUND references."""
    approved_dims: list[str] = []
    palettes: list[str] = []
    ref_ids: list[str] = []

    for rec in ref_manager.references.values():
        if rec.category in ("character_master", "environment_master", "approved_asset", "style_guide"):
            ref_ids.append(rec.ref_id)
            meta = rec.metadata or {}
            if meta.get("width") and meta.get("height"):
                approved_dims.append(f"{meta['width']}x{meta['height']}")
            for color in meta.get("palette", [])[:4]:
                if color not in palettes:
                    palettes.append(color)

    return {
        "baseline": dict(MONSTERBOUND_VISUAL_BASELINE),
        "reference_ids": sorted(ref_ids),
        "reference_dimensions": sorted(set(approved_dims)),
        "sampled_palette_colors": palettes[:12],
        "reconstruction_rule": (
            "Preserve recognizable silhouette, anatomy, and markings of the source Pokémon "
            "while translating linework, cel shading, and lighting into approved MONSTERBOUND style."
        ),
    }


def generate_godot4_spriteframes_tres(
    action_name: str,
    frame_res_paths: list[str],
    fps: float = 8.0,
    loop: bool = True,
) -> str:
    """Generate a valid Godot 4 SpriteFrames (.tres) resource for a reconstructed sprite animation."""
    lines = [
        f'[gd_resource type="SpriteFrames" load_steps={len(frame_res_paths) + 1} format=3]',
        "",
    ]
    for idx, res_path in enumerate(frame_res_paths, start=1):
        lines.append(f'[ext_resource type="Texture2D" path="{res_path}" id="{idx}"]')
    lines.extend(
        [
            "",
            "[resource]",
            "animations = [{",
            '"frames": [',
        ]
    )
    for idx in range(1, len(frame_res_paths) + 1):
        comma = "," if idx < len(frame_res_paths) else ""
        lines.append(f'{{"duration": 1.0, "texture": ExtResource("{idx}")}}{comma}')
    lines.extend(
        [
            "],",
            f'"loop": {"true" if loop else "false"},',
            f'"name": &"{action_name}",',
            f'"speed": {fps:.1f}',
            "}]",
            "",
        ]
    )
    return "\n".join(lines)


class PokemonReconstructionPipeline:
    """Orchestrates existing-Pokémon -> MONSTERBOUND style reconstruction over G0/G1 primitives."""

    def __init__(
        self,
        ref_manager: ReferenceManager,
        providers: GraphicsProviderRegistry | None = None,
        max_revisions: int = 2,
    ) -> None:
        self.ref_manager = ref_manager
        self.providers = providers or GraphicsProviderRegistry()
        self.max_revisions = max_revisions

    def run(
        self,
        source_pokemon_id: str,
        target_asset_id: str,
        source_pokemon_image: str | Path,
        action_name: str = "idle",
        frame_count: int = 4,
    ) -> ReconstructionReport:
        src = Path(source_pokemon_image)
        style_profile = build_style_profile_from_manifest(self.ref_manager)
        report = ReconstructionReport(
            source_pokemon_id=source_pokemon_id,
            target_asset_id=target_asset_id,
            source_ref_path=str(src),
            style_profile=style_profile,
            godot_cli_available=bool(shutil.which("godot") or shutil.which("godot4")),
        )

        # 1. Mandatory MONSTERBOUND reference gate
        mand = self.ref_manager.validate_mandatory_references()
        if not mand["ok"]:
            report.stages.append(
                asdict(ReconstructionStageResult("style_reference_gate", "FAILED", "Mandatory MONSTERBOUND references invalid.", mand))
            )
            report.overall_status = "FAILED"
            return report
        report.stages.append(
            asdict(ReconstructionStageResult("style_reference_gate", "OK", f"Verified {mand['checked']} mandatory references.", mand))
        )

        # 2. Deterministic source Pokémon reference analysis
        src_info = inspect_image(src)
        if not src_info["ok"]:
            report.stages.append(
                asdict(ReconstructionStageResult("reference_analysis", "FAILED", src_info.get("error", "Invalid source image."), src_info))
            )
            report.overall_status = "FAILED"
            return report
        report.stages.append(
            asdict(
                ReconstructionStageResult(
                    "reference_analysis",
                    "OK",
                    f"Analyzed {src_info['format']} {src_info['width']}x{src_info['height']} (alpha={src_info['has_alpha']}).",
                    src_info,
                )
            )
        )

        # 3. Record source style provenance traceability
        trace_refs = [r.ref_id for r in self.ref_manager.references.values() if r.mandatory]
        if trace_refs:
            self.ref_manager.record_traceability(target_asset_id, trace_refs)

        # 4. Image Reconstruction (image-to-image / style transfer via replaceable ImageEditingProvider)
        edit_provider = next(iter(p for p in self.providers.image_edit.values() if p.is_available()), None)
        if edit_provider is None:
            report.stages.append(
                asdict(
                    ReconstructionStageResult(
                        "image_reconstruction",
                        "BLOCKED_NO_PROVIDER",
                        "No live ImageEditingProvider is configured (ComfyUI/IP-Adapter/ControlNet or cloud edit API required).",
                    )
                )
            )
            report.overall_status = "BLOCKED_NO_PROVIDER"
            return report

        qa_provider = next(iter(p for p in self.providers.vision_qa.values() if p.is_available()), None)
        reconstructed_path = ""
        revision_feedback = ""

        for rev in range(self.max_revisions + 1):
            report.revisions_attempted = rev
            instruction = (
                f"Reconstruct existing Pokémon '{source_pokemon_id}' into approved MONSTERBOUND style "
                f"(Cute Stylized Anime Fantasy, Cel Shading, HD-2D 2D sprite, transparent background). "
                f"Preserve recognizable silhouette, anatomy, and markings."
            )
            if revision_feedback:
                instruction += f" Revision fix: {revision_feedback}"

            edit_res = edit_provider.edit(
                ImageEditRequest(
                    asset_id=target_asset_id,
                    source_image_path=str(src),
                    instruction=instruction,
                    reference_images=style_profile["reference_ids"],
                )
            )
            if not edit_res.succeeded or not edit_res.output_path:
                report.stages.append(
                    asdict(ReconstructionStageResult("image_reconstruction", "FAILED", edit_res.error or "Reconstruction failed."))
                )
                report.overall_status = "FAILED"
                return report

            reconstructed_path = edit_res.output_path
            report.stages.append(
                asdict(
                    ReconstructionStageResult(
                        "image_reconstruction",
                        "OK",
                        f"Generated candidate via {edit_res.provider_id}/{edit_res.model_id} (rev {rev}).",
                        {"output_path": reconstructed_path, "revision": rev},
                    )
                )
            )

            # 5. Visual QA & automatic revision loop (only runs when a real VisionQAProvider is configured)
            if qa_provider is None:
                report.stages.append(
                    asdict(
                        ReconstructionStageResult(
                            "visual_qa",
                            "BLOCKED_NO_PROVIDER",
                            "No VisionQAProvider configured; cannot auto-approve style fidelity.",
                        )
                    )
                )
                report.overall_status = "BLOCKED_NO_PROVIDER"
                return report

            qa_res = qa_provider.inspect(
                VisionQARequest(
                    asset_id=target_asset_id,
                    image_path=reconstructed_path,
                    reference_images=style_profile["reference_ids"],
                    checklist=[
                        "Recognizable source Pokémon silhouette and markings",
                        "Cute Stylized Anime Fantasy cel shading",
                        "HD-2D readable 2D sprite with clean alpha transparency",
                        "No watermarks or extra limbs",
                    ],
                )
            )
            if qa_res.passed is True:
                report.stages.append(
                    asdict(ReconstructionStageResult("visual_qa", "OK", "Vision QA passed.", {"findings": qa_res.findings}))
                )
                break
            revision_feedback = "; ".join(qa_res.findings) or qa_res.error or "Style mismatch."
            report.stages.append(
                asdict(
                    ReconstructionStageResult(
                        "visual_qa",
                        "NEEDS_REVISION" if rev < self.max_revisions else "FAILED",
                        f"Revision {rev}: {revision_feedback}",
                        {"findings": qa_res.findings},
                    )
                )
            )
            if rev >= self.max_revisions:
                report.overall_status = "FAILED"
                return report

        # 6. Animation Generation
        anim_provider = next(iter(p for p in self.providers.animation.values() if p.is_available()), None)
        if anim_provider is None:
            report.stages.append(
                asdict(
                    ReconstructionStageResult(
                        "animation_generation",
                        "BLOCKED_NO_PROVIDER",
                        "No live AnimationGenerationProvider configured.",
                    )
                )
            )
            report.overall_status = "BLOCKED_NO_PROVIDER"
            return report

        anim_res = anim_provider.generate_animation(
            AnimationGenerationRequest(
                asset_id=target_asset_id,
                source_sprite_path=reconstructed_path,
                action_name=action_name,
                frame_count=frame_count,
            )
        )
        if not anim_res.succeeded:
            report.stages.append(
                asdict(ReconstructionStageResult("animation_generation", "FAILED", anim_res.error or "Animation failed."))
            )
            report.overall_status = "FAILED"
            return report

        frame_paths = list(anim_res.metadata.get("frame_res_paths") or [f"res://assets/{target_asset_id}_{action_name}_{i}.png" for i in range(frame_count)])
        report.spriteframes_tres = generate_godot4_spriteframes_tres(action_name, frame_paths, fps=8.0, loop=True)
        report.stages.append(
            asdict(
                ReconstructionStageResult(
                    "animation_generation",
                    "OK",
                    f"Generated {len(frame_paths)} '{action_name}' frames + Godot 4 SpriteFrames .tres.",
                    {"frames": frame_paths},
                )
            )
        )
        report.overall_status = "READY_FOR_HUMAN_APPROVAL"
        return report
