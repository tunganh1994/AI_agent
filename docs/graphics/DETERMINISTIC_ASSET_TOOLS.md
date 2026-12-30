# Deterministic Asset Tools Specification (Phase G1)

Implementation: `tools/asset-tools/ngs_graphics/asset_tools.py`
Runtime: **Pure Python 3.13 stdlib** (zero Pillow/OpenCV/ML dependencies).

## Implemented Tools & Error Codes

| Function | MCP Tool Name | Capabilities | Structured Error Codes |
| --- | --- | --- | --- |
| `inspect_image(path)` | `asset.validate_image` | Validates PNG, JPEG, WebP magic bytes & headers; extracts `width`, `height`, `aspect_ratio`, `has_alpha`, `sha256`, and best-effort PNG palette (`PLTE` or sampled `IDAT`) | `FILE_NOT_FOUND`, `NOT_A_FILE`, `FILE_UNREADABLE`, `EMPTY_FILE`, `UNSUPPORTED_OR_CORRUPTED_FORMAT`, `INVALID_PNG_SIGNATURE`, `CORRUPTED_PNG_*`, `CORRUPTED_JPEG_*`, `CORRUPTED_WEBP_*` |
| `detect_duplicates(paths)` | `asset.check_duplicates` | Groups identical files by SHA-256 digest and reports `duplicate_count` & `duplicate_groups` | `FILE_NOT_FOUND` (per missing path) |
| `validate_asset_naming(filename)` | `asset.validate_naming` | Accepts both G0 canonical IDs (`CRT-EMBERFOX-001.png`) and real MONSTERBOUND names (`CHAR-001_ARIS_front_v01.png`) | `INVALID_ASSET_NAMING` |
| `validate_asset_directory(dir_path)` | *(Python API)* | Checks presence of `approved`, `concept`, `review`, `rejected` subdirectories and lists files (excluding `.gitkeep`) | `DIR_NOT_FOUND`, `MISSING_CANONICAL_SUBDIRS` |
| `validate_metadata_object(meta)` | *(Python API)* | Runs `GraphicsAssetMetadata.validate()` | `INVALID_METADATA` |

## Honest Scope Limitations
- JPEG & WebP palette extraction currently returns `[]` (full pixel decoding requires an imaging library like Pillow — intentionally omitted to avoid extra dependencies in G1).
- PNG dominant palette sampling is best-effort on the first up-to-4 `IDAT` chunks for RGB/RGBA images.
- `has_alpha` checks container flags/color types (`PNG` color types 4/6 & `tRNS`; `WebP` `VP8X`/`VP8L` alpha flag; `JPEG` is always `False`).
- Does **not** perform perceptual visual similarity, watermark detection, or style scoring (requires a real `VisionQAProvider` in a later phase).
