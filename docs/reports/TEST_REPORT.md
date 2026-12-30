# Test Report — NEXUS GAME STUDIO

Report Date: `2026-12-30`
Python Binary: `C:\Users\tunga\AppData\Local\Python\pythoncore-3.13-64\python.exe` (`3.13.17`)

## 1. Automated Test Suite

Command:
```powershell
& "C:\Users\tunga\AppData\Local\Python\pythoncore-3.13-64\python.exe" -m unittest discover -s tests -v
```

Actual Output:
```text
test_asset_governance_immutability_and_approval (test_ngs_platform.TestNGSPlatform.test_asset_governance_immutability_and_approval) ... ok
test_http_api_and_studio_ui (test_ngs_platform.TestNGSPlatform.test_http_api_and_studio_ui) ... ok
test_mcp_tool_permissions_and_audit (test_ngs_platform.TestNGSPlatform.test_mcp_tool_permissions_and_audit) ... ok
test_model_gateway_health_and_fallback (test_ngs_platform.TestNGSPlatform.test_model_gateway_health_and_fallback) ... ok
test_path_whitelist_and_secret_redaction (test_ngs_platform.TestNGSPlatform.test_path_whitelist_and_secret_redaction) ... ok
test_vertical_slice_workflow (test_ngs_platform.TestNGSPlatform.test_vertical_slice_workflow) ... ok

----------------------------------------------------------------------
Ran 6 tests in 2.757s

OK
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
