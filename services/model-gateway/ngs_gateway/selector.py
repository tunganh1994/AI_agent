"""Hardware-aware, auditable local model selection with fallback (Model Gateway layer).

Kept strictly independent of Agent Orchestration. Never silently switches models
and never masks total selection failure with deterministic placeholder output.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from services.ngs_config import REPO_ROOT, get_models_config


class ModelSelectionError(RuntimeError):
    """Raised when no candidate local model satisfies hardware, integrity, or probe checks."""

    def __init__(self, message: str, attempts: list[dict[str, Any]], hardware: dict[str, Any]) -> None:
        super().__init__(message)
        self.attempts = attempts
        self.hardware = hardware


@dataclass
class HardwareSnapshot:
    gpu_name: str
    vram_total_mb: int
    vram_free_mb: int
    ram_total_mb: int
    ram_free_mb: int
    gpu_detected: bool


@dataclass
class SelectionAttempt:
    candidate_id: str
    role: str
    selected: bool
    reason: str
    sha256_verified: bool = False
    file_exists: bool = False
    fits_memory: bool = False
    probe_ok: bool | None = None
    file_path: str = ""


@dataclass
class SelectionResult:
    selected_id: str
    role: str
    fallback_used: bool
    reason: str
    model_path: str
    sha256: str
    license: str
    source_url: str
    n_gpu_layers: int
    context_size: int
    hardware: dict[str, Any]
    attempts: list[dict[str, Any]] = field(default_factory=list)
    selected_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def detect_hardware() -> HardwareSnapshot:
    """Detect available NVIDIA GPU VRAM and system RAM."""
    gpu_name = "none"
    vram_total_mb = 0
    vram_free_mb = 0
    gpu_detected = False

    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if r.returncode == 0 and r.stdout.strip():
            parts = [p.strip() for p in r.stdout.strip().splitlines()[0].split(",")]
            if len(parts) >= 3:
                gpu_name = parts[0]
                vram_total_mb = int(float(parts[1]))
                vram_free_mb = int(float(parts[2]))
                gpu_detected = True
    except Exception:
        pass

    ram_total_mb = 0
    ram_free_mb = 0
    if os.name == "nt":
        class _MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        stat = _MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            ram_total_mb = int(stat.ullTotalPhys // (1024 * 1024))
            ram_free_mb = int(stat.ullAvailPhys // (1024 * 1024))
    else:
        try:
            meminfo = Path("/proc/meminfo").read_text(encoding="utf-8")
            for line in meminfo.splitlines():
                if line.startswith("MemTotal:"):
                    ram_total_mb = int(line.split()[1]) // 1024
                elif line.startswith("MemAvailable:"):
                    ram_free_mb = int(line.split()[1]) // 1024
        except OSError:
            pass

    return HardwareSnapshot(
        gpu_name=gpu_name,
        vram_total_mb=vram_total_mb,
        vram_free_mb=vram_free_mb,
        ram_total_mb=ram_total_mb,
        ram_free_mb=ram_free_mb,
        gpu_detected=gpu_detected,
    )


class ModelSelector:
    """Evaluates configured local GGUF candidates in priority order with explicit diagnostics."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config = config or get_models_config()
        self.registry: dict[str, Any] = self.config.get("local_model_registry", {})
        self.candidates: list[dict[str, Any]] = sorted(
            self.registry.get("candidates", []),
            key=lambda c: int(c.get("priority", 99)),
        )
        dir_env = self.registry.get("models_dir_env", "NGS_MODELS_DIR")
        raw_dir = os.environ.get(dir_env) or self.registry.get("default_models_dir", "D:/NexusGameStudio/Active/Models")
        self.models_dir = Path(raw_dir)
        self.benchmark_history_path = REPO_ROOT / self.registry.get(
            "benchmark_history_path", "data/model_benchmarks.json"
        )

    def select(
        self,
        candidates: list[dict[str, Any]] | None = None,
        hardware: HardwareSnapshot | None = None,
        models_dir: Path | None = None,
        verify_checksum: bool = True,
        required_workload: str | None = None,
        required_capabilities: list[str] | None = None,
        startup_probe: Callable[[dict[str, Any], Path], tuple[bool, str]] | None = None,
    ) -> SelectionResult:
        hw = hardware or detect_hardware()
        hw_dict = asdict(hw)
        root = models_dir or self.models_dir
        ordered = sorted(candidates if candidates is not None else self.candidates, key=lambda c: int(c.get("priority", 99)))
        attempts: list[dict[str, Any]] = []

        if not ordered:
            raise ModelSelectionError("No local model candidates configured.", attempts, hw_dict)

        for idx, cand in enumerate(ordered):
            cid = str(cand.get("id", "unknown"))
            role = str(cand.get("role", "fallback" if idx > 0 else "primary"))
            filename = str(cand.get("filename", ""))
            source_url = str(cand.get("source_url", "")).strip()
            license_name = str(cand.get("license", "")).strip()
            expected_sha = str(cand.get("sha256", "")).strip().lower()
            model_path = root / filename

            # 0. Workload & capability filter (select by ability, not just VRAM)
            if required_workload:
                workloads = set(cand.get("workloads", []))
                if required_workload not in workloads:
                    attempts.append(
                        asdict(
                            SelectionAttempt(
                                candidate_id=cid,
                                role=role,
                                selected=False,
                                reason=f"WORKLOAD_NOT_SUPPORTED (need={required_workload}, has={sorted(workloads)})",
                                file_path=str(model_path),
                            )
                        )
                    )
                    continue
            if required_capabilities:
                caps = set(cand.get("capabilities", []))
                missing_caps = sorted(set(required_capabilities) - caps)
                if missing_caps:
                    attempts.append(
                        asdict(
                            SelectionAttempt(
                                candidate_id=cid,
                                role=role,
                                selected=False,
                                reason=f"MISSING_CAPABILITIES ({', '.join(missing_caps)})",
                                file_path=str(model_path),
                            )
                        )
                    )
                    continue

            # 1. Require verified source, license, and checksum metadata
            if not source_url or not license_name or len(expected_sha) != 64:
                attempts.append(
                    asdict(
                        SelectionAttempt(
                            candidate_id=cid,
                            role=role,
                            selected=False,
                            reason="MISSING_SOURCE_LICENSE_OR_CHECKSUM",
                            file_path=str(model_path),
                        )
                    )
                )
                continue

            # 2. Check memory headroom (GPU VRAM for full offload; RAM must always fit)
            min_vram = int(cand.get("min_free_vram_mb", 0))
            min_ram = int(cand.get("min_free_ram_mb", 0))
            vram_ok = (hw.gpu_detected and hw.vram_free_mb >= min_vram)
            ram_ok = (hw.ram_free_mb >= min_ram) if hw.ram_free_mb > 0 else True
            if not (vram_ok and ram_ok):
                reason = (
                    f"INSUFFICIENT_VRAM (free={hw.vram_free_mb}MB, need={min_vram}MB)"
                    if not vram_ok
                    else f"INSUFFICIENT_RAM (free={hw.ram_free_mb}MB, need={min_ram}MB)"
                )
                attempts.append(
                    asdict(
                        SelectionAttempt(
                            candidate_id=cid,
                            role=role,
                            selected=False,
                            reason=reason,
                            file_exists=model_path.is_file(),
                            fits_memory=False,
                            file_path=str(model_path),
                        )
                    )
                )
                continue

            # 3. Verify file exists and SHA-256 matches
            if not model_path.is_file():
                attempts.append(
                    asdict(
                        SelectionAttempt(
                            candidate_id=cid,
                            role=role,
                            selected=False,
                            reason=f"MODEL_FILE_MISSING: {model_path}",
                            file_exists=False,
                            fits_memory=True,
                            file_path=str(model_path),
                        )
                    )
                )
                continue

            sha_ok = True
            if verify_checksum:
                actual_sha = _sha256_file(model_path)
                sha_ok = (actual_sha == expected_sha)
                if not sha_ok:
                    attempts.append(
                        asdict(
                            SelectionAttempt(
                                candidate_id=cid,
                                role=role,
                                selected=False,
                                reason=f"CHECKSUM_MISMATCH (expected={expected_sha[:12]}, actual={actual_sha[:12]})",
                                file_exists=True,
                                sha256_verified=False,
                                fits_memory=True,
                                file_path=str(model_path),
                            )
                        )
                    )
                    continue

            # 4. Optional live server startup + inference probe
            probe_ok: bool | None = None
            if startup_probe is not None:
                ok, detail = startup_probe(cand, model_path)
                probe_ok = ok
                if not ok:
                    attempts.append(
                        asdict(
                            SelectionAttempt(
                                candidate_id=cid,
                                role=role,
                                selected=False,
                                reason=f"PROBE_FAILED: {detail}",
                                file_exists=True,
                                sha256_verified=sha_ok,
                                fits_memory=True,
                                probe_ok=False,
                                file_path=str(model_path),
                            )
                        )
                    )
                    continue

            fallback_used = idx > 0
            reason = (
                f"Selected primary model '{cid}' (VRAM/RAM ok, checksum verified)."
                if not fallback_used
                else f"Selected fallback model '{cid}' after {len(attempts)} failed candidate(s)."
            )
            attempts.append(
                asdict(
                    SelectionAttempt(
                        candidate_id=cid,
                        role=role,
                        selected=True,
                        reason=reason,
                        file_exists=True,
                        sha256_verified=sha_ok,
                        fits_memory=True,
                        probe_ok=probe_ok,
                        file_path=str(model_path),
                    )
                )
            )
            return SelectionResult(
                selected_id=cid,
                role=role,
                fallback_used=fallback_used,
                reason=reason,
                model_path=str(model_path),
                sha256=expected_sha,
                license=license_name,
                source_url=source_url,
                n_gpu_layers=int(cand.get("n_gpu_layers", 99)),
                context_size=int(cand.get("context_size", 4096)),
                hardware=hw_dict,
                attempts=attempts,
            )

        raise ModelSelectionError(
            f"All {len(ordered)} local model candidates failed selection checks.",
            attempts=attempts,
            hardware=hw_dict,
        )

    def record_benchmark(self, entry: dict[str, Any], path: Path | None = None) -> Path:
        """Append a benchmark record to the persistent JSON history file."""
        target = path or self.benchmark_history_path
        target.parent.mkdir(parents=True, exist_ok=True)
        history: list[dict[str, Any]] = []
        if target.exists():
            try:
                loaded = json.loads(target.read_text(encoding="utf-8"))
                if isinstance(loaded, list):
                    history = loaded
            except json.JSONDecodeError:
                history = []
        record = {"recorded_at": datetime.now(timezone.utc).isoformat(), **entry}
        history.append(record)
        target.write_text(json.dumps(history, indent=2), encoding="utf-8")
        return target
