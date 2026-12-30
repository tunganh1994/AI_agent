# Next Actions Roadmap

Report Date: `2026-12-30`

## Immediate (After Independent Review of `develop`)

1. **Address Review Feedback**: Incorporate any architecture/security/code review comments from ChatGPT/Nexus on branch `develop`.
2. **Configure Model Credentials (Human Action)**: Copy `.env.example` to `.env`, set `NGS_MODEL_API_KEY` for `http://192.168.50.222:8317/v1`, verify `POST /api/models/openai_compatible_local/health` returns `200 OK`, and test a live chat completion with `NGS_ENABLE_LIVE_LLM=true`.
3. **Verify `gpt-image-2.6` Capabilities**: Confirm actual API payload/response format before enabling `image.generate`.

## Next Engineering Milestones

4. **Implement `resume_run(run_id)` & Retry Exhaustion Tests**: Add real checkpoint resume, duplicate-run guard, timeout simulation, and retry exhaustion tests in `tests/test_ngs_platform.py`.
5. **Add Parallel Task DAG Scheduler**: Execute independent tasks (e.g., `game_designer`, `narrative_designer`, `researcher`) concurrently with `ThreadPoolExecutor` / `asyncio`.
6. **Add Anthropic & Gemini HTTP Adapters** in `services/model-gateway/ngs_gateway/gateway.py`.
7. **Add SSE Event Stream Endpoint** (`GET /api/events/stream`) and live UI updates.
8. **Expand Asset Production Tools**: Add Pillow-based dimension/format/watermark checks and versioned asset diff preview.
9. **Install Node.js 20+ (Optional)** and implement `apps/api-server` (Fastify) + `apps/studio-ui` (React + Vite) consuming `packages/shared-types`.
10. **Install Godot 4.x (Optional)** and implement headless project inspection, test execution, and screenshot capture in the engine adapter.
11. **Protect `main` Branch on GitHub**: Configure branch ruleset requiring PR review, CI pass (`python-tests`), and disabling force pushes.
