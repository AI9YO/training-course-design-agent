"""평가 API — 데모 서버에서만 켠다 (UCA_EVAL_API=1). 운영 서버에서는 모든 경로가 404.

POST /api/eval/judge: 이미 만든 버전 두 개(원본·변형)를 메타몰픽 judge에 여러 번 넣어 반복 안정성을 본다.
결과는 작업(job)으로 돌고, GET /api/jobs/{jid}의 result에 judge 결과·코드 검사·안정성 요약이 들어 있다.
평가 프롬프트와 결과는 생성 에이전트 도구·자료에 들어가지 않는다 (평가 지표를 생성기에 노출하지 않는다).
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app import config, deps
from app.api.auth import WORK
from app.eval import metamorphic as mm
from app.services.workflow import FlowError

router = APIRouter(prefix="/api/eval")


def _enabled() -> None:
    if not config.EVAL_API:
        raise HTTPException(404, "평가 API는 데모 서버에서만 켜져 있어요 (UCA_EVAL_API=1)")


class JudgeBody(BaseModel):
    project_id: str
    source_version: int
    followup_version: int
    followup_project_id: str | None = None      # 변형을 다른 과정에서 만들었으면
    scenario: str | None = None                 # scenarios.json id (기대 관계·입력 변화·코드 검사를 여기서)
    relations: list[str] = Field(default_factory=list)            # scenario 없이 쓸 때 relations.json id
    changed: dict[str, list] = Field(default_factory=dict)       # 바꾼 입력 {필드: [원본, 변형]} — 주면 scenario의 입력 변화 대신 씀
    reps: int = Field(default=5, ge=1, le=10)
    tier: Literal["default", "complex"] = "complex"              # complex = Opus


@router.get("/scenarios")
def scenarios() -> list[dict]:
    _enabled()
    sc, _rel, _s, _r = mm.load()
    out = []
    for s in sc["scenarios"]:
        changed, _fixed = mm.field_diff(mm.build_input(sc["base"], s["source"]), mm.build_input(sc["base"], s["followup"]))
        out.append({"id": s["id"], "name": s["name"], "group": s["group"], "relations": s["relations"],
                    "changed": changed, "code_checks": s["code_checks"]})
    return out


@router.post("/judge", status_code=202, dependencies=WORK)
def start_judge(body: JudgeBody) -> dict:
    _enabled()
    sc, rel, system, request = mm.load()
    s = next((x for x in sc["scenarios"] if x["id"] == body.scenario), None) if body.scenario else None
    if body.scenario and s is None:
        raise HTTPException(422, f"없는 시나리오: {body.scenario}")
    relations = s["relations"] if s else body.relations
    if not relations or any(r not in rel or r.startswith("_") for r in relations):
        raise HTTPException(422, f"scenario 또는 relations가 필요해요. 쓸 수 있는 관계: {[k for k in rel if not k.startswith('_')]}")
    fpid = body.followup_project_id or body.project_id
    src_v, fu_v = deps.store.version(body.project_id, body.source_version), deps.store.version(fpid, body.followup_version)
    if src_v is None or fu_v is None:
        raise HTTPException(404, "버전을 찾지 못했어요: "
                            + ", ".join(f"{p} v{n}" for p, n, v in ((body.project_id, body.source_version, src_v),
                                                                    (fpid, body.followup_version, fu_v)) if v is None))
    src_in = mm.build_input(sc["base"], s["source"]) if s else None
    fu_in = mm.build_input(sc["base"], s["followup"]) if s else None
    if body.changed:       # 직접 넣은 입력이 시나리오 정의와 다를 때: 바꾼 것만 알고, 고정 입력과 총시간 검사는 모른다
        changed = "\n".join(f"- {mm.FIELD_KO.get(k, k)}: {v[0]!r} → {v[-1]!r}" for k, v in body.changed.items())
        fixed, src_in, fu_in = "(제공 안 됨 — 위 항목 말고는 같은 입력)", None, None
    elif s:
        changed, fixed = mm.field_diff(src_in, fu_in)
    else:                  # relations만: 같은 입력으로 두 번 만든 쌍 (예: same_input)
        changed, fixed = "(변경 없음 — 같은 입력)", "(제공 안 됨 — 모든 입력이 같음)"
    checks = [c for c in (s["code_checks"] if s else []) if not (c == "total_hours_exact" and src_in is None)]
    src_cur, fu_cur = src_v.curriculum.model_dump(mode="json"), fu_v.curriculum.model_dump(mode="json")
    label = f"{s['id']} {s['name']}" if s else "직접 지정"
    user = mm.request_text(request, label, mm.relations_text(rel, relations), changed, fixed, src_cur, fu_cur)
    project = deps.store.project(body.project_id)

    def fn(progress, _jid):
        from app.llm import CallContext

        provider = deps.workflow.provider_for(project["mode"])
        runs = []
        for j in range(body.reps):
            progress(f"judge {j + 1}/{body.reps}")
            jm = mm.judge(provider, system, user, body.tier, CallContext(project=body.project_id, step="eval:judge"))
            runs.append({**mm.score_run(jm, checks, src_in, fu_in, src_cur, fu_cur), "judgement": jm.model_dump(mode="json")})
        return {"scenario": label, "relations": relations, "changed": changed,
                "source": f"{body.project_id} v{body.source_version}", "followup": f"{fpid} v{body.followup_version}",
                "pass_rule": f"judge 두 항목 모두 {mm.PASS_SCORE}점 이상 + 코드 검사 모두 통과",
                "note_criteria": "SD ≤ 0.5, 최대-최소 ≤ 1, 통과 판정 일치율 ≥ 90%",
                "stability": mm.stability(runs), "runs": runs}

    try:
        return deps.workflow.start_job(body.project_id, "eval_judge", fn)
    except FlowError as e:
        raise HTTPException(409, str(e)) from e


# ── 절대 평가: 교과목-학습 목표 일치도 ─────────────────────────

class AlignmentBody(BaseModel):
    project_id: str
    version: int
    reps: int = Field(default=1, ge=1, le=5)                   # 2 이상이면 목표별 라벨 일치율도 낸다
    tier: Literal["default", "complex"] = "complex"


@router.post("/alignment", status_code=202, dependencies=WORK)
def start_alignment(body: AlignmentBody) -> dict:
    from app.eval import alignment as al

    _enabled()
    v = deps.store.version(body.project_id, body.version)
    if v is None:
        raise HTTPException(404, f"버전을 찾지 못했어요: {body.project_id} v{body.version}")
    cur = v.curriculum.model_dump(mode="json")
    if not al.goals_of(cur):
        raise HTTPException(422, "이 버전에는 학습 목표가 없어요")
    system, request = al.load()
    user = request.format(curriculum=al.render(cur))
    project = deps.store.project(body.project_id)

    def fn(progress, _jid):
        from app.llm import CallContext

        provider = deps.workflow.provider_for(project["mode"])
        runs = []
        for j in range(body.reps):
            progress(f"judge {j + 1}/{body.reps}")
            jm = mm.judge(provider, system, user, body.tier, CallContext(project=body.project_id, step="eval:alignment"),
                          schema=al.AlignmentJudgement)
            runs.append(al.match(cur, jm))
        return {"version": f"{body.project_id} v{body.version}", "labels": list(al.LABELS),
                "summary": [al.summary(r) for r in runs], "agreement": al.agreement(runs), "runs": runs}

    try:
        return deps.workflow.start_job(body.project_id, "eval_alignment", fn)
    except FlowError as e:
        raise HTTPException(409, str(e)) from e


# ── 절대 평가: 운영 규정 준수 ─────────────────────────────────

class Target(BaseModel):
    project_id: str
    version: int


class RegulationBody(BaseModel):
    project_id: str | None = None               # 생성 하나: project_id + version
    version: int | None = None
    targets: list[Target] = Field(default_factory=list, max_length=30)   # 여러 생성: 위반 없음 비율 등을 낸다
    course_type: Literal["KDT", "KDT 단기 심화", "기업 맞춤형 국기"]
    training_mode: Literal["집체", "원격", "혼합"] = "집체"
    academy_type: Literal["일반", "선도기업"] = "일반"
    high_performance: bool = False                             # 맞춤형 고성과 훈련 신청 (H-16)
    reps: int = Field(default=1, ge=1, le=5)                   # judge 반복 (여러 번이면 규정마다 다수결)
    tier: Literal["default", "complex"] = "complex"


@router.post("/regulation", status_code=202, dependencies=WORK)
def start_regulation(body: RegulationBody) -> dict:
    from app.eval import regulation as rg

    _enabled()
    targets = list(body.targets) or ([Target(project_id=body.project_id, version=body.version)]
                                     if body.project_id and body.version is not None else [])
    if not targets:
        raise HTTPException(422, "project_id와 version, 또는 targets([{project_id, version}, …])를 주세요")
    versions = [(t, deps.store.version(t.project_id, t.version)) for t in targets]
    if missing := [f"{t.project_id} v{t.version}" for t, v in versions if v is None]:
        raise HTTPException(404, f"버전을 찾지 못했어요: {', '.join(missing)}")
    rules, system, request = rg.load()
    use = rg.applicable(rules, body.course_type, body.training_mode, body.academy_type, body.high_performance)
    judged = rg.judge_rules(use)
    excluded = [r["id"] for r in rules["rules"] if r not in use]

    def prepare(t: Target, v) -> dict:
        cur = v.curriculum.model_dump(mode="json")
        project = deps.store.project(t.project_id) or {}
        conds = (project.get("data") or {}).get("conditions") or {}
        user = request.format(course_type=body.course_type, rules=rg.rules_text(judged),
                              curriculum=rg.render(cur, conds, body.training_mode))
        return {"target": t, "mode": project.get("mode", "live"), "facts": rg.facts(cur, conds), "user": user}

    prepared = [prepare(t, v) for t, v in versions]
    owner = targets[0].project_id

    def fn(progress, _jid):
        from app.llm import CallContext

        items = []
        for n, p in enumerate(prepared, 1):
            t = p["target"]
            provider = deps.workflow.provider_for(p["mode"])
            runs = []
            for j in range(body.reps if judged else 0):
                progress(f"생성 {n}/{len(prepared)} · judge {j + 1}/{body.reps}")
                jm = mm.judge(provider, system, p["user"], body.tier, CallContext(project=t.project_id, step="eval:regulation"),
                              schema=rg.RegulationJudgement)
                runs.append(rg.match(judged, jm))
            rows = rg.evaluate(use, p["facts"], rg.majority(runs), body.course_type, body.training_mode)
            items.append({"version": f"{t.project_id} v{t.version}", "summary": rg.generation_summary(rows),
                          "facts": p["facts"], "rules": rows, "agreement": rg.agreement(runs), "runs": runs})
        return {"course_type": body.course_type, "training_mode": body.training_mode, "academy_type": body.academy_type,
                "metrics": rg.metrics(items), "not_applicable": excluded, "results": items}

    try:
        return deps.workflow.start_job(owner, "eval_regulation", fn)
    except FlowError as e:
        raise HTTPException(409, str(e)) from e


class ProcessBody(BaseModel):
    targets: list[Target] = Field(min_length=1, max_length=100)


@router.post("/process", dependencies=WORK)
def process_metrics(body: ProcessBody) -> dict:
    """과정 지표 (모델 선정용) — 저장된 도구 호출 기록과 비용 기록에서 바로 계산한다 (LLM 호출 없음, 작업 없이 즉시 응답).
    by_model: 생성 에이전트가 쓴 모델별 요약. results: 생성마다 지표."""
    from app.eval import process as pr

    _enabled()
    rows, missing = [], []
    for t in body.targets:
        v = deps.store.version(t.project_id, t.version)
        if v is None:
            missing.append(f"{t.project_id} v{t.version}")
            continue
        job = deps.store.job_for_version(t.project_id, t.version)
        calls = [c for c in deps.ledger.calls(t.project_id) if job and c["run_id"] == job["id"]]
        rows.append({"project_id": t.project_id, "version": t.version, "job_id": job["id"] if job else None,
                     **pr.version_metrics(v, calls)})
    if missing:
        raise HTTPException(404, f"버전을 찾지 못했어요: {', '.join(missing)}")
    return {"by_model": pr.summarize(rows), "results": rows}
