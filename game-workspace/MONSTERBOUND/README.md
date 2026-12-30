# MONSTERBOUND — Reference Game Workspace

This directory is the isolated reference workspace for **MONSTERBOUND**, managed by NEXUS GAME STUDIO (NGS).

- Core NGS platform code does **not** hardcode any MONSTERBOUND gameplay rules.
- All approved production assets must follow NGS Asset Governance (stable ID, version, SHA-256 hash, immutability once `APPROVED`).
- Generated code, docs, and assets produced by agents are stored inside `game-workspace/MONSTERBOUND/` on authorized branches.

## Structure

- `docs/` — Game Concept, GDD, TDD, Visual Style Guide, ADRs
- `assets/` — Versioned source & production assets + metadata
- `src/` — Game implementation source code
- `tests/` — Automated game tests
- `builds/` — Release artifacts (never auto-published)
