"""Local research planning API. Start with uvicorn app:app --host 127.0.0.1 --port 8097."""

import copy
import hashlib
import json
import os
import re
import sqlite3
import threading
import uuid
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

import engine
import benchmark_service
import benchmark_sources
import competition_showcase
import review_bridge
import catalog
import entailment_service
import falsification_service
import lean_sketch_service
import literature_service
import micro_experiments
import planner
import workflow
import experiments
import theory
import theory_review
import evidence_access
import theory_examples
import lean_service
import lean_api
import verification_pipeline
from model_service import ModelService, ModelServiceError
from storage import ProjectNotFound, Store
import storage as backup_service

BASE = Path(__file__).resolve().parent


class Intake(BaseModel):
    model_config = ConfigDict(extra="forbid")
    initial_idea: str = Field(min_length=1, max_length=3000)
    goal: Literal["experimental", "theory", "comparison"] = "experimental"
    resources: Literal["laptop", "gpu"] = "laptop"
    time_horizon: Literal["week", "month", "flexible"] = "week"
    context: str = Field(default="", max_length=6000)
    planning_mode: Literal["demo", "skill"] = "demo"

    @field_validator("initial_idea", "context", mode="before")
    @classmethod
    def clean(cls, value):
        return value.strip() if isinstance(value, str) else value


class Answers(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: dict[str, str] = Field(min_length=1, max_length=3)

    @field_validator("answers")
    @classmethod
    def clean_answers(cls, values):
        result = {}
        for key, value in values.items():
            if len(key) > 80 or not value.strip() or len(value) > 2000:
                raise ValueError("每项回答应为 1—2000 字，问题标识不得超过 80 字。")
            result[key] = value.strip()
        return result


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topic_id: str = Field(min_length=1, max_length=80)
    reason: str = Field(default="", max_length=1000)

    @field_validator("reason", mode="before")
    @classmethod
    def clean_reason(cls, value):
        return value.strip() if isinstance(value, str) else value


class LiteratureSearch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=300)
    provider: Literal["crossref", "arxiv"] = "crossref"
    limit: int = Field(default=5, ge=1, le=5, strict=True)

    @field_validator("query", mode="before")
    @classmethod
    def clean_query(cls, value):
        return value.strip() if isinstance(value, str) else value


class ReferenceImport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reference: str = Field(min_length=1, max_length=300)


class ResearchPlanCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Literal["crossref", "arxiv"] = "crossref"


