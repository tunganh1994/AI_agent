"""Hierarchical Multi-Agent Orchestrator for NEXUS GAME STUDIO.

Implements the explicit workflow:
  USER REQUEST -> DIRECTOR -> ARCHITECT -> PRODUCER -> DEVELOPER -> QA -> COMPLETION

Hardened features (Phase 1.5):
  - Duplicate active run protection (DuplicateRunError)
  - Persistent SQLite checkpointing & resume_run(run_id)
  - Real task dependency validation before dependent stage execution
  - Bounded retries with explicit retry-exhaustion FAILED handling
  - Strict separation between live_llm and deterministic_fallback execution_mode
  - Separate workflow completion status vs independent QA approval verdict
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from memory.ngs_memory import MemoryStore
from services.model_gateway_bridge import ModelGateway
from services.ngs_config import REPO_ROOT, get_agents_catalog
from tools.mcp.ngs_mcp import MCPToolRegistry


class DuplicateRunError(RuntimeError):
    """Raised when an identical workflow request is already RUNNING for the project."""


class DependencyError(RuntimeError):
    """Raised when a task's declared dependencies are not COMPLETED."""


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower()).strip("_")
    return (slug[:36] or "feature").strip("_")


class AgentOrchestrator:
    """Runs structured, resumable multi-agent game development workflows."""

    STAGES = ("DIRECTOR", "ARCHITECT", "PRODUCER", "DEVELOPER", "QA")

    def __init__(
        self,
        store: MemoryStore,
        gateway: ModelGateway | None = None,
        repo_root: Path | None = None,
    ) -> None:
        self.store = store
        self.repo_root = (repo_root or REPO_ROOT).resolve()
        self.agents_catalog = get_agents_catalog()
        self.agents_by_id = {a["id"]: a for a in self.agents_catalog}
        permissions = {a["id"]: list(a.get("allowed_tools", [])) for a in self.agents_catalog}
        self.tools = MCPToolRegistry(store=store, agent_permissions=permissions, repo_root=self.repo_root)
        self.gateway = gateway or ModelGateway(store=store)
        self._ensure_default_project()

    def _ensure_default_project(self) -> None:
        if not self.store.list_projects():
            self.store.upsert_project(
                project_id="MONSTERBOUND",
                name="MONSTERBOUND",
                genre="Creature Collection Action RPG",
                engine="godot",
                workspace_path="game-workspace/MONSTERBOUND",
                status="PRE_PRODUCTION",
                metadata={"reference_project": True},
            )

    def list_agents(self) -> list[dict[str, Any]]:
        return self.agents_catalog

    def _assert_no_duplicate_active_run(self, project_id: str, request_text: str) -> None:
        normalized = request_text.strip().lower()
        for existing in self.store.list_runs(project_id=project_id, limit=50):
            if existing["status"] == "RUNNING" and existing["request_text"].strip().lower() == normalized:
                raise DuplicateRunError(
                    f"Duplicate active run '{existing['run_id']}' is already RUNNING for project '{project_id}'."
                )

    def _assert_dependencies_completed(self, task_id: str) -> None:
        task = self.store.get_task(task_id)
        if task is None:
            raise KeyError(f"Task not found: {task_id}")
        deps = task.get("dependencies", [])
        if not isinstance(deps, list):
            return
        for dep_id in deps:
            dep_task = self.store.get_task(dep_id)
            if dep_task is None:
                raise DependencyError(f"Task '{task_id}' depends on missing task '{dep_id}'.")
            if dep_task["status"] != "COMPLETED":
                raise DependencyError(
                    f"Task '{task_id}' blocked: dependency '{dep_id}' is '{dep_task['status']}', expected 'COMPLETED'."
                )

    def _run_agent_step(
        self,
        run_id: str,
        project_id: str,
        task_id: str,
        agent_id: str,
        prompt: str,
        deterministic_output: str,
        tool_calls: list[tuple[str, dict[str, Any]]] | None = None,
        max_retries: int | None = None,
        validation_result: str = "PENDING",
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """Execute a bounded agent step with real dependency check, retries, and explicit mode reporting."""
        self._assert_dependencies_completed(task_id)
        agent_spec = self.agents_by_id[agent_id]
        allowed_retries = agent_spec.get("max_retries", 2) if max_retries is None else max_retries

        last_error: Exception | None = None
        for attempt in range(allowed_retries + 1):
            exec_row = self.store.record_execution_start(
                project_id=project_id,
                task_id=task_id,
                agent_id=agent_id,
                run_id=run_id,
                retry_count=attempt,
                prompt_summary=prompt[:240],
            )
            self.store.update_task(task_id, status="RUNNING", retry_count=attempt)
            self.store.emit_event(
                "agent.started",
                agent_id,
                f"{agent_spec['name']} started task {task_id} (attempt {attempt + 1}/{allowed_retries + 1})",
                project_id,
                run_id,
                {"task_id": task_id, "execution_id": exec_row["execution_id"], "attempt": attempt},
            )

            tool_history: list[dict[str, Any]] = []
            try:
                for tool_name, args in tool_calls or []:
                    res = self.tools.invoke(
                        agent_id=agent_id,
                        tool_name=tool_name,
                        args=args,
                        project_id=project_id,
                        run_id=run_id,
                        task_id=task_id,
                    )
                    tool_history.append({"tool": tool_name, "status": "OK", "result_keys": list(res.keys())})

                model_resp = self.gateway.invoke(
                    agent_id=agent_id,
                    prompt=prompt,
                    system_prompt=f"Role: {agent_spec['name']}. Responsibilities: {', '.join(agent_spec.get('responsibilities', []))}",
                    tier=agent_spec.get("model_tier", "balanced"),
                    required_capability="chat",
                    project_id=project_id,
                    run_id=run_id,
                    task_id=task_id,
                    deterministic_output=deterministic_output,
                )

                execution_mode = "deterministic_fallback" if model_resp.fallback_used else "live_llm"
                output_text = model_resp.content
                if model_resp.fallback_used and "Execution Mode:" not in output_text:
                    output_text = (
                        f"> **[DETERMINISTIC FALLBACK — NOT GENERATED BY A LIVE LLM]**\n"
                        f"> Provider: `{model_resp.provider}` / Model: `{model_resp.model}`\n\n"
                        f"{output_text}"
                    )

                finished = self.store.record_execution_finish(
                    execution_id=exec_row["execution_id"],
                    state="COMPLETED",
                    provider=model_resp.provider,
                    model=model_resp.model,
                    output_summary=output_text[:280],
                    tool_history=tool_history,
                    prompt_tokens=model_resp.prompt_tokens,
                    completion_tokens=model_resp.completion_tokens,
                    estimated_cost_usd=model_resp.estimated_cost_usd,
                    execution_mode=execution_mode,
                    fallback_used=model_resp.fallback_used,
                    validation_result=validation_result,
                )
                self.store.emit_event(
                    "agent.completed",
                    agent_id,
                    f"{agent_spec['name']} completed task {task_id} [{execution_mode}] ({model_resp.provider}/{model_resp.model})",
                    project_id,
                    run_id,
                    {
                        "task_id": task_id,
                        "execution_id": exec_row["execution_id"],
                        "execution_mode": execution_mode,
                        "fallback_used": model_resp.fallback_used,
                    },
                )
                finished["output_text"] = output_text
                finished["execution_mode"] = execution_mode
                finished["fallback_used"] = model_resp.fallback_used
                return finished, tool_history
            except Exception as exc:
                last_error = exc
                self.store.record_execution_finish(
                    execution_id=exec_row["execution_id"],
                    state="FAILED",
                    tool_history=tool_history,
                    execution_mode="failed",
                    fallback_used=False,
                    validation_result="FAIL",
                    error=str(exc),
                )
                self.store.emit_event(
                    "agent.retry_failed" if attempt < allowed_retries else "agent.failed",
                    agent_id,
                    f"{agent_spec['name']} failed attempt {attempt + 1}/{allowed_retries + 1}: {exc}",
                    project_id,
                    run_id,
                    {"task_id": task_id, "attempt": attempt, "max_retries": allowed_retries},
                )

        self.store.update_task(task_id, status="FAILED", retry_count=allowed_retries, error=str(last_error))
        raise RuntimeError(f"Task '{task_id}' exhausted {allowed_retries + 1} attempts: {last_error}") from last_error

    def _execute_from_checkpoint(self, run: dict[str, Any]) -> dict[str, Any]:
        run_id = run["run_id"]
        project_id = run["project_id"]
        request_text = run["request_text"]
        project = self.store.get_project(project_id)
        if project is None:
            raise KeyError(f"Project not found: {project_id}")

        checkpoint: dict[str, Any] = dict(run.get("checkpoint") or {})
        completed_stages: list[str] = list(checkpoint.get("completed_stages") or [])
        task_ids: dict[str, str] = dict(checkpoint.get("task_ids") or {})
        slug = checkpoint.get("slug") or _slugify(request_text)
        checkpoint["slug"] = slug
        checkpoint["completed_stages"] = completed_stages
        checkpoint["task_ids"] = task_ids

        ws_rel = project["workspace_path"].rstrip("/\\")
        arch_path = f"{ws_rel}/docs/{slug}_architecture.md"
        impl_path = f"{ws_rel}/src/{slug}_spec.md"
        qa_path = f"{ws_rel}/tests/{slug}_qa_report.md"

        qa_passed = bool(checkpoint.get("qa_passed", False))
        qa_status = str(checkpoint.get("qa_status", "PENDING"))

        self.store.update_run(run_id, status="RUNNING", checkpoint=checkpoint)

        try:
            # 1. DIRECTOR
            if "DIRECTOR" not in completed_stages:
                t_dir = self.store.get_task(task_ids["director"]) if "director" in task_ids else self.store.create_task(
                    project_id=project_id,
                    run_id=run_id,
                    title=f"Frame objective: {request_text[:60]}",
                    description=request_text,
                    objective="Analyze request and delegate architecture design.",
                    assigned_agent="director",
                    status="READY",
                    expected_output="Structured project objective brief",
                    acceptance_criteria=["Objective captured", "Project memory updated"],
                )
                assert t_dir is not None
                task_ids["director"] = t_dir["task_id"]
                dir_brief = (
                    f"# Director Brief — {project['name']}\n\n"
                    f"**Request**: {request_text}\n"
                    f"**Run ID**: `{run_id}`\n"
                    f"**Delegation**: Director -> Architect -> Producer -> Gameplay Developer -> QA\n"
                )
                dir_exec, _ = self._run_agent_step(
                    run_id=run_id,
                    project_id=project_id,
                    task_id=t_dir["task_id"],
                    agent_id="director",
                    prompt=f"Frame project objective for {project_id}: {request_text}",
                    deterministic_output=dir_brief,
                    tool_calls=[
                        ("memory.read", {"project_id": project_id, "scope": "project"}),
                        ("git.status", {}),
                        ("memory.write_note", {"project_id": project_id, "scope": "project", "key": f"brief:{slug}", "content": request_text}),
                    ],
                )
                dir_art = self.store.create_artifact(
                    project_id=project_id,
                    task_id=t_dir["task_id"],
                    run_id=run_id,
                    created_by_agent="director",
                    artifact_type="director_brief",
                    title=f"Director Brief: {request_text[:48]}",
                    content_text=dir_exec["output_text"],
                    status="COMPLETED",
                    metadata={"execution_mode": dir_exec["execution_mode"], "fallback_used": dir_exec["fallback_used"]},
                )
                self.store.update_task(t_dir["task_id"], status="COMPLETED", output_artifact_id=dir_art["artifact_id"])
                completed_stages.append("DIRECTOR")
                self.store.update_run(run_id, current_stage="ARCHITECT", checkpoint=checkpoint)

            # 2. ARCHITECT
            if "ARCHITECT" not in completed_stages:
                t_arch = self.store.get_task(task_ids["architect"]) if "architect" in task_ids else self.store.create_task(
                    project_id=project_id,
                    run_id=run_id,
                    parent_task_id=task_ids["director"],
                    title=f"Architecture plan: {request_text[:50]}",
                    description="Design modular architecture, interfaces, and acceptance criteria.",
                    objective="Produce structured technical design document.",
                    assigned_agent="architect",
                    status="READY",
                    dependencies=[task_ids["director"]],
                    expected_output=arch_path,
                    acceptance_criteria=["Architecture plan written", "Interfaces defined", "Risks documented"],
                )
                assert t_arch is not None
                task_ids["architect"] = t_arch["task_id"]
                arch_doc = (
                    f"# Architecture Plan — {request_text}\n\n"
                    f"- **Project**: `{project_id}` ({project['engine']})\n"
                    f"- **Run ID**: `{run_id}`\n"
                    f"- **Author**: Architect Agent\n\n"
                    f"## 1. Objective\n{request_text}\n\n"
                    f"## 2. Proposed Modules\n"
                    f"- Core Data Schema & Validation\n"
                    f"- Gameplay State Controller\n"
                    f"- Engine Adapter Interface (`{project['engine']}`)\n"
                    f"- Automated Verification Harness\n"
                )
                arch_exec, _ = self._run_agent_step(
                    run_id=run_id,
                    project_id=project_id,
                    task_id=t_arch["task_id"],
                    agent_id="architect",
                    prompt=f"Produce architecture plan for: {request_text}",
                    deterministic_output=arch_doc,
                    tool_calls=[
                        ("fs.list", {"path": ws_rel}),
                        ("doc.write", {"path": arch_path, "content": arch_doc}),
                    ],
                )
                arch_art = self.store.create_artifact(
                    project_id=project_id,
                    task_id=t_arch["task_id"],
                    run_id=run_id,
                    created_by_agent="architect",
                    artifact_type="architecture_plan",
                    title=f"Architecture Plan: {request_text[:48]}",
                    file_path=arch_path,
                    content_text=arch_exec["output_text"],
                    status="REVIEW",
                    metadata={"execution_mode": arch_exec["execution_mode"], "fallback_used": arch_exec["fallback_used"]},
                )
                self.store.update_task(t_arch["task_id"], status="COMPLETED", output_artifact_id=arch_art["artifact_id"])
                completed_stages.append("ARCHITECT")
                self.store.update_run(run_id, current_stage="PRODUCER", checkpoint=checkpoint)

            # 3. PRODUCER
            if "PRODUCER" not in completed_stages:
                t_prod = self.store.get_task(task_ids["producer"]) if "producer" in task_ids else self.store.create_task(
                    project_id=project_id,
                    run_id=run_id,
                    parent_task_id=task_ids["architect"],
                    title=f"Decompose tasks: {request_text[:50]}",
                    description="Break architecture plan into executable implementation and QA tasks.",
                    objective="Create tracked task DAG.",
                    assigned_agent="producer",
                    status="READY",
                    dependencies=[task_ids["architect"]],
                    expected_output="Executable task breakdown",
                    acceptance_criteria=["Implementation task created", "QA task created with dependency"],
                )
                assert t_prod is not None
                task_ids["producer"] = t_prod["task_id"]
                plan_json = json.dumps(
                    {
                        "run_id": run_id,
                        "tasks": [
                            {"role": "gameplay_developer", "output": impl_path, "depends_on": [t_prod["task_id"]]},
                            {"role": "qa", "output": qa_path, "depends_on": ["gameplay_developer"]},
                        ],
                    },
                    indent=2,
                )
                prod_exec, _ = self._run_agent_step(
                    run_id=run_id,
                    project_id=project_id,
                    task_id=t_prod["task_id"],
                    agent_id="producer",
                    prompt=f"Decompose architecture plan into tasks for: {request_text}",
                    deterministic_output=plan_json,
                    tool_calls=[
                        ("memory.write_note", {"project_id": project_id, "scope": "production", "key": f"plan:{slug}", "content": plan_json}),
                    ],
                )
                prod_art = self.store.create_artifact(
                    project_id=project_id,
                    task_id=t_prod["task_id"],
                    run_id=run_id,
                    created_by_agent="producer",
                    artifact_type="task_plan",
                    title=f"Production Plan: {request_text[:48]}",
                    content_text=prod_exec["output_text"],
                    status="COMPLETED",
                    metadata={"execution_mode": prod_exec["execution_mode"], "fallback_used": prod_exec["fallback_used"]},
                )
                self.store.update_task(t_prod["task_id"], status="COMPLETED", output_artifact_id=prod_art["artifact_id"])
                completed_stages.append("PRODUCER")
                self.store.update_run(run_id, current_stage="DEVELOPER", checkpoint=checkpoint)

            # 4. GAMEPLAY DEVELOPER
            if "DEVELOPER" not in completed_stages:
                t_dev = self.store.get_task(task_ids["gameplay_developer"]) if "gameplay_developer" in task_ids else self.store.create_task(
                    project_id=project_id,
                    run_id=run_id,
                    parent_task_id=task_ids["producer"],
                    title=f"Implement: {request_text[:54]}",
                    description="Generate implementation module/spec inside authorized game workspace.",
                    objective=f"Produce {impl_path} complying with architecture plan.",
                    assigned_agent="gameplay_developer",
                    status="READY",
                    dependencies=[task_ids["producer"]],
                    expected_output=impl_path,
                    acceptance_criteria=["File written inside game-workspace", "Code analysis recorded", "No secret leakage"],
                )
                assert t_dev is not None
                task_ids["gameplay_developer"] = t_dev["task_id"]
                impl_doc = (
                    f"# Implementation Deliverable — {request_text}\n\n"
                    f"- **Project**: `{project_id}`\n"
                    f"- **Run ID**: `{run_id}`\n"
                    f"- **Architecture Ref**: `{arch_path}`\n"
                    f"- **Author**: Gameplay Developer Agent\n\n"
                    f"## Module Contract\n"
                    f"```json\n"
                    f"{{\n"
                    f'  "feature": "{slug}",\n'
                    f'  "project_id": "{project_id}",\n'
                    f'  "engine": "{project["engine"]}",\n'
                    f'  "status": "READY_FOR_QA"\n'
                    f"}}\n"
                    f"```\n"
                )
                dev_exec, _ = self._run_agent_step(
                    run_id=run_id,
                    project_id=project_id,
                    task_id=t_dev["task_id"],
                    agent_id="gameplay_developer",
                    prompt=f"Implement deliverable for: {request_text}",
                    deterministic_output=impl_doc,
                    tool_calls=[
                        ("engine.inspect", {"project_path": ws_rel}),
                        ("fs.write", {"path": impl_path, "content": impl_doc}),
                        ("code.analyze", {"path": impl_path}),
                    ],
                )
                dev_art = self.store.create_artifact(
                    project_id=project_id,
                    task_id=t_dev["task_id"],
                    run_id=run_id,
                    created_by_agent="gameplay_developer",
                    artifact_type="implementation_deliverable",
                    title=f"Implementation: {request_text[:48]}",
                    file_path=impl_path,
                    content_text=dev_exec["output_text"],
                    status="REVIEW",
                    metadata={"execution_mode": dev_exec["execution_mode"], "fallback_used": dev_exec["fallback_used"]},
                )
                # Separate completion from QA approval: keep developer deliverable in REVIEW until QA finishes
                self.store.update_task(t_dev["task_id"], status="COMPLETED", output_artifact_id=dev_art["artifact_id"])
                completed_stages.append("DEVELOPER")
                self.store.update_run(run_id, current_stage="QA", checkpoint=checkpoint)

            # 5. INDEPENDENT QA
            if "QA" not in completed_stages:
                t_qa = self.store.get_task(task_ids["qa"]) if "qa" in task_ids else self.store.create_task(
                    project_id=project_id,
                    run_id=run_id,
                    parent_task_id=task_ids["gameplay_developer"],
                    title=f"QA validate: {request_text[:52]}",
                    description="Independently validate developer deliverable against acceptance criteria.",
                    objective="Verify non-empty content, minimum structure, and no secret leakage.",
                    assigned_agent="qa",
                    status="READY",
                    dependencies=[task_ids["gameplay_developer"]],
                    expected_output=qa_path,
                    acceptance_criteria=["All deterministic checks pass", "QA report persisted"],
                )
                assert t_qa is not None
                task_ids["qa"] = t_qa["task_id"]
                qa_check = self.tools.invoke(
                    agent_id="qa",
                    tool_name="test.run",
                    args={"path": impl_path, "min_length": 40},
                    project_id=project_id,
                    run_id=run_id,
                    task_id=t_qa["task_id"],
                )
                qa_passed = bool(qa_check.get("passed"))
                qa_status = "PASS" if qa_passed else "FAIL"
                qa_report = (
                    f"# QA Validation Report — {request_text}\n\n"
                    f"- **Run ID**: `{run_id}`\n"
                    f"- **Target Deliverable**: `{impl_path}`\n"
                    f"- **Verdict**: `{qa_status}`\n\n"
                    f"## Checks\n```json\n{json.dumps(qa_check, indent=2)}\n```\n"
                )
                qa_exec, _ = self._run_agent_step(
                    run_id=run_id,
                    project_id=project_id,
                    task_id=t_qa["task_id"],
                    agent_id="qa",
                    prompt=f"Validate {impl_path} independently.",
                    deterministic_output=qa_report,
                    tool_calls=[
                        ("code.analyze", {"path": impl_path}),
                        ("doc.write", {"path": qa_path, "content": qa_report}),
                    ],
                    validation_result=qa_status,
                )
                qa_art = self.store.create_artifact(
                    project_id=project_id,
                    task_id=t_qa["task_id"],
                    run_id=run_id,
                    created_by_agent="qa",
                    artifact_type="qa_report",
                    title=f"QA Report: {request_text[:48]}",
                    file_path=qa_path,
                    content_text=qa_exec["output_text"],
                    status="COMPLETED" if qa_passed else "FAILED",
                    metadata={
                        "execution_mode": qa_exec["execution_mode"],
                        "fallback_used": qa_exec["fallback_used"],
                        "qa_status": qa_status,
                    },
                )
                checkpoint["qa_passed"] = qa_passed
                checkpoint["qa_status"] = qa_status
                if qa_passed:
                    self.store.update_task(t_qa["task_id"], status="COMPLETED", output_artifact_id=qa_art["artifact_id"])
                    completed_stages.append("QA")
                    final_run = self.store.update_run(
                        run_id, status="COMPLETED", current_stage="DONE", checkpoint=checkpoint, completed=True
                    )
                    self.store.emit_event(
                        "run.completed", "orchestrator", f"Workflow run {run_id} completed (QA={qa_status}).", project_id, run_id
                    )
                else:
                    self.store.update_task(t_qa["task_id"], status="FAILED", output_artifact_id=qa_art["artifact_id"], error="QA checks failed")
                    final_run = self.store.update_run(
                        run_id, status="FAILED", current_stage="QA", checkpoint=checkpoint, error="QA validation failed", completed=True
                    )
            else:
                final_run = self.store.update_run(
                    run_id, status="COMPLETED" if qa_passed else "FAILED", current_stage="DONE", checkpoint=checkpoint, completed=True
                )

            executions = self.store.list_executions(project_id=project_id, run_id=run_id)
            used_fallback = any(bool(e.get("fallback_used")) for e in executions)
            return {
                "run": final_run,
                "tasks": self.store.list_tasks(project_id=project_id, run_id=run_id),
                "executions": executions,
                "artifacts": self.store.list_artifacts(project_id=project_id, run_id=run_id),
                "qa_passed": qa_passed,
                "qa_status": qa_status,
                "execution_mode": "deterministic_fallback" if used_fallback else "live_llm",
                "fallback_used": used_fallback,
            }
        except Exception as exc:
            self.store.update_run(run_id, status="FAILED", checkpoint=checkpoint, error=str(exc), completed=True)
            raise

    def run_vertical_slice(self, project_id: str, request_text: str) -> dict[str, Any]:
        """Start a new vertical slice workflow with duplicate active run protection."""
        self._assert_no_duplicate_active_run(project_id, request_text)
        run = self.store.create_run(project_id=project_id, request_text=request_text)
        return self._execute_from_checkpoint(run)

    def resume_run(self, run_id: str) -> dict[str, Any]:
        """Resume a persisted workflow run from its last saved SQLite checkpoint."""
        run = self.store.get_run(run_id)
        if run is None:
            raise KeyError(f"Workflow run not found: {run_id}")
        self.store.emit_event("run.resumed", "orchestrator", f"Resuming run {run_id} from stage {run['current_stage']}", run["project_id"], run_id)
        return self._execute_from_checkpoint(run)
