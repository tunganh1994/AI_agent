"""Import bridge so services/model-gateway (hyphenated dir) is cleanly importable."""
from __future__ import annotations

import sys
from pathlib import Path

_GW_DIR = Path(__file__).resolve().parent / "model-gateway" / "ngs_gateway"

if str(_GW_DIR.parent) not in sys.path:
    sys.path.insert(0, str(_GW_DIR.parent))

from ngs_gateway.gateway import ModelGateway, ModelGatewayError, ModelResponse  # type: ignore  # noqa: E402
from ngs_gateway.router import (  # type: ignore  # noqa: E402
    CapabilityEvaluation,
    CapabilityRegistry,
    ModelEntry,
    ModelRouter,
    REQUIRED_CAPABILITIES,
    ResourceScheduler,
    RoutingDecision,
    UnifiedModelRegistry,
    normalize_capability,
)
from ngs_gateway.selector import (  # type: ignore  # noqa: E402
    HardwareSnapshot,
    ModelSelectionError,
    ModelSelector,
    SelectionResult,
    detect_hardware,
)

__all__ = [
    "CapabilityEvaluation",
    "CapabilityRegistry",
    "HardwareSnapshot",
    "ModelEntry",
    "ModelGateway",
    "ModelGatewayError",
    "ModelResponse",
    "ModelRouter",
    "ModelSelectionError",
    "ModelSelector",
    "REQUIRED_CAPABILITIES",
    "ResourceScheduler",
    "RoutingDecision",
    "SelectionResult",
    "UnifiedModelRegistry",
    "detect_hardware",
    "normalize_capability",
]
