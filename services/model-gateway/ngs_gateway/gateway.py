"""Independent Model Gateway for NEXUS GAME STUDIO.

Supports OpenAI-compatible endpoints (including local endpoints), OpenAI, Anthropic,
Gemini profiles, health checks, secret redaction, retry policies, fallback routing,
token usage tracking, and cost estimation.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from services.ngs_config import get_models_config, redact_secrets


@dataclass
class ModelResponse:
    content: str
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    estimated_cost_usd: float
    latency_ms: int
    fallback_used: bool = False
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class ModelGatewayError(RuntimeError):
    """Raised when a model call fails and no fallback is permitted."""


class ModelGateway:
    """Routes model requests according to externalized config and capability tiers."""

    def __init__(self, config: dict[str, Any] | None = None, store: Any | None = None) -> None:
        self.config = config or get_models_config()
        self.store = store
        self.providers: dict[str, dict[str, Any]] = self.config.get("providers", {})
        self.default_provider: str = self.config.get("default_provider", "deterministic_local")
        self.fallback_provider: str = self.config.get("fallback_provider", "deterministic_local")

    def list_providers(self) -> list[dict[str, Any]]:
        """Return sanitized provider status without exposing secret values."""
        results: list[dict[str, Any]] = []
        for pid, spec in self.providers.items():
            api_key_env = spec.get("api_key_env", "")
            base_url_env = spec.get("base_url_env", "")
            base_url = os.environ.get(base_url_env) if base_url_env else None
            if not base_url:
                base_url = spec.get("default_base_url", "")
            has_key = bool(os.environ.get(api_key_env)) if api_key_env else True
            results.append(
                {
                    "provider_id": pid,
                    "type": spec.get("type", ""),
                    "adapter_status": spec.get("adapter_status", "unknown"),
                    "optional": bool(spec.get("optional", False)),
                    "base_url": base_url,
                    "api_key_env": api_key_env,
                    "key_configured": has_key,
                    "timeout_seconds": spec.get("timeout_seconds", 30),
                    "max_retries": spec.get("max_retries", 1),
                    "verified_status": spec.get("verified_status", "unknown"),
                    "models": spec.get("models", {}),
                }
            )
        return results

    def check_health(self, provider_id: str, timeout_seconds: int = 5) -> dict[str, Any]:
        """Validate HTTP API availability (never assume TCP connectivity means API ready)."""
        spec = self.providers.get(provider_id)
        if spec is None:
            return {"provider_id": provider_id, "healthy": False, "status": "unknown_provider", "detail": "Not configured"}

        if spec.get("type") == "deterministic_local":
            return {
                "provider_id": provider_id,
                "healthy": True,
                "status": "ok",
                "http_status": 200,
                "detail": "Deterministic local planner is ready",
                "models": list(spec.get("models", {}).keys()),
            }

        base_url_env = spec.get("base_url_env", "")
        base_url = (os.environ.get(base_url_env) if base_url_env else None) or spec.get("default_base_url", "")
        api_key_env = spec.get("api_key_env", "")
        api_key = os.environ.get(api_key_env, "") if api_key_env else ""

        url = base_url.rstrip("/") + "/models"
        headers = {"Accept": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        req = urllib.request.Request(url, headers=headers, method="GET")
        start = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
                body = resp.read().decode("utf-8", errors="replace")
                latency_ms = int((time.monotonic() - start) * 1000)
                models: list[str] = []
                try:
                    parsed = json.loads(body)
                    if isinstance(parsed, dict) and isinstance(parsed.get("data"), list):
                        models = [str(item.get("id", "")) for item in parsed["data"] if item.get("id")]
                except json.JSONDecodeError:
                    pass
                return {
                    "provider_id": provider_id,
                    "healthy": resp.status == 200,
                    "status": "ok" if resp.status == 200 else f"http_{resp.status}",
                    "http_status": resp.status,
                    "latency_ms": latency_ms,
                    "models": models,
                    "detail": "Endpoint responded OK",
                }
        except urllib.error.HTTPError as exc:
            latency_ms = int((time.monotonic() - start) * 1000)
            status_label = "auth_required" if exc.code in (401, 403) else f"http_{exc.code}"
            return {
                "provider_id": provider_id,
                "healthy": False,
                "status": status_label,
                "http_status": exc.code,
                "latency_ms": latency_ms,
                "models": [],
                "detail": redact_secrets(f"HTTP {exc.code}: {exc.reason}"),
            }
        except Exception as exc:
            latency_ms = int((time.monotonic() - start) * 1000)
            return {
                "provider_id": provider_id,
                "healthy": False,
                "status": "unreachable",
                "http_status": None,
                "latency_ms": latency_ms,
                "models": [],
                "detail": redact_secrets(str(exc)),
            }

    def select_model(
        self,
        required_capability: str = "chat",
        preferred_provider: str | None = None,
        preferred_model: str | None = None,
        tier: str | None = None,
    ) -> tuple[str, str]:
        """Select a provider/model matching the required capability.

        Never routes chat/reasoning requests to image-generation-only models.
        """
        provider_id = preferred_provider or os.environ.get("NGS_PRIMARY_PROVIDER", self.default_provider)
        spec = self.providers.get(provider_id, {})
        models = spec.get("models", {})

        if preferred_model and preferred_model in models:
            caps = set(models[preferred_model].get("capabilities", []))
            if required_capability in caps:
                return provider_id, preferred_model
            raise ModelGatewayError(
                f"Model '{preferred_model}' on provider '{provider_id}' does not support capability '{required_capability}' (has: {sorted(caps)})."
            )

        for model_name, model_spec in models.items():
            caps = set(model_spec.get("capabilities", []))
            if required_capability in caps and (tier is None or model_spec.get("tier") == tier):
                return provider_id, model_name

        for model_name, model_spec in models.items():
            caps = set(model_spec.get("capabilities", []))
            if required_capability in caps:
                return provider_id, model_name

        return self.fallback_provider, "ngs-structured-planner-v1"

    def estimate_cost(self, provider_id: str, model: str, prompt_tokens: int, completion_tokens: int) -> float:
        spec = self.providers.get(provider_id, {})
        model_spec = spec.get("models", {}).get(model, {})
        in_rate = float(model_spec.get("input_cost_per_1k", 0.0))
        out_rate = float(model_spec.get("output_cost_per_1k", 0.0))
        return round((prompt_tokens / 1000.0) * in_rate + (completion_tokens / 1000.0) * out_rate, 6)

    def _estimate_tokens(self, text: str) -> int:
        return max(1, len(text) // 4) if text else 0

    def invoke(
        self,
        agent_id: str,
        prompt: str,
        system_prompt: str = "",
        tier: str = "balanced",
        preferred_provider: str | None = None,
        preferred_model: str | None = None,
        required_capability: str = "chat",
        allow_fallback: bool = True,
        project_id: str | None = None,
        run_id: str | None = None,
        task_id: str | None = None,
        deterministic_output: str | None = None,
    ) -> ModelResponse:
        """Invoke a configured model or explicitly fall back to deterministic local execution."""
        live_enabled = os.environ.get("NGS_ENABLE_LIVE_LLM", "false").lower() in ("1", "true", "yes")
        selected_provider, selected_model = self.select_model(
            required_capability=required_capability,
            preferred_provider=preferred_provider,
            preferred_model=preferred_model,
            tier=tier,
        )
        provider_id = selected_provider
        spec = self.providers.get(provider_id)

        last_error: str | None = None
        adapter_status = spec.get("adapter_status", "") if spec else ""

        if adapter_status in ("config_only_not_implemented", "planned_not_implemented"):
            last_error = f"Provider '{provider_id}' adapter is '{adapter_status}' and cannot be invoked yet."
        elif live_enabled and spec and spec.get("type") in ("openai_compatible", "openai"):
            api_key_env = spec.get("api_key_env", "")
            api_key = os.environ.get(api_key_env, "") if api_key_env else ""
            if api_key_env and not api_key:
                last_error = f"Missing API key environment variable: {api_key_env}"
            else:
                model = selected_model
                base_url_env = spec.get("base_url_env", "")
                base_url = (os.environ.get(base_url_env) if base_url_env else None) or spec.get("default_base_url", "")
                timeout = int(spec.get("timeout_seconds", 30))
                max_retries = int(spec.get("max_retries", 1))
                payload = json.dumps(
                    {
                        "model": model,
                        "messages": [
                            {"role": "system", "content": system_prompt or f"You are the {agent_id} agent in NEXUS GAME STUDIO."},
                            {"role": "user", "content": prompt},
                        ],
                        "temperature": 0.2,
                    }
                ).encode("utf-8")
                headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
                url = base_url.rstrip("/") + "/chat/completions"

                for attempt in range(max_retries + 1):
                    start = time.monotonic()
                    try:
                        req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
                        with urllib.request.urlopen(req, timeout=timeout) as resp:
                            raw = json.loads(resp.read().decode("utf-8"))
                        latency_ms = int((time.monotonic() - start) * 1000)
                        content = raw["choices"][0]["message"]["content"]
                        usage = raw.get("usage", {})
                        p_tok = int(usage.get("prompt_tokens", self._estimate_tokens(prompt + system_prompt)))
                        c_tok = int(usage.get("completion_tokens", self._estimate_tokens(content)))
                        cost = self.estimate_cost(provider_id, model, p_tok, c_tok)
                        if self.store:
                            self.store.record_model_usage(
                                agent_id, provider_id, model, p_tok, c_tok, cost, latency_ms, False, project_id, run_id, task_id
                            )
                        return ModelResponse(content, provider_id, model, p_tok, c_tok, cost, latency_ms, False)
                    except Exception as exc:
                        last_error = redact_secrets(str(exc))
                        if attempt >= max_retries:
                            break
                        time.sleep(0.25 * (attempt + 1))

        if not allow_fallback:
            raise ModelGatewayError(last_error or "Live LLM execution is disabled and fallback is disallowed.")

        # Explicit deterministic local fallback (zero fabricated external API claims)
        start = time.monotonic()
        fb_provider = self.fallback_provider
        fb_model = "ngs-structured-planner-v1"
        content = deterministic_output if deterministic_output is not None else f"[{agent_id}] Deterministic local execution completed."
        p_tok = self._estimate_tokens(prompt + system_prompt)
        c_tok = self._estimate_tokens(content)
        latency_ms = int((time.monotonic() - start) * 1000)
        if self.store:
            self.store.record_model_usage(
                agent_id, fb_provider, fb_model, p_tok, c_tok, 0.0, latency_ms, True, project_id, run_id, task_id
            )
        return ModelResponse(
            content=content,
            provider=fb_provider,
            model=fb_model,
            prompt_tokens=p_tok,
            completion_tokens=c_tok,
            estimated_cost_usd=0.0,
            latency_ms=latency_ms,
            fallback_used=True,
            error=last_error,
            metadata={"mode": "deterministic_local", "reason": last_error or "NGS_ENABLE_LIVE_LLM=false"},
        )
