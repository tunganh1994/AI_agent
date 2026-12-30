# Graphics QA Specification — Phase G0

## 1. Independence Rule

- The **Art QA Agent** must be independent from the agent that generated the candidate asset (`author_agent != qa_agent`).
- When no `VisionQAProvider` is available, `VisionQAProvider.inspect()` returns `passed=None` and `available=False` — it **never** fakes a `PASS` or `FAIL` verdict.

## 2. Tier 1 — Deterministic Automated Checks (Implemented in G1, Zero LLM Cost)

Implemented in `tools/asset-tools/ngs_graphics/asset_tools.py` and exposed via `MCPToolRegistry`:
1. Valid stable ID (`validate_stable_id()`) and filename (`asset.validate_naming`).
2. File exists, non-empty, valid SHA-256 digest (`inspect_image()` / `asset.validate_image`).
3. Validated image format: `PNG`, `JPEG`, `WEBP` (magic bytes & header structure; detects corrupted/truncated files).
4. Exact dimensions, aspect ratio, and container-level alpha channel detection (`has_alpha`).
5. Duplicate file detection by SHA-256 (`detect_duplicates()` / `asset.check_duplicates`).
6. Canonical directory structure check (`approved`, `concept`, `review`, `rejected`).
7. Mandatory reference integrity gate (`ref.validate_mandatory`).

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
