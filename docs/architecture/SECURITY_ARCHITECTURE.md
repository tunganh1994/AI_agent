# Security & Governance Architecture

## Principles

1. **Least Privilege**: Agents only receive tools and workspace paths explicitly granted in their profile.
2. **Read-Only Outside Whitelist**: Writes are restricted to whitelisted workspace roots (`game-workspace`, `docs/generated`); `data` holds the NGS database and login token, and file tools can neither read nor write it. Path traversal (`..`) and sensitive filenames (`.env`, `*.pem`, `*.key`) are blocked.
3. **Secret Isolation**: API keys are resolved only from environment variables. Keys are never returned in REST responses, SSE events, or logs.
4. **Asset Immutability**: Assets in `APPROVED` state cannot be overwritten or deleted unless an approved human approval record is explicitly supplied. Assets cannot be registered as `APPROVED`: promotion needs `qa_status` `PASS` plus an approval. Each approval is single-use and valid only for its own asset, version, file content (SHA-256), and action (`approve_asset`, `overwrite_approved_asset`, `delete_approved_asset`).
5. **Approval Queue**: Protected branch merges, approved asset mutations, release publishing, credential changes, and destructive DB operations create `APPROVAL_REQUIRED` records rather than executing automatically.
6. **Local API**: Every `/api/*` route except `/api/health` and `/api/login` needs the token in `data/auth_token` (generated on first start; delete the file and restart to rotate it), sent as `Authorization: Bearer <token>` or through the Studio login cookie. The server also only answers to local hostnames (plus `NGS_ALLOWED_HOSTS`) and rejects requests whose `Origin` is another site. *Limit*: any program running under the same Windows user can read the token file or the database directly, so this separates NGS agents, websites, and other machines from the owner, not malware on the owner's account. Traffic is plain HTTP.
7. **Git Branch Governance**: Protected branches (`main`, `master`, `release`) must never be force-pushed or overwritten by agents. Work occurs on `agent/*` or `feature/*` branches.
   - Recommended GitHub Branch Ruleset for `main`: require PR + 1 review, block force pushes, block deletions, require CI status checks (`tests`).
   - *External status*: No authenticated GitHub remote/CLI session is configured in this local workspace, so branch rulesets are documented here rather than applied remotely.
