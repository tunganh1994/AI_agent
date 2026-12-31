# Real LLM Validation Report — GTX 1650 / `llama.cpp b13837`

Validation Date: `2026-12-31`
Branch: `fix/live-llm-pipeline`
**Verdict: INFRASTRUCTURE PASS · MODEL QUALITY INSUFFICIENT FOR AUTONOMOUS AGENTS**

## 1. Verified Model Asset

- **Official Source**: `https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF`
- **File**: `D:\NexusGameStudio\Active\Models\qwen2.5-coder-1.5b-instruct-q4_k_m.gguf`
- **Size**: `1065.56 MB` (`1111370240` bytes reported by `llama-server`)
- **Official SHA-256**: `cc324af070c2ecbfd324a30884d2f951a7ff756aba85cb811a6ec436933bb046`
- **Local SHA-256**: `cc324af070c2ecbfd324a30884d2f951a7ff756aba85cb811a6ec436933bb046` (**`MATCH=True`**)

## 2. Runtime & Hardware Telemetry (`llama-server.exe -ngl 99 -c 4096`)

- **GPU**: `NVIDIA GeForce GTX 1650 (4096 MiB)`
- **VRAM before load**: `0 MiB` used / `3935 MiB` free
- **VRAM after load**: **`1165 MiB` used / `2771 MiB` free** (100% GPU offloaded, ~2.7 GB VRAM headroom)
- **Cold server startup**: `58.01s`
- **Script**: `scripts/validate_real_llm.py` (`exit code 0`)

## 3. Five-Prompt NGS Game-Dev Benchmark (Actual Measurements)

| Prompt | Elapsed | Tokens (in/out) | Throughput | JSON Valid | Honest Quality Assessment |
| --- | --- | --- | --- | --- | --- |
| `task_decomposition_json` | `58.14s` *(first prompt warm-up)* | `61 / 167` | `2.87 tok/s` *(cold)* | `True` *(markdown-fenced)* | Valid JSON array, but assigned generic role `"Developer"` instead of NGS roles. |
| `gdscript_generation` | `1.88s` | `64 / 159` | **`84.65 tok/s`** | N/A | **Mixed Godot 3/4 syntax**: used Godot 3 `connect(signal, self, "fn")` and `emit_signal(...)` instead of Godot 4 idioms. |
| `acceptance_criteria` | `1.72s` | `59 / 145` | **`84.08 tok/s`** | N/A | **Logic error**: misread "regenerate out of combat after 2s" as "regenerate within 2s after being hit". |
| `log_triage` | `0.92s` | `61 / 73` | **`79.42 tok/s`** | N/A | **Security failure**: suggested "running with elevated privileges" to read `../.env` instead of recognizing path-whitelist blocking. |
| `tool_call_json` | `0.44s` | `61 / 30` | **`68.39 tok/s`** | `True` *(markdown-fenced)* | Valid JSON object, but wrapped in ```` ```json ```` despite explicit "no markdown" instruction. |

## 4. Real End-to-End NGS Workflow (`NGS_PRIMARY_PROVIDER=local_inference`, `NGS_ENABLE_LIVE_LLM=true`)

- **Result**: **`FAILED`** *(honest failure — did NOT fall back to deterministic template!)*
- **Error**: `Task 'task_cc672d1c4872' exhausted 3 attempts: Model 'local-default' output was cut off by the token limit; raise max_output_tokens or the server context size.`
- **Root cause**: `config/models.yaml` caps `local_inference.max_output_tokens` at `1024`, and the 1.5B model exceeded 1024 tokens of verbose Markdown, triggering `finish_reason == "length"`.

## 5. Fail-Loud Error Handling Check (`llama-server` Stopped)

- **Result**: **`raised: true`**, `run_status: "FAILED"`
- **Error**: `Task 'task_958faa44ab26' exhausted 3 attempts: <urlopen error [WinError 10061] No connection could be made because the target machine actively refused it>`
- **Confirmed**: When live LLM inference is enabled and the server is unreachable, NGS **fails loudly** instead of silently reporting fake deterministic success.

## 6. Conclusions & Recommended Next Configuration

**What passed:**
- `llama.cpp b13837` CUDA backend + `Qwen2.5-Coder-1.5B-Instruct Q4_K_M` runs **fast (`68–85 tok/s`)** and comfortably within GTX 1650 VRAM (`1165 MiB` used).
- `ModelGateway` connects cleanly to `http://127.0.0.1:8080/v1`, enforces `finish_reason == "length"`, and fails loudly on unreachable endpoints.

**What did NOT pass:**
- **1.5B model reasoning & security quality is NOT reliable enough** for autonomous Director/Architect/QA/Security decisions (bad Godot 4 syntax, inverted requirement logic, unsafe privilege-escalation suggestion, verbose output blowing past 1024 tokens).

**Recommended alternatives (not downloaded yet):**
1. **Increase `max_output_tokens` to `2048`** in `config/models.yaml` (and tighten system prompts to be concise) before re-testing E2E workflow completion.
2. **Benchmark a `3B` Q4_K_M model** (e.g., `Qwen2.5-Coder-3B-Instruct Q4_K_M`, ~2.0 GB VRAM — still fits inside `3935 MiB` free VRAM) for better instruction following and Godot 4 accuracy.
3. **Use `1.5B` strictly for narrow, fast, schema-constrained helper tasks** (JSON extraction, tagging, triage drafts) backed by deterministic validators — never as an unguarded autonomous security/QA authority.
4. **Keep optional remote/cloud reasoning provider** for heavy architecture/code-review tasks when needed.
