"""Real LLM validation script: llama-server (GTX 1650) + 5-prompt benchmark + live NGS E2E workflow."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "agent-orchestrator"))

from memory.ngs_memory import MemoryStore  # noqa: E402
from ngs_orchestrator import AgentOrchestrator  # noqa: E402

LLAMA_SERVER = Path(r"D:\NexusGameStudio\Active\Runtime\llama.cpp\llama-server.exe")
MODEL_PATH = Path(r"D:\NexusGameStudio\Active\Models\qwen2.5-coder-1.5b-instruct-q4_k_m.gguf")
BASE_URL = "http://127.0.0.1:8080/v1"

BENCHMARK_PROMPTS = [
    ("task_decomposition_json", "Break a creature stamina system into 3 tasks. Respond ONLY with a valid JSON array of objects having keys: role, title, depends_on, acceptance_criteria."),
    ("gdscript_generation", "Write a compact Godot 4 GDScript class StaminaComponent with max_stamina, current_stamina, signal stamina_changed, consume(amount), and regenerate(delta). Code only."),
    ("acceptance_criteria", "Given a GDD requirement 'Creatures regenerate stamina out of combat after a 2s delay', list 5 concise pass/fail acceptance criteria."),
    ("log_triage", "A Python call resolve_safe_path('../.env', require_write_whitelist=True) raised PermissionError. State the root cause and safest fix in 2 sentences."),
    ("tool_call_json", "Output ONLY one valid JSON object representing an MCP tool call for fs.read with path 'game-workspace/MONSTERBOUND/project.json'. No markdown or prose."),
]


def query_vram() -> str:
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.used,memory.free,memory.total", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return r.stdout.strip()
    except Exception as exc:
        return f"unavailable: {exc}"


def wait_for_server(timeout: int = 60) -> tuple[bool, float, Any]:
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        try:
            with urllib.request.urlopen(f"{BASE_URL}/models", timeout=3) as resp:
                if resp.status == 200:
                    return True, round(time.monotonic() - start, 2), json.loads(resp.read().decode("utf-8"))
        except Exception:
            time.sleep(0.5)
    return False, round(time.monotonic() - start, 2), None


def run_benchmark() -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for name, prompt in BENCHMARK_PROMPTS:
        payload = json.dumps(
            {
                "model": "local-default",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.1,
                "max_tokens": 512,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{BASE_URL}/chat/completions",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        t0 = time.monotonic()
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        elapsed = time.monotonic() - t0
        content = raw["choices"][0]["message"]["content"]
        usage = raw.get("usage", {})
        c_tok = int(usage.get("completion_tokens", 0))
        tps = round(c_tok / elapsed, 2) if elapsed > 0 and c_tok > 0 else 0.0
        json_ok = None
        if "json" in name:
            cleaned = content.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            try:
                json.loads(cleaned)
                json_ok = True
            except json.JSONDecodeError:
                json_ok = False
        results.append(
            {
                "prompt": name,
                "elapsed_s": round(elapsed, 2),
                "prompt_tokens": usage.get("prompt_tokens", 0),
                "completion_tokens": c_tok,
                "tok_per_sec": tps,
                "json_valid": json_ok,
                "output_preview": content[:800].replace("\n", "\\n"),
            }
        )
    return results


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=str(MODEL_PATH), help="Path to GGUF model file.")
    parser.add_argument("--ngl", default="99", help="Number of GPU layers to offload.")
    parser.add_argument("--ctx", default="4096", help="Context size.")
    args = parser.parse_args()
    model_path = Path(args.model)

    report: dict[str, Any] = {"model_path": str(model_path), "vram_before": query_vram()}
    proc = subprocess.Popen(
        [
            str(LLAMA_SERVER),
            "-m",
            str(model_path),
            "--host",
            "127.0.0.1",
            "--port",
            "8080",
            "-ngl",
            str(args.ngl),
            "-c",
            str(args.ctx),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        ready, load_s, models_resp = wait_for_server(timeout=60)
        report["server_ready"] = ready
        report["cold_load_s"] = load_s
        report["models_endpoint"] = models_resp
        report["vram_loaded"] = query_vram()
        if not ready:
            report["stderr_tail"] = (proc.stderr.read() if proc.stderr else "")[-800:]
            print(json.dumps(report, indent=2))
            sys.exit(1)

        # 1. 5-prompt benchmark
        report["benchmark"] = run_benchmark()

        # 2. Real E2E NGS workflow against live llama-server
        os.environ["NGS_PRIMARY_PROVIDER"] = "local_inference"
        os.environ["NGS_ENABLE_LIVE_LLM"] = "true"
        os.environ["NGS_LOCAL_INFERENCE_URL"] = BASE_URL
        with tempfile.TemporaryDirectory() as tmp:
            ws_root = Path(tmp)
            (ws_root / "game-workspace" / "MONSTERBOUND").mkdir(parents=True, exist_ok=True)
            store = MemoryStore(ws_root / "live.sqlite3")
            orch = AgentOrchestrator(store=store, repo_root=ws_root)
            try:
                res = orch.run_vertical_slice("MONSTERBOUND", "Design a creature stamina recovery system")
                report["e2e_workflow"] = {
                    "run_id": res["run"]["run_id"],
                    "status": res["run"]["status"],
                    "qa_passed": res["qa_passed"],
                    "qa_status": res["qa_status"],
                    "execution_mode": res["execution_mode"],
                    "fallback_used": res["fallback_used"],
                    "error": res["run"].get("error"),
                    "executions": [
                        {
                            "agent": e["agent_id"],
                            "state": e["state"],
                            "provider": e["provider"],
                            "model": e["model"],
                            "execution_mode": e["execution_mode"],
                            "fallback_used": bool(e["fallback_used"]),
                            "prompt_tokens": e["prompt_tokens"],
                            "completion_tokens": e["completion_tokens"],
                            "validation_result": e["validation_result"],
                            "error": e.get("error"),
                        }
                        for e in res["executions"]
                    ],
                }
            except Exception as exc:
                report["e2e_workflow"] = {"status": "FAILED", "exception": str(exc)}
            finally:
                store.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()

    # 3. Verify fail-loud when llama-server is stopped (NO fake deterministic success!)
    time.sleep(0.5)
    with tempfile.TemporaryDirectory() as tmp:
        ws_root = Path(tmp)
        (ws_root / "game-workspace" / "MONSTERBOUND").mkdir(parents=True, exist_ok=True)
        store = MemoryStore(ws_root / "fail_loud.sqlite3")
        orch = AgentOrchestrator(store=store, repo_root=ws_root)
        try:
            res = orch.run_vertical_slice("MONSTERBOUND", "Should fail without server")
            report["fail_loud_check"] = {"raised": False, "run_status": res["run"]["status"], "fallback_used": res["fallback_used"]}
        except Exception as exc:
            runs = store.list_runs("MONSTERBOUND")
            report["fail_loud_check"] = {
                "raised": True,
                "error": str(exc)[:240],
                "run_status": runs[0]["status"] if runs else None,
            }
        finally:
            store.close()

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
