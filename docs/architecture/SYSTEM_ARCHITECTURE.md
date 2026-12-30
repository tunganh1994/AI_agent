# System Architecture — NEXUS GAME STUDIO (NGS)

## Overview

NEXUS GAME STUDIO is a local-first, modular, multi-agent game development platform designed to be **reusable across game genres and engines**. Game projects (starting with `MONSTERBOUND`) live in isolated workspaces under `game-workspace/` and contain no hardcoded logic inside the NGS core.

## Layered Architecture

```mermaid
flowchart TD
    UI["Studio UI (Built-in Web UI + React/Vite Scaffold)"]
    API["Application API (Python HTTP Server + Fastify Scaffold)"]
    ORCH["Agent Orchestrator (Workflow Engine + LangGraph Adapter)"]
    MGW["Model Gateway (Provider Abstraction, Routing, Health, Cost)"]
    MCP["MCP Tool Layer (Registry, Permission Matrix, Audit Log)"]
    MEM["Hybrid Memory (SQLite + Markdown + JSON + Asset Registry)"]
    ENG["Engine Adapters (Godot, Unity, Unreal)"]
    WS["Game Workspaces (game-workspace/MONSTERBOUND/)"]

    UI -->|"REST + SSE"| API
    API --> ORCH
    API --> MEM
    ORCH --> MGW
    ORCH --> MCP
    ORCH --> MEM
    MCP --> WS
    MCP --> ENG
```

## Runtime Layers

1. **Frontend – Studio UI**
   - Built-in live web UI served directly by `scripts/start_studio.py` using real REST + Server-Sent Events (SSE) data.
   - `apps/studio-ui/` provides the React + TypeScript + Vite scaffold targeting the exact same API contract once Node.js 20+ is installed.
2. **Backend – Application API**
   - `services/agent-orchestrator/ngs_server.py` serves the REST + SSE API using Python standard library (`ThreadingHTTPServer`) with zero external dependencies.
   - `apps/api-server/` provides the Fastify + TypeScript scaffold for Node.js deployments.
3. **Agent Orchestrator**
   - Explicit finite state machine and DAG task scheduler in `services/agent-orchestrator/ngs_orchestrator/`.
   - Supports hierarchical delegation: `Director -> Architect -> Producer -> Specialized Agents -> QA -> Approval/Integration`.
   - Every execution tracks `execution_id`, `project_id`, `task_id`, `agent_id`, `state`, inputs/outputs, tool history, retry count, token usage, and timestamps.
   - Persists checkpoints in SQLite for restart/resume safety and loop prevention.
4. **Model Gateway**
   - Independent service package in `services/model-gateway/ngs_gateway/`.
   - Supports OpenAI-compatible HTTP endpoints (including `http://192.168.50.222:8317/v1`), OpenAI, Anthropic, Gemini, and deterministic local fallback (`ngs-structured-planner-v1`).
   - Enforces externalized configuration (`config/models.yaml`), env-based secret lookup, secret redaction, timeout/retry policies, provider health checks, token tracking, and cost estimation.
5. **MCP Tool Layer**
   - Registry in `tools/mcp/ngs_mcp/`.
   - Enforces per-agent tool permissions, workspace path whitelisting, risk classification, timeouts, and full invocation audit logging.
6. **Memory & Asset Governance**
   - SQLite database (`memory/ngs_memory/`) separating Project, Agent, Task, and Asset memory plus approvals, events, checkpoints, and tool audit logs.
   - Strict asset governance (`CONCEPT`, `IN_PROGRESS`, `REVIEW`, `APPROVED`, `REJECTED`, `DEPRECATED`) with SHA-256 verification and immutability checks on `APPROVED` assets.
