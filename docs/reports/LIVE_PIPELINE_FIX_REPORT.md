# Live Pipeline & Security Fix Report

Branch: `fix/live-llm-pipeline` (not merged into `develop` or `main`)

**This does not declare the pipeline complete.** See Known Limits.

## Commits

| SHA | Change |
| --- | --- |
| `0701aae6495d41f491e67aeb6db06ff9d55c2568` | fix: route live LLM output through the pipeline and close governance holes |
| `4ea7da7b7fd4083c33154d0f65f20ad3d48119e4` | feat(auth): require a local login token for the REST API and Studio UI |
| `93ff5ee345a8fede1196777cc4a9f258cb6346d0` | fix: give every distinct request its own output files |
| `e951e0064f68df4cb09dd0b26c9b32e2d0e09b53` | fix: allow only one executor per workflow run |
| `6132ff7d91ae91af84d142c0cdf8a0efcca7bd77` | feat: send QA-rejected work back to the developer |
| `6a6f9a8a7f8de23aa152e9b969c762e8c0184132` | fix: always answer rejected API requests |
| `b8135a94cd6f489140f1b62d0bdb5362af686e14` | fix: read real PNG colours and reject damaged pixel data |
| `0117fd78fe5c61c6299e1918ead166fcf577ffbf` | fix: honour .env in every entry script and report on-disk hashes |
| `35fd583a65366858a3b30fd304f6563fb6f98340` | test: cover new-file aliases and make the lock test fail fast |
| `4a375cedb045d5cef6697e2219b8247da2d0ef3d` | feat(graphics-g1): expose `asset.validate_directory` MCP tool and `verify_all_references` helper |

## Test Results (Windows 11, Python 3.13, 61 tests, all passing)

Run after commit `4a375ce`. Command: `.\.venv\Scripts\python.exe -m unittest discover -s tests` (`Ran 61 tests in 41.515s — OK`).

| Module | Tests |
| --- | --- |
| `test_entry_scripts` | 2 |
| `test_graphics_foundation` | 4 |
| `test_graphics_g1` | 9 |
| `test_live_llm_pipeline` | 11 |
| `test_ngs_platform` | 12 |
| `test_run_concurrency` | 6 |
| `test_security_governance` | 17 |

- Commit `0701aae` was made with 38/38 tests passing.
- **Removal check**: 46 individual fixes were each removed in a throwaway copy; every removal made at least one test fail.
- **Real browser, temporary copy**: login, wrong token, a template-mode run, and logout behave as intended; a page on another port could not decide an approval.
- **Real scripts, temporary copy**: `start_ngs.ps1`, `health_check.ps1`, `stop_ngs.ps1` work with a port set in `.env`.

## Known Limits

- No real model has been run. Live behaviour is tested against a mock server only, so output quality, speed, and whether a small model follows the `VERDICT` format are unknown.
- QA reviews text. It does not run or compile generated code, and the developer stage produces a Markdown spec, not game code.
- Not run on Linux or in GitHub CI. The Linux branch of the run lock (`fcntl`) is untested.
- Programs running under the same Windows user can read `data/auth_token` or the database. Traffic is plain HTTP.
- `qa_status` for assets is whatever the logged-in caller declares; no image QA result is linked to it.
- JPEG and WebP checks read headers only; damaged pixel data is detected for PNG only.
- `image.generate`, Anthropic, Gemini, and Godot integration are still not implemented.
- Workflow requests run synchronously: the HTTP call stays open until the whole run ends, which may be long with a local model.
