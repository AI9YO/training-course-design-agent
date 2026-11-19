"""과정 흐름 API. 운영자 이름(X-Operator)과 역할(X-Role)은 화면 로그인에서 받아 권한을 검사하고 관문 기록에 남긴다."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import quote, unquote

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app import config, deps
from app.api.timetable import snapshot as timetable_snapshot
from app.api.timetable import timetables_for
from app.core import roles
from app.core.models import Conditions, PersonaSpec
from app.core.next_action import next_action
from app.core.prefill import apply as prefill_apply
from app.core.rules.catalog import list_presets, load_preset
from app.core.rules.merge import gate_blockers, groups
from app.core.verdict import DEFAULT_THRESHOLD
from app.demo import demo_conditions
from app.docio.docx_writer import to_docx
from app.docio.export import to_csv, to_xlsx
from app.docio.extract import ExtractError, extract
from app.docio.import_schedule import ScheduleImportError as ImportError_
from app.docio.import_schedule import parse_schedule
from app.docio.pptx_writer import to_pptx
from app.docio.split import find_parts
from app.llm import LLMError
from app.llm.ledger import BudgetExceeded
from app.services.workflow import (
    DEFAULT_RUNS,
    FlowError,
    base_roster,
    load_domain,
    original_path,
    roster_of,
    rules_of,
)

router = APIRouter(prefix="/api")
DocKind = Literal["announcement", "criteria", "form", "regulation", "institution", "other"]


def _by(x_operator: str | None, x_role: str | None = None) -> str:
    """헤더는 ASCII만 실을 수 있어 화면이 encodeURIComponent로 보낸다. 역할이 있으면 이름 뒤에 붙여 기록한다."""
    name = unquote(x_operator or "").strip()[:40] or "운영자"
    return f"{name} ({roles.ROLE_LABEL[x_role]})" if x_role in roles.ROLE_LABEL else name


def require(perm: roles.Perm):
    """권한 검사 의존성. 통과하면 관문 기록에 남길 이름을 돌려준다."""
    def dep(x_operator: Annotated[str | None, Header()] = None,
            x_role: Annotated[str | None, Header()] = None) -> str:
        role = (x_role or "").strip() or None
        if role is not None and role not in roles.ROLE_LABEL:
            raise HTTPException(400, f"없는 역할: {role}")
        if not roles.can(role, perm):
            raise HTTPException(403, f"{roles.ROLE_LABEL[role]} 계정으로는 할 수 없는 일이에요. "
                                     f"{roles.holders(perm)} 계정으로 로그인해 주세요.")
        return _by(x_operator, role)
    return dep


Work = Annotated[str, Depends(require("work"))]            # 실무자: 서류·조건·생성·수정·자료·제출 서류
RulesGate = Annotated[str, Depends(require("rules"))]      # 검토자: 규정 결정·확정·다시 열기
ApproveGate = Annotated[str, Depends(require("approve"))]  # 승인권자: 승인·승인 취소
WORK = [Depends(require("work"))]


@router.get("/roles")
def role_catalog() -> dict:
    return roles.catalog()


def _need(pid: str) -> dict:
    p = deps.store.project(pid)
    if p is None:
        raise HTTPException(404, f"없는 과정: {pid}")
    return p


def _wrap(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except FlowError as e:
        raise HTTPException(409, str(e)) from e
    except KeyError as e:
        raise HTTPException(404, str(e.args[0] if e.args else e)) from e


def _version_brief(v) -> dict:
    return {"no": v.no, "origin": v.origin, "status": v.status, "parent": v.parent, "round": v.round, "depth": v.depth,
            "change_summary": v.change_summary, "created_at": v.created_at.isoformat(timespec="seconds"),
            "passed": v.verdict.passed if v.verdict else None, "avg": v.verdict.avg if v.verdict else None,
            "approved": bool(v.approved), "auto_fixes": len(v.auto_fixes),
            "rules_ok": v.verdict.rules.passed if v.verdict else None, "threshold": v.verdict.threshold if v.verdict else None,
            "learners_ok": v.verdict.learners.passed if v.verdict else None,
            "uncovered": len(v.verdict.coverage["uncovered"]) if v.verdict and v.verdict.coverage else None,
            "req": ((v.checks.required_violations if v.checks else 0)
                    + sum(1 for r in v.schedule_checks if r.status == "fail")) if v.verdict else None}


def _project_view(p: dict) -> dict:
    rules = rules_of(p)
    data = dict(p["data"])
    data.pop("rules", None)
    docs = [{k: d[k] for k in ("id", "filename", "kind", "source_format", "warnings", "created_at")}
            | {"chars": len(d["text"]), "preview": d["text"][:300],
               # c2b 합본으로 보이면 나눌 서류 수(공고문·심사기준으로 올린 원본만)
               "split_hint": (n if d["kind"] in ("announcement", "criteria") and d["source_format"] != "split"
                              and (n := len(find_parts(d["text"]))) >= 2 else 0)}
            for d in deps.store.docs(p["id"])]
    versions = [_version_brief(v) for v in deps.store.versions(p["id"])]
    blockers = [r.id for r in gate_blockers(rules)]
    job = deps.store.active_job(p["id"])
    needed = sorted({n for f in (data.get("forms") or {}).values() for n in f.get("needed", [])})
    na = next_action({**p, "docs_count": len(docs), "rules_count": len(rules)}, versions, len(blockers), job, len(needed))
    return {
        "next_action": na,
        **{k: p[k] for k in ("id", "mode", "title", "preset_id", "domain_id", "status", "created_at", "updated_at")},
        "preset_name": load_preset(p["preset_id"]).name,
        "data": data, "rules": [r.model_dump(mode="json") for r in rules],
        "rule_groups": {k: [r.id for r in v] for k, v in groups(rules).items()},
        "blockers": blockers,
        "docs": docs, "versions": versions,
        "job": job, "jobs": deps.store.recent_jobs(p["id"], 5),
        "gates": deps.store.gates(p["id"]), "spent_usd": round(deps.ledger.spent(p["id"]), 4),
    }


# ── 과정 ──
class NewProject(BaseModel):
    mode: Literal["live", "demo"] = "live"
    title: str = Field(min_length=1, max_length=120)
    preset_id: str = "kdt_regular"
    domain_id: str = "game_dev"


@router.get("/projects")
def list_projects(mode: Literal["live", "demo"] = "live") -> list[dict]:
    out = []
    for p in deps.store.projects(mode):
        vs = deps.store.versions(p["id"])
        last = vs[-1] if vs else None
        job = deps.store.active_job(p["id"])
        vb = [_version_brief(v) for v in vs]
        na = next_action({**p, "docs_count": len(deps.store.docs(p["id"])), "rules_count": len(rules_of(p))}, vb,
                         len(gate_blockers(rules_of(p))), job)
        out.append({**{k: p[k] for k in ("id", "title", "preset_id", "status", "updated_at")}, "next_action": na,
                    "preset_name": load_preset(p["preset_id"]).name, "versions": len(vs),
                    "last_verdict": None if not last or not last.verdict else last.verdict.passed,
                    "blockers": len(gate_blockers(rules_of(p))), "job": deps.store.active_job(p["id"]),
                    "approved_version": p["data"].get("approved_version")})
    return out


@router.post("/projects", status_code=201, dependencies=WORK)
def create_project(body: NewProject) -> dict:
    if body.preset_id not in list_presets():
        raise HTTPException(422, f"없는 사업 프리셋: {body.preset_id}")
    # 만들 때 쓴 템플릿 판을 남겨 둔다(템플릿 화면 '사용 중인 과정'에서 추적)
    p = deps.store.create_project(mode=body.mode, title=body.title.strip(), preset_id=body.preset_id,
                                  domain_id=body.domain_id, data={"preset_rev": deps.templates.latest_rev(body.preset_id)})
    return _project_view(p)


@router.get("/projects/{pid}")
def get_project(pid: str) -> dict:
    return _project_view(_need(pid))


@router.delete("/projects/{pid}", status_code=204, dependencies=WORK)
def delete_project(pid: str) -> Response:
    _need(pid)
    if deps.store.active_job(pid):
        raise HTTPException(409, "진행 중인 작업이 끝난 뒤 삭제할 수 있어요.")
    deps.store.delete_project(pid)
    folder = config.WORKSPACE / pid
    if folder.is_dir() and folder.parent == config.WORKSPACE:   # 과정 폴더만, 경로는 DB의 id로만 만든다
        shutil.rmtree(folder)
    return Response(status_code=204)


# ── ① 서류 ──
@router.post("/projects/{pid}/docs", status_code=201, dependencies=WORK)
async def upload_doc(pid: str, file: Annotated[UploadFile, File()],
                     kind: Annotated[DocKind, Form()] = "announcement") -> dict:
    _need(pid)
    data = await file.read()
    try:
        ex = extract(file.filename or "upload", data)
    except ExtractError as e:
        raise HTTPException(422, str(e)) from e
    d = deps.store.add_doc(pid, filename=file.filename or "upload", kind=kind, source_format=ex.source_format,
                           text=ex.text, warnings=ex.warnings)
    original_path(pid, d["id"], d["filename"]).parent.mkdir(parents=True, exist_ok=True)
    original_path(pid, d["id"], d["filename"]).write_bytes(data)   # c10a 서식 채우기에 원본이 필요
    return {k: d[k] for k in ("id", "filename", "kind", "source_format", "warnings")} | {"chars": len(d["text"])}


class PastedDoc(BaseModel):
    filename: str = Field(default="붙여 넣은 공고", max_length=120)
    kind: DocKind = "announcement"
    text: str = Field(min_length=1, max_length=2_000_000)


@router.post("/projects/{pid}/docs/text", status_code=201, dependencies=WORK)
def paste_doc(pid: str, body: PastedDoc) -> dict:
    _need(pid)
    d = deps.store.add_doc(pid, filename=body.filename, kind=body.kind, source_format="pasted", text=body.text,
                           warnings=[])
    return {"id": d["id"], "chars": len(d["text"])}


class DocPatch(BaseModel):
    kind: DocKind


class SplitPart(BaseModel):
    name: str = Field(max_length=60)
    kind: DocKind
    start_line: int = Field(ge=0)


class SplitBody(BaseModel):
    parts: list[SplitPart] = Field(min_length=2, max_length=60)


@router.get("/projects/{pid}/docs/{did}/split")
def split_preview(pid: str, did: str) -> dict:
    get_doc(pid, did)
    return {"parts": deps.workflow.split_preview(pid, did)}


@router.post("/projects/{pid}/docs/{did}/split", status_code=201, dependencies=WORK)
def split_doc(pid: str, did: str, body: SplitBody) -> dict:
    get_doc(pid, did)
    try:
        return {"docs": deps.workflow.split_doc(pid, did, [p.model_dump() for p in body.parts])}
    except FlowError as e:
        raise HTTPException(409, str(e)) from e


@router.get("/projects/{pid}/docs/{did}")
def get_doc(pid: str, did: str) -> dict:
    d = deps.store.doc(did)
    if d is None or d["project_id"] != pid:
        raise HTTPException(404, "없는 서류")
    return d


@router.patch("/projects/{pid}/docs/{did}", dependencies=WORK)
def patch_doc(pid: str, did: str, body: DocPatch) -> dict:
    get_doc(pid, did)
    deps.store.update_doc(did, kind=body.kind)
    return {"ok": True}


@router.delete("/projects/{pid}/docs/{did}", status_code=204, dependencies=WORK)
def delete_doc(pid: str, did: str) -> Response:
    d = get_doc(pid, did)
    deps.store.delete_doc(did)
    original_path(pid, did, d["filename"]).unlink(missing_ok=True)
    return Response(status_code=204)


# ── ② 규정 ──
@router.post("/projects/{pid}/rules/extract", status_code=202, dependencies=WORK)
def extract_rules(pid: str) -> dict:
    _need(pid)
    return _wrap(deps.workflow.start_rule_extraction, pid)


@router.post("/projects/{pid}/rules/preset-only", dependencies=WORK)
def preset_only(pid: str) -> dict:
    _need(pid)
    return _project_view(_wrap(deps.workflow.use_preset_only, pid))


class Decision(BaseModel):
    decision: Literal["apply", "use_preset", "exclude"]
    note: str = Field(default="", max_length=500)


@router.post("/projects/{pid}/rules/{rid}/decision")
def decide(pid: str, rid: str, body: Decision, by: RulesGate) -> dict:
    _need(pid)
    return _wrap(deps.workflow.decide_rule, pid, rid, body.decision, by, body.note).model_dump(mode="json")


@router.post("/projects/{pid}/rules/confirm")
def confirm(pid: str, by: RulesGate) -> dict:
    _need(pid)
    return _project_view(_wrap(deps.workflow.confirm_rules, pid, by))


@router.post("/projects/{pid}/rules/reopen")
def reopen(pid: str, by: RulesGate) -> dict:
    p = _need(pid)
    if p["status"] == "approved":
        raise HTTPException(409, "승인을 먼저 취소해 주세요.")
    return _project_view(_wrap(deps.workflow.reopen_rules, pid, by))


# ── ③ 조건 ──
@router.get("/projects/{pid}/conditions/defaults")
def condition_defaults(pid: str) -> dict:
    p = _need(pid)
    d = p["data"]
    prefill = (d.get("prefill") or {}).get("fields", {})
    cond = d.get("conditions") or prefill_apply(demo_conditions().model_dump() if p["mode"] == "demo" else {}, prefill) or None
    return {"conditions": cond, "roster": [x.model_dump() for x in (roster_of(p, active_only=False) if d.get("roster") else base_roster(p["domain_id"]))],
            "runs": d.get("runs", DEFAULT_RUNS), "threshold": d.get("threshold", DEFAULT_THRESHOLD),
            "tracks": list((load_domain(p["domain_id"]) or {}).get("tracks", {}).keys()),
            "prefill": prefill, "prefill_at": (d.get("prefill") or {}).get("at"),
            "prefill_error": (d.get("prefill") or {}).get("error")}


@router.post("/projects/{pid}/prefill", status_code=202, dependencies=WORK)
def prefill_again(pid: str) -> dict:
    _need(pid)
    return _wrap(deps.workflow.start_prefill, pid)


class ConditionsBody(BaseModel):
    conditions: Conditions
    roster: list[PersonaSpec]
    runs: int = Field(default=DEFAULT_RUNS, ge=1, le=5)
    threshold: float = Field(default=DEFAULT_THRESHOLD, ge=1, le=5)


class SuggestBody(BaseModel):
    conditions: Conditions
    roster: list[PersonaSpec]


@router.post("/projects/{pid}/personas/eligibility", dependencies=WORK)
def eligibility(pid: str, body: SuggestBody) -> list[dict]:
    _need(pid)
    try:
        return deps.workflow.eligibility(pid, body.conditions, body.roster)
    except FlowError as e:
        raise HTTPException(409, str(e)) from e
    except LLMError as e:
        raise HTTPException(502, str(e)) from e
    except BudgetExceeded as e:
        raise HTTPException(402, str(e)) from e


@router.post("/projects/{pid}/personas/suggest", dependencies=WORK)
def suggest(pid: str, body: SuggestBody) -> list[dict]:
    _need(pid)
    try:
        return deps.workflow.suggest(pid, body.conditions, body.roster)
    except LLMError as e:
        raise HTTPException(502, str(e)) from e
    except BudgetExceeded as e:
        raise HTTPException(402, str(e)) from e


@router.put("/projects/{pid}/conditions", dependencies=WORK)
def put_conditions(pid: str, body: ConditionsBody) -> dict:
    _need(pid)
    p = _wrap(deps.workflow.set_conditions, pid, body.conditions, body.roster, body.runs, body.threshold)
    return {"preflight": p["data"]["preflight"], "estimate": deps.workflow.estimate(p, deps.ledger),
            "status": p["status"]}


@router.get("/projects/{pid}/estimate")
def estimate(pid: str) -> dict:
    return deps.workflow.estimate(_need(pid), deps.ledger)


# ── ④ 생성·검증 / ⑤ 수정 / ⑥ 승인 ──
@router.post("/projects/{pid}/generate", status_code=202, dependencies=WORK)
def generate(pid: str) -> dict:
    _need(pid)
    return _wrap(deps.workflow.start_generation, pid)


@router.post("/projects/{pid}/versions/import", status_code=202)
async def import_schedule(pid: str, file: Annotated[UploadFile, File()],
                          by: Work) -> dict:
    p = _need(pid)
    data = await file.read()
    try:
        cur = parse_schedule(file.filename or "upload", data, p["data"].get("conditions") or {})
    except ImportError_ as e:
        raise HTTPException(422, str(e)) from e
    return _wrap(deps.workflow.start_import, pid, cur, file.filename or "upload", by)


@router.get("/projects/{pid}/versions/{no}")
def get_version(pid: str, no: int) -> dict:
    _need(pid)
    v = deps.store.version(pid, no)
    if v is None:
        raise HTTPException(404, f"없는 버전: v{no}")
    return v.model_dump(mode="json")


class ReviseBody(BaseModel):
    accepted: list[str] = Field(default_factory=list)
    free_text: str = Field(default="", max_length=4000)
    locks: list[str] = Field(default_factory=list)     # c8b 잠글 교과 이름


@router.post("/projects/{pid}/versions/{no}/revise", status_code=202)
def revise(pid: str, no: int, body: ReviseBody, by: Work) -> dict:
    _need(pid)
    return _wrap(deps.workflow.start_revision, pid, no, body.accepted, body.free_text, by, body.locks)


@router.post("/projects/{pid}/versions/{no}/second-attempt", status_code=202)
def second_attempt(pid: str, no: int, x_operator: Annotated[str | None, Header()] = None) -> dict:
    """1회차 실패 진단에 따라 2회차 실행 (표적 수정 · 학생 평가 다시 · 조건 변경 후 새로 생성)."""
    _need(pid)
    return _wrap(deps.workflow.start_second_attempt, pid, no, _by(x_operator))


class ApproveBody(BaseModel):
    note: str = Field(default="", max_length=1000)


@router.post("/projects/{pid}/versions/{no}/approve")
def approve(pid: str, no: int, body: ApproveBody, by: ApproveGate) -> dict:
    _need(pid)
    v = _wrap(deps.workflow.approve, pid, no, by, body.note)
    timetable_snapshot(pid, no)                  # 승인한 순간의 일차별 편성표를 얼린다
    return v.model_dump(mode="json")


@router.post("/projects/{pid}/unapprove")
def unapprove(pid: str, by: ApproveGate) -> dict:
    _need(pid)
    return _project_view(_wrap(deps.workflow.unapprove, pid, by))


@router.get("/projects/{pid}/versions/{no}/export.{fmt}")
def export(pid: str, no: int, fmt: Literal["csv", "xlsx"]) -> Response:
    p = _need(pid)
    v = deps.store.version(pid, no)
    if v is None:
        raise HTTPException(404, f"없는 버전: v{no}")
    name = quote(f"{p['title']}_v{no}.{fmt}")
    if fmt == "csv":
        return Response(to_csv(v), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{name}"})
    return Response(to_xlsx(v, p["title"], timetables_for(p, v)),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{name}"})


@router.post("/projects/{pid}/versions/{no}/documents", status_code=202, dependencies=WORK)
def make_documents(pid: str, no: int) -> dict:
    _need(pid)
    return _wrap(deps.workflow.start_documents, pid, no)


@router.get("/projects/{pid}/versions/{no}/documents")
def get_documents(pid: str, no: int) -> dict:
    d = _need(pid)["data"].get("drafts", {}).get(str(no))
    if d is None:
        raise HTTPException(404, "아직 서류 초안이 없어요")
    return d


@router.get("/projects/{pid}/versions/{no}/documents.docx")
def documents_docx(pid: str, no: int) -> Response:
    p = _need(pid)
    d = p["data"].get("drafts", {}).get(str(no))
    v = deps.store.version(pid, no)
    if d is None or v is None:
        raise HTTPException(404, "아직 서류 초안이 없어요")
    name = quote(f"{p['title']}_v{no}_운영계획서_초안.docx")
    return Response(to_docx(v, p["title"], d, v.approved.by if v.approved else None),
                    media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{name}"})


class MaterialBody(BaseModel):
    subject_id: str
    cross_check: bool = False      # c9b 기본 꺼짐 (Q1 결정)


@router.post("/projects/{pid}/versions/{no}/materials", status_code=202, dependencies=WORK)
def make_material(pid: str, no: int, body: MaterialBody) -> dict:
    _need(pid)
    return _wrap(deps.workflow.start_material, pid, no, body.subject_id, body.cross_check)


@router.post("/projects/{pid}/versions/{no}/debates/{debate_id}", status_code=202, dependencies=WORK)
def open_debate(pid: str, no: int, debate_id: str) -> dict:
    _need(pid)
    return _wrap(deps.workflow.start_debate, pid, no, debate_id)


@router.post("/projects/{pid}/versions/{no}/detail", status_code=202, dependencies=WORK)
def make_detail(pid: str, no: int) -> dict:
    _need(pid)
    return _wrap(deps.workflow.start_detail, pid, no)


class DeviationBody(BaseModel):
    choice: Literal["fit_detail", "update_schedule"]


@router.post("/projects/{pid}/versions/{no}/detail/resolve")
def resolve_deviation(pid: str, no: int, body: DeviationBody, by: Work) -> dict:
    _need(pid)
    return _wrap(deps.workflow.resolve_deviation, pid, no, body.choice, by)


@router.get("/projects/{pid}/versions/{no}/documents.pptx")
def documents_pptx(pid: str, no: int) -> Response:
    p = _need(pid)
    d = p["data"].get("drafts", {}).get(str(no))
    v = deps.store.version(pid, no)
    if d is None or v is None:
        raise HTTPException(404, "아직 서류 초안이 없어요 (발표 자료는 초안 블록으로 만들어요)")
    name = quote(f"{p['title']}_v{no}_발표자료_초안.pptx")
    return Response(to_pptx(v, p["title"], d),
                    media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{name}"})


@router.post("/projects/{pid}/versions/{no}/forms/{did}", status_code=202, dependencies=WORK)
def fill_form(pid: str, no: int, did: str) -> dict:
    _need(pid)
    return _wrap(deps.workflow.start_form_fill, pid, no, did)


class FormValues(BaseModel):
    values: dict[str, str] = Field(max_length=200)


@router.get("/projects/{pid}/versions/{no}/forms/{did}/preview")
def form_preview(pid: str, no: int, did: str) -> dict:
    _need(pid)
    try:
        return deps.workflow.form_preview(pid, no, did)
    except KeyError as e:
        raise HTTPException(404, str(e).strip("'")) from e


@router.put("/projects/{pid}/versions/{no}/forms/{did}/preview", dependencies=WORK)
def form_update(pid: str, no: int, did: str, body: FormValues) -> dict:
    _need(pid)
    if deps.store.active_job(pid):
        raise HTTPException(409, "AI 작업이 끝난 뒤 고쳐 주세요.")
    try:
        return deps.workflow.form_update(pid, no, did, body.values)
    except KeyError as e:
        raise HTTPException(404, str(e).strip("'")) from e


@router.get("/projects/{pid}/versions/{no}/forms/{did}/file")
def form_file(pid: str, no: int, did: str) -> Response:
    p = _need(pid)
    info = p["data"].get("forms", {}).get(f"{no}:{did}")
    if not info or not Path(info["path"]).exists():
        raise HTTPException(404, "채운 서식이 없어요")
    ext = Path(info["path"]).suffix
    name = quote(f"{Path(info['source']).stem}_v{no}_채움{ext}")
    mt = ("application/vnd.openxmlformats-officedocument.wordprocessingml.document" if ext == ".docx"
          else "application/hwp+zip")
    return Response(Path(info["path"]).read_bytes(), media_type=mt,
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{name}"})


class SimBody(BaseModel):
    subjects: int = Field(default=2, ge=1, le=4)
    cross_check: bool = False


@router.post("/projects/{pid}/versions/{no}/simulate", status_code=202, dependencies=WORK)
def simulate(pid: str, no: int, body: SimBody) -> dict:
    _need(pid)
    return _wrap(deps.workflow.start_simulation, pid, no, body.subjects, body.cross_check)


@router.get("/projects/{pid}/versions/{no}/learning-runs")
def learning_runs(pid: str, no: int) -> list[dict]:
    _need(pid)
    return deps.store.learning_runs(pid, no)


# ── 작업 · 자료실 ──
@router.get("/jobs/{jid}")
def get_job(jid: str) -> dict:
    j = deps.store.job(jid)
    if j is None:
        raise HTTPException(404, "없는 작업")
    p = deps.store.project(j["project_id"])
    # 작업 타임라인 '보통 n분' — 같은 종류 작업의 지난 소요 시간 중간값(계산)
    return j | {"typical_s": deps.store.typical_seconds(j["kind"], p["mode"]) if p else None}


@router.post("/jobs/{jid}/cancel", status_code=202, dependencies=WORK)
def cancel_job(jid: str) -> dict:
    j = deps.store.job(jid)
    if j is None:
        raise HTTPException(404, "없는 작업")
    if j["status"] not in ("queued", "running"):
        raise HTTPException(409, "이미 끝난 작업이에요.")
    deps.store.request_cancel(jid)
    return {"ok": True, "note": "지금 하던 AI 호출이 끝나면 멈춰요. 그때까지 결과는 남아요."}


@router.get("/library")
def library(mode: Literal["live", "demo"] = "live") -> list[dict]:
    return [{"project_id": p["id"], "project_title": p["title"], **_version_brief(v)}
            for p, v in deps.store.all_versions(mode)]
