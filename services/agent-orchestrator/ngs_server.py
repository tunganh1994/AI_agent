"""Zero-dependency HTTP REST + Studio UI server for NEXUS GAME STUDIO."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
_ORCH_DIR = Path(__file__).resolve().parent
if str(_ORCH_DIR) not in sys.path:
    sys.path.insert(0, str(_ORCH_DIR))

from memory.ngs_memory import AssetGovernanceError, MemoryStore, new_id  # noqa: E402
from ngs_orchestrator import AgentOrchestrator  # noqa: E402
from ngs_orchestrator.orchestrator import DependencyError, DuplicateRunError  # noqa: E402
from services.model_gateway_bridge import ModelRouter, ModelSelectionError, ModelSelector, UnifiedModelRegistry  # noqa: E402
from services.ngs_config import redact_secrets  # noqa: E402

STUDIO_HTML_PATH = _ORCH_DIR / "studio_ui.html"


def _allowed_hostnames() -> set[str]:
    """Hostnames this server answers to. Set NGS_ALLOWED_HOSTS (comma-separated) to add more."""
    extra = os.environ.get("NGS_ALLOWED_HOSTS", "")
    return {"localhost", "127.0.0.1", "::1", *(h.strip().lower() for h in extra.split(",") if h.strip())}


SESSION_COOKIE = "ngs_session"
MIN_TOKEN_LENGTH = 16
MAX_LOGIN_BODY = 4096
MAX_DISCARDED_BODY = 1024 * 1024


def load_or_create_token(path: Path) -> str:
    """Return the API login token, generating one on first start. Delete the file to rotate it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        token = path.read_text(encoding="utf-8").strip()
        if len(token) < MIN_TOKEN_LENGTH:
            raise RuntimeError(f"{path} must hold a token of at least {MIN_TOKEN_LENGTH} characters; delete it to generate one.")
        return token
    token = secrets.token_urlsafe(32)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(token)
    return token


class NGSAppState:
    def __init__(self, db_path: str | Path | None = None, repo_root: Path | None = None) -> None:
        self.repo_root = (repo_root or REPO_ROOT).resolve()
        resolved_db = db_path or (self.repo_root / "data" / "ngs_studio.sqlite3")
        self.store = MemoryStore(resolved_db)
        self.auth_token = load_or_create_token(self.repo_root / "data" / "auth_token")
        # The browser holds this derived value, never the token itself; rotating the token ends every session.
        self.session_value = hmac.new(self.auth_token.encode(), b"ngs-session", hashlib.sha256).hexdigest()
        self.orchestrator = AgentOrchestrator(store=self.store, repo_root=self.repo_root)


