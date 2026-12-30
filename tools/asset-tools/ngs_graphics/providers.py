"""Replaceable provider interfaces for Graphics Agent capabilities.

Phase G0 defines clean abstract contracts and explicit UNAVAILABLE stubs.
No provider is hardcoded, no model weights are downloaded, and no stub ever
claims to have generated an image, animation, or vision QA verdict.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ProviderResult:
    available: bool
    succeeded: bool
    provider_id: str
    model_id: str
    output_path: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    error: str = ""


@dataclass
class ImageGenerationRequest:
    asset_id: str
    prompt: str
    negative_prompt: str = ""
    reference_images: list[str] = field(default_factory=list)
    width: int = 1024
    height: int = 1024
    style_anchors: list[str] = field(default_factory=list)


@dataclass
class ImageEditRequest:
    asset_id: str
    source_image_path: str
    instruction: str
    mask_path: str = ""
    reference_images: list[str] = field(default_factory=list)


@dataclass
class AnimationGenerationRequest:
    asset_id: str
    source_sprite_path: str
    action_name: str  # e.g., "idle", "walk", "attack"
    frame_count: int = 4
    fps: int = 8


@dataclass
class VisionQARequest:
    asset_id: str
    image_path: str
    reference_images: list[str] = field(default_factory=list)
    checklist: list[str] = field(default_factory=list)


@dataclass
class VisionQAResult:
    available: bool
    provider_id: str
    model_id: str
    passed: bool | None  # None when provider is unavailable (never fake PASS/FAIL)
    findings: list[str] = field(default_factory=list)
    error: str = ""


class ImageGenerationProvider(ABC):
    provider_id: str = "abstract"
    capability: str = "image_generation"

    @abstractmethod
    def is_available(self) -> bool: ...

    @abstractmethod
    def generate(self, request: ImageGenerationRequest) -> ProviderResult: ...


class ImageEditingProvider(ABC):
    provider_id: str = "abstract"
    capability: str = "image_editing"

    @abstractmethod
    def is_available(self) -> bool: ...

    @abstractmethod
    def edit(self, request: ImageEditRequest) -> ProviderResult: ...


class AnimationGenerationProvider(ABC):
    provider_id: str = "abstract"
    capability: str = "animation_generation"

    @abstractmethod
    def is_available(self) -> bool: ...

    @abstractmethod
    def generate_animation(self, request: AnimationGenerationRequest) -> ProviderResult: ...


class VisionQAProvider(ABC):
    provider_id: str = "abstract"
    capability: str = "vision_qa"

    @abstractmethod
    def is_available(self) -> bool: ...

    @abstractmethod
    def inspect(self, request: VisionQARequest) -> VisionQAResult: ...


class UnconfiguredImageGenerationProvider(ImageGenerationProvider):
    provider_id = "unconfigured_image_gen"

    def is_available(self) -> bool:
        return False

    def generate(self, request: ImageGenerationRequest) -> ProviderResult:
        return ProviderResult(
            available=False,
            succeeded=False,
            provider_id=self.provider_id,
            model_id="none",
            error=f"Image generation provider is not configured for asset '{request.asset_id}'.",
        )


class UnconfiguredImageEditingProvider(ImageEditingProvider):
    provider_id = "unconfigured_image_edit"

    def is_available(self) -> bool:
        return False

    def edit(self, request: ImageEditRequest) -> ProviderResult:
        return ProviderResult(
            available=False,
            succeeded=False,
            provider_id=self.provider_id,
            model_id="none",
            error=f"Image editing provider is not configured for asset '{request.asset_id}'.",
        )


class UnconfiguredAnimationProvider(AnimationGenerationProvider):
    provider_id = "unconfigured_animation"

    def is_available(self) -> bool:
        return False

    def generate_animation(self, request: AnimationGenerationRequest) -> ProviderResult:
        return ProviderResult(
            available=False,
            succeeded=False,
            provider_id=self.provider_id,
            model_id="none",
            error=f"Animation provider is not configured for asset '{request.asset_id}' ({request.action_name}).",
        )


class UnconfiguredVisionQAProvider(VisionQAProvider):
    provider_id = "unconfigured_vision_qa"

    def is_available(self) -> bool:
        return False

    def inspect(self, request: VisionQARequest) -> VisionQAResult:
        return VisionQAResult(
            available=False,
            provider_id=self.provider_id,
            model_id="none",
            passed=None,
            findings=[],
            error=f"Vision QA provider is not configured for asset '{request.asset_id}'.",
        )


class GraphicsProviderRegistry:
    """Replaceable registry decoupling Graphics Agents from specific local/cloud vendors."""

    def __init__(self) -> None:
        self.image_gen: dict[str, ImageGenerationProvider] = {}
        self.image_edit: dict[str, ImageEditingProvider] = {}
        self.animation: dict[str, AnimationGenerationProvider] = {}
        self.vision_qa: dict[str, VisionQAProvider] = {}
        # Register honest unconfigured defaults
        self.register_image_gen(UnconfiguredImageGenerationProvider())
        self.register_image_edit(UnconfiguredImageEditingProvider())
        self.register_animation(UnconfiguredAnimationProvider())
        self.register_vision_qa(UnconfiguredVisionQAProvider())

    def register_image_gen(self, provider: ImageGenerationProvider) -> None:
        self.image_gen[provider.provider_id] = provider

    def register_image_edit(self, provider: ImageEditingProvider) -> None:
        self.image_edit[provider.provider_id] = provider

    def register_animation(self, provider: AnimationGenerationProvider) -> None:
        self.animation[provider.provider_id] = provider

    def register_vision_qa(self, provider: VisionQAProvider) -> None:
        self.vision_qa[provider.provider_id] = provider

    def summary(self) -> dict[str, list[dict[str, Any]]]:
        return {
            "image_generation": [{"id": p.provider_id, "available": p.is_available()} for p in self.image_gen.values()],
            "image_editing": [{"id": p.provider_id, "available": p.is_available()} for p in self.image_edit.values()],
            "animation_generation": [{"id": p.provider_id, "available": p.is_available()} for p in self.animation.values()],
            "vision_qa": [{"id": p.provider_id, "available": p.is_available()} for p in self.vision_qa.values()],
        }
