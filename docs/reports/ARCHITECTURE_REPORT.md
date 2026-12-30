# Architecture Report (Actual Implementation)

Report Date: `2026-12-30`

## Runtime Architecture

```mermaid
flowchart TD
    UI["Built-in Studio UI (studio_ui.html)"]
    API["Python REST API (ngs_server.py / ThreadingHTTPServer)"]
    ORCH["AgentOrchestrator (orchestrator.py)"]
    MGW["ModelGateway (gateway.py)"]
    MCP["MCPToolRegistry (registry.py)"]
    DB["SQLite MemoryStore (store.py)"]
    WS["game-workspace/MONSTERBOUND/"]
    EXT["External OpenAI-Compatible Endpoint (192.168.50.222:8317/v1)"]

    UI -->|"HTTP JSON"| API
    API --> ORCH
    API --> DB
    ORCH --> MGW
    ORCH --> MCP
    ORCH --> DB
    MCP --> WS
    MGW -.->|"HTTP (blocked: 401 without key)"| EXT
```

## SQLite Database Schema (12 Tables in `memory/ngs_memory/store.py`)

1. `projects` (`project_id`, `name`, `genre`, `engine`, `workspace_path`, `status`, `metadata_json`, timestamps)
2. `workflow_runs` (`run_id`, `project_id`, `request_text`, `status`, `current_stage`, `checkpoint_json`, `error`, timestamps)
3. `tasks` (`task_id`, `run_id`, `project_id`, `parent_task_id`, `title`, `description`, `objective`, `assigned_agent`, `status`, `priority`, `dependencies_json`, `input_artifacts_json`, `expected_output`, `acceptance_criteria_json`, `retry_count`, `max_retries`, `output_artifact_id`, `error`, timestamps)
4. `executions` (`execution_id`, `run_id`, `project_id`, `task_id`, `agent_id`, `state`, `provider`, `model`, `prompt_summary`, `output_summary`, `tool_history_json`, `retry_count`, `prompt_tokens`, `completion_tokens`, `estimated_cost_usd`, `error`, timestamps)
5. `artifacts` (`artifact_id`, `project_id`, `task_id`, `run_id`, `created_by_agent`, `artifact_type`, `title`, `file_path`, `content_text`, `sha256`, `version`, `status`, `metadata_json`, `created_at`)
6. `assets` (`asset_id`, `project_id`, `name`, `category`, `version`, `file_path`, `file_format`, `dimensions`, `source`, `style_reference`, `sha256`, `status`, `qa_status`, `metadata_json`, timestamps)
7. `asset_history` (`history_id`, `asset_id`, `version`, `action`, `actor`, `previous_status`, `new_status`, `sha256`, `approval_id`, `note`, `created_at`)
8. `approvals` (`approval_id`, `project_id`, `run_id`, `task_id`, `asset_id`, `action_type`, `requested_by_agent`, `title`, `description`, `diff_preview`, `status`, `decided_by`, `decision_note`, timestamps)
9. `memory_entries` (`memory_id`, `project_id`, `scope`, `entity_id`, `key`, `content`, `tags_json`, `created_by`, `created_at`)
10. `tool_invocations` (`invocation_id`, `project_id`, `run_id`, `task_id`, `agent_id`, `tool_name`, `input_json`, `output_json`, `status`, `error`, `duration_ms`, `created_at`)
11. `model_usage` (`usage_id`, `project_id`, `run_id`, `task_id`, `agent_id`, `provider`, `model`, `prompt_tokens`, `completion_tokens`, `estimated_cost_usd`, `latency_ms`, `fallback_used`, `created_at`)
12. `events` (`event_id`, `project_id`, `run_id`, `event_type`, `source`, `message`, `payload_json`, `created_at`)

## Implemented REST API Endpoints (`services/agent-orchestrator/ngs_server.py`)

- `GET /` — serves `studio_ui.html`
- `GET /api/health` — runtime health check
- `GET /api/dashboard` — aggregated metrics from SQLite
- `GET /api/projects`, `POST /api/projects`
- `GET /api/agents` — loaded from `agents/catalog.yaml`
- `GET /api/runs`, `POST /api/runs` — executes `AgentOrchestrator.run_vertical_slice()`
- `GET /api/tasks`, `GET /api/executions`, `GET /api/artifacts`
- `GET /api/assets`, `POST /api/assets`, `POST /api/assets/<asset_id>/status` (returns `409` on `APPROVED` mutation violation)
- `GET /api/approvals`, `POST /api/approvals`, `POST /api/approvals/<approval_id>/decide`
- `GET /api/models`, `POST /api/models/<provider_id>/health`
- `GET /api/tools`, `GET /api/tool-invocations`
- `GET /api/memory`, `GET /api/events`, `GET /api/usage`

## Agent Execution Flow (Implemented)

`POST /api/runs` or `scripts/run_vertical_slice.py` runs:
1. `director` — reads memory & `git.status`, saves brief to memory & `artifacts`.
2. `architect` — lists workspace, writes `<slug>_architecture.md` via `doc.write`, records artifact & checkpoint.
3. `producer` — produces JSON task plan, saves to memory & `artifacts`.
4. `gameplay_developer` — calls `engine.inspect`, writes `<slug>_spec.md` via `fs.write`, runs `code.analyze`, marks task `REVIEW`.
5. `qa` — independently runs `test.run` and `code.analyze`, writes `<slug>_qa_report.md`, only marks developer task & run `COMPLETED` if QA checks pass.

## Security Model (Implemented)

- **Write Whitelist**: `config/security_policy.yaml` restricts writes to `game-workspace`, `data`, `docs/generated`.
- **Read-Only Protection**: `config` and `.git` blocked for writes; `.env`, `*.pem`, `*.key` blocked for both read and write; `..` traversal blocked by `Path.resolve()` + `relative_to()`.
- **Tool Authorization**: Per-agent `allowed_tools` checked before execution; denials logged to `tool_invocations` with `status='DENIED'`.
- **Secret Redaction**: `redact_secrets()` strips Bearer tokens, `sk-*` keys, and env secrets matching `API_KEY`, `SECRET`, `TOKEN`, `PASSWORD`.
- **Asset Immutability**: `APPROVED` assets raise `AssetGovernanceError` (HTTP `409`) on overwrite, status downgrade, or delete unless linked to an `APPROVED` row in `approvals`.
