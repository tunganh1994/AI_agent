# Next Actions Roadmap

Report Date: `2026-12-30`

## Immediate (After Phase 1.5 Push)

1. **Configure Model Credentials (Human Action)**: Copy `.env.example` to `.env`, set `NGS_MODEL_API_KEY` for `http://192.168.50.222:8317/v1`, verify `POST /api/models/openai_compatible_local/health` returns `200 OK`, then set `NGS_ENABLE_LIVE_LLM=true`.
2. **Verify `gpt-image-2.6` Capabilities**: Confirm actual API payload/response format before enabling `image.generate`.
3. **Add Parallel Task DAG Scheduler**: Execute independent tasks concurrently.
4. **Add Anthropic & Gemini HTTP Adapters** in `services/model-gateway/ngs_gateway/gateway.py`.
5. **Add SSE Event Stream Endpoint** (`GET /api/events/stream`) and live UI updates.
6. **Install Node.js 20+ (Optional)** and migrate `apps/api-server` (Fastify) + `apps/studio-ui` (React + Vite) gradually.
7. **Install Godot 4.x (Optional)** and implement headless project inspection/tests.
8. **Protect `main` Branch on GitHub**: Configure branch ruleset requiring PR review and CI pass (`python-tests`).
