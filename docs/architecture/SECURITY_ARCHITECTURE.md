# Security & Governance Architecture

## Principles

1. **Least Privilege**: Agents only receive tools and workspace paths explicitly granted in their profile.
2. **Read-Only Outside Whitelist**: Writes are restricted to whitelisted workspace roots (`game-workspace`, `data`, `docs/generated`). Path traversal (`..`) and sensitive filenames (`.env`, `*.pem`, `*.key`) are blocked.
3. **Secret Isolation**: API keys are resolved only from environment variables. Keys are never returned in REST responses, SSE events, or logs.
4. **Asset Immutability**: Assets in `APPROVED` state cannot be overwritten or deleted unless an approved human approval record is explicitly supplied.
5. **Approval Queue**: Protected branch merges, approved asset mutations, release publishing, credential changes, and destructive DB operations create `APPROVAL_REQUIRED` records rather than executing automatically.
6. **Git Branch Governance**: Protected branches (`main`, `master`, `release`) must never be force-pushed or overwritten by agents. Work occurs on `agent/*` or `feature/*` branches.
   - Recommended GitHub Branch Ruleset for `main`: require PR + 1 review, block force pushes, block deletions, require CI status checks (`tests`).
   - *External status*: No authenticated GitHub remote/CLI session is configured in this local workspace, so branch rulesets are documented here rather than applied remotely.