def create_handler(state: NGSAppState):
    class NGSRequestHandler(BaseHTTPRequestHandler):
        timeout = 30  # seconds a client may stall while sending a request

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            # Keep stdout clean for structured logs / tests
            return

        def _send_json(self, status: int, payload: Any, headers: dict[str, str] | None = None) -> None:
            raw = json.dumps(payload, default=str).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            for name, value in (headers or {}).items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(raw)

        def _refuse(self, status: int, payload: dict[str, Any]) -> None:
            """Answer without using the body, but read it first: closing with unread data resets the connection."""
            remaining = min(self._content_length(), MAX_DISCARDED_BODY)
            while remaining > 0:
                chunk = self.rfile.read(min(remaining, 65536))
                if not chunk:
                    break
                remaining -= len(chunk)
            self._send_json(status, payload)

        def _content_length(self) -> int:
            try:
                return max(0, int(self.headers.get("Content-Length", "0")))
            except ValueError:
                return 0

        def _reject_foreign_request(self) -> bool:
            """Block other websites from using the user's browser to reach this unauthenticated API.

            The Host check stops DNS rebinding; the Origin check stops cross-site POSTs. Tools such as
            curl or Invoke-RestMethod send no Origin and are unaffected.
            """
            host = self.headers.get("Host", "")
            try:
                hostname = urlparse(f"//{host}").hostname
            except ValueError:
                hostname = None
            origin = self.headers.get("Origin")
            if hostname not in _allowed_hostnames():
                error = "Host not allowed (see NGS_ALLOWED_HOSTS)."
            elif origin is not None and origin.lower() != f"http://{host}".lower():
                error = "Cross-origin requests are not allowed."
            else:
                return False
            self._refuse(403, {"error": error, "code": "FOREIGN_REQUEST"})
            return True

        def _is_authenticated(self) -> bool:
            scheme, _, token = self.headers.get("Authorization", "").partition(" ")
            if scheme.lower() == "bearer" and hmac.compare_digest(token.strip().encode(), state.auth_token.encode()):
                return True
            for part in self.headers.get("Cookie", "").split(";"):
                name, _, value = part.strip().partition("=")
                if name == SESSION_COOKIE and hmac.compare_digest(value.encode(), state.session_value.encode()):
                    return True
            return False

        def _reject_unauthenticated(self) -> bool:
            if self._is_authenticated():
                return False
            self._refuse(401, {"error": "Login required.", "code": "AUTH_REQUIRED"})
            return True

        def _login(self) -> None:
            if self._content_length() > MAX_LOGIN_BODY:
                self._refuse(413, {"error": "Request too large."})
                return
            token = str(self._read_json().get("token", "")).strip()
            if not hmac.compare_digest(token.encode(), state.auth_token.encode()):
                self._send_json(401, {"error": "Wrong token.", "code": "AUTH_FAILED"})
                return
            cookie = f"{SESSION_COOKIE}={state.session_value}; Path=/; HttpOnly; SameSite=Strict"
            self._send_json(200, {"status": "ok"}, {"Set-Cookie": cookie})

        def _read_json(self) -> dict[str, Any]:
            length = self._content_length()
            if length <= 0:
                return {}
            body = self.rfile.read(length).decode("utf-8")
            return json.loads(body) if body.strip() else {}

        def do_GET(self) -> None:  # noqa: N802
            if self._reject_foreign_request():
                return
            parsed = urlparse(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)
            project_id = qs.get("project_id", [None])[0]
            run_id = qs.get("run_id", [None])[0]
            if path not in ("/", "/index.html", "/api/health") and self._reject_unauthenticated():
                return

            try:
                if path == "/" or path == "/index.html":
                    if not STUDIO_HTML_PATH.exists():
                        self._send_json(404, {"error": "studio_ui.html not found"})
                        return
                    html = STUDIO_HTML_PATH.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(html)))
                    self.send_header("X-Frame-Options", "DENY")  # no clickjacking of the Approve button
                    self.end_headers()
                    self.wfile.write(html)
                    return

                if path == "/api/health":
                    self._send_json(200, {"status": "ok", "service": "nexus-game-studio", "runtime": "python-3.13"})
                elif path == "/api/dashboard":
                    projects = state.store.list_projects()
                    tasks = state.store.list_tasks(project_id=project_id)
                    runs = state.store.list_runs(project_id=project_id)
                    approvals = state.store.list_approvals(project_id=project_id, status="PENDING")
                    assets = state.store.list_assets(project_id=project_id)
                    usage = state.store.get_usage_summary(project_id=project_id)
                    self._send_json(
                        200,
                        {
                            "projects_count": len(projects),
                            "agents_count": len(state.orchestrator.list_agents()),
                            "runs_count": len(runs),
                            "tasks_count": len(tasks),
                            "tasks_completed": sum(1 for t in tasks if t["status"] == "COMPLETED"),
                            "tasks_failed": sum(1 for t in tasks if t["status"] == "FAILED"),
                            "pending_approvals": len(approvals),
                            "assets_count": len(assets),
                            "assets_approved": sum(1 for a in assets if a["status"] == "APPROVED"),
                            "usage": usage,
                            "recent_runs": runs[:5],
                        },
                    )
                elif path == "/api/projects":
                    self._send_json(200, {"projects": state.store.list_projects()})
                elif path == "/api/agents":
                    self._send_json(200, {"agents": state.orchestrator.list_agents()})
                elif path == "/api/runs":
                    self._send_json(200, {"runs": state.store.list_runs(project_id=project_id)})
                elif path.startswith("/api/runs/") and path.count("/") == 3:
                    rid = path[len("/api/runs/") :].strip("/")
                    run = state.store.get_run(rid)
                    if run is None:
                        self._send_json(404, {"error": f"Workflow run not found: {rid}"})
                        return
                    self._send_json(
                        200,
                        {
                            "run": run,
                            "tasks": state.store.list_tasks(project_id=run["project_id"], run_id=rid),
                            "executions": state.store.list_executions(project_id=run["project_id"], run_id=rid),
                            "artifacts": state.store.list_artifacts(project_id=run["project_id"], run_id=rid),
                        },
                    )
                elif path == "/api/events/stream":
                    after_id = int(qs.get("after_id", ["0"])[0])
                    max_seconds = min(float(qs.get("max_seconds", ["10"])[0]), 60.0)
                    deadline = time.monotonic() + max_seconds
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    cursor = after_id
                    while time.monotonic() < deadline:
                        new_events = list(reversed(state.store.list_events(project_id=project_id, after_id=cursor, limit=50)))
                        for ev in new_events:
                            cursor = max(cursor, int(ev["event_id"]))
                            frame = f"id: {ev['event_id']}\nevent: {ev['event_type']}\ndata: {json.dumps(ev, default=str)}\n\n"
                            try:
                                self.wfile.write(frame.encode("utf-8"))
                                self.wfile.flush()
                            except OSError:
                                return
                        if max_seconds <= 1.0 and new_events:
                            break
                        time.sleep(0.2)
                    try:
                        self.wfile.write(b": stream-end\n\n")
                        self.wfile.flush()
                    except OSError:
                        pass
                    return
                elif path == "/api/tasks":
                    self._send_json(200, {"tasks": state.store.list_tasks(project_id=project_id, run_id=run_id)})
                elif path == "/api/executions":
                    self._send_json(200, {"executions": state.store.list_executions(project_id=project_id, run_id=run_id)})
                elif path == "/api/artifacts":
                    self._send_json(200, {"artifacts": state.store.list_artifacts(project_id=project_id, run_id=run_id)})
                elif path == "/api/assets":
                    self._send_json(200, {"assets": state.store.list_assets(project_id=project_id)})
                elif path == "/api/approvals":
                    status = qs.get("status", [None])[0]
                    self._send_json(200, {"approvals": state.store.list_approvals(project_id=project_id, status=status)})
                elif path == "/api/models":
                    self._send_json(200, {"providers": state.orchestrator.gateway.list_providers()})
                elif path == "/api/models/selection":
                    selector = ModelSelector()
                    try:
                        res = selector.select(verify_checksum=qs.get("verify", ["true"])[0].lower() in ("1", "true", "yes"))
                        self._send_json(200, {"ok": True, "selection": res.to_dict()})
                    except ModelSelectionError as exc:
                        self._send_json(
                            503,
                            {
                                "ok": False,
                                "error": str(exc),
                                "code": "MODEL_SELECTION_FAILED",
                                "hardware": exc.hardware,
                                "attempts": exc.attempts,
                            },
                        )
                elif path == "/api/models/router":
                    _asset_tools = REPO_ROOT / "tools" / "asset-tools"
                    if str(_asset_tools) not in sys.path:
                        sys.path.insert(0, str(_asset_tools))
                    from ngs_graphics import GraphicsProviderRegistry  # noqa: E402

                    ureg = UnifiedModelRegistry.from_config(graphics_registry=GraphicsProviderRegistry())
                    router = ModelRouter(ureg)
                    self._send_json(
                        200,
                        {
                            "capabilities": router.capabilities.summary(),
                            "models": ureg.list_all(),
                            "scheduler": router.scheduler.state(),
                        },
                    )
                elif path == "/api/tools":
                    self._send_json(200, {"tools": state.orchestrator.tools.list_tools()})
                elif path == "/api/tool-invocations":
                    self._send_json(200, {"invocations": state.store.list_tool_invocations(project_id=project_id)})
                elif path == "/api/memory":
                    scope = qs.get("scope", [None])[0]
                    self._send_json(200, {"entries": state.store.list_memory(project_id=project_id, scope=scope)})
                elif path == "/api/events":
                    after_id = int(qs.get("after_id", ["0"])[0])
                    self._send_json(200, {"events": state.store.list_events(project_id=project_id, after_id=after_id)})
                elif path == "/api/usage":
                    self._send_json(200, state.store.get_usage_summary(project_id=project_id))
                else:
                    self._send_json(404, {"error": f"Not found: {path}"})
            except Exception as exc:
                self._send_json(500, {"error": redact_secrets(str(exc)), "trace": redact_secrets(traceback.format_exc())})

        def do_POST(self) -> None:  # noqa: N802
            if self._reject_foreign_request():
                return
            parsed = urlparse(self.path)
            path = parsed.path
            if path != "/api/login" and self._reject_unauthenticated():
                return
            try:
                if path == "/api/login":
                    self._login()
                    return
                if path == "/api/logout":
                    self._send_json(200, {"status": "ok"}, {"Set-Cookie": f"{SESSION_COOKIE}=; Path=/; Max-Age=0"})
                    return
                body = self._read_json()

                if path == "/api/projects":
                    pid = str(body.get("project_id", "")).strip()
                    name = str(body.get("name", pid)).strip()
                    if not pid:
                        self._send_json(400, {"error": "project_id is required"})
                        return
                    project = state.store.upsert_project(
                        project_id=pid,
                        name=name,
                        genre=str(body.get("genre", "")),
                        engine=str(body.get("engine", "godot")),
                        status=str(body.get("status", "ACTIVE")),
                    )
                    self._send_json(201, {"project": project})
                    return

                if path == "/api/runs":
                    pid = str(body.get("project_id", "MONSTERBOUND"))
                    req_text = str(body.get("request_text", "")).strip()
                    run_async = bool(body.get("async", False))
                    if not req_text:
                        self._send_json(400, {"error": "request_text is required"})
                        return
                    if run_async:
                        if state.store.get_project(pid) is None:
                            raise KeyError(f"Project not found: {pid}")
                        normalized = req_text.strip().lower()
                        expected_rid = new_id("run")
                        run = state.store.create_run(
                            project_id=pid,
                            request_text=req_text,
                            run_id=expected_rid,
                            is_duplicate=lambda other: other.strip().lower() == normalized,
                        )
                        if run["run_id"] != expected_rid:
                            raise DuplicateRunError(
                                f"Duplicate active run '{run['run_id']}' is already RUNNING for project '{pid}'."
                            )
                        rid = run["run_id"]

                        def _bg_execute() -> None:
                            try:
                                state.orchestrator.resume_run(rid)
                            except Exception as bg_exc:
                                state.store.emit_event(
                                    "run.failed",
                                    "orchestrator",
                                    redact_secrets(str(bg_exc)),
                                    pid,
                                    rid,
                                )

                        threading.Thread(target=_bg_execute, name=f"ngs-run-{rid}", daemon=True).start()
                        self._send_json(202, {"run": run, "async": True, "poll_url": f"/api/runs/{rid}"})
                        return
                    result = state.orchestrator.run_vertical_slice(project_id=pid, request_text=req_text)
                    self._send_json(201, result)
                    return

                if path.startswith("/api/runs/") and path.endswith("/resume"):
                    run_id = path[len("/api/runs/") : -len("/resume")].strip("/")
                    result = state.orchestrator.resume_run(run_id)
                    self._send_json(200, result)
                    return

                if path == "/api/assets":
                    asset = state.store.register_asset(
                        project_id=str(body.get("project_id", "MONSTERBOUND")),
                        asset_id=str(body["asset_id"]),
                        name=str(body["name"]),
                        category=str(body.get("category", "concept")),
                        file_path=str(body["file_path"]),
                        file_format=str(body.get("file_format", "")),
                        dimensions=str(body.get("dimensions", "")),
                        source=str(body.get("source", "studio-ui")),
                        style_reference=str(body.get("style_reference", "")),
                        sha256=str(body.get("sha256", "")),
                        status=str(body.get("status", "CONCEPT")),
                        actor=str(body.get("actor", "user")),
                    )
                    self._send_json(201, {"asset": asset})
                    return

                if path.startswith("/api/assets/") and path.endswith("/status"):
                    asset_id = path[len("/api/assets/") : -len("/status")].strip("/")
                    asset = state.store.transition_asset_status(
                        asset_id=asset_id,
                        new_status=str(body["status"]),
                        actor=str(body.get("actor", "user")),
                        approval_id=body.get("approval_id"),
                        note=str(body.get("note", "")),
                        qa_status=body.get("qa_status"),
                    )
                    self._send_json(200, {"asset": asset})
                    return

                if path == "/api/approvals":
                    appr = state.store.create_approval(
                        project_id=str(body.get("project_id", "MONSTERBOUND")),
                        action_type=str(body.get("action_type", "general")),
                        requested_by_agent=str(body.get("requested_by_agent", "user")),
                        title=str(body["title"]),
                        description=str(body.get("description", "")),
                        asset_id=body.get("asset_id"),
                        diff_preview=str(body.get("diff_preview", "")),
                    )
                    self._send_json(201, {"approval": appr})
                    return

                if path.startswith("/api/approvals/") and path.endswith("/decide"):
                    appr_id = path[len("/api/approvals/") : -len("/decide")].strip("/")
                    appr = state.store.decide_approval(
                        approval_id=appr_id,
                        decision=str(body["decision"]),
                        decided_by=str(body.get("decided_by", "human")),
                        note=str(body.get("note", "")),
                    )
                    self._send_json(200, {"approval": appr})
                    return

                if path.startswith("/api/models/") and path.endswith("/health"):
                    provider_id = path[len("/api/models/") : -len("/health")].strip("/")
                    health = state.orchestrator.gateway.check_health(provider_id)
                    self._send_json(200, health)
                    return

                self._send_json(404, {"error": f"Not found: {path}"})
            except DuplicateRunError as exc:
                self._send_json(409, {"error": str(exc), "code": "DUPLICATE_RUN"})
            except DependencyError as exc:
                self._send_json(409, {"error": str(exc), "code": "DEPENDENCY_BLOCKED"})
            except AssetGovernanceError as exc:
                self._send_json(409, {"error": str(exc), "code": "ASSET_GOVERNANCE_VIOLATION"})
            except PermissionError as exc:
                self._send_json(403, {"error": str(exc), "code": "PERMISSION_DENIED"})
            except KeyError as exc:
                self._send_json(404, {"error": str(exc)})
            except Exception as exc:
                self._send_json(500, {"error": redact_secrets(str(exc))})

    return NGSRequestHandler


def create_server(host: str = "127.0.0.1", port: int = 8787, db_path: str | Path | None = None, repo_root: Path | None = None):
    state = NGSAppState(db_path=db_path, repo_root=repo_root)
    server = ThreadingHTTPServer((host, port), create_handler(state))
    server.ngs_state = state  # type: ignore[attr-defined]
    return server
