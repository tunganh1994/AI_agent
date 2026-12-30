# Graphics QA Specification — Phase G0

## 1. Independence Rule

- The **Art QA Agent** must be independent from the agent that generated the candidate asset (`author_agent != qa_agent`).
- When no `VisionQAProvider` is available, `VisionQAProvider.inspect()` returns `passed=None` and `available=False` — it **never** fakes a `PASS` or `FAIL` verdict.

## 2. Tier 1 — Deterministic Automated Checks (Zero LLM Cost)

Planned checks executed before any vision model call:
1. Valid stable ID (`validate_stable_id()`).
2. File exists, non-empty, valid SHA-256 digest matching metadata.
3. Allowed file format (e.g., `.png` for sprites, `.webp` for concepts, `.glb`/`.gltf` for stylized 3D env props).
4. Exact dimensions and aspect ratio match specification.
5. Alpha channel / transparency validation for 2D character/creature sprites.
6. Naming & folder placement matches canonical workspace paths (no overwrite of `APPROVED`).

## 3. Tier 2 — Vision-Based Style & Quality Checks (Optional `VisionQAProvider`)

When a verified local or cloud vision model is configured:
- Matches **Cute Stylized Anime Fantasy** aesthetic.
- Clean **Cel Shading** (consistent shadow bands, no noisy photorealism).
- Compatible with **HD-2D** presentation (2D sprite readability against stylized 3D environments).
- Consistent proportions, palette, and silhouette vs `character_master` / `environment_master` references (once imported).
- Zero watermarks, text artifacts, cropped limbs, or background halos.

## 4. Verdicts

- `PASS`: All required Tier 1 checks pass and required Tier 2 / human style checks show no blocking defects.
- `NEEDS_REVISION`: Minor fixable issues (palette drift, halo, cropping) — routed back for a new versioned candidate.
- `FAIL`: Major defect (wrong character, missing transparency, watermark, unreadable silhouette) — rejected with mandatory `rejection_reason`.
