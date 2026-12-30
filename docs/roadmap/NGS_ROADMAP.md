# NEXUS GAME STUDIO — Redesigned 7-Phase Roadmap (Local-First)

Updated: `2026-12-30`
Scope: **Autonomous Game Development Only** · Target Hardware: Windows 11 Pro, 16 GB RAM, GTX 1650 (4 GB VRAM), 500 GB External SSD, Python 3.13

```mermaid
flowchart LR
    P0["Phase 0: Foundation & Env"] --> P1["Phase 1: Independent Model Infra"]
    P1 --> P2["Phase 2: Autonomous Agent Runtime"]
    P2 --> P3["Phase 3: Multi-Agent Collaboration"]
    P3 --> P4["Phase 4: Game Dev Toolchain"]
    P4 --> P5["Phase 5: Game Knowledge & Memory"]
    P5 --> P6["Phase 6: Autonomous Game Studio"]
```

---

## Phase 0: Foundation & Environment *(Current Status: **Completed** on `develop`)*

- **Objective**: Establish reproducible local-first repository, isolated Python 3.13 `.venv`, SQLite store, security policy, PowerShell ops scripts, CI workflow, and isolated `game-workspace/MONSTERBOUND/`.
- **Architecture Changes**: Six-layer target architecture documented; `192.168.50.222:8317` demoted from assumed primary dependency to optional remote profile.
- **Implementation Tasks**: Completed (repo layout, `.venv`, `requirements-core.txt`, `scripts/*.ps1`, `config/*.yaml`, `docs/architecture/*`).
- **Dependencies**: Python 3.13.17, Git 2.45+, PyYAML.
- **Acceptance Criteria**: Single-command start (`scripts/start_ngs.ps1`), health check reports real DB/service status, clean stop, `.env` never committed.
- **Tests**: 11/11 unit & integration tests passing in `.venv`; PS script E2E verified (`setup -> start -> health_check -> stop`).
- **Risks**: Windows PowerShell `Restricted` policy requires `-ExecutionPolicy Bypass`; `C:` drive has 48.69 GB free (store future models/builds on external SSD).
- **Deliverables**: Working localhost runtime at `http://127.0.0.1:8787`, docs, CI workflow.

---

## Phase 1: Independent Model Infrastructure *(Status: **Partially Implemented — Benchmark Pending**)*

- **Objective**: Decouple NGS completely from any single remote endpoint or cloud vendor and benchmark lightweight local inference on GTX 1650 (4 GB VRAM).
- **Architecture Changes**:
  - Formalize `execution_mode` taxonomy: `local_inference`, `remote_self_hosted`, `cloud_api`, `deterministic_fallback`.
  - Demote `192.168.50.222:8317` to `optional_remote_openai_compatible` in `config/models.yaml` and `.env.example`.
  - Add capability verification state (`unverified` | `benchmarked_local` | `verified_remote`) per model.
- **Implementation Tasks**:
  1. Benchmark `llama-server` vs `Ollama` using a Tier-A (`1.5B–3B Q4_K_M`) and Tier-B (`7B Q4_K_M`) model stored on the external 500 GB SSD.
  2. Add `local_inference` provider adapter in `services/model-gateway/`.
  3. Add authenticated capability probes for `chat`, `coding`, `vision`, and `image_generation`.
  4. Add optional `anthropic` and `gemini` HTTP adapters (only invoked if keys are set).
- **Dependencies**: Phase 0; human decision on local runtime choice & external SSD path; optional API keys for remote/cloud testing.
- **Acceptance Criteria**:
  - At least one local model completes the 5-prompt game-dev benchmark within `<= 3.8 GB` VRAM and `<= 12 GB` RAM — **or** documented fallback routing keeps NGS 100% functional without remote endpoints.
  - Chat requests can never route to image-only models.
  - Zero fabricated LLM claims when fallback runs.
