# NEXUS GAME STUDIO — Target Architecture (6-Layer Local-First Design)

Status: **Target Architecture (Reassessed `2026-12-30`)**
Scope: **Autonomous Game Development Only**
Target Hardware Baseline: Windows 11 Pro · 16 GB RAM · NVIDIA GeForce GTX 1650 (4 GB VRAM) · 500 GB External SSD · Python 3.13

## Strategic Principles

1. **Local-First & Model-Independent**: NGS is a game-development platform with an internal intelligence architecture — **not** a thin wrapper around OpenAI, Anthropic, Gemini, or any single remote host (such as `192.168.50.222:8317`).
2. **Progressive Local Autonomy**: Local small models (SLMs) and deterministic tools handle routine planning, classification, validation, and code helpers first; optional self-hosted remote or cloud models handle high-complexity reasoning only when configured and approved.
3. **Honest Execution Provenance**: Every execution records `provider`, `model`, `execution_mode` (`local_inference` | `remote_self_hosted` | `cloud_api` | `deterministic_fallback`), `fallback_used`, and `validation_result`. Deterministic fallback is **never** reported as LLM reasoning.
4. **Evidence-Based QA & Governance**: No agent may approve its own output; approved assets are immutable; all tool calls are permission-checked and audited.

## Six-Layer Target Architecture

```mermaid
flowchart TD
    subgraph L1["1. Studio Interface Layer"]
        UI["Built-in Studio Web UI (current) -> React/Vite (future)"]
        CLI["CLI & PowerShell Ops Scripts"]
    end

    subgraph L2["2. Agent Intelligence & Orchestration Layer"]
        ORCH["Workflow Engine / DAG Scheduler"]
        AGENTS["Hierarchical Agents (Director, Architect, Producer, Designer, Dev, Artist, QA, Research)"]
        CKPT["Checkpoint, Resume, Bounded Retry & Timeout"]
    end

    subgraph L3["3. Model Intelligence Layer"]
        ROUTER["Capability Router & Policy Engine"]
        REG["Verified Capability Registry (text, coding, vision, image)"]
        LOCAL["Local Inference Adapter (Ollama / llama.cpp GGUF - optional, benchmarked)"]
        REM["Remote Self-Hosted Adapter (OpenAI-compatible - optional)"]
        CLOUD["Cloud Provider Adapters (OpenAI / Anthropic / Gemini - optional)"]
        DET["Deterministic Local Fallback (labeled explicitly)"]
    end

    subgraph L4["4. Tool Execution Runtime"]
        MCP["MCP Tool Registry & Wire Transport"]
        FS["Scoped Filesystem & Git"]
        PROC["Sandboxed Terminal / Process Runner"]
        GODOT["Godot CLI Adapter (Build / Test / Screenshot)"]
        ASSET["Asset Pipeline & Image Validators"]
        WEB["Web Research / Docs Fetcher"]
    end

    subgraph L5["5. Memory & Knowledge Layer"]
        SQL["SQLite State, Audit, Usage & Checkpoints"]
        ART["Versioned Artifacts & Asset Registry (SHA-256)"]
        KB["Project / Game Design / Engine Knowledge Base (Markdown + JSON + Retrieval)"]
    end

    subgraph L6["6. Security & Governance Layer"]
        PERM["Least-Privilege Permission Matrix & Path Whitelist"]
        SEC["Secret Isolation & Redaction (.env only)"]
        APPR["Human Approval Queue & Asset Immutability"]
        GITP["Branch Protection (main protected, agent/* isolated)"]
    end

    L1 --> L2
    L2 --> L3
    L2 --> L4
    L2 --> L5
    L3 --> ROUTER
    ROUTER --> REG
    REG --> LOCAL
    REG --> REM
    REG --> CLOUD
    REG --> DET
    L4 --> L5
    L6 -.->|"enforces"| L2
    L6 -.->|"enforces"| L3
    L6 -.->|"enforces"| L4
    L6 -.->|"enforces"| L5
```

## Migration Plan (Current Implementation -> Target Architecture)

| Layer | Current Implemented State (on `develop`) | Gap to Target | Migration Step (Non-Destructive) |
| --- | --- | --- | --- |
| **1. Studio Interface** | `studio_ui.html` (12 live tabs) + `ngs_server.py` REST API; TS/Vite manifest scaffold only | No SSE live stream; no React/Vite UI build (Node.js missing) | Keep `studio_ui.html` running; add `GET /api/events/stream` SSE; migrate UI only after Node.js 20+ is installed |
| **2. Agent Intelligence & Orchestration** | Sequential 5-stage vertical slice (`Director -> Architect -> Producer -> Developer -> QA`), `resume_run()`, duplicate guard, bounded retries, dependency checks | No parallel DAG fan-out; no step timeout enforcement; no structured LLM tool-calling loop | Extract reusable `TaskScheduler` + `ToolCallingLoop` around existing `AgentOrchestrator` without breaking current tests |
| **3. Model Intelligence** | `ModelGateway` with `select_model()` capability guard, OpenAI-compatible HTTP client, secret redaction, cost tracking, explicit `deterministic_fallback` | No local inference adapter (llama.cpp/Ollama); `192.168.50.222:8317` still listed as default profile in `.env.example` & `config/models.yaml`; no runtime capability probe for chat vs image | Demote `192.168.50.222:8317` to `optional_remote_openai_compatible`; add `local_inference` provider adapter after benchmark approval |
| **4. Tool Execution Runtime** | In-process `MCPToolRegistry` (13 tools: FS, Git status, code analyze, memory, asset inspect/register, engine inspect stub, `test.run`, `image.generate` stub) | No scoped shell/process runner; no Godot CLI runner; no real asset image validation; no web research tool; no MCP stdio/SSE transport | Add tools incrementally behind existing `MCPToolRegistry` permission & audit gate |
| **5. Memory & Knowledge** | SQLite 12-table `MemoryStore` + SHA-256 artifact/asset registry | No semantic/keyword knowledge retrieval index; no Markdown-to-DB sync; no context summarization | Add FTS5 full-text search table in SQLite first (zero extra ML deps) before considering embeddings |
| **6. Security & Governance** | Path whitelist, secret redaction, `APPROVED` asset immutability (HTTP `409`), approval queue, localhost bind (`127.0.0.1:8787`) | No API auth token for non-localhost use; no automated Git branch-guard hook | Keep `127.0.0.1` binding mandatory; add optional bearer token middleware before any LAN/Tailscale exposure |
