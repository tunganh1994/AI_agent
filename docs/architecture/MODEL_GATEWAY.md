# Model Gateway Architecture

## Responsibilities

- Externalized provider & model registry (`config/models.yaml`)
- Tiered routing: `reasoning`, `balanced`, `fast`, `image`, `vision`
- Secret lookup exclusively via environment variables (`api_key_env`)
- Secret redaction in logs, error messages, and API responses
- Explicit HTTP health check probe (`GET /models`) — never assumes TCP connectivity means API availability
- Timeouts, bounded retries, and automatic fallback to `deterministic_local` (`ngs-structured-planner-v1`)
- Per-call token usage tracking & cost estimation persisted in SQLite

## Local llama.cpp Provider (`local_inference`)

1. Start `llama-server -m <model.gguf> -c 8192` (serves `http://127.0.0.1:8080/v1`; override with `NGS_LOCAL_INFERENCE_URL`).
2. Set `NGS_PRIMARY_PROVIDER=local_inference` and `NGS_ENABLE_LIVE_LLM=true`.

With a live provider selected, a failed, empty or cut-off model response fails the run; the orchestrator does not fall back to templates. Tested against a mock server only: no real model has been run yet.

## Local Model Selection & Fallback (`selector.py`)

- **Registry**: `local_model_registry` in `config/models.yaml` (primary: `qwen2.5-coder-1.5b-instruct-q4_k_m`, Apache-2.0; fallback: `qwen2.5-coder-0.5b-instruct-q4_k_m`, Apache-2.0, `468.64 MB`).
- **Checks**: Detects real GPU VRAM (`nvidia-smi`) & system RAM, enforces verified `source_url`, `license`, and `sha256` checksum, runs optional `startup_probe`, records every attempt and exact reason, never silently switches models, and raises `ModelSelectionError` (HTTP `503` on `GET /api/models/selection`) if all candidates fail.
- **Benchmark History**: Stored via `ModelSelector.record_benchmark()` in `data/model_benchmarks.json`.

## Verified Environment Probe (2026-12-30)

- Target profile (optional): `optional_remote_openai_compatible` -> `http://192.168.50.222:8317/v1`
- Probe result: Reachable over HTTP, returned **`401 Unauthorized`** (API key required)
- Action required: Optional only — provide `NGS_REMOTE_OPENAI_API_KEY` and `NGS_REMOTE_OPENAI_BASE_URL` in local `.env` before enabling live calls. Default startup uses `deterministic_local`.