- **Tests**: Capability mismatch rejection, timeout/401/unreachable handling, secret redaction, cost tracking, benchmark report validation.
- **Risks**: 4 GB VRAM limits local reasoning quality and makes local high-res image generation impractical.
- **Deliverables**: Benchmark report, updated `config/models.yaml`, `local_inference` adapter, verified capability probe CLI.

---

## Phase 2: Autonomous Agent Runtime *(Status: **Core Slice Implemented**)*

- **Objective**: Turn the vertical slice runner into a general, model-independent autonomous agent execution runtime with tool-calling, timeout, trace, and recovery.
- **Architecture Changes**:
  - Extract `ExecutionTrace`, `ToolCallingLoop`, and `TimeoutGuard` from `AgentOrchestrator`.
  - Support structured tool-call JSON validation (deterministic repair/retry capped by `max_retries`).
- **Implementation Tasks**:
  1. Enforce per-step execution timeout (`timeout_seconds`).
  2. Add step-level JSON schema validation for agent outputs.
  3. Extend `resume_run(run_id)` to support resuming from failed/partial tool-call steps (with API + UI button).
  4. Add `GET /api/events/stream` (SSE) for real-time execution traces in the Studio UI.
- **Dependencies**: Phase 1 (at least one verified inference backend or deterministic test harness).
- **Acceptance Criteria**: Interrupted runs resume cleanly without duplicating completed artifacts; timed-out or exhausted tasks transition to `FAILED` explicitly.
- **Tests**: Crash/resume mid-run, timeout enforcement, invalid JSON tool-call retry, duplicate run `409`, dependency block `409`.
- **Risks**: Infinite tool-call loops on small local models — mitigated via strict step cap, retry cap, and deterministic validator.
- **Deliverables**: General `AgentRuntime`, SSE event stream, trace viewer in Studio UI.

---

## Phase 3: Multi-Agent Collaboration *(Status: **Sequential Slice Done; Parallel DAG Pending**)*

- **Objective**: Enable true collaborative workflows where independent specialists execute concurrently and hand off typed artifacts to an independent QA agent.
- **Architecture Changes**:
  - Replace hardcoded 5-stage sequence in `orchestrator.py` with a data-driven **DAG Task Scheduler** reading workflow definitions (`workflows/*.yaml`).
  - Support typed `HandoffEnvelope` (`from_agent`, `to_agent`, `artifact_ids`, `acceptance_criteria`, `summary`).
- **Implementation Tasks**:
  1. Implement `TaskScheduler` with topological sort, cycle detection, and bounded concurrency (`ThreadPoolExecutor` / `asyncio`).
  2. Enable parallel fan-out for `game_designer`, `narrative_designer`, and `researcher`.
  3. Enforce independent QA gate (`qa.can_approve_own_work == false`, separate `reviewer_agent != author_agent`).
  4. Add structured rejection/revision loop back to author agent (max 2 revisions, then escalate to human approval).
- **Dependencies**: Phase 2 runtime & handoff schemas.
- **Acceptance Criteria**: Parallel DAG executes independent tasks concurrently, detects dependency cycles, handles QA rejection -> revision -> re-QA -> approval flow.
- **Tests**: Cycle detection, parallel execution ordering, QA rejection loop cap, escalation to `APPROVAL_REQUIRED`.
- **Risks**: Concurrent SQLite writes — mitigated via existing `threading.RLock()` + WAL mode.
- **Deliverables**: `TaskScheduler`, YAML-driven workflows, handoff trace view.

---

## Phase 4: Game Development Toolchain *(Status: **Planned / Stubs Ready**)*

- **Objective**: Give agents real, safe game-development tools centered on Godot 4.x (while preserving engine-agnostic adapter interfaces).
- **Architecture Changes**: Add `GodotCLIAdapter`, `AllowlistedProcessRunner`, `GitBranchTools`, `AssetValidator`, and `WebResearchTool` behind `MCPToolRegistry`.
- **Implementation Tasks**:
  1. Install Godot 4.x (optional human/winget approval) and implement `godot.validate_project`, `godot.run_tests`, `godot.capture_screenshot`.
  2. Implement `fs.patch` (diff-based edits) and `process.run` (allowlisted binaries only, timeout, locked cwd).
  3. Implement `git.branch_create` (`agent/*`), `git.diff`, `git.commit` (no force-push, no `main` write).
  4. Add image dimension/format/watermark checks in `asset.validate_image`.
  5. Implement read-only `web.fetch_doc` with source citations.
