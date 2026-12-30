# Tool Execution Runtime Architecture

Status: **Target Architecture + Current Inventory (`2026-12-30`)**

## Principle

Autonomous game development requires **real deterministic tools**, not just text generation. Every tool runs through the central `MCPToolRegistry` with:
- Explicit input/output schema
- Risk classification (`low`, `medium`, `high`, `critical`)
- Timeout enforcement
- Per-agent permission check (`agents/catalog.yaml`)
- Workspace path whitelist (`config/security_policy.yaml`)
- Human approval gate for destructive or irreversible operations
- Full SQLite audit trail (`tool_invocations` table)

## Game-Development Tool Categories

| Category | Current Status (`tools/mcp/ngs_mcp/registry.py`) | Target Capabilities |
| --- | --- | --- |
| **Filesystem** | **Implemented**: `fs.list`, `fs.read`, `fs.write` (whitelist + traversal + secret block) | Add `fs.patch` (diff-based edits to save tokens & prevent accidental overwrites) |
| **Git** | **Partial**: `git.status` (read-only) | Add `git.branch_create` (`agent/*` only), `git.diff`, `git.commit` (never force-push or direct `main` write) |
| **Terminal / Process** | **Not implemented** | Add allowlisted command runner (`process.run`) with timeout, cwd locked to `game-workspace/`, no shell injection |
| **Godot CLI** | **Stub**: `engine.inspect` (checks `project.godot` & `godot` binary on PATH) | Add `godot.validate_project`, `godot.run_tests`, `godot.export_preview`, `godot.capture_screenshot` (requires Godot 4.x) |
| **Build & Automated Testing** | **Partial**: `test.run` (non-empty, min length, no `sk-` leak) | Add `test.unittest` (runs Python/Godot test suites inside workspace & captures structured pass/fail evidence) |
| **Asset Pipeline** | **Partial**: `asset.inspect`, `asset.register` (SHA-256 + immutability); `image.generate` stub (`available: false`) | Add `asset.validate_image` (dimensions, alpha, format, watermark check), `asset.create_version`, verified image provider hook |
| **Browser & Web Research** | **Not implemented** | Add read-only `web.fetch_doc` with domain allowlist and source-citation enforcement |
| **MCP Integration** | **In-process registry implemented** | Add optional MCP stdio/SSE wire transport so external MCP servers can plug in cleanly |

## Execution Safety Gate Flow

```mermaid
flowchart LR
    REQ["Agent Tool Call Request"] --> REG["Tool Registered & Available?"]
    REG -- No --> DENY1["Log DENIED / UNAVAILABLE"]
    REG -- Yes --> PERM["Agent Allowed?"]
    PERM -- No --> DENY2["Log DENIED (PermissionError)"]
    PERM -- Yes --> PATH["Path Inside Whitelist & Not Secret?"]
    PATH -- No --> DENY3["Log DENIED (SecurityError)"]
    PATH -- Yes --> RISK{"Requires Human Approval?"}
    RISK -- Yes --> APPR["Create PENDING Approval & Pause"]
    RISK -- No --> EXEC["Execute with Timeout"]
    EXEC --> AUDIT["Record Input/Output/Duration in SQLite"]
```
