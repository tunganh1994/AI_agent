"""Multi-Model Intelligence: Unified Model Registry, Capability Registry, Resource Scheduler & Router.

Extends existing ModelGateway, ModelSelector, and GraphicsProviderRegistry without
duplicating or rewriting them. Designed for GTX 1650 (4 GB VRAM / 16 GB RAM) first:
sequential model load/unload when simultaneous loading would exceed budgets.
"""
from __future__ import annotations

import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

from services.ngs_config import get_models_config
from .selector import HardwareSnapshot, detect_hardware

REQUIRED_CAPABILITIES = ("coding", "image", "vision", "animation", "reasoning")

# Map config aliases to canonical routing capabilities
_CAPABILITY_ALIASES = {
    "coding": "coding",
    "code": "coding",
    "image": "image",
    "image_generation": "image",
    "image_editing": "image",
    "vision": "vision",
    "vision_qa": "vision",
    "animation": "animation",
    "animation_generation": "animation",
    "reasoning": "reasoning",
    "chat": "reasoning",
}


def normalize_capability(cap: str) -> str:
    key = cap.strip().lower()
    return _CAPABILITY_ALIASES.get(key, key)


@dataclass
class ModelEntry:
    model_id: str
    provider_id: str
    version: str
    capabilities: list[str]
    min_vram_mb: int = 0
    min_ram_mb: int = 0
    adapter_status: str = "unknown"  # implemented_adapter | implemented_local_fallback | config_only_not_implemented | planned_not_implemented | interface_only
    available: bool = False
    is_local: bool = False
    is_fallback_template: bool = False
    quality_score: float = 0.0  # 0..1 from capability benchmarks
    avg_latency_ms: int = 0
    stability_score: float = 1.0  # 0..1
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CapabilityEvaluation:
    model_id: str
    capability: str
    quality_score: float
    task_success_rate: float
    latency_ms: int
    throughput_tps: float
    vram_mb: int
    ram_mb: int
    stability_score: float
    notes: str = ""
    recorded_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class RoutingDecision:
    ok: bool
    capability: str
    selected_model_id: str | None
    selected_provider_id: str | None
    fallback_used: bool
    reason: str
    unloaded_models: list[str] = field(default_factory=list)
    attempts: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class UnifiedModelRegistry:
    """Stores model identity, provider, version, capabilities, resource needs, and benchmarks."""

    def __init__(self) -> None:
        self.models: dict[str, ModelEntry] = {}
        self.evaluations: list[CapabilityEvaluation] = []

    def register(self, entry: ModelEntry) -> None:
        entry.capabilities = sorted({normalize_capability(c) for c in entry.capabilities})
        self.models[entry.model_id] = entry

    def record_evaluation(self, ev: CapabilityEvaluation) -> None:
        ev.capability = normalize_capability(ev.capability)
        self.evaluations.append(ev)
        if ev.model_id in self.models:
            m = self.models[ev.model_id]
            m.quality_score = round(ev.quality_score, 3)
            m.avg_latency_ms = ev.latency_ms
            m.stability_score = round(ev.stability_score, 3)

    def get(self, model_id: str) -> ModelEntry | None:
        return self.models.get(model_id)

    def list_all(self) -> list[dict[str, Any]]:
        return [m.to_dict() for m in self.models.values()]

    @classmethod
    def from_config(
        cls,
        config: dict[str, Any] | None = None,
        graphics_registry: Any | None = None,
    ) -> "UnifiedModelRegistry":
        cfg = config or get_models_config()
        reg = cls()

        # 1. Load configured providers & models
        for pid, spec in cfg.get("providers", {}).items():
            adapter_status = str(spec.get("adapter_status", "unknown"))
            is_local = spec.get("type") in ("deterministic_local", "local_openai_compatible")
            is_template = spec.get("type") == "deterministic_local"
            for mname, mspec in spec.get("models", {}).items():
                reg.register(
                    ModelEntry(
                        model_id=f"{pid}:{mname}",
                        provider_id=pid,
                        version=str(mspec.get("version", "configured")),
                        capabilities=list(mspec.get("capabilities", [])),
                        min_vram_mb=int(mspec.get("min_vram_mb", 0)),
                        min_ram_mb=int(mspec.get("min_ram_mb", 0)),
                        adapter_status=adapter_status,
                        available=(adapter_status == "implemented_local_fallback"),
                        is_local=is_local,
                        is_fallback_template=is_template,
                        metadata={"tier": mspec.get("tier", ""), "provider_verified_status": spec.get("verified_status", "")},
                    )
                )

        # 2. Load local GGUF candidates from local_model_registry
        for cand in cfg.get("local_model_registry", {}).get("candidates", []):
            cid = str(cand.get("id", "unknown"))
            reg.register(
                ModelEntry(
                    model_id=f"local_gguf:{cid}",
                    provider_id="local_inference",
                    version=str(cand.get("quantization", "gguf")),
                    capabilities=list(cand.get("capabilities", [])),
                    min_vram_mb=int(cand.get("min_free_vram_mb", 0)),
                    min_ram_mb=int(cand.get("min_free_ram_mb", 0)),
                    adapter_status="implemented_adapter",
                    available=True,  # availability verified dynamically during routing/probe
                    is_local=True,
                    is_fallback_template=False,
                    quality_score={"balanced": 0.65, "fast": 0.45, "minimal": 0.25}.get(cand.get("quality_tier", ""), 0.4),
                    metadata={"license": cand.get("license", ""), "filename": cand.get("filename", "")},
                )
            )

        # 3. Load GraphicsProviderRegistry capabilities (honest availability)
        if graphics_registry is not None:
            for cap_name, bucket in (
                ("image", getattr(graphics_registry, "image_gen", {})),
                ("image", getattr(graphics_registry, "image_edit", {})),
                ("animation", getattr(graphics_registry, "animation", {})),
                ("vision", getattr(graphics_registry, "vision_qa", {})),
            ):
                for pid, prov in bucket.items():
                    avail = bool(prov.is_available())
                    reg.register(
                        ModelEntry(
                            model_id=f"graphics:{pid}",
                            provider_id=pid,
                            version="provider-interface",
                            capabilities=[cap_name],
                            adapter_status="implemented_adapter" if avail else "interface_only",
                            available=avail,
                            is_local=False,
                            is_fallback_template=False,
                        )
                    )
        return reg


