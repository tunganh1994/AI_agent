# Model Gateway Architecture

## Responsibilities

- Externalized provider & model registry (`config/models.yaml`)
- Tiered routing: `reasoning`, `balanced`, `fast`, `image`, `vision`
- Secret lookup exclusively via environment variables (`api_key_env`)
- Secret redaction in logs, error messages, and API responses
- Explicit HTTP health check probe (`GET /models`) — never assumes TCP connectivity means API availability
- Timeouts, bounded retries, and automatic fallback to `deterministic_local` (`ngs-structured-planner-v1`)
- Per-call token usage tracking & cost estimation persisted in SQLite

## Verified Environment Probe (2026-12-30)

- Target profile: `openai_compatible_local` -> `http://192.168.50.222:8317/v1`
- Probe result: Reachable over HTTP, returned **`401 Unauthorized`** (API key required)
- Action required: Provide `NGS_MODEL_API_KEY` in local `.env` before enabling live calls.