- **Dependencies**: Phase 3 scheduler; optional Godot 4.x binary for live engine tests.
- **Acceptance Criteria**: An agent can create an `agent/*` branch, edit a GDScript file via `fs.patch`, run automated tests, capture/validate artifacts, and emit real pass/fail evidence.
- **Tests**: Blocked shell command rejection, blocked `main` commit, diff patch integrity, asset validation checks, Godot headless mock/live tests.
- **Risks**: Arbitrary command execution — mitigated via strict binary allowlist and human approval gates.
- **Deliverables**: Complete game-dev MCP toolset, Godot adapter, asset QA validator.

---

## Phase 5: Game Knowledge & Memory *(Status: **SQLite Core Implemented**)*

- **Objective**: Give agents fast, compact, versioned project/GDD/TDD/asset knowledge without stuffing entire histories into small local model context windows.
- **Architecture Changes**:
  - Add SQLite **FTS5** full-text search index over `memory_entries`, `artifacts`, and workspace Markdown docs (zero ML dependencies).
  - Add context packer honoring per-model token budgets.
- **Implementation Tasks**:
  1. Implement `KnowledgeIndex` (SQLite FTS5) indexing `docs/`, `game-workspace/*/docs/`, and approved artifacts.
  2. Implement token-budgeted context selector (relevant snippets + SHA-256 references only).
  3. Add lesson-learned promotion from QA failures into `agent` memory scope.
  4. Optional later: lightweight local embeddings via ONNX Runtime if FTS5 recall proves insufficient.
- **Dependencies**: Phase 2–4 artifacts.
- **Acceptance Criteria**: Relevant GDD/TDD/asset entries retrieved in `< 50 ms` with strict token-budget caps; no cross-project memory leakage.
- **Tests**: Cross-project isolation, FTS5 relevance, token budget truncation, Markdown sync.
- **Risks**: Stale index after manual file edits — mitigated by hash check / incremental re-index.
- **Deliverables**: `KnowledgeIndex`, context packer, Memory Explorer search UI.

---

## Phase 6: Autonomous Game Studio *(Status: **Future**)*

- **Objective**: Deliver a persistent, observable, human-governed game studio capable of executing multi-step production milestones across `MONSTERBOUND` and future game projects.
- **Architecture Changes**:
  - Add optional authenticated API mode before any LAN/Tailscale access.
  - Add React + TypeScript + Vite UI migration (once Node.js 20+ is installed) replacing `studio_ui.html` only when feature parity is reached.
  - Add milestone scheduler and release-preparation workflow (never auto-publish).
- **Implementation Tasks**:
  1. Complete `MONSTERBOUND` end-to-end milestone run (GDD -> TDD -> GDScript module -> automated test -> QA -> human approval -> release checklist).
  2. Add bearer-token auth + audit dashboard for non-localhost access if ever requested.
  3. Gradually migrate Studio UI to `apps/studio-ui/` (single API contract, no competing backends).
  4. Add cost, latency, local-vs-remote usage ratio, and quality analytics.
- **Dependencies**: Phases 0–5 verified; Node.js 20+ for React/Vite migration.
- **Acceptance Criteria**: Repeatable multi-step milestone execution with human approval gates, complete audit logs, zero secret leakage, and progressive reduction in external API dependency.
- **Tests**: Full E2E milestone test, auth/security penetration checks, backup/restore drill.
- **Risks**: Scope creep and competing UI/API maintenance — mitigated by keeping a single canonical backend and strict phase gates.
- **Deliverables**: Production-grade NGS Studio, `MONSTERBOUND` reference workflow report, operations runbook.
