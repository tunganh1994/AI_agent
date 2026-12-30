"""Shared configuration, path safety, and secret redaction utilities for NGS."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent


def load_dotenv_file(env_path: Path | None = None) -> None:
    """Load simple KEY=VALUE lines from .env without overriding existing env vars."""
    path = env_path or (REPO_ROOT / ".env")
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def resolve_db_path() -> Path:
    """Database path from NGS_DB_PATH; relative paths are based on the repository, not the current directory."""
    return REPO_ROOT / (os.environ.get("NGS_DB_PATH") or "data/ngs_studio.sqlite3")


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    return data if isinstance(data, dict) else {}


def get_models_config() -> dict[str, Any]:
    return load_yaml(REPO_ROOT / "config" / "models.yaml")


def get_security_policy() -> dict[str, Any]:
    return load_yaml(REPO_ROOT / "config" / "security_policy.yaml")


def get_agents_catalog() -> list[dict[str, Any]]:
    data = load_yaml(REPO_ROOT / "agents" / "catalog.yaml")
    agents = data.get("agents", [])
    return agents if isinstance(agents, list) else []


def redact_secrets(text: str) -> str:
    """Redact potential API keys or bearer tokens from logs and responses."""
    if not text:
        return text
    redacted = re.sub(r"(Bearer\s+)[A-Za-z0-9._\-]+", r"\1[REDACTED]", text, flags=re.IGNORECASE)
    redacted = re.sub(r"(sk-[A-Za-z0-9._\-]{8,})", "[REDACTED_KEY]", redacted)
    for env_key, env_val in os.environ.items():
        if any(tok in env_key.upper() for tok in ("API_KEY", "SECRET", "TOKEN", "PASSWORD")) and len(env_val) >= 6:
            redacted = redacted.replace(env_val, "[REDACTED]")
    return redacted


def resolve_safe_path(relative_or_abs: str, root: Path | None = None, require_write_whitelist: bool = False) -> Path:
    """Resolve a path inside the repository and enforce write whitelist & blocked patterns."""
    base = (root or REPO_ROOT).resolve()
    candidate = Path(relative_or_abs)
    resolved = candidate.resolve() if candidate.is_absolute() else (base / candidate).resolve()

    try:
        rel = resolved.relative_to(base)
    except ValueError as exc:
        raise PermissionError(f"Path escapes authorized root: {relative_or_abs}") from exc

    rel_posix = rel.as_posix()
    policy = get_security_policy()
    ws_policy = policy.get("workspace", {})

    # On Windows "name::$DATA", "name." and "name " all open "name", which would dodge the checks below.
    if any(":" in part or part.endswith((".", " ")) for part in rel.parts):
        raise PermissionError(f"Path contains an ambiguous file name: {rel_posix}")
    for blocked in ws_policy.get("blocked_roots", []):
        if rel.parts and rel.parts[0].lower() == blocked.strip("/\\").lower():
            raise PermissionError(f"Access to internal NGS data is blocked: {rel_posix}")

    # Block sensitive files always
    filename = resolved.name.lower()
    if filename == ".env" or filename.startswith(".env.") and filename != ".env.example":
        raise PermissionError(f"Access to secret environment file is blocked: {rel_posix}")
    if filename.endswith((".pem", ".key")):
        raise PermissionError(f"Access to cryptographic key file is blocked: {rel_posix}")

    if require_write_whitelist:
        allowed_roots = [r.strip("/\\") for r in ws_policy.get("allowed_write_roots", [])]
        readonly_roots = [r.strip("/\\") for r in ws_policy.get("readonly_roots", [])]

        for ro in readonly_roots:
            if rel_posix == ro or rel_posix.startswith(ro + "/"):
                raise PermissionError(f"Write blocked in read-only path: {rel_posix}")

        if not any(rel_posix == ar or rel_posix.startswith(ar + "/") for ar in allowed_roots):
            raise PermissionError(
                f"Write outside authorized workspace whitelist ({', '.join(allowed_roots)}): {rel_posix}"
            )

    return resolved