class ResearchActionRun(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan_id: str = Field(min_length=1, max_length=80)
    request_id: str = Field(min_length=8, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")


class Advance(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: dict[str, str] = Field(default_factory=dict, max_length=3)
    material: str = Field(default="", max_length=6000)


class ModelConfigUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Literal["demo", "deepseek", "qwen"]
    api_key: str = Field(default="", max_length=1024)
    model: str = Field(default="", max_length=100)
    base_url: str = Field(default="", max_length=300)
    clear_api_key: bool = Field(default=False, strict=True)


class ReadingNote(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str = Field(min_length=1, max_length=100)
    source_id: str = Field(min_length=1, max_length=100)
    level: Literal["abstract_checked", "fulltext_checked"]
    content: str = Field(min_length=1, max_length=6000)
    locator: str = Field(default="", max_length=300)
    confirmed: Literal[True]
    document_anchor: dict | None = None
    source_version: str | None = Field(default=None, max_length=300)
    source_sha256: str | None = Field(default=None, max_length=64)
    source_sha256_scope: Literal["user_declared_fulltext_file", "user_declared_metadata"] | None = None

    @field_validator("content", "locator", mode="before")
    @classmethod
    def clean(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("source_version", "source_sha256", mode="before")
    @classmethod
    def clean_declared_text(cls, value):
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def coherent_source_fingerprint(self):
        if self.document_anchor is None and not self.locator:
            raise ValueError("请填写实际阅读位置，或从已导入的正文中选择准确摘录。")
        values = (self.source_version, self.source_sha256, self.source_sha256_scope)
        if all(value is None for value in values):
            return self
        if any(value is None for value in values):
            raise ValueError("原文版本、文件哈希与声明范围必须同时提供或同时留空。")
        if not self.source_version:
            raise ValueError("声明的原文版本不能为空。")
        if not re.fullmatch(r"[0-9a-f]{64}", self.source_sha256):
            raise ValueError("声明的文件 SHA256 必须是 64 位小写十六进制。")
        return self


class TheoryCard(BaseModel):
    model_config = ConfigDict(extra="forbid")
    card: dict
    expected_version: int = Field(ge=0, strict=True)


class TheoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TheoryReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(default="", max_length=2000)


class TheoryPropose(TheoryRequest):
    context_token: str | None = Field(default=None, min_length=64, max_length=64)


class DirectionProposalDecision(TheoryRequest):
    reason: str = Field(default="", max_length=2000)


class FailureReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=1, max_length=2000)
    expected_revision: int = Field(ge=0, strict=True)
    request_id: str = Field(min_length=1, max_length=80)


class TheoryExample(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Literal["uniform-continuity"] = "uniform-continuity"


class CheckArtifact(TheoryRequest):
    artifact_id: str = Field(min_length=1, max_length=200)
    original_bytes_sha256: str | None = Field(max_length=64)
    acquired_at: str | None = Field(max_length=80)


class CheckMaterial(TheoryRequest):
    request_id: str = Field(min_length=1, max_length=80)
    expected_revision: int = Field(ge=0, strict=True)
    context_token: str = Field(min_length=64, max_length=64)
    target_key: str = Field(min_length=64, max_length=64)
    claim_id: str = Field(min_length=1, max_length=80)
    proposition: Literal["P0", "P1", "P2", "OTHER", "H14", "HISTORICAL", "REVIEW_STATUS"]
    card_proposition: Literal["P0", "P1", "P2", "OTHER", "H14", "HISTORICAL", "REVIEW_STATUS"] | None
    claim_text: str = Field(min_length=1, max_length=8000)
    assumptions: str = Field(min_length=1, max_length=4000)
    support_scope: str = Field(min_length=1, max_length=4000)
    derivation: str = Field(min_length=1, max_length=16000)
    record_origin: Literal["researcher_draft", "assistant_check", "external_material"]
    source_reference: str = Field(min_length=1, max_length=2000)
    note_id: str | None = Field(max_length=128)
    locator: str = Field(min_length=1, max_length=2000)
    artifact: CheckArtifact | None
    target_scope: Literal["case", "card", "obligation"] | None = None
    case_key: str | None = Field(default=None, min_length=64, max_length=64)
    artifact_refs: list["CheckReference"] | None = Field(default=None, max_length=12)


class CheckReference(CheckArtifact):
    label: str = Field(min_length=1, max_length=300)
    source_version: str = Field(min_length=1, max_length=300)
    locator: str = Field(min_length=1, max_length=2000)
    support_scope: str = Field(min_length=1, max_length=4000)
    origin: str = Field(min_length=1, max_length=200)


class CheckCase(TheoryRequest):
    request_id: str = Field(min_length=1, max_length=80)
    expected_revision: int = Field(ge=0, strict=True)
    case_id: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=200)
    source_version: str = Field(min_length=1, max_length=300)
    source_sha256: str | None = Field(max_length=64)
    source_reference: str = Field(min_length=1, max_length=2000)


class CheckReview(TheoryRequest):
    request_id: str = Field(min_length=1, max_length=80)
    expected_revision: int = Field(ge=0, strict=True)
    kind: Literal["assistant_check", "human_review"]
    scope: str = Field(min_length=1, max_length=4000)
    opinion: str = Field(min_length=1, max_length=8000)
    reviewer: str = Field(min_length=1, max_length=200)
    confirm_record_only: bool = Field(strict=True)


class CheckArtifactAccess(TheoryRequest):
    artifact_id: str = Field(min_length=1, max_length=200, strict=True)


class LeanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: str = Field(min_length=1, max_length=80, strict=True)

    @field_validator("case_id")
    @classmethod
    def reviewed_case(cls, value):
        return lean_service.validate_request({"case_id": value})["case_id"]


class RedTeamRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    use_model: bool = Field(default=False, strict=True)


def project_summary(project):
    record = project["direction_map"]
    selected = next((topic["title"] for topic in record["topics"] if topic["id"] == record["selected_topic_id"]), None)
    return {key: project[key] for key in ("id", "title", "stage", "created_at", "updated_at")} | {"initial_idea": record["initial_idea"], "topic_count": len(record["topics"]), "selected_topic_title": selected, "literature_search_count": len(project.get("literature_searches", []))}


def create_app(db_path=None, model_client=None, lean_client=None, evidence_client=None, *, online_reviews=True):
    application = FastAPI(title="研证本地工作台", version="0.5.0", docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json")
    # Capture once: an old running process must not report a new on-disk build.
    application.state.build = engine.runtime_build_identity()
    store = Store(db_path or os.environ.get("YANZHENG_DB_PATH", BASE / "data/research.db"))
    application.state.store = store
    evidence = evidence_client if evidence_client is not None else evidence_access.EvidenceAccess()
    application.state.evidence_access = evidence
    competition_demo = os.environ.get("YANZHENG_COMPETITION_DEMO") == "1"
    online_reviews = online_reviews and not competition_demo
    model = model_client
    if model is None:
        model = (ModelService(env_file=store.path.parent / "demo.env", environ={"YANZHENG_MODEL_PROVIDER": "demo"})
                 if competition_demo else ModelService())
    application.state.model_service = model
    lean_runs = lean_api.LeanRuns(store, runner=lean_client)
    application.state.lean_runs = lean_runs
    operation_locks = {}
    lock_guard = threading.Lock()

    def operation_lock(project_id, kind):
        with lock_guard:
            return operation_locks.setdefault((project_id, kind), threading.Lock())

    def advance_skill(project_id, answers=None, material=""):
        gate = operation_lock(project_id, "workflow")
        if not gate.acquire(blocking=False):
            return JSONResponse({"detail": "此研究已有一步正在处理，输入尚未改动，请等待完成。"}, status_code=409)
        try:
            def prepare(current):
                if current["stage"] == "topic_selected":
                    raise ValueError("请先返回候选比较，再使用资料修订已选课题。")
                if current.get("workflow", {}).get("mode") != "skill":
                    current["workflow"] = workflow.initialize_project(current["intake_form"])["workflow"]
                    engine.add_event(current, "skill_workflow_enabled", "启用 Skill 科研流程；保留已有简报与候选。")
                workflow.prepare_input(current, answers=answers or {}, material=material)
            project = store.update(project_id, prepare)
            revision = project["updated_at"]
            messages = workflow.build_messages(project)
            input_hash = hashlib.sha256(json.dumps(messages, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
            try:
                payload, call = model.complete(messages)
            except ModelServiceError as error:
                call = copy.deepcopy(error.record)
                call.update({"input_revision": revision, "input_sha256": input_hash, "prompt_version": workflow.PROMPT_VERSION})
                model.record_result(call)
                # Pending input has already been saved. A zero-request failure
                # should still expose the retry state, without claiming a call.
                store.update(project_id, lambda current: workflow.apply_failure(current, call))
                return JSONResponse({"detail": error.public_message}, status_code=error.http_status)
            call.update({"input_revision": revision, "input_sha256": input_hash, "prompt_version": workflow.PROMPT_VERSION})
            provider_payload = payload
            payload, pregate_actions = verification_pipeline.canonicalize_known_source_echoes(provider_payload, project)
            if pregate_actions:
                call["pregate_normalizations"] = len(pregate_actions)
            try:
                workflow.validate_payload(payload, project)
            except (ValueError, TypeError) as error:
                call.update({"status": "failed", "application_status": "rejected", "error_code": "invalid_workflow",
                             "summary": workflow.validation_failure_summary(error)})
                model.record_result(call)
                store.update(project_id, lambda current: workflow.apply_failure(current, call))
                return JSONResponse({"detail": call["summary"]}, status_code=502)
            conflict = []

            def apply(current):
                if current["updated_at"] != revision or current["stage"] == "topic_selected":
                    call.update({"application_status": "discarded_conflict", "summary": "请求期间研究已更新，本次结果未覆盖当前内容。"})
                    workflow.apply_failure(current, call)
                    conflict.append(True)
                else:
                    call.update({"application_status": "pending_review",
                                 "summary": "模型结果已保存为待确认修订；当前方向地图、候选和用户选择尚未改变。"})
                    workflow.store_proposal(current, payload, call, provider_payload=provider_payload,
                                            source_normalizations=pregate_actions)

            result = store.update(project_id, apply)
            model.record_result(call)
            if conflict:
                return JSONResponse({"detail": call["summary"]}, status_code=409)
            return project_with_pending_status(result)
        finally:
            gate.release()

    @application.middleware("http")
    async def local_request_policy(request: Request, call_next):
        # No external CORS; reject cross-site mutations before parsing a body.
        origin = request.headers.get("origin")
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            if request.headers.get("sec-fetch-site") == "cross-site" or (origin is not None and origin != str(request.base_url).rstrip("/")):
                return JSONResponse({"detail": "请从本地工作台页面发起操作。"}, status_code=403)
            content_type = request.headers.get("content-type", "").lower()
            document_upload = request.method == "POST" and re.fullmatch(r"/api/projects/[^/]+/documents", request.url.path) is not None
            if request.url.path.startswith("/api/") and request.url.path.rsplit("/", 1)[-1] != "reopen" and not document_upload and not content_type.startswith("application/json"):
                return JSONResponse({"detail": "请求需使用 JSON 格式。"}, status_code=415)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
        return response

    @application.exception_handler(ProjectNotFound)
    async def missing_project(request, error):
        return JSONResponse({"detail": "研究记录不存在，请返回项目列表。"}, status_code=404)

    @application.exception_handler(catalog.ArtifactNotFound)
    async def missing_artifact(request, error):
        return JSONResponse({"detail": "档案不存在或暂不可用。"}, status_code=404)

    @application.exception_handler(ValueError)
    async def invalid_action(request, error):
        return JSONResponse({"detail": str(error)}, status_code=400)

    @application.exception_handler(benchmark_sources.SourceUnavailable)
    async def unavailable_source(request, error):
        return JSONResponse({"detail": str(error)}, status_code=503)

    @application.exception_handler(RequestValidationError)
    async def invalid_request(request, error):
        return JSONResponse({"detail": "输入格式不正确：请检查必填内容、选项及字数限制。"}, status_code=422)

    @application.get("/api/status")
    def status():
        model_status = model.status()
        configured = model_status["configured"]
        provider_id = model_status.get("provider") if model_status.get("provider") in ("deepseek", "qwen") else "qwen"
        return {"mode": provider_id if configured else "demo", "model_connected": model_status["state"] == "verified",
                "model": model_status, "storage": "sqlite", "version": "0.5.0", "build": application.state.build,
                "competition_demo": competition_demo,
                "capabilities": {"direction_generation": f"{provider_id}_available" if configured else "demo", "literature_search": "available",
                                 "model": model_status["state"], "experiments": "randomized_svd",
                                 "skill_workflow": True, "reading_notes": True,
                                 "literature_reference_import": True, "research_action_plan": True,
                                 "paper_documents": True, "document_quote_anchors": True,
                                 "local_backup": True,
                                 "theory_workspace": True, "theory_revision_review": True, "formal_verification": False,
                                 "lean_fixed_cases": True, "lean_run_storage": True}}

    @application.get("/api/model/config")
    def get_model_config():
        if hasattr(model, "config_summary"):
            return model.config_summary()
        model_status = model.status()
        return {
            "active_provider": model_status.get("provider", "qwen") if model_status.get("configured") else "demo",
            "editable": False,
            "environ_overrides": [],
            "providers": {},
        }

    @application.post("/api/model/config")
    def update_model_config(body: ModelConfigUpdate):
        if not hasattr(model, "update_local_config"):
            raise ValueError("当前服务实例不支持在线修改本机模型配置。")
        config = model.update_local_config(
            provider=body.provider,
            api_key=body.api_key,
            model=body.model,
            base_url=body.base_url,
            clear_api_key=body.clear_api_key,
        )
        return {"status": status(), "config": config}

    @application.get("/api/lean/status")
    def lean_status():
        return {"environment": lean_service.environment()}

    @application.post("/api/lean/warmup")
    def lean_warmup():
        result = lean_service.warmup()
        if result.get("error_code") == "verification_busy":
            return JSONResponse({"detail": "本机已有 Lean 核验正在运行，请稍后再试。", "warmup": result}, status_code=409)
        return {"warmup": result}

    @application.get("/api/evaluation/benchmark")
    def get_evaluation_benchmark():
        return benchmark_service.benchmark_overview()

    @application.get("/showcase", include_in_schema=False)
    def competition_entry():
        return FileResponse(BASE / "static/showcase.html")

    @application.get("/api/showcase/cases/{case}")
    def get_exhibit(case: Literal["a", "b"]):
        try:
            return competition_showcase.exhibit(case)
        except (KeyError, ValueError, OSError, TypeError, IndexError) as exc:
            raise HTTPException(503, "案例记录暂时无法核对。请重试或检查公开材料。") from exc

    @application.get("/api/showcase/cases/{case}/{kind}")
    def get_exhibit_artifact(case: Literal["a", "b"], kind: Literal["paper", "response", "review", "results", "run"]):
        try:
            raw, mime, name = competition_showcase.artifact(case, kind)
        except KeyError as exc:
            raise HTTPException(404, "该案例没有这项材料。") from exc
        except (ValueError, OSError, TypeError) as exc:
            raise HTTPException(503, "公开材料暂时无法核对。") from exc
        disposition = "inline" if kind == "paper" else "attachment"
        return Response(raw, media_type=mime, headers={"Content-Disposition": f'{disposition}; filename="{name}"',
                                                      "X-Content-Type-Options": "nosniff"})

    @application.get("/api/showcase/lean")
    def get_exhibit_lean():
        return competition_showcase.lean_summary()

    @application.get("/api/showcase/gate-replay")
    def get_competition_gate_replay():
        return Response(competition_showcase.gate_replay(), media_type="application/json",
                        headers={"Content-Disposition": 'attachment; filename="gate-replay.json"'})

    @application.get("/api/showcase/lean/{kind}")
    def get_exhibit_lean_record(kind: Literal["controls", "fresh-cache"]):
        return Response(competition_showcase.lean_artifact(kind), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="lean-{kind}.json"'})

    @application.get("/api/projects/{project_id}/evaluation")
    def get_project_evaluation(project_id: str):
        return benchmark_service.evaluate_project(store.get(project_id))

    @application.get("/api/projects/{project_id}/ai-review")
    def proposal_reviews(project_id: str):
        project = store.get(project_id)
        packet_sha, reason = None, None
        try:
            packet_sha = review_bridge.packet(project)["packet_sha256"]
        except ValueError as exc:
            reason = str(exc)
        return {"packet_sha256": packet_sha, "unavailable_reason": reason,
                "direct_model": review_bridge.configured_model() if online_reviews else None,
                "records": project.get("proposal_ai_reviews", [])}

    @application.get("/api/projects/{project_id}/ai-review/packet")
    def export_proposal_review_packet(project_id: str):
        packet = review_bridge.packet(store.get(project_id))
        return JSONResponse(packet, headers={"Content-Disposition": 'attachment; filename="research-review-packet.json"'})

    @application.post("/api/projects/{project_id}/ai-review/import")
    def import_proposal_review(project_id: str, body: review_bridge.Result):
        project = store.update(project_id, lambda p: review_bridge.save(p, body.model_dump(), "imported_file"))
        return {"records": project["proposal_ai_reviews"]}

    @application.post("/api/projects/{project_id}/ai-review/run")
    def run_proposal_review(project_id: str):
        direct_model = review_bridge.configured_model() if online_reviews else None
        if not direct_model:
            raise HTTPException(503, "本实例未启用在线审阅，可下载材料交给 Codex。")
        gate = operation_lock(project_id, "ai_review")
        if not gate.acquire(blocking=False):
            raise HTTPException(409, "本项目已有审阅请求正在运行。")
        try:
            packet = review_bridge.packet(store.get(project_id))
            try:
                result, facts = review_bridge.direct(packet, direct_model)
            except RuntimeError as exc:
                raise HTTPException(502, str(exc)) from exc
            if result["packet_sha256"] != packet["packet_sha256"]:
                raise HTTPException(502, "服务返回意见与发送的材料指纹不一致。")
            project = store.update(project_id, lambda p: review_bridge.save(p, result, "openai_responses", **facts))
            return {"records": project["proposal_ai_reviews"]}
        finally:
            gate.release()

    @application.exception_handler(review_bridge.Conflict)
    async def review_version_conflict(request, error):
        return JSONResponse({"detail": str(error)}, status_code=409)

    @application.get("/api/projects/{project_id}/reproducibility")
    def get_project_reproducibility(project_id: str):
        return benchmark_service.reproducibility_audit(store.get(project_id))

    @application.get("/api/projects/{project_id}/reproducibility-export")
    def export_project_reproducibility(project_id: str, format: Literal["md", "tex", "json"] = "md"):
        audit = benchmark_service.reproducibility_audit(store.get(project_id))
        if format == "tex":
            return Response(
                audit["latex_statement"],
                media_type="application/x-tex; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="yanzheng-reproducibility-{project_id}.tex"'},
            )
        if format == "json":
            return Response(
                json.dumps(audit, ensure_ascii=False, indent=2) + "\n",
                media_type="application/json",
                headers={"Content-Disposition": f'attachment; filename="yanzheng-reproducibility-{project_id}.json"'},
            )
        return Response(
            audit["markdown_report"],
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="yanzheng-reproducibility-{project_id}.md"'},
        )

    @application.post("/api/evaluation/tasks/{task_id}/create", status_code=201)
    def create_evaluation_task_project(task_id: str):
        project, originals = benchmark_service.create_task_project(task_id, with_original=True)
        return project_with_pending_status(store.create(project, originals=originals))

    @application.get("/api/backups/export")
    def export_backup():
        content = backup_service.create_backup(store.snapshot())
        return Response(content, media_type="application/json",
                        headers={"Content-Disposition": 'attachment; filename="yanzheng-backup-v1.json"'})

    @application.post("/api/backups/restore")
    async def restore_backup(request: Request):
        # Read with a bound before JSON parsing; no multipart parser or local
        # file paths, and no external work is triggered by importing a record.
        length = request.headers.get("content-length")
        if length is not None:
            try:
                if int(length) > backup_service.MAX_BYTES:
                    return JSONResponse({"detail": "备份文件超过 20 MiB，请选择较小的备份。"}, status_code=413)
            except ValueError:
                return JSONResponse({"detail": "备份请求大小无效。"}, status_code=400)
        content = bytearray()
        async for chunk in request.stream():
            content.extend(chunk)
            if len(content) > backup_service.MAX_BYTES:
                return JSONResponse({"detail": "备份文件超过 20 MiB，请选择较小的备份。"}, status_code=413)
        def restore_validated():
            document = backup_service.parse_backup(content)
            restored = backup_service.restored_projects(document)
            try:
                imported, skipped = store.restore_missing(restored)
            except sqlite3.Error:
                return JSONResponse({"detail": "本地数据库暂时无法保存备份；本次没有恢复任何研究，请稍后重试。"}, status_code=503)
            imported_set = set(imported)
            return {"status": "restored", "imported_count": len(imported), "skipped_count": len(skipped),
                    "total_count": len(restored), "imported_ids": imported, "skipped_ids": skipped,
                    "warnings": backup_service.WARNINGS,
                    "projects": [project_summary(item) for item in restored if item["id"] in imported_set]}
        return await run_in_threadpool(restore_validated)

    @application.get("/api/lean/cases")
    def lean_cases():
        return {"cases": lean_service.list_cases()}

    @application.get("/api/lean/sketch/templates")
    def get_lean_sketch_templates():
        return lean_sketch_service.list_templates()

    @application.get("/api/projects/{project_id}/lean/sketch")
    def list_project_lean_sketches(project_id: str):
        project = store.get(project_id)
        return lean_sketch_service.list_templates() | {"runs": list(project.get("lean_sketch_runs") or [])}

    @application.post("/api/projects/{project_id}/lean/sketch")
    def run_project_lean_sketch(project_id: str, body: dict):
        store.get(project_id)
        record = lean_sketch_service.verify_sketch(body)
        if record.get("status") == "busy":
            return JSONResponse({"detail": "受控 Lean 4 战术合成器正在运行，请稍后重试。", "sketch": record}, status_code=409)
        if record.get("status") in ("passed", "refuted", "timeout", "error"):
            def append_sketch(current):
                current.setdefault("lean_sketch_runs", []).append(copy.deepcopy(record))
            updated = store.update(project_id, append_sketch)
            return {"sketch": record, "runs": list(updated.get("lean_sketch_runs") or [])}
        return {"sketch": record, "runs": list(store.get(project_id).get("lean_sketch_runs") or [])}

    @application.get("/api/projects/{project_id}/lean/runs")
    def list_lean_runs(project_id: str):
        return {"runs": lean_runs.list(project_id)}

    @application.post("/api/projects/{project_id}/lean/runs")
    def run_lean_case(project_id: str, body: LeanRequest):
        try:
            return {"entry": lean_runs.run(project_id, body.model_dump())}
        except lean_api.LeanBusy as error:
            return JSONResponse({"detail": str(error), "code": "lean_busy"}, status_code=409)
        except lean_api.LeanExecutionError as error:
            return JSONResponse({"detail": str(error), "code": "lean_result_unavailable"}, status_code=502)
        except lean_api.LeanSaveError as error:
            return JSONResponse({"detail": str(error), "code": "lean_save_failed", "persisted": False,
                                 "reservation_id": error.reservation_id, "unsaved_entry": error.entry}, status_code=503)

    @application.get("/api/projects/{project_id}/lean/runs/{run_id}/export")
    def export_lean_run(project_id: str, run_id: str, format: Literal["json"] = "json"):
        entry = lean_runs.get(project_id, run_id)
        if entry is None:
            return JSONResponse({"detail": "Lean 核验记录不存在。"}, status_code=404)
        return Response(json.dumps(entry, ensure_ascii=False, indent=2) + "\n", media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="yanzheng-lean-{entry["id"]}.json"'})

    @application.get("/api/library")
    def library():
        return catalog.library()

    @application.get("/api/library/artifacts/{artifact_id}")
    def download_artifact(artifact_id: str):
        path = catalog.artifact_path(artifact_id)
        return FileResponse(path, media_type="application/json", filename=path.name)

    @application.get("/api/projects")
    def projects():
        return {"projects": [project_summary(project) for project in store.list()]}

    @application.post("/api/projects", status_code=201)
    def create_project(body: Intake):
        form = body.model_dump(exclude={"planning_mode"})
        if body.planning_mode == "skill":
            project = store.create(workflow.initialize_project(form))
            advance_skill(project["id"])
            # Even a failed first call returns the saved input and retry state.
            return project_with_pending_status(store.get(project["id"]))
        return project_with_pending_status(store.create(engine.create_project(form)))

    def project_with_pending_status(project):
        """Read-only public view: transient staleness flag is never persisted."""
        value = lean_api.project_view(project)
        value["validation_report"] = verification_pipeline.report(project)
        if isinstance(value.get("workflow"), dict):
            value["workflow"]["pending_proposal_stale"] = workflow.pending_proposal_is_stale(project)
        if isinstance(value.get("research_plan"), dict):
            value["research_plan"]["context_stale"] = workflow.research_plan_stale(project)
        if value.get("paper_documents"):
            available = store.paper_document_original_ids(project["id"])
            for document in value["paper_documents"]:
                document["original_available"] = document["id"] in available
        return value

    @application.get("/api/projects/{project_id}")
    def get_project(project_id: str):
        return project_with_pending_status(store.get(project_id))

    @application.get("/api/projects/{project_id}/validation")
    def project_validation(project_id: str):
        return verification_pipeline.report(store.get(project_id))

    def public_update(project_id, mutation):
        return project_with_pending_status(store.update(project_id, mutation))

    @application.post("/api/projects/{project_id}/answers")
    def answer_project(project_id: str, body: Answers):
        if store.get(project_id).get("workflow", {}).get("mode") == "skill":
            return advance_skill(project_id, answers=body.answers)
        return public_update(project_id, lambda project: engine.answer_questions(project, body.answers))

    @application.post("/api/projects/{project_id}/advance")
    def advance_project(project_id: str, body: Advance):
        return advance_skill(project_id, body.answers, body.material)

    @application.post("/api/projects/{project_id}/direction/proposals/{proposal_id}/accept")
    def accept_direction_proposal(project_id: str, proposal_id: str, body: TheoryRequest):
        try:
            return project_with_pending_status(store.update(project_id, lambda current: workflow.accept_proposal(current, proposal_id)))
        except workflow.ProposalConflict as error:
            return JSONResponse({"detail": str(error), "status": "stale_proposal"}, status_code=409)

    @application.post("/api/projects/{project_id}/direction/proposals/{proposal_id}/reject")
    def reject_direction_proposal(project_id: str, proposal_id: str, body: DirectionProposalDecision):
        try:
            return project_with_pending_status(store.update(project_id, lambda current: workflow.reject_proposal(current, proposal_id, body.reason)))
        except workflow.ProposalConflict as error:
            return JSONResponse({"detail": str(error), "status": "stale_proposal"}, status_code=409)

    @application.post("/api/projects/{project_id}/select")
    def select_project(project_id: str, body: Selection):
        return public_update(project_id, lambda project: engine.select_topic(project, body.topic_id, body.reason))

    @application.post("/api/projects/{project_id}/generate")
    def generate_project_directions(project_id: str):
        if store.get(project_id).get("workflow", {}).get("mode") == "skill":
            return advance_skill(project_id)
        gate = operation_lock(project_id, "workflow")
        if not gate.acquire(blocking=False):
            return JSONResponse({"detail": "此研究已有模型步骤正在进行，请等待完成。"}, status_code=409)
        try:
            return generate_legacy_directions(project_id)
        finally:
            gate.release()

    def generate_legacy_directions(project_id):
        project = store.get(project_id)
        if project["stage"] != "directions_ready":
            return JSONResponse({"detail": "请先完成澄清；已选题的研究请先返回候选比较。"}, status_code=409)
        revision = project["updated_at"]
        messages = planner.build_messages(project)
        input_hash = hashlib.sha256(json.dumps(messages, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
        try:
            payload, call = model.complete(messages)
        except ModelServiceError as error:
            call = copy.deepcopy(error.record)
            call.update({"input_revision": revision, "input_sha256": input_hash, "prompt_version": planner.PROMPT_VERSION})
            model.record_result(call)
            # A rejected duplicate did not call the model and must not invalidate
            # the real in-flight generation by changing the project revision.
            if call.get("attempts", 0):
                store.update(project_id, lambda current: planner.apply_failure(current, call))
            return JSONResponse({"detail": error.public_message}, status_code=error.http_status)
        call.update({"input_revision": revision, "input_sha256": input_hash, "prompt_version": planner.PROMPT_VERSION})
        try:
            planner.validate_payload(payload)
        except (ValueError, TypeError):
            call.update({"status": "failed", "application_status": "rejected", "error_code": "invalid_plan",
                         "summary": "模型已返回，但候选结构或业务边界不合要求；原有候选已保留。"})
            model.record_result(call)
            store.update(project_id, lambda current: planner.apply_failure(current, call))
            return JSONResponse({"detail": call["summary"]}, status_code=502)
        conflict = []

        def apply_if_current(current):
            if current["updated_at"] != revision or current["stage"] != "directions_ready":
                call.update({"application_status": "discarded_conflict", "summary": "模型已返回，但期间项目发生变化；保留当前候选，请确认后再试。"})
                planner.apply_failure(current, call)
                conflict.append(True)
            else:
                call["application_status"] = "applied"
                planner.apply_result(current, payload, call)

        result = store.update(project_id, apply_if_current)
        model.record_result(call)
        if conflict:
            return JSONResponse({"detail": call["summary"]}, status_code=409)
        return project_with_pending_status(result)

    @application.post("/api/projects/{project_id}/literature-search")
    def search_project_literature(project_id: str, body: LiteratureSearch):
        # Resolve before making requests; network I/O never holds SQLite's write lock.
        project = store.get(project_id)
        record = literature_service.search(project["direction_map"]["initial_idea"], body.query, body.provider, body.limit)
        return public_update(project_id, lambda current: engine.add_literature_search(current, record))

    @application.post("/api/projects/{project_id}/literature-import")
    def import_project_reference(project_id: str, body: ReferenceImport):
        parsed = literature_service.parse_reference(body.reference)
        gate = operation_lock(project_id, "research_tools")
        if not gate.acquire(blocking=False):
            return JSONResponse({"detail": "此项目已有研究工具正在运行，请等待结果保存。"}, status_code=409)
        try:
            project = store.get(project_id)
            existing = next((run for run in project.get("literature_searches", [])
                             if run.get("import_reference", {}).get("key") == parsed["key"] and run.get("sources")), None)
            if existing:
                return {"project": project_with_pending_status(project), "import_status": "success",
                        "run_id": existing["id"], "duplicate": True}
            record = literature_service.import_reference(project["direction_map"]["initial_idea"], body.reference)
            result = store.update(project_id, lambda current: engine.add_literature_search(current, record))
            return {"project": project_with_pending_status(result), "import_status": record["search_log"][0]["status"],
                    "run_id": record["id"], "duplicate": False}
        finally:
            gate.release()

    @application.post("/api/projects/{project_id}/research-plan")
    def create_project_research_plan(project_id: str, body: ResearchPlanCreate):
        gate = operation_lock(project_id, "research_tools")
        if not gate.acquire(blocking=False):
            return JSONResponse({"detail": "已有行动正在运行，请等待完成后再创建计划。"}, status_code=409)
        try:
            result = store.update(project_id, lambda current: workflow.create_research_plan(current, body.provider))
            return project_with_pending_status(result)
        finally:
            gate.release()

    @application.post("/api/projects/{project_id}/documents")
    async def import_paper_document(project_id: str, request: Request,
                                    run_id: str = Query(min_length=1, max_length=100),
                                    source_id: str = Query(min_length=1, max_length=100),
                                    filename: str = Query(min_length=1, max_length=180),
                                    binding_confirmed: str = ""):
        if binding_confirmed != "true":
            return JSONResponse({"detail": "请先确认此文件对应当前题录；程序不会自动认证论文作者、版本或发布来源。"}, status_code=400)
        literature_service.paper_filename(filename)
        project = await run_in_threadpool(store.get, project_id)
        literature_service.document_source(project, run_id, source_id)
        gate = operation_lock(project_id, "paper_documents")
        if not gate.acquire(blocking=False):
            return JSONResponse({"detail": "此研究已有正文正在导入，请等待完成后再试。"}, status_code=409)
        try:
            length = request.headers.get("content-length")
            if length is not None:
                try:
                    if int(length) < 0:
                        raise ValueError()
                    if int(length) > literature_service.PAPER_MAX_BYTES:
                        return JSONResponse({"detail": "正文文件超过 8 MiB，未保存；请选择较小文件。"}, status_code=413)
                except ValueError:
                    return JSONResponse({"detail": "正文请求大小无效。"}, status_code=400)
            content = bytearray()
            async for chunk in request.stream():
                if len(content) + len(chunk) > literature_service.PAPER_MAX_BYTES:
                    return JSONResponse({"detail": "正文文件超过 8 MiB，未保存；请选择较小文件。"}, status_code=413)
                content.extend(chunk)
            try:
                document = await run_in_threadpool(literature_service.extract_paper_document,
                                                  bytes(content), filename, run_id, source_id)
                result = await run_in_threadpool(store.attach_paper_document, project_id, document, bytes(content))
            except literature_service.PaperExtractionTimeout as error:
                return JSONResponse({"detail": str(error)}, status_code=504)
            except literature_service.PaperExtractionUnavailable as error:
                return JSONResponse({"detail": str(error)}, status_code=503)
            except sqlite3.Error:
                return JSONResponse({"detail": "本地正文保存失败，本次文件与提取记录均未写入，请稍后重试。"}, status_code=503)
            return await run_in_threadpool(project_with_pending_status, result)
        finally:
            gate.release()

    @application.get("/api/projects/{project_id}/documents/{document_id}/original")
    def download_paper_original(project_id: str, document_id: str):
        result = store.get_paper_document_original(project_id, document_id)
        if result is None:
            return JSONResponse({"detail": "本机没有这份正文原件；备份只携带提取文字，可重新导入相同文件恢复原件下载。"}, status_code=404)
        document, payload = result
        filename = literature_service.paper_filename(document["filename"])
        media_type = {".pdf": "application/pdf", ".txt": "text/plain", ".md": "text/markdown"}[Path(filename).suffix.lower()]
        disposition = "attachment; filename=\"paper-original" + Path(filename).suffix.lower() + "\"; filename*=UTF-8''" + quote(filename, safe="")
        return Response(payload, media_type=media_type,
                        headers={"Content-Disposition": disposition, "X-Content-Type-Options": "nosniff"})

    @application.get("/api/projects/{project_id}/documents/{document_id}/blocks")
    def get_paper_document_blocks(project_id: str, document_id: str):
        project = store.get(project_id)
        doc = next((d for d in (project.get("paper_documents") or []) if isinstance(d, dict) and d.get("id") == document_id), None)
        if doc is None:
            return JSONResponse({"detail": "本项目未找到该正文文档。"}, status_code=404)
        return entailment_service.extract_document_blocks(doc)

    @application.get("/api/projects/{project_id}/entailment")
    def get_project_entailment(project_id: str):
        return entailment_service.audit_claim_entailment(store.get(project_id))

    @application.get("/api/projects/{project_id}/privacy-audit")
    def get_project_privacy_audit(project_id: str):
        return entailment_service.privacy_outbound_audit(store.get(project_id))

    @application.post("/api/projects/{project_id}/research-plan/pause")
    def pause_project_research_plan(project_id: str, body: TheoryRequest):
        def pause(current):
            if not current.get("research_plan"):
                raise ValueError("还没有保存行动计划。")
            current["research_plan"]["status"] = "paused"
            engine.add_event(current, "research_plan_paused", "暂停后续行动；已开始的请求仍单独保留结果。")
        return project_with_pending_status(store.update(project_id, pause))

    @application.post("/api/projects/{project_id}/research-plan/actions/{action_id}/run")
    def run_project_research_action(project_id: str, action_id: str, body: ResearchActionRun):
        gate = operation_lock(project_id, "research_tools")
        if not gate.acquire(blocking=False):
            return JSONResponse({"detail": "此项目已有研究工具正在运行，请等待结果保存。"}, status_code=409)
        try:
            project = store.get(project_id)
            plan = project.get("research_plan") or {}
            action = next((a for a in plan.get("actions", []) if a["id"] == action_id), None)
            if (action and action["status"] == "planned" and action["kind"] == "direction_revision"
                    and not model.status().get("configured")):
                raise ValueError("请先配置模型；本次没有调用模型，也没有消耗计划操作预算。")
            reserved = []
            try:
                project = store.update(project_id, lambda current: reserved.append(
                    workflow.reserve_research_action(current, body.plan_id, action_id, body.request_id)))
            except workflow.ProposalConflict as error:
                return JSONResponse({"detail": str(error)}, status_code=409)
            if not reserved[0]:
                return project_with_pending_status(project)
            action = next(a for a in project["research_plan"]["actions"] if a["id"] == action_id)
            try:
                if action["kind"] == "literature_search":
                    record = literature_service.search(project["direction_map"]["initial_idea"],
                                                       action["query"], action["provider"], action["limit"])
                    def save_result(current):
                        engine.add_literature_search(current, record)
                        status = record["search_log"][0]["status"]
                        workflow.finish_research_action(current, body.plan_id, action_id,
                            "succeeded" if status == "success" else status,
                            "公开检索已记录：" + {"success": "返回题录", "empty": "未返回题录", "failed": "请求未完成"}.get(status, status),
                            run_id=record["id"], result_count=len(record["sources"]))
                    result = store.update(project_id, save_result)
                else:
                    advance_skill(project_id)
                    def save_revision(current):
                        pending = current.get("workflow", {}).get("pending_proposal")
                        workflow.finish_research_action(current, body.plan_id, action_id,
                            "awaiting_review" if pending else "failed",
                            "已保存证据驱动的修订提议，等待你审阅接受或放弃。" if pending else "模型推进未生成可接受提议，请查看调用记录；不会自动重试。",
                            proposal_id=pending.get("id") if pending else None)
                    result = store.update(project_id, save_revision)
            except Exception:
                store.update(project_id, lambda current: workflow.finish_research_action(
                    current, body.plan_id, action_id, "interrupted_result_unknown",
                    "本次结果未能完整确认；请查看独立工具记录，系统不会自动重试。"))
                return JSONResponse({"detail": "行动结果未能完整确认，请刷新查看工具记录。"}, status_code=503)
            return project_with_pending_status(result)
        finally:
            gate.release()

    @application.post("/api/projects/{project_id}/reading-notes")
    def save_reading_note(project_id: str, body: ReadingNote):
        def save(current):
            run = next((item for item in current.get("literature_searches", []) if item["id"] == body.run_id), None)
            source = next((item for item in run["sources"] if item["id"] == body.source_id), None) if run else None
            if source is None:
                raise ValueError("来源不属于该项目的这轮检索，请刷新后重试。")
            note_payload = body.model_dump()
            if body.document_anchor is not None:
                anchor = literature_service.validate_document_anchor(current, body.run_id, body.source_id, body.document_anchor)
                document = next(item for item in current["paper_documents"] if item["id"] == anchor["document_id"])
                note_payload.update(document_anchor=anchor, locator=literature_service.document_anchor_locator(anchor, document["filename"]))
            else:
                note_payload.pop("document_anchor", None)
            if body.source_version is None:
                for key in ("source_version", "source_sha256", "source_sha256_scope"):
                    note_payload.pop(key, None)
            note = note_payload | {"id": uuid.uuid4().hex, "checked_at": engine.now(), "origin": "user_attested"}
            if source.get("import_metadata"):
                note["bibliographic_snapshot"] = {key: copy.deepcopy(source.get(key)) for key in
                    ("title", "url", "identifiers", "versions", "import_metadata")}
            if body.source_version is not None:
                # Declared only: the application never opens or authenticates the original file.
                note["source_fingerprint"] = {
                    "source_version": body.source_version,
                    "source_sha256": body.source_sha256,
                    "source_sha256_scope": body.source_sha256_scope,
                    "declared_at": engine.now(),
                    "origin": "user_declared",
                    "caveat": workflow.SOURCE_FINGERPRINT_CAVEAT,
                }
            current.setdefault("reading_notes", []).append(note)
            note_summary = "用户确认阅读并保存摘录：" + source["title"] + "；位置：" + note["locator"]
            if body.source_version is not None:
                note_summary += "；另保存用户声明的原文版本/文件哈希（未认证）"
            engine.add_event(current, "reading_note_added", note_summary)
        return project_with_pending_status(store.update(project_id, save))

    @application.post("/api/theory/examples", status_code=201)
    def create_theory_example(body: TheoryExample):
        return project_with_pending_status(store.create(theory_examples.create_example(body.name)))

    def workspace_with_access(project):
        result = theory.workspace(project)
        result["checking"]["evidence_access"] = evidence.metadata()
        return result

    @application.get("/api/projects/{project_id}/theory")
    def theory_workspace(project_id: str):
        return workspace_with_access(store.get(project_id))

    @application.post("/api/projects/{project_id}/theory/card")
    def save_theory_card(project_id: str, body: TheoryCard):
        return public_update(project_id, lambda current: theory.save_card(current, body.card, body.expected_version))

    @application.post("/api/projects/{project_id}/theory/propose")
    def propose_theory_revision(project_id: str, body: TheoryPropose):
        # Both model paths share the same project gate, so a skipped request
        # cannot invalidate the other path's genuine in-flight result.
        gate = operation_lock(project_id, "workflow")
        if not gate.acquire(blocking=False):
            return JSONResponse({"detail": "此命题已有修订请求正在进行，请等待完成。"}, status_code=409)
        try:
            project = store.get(project_id)
            messages = theory.build_messages(project)
            if body.context_token is not None and body.context_token != theory._hash(messages):
                return JSONResponse({"detail": "下一轮材料已变化，请重新检查上下文；本次未调用模型。"}, status_code=409)
            revision = project["updated_at"]
            input_hash = hashlib.sha256(json.dumps(messages, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()

            def record_failure(call, captured, diagnostic):
                if call.get("attempts", 0) or call.get("error_code") != "busy":
                    store.update(project_id, lambda current: theory.archive_failure(
                        current, call, captured, project, messages, diagnostic))
                model.record_result(call)

            try:
                payload, call = getattr(model, "complete_for_theory", model.complete)(messages)
            except ModelServiceError as error:
                call = copy.deepcopy(error.record)
                captured = call.pop("_response_capture", None)
                call.update(input_revision=revision, input_sha256=input_hash, prompt_version=theory.PROMPT_VERSION)
                record_failure(call, captured, error.public_message)
                return JSONResponse({"detail": error.public_message}, status_code=error.http_status)
            captured = call.pop("_response_capture", None)
            call.update(input_revision=revision, input_sha256=input_hash, prompt_version=theory.PROMPT_VERSION)
            try:
                theory.validate_payload(payload, project)
            except (ValueError, TypeError) as error:
                call.update(status="failed", application_status="rejected", error_code="invalid_theory",
                            summary="修订输出未通过命题、引理或引用校验，当前命题与已有提议均已保留，可重试。")
                record_failure(call, captured, str(error))
                return JSONResponse({"detail": call["summary"]}, status_code=502)
            conflict = []

            def save_proposal(current):
                # Clock resolution is not a revision guarantee (including on Windows).
                # Preserve the real response even when two edits share a timestamp.
                if (current["updated_at"] != revision or
                        theory.context_fingerprint(current) != theory.context_fingerprint(project)):
                    call.update(application_status="discarded_conflict", summary="请求期间研究发生变化，本次提议未覆盖当前内容。")
                    theory.archive_failure(current, call, captured, project, messages, call["summary"])
                    conflict.append(True)
                else:
                    call.update(application_status="pending_review", summary="修订提议已保存，等待研究者审阅；当前命题尚未改变。")
                    theory.store_proposal(current, payload, call, input_project=project)

            result = store.update(project_id, save_proposal)
            model.record_result(call)
            if conflict:
                return JSONResponse({"detail": call["summary"]}, status_code=409)
            return project_with_pending_status(result)
        finally:
            gate.release()

    @application.get("/api/projects/{project_id}/theory/next-context")
    def theory_next_context(project_id: str):
        return theory.next_context(store.get(project_id))

    @application.post("/api/projects/{project_id}/theory/checks")
    def save_theory_check(project_id: str, body: CheckMaterial):
        try:
            return public_update(project_id, lambda current: theory_review.save(current, body.model_dump(exclude_unset=True)))
        except theory_review.Conflict as error:
            return JSONResponse({"detail": str(error)}, status_code=409)

    @application.post("/api/projects/{project_id}/theory/cases")
    def register_theory_case(project_id: str, body: CheckCase):
        try:
            return public_update(project_id, lambda current: theory_review.register_case(current, body.model_dump()))
        except theory_review.Conflict as error:
            return JSONResponse({"detail": str(error)}, status_code=409)

    @application.post("/api/projects/{project_id}/theory/checks/{record_id}/reviews")
    def review_theory_check(project_id: str, record_id: str, body: CheckReview):
        if not theory_review.record(store.get(project_id), record_id):
            return JSONResponse({"detail": "本项目没有该核查材料。"}, status_code=404)
        try:
            return public_update(project_id, lambda current: theory_review.review(current, record_id, body.model_dump()))
        except theory_review.Conflict as error:
            return JSONResponse({"detail": str(error)}, status_code=409)

    def associated_artifact(project_id, record_id, artifact_id):
        project = store.get(project_id)
        item = theory_review.record(project, record_id)
        if item is None:
            return None, None, JSONResponse({"detail": "本项目没有该核查材料。"}, status_code=404)
        declarations = theory_review.artifact_declarations(item, artifact_id)
        if not declarations:
            return None, None, JSONResponse({"detail": "该原件未明确关联此条材料。", "status": "unassociated"}, status_code=403)
        return project, declarations, None

    @application.post("/api/projects/{project_id}/theory/checks/{record_id}/artifacts/describe")
    def describe_check_artifact(project_id: str, record_id: str, body: CheckArtifactAccess, request: Request):
        if request.query_params:
            return JSONResponse({"detail": "不接受查询参数；只提交 artifact_id。"}, status_code=422)
        _, _, error = associated_artifact(project_id, record_id, body.artifact_id)
        if error is not None:
            return error
        try:
            return evidence.describe(body.artifact_id)
        except evidence_access.Unavailable:
            return JSONResponse({"detail": "固定原件注册器不可用。", "status": "registry_unavailable"}, status_code=503)

    @application.post("/api/projects/{project_id}/theory/checks/{record_id}/artifacts/read")
    def read_check_artifact(project_id: str, record_id: str, body: CheckArtifactAccess, request: Request):
        if request.query_params:
            return JSONResponse({"detail": "不接受查询参数；只提交 artifact_id。"}, status_code=422)
        project, declarations, error = associated_artifact(project_id, record_id, body.artifact_id)
        if error is not None:
            return error
        item = theory_review.record_view(project, theory_review.record(project, record_id))
        unavailable = False
        try:
            result = evidence.read(body.artifact_id, declarations)
        except evidence_access.Unavailable:
            unavailable = True
            result = {"artifact_id": body.artifact_id, "status": "registry_unavailable"}
        fact = {"id": str(uuid.uuid4()), "artifact_id": body.artifact_id, "recorded_at": engine.now(),
            "material_sha256_at_read": item["material_sha256"], "target": copy.deepcopy(item["target"]),
            "stale_reasons_at_read": item["stale_reasons"], "service": evidence.metadata(), "result": result}
        try:
            # File IO happened above, outside SQLite's write transaction. Recheck ownership/association.
            store.update(project_id, lambda current: theory_review.append_artifact_read(current, record_id, fact))
        except (OSError, sqlite3.Error, theory_review.Conflict, ProjectNotFound):
            return JSONResponse({"detail": "读取已结束，事实未保存；保留此结果并核对本地存储。", "saved": False, "fact": fact}, status_code=503)
        return JSONResponse({"saved": True, "fact": fact, "detail": "注册器不可用；失败事实已保存。" if unavailable else "本次读取事实已保存。"}, status_code=503 if unavailable else 200)

    @application.get("/api/projects/{project_id}/theory/checks/{record_id}/export")
    def export_theory_check(project_id: str, record_id: str, format: Literal["json", "md"] = "json"):
        project = store.get(project_id)
        item = theory_review.record(project, record_id)
        if not item:
            return JSONResponse({"detail": "本项目没有该核查材料。"}, status_code=404)
        entry = theory_review.record_view(project, item)
        content = theory_review.markdown([entry]) if format == "md" else json.dumps(entry, ensure_ascii=False, indent=2) + "\n"
        return Response(content, media_type="text/markdown; charset=utf-8" if format == "md" else "application/json",
            headers={"Content-Disposition": f'attachment; filename="theory-check-{record_id}.{format}"'})

    @application.get("/api/projects/{project_id}/theory/failures/{failure_id}")
    def theory_failure(project_id: str, failure_id: str):
        entry = theory.failure_record(store.get(project_id), failure_id)
        return entry if entry else JSONResponse({"detail": "本项目没有该失败记录。"}, status_code=404)

    @application.post("/api/projects/{project_id}/theory/failures/{failure_id}/reviews")
    def review_theory_failure(project_id: str, failure_id: str, body: FailureReview):
        if not theory.failure_record(store.get(project_id), failure_id):
            return JSONResponse({"detail": "本项目没有该失败记录。"}, status_code=404)
        try:
            return public_update(project_id, lambda current: theory.review_failure(
                current, failure_id, body.reason, body.expected_revision, body.request_id))
        except theory.ReviewConflict as error:
            return JSONResponse({"detail": str(error)}, status_code=409)

    @application.get("/api/projects/{project_id}/theory/failures/{failure_id}/export")
    def export_theory_failure(project_id: str, failure_id: str, format: Literal["json", "md"] = "json"):
        entry = theory.failure_record(store.get(project_id), failure_id)
        if not entry:
            return JSONResponse({"detail": "本项目没有该失败记录。"}, status_code=404)
        content = json.dumps(entry, ensure_ascii=False, indent=2) + "\n"
        media_type = "application/json"
        if format == "md":
            content = theory.render_failure_markdown(entry)
            media_type = "text/markdown; charset=utf-8"
        return Response(content, media_type=media_type,
                        headers={"Content-Disposition": f'attachment; filename="theory-failure-{entry["id"]}.{format}"'})

    @application.post("/api/projects/{project_id}/theory/proposals/{proposal_id}/accept")
    def accept_theory_revision(project_id: str, proposal_id: str, body: TheoryRequest):
        return public_update(project_id, lambda current: theory.apply_proposal(current, proposal_id))

    @application.post("/api/projects/{project_id}/theory/proposals/{proposal_id}/reject")
    def reject_theory_revision(project_id: str, proposal_id: str, body: TheoryReview):
        return public_update(project_id, lambda current: theory.reject_proposal(current, proposal_id, body.reason))

    @application.get("/api/projects/{project_id}/theory/export")
    def export_theory(project_id: str, format: Literal["md", "json"] = "md"):
        project = store.get(project_id)
        if format == "md":
            content, media_type = theory.render_markdown(project), "text/markdown; charset=utf-8"
        else:
            content = json.dumps(workspace_with_access(project), ensure_ascii=False, indent=2) + "\n"
            media_type = "application/json"
        return Response(content, media_type=media_type,
                        headers={"Content-Disposition": f'attachment; filename="yanzheng-theory-{project_id}.{format}"'})

    @application.get("/api/projects/{project_id}/experiments")
    def experiment_workspace(project_id: str):
        project = store.get(project_id)
        return (
            experiments.supported(project)
            | {
                "defaults": experiments.defaults(),
                "runs": project.get("experiments", []),
                "micro_templates": micro_experiments.list_templates(project),
            }
        )

    @application.post("/api/projects/{project_id}/experiments")
    def run_experiment(project_id: str, body: dict):
        project = store.get(project_id)
        support = experiments.supported(project)
        if not support["supported"]:
            return JSONResponse({"detail": support["reason"]}, status_code=409)
        config = experiments.validate_config(body)
        gate = operation_lock(project_id, "experiment")
        if not gate.acquire(blocking=False):
            return JSONResponse({"detail": "此项目的实验正在运行，请等待完成。"}, status_code=409)
        try:
            record = experiments.run(project, config)
            return public_update(project_id, lambda current: experiments.attach_result(current, record))
        finally:
            gate.release()

    @application.get("/api/projects/{project_id}/micro-experiments")
    def get_micro_experiments(project_id: str):
        project = store.get(project_id)
        dmap = project.get("direction_map") or {}
        selected_ok = bool(dmap.get("stage") == "topic_selected" and dmap.get("selected_topic_id"))
        return micro_experiments.list_templates(project) | {
            "topic_selected": selected_ok,
            "runs": [r for r in project.get("experiments", []) if r.get("experiment_type") in micro_experiments.TEMPLATES],
        }

    @application.post("/api/projects/{project_id}/micro-experiments")
    def run_micro_experiment(project_id: str, body: dict):
        project = store.get(project_id)
        dmap = project.get("direction_map") or {}
        if dmap.get("stage") != "topic_selected" or not dmap.get("selected_topic_id"):
            return JSONResponse({"detail": "请先在「方向探索」中明确选定一个候选研究方向，再运行受控数值微实验。"}, status_code=409)
        config = micro_experiments.validate_config(body)
        gate = operation_lock(project_id, "experiment")
        if not gate.acquire(blocking=False):
            return JSONResponse({"detail": "此项目的实验正在运行，请等待完成。"}, status_code=409)
        try:
            record = micro_experiments.run(project, config)
            return public_update(project_id, lambda current: micro_experiments.attach_result(current, record))
        finally:
            gate.release()

    @application.get("/api/projects/{project_id}/falsification")
    def get_project_falsification(project_id: str):
        return falsification_service.run_falsification_probes(store.get(project_id))

    @application.post("/api/projects/{project_id}/falsification/red-team")
    def post_project_red_team(project_id: str, body: RedTeamRequest):
        project = store.get(project_id)
        return falsification_service.run_red_team_challenge(project, model_service=model, use_model=body.use_model)

    @application.get("/api/pitfalls")
    def get_workspace_pitfalls(project_id: str | None = Query(default=None)):
        all_projects = store.list()
        active = None
        if project_id:
            try:
                active = store.get(project_id)
            except ProjectNotFound:
                active = None
        return falsification_service.workspace_pitfall_ledger(all_projects, active_project=active)

    @application.get("/api/projects/{project_id}/experiments/{run_id}/export")
    def export_experiment(project_id: str, run_id: str, format: Literal["json", "csv"] = "json"):
        project = store.get(project_id)
        run = next((item for item in project.get("experiments", []) if item["id"] == run_id), None)
        if run is None:
            raise ProjectNotFound(run_id)
        if format == "csv":
            csv_exporter = micro_experiments.export_csv if run.get("experiment_type") in micro_experiments.TEMPLATES else experiments.export_csv
            content = csv_exporter(run)
        else:
            content = json.dumps(run, ensure_ascii=False, indent=2) + "\n"
        return Response(content, media_type="text/csv; charset=utf-8" if format == "csv" else "application/json",
                        headers={"Content-Disposition": f'attachment; filename="yanzheng-experiment-{run_id}.{format}"'})

    @application.get("/api/projects/{project_id}/literature/{search_id}/export")
    def export_literature(project_id: str, search_id: str):
        project = store.get(project_id)
        record = next((run for run in project.get("literature_searches", []) if run["id"] == search_id), None)
        if record is None:
            raise ProjectNotFound(search_id)
        return Response(json.dumps(record, ensure_ascii=False, indent=2) + "\n", media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="yanzheng-literature-{record["id"]}.json"'})

    @application.post("/api/projects/{project_id}/reopen")
    def reopen_project(project_id: str):
        return public_update(project_id, engine.reopen_project)

    @application.get("/api/projects/{project_id}/export")
    def export_project(project_id: str):
        project = project_with_pending_status(store.get(project_id))
        engine.assert_saved_direction_map(project["direction_map"])
        return Response(json.dumps(project, ensure_ascii=False, indent=2) + "\n", media_type="application/json", headers={"Content-Disposition": f'attachment; filename="yanzheng-{project["id"]}.json"'})

    @application.get("/api/projects/{project_id}/plan")
    def export_plan(project_id: str):
        project = store.get(project_id)
        return Response(engine.render_plan(project), media_type="text/markdown; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="yanzheng-plan-{project["id"]}.md"'})

    @application.get("/api/projects/{project_id}/decision-package")
    def export_decision_package(project_id: str, format: Literal["md", "tex", "json"] = "md"):
        project = store.get(project_id)
        try:
            if format == "tex":
                tex_content = benchmark_service.render_decision_package_latex(project)
                return Response(
                    tex_content,
                    media_type="application/x-tex; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="yanzheng-decision-package-{project["id"]}.tex"'},
                )
            md_content = engine.render_decision_package(project)
            if format == "json":
                payload = {
                    "project_id": project["id"],
                    "title": project.get("title"),
                    "markdown": md_content,
                    "reproducibility": benchmark_service.reproducibility_audit(project),
                }
                return Response(
                    json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                    media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="yanzheng-decision-package-{project["id"]}.json"'},
                )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return Response(md_content, media_type="text/markdown; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="yanzheng-decision-package-{project["id"]}.md"'})

    @application.get("/")
    def home():
        return FileResponse(BASE / "static/index.html")

    application.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
    return application


app = create_app()