class CapabilityRegistry:
    """Maps canonical capabilities (coding, image, vision, animation, reasoning) to compatible models."""

    def __init__(self, model_registry: UnifiedModelRegistry) -> None:
        self.model_registry = model_registry

    def lookup(self, capability: str, include_unavailable: bool = False) -> list[ModelEntry]:
        cap = normalize_capability(capability)
        matches = [m for m in self.model_registry.models.values() if cap in m.capabilities]
        if not include_unavailable:
            matches = [m for m in matches if m.available and m.adapter_status in ("implemented_adapter", "implemented_local_fallback")]
        return matches

    def summary(self) -> dict[str, list[dict[str, Any]]]:
        out: dict[str, list[dict[str, Any]]] = {}
        for cap in REQUIRED_CAPABILITIES:
            out[cap] = [
                {
                    "model_id": m.model_id,
                    "provider_id": m.provider_id,
                    "adapter_status": m.adapter_status,
                    "available": m.available,
                    "is_fallback_template": m.is_fallback_template,
                    "min_vram_mb": m.min_vram_mb,
                    "quality_score": m.quality_score,
                }
                for m in self.lookup(cap, include_unavailable=True)
            ]
        return out


class ResourceScheduler:
    """Tracks loaded models and enforces VRAM/RAM budgets with sequential unload/load."""

    def __init__(self, max_vram_mb: int = 3800, max_ram_mb: int = 12000) -> None:
        self.max_vram_mb = max_vram_mb
        self.max_ram_mb = max_ram_mb
        self._lock = threading.Lock()
        self.loaded: dict[str, ModelEntry] = {}

    def used_vram_mb(self) -> int:
        return sum(m.min_vram_mb for m in self.loaded.values())

    def used_ram_mb(self) -> int:
        return sum(m.min_ram_mb for m in self.loaded.values())

    def can_fit(self, model: ModelEntry, hw: HardwareSnapshot | None = None) -> bool:
        vram_budget = min(self.max_vram_mb, hw.vram_total_mb) if (hw and hw.gpu_detected and hw.vram_total_mb > 0) else self.max_vram_mb
        ram_budget = min(self.max_ram_mb, hw.ram_total_mb) if (hw and hw.ram_total_mb > 0) else self.max_ram_mb
        return model.min_vram_mb <= vram_budget and model.min_ram_mb <= ram_budget

    def acquire(self, model: ModelEntry, hw: HardwareSnapshot | None = None) -> tuple[bool, list[str], str]:
        """Load model into scheduler budget, sequentially unloading others if needed."""
        with self._lock:
            if model.model_id in self.loaded:
                return True, [], "already_loaded"
            if not self.can_fit(model, hw):
                return False, [], f"INSUFFICIENT_CAPACITY (need vram={model.min_vram_mb}MB, ram={model.min_ram_mb}MB)"
            unloaded: list[str] = []
            while (
                self.loaded
                and (
                    self.used_vram_mb() + model.min_vram_mb > self.max_vram_mb
                    or self.used_ram_mb() + model.min_ram_mb > self.max_ram_mb
                )
            ):
                victim_id = next(iter(self.loaded))
                del self.loaded[victim_id]
                unloaded.append(victim_id)
            self.loaded[model.model_id] = model
            return True, unloaded, "loaded_sequentially" if unloaded else "loaded"

    def release(self, model_id: str) -> bool:
        with self._lock:
            return self.loaded.pop(model_id, None) is not None

    def state(self) -> dict[str, Any]:
        with self._lock:
            return {
                "loaded_models": list(self.loaded.keys()),
                "used_vram_mb": self.used_vram_mb(),
                "max_vram_mb": self.max_vram_mb,
                "used_ram_mb": self.used_ram_mb(),
                "max_ram_mb": self.max_ram_mb,
            }


