# Test Report — NEXUS GAME STUDIO

Report Date: `2026-12-31`
Branch: `fix/live-llm-pipeline`
Python Binary: `.venv\Scripts\python.exe` (`Python 3.13.17`)

## 0. Latest Full Test Suite (`fix/live-llm-pipeline` at `4a375ce`)

Command:
```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

Actual Output:
```text
.............................................................
----------------------------------------------------------------------
Ran 61 tests in 41.515s

OK
```

Breakdown:
- `test_entry_scripts`: 2
- `test_graphics_foundation`: 4
- `test_graphics_g1`: 9 (includes new `asset.validate_directory` MCP tool & `verify_all_references()` tests)
- `test_live_llm_pipeline`: 11
- `test_ngs_platform`: 12
- `test_run_concurrency`: 6
- `test_security_governance`: 17

Targeted check (`.\.venv\Scripts\python.exe -m unittest tests/test_graphics_g1.py -v`):
```text
Ran 9 tests in 0.706s

OK
```

*(Baseline run before commit `4a375ce`: `Ran 60 tests in 41.703s — OK`.)*

## 1. Historical Automated Test Suite (Phase 0 Acceptance in `.venv`)

Command:
```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Actual Output:
```text
test_asset_governance_immutability_and_approval (test_ngs_platform.TestNGSPlatform.test_asset_governance_immutability_and_approval) ... ok
test_capability_routing_blocks_image_model_for_chat (test_ngs_platform.TestNGSPlatform.test_capability_routing_blocks_image_model_for_chat) ... ok
test_default_provider_no_remote_required_and_adapter_accuracy (test_ngs_platform.TestNGSPlatform.test_default_provider_no_remote_required_and_adapter_accuracy) ... ok
test_dependency_validation_and_retry_exhaustion (test_ngs_platform.TestNGSPlatform.test_dependency_validation_and_retry_exhaustion) ... ok
test_http_api_and_studio_ui (test_ngs_platform.TestNGSPlatform.test_http_api_and_studio_ui) ... ok
test_mcp_tool_permissions_and_audit (test_ngs_platform.TestNGSPlatform.test_mcp_tool_permissions_and_audit) ... ok
test_model_gateway_health_and_fallback (test_ngs_platform.TestNGSPlatform.test_model_gateway_health_and_fallback) ... ok
test_path_whitelist_and_secret_redaction (test_ngs_platform.TestNGSPlatform.test_path_whitelist_and_secret_redaction) ... ok
test_resume_run_duplicate_protection_and_execution_mode (test_ngs_platform.TestNGSPlatform.test_resume_run_duplicate_protection_and_execution_mode) ... ok
test_sqlite_persistence_survives_restart (test_ngs_platform.TestNGSPlatform.test_sqlite_persistence_survives_restart) ... ok
test_vertical_slice_workflow (test_ngs_platform.TestNGSPlatform.test_vertical_slice_workflow) ... ok

----------------------------------------------------------------------
Ran 11 tests in 3.870s

OK
```

## 2. Operational Script End-to-End Check

Command:
```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup_environment.ps1
powershell -ExecutionPolicy Bypass -File scripts\start_ngs.ps1
powershell -ExecutionPolicy Bypass -File scripts\health_check.ps1
powershell -ExecutionPolicy Bypass -File scripts\stop_ngs.ps1
```

Actual Output (updated `setup_environment.ps1` re-run safely; `start`/`health_check`/`stop` from Phase 0 Acceptance Review):
```text
[NGS] Existing .venv found.
[NGS] Verified PyYAML 6.0.4 | SQLite 3.50.4
[NGS] NOTE: .env not found (optional). Copy .env.example to .env only if enabling optional remote/cloud providers.
[NGS] Setup complete. Run scripts\start_ngs.ps1 to start Studio UI at http://127.0.0.1:8787
[NGS] Started successfully (PID 23360) -> http://127.0.0.1:8787 | status=ok
=== NGS LOCAL HEALTH CHECK ===
Venv Python : True
.env file   : False
API Server  : OK (nexus-game-studio / python-3.13)
Dashboard   : projects=1 runs=0 tasks=0 assets=0
[NGS] Stopped process PID 23360.
```

## 3. Vertical Slice CLI Smoke Test

Command:
```powershell
.\.venv\Scripts\python.exe scripts/run_vertical_slice.py --temp-db
```

Actual Output:
```json
{
  "run_id": "run_4627dbbcb9ea",
  "status": "COMPLETED",
  "qa_passed": true,
  "tasks": 5,
  "executions": 5,
  "artifacts": 5
}
```

## 4. Build / Lint Status

- **Python**: No build step required; all modules execute cleanly under Python `3.13.17` in `.venv\`. No linter (`ruff`/`flake8`) or `mypy` installed locally.
- **TypeScript (`apps/api-server`, `apps/studio-ui`, `packages/shared-types`)**: **Not built** — Node.js / npm / pnpm are not installed in this environment.

## 5. Untested Scenarios (Known Gaps)

- Live remote LLM call (`POST /chat/completions`) against optional `http://192.168.50.222:8317/v1` — blocked by `401 Unauthorized` (no `NGS_REMOTE_OPENAI_API_KEY`).
- Live image generation (`gpt-image-2.6`) — blocked by `401 Unauthorized` and stubbed tool.
- Local inference runtime (`llama.cpp` / `Ollama`) — pending Phase 1 benchmark.
- Mid-execution crash recovery inside a partially written tool call (checkpoint resume between stages is covered).
- Git branch isolation & merge conflict handling.
- Godot headless project inspection / test execution (Godot not installed).
