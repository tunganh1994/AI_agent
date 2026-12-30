# Technical Debt & Known Limitations

Report Date: `2026-12-30`

## High Priority

1. **Hyphenated Directory Import Bridge**: `services/agent-orchestrator/` and `services/model-gateway/` contain hyphens, requiring `sys.path.insert` and `services/model_gateway_bridge.py`. Moving to clean Python package naming or editable install (`pyproject.toml`) will improve maintainability.
2. **No Automatic Resume Executor**: `workflow_runs.checkpoint_json` is persisted after every stage, but there is no `resume_run(run_id)` method wired up yet to restart a failed or interrupted run from its last checkpoint.
3. **Sequential Execution Only**: `AgentOrchestrator.run_vertical_slice()` runs the 5 stages sequentially; parallel execution of independent tasks (e.g., Design + Narrative + Research) is not yet implemented.
4. **No Native Model Provider Adapters for Anthropic/Gemini**: `ModelGateway.invoke()` currently executes HTTP calls only for `openai_compatible` and `openai` provider types; `anthropic` and `gemini` exist in `config/models.yaml` only.

## Medium Priority

5. **TypeScript Scaffolds Incomplete**: `apps/api-server` and `apps/studio-ui` only contain `package.json` manifests; Node.js 20+ is not installed in this environment.
6. **REST Polling Instead of SSE/WebSocket**: `studio_ui.html` refreshes on tab switch / button click rather than live SSE streaming.
7. **Authentication Missing on Local REST API**: `ngs_server.py` binds to `127.0.0.1` with no auth middleware yet (intended strictly for local single-user use until auth is added).
8. **Minimal Deterministic QA Checks**: `test.run` verifies non-empty content, minimum length, and absence of `sk-` keys, rather than full game logic/visual QA.
9. **MCP Protocol Wire Transport**: `MCPToolRegistry` implements the registry/schema/permission/audit architecture in-process rather than over stdio/SSE MCP wire protocol.

## Low Priority

10. **Missing Extended Documentation**: `DATA_ARCHITECTURE.md`, `AGENT_CATALOG.md`, `AGENT_CAPABILITIES.md`, `AGENT_PERMISSION_MATRIX.md`, `CONFIGURATION.md`, `TROUBLESHOOTING.md` referenced in the master directive are not yet split into individual files.
11. **GitHub Branch Ruleset Not Remotely Applied**: Must be configured on GitHub (`main` protection) since no GitHub API token/admin automation was run here.
