# Decision Register

| ID | Date | Title | Status | Summary |
| --- | --- | --- | --- | --- |
| ADR-0001 | 2026-12-30 | Local-First Zero-Dependency Python Runtime + TypeScript Scaffolds | Accepted | Run core platform, orchestrator, model gateway, MCP registry, SQLite memory, and Studio HTTP/UI server using Python 3.13 stdlib + PyYAML because Node.js is absent locally. Provide full React/Vite and Fastify TypeScript scaffolds for Node 20+ environments. |
| ADR-0002 | 2026-12-30 | Deterministic Local Model Fallback | Accepted | Provide `deterministic_local` (`ngs-structured-planner-v1`) as explicit fallback provider when external endpoints return 401/unreachable, while never pretending an unavailable LLM responded. |
| ADR-0003 | 2026-12-30 | Strict Asset Immutability Governance | Accepted | Enforce versioned asset registry with SHA-256 hashes and block destructive overwrites/deletes on `APPROVED` assets unless an approved human approval record exists. |
| ADR-0004 | 2026-12-30 | Game Workspace Isolation | Accepted | Keep NGS core completely genre- and engine-agnostic. Store `MONSTERBOUND` under `game-workspace/MONSTERBOUND/` with zero game rules hardcoded in core code. |
