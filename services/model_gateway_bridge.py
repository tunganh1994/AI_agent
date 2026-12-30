"""Import bridge so services/model-gateway (hyphenated dir) is cleanly importable."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_GW_DIR = Path(__file__).resolve().parent / "model-gateway" / "ngs_gateway"
_INIT = _GW_DIR / "__init__.py"

if str(_GW_DIR.parent) not in sys.path:
    sys.path.insert(0, str(_GW_DIR.parent))

from ngs_gateway.gateway import ModelGateway, ModelGatewayError, ModelResponse  # type: ignore  # noqa: E402

__all__ = ["ModelGateway", "ModelGatewayError", "ModelResponse"]
