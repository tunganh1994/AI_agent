# Test Report — NEXUS GAME STUDIO

Report Date: `2026-12-30`
Python Binary: `C:\Users\tunga\AppData\Local\Python\pythoncore-3.13-64\python.exe` (`3.13.17`)

## 1. Automated Test Suite (Phase 1.5 in `.venv`)

Command:
```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Actual Output:
```text
test_asset_governance_immutability_and_approval (test_ngs_platform.TestNGSPlatform.test_asset_governance_immutability_and_approval) ... ok
test_capability_routing_blocks_image_model_for_chat (test_ngs_platform.TestNGSPlatform.test_capability_routing_blocks_image_model_for_chat) ... ok
test_dependency_validation_and_retry_exhaustion (test_ngs_platform.TestNGSPlatform.test_dependency_validation_and_retry_exhaustion) ... ok
test_http_api_and_studio_ui (test_ngs_platform.TestNGSPlatform.test_http_api_and_studio_ui) ... ok
test_mcp_tool_permissions_and_audit (test_ngs_platform.TestNGSPlatform.test_mcp_tool_permissions_and_audit) ... ok
test_model_gateway_health_and_fallback (test_ngs_platform.TestNGSPlatform.test_model_gateway_health_and_fallback) ... ok
test_path_whitelist_and_secret_redaction (test_ngs_platform.TestNGSPlatform.test_path_whitelist_and_secret_redaction) ... ok
test_resume_run_duplicate_protection_and_execution_mode (test_ngs_platform.TestNGSPlatform.test_resume_run_duplicate_protection_and_execution_mode) ... ok
test_vertical_slice_workflow (test_ngs_platform.TestNGSPlatform.test_vertical_slice_workflow) ... ok

----------------------------------------------------------------------
Ran 9 tests in 3.150s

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

Actual Output:
```text
[NGS] Existing .venv found.
[NGS] Verified PyYAML 6.0.4 | SQLite 3.50.4
[NGS] NOTE: .env not found. Copy .env.example to .env and set NGS_MODEL_API_KEY to enable live LLM mode.
[NGS] Started successfully (PID 4360) -> http://127.0.0.1:8787 | status=ok
=== NGS LOCAL HEALTH CHECK ===
Venv Python : True
.env file   : False
API Server  : OK (nexus-game-studio / python-3.13)
Dashboard   : projects=1 runs=0 tasks=0 assets=0
[NGS] Stopped process PID 4360.
```

## 2. Vertical Slice CLI Smoke Test

Command:
```powershell
& "C:\Users\tunga\AppData\Local\Python\pythoncore-3.13-64\python.exe" scripts/run_vertical_slice.py --temp-db
```

Actual Output:
```json
{
  "run_id": "run_c11a7081a0d9",
  "status": "COMPLETED",
  "qa_passed": true,
  "tasks": 5,
  "executions": 5,
  "artifacts": 5
}
```

## 3. Build / Lint Status

- **Python**: No build step required; all modules execute cleanly under Python `3.13.17`. No linter (`ruff`/`flake8`) or `mypy` installed locally.
- **TypeScript (`apps/api-server`, `apps/studio-ui`, `packages/shared-types`)**: **Not built** — Node.js / npm / pnpm are not installed in this environment.

## 4. Untested Scenarios (Known Gaps)

- Live remote LLM call (`POST /chat/completions`) against `http://192.168.50.222:8317/v1` — blocked by `401 Unauthorized` (no API key).
- Live image generation (`gpt-image-2.6`) — blocked by `401 Unauthorized` and stubbed tool.
- Orchestrator crash recovery / resume from mid-run `checkpoint_json`.
- Duplicate task submission deduplication & retry exhaustion paths.
- Git branch isolation & merge conflict handling.
- Godot headless project inspection / test execution (Godot not installed).
