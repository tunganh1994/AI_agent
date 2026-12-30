"""MCP Tool Registry with permission matrix, path whitelisting, and audit logging."""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from memory.ngs_memory import AssetGovernanceError, MemoryStore, sha256_file, sha256_text
from services.ngs_config import REPO_ROOT, resolve_safe_path

_ASSET_TOOLS_DIR = REPO_ROOT / "tools" / "asset-tools"
if str(_ASSET_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_ASSET_TOOLS_DIR))

from ngs_graphics import (  # noqa: E402
    ReferenceManager,
    detect_duplicates,
    inspect_image,
    validate_asset_directory,
    validate_asset_naming,
)
from ngs_graphics.studio_ops import (  # noqa: E402
    generate_idle_animation,
    pack_spritesheet,
    run_style_experiments,
)


# A key-shaped token, not words such as "risk-reward" or "task-based".
_SK_KEY_RE = re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9._\-]{8,}")


class ToolPermissionError(PermissionError):
    """Raised when an agent attempts to invoke an unauthorized tool or path."""


@dataclass
class ToolDefinition:
    name: str
    category: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    risk_level: str
    timeout_seconds: int
    available: bool
    handler: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]] = field(repr=False)

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "category": self.category,
            "description": self.description,
            "input_schema": self.input_schema,
            "output_schema": self.output_schema,
            "risk_level": self.risk_level,
            "timeout_seconds": self.timeout_seconds,
            "available": self.available,
        }


