# MCP Tool Layer Architecture

## Design

Every tool exposed to NGS agents is registered in `tools/mcp/ngs_mcp/registry.py` with:
- `name` and `category`
- `description`
- `input_schema` and `output_schema`
- `risk_level` (`low`, `medium`, `high`, `critical`)
- `timeout_seconds`
- `available` status

## Enforcement

1. Agents may only invoke tools explicitly listed in their `allowed_tools` profile (`agents/catalog.yaml`).
2. Filesystem tools enforce the path whitelist from `config/security_policy.yaml` and reject path traversal or sensitive files (`.env`, `*.pem`, `*.key`).
3. Every invocation (success, denied, or failure) is recorded in the SQLite `tool_invocations` audit table.
