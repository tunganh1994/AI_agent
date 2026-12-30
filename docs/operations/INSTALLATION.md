# Installation & Operations Guide

## Zero-Dependency Local Run (Python 3.13)

1. Verify Python 3.13+:
   ```powershell
   & "C:\Users\tunga\AppData\Local\Python\pythoncore-3.13-64\python.exe" --version
   ```
2. Copy environment template:
   ```powershell
   Copy-Item .env.example .env
   ```
3. Run the automated test suite:
   ```powershell
   & "C:\Users\tunga\AppData\Local\Python\pythoncore-3.13-64\python.exe" -m unittest discover -s tests -v
   ```
4. Launch the Studio UI and REST/SSE API:
   ```powershell
   & "C:\Users\tunga\AppData\Local\Python\pythoncore-3.13-64\python.exe" scripts/start_studio.py
   ```
   Open `http://127.0.0.1:8787`.

## Optional External Components

- **Node.js 20+**: Required only if you want to run the TypeScript `apps/api-server` (Fastify) and `apps/studio-ui` (React + Vite) scaffolds directly.
- **API Keys (Optional)**: Set `NGS_REMOTE_OPENAI_BASE_URL` and `NGS_REMOTE_OPENAI_API_KEY` (for optional remote OpenAI-compatible endpoints such as `http://192.168.50.222:8317/v1`) or `OPENAI_API_KEY` in `.env` and set `NGS_ENABLE_LIVE_LLM=true`. Default startup uses `deterministic_local` and requires no keys.
- **Godot 4.x**: Set `GODOT_BIN` in `.env` to enable live headless Godot engine inspection.
