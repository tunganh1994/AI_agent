# Next Actions Roadmap

Report Date: `2026-12-30` (Aligned with 7-Phase Local-First Roadmap)

## Unresolved Architecture Decisions (Need Explicit Alignment Before Implementation)

1. **Local Inference Runtime Choice**: `llama.cpp` (`llama-server`, lighter + exact VRAM layer control) vs `Ollama` (simpler DX) for the 16 GB RAM / GTX 1650 4 GB VRAM benchmark.
2. **External 500 GB SSD Path**: Exact drive letter/folder to store benchmarked local models and Godot build caches so `C:` (48.69 GB free) stays clear.
3. **Role of `192.168.50.222:8317`**: Confirm whether this optional remote self-hosted endpoint should remain configured in `config/models.yaml` as an optional profile (and provide `NGS_MODEL_API_KEY` only if you want to verify its models/capabilities).
4. **Godot 4.x Installation**: Confirm whether to install Godot 4.x on this laptop now for Phase 4 CLI integration.
5. **Node.js 20+ Timing**: Keep Python built-in Studio UI as the single active UI until Phase 6, or install Node.js 20+ earlier for React/Vite migration.

## Immediate Next Actions

1. **Review Architecture Reassessment Docs on `develop`**:
   - [NGS_TARGET_ARCHITECTURE.md](../architecture/NGS_TARGET_ARCHITECTURE.md)
   - [MODEL_INDEPENDENCE_STRATEGY.md](../architecture/MODEL_INDEPENDENCE_STRATEGY.md)
   - [TOOL_EXECUTION_ARCHITECTURE.md](../architecture/TOOL_EXECUTION_ARCHITECTURE.md)
   - [NGS_ROADMAP.md](../roadmap/NGS_ROADMAP.md)
2. **Phase 1 — Demote `192.168.50.222:8317` in Config & Run Local Model Benchmark**: Once decisions #1 and #2 are confirmed, benchmark 1 Tier-A (`~3B Q4_K_M`) and 1 Tier-B (`~7B Q4_K_M`) model against the 5 NGS prompts before integrating into `ModelGateway`.
3. **Phase 2 — Runtime Hardening**: Add per-step timeouts, JSON schema output validation, and SSE live event stream (`GET /api/events/stream`).
4. **Phase 3 — Parallel DAG Scheduler**: Replace hardcoded 5-stage sequence in `orchestrator.py` with YAML-driven DAG scheduling + QA rejection/revision loop.
5. **Phase 4 — Game Dev Toolchain**: Add `fs.patch`, allowlisted `process.run`, `git.branch_create`/`diff`/`commit`, `asset.validate_image`, and Godot CLI adapter.
6. **Phase 5 — Knowledge Index**: Add SQLite FTS5 search + token-budgeted context packer.
7. **GitHub Governance**: Protect `main` branch on GitHub (require PR review + `python-tests` CI check).
