# NEXUS GAME STUDIO (NGS)

Autonomous, local-first multi-agent game development platform supporting the complete game production lifecycle — from concept and GDD/TDD generation through asset governance, coding, QA, and release preparation.

**`MONSTERBOUND`** is the first reference game workspace (kept cleanly separate under `game-workspace/MONSTERBOUND/` with zero game-specific rules hardcoded in the core platform).

## Environment Status (Verified)

| Component | Status | Notes |
| --- | --- | --- |
| Python | **Available** (`3.13.17`) | `C:\Users\tunga\AppData\Local\Python\pythoncore-3.13-64\python.exe` |
| Git | **Available** (`2.45.1.windows.1`) | Initialized on `main` |
| .NET SDK | **Available** (`10.0.100`) | Optional tooling |
| Node.js / npm / pnpm | **Missing** | Required to build/run `apps/api-server` (Fastify) and `apps/studio-ui` (Vite/React) natively |
| Godot Engine | **Missing** | Required for live Godot adapter execution |
| OpenAI-compatible Endpoint | **Reachable (`401 Unauthorized`)** | `http://192.168.50.222:8317/v1/models` requires an API key in `.env` |

Because Python 3.13 is available and Node.js is not yet installed in this environment, NGS includes:
- Full **Python Core Platform** (`services/agent-orchestrator/`, `services/model-gateway/`, `tools/mcp/`, `memory/`, `agents/`, `workflows/`) that runs with **Python 3.13 standard library + PyYAML**.
- Full **Built-in Studio Runner** (`scripts/start_studio.py`) serving the real REST API, SSE live event stream, and Studio Web UI using real SQLite persistence and real multi-agent execution.
- Complete **TypeScript/Node.js & React/Vite scaffolds** (`apps/api-server/`, `apps/studio-ui/`, `packages/shared-types/`) ready to build as soon as Node.js 20+ is installed.

## Quick Start (Zero Extra Dependencies)

### 1. Configure environment
Copy `.env.example` to `.env` only if you want to configure optional remote/cloud providers (e.g. `NGS_REMOTE_OPENAI_BASE_URL` and `NGS_REMOTE_OPENAI_API_KEY`). Default startup uses `deterministic_local` and requires no `.env` or API keys.

```powershell
Copy-Item .env.example .env
```

### 2. Run automated tests
```powershell
& "C:\Users\tunga\AppData\Local\Python\pythoncore-3.13-64\python.exe" -m unittest discover -s tests -v
```

### 3. Start NEXUS GAME STUDIO (API + Studio UI)
```powershell
& "C:\Users\tunga\AppData\Local\Python\pythoncore-3.13-64\python.exe" scripts/start_studio.py
```
Then open `http://127.0.0.1:8787` in your browser.

### 4. Run CLI Vertical Slice Demo
```powershell
& "C:\Users\tunga\AppData\Local\Python\pythoncore-3.13-64\python.exe" scripts/run_vertical_slice.py
```

## Repository Structure

```text
NEXUS-GAME-STUDIO/
├── apps/
│   ├── studio-ui/               # React + TypeScript + Vite Studio UI scaffold
│   └── api-server/              # Node.js + TypeScript + Fastify API scaffold
├── services/
│   ├── agent-orchestrator/      # Multi-agent DAG/state-machine runtime, workflows, checkpoints, HTTP API
│   └── model-gateway/           # Provider abstraction, routing, health checks, fallback, cost tracking
├── packages/
│   └── shared-types/            # Shared TypeScript domain contracts
├── agents/                      # Declarative agent definitions (YAML profiles & permission scopes)
├── tools/
│   ├── mcp/                     # MCP Tool Registry, permission enforcement, audit logging
│   ├── asset-tools/             # SHA-256 hashing, inspection, governance checks
│   └── validation/              # Deterministic validators & Godot adapter skeleton
├── workflows/                   # Reusable workflow & pipeline templates
├── memory/                      # Hybrid SQLite + Markdown + JSON memory subsystem
├── game-workspace/
│   └── MONSTERBOUND/            # Isolated reference game workspace
├── docs/                        # Architecture, ADRs, implementation status, operations, agent specs
├── config/                      # Externalized model profiles, policies, and permission matrices
├── scripts/                     # Local startup & verification scripts
├── tests/                       # Unit & integration test suite
└── .github/workflows/           # CI workflow configuration
```

## Safety & Governance

- Agents are read-only outside explicitly whitelisted workspace paths.
- `APPROVED` assets cannot be overwritten or deleted without an explicit human approval record.
- API keys are read strictly from environment variables and redacted from logs and API responses.
- Protected branch merges, destructive DB operations, and release publishing require human approval.

See [docs/implementation/IMPLEMENTATION_STATUS.md](docs/implementation/IMPLEMENTATION_STATUS.md) for current phase status and verified capabilities.
