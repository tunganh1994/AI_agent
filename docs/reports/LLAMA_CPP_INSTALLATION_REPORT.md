# llama.cpp Installation & GPU Validation Report — NEXUS GAME STUDIO

Report Date: `2026-12-31`
Status: **INSTALLED & CUDA GPU VERIFIED — STOPPED BEFORE MODEL BENCHMARKING**

## 1. Release Version & Download Source

- **Repository**: `https://github.com/ggml-org/llama.cpp`
- **Selected Release**: `b13837` (pre-release, published `2026-12-30T16:53:48Z`)
- **CLI Reported Version**: `version: 1.2.0-dev (build 13837, commit 46974534e)` — `built with Clang 22.1.8 for Windows x86_64`
- **Note on `b13836`**: Queried via GitHub Releases API — `b13836` contained only 1 Linux asset (`cudart-llama-b13836-bin-ubuntu-cuda-12.8-x64.tar.gz`) and **no Windows x64 CUDA build**. Selected the immediately following official release `b13837` which provides both Windows x64 CUDA 13.5 archives.
- **Downloaded Archives** (official `ggml-org/llama.cpp` release assets):
  1. `llama-b13837-bin-win-cuda-13.5-x64.zip` (`220.15 MB`)
     - `https://github.com/ggml-org/llama.cpp/releases/download/b13837/llama-b13837-bin-win-cuda-13.5-x64.zip`
  2. `cudart-llama-bin-win-cuda-13.5-x64.zip` (`406.56 MB`, companion CUDA runtime DLLs so standalone CUDA Toolkit installation is not required)
     - `https://github.com/ggml-org/llama.cpp/releases/download/b13837/cudart-llama-bin-win-cuda-13.5-x64.zip`

## 2. Installation Path & Restrictions Compliance

- **Target Directory**: `D:\NexusGameStudio\Active\Runtime\llama.cpp\` (did not exist prior to installation; created cleanly; total extracted size: **`807.53 MB`**).
- **Extracted Key Components**: `llama-cli.exe`, `llama-server.exe`, `llama-bench.exe`, `ggml-cuda.dll` (`208.79 MB`), `cudart64_13.dll`, `cublas64_13.dll`, `cublasLt64_13.dll` (`475.98 MB`), plus CPU backend DLLs for fallback/offload.
- **Temporary Downloads**: Removed `_downloads\` after successful extraction.
- **Restrictions Followed**:
  - No model weights downloaded.
  - No CUDA Toolkit installed.
  - No NVIDIA driver changes.
  - No system-wide environment variable modifications.
  - No existing files overwritten; no admin privileges used.

## 3. CLI Verification Result

Command:
```powershell
cd D:\NexusGameStudio\Active\Runtime\llama.cpp
.\llama-cli.exe --version
```
Output (`exit code 0`):
```text
version: 1.2.0-dev (build 13837, commit 46974534e)
built with Clang 22.1.8 for Windows x86_64
```

`.\llama-server.exe --version` also returned `exit code 0` with identical version output.

## 4. CUDA / GPU Detection Result

Command:
```powershell
.\llama-cli.exe --list-devices
```
Output (`exit code 0`):
```text
Available devices:
  CUDA0: NVIDIA GeForce GTX 1650 (4095 MiB, 3294 MiB free)
```

- **Backend**: CUDA (`ggml-cuda.dll` + bundled CUDA `13.5` runtime DLLs).
- **GPU Detected**: `NVIDIA GeForce GTX 1650` (`4095 MiB` total VRAM, `3294 MiB` free at validation time).
- **Available GPU Layers**: Exact layer count depends on the model architecture/quantization; not yet measured because **no model weights have been downloaded**.

## 5. Errors & Troubleshooting

- **`b13836` missing Windows CUDA assets**: Checked via GitHub API and switched to official release `b13837` (same CUDA `13.5` Windows x64 line).
- **Zero runtime DLL errors**: Bundling `cudart-llama-bin-win-cuda-13.5-x64.zip` alongside the main archive allowed `llama-cli.exe` and `llama-server.exe` to detect `CUDA0` on first run with no missing DLLs.

## 6. Recommendation for Next Benchmark Step

- Notice **free VRAM at idle was `3294 MiB` (~3.2 GB)** out of `4095 MiB` due to desktop/OS usage. Keep benchmark models safely within **<= 3.0–3.2 GB VRAM** for full GPU offload, or use explicit `--n-gpu-layers` + CPU offload to 16 GB RAM.
- Store any benchmark GGUF model files on the designated NGS storage directory on `D:` or external SSD (not `C:`).
- Start the benchmark with **one small Tier-A instruct/coder model (`1.5B–3B Q4_K_M`, ~1.0–2.2 GB)** with `-c 4096` and run the 5-prompt NGS suite defined in [PHASE_1_BENCHMARK_PREPARATION.md](PHASE_1_BENCHMARK_PREPARATION.md).
- Stop here and await review before downloading any model weights.
