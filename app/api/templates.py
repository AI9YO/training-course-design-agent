"""템플릿(사업 프리셋) 관리 API — 목록·상세·저장(새 판)·변경 기록·판 비교·근거 추적·사용 중인 과정."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field, ValidationError

from app import config, deps
from app.api.auth import RULES
from app.core.models import LABELS, RulePreset
from app.core.rules.catalog import builtin_ids, builtin_sha, list_presets, load_builtin, load_preset
from app.core.rules.engine import METRICS
from app.core.rules.template_ops import ID_RE, RESERVED_IDS, check_template, diff_templates, summarize, trace
from app.store.templates import RevisionConflict

router = APIRouter(prefix="/api/templates")
REGULATIONS = config.DATA / "regulations"

METRIC_LABELS = {
    "total_hours": "총 훈련시간(시간)", "project_ratio": "프로젝트 비율(0~1)", "practice_ratio": "실습 비율(0~1)",
    "remote_realtime_ratio": "실시간 원격 비율(0~1)", "nonrealtime_hours": "비실시간 원격 시간",
    "industry_instructor_ratio": "현직자 교사 비율(0~1)", "days_per_week": "주당 훈련일", "daily_hours": "1일 훈련시간",
    "class_size": "모집 정원", "job_code": "직종 코드", "start_date": "개강일", "end_date": "종강일",
    "duration_months": "훈련 기간(개월)",
}


def _rev_of(tid: str) -> int:
    return deps.templates.latest_rev(tid)


def _archived(tid: str) -> bool:
    row = deps.templates.latest(tid)
    return bool(row and row["archived"])


def _load(tid: str) -> RulePreset:
    try:
        return load_preset(tid)
    except KeyError as e:
        raise HTTPException(404, str(e)) from e


def _body_at(tid: str, rev: int) -> RulePreset:
    if rev == 0:
        if tid not in builtin_ids():
            raise HTTPException(404, f"{tid}에는 기본 제공판(rev 0)이 없어요.")
        return load_builtin(tid)
    row = deps.templates.get(tid, rev)
    if not row:
        raise HTTPException(404, f"{tid} rev {rev}가 없어요.")
    return RulePreset.model_validate_json(row["body"])


def _usage(tid: str) -> list[dict]:
    out = []
    for mode in ("live", "demo"):
        for p in deps.store.projects(mode):
            if p["preset_id"] == tid:
                out.append({"id": p["id"], "title": p["title"], "mode": mode, "status": p["status"],
                            "rev": p["data"].get("preset_rev"), "updated_at": p["updated_at"]})
    return out


def _brief(t: RulePreset) -> dict:
    tid = t.id
    row = deps.templates.latest(tid)
    chk = check_template(t)
    return {"id": tid, "name": t.name, "description": t.description, "as_of": t.as_of, "verified": t.verified,
            "rules": len(t.rules), "rules_verified": sum(r.verified for r in t.rules), "sources": len(t.sources),
            "sources_primary": sum(s.grade == "1차" for s in t.sources),
            "linked": sum(any(e.source_id for e in r.evidence) for r in t.rules),
            "rev": row["rev"] if row else 0, "builtin": tid in builtin_ids(),
            # 화면에서 저장한 뒤 저장소 기본판 파일이 바뀌었는지(git pull 등). 바뀌었으면 저장판이 새 파일 내용을 가린다
            "file_changed": bool(row and row["rev"] and tid in builtin_ids() and row.get("file_sha")
                                 and row["file_sha"] != builtin_sha(tid)),
            "archived": bool(row and row["archived"]), "updated_at": row["created_at"] if row else None,
            "updated_by": row["author"] if row else "", "warnings": len(chk["warnings"]), "usage": len(_usage(tid))}


@router.get("")
def list_templates(include_archived: bool = True) -> list[dict]:
    out = [_brief(_load(t)) for t in list_presets()]
    return [x for x in out if include_archived or not x["archived"]]


@router.get("/meta")
def meta() -> dict:
    return {"metrics": [{"id": m, "label": METRIC_LABELS.get(m, m)} for m in METRICS],
            "grades": ["required", "conditional", "recommended", "human_check"],
            "methods": ["compute", "judge", "statement", "human_check"],
            "ops": [">=", "<=", ">", "<", "==", "between", "in"],
            "scopes": ["course", "institution", "submission"],
            "source_kinds": ["법령", "고시", "공고", "지침", "안내", "보도", "기타"],
            "files": sorted(p.name for p in REGULATIONS.glob("*") if p.is_file() and not p.name.startswith(".")) if REGULATIONS.exists() else [],
            "labels": {k: LABELS[k] for k in ("required", "conditional", "recommended", "human_check", "compute",
                                              "judge", "statement") if k in LABELS}}


@router.get("/{tid}")
def get_template(tid: str) -> dict:
    t = _load(tid)
    hist = deps.templates.history(tid)
    if tid in builtin_ids():
        hist.append({"template_id": tid, "rev": 0, "author": "기본 제공", "note": t_note(tid), "summary": "",
                     "archived": 0, "created_at": None})
    return {"template": t, "brief": _brief(t), "check": check_template(t), "trace": trace(t),
            "history": hist, "usage": _usage(tid)}


def t_note(tid: str) -> str:
    return f"저장소 파일 app/core/rules/presets/{tid}.json"


@router.get("/{tid}/revisions/{rev}")
def get_revision(tid: str, rev: int) -> RulePreset:
    return _body_at(tid, rev)


@router.get("/{tid}/diff")
def diff(tid: str, a: int, b: int) -> dict:
    before = None if a < 0 else _body_at(tid, a)
    d = diff_templates(before, _body_at(tid, b))
    return {**d, "summary": summarize(d)}


class SaveBody(BaseModel):
    template: dict[str, Any]
    base_rev: int
    note: str = Field(min_length=2, max_length=500)
    author: str = Field(default="", max_length=60)


def _parse(raw: dict[str, Any], tid: str) -> RulePreset:
    try:
        t = RulePreset.model_validate(raw)
    except ValidationError as e:
        raise HTTPException(422, {"errors": [f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()]}) from e
    if t.id != tid:
        raise HTTPException(422, {"errors": ["템플릿 id는 바꿀 수 없어요. 복사해서 새 템플릿을 만들어 주세요."]})
    return t


def _save(tid: str, t: RulePreset, base_rev: int, note: str, author: str, *, archived: bool = False) -> dict:
    chk = check_template(t)
    if chk["errors"]:
        raise HTTPException(422, chk)
    prev = _load(tid) if tid in list_presets() else None
    d = diff_templates(prev, t)
    try:
        rev = deps.templates.save(tid, t.model_dump_json(), base_rev=base_rev, author=author.strip(),
                                  note=note.strip(), summary=summarize(d), archived=archived, file_sha=builtin_sha(tid))
    except RevisionConflict as e:
        raise HTTPException(409, str(e)) from e
    return {"id": tid, "rev": rev, "check": chk, "summary": summarize(d)}


@router.put("/{tid}", dependencies=RULES)
def save_template(tid: str, body: SaveBody) -> dict:
    _load(tid)
    return _save(tid, _parse(body.template, tid), body.base_rev, body.note, body.author, archived=_archived(tid))


class NewTemplate(BaseModel):
    id: str
    name: str = Field(min_length=1, max_length=80)
    copy_from: str | None = None
    note: str = Field(default="", max_length=500)
    author: str = Field(default="", max_length=60)


@router.post("", status_code=201, dependencies=RULES)
def create_template(body: NewTemplate) -> dict:
    if body.id in RESERVED_IDS:
        raise HTTPException(422, {"errors": [f"'{body.id}'는 예약된 이름이에요."]})
    if not ID_RE.match(body.id):
        raise HTTPException(422, {"errors": ["id는 영문 소문자로 시작하고 영문 소문자·숫자·_만 쓸 수 있어요(2~41자)."]})
    if body.id in list_presets():
        raise HTTPException(409, f"이미 있는 id예요: {body.id}")
    if body.copy_from:
        if body.copy_from not in list_presets():
            raise HTTPException(404, f"없는 템플릿: {body.copy_from}")
        src = _load(body.copy_from)
        pre = f"{src.id}-"
        rules = [r.model_copy(update={"id": f"{body.id}-{r.id[len(pre):]}" if r.id.startswith(pre) else r.id})
                 for r in src.rules]
        t = src.model_copy(update={"id": body.id, "name": body.name, "rules": rules, "verified": False})
        note = body.note or f"{src.name}(rev {_rev_of(src.id)})에서 복사"
    else:
        t = RulePreset(id=body.id, name=body.name, rules=[])
        note = body.note or "빈 템플릿으로 새로 만듦"
    return _save(body.id, t, 0, note, body.author)


class ArchiveBody(BaseModel):
    archived: bool
    note: str = Field(min_length=2, max_length=500)
    author: str = Field(default="", max_length=60)


@router.post("/{tid}/archive", dependencies=RULES)
def archive(tid: str, body: ArchiveBody) -> dict:
    """보관하면 새 과정 목록에서만 빠진다. 이미 쓰는 과정은 그대로 읽는다."""
    t = _load(tid)
    return _save(tid, t, _rev_of(tid), body.note, body.author, archived=body.archived)


@router.get("/{tid}/export")
def export(tid: str) -> Response:
    """저장소 파일 형식(presets/<id>.json) 그대로 내려받기 — 팀 저장소에 반영할 때 쓴다."""
    t = _load(tid)
    data = json.dumps(t.model_dump(mode="json", exclude_none=True), ensure_ascii=False, indent=1)
    return Response(data + "\n", media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{tid}.json"'})


@router.get("/files/{name}")
def source_file(name: str) -> FileResponse:
    """근거 문서 원문 파일(data/regulations/). 목록에 있는 이름만 연다."""
    files = {p.name: p for p in REGULATIONS.glob("*") if p.is_file() and not p.name.startswith(".")} if REGULATIONS.exists() else {}
    if name not in files:
        raise HTTPException(404, "원문 파일이 없어요.")
    p: Path = files[name]
    return FileResponse(p, filename=p.name)
