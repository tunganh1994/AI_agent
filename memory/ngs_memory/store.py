"""SQLite persistence and hybrid memory layer for NEXUS GAME STUDIO."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

if os.name == "nt":
    import msvcrt
else:
    import fcntl

VALID_TASK_STATES = {
    "CREATED",
    "PLANNED",
    "READY",
    "RUNNING",
    "BLOCKED",
    "REVIEW",
    "APPROVAL_REQUIRED",
    "COMPLETED",
    "FAILED",
    "CANCELLED",
}

VALID_ASSET_STATES = {
    "CONCEPT",
    "IN_PROGRESS",
    "REVIEW",
    "APPROVED",
    "REJECTED",
    "DEPRECATED",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def sha256_text(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class AssetGovernanceError(PermissionError):
    """Raised when an operation violates asset immutability governance."""


class MemoryStore:
    """Thread-safe SQLite store backing Project, Agent, Task, and Asset memory."""

    def __init__(self, db_path: str | Path, asset_root: Path | None = None) -> None:
        self.db_path = Path(db_path)
        # Base for relative asset file paths; the orchestrator points this at its own workspace root.
        self.asset_root = asset_root or Path(__file__).resolve().parents[2]
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON;")
        self._init_schema()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    project_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    genre TEXT NOT NULL DEFAULT '',
                    engine TEXT NOT NULL DEFAULT 'godot',
                    workspace_path TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'ACTIVE',
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS workflow_runs (
                    run_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    request_text TEXT NOT NULL,
                    status TEXT NOT NULL,
                    current_stage TEXT NOT NULL,
                    checkpoint_json TEXT NOT NULL DEFAULT '{}',
                    error TEXT,
                    started_at TEXT NOT NULL,
                    completed_at TEXT,
                    FOREIGN KEY (project_id) REFERENCES projects(project_id)
                );

                CREATE TABLE IF NOT EXISTS tasks (
                    task_id TEXT PRIMARY KEY,
                    run_id TEXT,
                    project_id TEXT NOT NULL,
                    parent_task_id TEXT,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    objective TEXT NOT NULL DEFAULT '',
                    assigned_agent TEXT NOT NULL,
                    status TEXT NOT NULL,
                    priority INTEGER NOT NULL DEFAULT 2,
                    dependencies_json TEXT NOT NULL DEFAULT '[]',
                    input_artifacts_json TEXT NOT NULL DEFAULT '[]',
                    expected_output TEXT NOT NULL DEFAULT '',
                    acceptance_criteria_json TEXT NOT NULL DEFAULT '[]',
                    retry_count INTEGER NOT NULL DEFAULT 0,
                    max_retries INTEGER NOT NULL DEFAULT 2,
                    output_artifact_id TEXT,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (project_id) REFERENCES projects(project_id)
                );

                CREATE TABLE IF NOT EXISTS executions (
                    execution_id TEXT PRIMARY KEY,
                    run_id TEXT,
                    project_id TEXT NOT NULL,
                    task_id TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    state TEXT NOT NULL,
                    provider TEXT NOT NULL DEFAULT '',
                    model TEXT NOT NULL DEFAULT '',
                    prompt_summary TEXT NOT NULL DEFAULT '',
                    output_summary TEXT NOT NULL DEFAULT '',
                    tool_history_json TEXT NOT NULL DEFAULT '[]',
                    retry_count INTEGER NOT NULL DEFAULT 0,
                    prompt_tokens INTEGER NOT NULL DEFAULT 0,
                    completion_tokens INTEGER NOT NULL DEFAULT 0,
                    estimated_cost_usd REAL NOT NULL DEFAULT 0.0,
                    execution_mode TEXT NOT NULL DEFAULT 'deterministic_fallback',
                    fallback_used INTEGER NOT NULL DEFAULT 1,
                    validation_result TEXT NOT NULL DEFAULT 'PENDING',
                    error TEXT,
                    started_at TEXT NOT NULL,
                    completed_at TEXT
                );

                CREATE TABLE IF NOT EXISTS artifacts (
                    artifact_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    task_id TEXT,
                    run_id TEXT,
                    created_by_agent TEXT NOT NULL,
                    artifact_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    file_path TEXT,
                    content_text TEXT NOT NULL DEFAULT '',
                    sha256 TEXT NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1,
                    status TEXT NOT NULL DEFAULT 'REVIEW',
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS assets (
                    asset_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1,
                    file_path TEXT NOT NULL,
                    file_format TEXT NOT NULL DEFAULT '',
                    dimensions TEXT NOT NULL DEFAULT '',
                    source TEXT NOT NULL DEFAULT '',
                    style_reference TEXT NOT NULL DEFAULT '',
                    sha256 TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'CONCEPT',
                    qa_status TEXT NOT NULL DEFAULT 'PENDING',
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS asset_history (
                    history_id TEXT PRIMARY KEY,
                    asset_id TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    action TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    previous_status TEXT,
                    new_status TEXT,
                    sha256 TEXT NOT NULL DEFAULT '',
                    approval_id TEXT,
                    note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS approvals (
                    approval_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    run_id TEXT,
                    task_id TEXT,
                    asset_id TEXT,
                    asset_sha256 TEXT NOT NULL DEFAULT '',
                    action_type TEXT NOT NULL,
                    requested_by_agent TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    diff_preview TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'PENDING',
                    decided_by TEXT,
                    decision_note TEXT,
                    created_at TEXT NOT NULL,
                    decided_at TEXT
                );

                CREATE TABLE IF NOT EXISTS memory_entries (
                    memory_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    entity_id TEXT NOT NULL DEFAULT '',
                    key TEXT NOT NULL,
                    content TEXT NOT NULL,
                    tags_json TEXT NOT NULL DEFAULT '[]',
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS tool_invocations (
                    invocation_id TEXT PRIMARY KEY,
                    project_id TEXT,
                    run_id TEXT,
                    task_id TEXT,
                    agent_id TEXT NOT NULL,
                    tool_name TEXT NOT NULL,
                    input_json TEXT NOT NULL DEFAULT '{}',
                    output_json TEXT NOT NULL DEFAULT '{}',
                    status TEXT NOT NULL,
                    error TEXT,
                    duration_ms INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS model_usage (
                    usage_id TEXT PRIMARY KEY,
                    project_id TEXT,
                    run_id TEXT,
                    task_id TEXT,
                    agent_id TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    prompt_tokens INTEGER NOT NULL DEFAULT 0,
                    completion_tokens INTEGER NOT NULL DEFAULT 0,
                    estimated_cost_usd REAL NOT NULL DEFAULT 0.0,
                    latency_ms INTEGER NOT NULL DEFAULT 0,
                    fallback_used INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT,
                    run_id TEXT,
                    event_type TEXT NOT NULL,
                    source TEXT NOT NULL,
                    message TEXT NOT NULL,
                    payload_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                """
            )
            # Safe additive migrations for pre-existing local SQLite databases
            existing_cols = {
                row["name"]
                for row in self._conn.execute("PRAGMA table_info(executions)").fetchall()
            }
            for col_name, col_ddl in (
                ("execution_mode", "TEXT NOT NULL DEFAULT 'deterministic_fallback'"),
                ("fallback_used", "INTEGER NOT NULL DEFAULT 1"),
                ("validation_result", "TEXT NOT NULL DEFAULT 'PENDING'"),
            ):
                if col_name not in existing_cols:
                    self._conn.execute(f"ALTER TABLE executions ADD COLUMN {col_name} {col_ddl}")
            approval_cols = {row["name"] for row in self._conn.execute("PRAGMA table_info(approvals)").fetchall()}
            if "asset_sha256" not in approval_cols:
                self._conn.execute("ALTER TABLE approvals ADD COLUMN asset_sha256 TEXT NOT NULL DEFAULT ''")
            self._conn.commit()

    def _row_to_dict(self, row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        d = dict(row)
        for key in list(d.keys()):
            if key.endswith("_json") and isinstance(d[key], str):
                base = key[:-5]
                try:
                    d[base] = json.loads(d[key])
                except json.JSONDecodeError:
                    d[base] = {}
        return d

    # ── Events ──────────────────────────────────────────────────────────
    def emit_event(
        self,
        event_type: str,
        source: str,
        message: str,
        project_id: str | None = None,
        run_id: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        now = utc_now()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO events (project_id, run_id, event_type, source, message, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (project_id, run_id, event_type, source, message, json.dumps(payload or {}), now),
            )
            self._conn.commit()
            event_id = cur.lastrowid
        return {
            "event_id": event_id,
            "project_id": project_id,
            "run_id": run_id,
            "event_type": event_type,
            "source": source,
            "message": message,
            "payload": payload or {},
            "created_at": now,
        }

    def list_events(self, project_id: str | None = None, after_id: int = 0, limit: int = 100) -> list[dict[str, Any]]:
        query = "SELECT * FROM events WHERE event_id > ?"
        params: list[Any] = [after_id]
        if project_id:
            query += " AND project_id = ?"
            params.append(project_id)
        query += " ORDER BY event_id DESC LIMIT ?"
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(query, params).fetchall()
        return [self._row_to_dict(r) for r in rows if r is not None]

    # ── Projects ────────────────────────────────────────────────────────
    def upsert_project(
        self,
        project_id: str,
        name: str,
        genre: str = "",
        engine: str = "godot",
        workspace_path: str | None = None,
        status: str = "ACTIVE",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        now = utc_now()
        ws = workspace_path or f"game-workspace/{project_id}"
        with self._lock:
            existing = self._conn.execute(
                "SELECT project_id FROM projects WHERE project_id = ?", (project_id,)
            ).fetchone()
            if existing:
                self._conn.execute(
                    """
                    UPDATE projects
                    SET name=?, genre=?, engine=?, workspace_path=?, status=?, metadata_json=?, updated_at=?
                    WHERE project_id=?
                    """,
                    (name, genre, engine, ws, status, json.dumps(metadata or {}), now, project_id),
                )
            else:
                self._conn.execute(
                    """
                    INSERT INTO projects (project_id, name, genre, engine, workspace_path, status, metadata_json, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (project_id, name, genre, engine, ws, status, json.dumps(metadata or {}), now, now),
                )
            self._conn.commit()
        return self.get_project(project_id)  # type: ignore[return-value]

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM projects WHERE project_id = ?", (project_id,)).fetchone()
        return self._row_to_dict(row)

    def list_projects(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM projects ORDER BY updated_at DESC").fetchall()
        return [self._row_to_dict(r) for r in rows if r is not None]

    # ── Workflow Runs & Checkpoints ─────────────────────────────────────
    @contextmanager
    def exclusive_run(self, run_id: str) -> Iterator[bool]:
        """Hold a run for execution; yields False if any thread or process already holds it.

        An OS file lock rather than a database flag, so a crashed process never leaves a run stuck.
        """
        lock_dir = self.db_path.parent / "run_locks"
        lock_dir.mkdir(parents=True, exist_ok=True)
        with (lock_dir / f"{run_id}.lock").open("a+b") as handle:
            handle.seek(0)
            try:
                if os.name == "nt":
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                yield False
                return
            try:
                yield True
            finally:
                if os.name == "nt":
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(handle, fcntl.LOCK_UN)

    def create_run(
        self,
        project_id: str,
        request_text: str,
        run_id: str | None = None,
        is_duplicate: Callable[[str], bool] | None = None,
    ) -> dict[str, Any]:
        """Create a RUNNING run. If `is_duplicate` matches another RUNNING run's request, return that run instead."""
        rid = run_id or new_id("run")
        now = utc_now()
        with self._lock:
            # Take the write lock before checking, so two processes cannot both see "no duplicate".
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                if is_duplicate is not None:
                    active = self._conn.execute(
                        "SELECT * FROM workflow_runs WHERE project_id = ? AND status = 'RUNNING'", (project_id,)
                    ).fetchall()
                    for row in active:
                        if is_duplicate(row["request_text"]):
                            self._conn.rollback()
                            return self._row_to_dict(row)  # type: ignore[return-value]
                self._conn.execute(
                    """
                    INSERT INTO workflow_runs (run_id, project_id, request_text, status, current_stage, checkpoint_json, started_at)
                    VALUES (?, ?, ?, 'RUNNING', 'DIRECTOR', '{}', ?)
                    """,
                    (rid, project_id, request_text, now),
                )
                self._conn.commit()
            except BaseException:
                self._conn.rollback()
                raise
        self.emit_event("run.created", "orchestrator", f"Workflow run started: {request_text[:80]}", project_id, rid)
        return self.get_run(rid)  # type: ignore[return-value]

    def update_run(
        self,
        run_id: str,
        status: str | None = None,
        current_stage: str | None = None,
        checkpoint: dict[str, Any] | None = None,
        error: str | None = None,
        completed: bool = False,
    ) -> dict[str, Any]:
        with self._lock:
            current = self._conn.execute("SELECT * FROM workflow_runs WHERE run_id = ?", (run_id,)).fetchone()
            if current is None:
                raise KeyError(f"Workflow run not found: {run_id}")
            new_status = status if status is not None else current["status"]
            new_stage = current_stage if current_stage is not None else current["current_stage"]
            new_ckpt = json.dumps(checkpoint) if checkpoint is not None else current["checkpoint_json"]
            # A run that ends up COMPLETED must not keep the error of an earlier failed attempt.
            new_error = error if error is not None else (None if new_status == "COMPLETED" else current["error"])
            completed_at = utc_now() if completed else current["completed_at"]
            self._conn.execute(
                """
                UPDATE workflow_runs
                SET status=?, current_stage=?, checkpoint_json=?, error=?, completed_at=?
                WHERE run_id=?
                """,
                (new_status, new_stage, new_ckpt, new_error, completed_at, run_id),
            )
            self._conn.commit()
        return self.get_run(run_id)  # type: ignore[return-value]

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM workflow_runs WHERE run_id = ?", (run_id,)).fetchone()
        return self._row_to_dict(row)

    def list_runs(self, project_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        query = "SELECT * FROM workflow_runs"
        params: list[Any] = []
        if project_id:
            query += " WHERE project_id = ?"
            params.append(project_id)
        query += " ORDER BY started_at DESC LIMIT ?"
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(query, params).fetchall()
        return [self._row_to_dict(r) for r in rows if r is not None]

    # ── Tasks ───────────────────────────────────────────────────────────
    def create_task(
        self,
        project_id: str,
        title: str,
        assigned_agent: str,
        description: str = "",
        objective: str = "",
        run_id: str | None = None,
        parent_task_id: str | None = None,
        status: str = "CREATED",
        priority: int = 2,
        dependencies: list[str] | None = None,
        expected_output: str = "",
        acceptance_criteria: list[str] | None = None,
        max_retries: int = 2,
        task_id: str | None = None,
    ) -> dict[str, Any]:
        if status not in VALID_TASK_STATES:
            raise ValueError(f"Invalid task status: {status}")
        tid = task_id or new_id("task")
        now = utc_now()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO tasks (
                    task_id, run_id, project_id, parent_task_id, title, description, objective,
                    assigned_agent, status, priority, dependencies_json, input_artifacts_json,
                    expected_output, acceptance_criteria_json, retry_count, max_retries,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '[]', ?, ?, 0, ?, ?, ?)
                """,
                (
                    tid,
                    run_id,
                    project_id,
                    parent_task_id,
                    title,
                    description,
                    objective,
                    assigned_agent,
                    status,
                    priority,
                    json.dumps(dependencies or []),
                    expected_output,
                    json.dumps(acceptance_criteria or []),
                    max_retries,
                    now,
                    now,
                ),
            )
            self._conn.commit()
        return self.get_task(tid)  # type: ignore[return-value]

    def update_task(
        self,
        task_id: str,
        status: str | None = None,
        retry_count: int | None = None,
        output_artifact_id: str | None = None,
        error: str | None = None,
        input_artifacts: list[str] | None = None,
    ) -> dict[str, Any]:
        if status is not None and status not in VALID_TASK_STATES:
            raise ValueError(f"Invalid task status: {status}")
        now = utc_now()
        with self._lock:
            current = self._conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
            if current is None:
                raise KeyError(f"Task not found: {task_id}")
            self._conn.execute(
                """
                UPDATE tasks
                SET status=?, retry_count=?, output_artifact_id=?, error=?, input_artifacts_json=?, updated_at=?
                WHERE task_id=?
                """,
                (
                    status if status is not None else current["status"],
                    retry_count if retry_count is not None else current["retry_count"],
                    output_artifact_id if output_artifact_id is not None else current["output_artifact_id"],
                    error if error is not None else (None if status == "COMPLETED" else current["error"]),
                    json.dumps(input_artifacts) if input_artifacts is not None else current["input_artifacts_json"],
                    now,
                    task_id,
                ),
            )
            self._conn.commit()
        return self.get_task(task_id)  # type: ignore[return-value]

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        return self._row_to_dict(row)

    def list_tasks(self, project_id: str | None = None, run_id: str | None = None) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if project_id:
            clauses.append("project_id = ?")
            params.append(project_id)
        if run_id:
            clauses.append("run_id = ?")
            params.append(run_id)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            rows = self._conn.execute(f"SELECT * FROM tasks{where} ORDER BY created_at ASC", params).fetchall()
        return [self._row_to_dict(r) for r in rows if r is not None]

    # ── Executions ──────────────────────────────────────────────────────
    def record_execution_start(
        self,
        project_id: str,
        task_id: str,
        agent_id: str,
        run_id: str | None = None,
        retry_count: int = 0,
        prompt_summary: str = "",
    ) -> dict[str, Any]:
        eid = new_id("exec")
        now = utc_now()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO executions (
                    execution_id, run_id, project_id, task_id, agent_id, state,
                    prompt_summary, retry_count, started_at
                ) VALUES (?, ?, ?, ?, ?, 'RUNNING', ?, ?, ?)
                """,
                (eid, run_id, project_id, task_id, agent_id, prompt_summary, retry_count, now),
            )
            self._conn.commit()
        return self.get_execution(eid)  # type: ignore[return-value]

    def record_execution_finish(
        self,
        execution_id: str,
        state: str,
        provider: str = "",
        model: str = "",
        output_summary: str = "",
        tool_history: list[dict[str, Any]] | None = None,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        estimated_cost_usd: float = 0.0,
        execution_mode: str = "deterministic_fallback",
        fallback_used: bool = True,
        validation_result: str = "PENDING",
        error: str | None = None,
    ) -> dict[str, Any]:
        now = utc_now()
        with self._lock:
            self._conn.execute(
                """
                UPDATE executions
                SET state=?, provider=?, model=?, output_summary=?, tool_history_json=?,
                    prompt_tokens=?, completion_tokens=?, estimated_cost_usd=?,
                    execution_mode=?, fallback_used=?, validation_result=?, error=?, completed_at=?
                WHERE execution_id=?
                """,
                (
                    state,
                    provider,
                    model,
                    output_summary,
                    json.dumps(tool_history or []),
                    prompt_tokens,
                    completion_tokens,
                    estimated_cost_usd,
                    execution_mode,
                    1 if fallback_used else 0,
                    validation_result,
                    error,
                    now,
                    execution_id,
                ),
            )
            self._conn.commit()
        return self.get_execution(execution_id)  # type: ignore[return-value]

    def get_execution(self, execution_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM executions WHERE execution_id = ?", (execution_id,)).fetchone()
        return self._row_to_dict(row)

    def list_executions(self, project_id: str | None = None, run_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if project_id:
            clauses.append("project_id = ?")
            params.append(project_id)
        if run_id:
            clauses.append("run_id = ?")
            params.append(run_id)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM executions{where} ORDER BY started_at DESC LIMIT ?", params
            ).fetchall()
        return [self._row_to_dict(r) for r in rows if r is not None]

    # ── Artifacts ───────────────────────────────────────────────────────
    def create_artifact(
        self,
        project_id: str,
        created_by_agent: str,
        artifact_type: str,
        title: str,
        content_text: str,
        task_id: str | None = None,
        run_id: str | None = None,
        file_path: str | None = None,
        version: int = 1,
        status: str = "REVIEW",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        aid = new_id("art")
        now = utc_now()
        digest = sha256_text(content_text)
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO artifacts (
                    artifact_id, project_id, task_id, run_id, created_by_agent, artifact_type,
                    title, file_path, content_text, sha256, version, status, metadata_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    aid,
                    project_id,
                    task_id,
                    run_id,
                    created_by_agent,
                    artifact_type,
                    title,
                    file_path,
                    content_text,
                    digest,
                    version,
                    status,
                    json.dumps(metadata or {}),
                    now,
                ),
            )
            self._conn.commit()
        return self.get_artifact(aid)  # type: ignore[return-value]

    def get_artifact(self, artifact_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM artifacts WHERE artifact_id = ?", (artifact_id,)).fetchone()
        return self._row_to_dict(row)

    def list_artifacts(self, project_id: str | None = None, run_id: str | None = None) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if project_id:
            clauses.append("project_id = ?")
            params.append(project_id)
        if run_id:
            clauses.append("run_id = ?")
            params.append(run_id)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            rows = self._conn.execute(f"SELECT * FROM artifacts{where} ORDER BY created_at DESC, rowid DESC", params).fetchall()
        return [self._row_to_dict(r) for r in rows if r is not None]

    # ── Assets & Strict Governance ──────────────────────────────────────
    def _asset_file_sha256(self, file_path: str) -> str:
        """Hash the asset's real file; empty when it does not exist."""
        path = self.asset_root / file_path
        return sha256_file(path) if path.is_file() else ""

    def _require_approval(self, asset_id: str, action_type: str, approval_id: str | None) -> None:
        """Accept only an unused human approval for this action on this asset's current version. Caller holds the lock."""

        def refuse(reason: str) -> AssetGovernanceError:
            return AssetGovernanceError(f"Refusing '{action_type}' on asset '{asset_id}': {reason}")

        if not approval_id:
            raise refuse("a human approval record is required.")
        approval = self._conn.execute("SELECT * FROM approvals WHERE approval_id = ?", (approval_id,)).fetchone()
        if approval is None or approval["status"] != "APPROVED":
            raise refuse(f"approval '{approval_id}' is not APPROVED.")
        if approval["asset_id"] != asset_id or approval["action_type"] != action_type:
            raise refuse(
                f"approval '{approval_id}' was granted for '{approval['action_type']}' on asset '{approval['asset_id']}'."
            )
        if self._conn.execute("SELECT 1 FROM asset_history WHERE approval_id = ?", (approval_id,)).fetchone():
            raise refuse(f"approval '{approval_id}' has already been used.")
        registered = self._conn.execute(
            "SELECT MAX(created_at) AS at FROM asset_history WHERE asset_id = ? AND action IN ('REGISTER', 'VERSION_UPDATE')",
            (asset_id,),
        ).fetchone()
        if registered["at"] and approval["created_at"] < registered["at"]:
            raise refuse(f"approval '{approval_id}' was requested for an older version.")
        if action_type == "approve_asset":
            asset = self._conn.execute("SELECT file_path FROM assets WHERE asset_id = ?", (asset_id,)).fetchone()
            current_sha = self._asset_file_sha256(asset["file_path"])
            if not current_sha:
                raise refuse(f"file '{asset['file_path']}' does not exist.")
            if current_sha != approval["asset_sha256"]:
                raise refuse("the file changed after approval was requested.")

    def register_asset(
        self,
        project_id: str,
        asset_id: str,
        name: str,
        category: str,
        file_path: str,
        file_format: str = "",
        dimensions: str = "",
        source: str = "",
        style_reference: str = "",
        sha256: str = "",
        status: str = "CONCEPT",
        qa_status: str = "PENDING",
        actor: str = "system",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if status not in VALID_ASSET_STATES:
            raise ValueError(f"Invalid asset state: {status}")
        if status == "APPROVED":
            raise AssetGovernanceError(
                f"Asset '{asset_id}' cannot be registered as APPROVED; it must pass QA and receive human approval first."
            )
        now = utc_now()
        with self._lock:
            existing = self._conn.execute("SELECT * FROM assets WHERE asset_id = ?", (asset_id,)).fetchone()
            if existing is not None:
                if existing["status"] == "APPROVED":
                    raise AssetGovernanceError(
                        f"Asset '{asset_id}' is APPROVED and cannot be overwritten without explicit human approval."
                    )
                new_version = int(existing["version"]) + 1
                self._conn.execute(
                    """
                    UPDATE assets
                    SET name=?, category=?, version=?, file_path=?, file_format=?, dimensions=?,
                        source=?, style_reference=?, sha256=?, status=?, qa_status=?, metadata_json=?, updated_at=?
                    WHERE asset_id=?
                    """,
                    (
                        name,
                        category,
                        new_version,
                        file_path,
                        file_format,
                        dimensions,
                        source,
                        style_reference,
                        sha256,
                        status,
                        qa_status,
                        json.dumps(metadata or {}),
                        now,
                        asset_id,
                    ),
                )
                prev_status = existing["status"]
                action = "VERSION_UPDATE"
            else:
                new_version = 1
                self._conn.execute(
                    """
                    INSERT INTO assets (
                        asset_id, project_id, name, category, version, file_path, file_format,
                        dimensions, source, style_reference, sha256, status, qa_status, metadata_json,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        asset_id,
                        project_id,
                        name,
                        category,
                        new_version,
                        file_path,
                        file_format,
                        dimensions,
                        source,
                        style_reference,
                        sha256,
                        status,
                        qa_status,
                        json.dumps(metadata or {}),
                        now,
                        now,
                    ),
                )
                prev_status = None
                action = "REGISTER"

            self._conn.execute(
                """
                INSERT INTO asset_history (history_id, asset_id, version, action, actor, previous_status, new_status, sha256, note, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (new_id("ah"), asset_id, new_version, action, actor, prev_status, status, sha256, f"{action} v{new_version}", now),
            )
            self._conn.commit()
        return self.get_asset(asset_id)  # type: ignore[return-value]

    def transition_asset_status(
        self,
        asset_id: str,
        new_status: str,
        actor: str,
        approval_id: str | None = None,
        note: str = "",
        qa_status: str | None = None,
    ) -> dict[str, Any]:
        if new_status not in VALID_ASSET_STATES:
            raise ValueError(f"Invalid asset state: {new_status}")
        now = utc_now()
        with self._lock:
            existing = self._conn.execute("SELECT * FROM assets WHERE asset_id = ?", (asset_id,)).fetchone()
            if existing is None:
                raise KeyError(f"Asset not found: {asset_id}")
            prev = existing["status"]
            sha256 = existing["sha256"]
            if new_status == "APPROVED":
                effective_qa = qa_status if qa_status is not None else existing["qa_status"]
                if effective_qa != "PASS":
                    raise AssetGovernanceError(
                        f"Asset '{asset_id}' cannot be APPROVED while qa_status is '{effective_qa}'; PASS is required."
                    )
                self._require_approval(asset_id, "approve_asset", approval_id)
                sha256 = self._asset_file_sha256(existing["file_path"])  # record what was approved, not what was claimed
            elif prev == "APPROVED":
                # Leaving APPROVED is what unlocks overwriting, so it needs the overwrite approval.
                self._require_approval(asset_id, "overwrite_approved_asset", approval_id)
            self._conn.execute(
                "UPDATE assets SET status=?, qa_status=?, sha256=?, updated_at=? WHERE asset_id=?",
                (new_status, qa_status if qa_status is not None else existing["qa_status"], sha256, now, asset_id),
            )
            self._conn.execute(
                """
                INSERT INTO asset_history (history_id, asset_id, version, action, actor, previous_status, new_status, sha256, approval_id, note, created_at)
                VALUES (?, ?, ?, 'STATUS_CHANGE', ?, ?, ?, ?, ?, ?, ?)
                """,
                (new_id("ah"), asset_id, existing["version"], actor, prev, new_status, sha256, approval_id, note, now),
            )
            self._conn.commit()
        return self.get_asset(asset_id)  # type: ignore[return-value]

    def delete_asset(self, asset_id: str, actor: str, approval_id: str | None = None) -> None:
        with self._lock:
            existing = self._conn.execute("SELECT * FROM assets WHERE asset_id = ?", (asset_id,)).fetchone()
            if existing is None:
                raise KeyError(f"Asset not found: {asset_id}")
            if existing["status"] == "APPROVED":
                self._require_approval(asset_id, "delete_approved_asset", approval_id)
            self._conn.execute(
                """
                INSERT INTO asset_history (history_id, asset_id, version, action, actor, previous_status, new_status, sha256, approval_id, note, created_at)
                VALUES (?, ?, ?, 'DELETE', ?, ?, 'DELETED', ?, ?, 'Asset deleted', ?)
                """,
                (new_id("ah"), asset_id, existing["version"], actor, existing["status"], existing["sha256"], approval_id, utc_now()),
            )
            self._conn.execute("DELETE FROM assets WHERE asset_id = ?", (asset_id,))
            self._conn.commit()

    def get_asset(self, asset_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM assets WHERE asset_id = ?", (asset_id,)).fetchone()
        return self._row_to_dict(row)

    def list_assets(self, project_id: str | None = None) -> list[dict[str, Any]]:
        query = "SELECT * FROM assets"
        params: list[Any] = []
        if project_id:
            query += " WHERE project_id = ?"
            params.append(project_id)
        query += " ORDER BY updated_at DESC"
        with self._lock:
            rows = self._conn.execute(query, params).fetchall()
        return [self._row_to_dict(r) for r in rows if r is not None]

    # ── Approvals ───────────────────────────────────────────────────────
    def create_approval(
        self,
        project_id: str,
        action_type: str,
        requested_by_agent: str,
        title: str,
        description: str,
        run_id: str | None = None,
        task_id: str | None = None,
        asset_id: str | None = None,
        diff_preview: str = "",
    ) -> dict[str, Any]:
        aid = new_id("appr")
        now = utc_now()
        with self._lock:
            asset = self._conn.execute("SELECT file_path FROM assets WHERE asset_id = ?", (asset_id,)).fetchone()
            asset_sha256 = self._asset_file_sha256(asset["file_path"]) if asset else ""
            self._conn.execute(
                """
                INSERT INTO approvals (
                    approval_id, project_id, run_id, task_id, asset_id, asset_sha256, action_type,
                    requested_by_agent, title, description, diff_preview, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', ?)
                """,
                (aid, project_id, run_id, task_id, asset_id, asset_sha256, action_type, requested_by_agent, title, description, diff_preview, now),
            )
            self._conn.commit()
        self.emit_event("approval.requested", requested_by_agent, f"Approval requested: {title}", project_id, run_id, {"approval_id": aid})
        return self.get_approval(aid)  # type: ignore[return-value]

    def decide_approval(self, approval_id: str, decision: str, decided_by: str = "human", note: str = "") -> dict[str, Any]:
        if decision not in {"APPROVED", "REJECTED"}:
            raise ValueError("Decision must be APPROVED or REJECTED")
        now = utc_now()
        with self._lock:
            row = self._conn.execute("SELECT * FROM approvals WHERE approval_id = ?", (approval_id,)).fetchone()
            if row is None:
                raise KeyError(f"Approval not found: {approval_id}")
            self._conn.execute(
                "UPDATE approvals SET status=?, decided_by=?, decision_note=?, decided_at=? WHERE approval_id=?",
                (decision, decided_by, note, now, approval_id),
            )
            self._conn.commit()
        self.emit_event(
            f"approval.{decision.lower()}",
            decided_by,
            f"Approval {decision}: {row['title']}",
            row["project_id"],
            row["run_id"],
            {"approval_id": approval_id},
        )
        return self.get_approval(approval_id)  # type: ignore[return-value]

    def get_approval(self, approval_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM approvals WHERE approval_id = ?", (approval_id,)).fetchone()
        return self._row_to_dict(row)

    def list_approvals(self, project_id: str | None = None, status: str | None = None) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if project_id:
            clauses.append("project_id = ?")
            params.append(project_id)
        if status:
            clauses.append("status = ?")
            params.append(status)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            rows = self._conn.execute(f"SELECT * FROM approvals{where} ORDER BY created_at DESC", params).fetchall()
        return [self._row_to_dict(r) for r in rows if r is not None]

    # ── Memory Entries ──────────────────────────────────────────────────
    def add_memory(
        self,
        project_id: str,
        scope: str,
        key: str,
        content: str,
        created_by: str,
        entity_id: str = "",
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        mid = new_id("mem")
        now = utc_now()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO memory_entries (memory_id, project_id, scope, entity_id, key, content, tags_json, created_by, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (mid, project_id, scope, entity_id, key, content, json.dumps(tags or []), created_by, now),
            )
            self._conn.commit()
        return {
            "memory_id": mid,
            "project_id": project_id,
            "scope": scope,
            "entity_id": entity_id,
            "key": key,
            "content": content,
            "tags": tags or [],
            "created_by": created_by,
            "created_at": now,
        }

    def list_memory(
        self,
        project_id: str | None = None,
        scope: str | None = None,
        entity_id: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if project_id:
            clauses.append("project_id = ?")
            params.append(project_id)
        if scope:
            clauses.append("scope = ?")
            params.append(scope)
        if entity_id:
            clauses.append("entity_id = ?")
            params.append(entity_id)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM memory_entries{where} ORDER BY created_at DESC LIMIT ?", params
            ).fetchall()
        return [self._row_to_dict(r) for r in rows if r is not None]

    # ── Tool Invocations & Model Usage ──────────────────────────────────
    def record_tool_invocation(
        self,
        agent_id: str,
        tool_name: str,
        input_data: dict[str, Any],
        output_data: dict[str, Any],
        status: str,
        duration_ms: int,
        project_id: str | None = None,
        run_id: str | None = None,
        task_id: str | None = None,
        error: str | None = None,
    ) -> dict[str, Any]:
        iid = new_id("tool")
        now = utc_now()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO tool_invocations (
                    invocation_id, project_id, run_id, task_id, agent_id, tool_name,
                    input_json, output_json, status, error, duration_ms, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    iid,
                    project_id,
                    run_id,
                    task_id,
                    agent_id,
                    tool_name,
                    json.dumps(input_data),
                    json.dumps(output_data),
                    status,
                    error,
                    duration_ms,
                    now,
                ),
            )
            self._conn.commit()
        return {"invocation_id": iid, "tool_name": tool_name, "status": status, "duration_ms": duration_ms}

    def list_tool_invocations(self, project_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        query = "SELECT * FROM tool_invocations"
        params: list[Any] = []
        if project_id:
            query += " WHERE project_id = ?"
            params.append(project_id)
        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(query, params).fetchall()
        return [self._row_to_dict(r) for r in rows if r is not None]

    def record_model_usage(
        self,
        agent_id: str,
        provider: str,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        estimated_cost_usd: float,
        latency_ms: int,
        fallback_used: bool = False,
        project_id: str | None = None,
        run_id: str | None = None,
        task_id: str | None = None,
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO model_usage (
                    usage_id, project_id, run_id, task_id, agent_id, provider, model,
                    prompt_tokens, completion_tokens, estimated_cost_usd, latency_ms, fallback_used, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_id("mu"),
                    project_id,
                    run_id,
                    task_id,
                    agent_id,
                    provider,
                    model,
                    prompt_tokens,
                    completion_tokens,
                    estimated_cost_usd,
                    latency_ms,
                    1 if fallback_used else 0,
                    utc_now(),
                ),
            )
            self._conn.commit()

    def get_usage_summary(self, project_id: str | None = None) -> dict[str, Any]:
        where = " WHERE project_id = ?" if project_id else ""
        params = [project_id] if project_id else []
        with self._lock:
            row = self._conn.execute(
                f"""
                SELECT
                    COUNT(*) as calls,
                    COALESCE(SUM(prompt_tokens), 0) as prompt_tokens,
                    COALESCE(SUM(completion_tokens), 0) as completion_tokens,
                    COALESCE(SUM(estimated_cost_usd), 0.0) as estimated_cost_usd,
                    COALESCE(SUM(fallback_used), 0) as fallback_calls
                FROM model_usage{where}
                """,
                params,
            ).fetchone()
        return dict(row) if row else {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "estimated_cost_usd": 0.0, "fallback_calls": 0}
