"""Real ComfyUI local HTTP provider adapter for Image Generation & Editing.

Exposes truthful provider states:
  - AVAILABLE       (local ComfyUI HTTP /system_stats responds 200 OK)
  - UNAVAILABLE     (configured URL is unreachable or returns error)
  - NOT_CONFIGURED  (no base URL configured)
  - FAILED          (last generation/edit call failed)

Never silently falls back to remote APIs or deterministic placeholder images.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from .providers import (
    ImageEditingProvider,
    ImageEditRequest,
    ImageGenerationProvider,
    ImageGenerationRequest,
    ProviderResult,
)

STATE_AVAILABLE = "AVAILABLE"
STATE_UNAVAILABLE = "UNAVAILABLE"
STATE_NOT_CONFIGURED = "NOT_CONFIGURED"
STATE_FAILED = "FAILED"


def build_lowvram_txt2img_workflow(
    prompt: str,
    negative_prompt: str,
    checkpoint_name: str,
    width: int = 512,
    height: int = 768,
    steps: int = 20,
    cfg: float = 7.0,
    seed: int = 42,
    filename_prefix: str = "ngs_poc",
) -> dict[str, Any]:
    """Build a minimal ComfyUI API workflow tuned for 4 GB VRAM (SD 1.5 anime/cel-shaded checkpoint)."""
    return {
        "3": {
            "class_type": "KSampler",
            "inputs": {
                "seed": seed,
                "steps": steps,
                "cfg": cfg,
                "sampler_name": "euler_ancestral",
                "scheduler": "normal",
                "denoise": 1.0,
                "model": ["4", 0],
                "positive": ["6", 0],
                "negative": ["7", 0],
                "latent_image": ["5", 0],
            },
        },
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": checkpoint_name}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": negative_prompt, "clip": ["4", 1]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": filename_prefix, "images": ["8", 0]}},
    }


class ComfyUILocalProvider(ImageGenerationProvider, ImageEditingProvider):
    """HTTP adapter targeting a local ComfyUI server (default http://127.0.0.1:8188)."""

    provider_id = "comfyui_local"

    def __init__(
        self,
        base_url: str | None = None,
        checkpoint_name: str | None = None,
        timeout_seconds: int = 180,
        poll_interval_s: float = 0.5,
        output_dir: str | Path | None = None,
    ) -> None:
        raw_url = base_url if base_url is not None else os.environ.get("NGS_COMFYUI_URL", "http://127.0.0.1:8188")
        self.base_url = raw_url.strip().rstrip("/")
        self.checkpoint_name = checkpoint_name or os.environ.get("NGS_COMFYUI_CHECKPOINT", "")
        self.timeout_seconds = timeout_seconds
        self.poll_interval_s = poll_interval_s
        self.output_dir = Path(output_dir) if output_dir else Path("data/comfyui_outputs")
        self.last_state = STATE_NOT_CONFIGURED if not self.base_url else STATE_UNAVAILABLE
        self.last_error = ""

    def probe_status(self, timeout_s: float = 2.0) -> dict[str, Any]:
        """Probe /system_stats on the configured local ComfyUI endpoint."""
        if not self.base_url:
            self.last_state = STATE_NOT_CONFIGURED
            return {"state": STATE_NOT_CONFIGURED, "available": False, "base_url": "", "detail": "NGS_COMFYUI_URL not configured."}
        try:
            with urllib.request.urlopen(f"{self.base_url}/system_stats", timeout=timeout_s) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8"))
                    self.last_state = STATE_AVAILABLE
                    self.last_error = ""
                    return {"state": STATE_AVAILABLE, "available": True, "base_url": self.base_url, "system_stats": data}
                self.last_state = STATE_UNAVAILABLE
                return {"state": STATE_UNAVAILABLE, "available": False, "base_url": self.base_url, "detail": f"HTTP {resp.status}"}
        except Exception as exc:
            self.last_state = STATE_UNAVAILABLE
            self.last_error = str(exc)
            return {"state": STATE_UNAVAILABLE, "available": False, "base_url": self.base_url, "detail": str(exc)}

    def is_available(self) -> bool:
        return bool(self.probe_status(timeout_s=1.0)["available"])

    def _submit_and_fetch(self, workflow: dict[str, Any], asset_id: str) -> ProviderResult:
        status = self.probe_status(timeout_s=2.0)
        if not status["available"]:
            return ProviderResult(
                available=False,
                succeeded=False,
                provider_id=self.provider_id,
                model_id=self.checkpoint_name or "unconfigured",
                metadata={"state": status["state"]},
                error=status.get("detail", "ComfyUI server is unavailable."),
            )

        try:
            payload = json.dumps({"prompt": workflow}).encode("utf-8")
            req = urllib.request.Request(
                f"{self.base_url}/prompt",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            t0 = time.monotonic()
            with urllib.request.urlopen(req, timeout=30) as resp:
                queued = json.loads(resp.read().decode("utf-8"))
            prompt_id = queued.get("prompt_id", "")
            if not prompt_id:
                raise RuntimeError("ComfyUI /prompt did not return prompt_id.")

            deadline = t0 + self.timeout_seconds
            outputs: dict[str, Any] = {}
            while time.monotonic() < deadline:
                with urllib.request.urlopen(f"{self.base_url}/history/{prompt_id}", timeout=10) as hresp:
                    hist = json.loads(hresp.read().decode("utf-8"))
                if prompt_id in hist and hist[prompt_id].get("outputs"):
                    outputs = hist[prompt_id]["outputs"]
                    break
                time.sleep(self.poll_interval_s)

            if not outputs:
                raise TimeoutError(f"ComfyUI prompt {prompt_id} did not finish within {self.timeout_seconds}s.")

            first_img = None
            for node_out in outputs.values():
                imgs = node_out.get("images") or []
                if imgs:
                    first_img = imgs[0]
                    break
            if not first_img:
                raise RuntimeError(f"ComfyUI prompt {prompt_id} produced no image outputs.")

            query = urllib.parse.urlencode(
                {
                    "filename": first_img["filename"],
                    "subfolder": first_img.get("subfolder", ""),
                    "type": first_img.get("type", "output"),
                }
            )
            with urllib.request.urlopen(f"{self.base_url}/view?{query}", timeout=30) as vresp:
                img_bytes = vresp.read()

            self.output_dir.mkdir(parents=True, exist_ok=True)
            out_path = self.output_dir / f"{asset_id}_{prompt_id[:8]}.png"
            out_path.write_bytes(img_bytes)
            elapsed_s = round(time.monotonic() - t0, 2)
            self.last_state = STATE_AVAILABLE
            return ProviderResult(
                available=True,
                succeeded=True,
                provider_id=self.provider_id,
                model_id=self.checkpoint_name,
                output_path=str(out_path),
                metadata={"state": STATE_AVAILABLE, "prompt_id": prompt_id, "elapsed_s": elapsed_s, "bytes": len(img_bytes)},
            )
        except Exception as exc:
            self.last_state = STATE_FAILED
            self.last_error = str(exc)
            return ProviderResult(
                available=True,
                succeeded=False,
                provider_id=self.provider_id,
                model_id=self.checkpoint_name,
                metadata={"state": STATE_FAILED},
                error=str(exc),
            )

    def generate(self, request: ImageGenerationRequest) -> ProviderResult:
        if not self.checkpoint_name:
            self.last_state = STATE_NOT_CONFIGURED
            return ProviderResult(
                available=False,
                succeeded=False,
                provider_id=self.provider_id,
                model_id="unconfigured",
                metadata={"state": STATE_NOT_CONFIGURED},
                error="NGS_COMFYUI_CHECKPOINT is not configured.",
            )
        wf = build_lowvram_txt2img_workflow(
            prompt=request.prompt,
            negative_prompt=request.negative_prompt,
            checkpoint_name=self.checkpoint_name,
            width=request.width,
            height=request.height,
            filename_prefix=request.asset_id,
        )
        return self._submit_and_fetch(wf, request.asset_id)

    def edit(self, request: ImageEditRequest) -> ProviderResult:
        if not self.checkpoint_name:
            self.last_state = STATE_NOT_CONFIGURED
            return ProviderResult(
                available=False,
                succeeded=False,
                provider_id=self.provider_id,
                model_id="unconfigured",
                metadata={"state": STATE_NOT_CONFIGURED},
                error="NGS_COMFYUI_CHECKPOINT is not configured.",
            )
        return ProviderResult(
            available=False,
            succeeded=False,
            provider_id=self.provider_id,
            model_id=self.checkpoint_name,
            metadata={"state": STATE_NOT_CONFIGURED},
            error="ComfyUI img2img/ControlNet edit workflow requires installed ComfyUI + compatible IP-Adapter/ControlNet nodes.",
        )
