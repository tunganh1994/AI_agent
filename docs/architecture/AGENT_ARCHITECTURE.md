# Agent Architecture — NEXUS GAME STUDIO

## Hierarchical Organization

NGS uses a bounded, explicit hierarchical workflow instead of uncontrolled recursive agent chat:

```text
USER REQUEST
  -> DIRECTOR (interprets goal, creates run, delegates)
  -> ARCHITECT (technical design, feasibility, architecture plan)
  -> PRODUCER (task breakdown, dependencies, assignments)
  -> SPECIALIZED AGENTS (Developer, Game Designer, Narrative, Creative, Research)
  -> QA (independent validation — never self-approved by producer)
  -> HUMAN APPROVAL (when policy requires it)
  -> INTEGRATION & COMPLETION REPORT
```

## Agent Roles

| Agent ID | Role | Primary Responsibility |
| --- | --- | --- |
| `director` | Director | Orchestration, goal framing, delegation, escalation |
| `architect` | Architect | System architecture, GDD/TDD design, feasibility, ADRs |
| `producer` | Producer | WBS, task scheduling, dependencies, tracking |
| `game_designer` | Game Designer | Core loop, mechanics, balance, level/system design |
| `narrative_designer` | Narrative Designer | Worldbuilding, lore, characters, quests, dialogue |
| `gameplay_developer` | Gameplay Developer | Gameplay implementation, integration, tests |
| `qa` | QA Engineer | Independent code/artifact/asset validation & defect reports |
| `researcher` | Researcher | Technology/engine research with explicit fact vs assumption separation |
| `concept_artist` | Concept Artist | Visual concept specs and style consistency |

## Loop Prevention & Safety

- Maximum retry count per task (`max_retries`, default `2`).
- Deterministic task states: `CREATED`, `PLANNED`, `READY`, `RUNNING`, `BLOCKED`, `REVIEW`, `APPROVAL_REQUIRED`, `COMPLETED`, `FAILED`, `CANCELLED`.
- Independent QA gate: QA runs separately from the agent that generated the artifact.
- Tool permissions strictly scoped per agent profile in `agents/*.yaml`.
