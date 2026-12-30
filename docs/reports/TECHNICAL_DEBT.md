# Technical Debt & Known Limitations

Report Date: `2026-12-30`

## Resolved in Phase 1.5

- ~~No Automatic Resume Executor~~ — `AgentOrchestrator.resume_run(run_id)` and `POST /api/runs/<run_id>/resume` implemented and tested.
- ~~Deterministic fallback indistinguishable from live LLM~~ — explicit `execution_mode`, `fallback_used`, `validation_result` columns persisted and displayed in UI.
- ~~No duplicate active run protection~~ — `DuplicateRunError` (HTTP `409`) implemented and tested.
- ~~No task dependency validation~~ — `_assert_dependencies_completed()` implemented and tested.
- ~~No retry exhaustion test~~ — bounded retries and `FAILED` exhaustion tested.
- ~~Image model could be selected for chat~~ — `ModelGateway.select_model()` enforces capability matching.

## High Priority (Remaining)

1. **Hyphenated Directory Import Bridge**: `services/agent-orchestrator/` and `services/model-gateway/` contain hyphens, requiring `sys.path.insert` and `services/model_gateway_bridge.py`.
2. **Parallel Execution Only Partially Ready**: `AgentOrchestrator` currently runs stages sequentially; parallel execution of independent tasks (e.g., Design + Narrative + Research) is not yet implemented.
3. **No Native Model Provider Adapters for Anthropic/Gemini**: `ModelGateway.invoke()` currently executes HTTP calls only for `openai_compatible` and `openai` provider types; `anthropic` and `gemini` exist in `config/models.yaml` only.

## Medium Priority

5. **TypeScript Scaffolds Incomplete**: `apps/api-server` and `apps/studio-ui` only contain `package.json` manifests; Node.js 20+ is not installed in this environment.
6. **REST Polling Instead of SSE/WebSocket**: `studio_ui.html` refreshes on tab switch / button click rather than live SSE streaming.
7. **Authentication Missing on Local REST API**: `ngs_server.py` binds to `127.0.0.1` with no auth middleware yet (intended strictly for local single-user use until auth is added).
8. **Minimal Deterministic QA Checks**: `test.run` verifies non-empty content, minimum length, and absence of `sk-` keys, rather than full game logic/visual QA.
9. **MCP Protocol Wire Transport**: `MCPToolRegistry` implements the registry/schema/permission/audit architecture in-process rather than over stdio/SSE MCP wire protocol.

## Low Priority

10. **Missing Extended Documentation**: `DATA_ARCHITECTURE.md`, `AGENT_CATALOG.md`, `AGENT_CAPABILITIES.md`, `AGENT_PERMISSION_MATRIX.md`, `CONFIGURATION.md`, `TROUBLESHOOTING.md` referenced in the master directive are not yet split into individual files.
11. **GitHub Branch Ruleset Not Remotely Applied**: Must be configured on GitHub (`main` protection) since no GitHub API token/admin automation was run here.