class MCPToolRegistry:
    """Central registry enforcing least-privilege access and full audit trail."""

    def __init__(self, store: MemoryStore, agent_permissions: dict[str, list[str]], repo_root: Path | None = None) -> None:
        self.store = store
        self.agent_permissions = agent_permissions
        self.repo_root = (repo_root or REPO_ROOT).resolve()
        self._tools: dict[str, ToolDefinition] = {}
        self._register_builtin_tools()

    def register(self, tool: ToolDefinition) -> None:
        self._tools[tool.name] = tool

    def list_tools(self) -> list[dict[str, Any]]:
        return [t.to_public_dict() for t in self._tools.values()]

    def is_allowed(self, agent_id: str, tool_name: str) -> bool:
        allowed = self.agent_permissions.get(agent_id, [])
        return tool_name in allowed

    def invoke(
        self,
        agent_id: str,
        tool_name: str,
        args: dict[str, Any],
        project_id: str | None = None,
        run_id: str | None = None,
        task_id: str | None = None,
    ) -> dict[str, Any]:
        start = time.monotonic()
        tool = self._tools.get(tool_name)
        if tool is None:
            self.store.record_tool_invocation(
                agent_id, tool_name, args, {}, "DENIED", 0, project_id, run_id, task_id, f"Unknown tool: {tool_name}"
            )
            raise KeyError(f"Tool not registered: {tool_name}")

        if not self.is_allowed(agent_id, tool_name):
            err = f"Agent '{agent_id}' is not authorized to invoke tool '{tool_name}'"
            self.store.record_tool_invocation(
                agent_id, tool_name, args, {}, "DENIED", 0, project_id, run_id, task_id, err
            )
            raise ToolPermissionError(err)

        context = {
            "agent_id": agent_id,
            "project_id": project_id,
            "run_id": run_id,
            "task_id": task_id,
            "repo_root": self.repo_root,
        }
        try:
            result = tool.handler(args, context)
            duration_ms = int((time.monotonic() - start) * 1000)
            self.store.record_tool_invocation(
                agent_id, tool_name, args, result, "OK", duration_ms, project_id, run_id, task_id
            )
            return result
        except Exception as exc:
            duration_ms = int((time.monotonic() - start) * 1000)
            self.store.record_tool_invocation(
                agent_id, tool_name, args, {}, "FAILED", duration_ms, project_id, run_id, task_id, str(exc)
            )
            raise

    def _register_builtin_tools(self) -> None:
        self.register(
            ToolDefinition(
                name="fs.list",
                category="filesystem",
                description="List entries in an authorized workspace directory.",
                input_schema={"path": "string"},
                output_schema={"entries": "string[]"},
                risk_level="low",
                timeout_seconds=10,
                available=True,
                handler=self._tool_fs_list,
            )
        )
        self.register(
            ToolDefinition(
                name="fs.read",
                category="filesystem",
                description="Read a text file inside the authorized root (secrets blocked).",
                input_schema={"path": "string"},
                output_schema={"content": "string", "sha256": "string"},
                risk_level="low",
                timeout_seconds=10,
                available=True,
                handler=self._tool_fs_read,
            )
        )
        self.register(
            ToolDefinition(
                name="fs.write",
                category="filesystem",
                description="Write a file strictly inside whitelisted workspace directories.",
                input_schema={"path": "string", "content": "string"},
                output_schema={"path": "string", "sha256": "string", "bytes": "int"},
                risk_level="medium",
                timeout_seconds=10,
                available=True,
                handler=self._tool_fs_write,
            )
        )
        self.register(
            ToolDefinition(
                name="doc.write",
                category="documentation",
                description="Write structured markdown/JSON documentation inside the game workspace.",
                input_schema={"path": "string", "content": "string"},
                output_schema={"path": "string", "sha256": "string"},
                risk_level="low",
                timeout_seconds=10,
                available=True,
                handler=self._tool_fs_write,
            )
        )
        self.register(
            ToolDefinition(
                name="memory.read",
                category="memory",
                description="Retrieve scoped memory entries for a project, task, or agent.",
                input_schema={"project_id": "string", "scope": "string?", "entity_id": "string?"},
                output_schema={"entries": "object[]"},
                risk_level="low",
                timeout_seconds=5,
                available=True,
                handler=self._tool_memory_read,
            )
        )
        self.register(
            ToolDefinition(
                name="memory.write_note",
                category="memory",
                description="Persist a structured decision or lesson into hybrid memory.",
                input_schema={"project_id": "string", "scope": "string", "key": "string", "content": "string"},
                output_schema={"memory_id": "string"},
                risk_level="low",
                timeout_seconds=5,
                available=True,
                handler=self._tool_memory_write,
            )
        )
        self.register(
            ToolDefinition(
                name="code.analyze",
                category="code_analysis",
                description="Compute deterministic line, symbol, and TODO counts for a file.",
                input_schema={"path": "string"},
                output_schema={"lines": "int", "non_empty": "int", "todos": "int"},
                risk_level="low",
                timeout_seconds=10,
                available=True,
                handler=self._tool_code_analyze,
            )
        )
        self.register(
            ToolDefinition(
                name="git.status",
                category="git",
                description="Inspect current repository branch and working tree status (read-only).",
                input_schema={},
                output_schema={"branch": "string", "status": "string"},
                risk_level="low",
                timeout_seconds=10,
                available=shutil.which("git") is not None,
                handler=self._tool_git_status,
            )
        )
        self.register(
            ToolDefinition(
                name="asset.inspect",
                category="asset_inspection",
                description="Inspect an asset file or registry record and compute its SHA-256 hash.",
                input_schema={"asset_id": "string?", "path": "string?"},
                output_schema={"exists": "bool", "sha256": "string"},
                risk_level="low",
                timeout_seconds=10,
                available=True,
                handler=self._tool_asset_inspect,
            )
        )
        self.register(
            ToolDefinition(
                name="asset.register",
                category="asset_inspection",
                description="Register a new versioned asset candidate under NGS governance.",
                input_schema={"project_id": "string", "asset_id": "string", "name": "string", "category": "string", "file_path": "string"},
                output_schema={"asset_id": "string", "version": "int", "status": "string"},
                risk_level="medium",
                timeout_seconds=10,
                available=True,
                handler=self._tool_asset_register,
            )
        )
        self.register(
            ToolDefinition(
                name="engine.inspect",
                category="game_engine",
                description="Inspect game engine project structure (Godot adapter; headless CLI optional).",
                input_schema={"project_path": "string"},
                output_schema={"engine": "string", "godot_cli_available": "bool", "project_file_exists": "bool"},
                risk_level="low",
                timeout_seconds=15,
                available=True,
                handler=self._tool_engine_inspect,
            )
        )
        self.register(
            ToolDefinition(
                name="image.generate",
                category="image_generation",
                description="Image generation gateway hook (requires verified live image model & API key).",
                input_schema={"prompt": "string", "asset_id": "string"},
                output_schema={"generated": "bool", "reason": "string"},
                risk_level="medium",
                timeout_seconds=60,
                available=False,
                handler=self._tool_image_generate_stub,
            )
        )
        self.register(
            ToolDefinition(
                name="test.run",
                category="testing",
                description="Run deterministic structural validation checks against an artifact or file.",
                input_schema={"path": "string?", "content": "string?", "min_length": "int?"},
                output_schema={"passed": "bool", "checks": "object[]"},
                risk_level="low",
                timeout_seconds=15,
                available=True,
                handler=self._tool_test_run,
            )
        )
        self.register(
            ToolDefinition(
                name="asset.validate_image",
                category="asset_inspection",
                description="Validate PNG/JPEG/WebP format, dimensions, aspect ratio, alpha channel, palette, and SHA-256.",
                input_schema={"path": "string"},
                output_schema={"ok": "bool", "format": "string", "width": "int", "height": "int", "has_alpha": "bool", "sha256": "string"},
                risk_level="low",
                timeout_seconds=15,
                available=True,
                handler=self._tool_asset_validate_image,
            )
        )
        self.register(
            ToolDefinition(
                name="asset.check_duplicates",
                category="asset_inspection",
                description="Detect duplicate asset files by identical SHA-256 digest.",
                input_schema={"paths": "string[]"},
                output_schema={"ok": "bool", "duplicate_count": "int", "duplicate_groups": "object"},
                risk_level="low",
                timeout_seconds=15,
                available=True,
                handler=self._tool_asset_check_duplicates,
            )
        )
        self.register(
            ToolDefinition(
                name="asset.validate_naming",
                category="asset_inspection",
                description="Validate asset filename against MONSTERBOUND/NGS canonical naming rules.",
                input_schema={"filename": "string"},
                output_schema={"ok": "bool", "error_code": "string?"},
                risk_level="low",
                timeout_seconds=5,
                available=True,
                handler=self._tool_asset_validate_naming,
            )
        )
        self.register(
            ToolDefinition(
                name="asset.validate_directory",
                category="asset_inspection",
                description="Validate canonical asset subdirectories (approved/concept/review/rejected).",
                input_schema={"path": "string"},
                output_schema={"ok": "bool", "subdirs": "object", "missing_subdirs": "string[]"},
                risk_level="low",
                timeout_seconds=10,
                available=True,
                handler=self._tool_asset_validate_directory,
            )
        )
        self.register(
            ToolDefinition(
                name="ref.validate_mandatory",
                category="asset_governance",
                description="Verify all mandatory references exist and match their recorded SHA-256 digests.",
                input_schema={"manifest_path": "string?"},
                output_schema={"ok": "bool", "checked": "int", "failures": "object[]"},
                risk_level="low",
                timeout_seconds=15,
                available=True,
                handler=self._tool_ref_validate_mandatory,
            )
        )
        self.register(
            ToolDefinition(
                name="graphics.run_experiment",
                category="graphics_production",
                description="Run multiple cel-shading/outline experiments in experiments/, score deterministically, and promote the best candidate to generated/.",
                input_schema={"source_path": "string", "experiments_dir": "string", "generated_dir": "string", "asset_id": "string"},
                output_schema={"ok": "bool", "selected_experiment": "string", "promoted_to_generated": "string", "promoted_sha256": "string"},
                risk_level="medium",
                timeout_seconds=30,
                available=True,
                handler=self._tool_graphics_run_experiment,
            )
        )
        self.register(
            ToolDefinition(
                name="graphics.generate_animation",
                category="graphics_production",
                description="Generate real animated PNG frames, packed spritesheet PNG, atlas JSON, and Godot 4 SpriteFrames .tres.",
                input_schema={"base_sprite_path": "string", "output_dir": "string", "asset_id": "string", "action_name": "string?", "frame_count": "int?"},
                output_schema={"ok": "bool", "frames": "string[]", "spritesheet": "string", "godot_spriteframes": "string"},
                risk_level="medium",
                timeout_seconds=30,
                available=True,
                handler=self._tool_graphics_generate_animation,
            )
        )
        self.register(
            ToolDefinition(
                name="graphics.pack_spritesheet",
                category="graphics_production",
                description="Pack equal-size RGBA PNG frames into a single spritesheet PNG + atlas metadata JSON.",
                input_schema={"frame_paths": "string[]", "output_png": "string", "output_atlas_json": "string?"},
                output_schema={"spritesheet_path": "string", "frame_count": "int", "sha256": "string"},
                risk_level="medium",
                timeout_seconds=30,
                available=True,
                handler=self._tool_graphics_pack_spritesheet,
            )
        )

    def _tool_fs_list(self, args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        target = resolve_safe_path(args.get("path", "game-workspace"), root=ctx["repo_root"])
        if not target.exists():
            return {"path": str(args.get("path", "")), "exists": False, "entries": []}
        entries = sorted(p.name + ("/" if p.is_dir() else "") for p in target.iterdir())
        return {"path": str(target.relative_to(ctx["repo_root"]).as_posix()), "exists": True, "entries": entries}

    def _tool_fs_read(self, args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        target = resolve_safe_path(args["path"], root=ctx["repo_root"])
        content = target.read_text(encoding="utf-8")
        return {"path": str(target.relative_to(ctx["repo_root"]).as_posix()), "content": content, "sha256": sha256_file(target)}

    def _tool_fs_write(self, args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        target = resolve_safe_path(args["path"], root=ctx["repo_root"], require_write_whitelist=True)
        for asset in self.store.list_assets():
            if asset["status"] == "APPROVED" and (ctx["repo_root"] / asset["file_path"]).resolve() == target:
                raise AssetGovernanceError(f"File belongs to APPROVED asset '{asset['asset_id']}' and cannot be overwritten.")
        content = str(args.get("content", ""))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="")  # keep bytes as hashed; no CRLF translation
        return {
            "path": str(target.relative_to(ctx["repo_root"]).as_posix()),
            "sha256": sha256_text(content),
            "bytes": len(content.encode("utf-8")),
        }

    def _tool_memory_read(self, args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        pid = args.get("project_id") or ctx.get("project_id")
        entries = self.store.list_memory(project_id=pid, scope=args.get("scope"), entity_id=args.get("entity_id"), limit=25)
        return {"entries": entries}

    def _tool_memory_write(self, args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        pid = args.get("project_id") or ctx.get("project_id") or "MONSTERBOUND"
        rec = self.store.add_memory(
            project_id=pid,
            scope=args.get("scope", "task"),
            key=args.get("key", "note"),
            content=args.get("content", ""),
            created_by=ctx["agent_id"],
            entity_id=str(args.get("entity_id") or ctx.get("task_id") or ""),
        )
        return {"memory_id": rec["memory_id"]}

    def _tool_code_analyze(self, args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        target = resolve_safe_path(args["path"], root=ctx["repo_root"])
        text = target.read_text(encoding="utf-8")
        lines = text.splitlines()
        return {
            "path": str(target.relative_to(ctx["repo_root"]).as_posix()),
            "lines": len(lines),
            "non_empty": sum(1 for ln in lines if ln.strip()),
            "todos": sum(1 for ln in lines if "TODO" in ln or "FIXME" in ln),
        }

    def _tool_git_status(self, _args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        branch = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=str(ctx["repo_root"]),
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        status = subprocess.run(
            ["git", "status", "--short"],
            cwd=str(ctx["repo_root"]),
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        return {"branch": branch.stdout.strip(), "status": status.stdout.strip()}

    def _tool_asset_inspect(self, args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        asset_id = args.get("asset_id")
        if asset_id:
            record = self.store.get_asset(asset_id)
            if record is None:
                return {"exists": False, "asset_id": asset_id, "sha256": ""}
            return {"exists": True, "asset": record, "sha256": record.get("sha256", "")}
        if args.get("path"):
            target = resolve_safe_path(args["path"], root=ctx["repo_root"])
            if not target.exists():
                return {"exists": False, "path": args["path"], "sha256": ""}
            return {"exists": True, "path": args["path"], "bytes": target.stat().st_size, "sha256": sha256_file(target)}
        return {"exists": False, "sha256": ""}

    def _tool_asset_register(self, args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        pid = args.get("project_id") or ctx.get("project_id") or "MONSTERBOUND"
        rec = self.store.register_asset(
            project_id=pid,
            asset_id=args["asset_id"],
            name=args["name"],
            category=args.get("category", "concept"),
            file_path=args["file_path"],
            file_format=args.get("file_format", ""),
            dimensions=args.get("dimensions", ""),
            source=args.get("source", ctx["agent_id"]),
            style_reference=args.get("style_reference", ""),
            sha256=args.get("sha256", ""),
            status=args.get("status", "CONCEPT"),
            actor=ctx["agent_id"],
        )
        return {"asset_id": rec["asset_id"], "version": rec["version"], "status": rec["status"]}

    def _tool_engine_inspect(self, args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        target = resolve_safe_path(args.get("project_path", "game-workspace/MONSTERBOUND"), root=ctx["repo_root"])
        godot_bin = shutil.which("godot") or shutil.which("godot4")
        return {
            "engine": "godot",
            "godot_cli_available": bool(godot_bin),
            "project_file_exists": (target / "project.godot").exists(),
            "metadata_exists": (target / "project.json").exists(),
            "path": str(target.relative_to(ctx["repo_root"]).as_posix()),
        }

    def _tool_image_generate_stub(self, args: dict[str, Any], _ctx: dict[str, Any]) -> dict[str, Any]:
        return {
            "generated": False,
            "asset_id": args.get("asset_id", ""),
            "reason": "Live image generation requires a verified image API key in .env (local endpoint currently returns 401 Unauthorized).",
        }

    def _tool_test_run(self, args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        content = args.get("content", "")
        if not content and args.get("path"):
            target = resolve_safe_path(args["path"], root=ctx["repo_root"])
            content = target.read_text(encoding="utf-8") if target.exists() else ""
        min_len = int(args.get("min_length", 20))
        checks = [
            {"name": "non_empty", "passed": len(content.strip()) > 0},
            {"name": "min_length", "passed": len(content.strip()) >= min_len},
            {"name": "no_unredacted_sk_key", "passed": not _SK_KEY_RE.search(content)},
        ]
        return {"passed": all(c["passed"] for c in checks), "checks": checks}

    def _tool_asset_validate_image(self, args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        target = resolve_safe_path(args["path"], root=ctx["repo_root"])
        return inspect_image(target)

    def _tool_asset_check_duplicates(self, args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        safe_paths = [resolve_safe_path(p, root=ctx["repo_root"]) for p in args.get("paths", [])]
        return detect_duplicates(safe_paths)

    def _tool_asset_validate_naming(self, args: dict[str, Any], _ctx: dict[str, Any]) -> dict[str, Any]:
        return validate_asset_naming(str(args.get("filename", "")))

    def _tool_asset_validate_directory(self, args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        target = resolve_safe_path(args["path"], root=ctx["repo_root"])
        return validate_asset_directory(target)

    def _tool_ref_validate_mandatory(self, args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        manifest_rel = args.get("manifest_path") or f"game-workspace/{ctx.get('project_id') or 'MONSTERBOUND'}/references_manifest.json"
        target = resolve_safe_path(manifest_rel, root=ctx["repo_root"])
        if not target.exists():
            return {"ok": False, "error_code": "MANIFEST_NOT_FOUND", "checked": 0, "failures": [{"path": str(target)}]}
        rm = ReferenceManager(target)
        return rm.validate_mandatory_references()

    def _tool_graphics_run_experiment(self, args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        src = resolve_safe_path(args["source_path"], root=ctx["repo_root"])
        exp_dir = resolve_safe_path(args["experiments_dir"], root=ctx["repo_root"], require_write_whitelist=True)
        gen_dir = resolve_safe_path(args["generated_dir"], root=ctx["repo_root"], require_write_whitelist=True)
        return run_style_experiments(src, exp_dir, gen_dir, str(args["asset_id"]))

    def _tool_graphics_generate_animation(self, args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        base = resolve_safe_path(args["base_sprite_path"], root=ctx["repo_root"])
        out_dir = resolve_safe_path(args["output_dir"], root=ctx["repo_root"], require_write_whitelist=True)
        return generate_idle_animation(
            base_sprite_path=base,
            output_dir=out_dir,
            asset_id=str(args["asset_id"]),
            action_name=str(args.get("action_name", "idle")),
            frame_count=int(args.get("frame_count", 4)),
        )

    def _tool_graphics_pack_spritesheet(self, args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        frames = [resolve_safe_path(p, root=ctx["repo_root"]) for p in args.get("frame_paths", [])]
        out_png = resolve_safe_path(args["output_png"], root=ctx["repo_root"], require_write_whitelist=True)
        out_atlas = (
            resolve_safe_path(args["output_atlas_json"], root=ctx["repo_root"], require_write_whitelist=True)
            if args.get("output_atlas_json")
            else None
        )
        return pack_spritesheet(frames, out_png, out_atlas)