class ModelRouter:
    """Routes capability requests to the best available model with transparent fallback policy."""

    def __init__(
        self,
        model_registry: UnifiedModelRegistry,
        scheduler: ResourceScheduler | None = None,
    ) -> None:
        self.model_registry = model_registry
        self.capabilities = CapabilityRegistry(model_registry)
        self.scheduler = scheduler or ResourceScheduler()

    def route(
        self,
        capability: str,
        allow_template_fallback: bool = False,
        hardware: HardwareSnapshot | None = None,
        prefer_local: bool = True,
        min_quality_score: float = 0.0,
        load_into_scheduler: bool = True,
    ) -> RoutingDecision:
        """Select the best compatible model.

        Never silently substitutes a deterministic template fallback as live AI output:
        template fallback is only used when `allow_template_fallback=True` and flagged
        explicitly with `fallback_used=True`.
        """
        cap = normalize_capability(capability)
        hw = hardware or detect_hardware()
        candidates = self.capabilities.lookup(cap, include_unavailable=True)
        attempts: list[dict[str, Any]] = []

        # Sort real models ahead of deterministic templates, preferring higher quality, stability, local if requested, lower latency
        ordered = sorted(
            candidates,
            key=lambda m: (
                m.is_fallback_template,
                -m.quality_score,
                -m.stability_score,
                not m.is_local if prefer_local else False,
                m.avg_latency_ms,
            ),
        )

        for m in ordered:
            if m.is_fallback_template and not allow_template_fallback:
                attempts.append({"model_id": m.model_id, "selected": False, "reason": "TEMPLATE_FALLBACK_DISALLOWED"})
                continue
            if m.adapter_status in ("config_only_not_implemented", "planned_not_implemented", "interface_only"):
                attempts.append({"model_id": m.model_id, "selected": False, "reason": f"ADAPTER_{m.adapter_status.upper()}"})
                continue
            if not m.available:
                attempts.append({"model_id": m.model_id, "selected": False, "reason": "MODEL_UNAVAILABLE"})
                continue
            if not m.is_fallback_template and m.quality_score < min_quality_score:
                attempts.append(
                    {
                        "model_id": m.model_id,
                        "selected": False,
                        "reason": f"QUALITY_BELOW_MIN ({m.quality_score} < {min_quality_score})",
                    }
                )
                continue

            unloaded: list[str] = []
            if load_into_scheduler and not m.is_fallback_template:
                ok, unloaded, sched_reason = self.scheduler.acquire(m, hw)
                if not ok:
                    attempts.append({"model_id": m.model_id, "selected": False, "reason": sched_reason})
                    continue
            else:
                sched_reason = "no_scheduler_load"

            fallback_used = m.is_fallback_template or len(attempts) > 0
            attempts.append({"model_id": m.model_id, "selected": True, "reason": sched_reason})
            return RoutingDecision(
                ok=True,
                capability=cap,
                selected_model_id=m.model_id,
                selected_provider_id=m.provider_id,
                fallback_used=fallback_used,
                reason=f"Selected '{m.model_id}' for '{cap}' ({sched_reason}).",
                unloaded_models=unloaded,
                attempts=attempts,
            )

        return RoutingDecision(
            ok=False,
            capability=cap,
            selected_model_id=None,
            selected_provider_id=None,
            fallback_used=False,
            reason=f"No operational model available for capability '{cap}'.",
            attempts=attempts,
        )
