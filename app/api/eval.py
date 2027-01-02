"""평가 API — 데모 서버에서만 켠다 (UCA_EVAL_API=1). 운영 서버에서는 모든 경로가 404.

POST /api/eval/judge: 이미 만든 버전 두 개(원본·변형)를 메타몰픽 judge에 여러 번 넣어 반복 안정성을 본다.
결과는 작업(job)으로 돌고, GET /api/jobs/{jid}의 result에 judge 결과·코드 검사·안정성 요약이 들어 있다.
POST /api/eval/model_selection: 생성 모델 비교 — 내용 judge(GPT)·과정 지표·메타몰픽 통과율을 모델별 수치로 (GET /api/jobs/{jid}).
평가 프롬프트와 결과는 생성 에이전트 도구·자료에 들어가지 않는다 (평가 지표를 생성기에 노출하지 않는다).
"""

from __future__ import annotations

import os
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


class MetaPair(BaseModel):
    project_id: str
    source_version: int
    followup_version: int
    followup_project_id: str | None = None      # 변형을 다른 과정에서 만들었으면
    scenario: str | None = None                 # scenarios.json id (기대 관계·입력 변화·코드 검사를 여기서)
    relations: list[str] = Field(default_factory=list)            # scenario 없이 쓸 때 relations.json id
    changed: dict[str, list] = Field(default_factory=dict)       # 바꾼 입력 {필드: [원본, 변형]} — 주면 scenario의 입력 변화 대신 씀


class JudgeBody(MetaPair):
    reps: int = Field(default=5, ge=1, le=10)
    tier: Literal["default", "complex"] = "complex"              # complex = Opus


def _metamorphic_setup(body: MetaPair) -> dict:
    """원본·변형 쌍 → judge 입력과 채점 재료. 잘못된 입력은 HTTPException."""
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
    return {"label": label, "relations": relations, "changed": changed, "checks": checks, "system": system,
            "user": mm.request_text(request, label, mm.relations_text(rel, relations), changed, fixed, src_cur, fu_cur),
            "src_in": src_in, "fu_in": fu_in, "src_cur": src_cur, "fu_cur": fu_cur,
            "source": f"{body.project_id} v{body.source_version}", "followup": f"{fpid} v{body.followup_version}",
            "followup_target": (fpid, body.followup_version), "mode": (deps.store.project(body.project_id) or {}).get("mode", "live")}


def _metamorphic_runs(m: dict, reps: int, tier: str, progress, prefix: str = "", usage: list | None = None) -> list[dict]:
    """메타몰픽 judge 반복. tier="gpt"면 OpenAI judge(키는 OPENAI_API_KEY 환경 변수), 아니면 Claude."""
    from app.eval import openai_judge as oj
    from app.llm import CallContext

    provider = deps.workflow.provider_for(m["mode"]) if tier != "gpt" else None
    pid = m["source"].rsplit(" v", 1)[0]
    runs = []
    for j in range(reps):
        progress(f"{prefix}judge {j + 1}/{reps}")
        if tier == "gpt":
            jm, u = oj.judge(m["system"], m["user"], mm.Judgement)
            if usage is not None:
                usage.append(u)
        else:
            jm = mm.judge(provider, m["system"], m["user"], tier, CallContext(project=pid, step="eval:judge"))
        runs.append({**mm.score_run(jm, m["checks"], m["src_in"], m["fu_in"], m["src_cur"], m["fu_cur"]),
                     "judgement": jm.model_dump(mode="json")})
    return runs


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
    m = _metamorphic_setup(body)

    def fn(progress, _jid):
        runs = _metamorphic_runs(m, body.reps, body.tier, progress)
        return {"scenario": m["label"], "relations": m["relations"], "changed": m["changed"],
                "source": m["source"], "followup": m["followup"],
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


class AttributionBody(BaseModel):
    project_id: str
    versions: list[int] = Field(min_length=1, max_length=30)
    rows: bool = False                          # true면 문장마다 어느 자료와 겹쳤는지도 준다 (길다)


@router.post("/attribution", dependencies=WORK)
def attribution(body: AttributionBody) -> dict:
    """출처 추적 — 편성표 문장이 채용 시장·NCS·설계 의도 중 어디서 왔는지 단어 겹침으로 대략 센다 (LLM 호출 없음, 즉시 응답)."""
    from app.eval import attribution as at

    _enabled()
    project = deps.store.project(body.project_id)
    if project is None:
        raise HTTPException(404, f"과정을 찾지 못했어요: {body.project_id}")
    fallback = ((project.get("data") or {}).get("conditions") or {}).get("design_intent") or ""
    versions = []
    for no in body.versions:
        v = deps.store.version(body.project_id, no)
        if v is None:
            raise HTTPException(404, f"버전을 찾지 못했어요: {body.project_id} v{no}")
        versions.append((no, v))
    # 통제 묶음: 요청한 버전들이 본 능력단위를 모두 합친 것 — NCS를 안 본 버전도 같은 잣대로 잰다
    control = list(dict.fromkeys(c for _no, v in versions for c in at.viewed_ncs_codes(v.agent_trace)))
    results = []
    for no, v in versions:
        intent = intent_of(v) or fallback          # 생성 기록의 설계 의도 (잘렸으면 지금 과정 조건의 것)
        r = at.version_attribution(v.curriculum.model_dump(mode="json"), v.agent_trace, intent, control)
        if not body.rows:
            r.pop("rows")
        results.append({"version": no, **r})
    return {"guide": at.GUIDE, "threshold": at.THRESHOLD, "results": results}


# ── 모델 선정: 내용 judge + 과정 지표 + 메타몰픽 통과율을 한 번에 ─────────

class Intents(BaseModel):
    source: str                                 # 원래 설계 의도
    followup: str                               # 바꾼 설계 의도


class ModelSelectionBody(BaseModel):
    # 짧은 형식: 한 과정 안의 버전들 — project_id + versions + intent_pairs(설계 의도는 생성 기록에서 읽음)
    project_id: str | None = None
    versions: list[int] = Field(default_factory=list, max_length=30)
    intent_pairs: list[tuple[int, int]] = Field(default_factory=list, max_length=20)   # [[원본, 변형], …]
    relation: Literal["intent_rephrase", "intent_refinement", "intent_replacement"] = "intent_replacement"
    intents: Intents | None = None              # 생성 기록에서 못 읽을 때(300자 넘어 잘림 등)만
    # 긴 형식: 여러 과정에 걸쳐 직접 지정
    targets: list[Target] = Field(default_factory=list, max_length=30)  # 내용 judge·과정 지표를 볼 생성들
    metamorphic: list[MetaPair] = Field(default_factory=list, max_length=20)   # 메타몰픽 통과율을 볼 원본·변형 쌍
    judge_reps: int = Field(default=1, ge=1, le=3)                       # 내용 judge 반복 (2 이상이면 직접 문제 해결은 다수결)
    metamorphic_reps: int = Field(default=1, ge=1, le=5)                 # 메타몰픽 judge 반복 (쌍 통과 = 과반 통과)
    # 내용·메타몰픽 judge. 기본 sonnet: 처음 보는 데이터 2탄에서 근거 부족을 가장 잘 구분 (57/60, RESULTS.md)
    judge: Literal["sonnet", "opus", "gpt"] = "sonnet"   # gpt는 OPENAI_API_KEY 필요


def intent_of(v) -> str | None:
    """생성 기록(get_brief 결과)에 남은 설계 의도. 없거나 기록 길이 제한(300자)으로 잘렸으면 None."""
    for st in v.agent_trace:
        if st.get("tool") == "get_brief" and isinstance(st.get("result"), dict):
            x = st["result"].get("design_intent")
            if not isinstance(x, str) or x == "(없음)" or x.endswith("…"):
                return None
            return x
    return None


def _expand(body: ModelSelectionBody) -> tuple[list[Target], list[MetaPair]]:
    """짧은 형식(project_id + versions + intent_pairs)을 targets·metamorphic으로 푼다."""
    targets, pairs = list(body.targets), list(body.metamorphic)
    if not (body.versions or body.intent_pairs):
        return targets, pairs
    if not body.project_id:
        raise HTTPException(422, "versions·intent_pairs를 쓰려면 project_id가 필요해요")
    pid = body.project_id
    nos = list(dict.fromkeys([*body.versions, *(n for pr in body.intent_pairs for n in pr)]))
    targets += [Target(project_id=pid, version=n) for n in nos]
    for src, fu in body.intent_pairs:
        if body.intents:
            a, b = body.intents.source, body.intents.followup
        else:
            sv, fv = deps.store.version(pid, src), deps.store.version(pid, fu)
            a, b = (intent_of(sv) if sv else None), (intent_of(fv) if fv else None)
            if a is None or b is None:
                raise HTTPException(422, f"v{src}·v{fu}의 설계 의도를 생성 기록에서 못 읽었어요 (없거나 300자가 넘어 잘림). "
                                         '"intents": {"source": "원래 의도", "followup": "바꾼 의도"}를 같이 보내 주세요')
            if a == b:
                raise HTTPException(422, f"v{src}와 v{fu}의 설계 의도가 같아요. 원본·변형 쌍이 맞는지 확인해 주세요")
        pairs.append(MetaPair(project_id=pid, source_version=src, followup_version=fu,
                              relations=[body.relation], changed={"design_intent": [a, b]}))
    return targets, pairs


def _process_row(pid: str, no: int, v) -> dict:
    from app.eval import process as pr

    job = deps.store.job_for_version(pid, no)
    calls = [c for c in deps.ledger.calls(pid) if job and c["run_id"] == job["id"]]
    return {"project_id": pid, "version": no, "job_id": job["id"] if job else None, **pr.version_metrics(v, calls)}


@router.post("/model_selection", status_code=202, dependencies=WORK)
def start_model_selection(body: ModelSelectionBody) -> dict:
    """생성 모델 비교용 평가 한 번에. 결과는 작업으로 돌고 GET /api/jobs/{jid}의 result에 모델별 수치가 들어 있다.
    content: judge (교과-프로젝트 연결률, 안 배운 기술, 직접 문제 해결 충족·미충족·근거 부족)
    process: 생성 기록에서 코드로 (완료율, 도구 오류, 루프 없는 회복, 비용) — LLM 없음
    metamorphic: 원본·변형 쌍의 judge 통과율 (설계 의도 반영 포함)
    judge: sonnet(기본) | opus | gpt(gpt-5.5)"""
    from app.eval import model_selection as ms
    from app.eval import openai_judge as oj
    from app.eval import process as pr

    _enabled()
    if body.judge == "gpt" and not os.environ.get("OPENAI_API_KEY"):
        raise HTTPException(503, "서버에 OPENAI_API_KEY 환경 변수가 없어요 (저장소 밖 파일에서 불러와 서버를 다시 켜 주세요)")
    targets, meta_pairs = _expand(body)
    if not targets:
        raise HTTPException(422, "project_id + versions, 또는 targets([{project_id, version}, …])를 주세요")
    versions = [(t, deps.store.version(t.project_id, t.version)) for t in targets]
    if missing := [f"{t.project_id} v{t.version}" for t, v in versions if v is None]:
        raise HTTPException(404, f"버전을 찾지 못했어요: {', '.join(missing)}")
    pairs = [_metamorphic_setup(p) for p in meta_pairs]
    _crit, system, request = ms.load()
    prepared = []
    for t, v in versions:
        cur = v.curriculum.model_dump(mode="json")
        conds = ((deps.store.project(t.project_id) or {}).get("data") or {}).get("conditions") or {}
        prepared.append({"target": t, "cur": cur, "process": _process_row(t.project_id, t.version, v),
                         "user": ms.request_text(request, cur, conds.get("target_job", "")),
                         "mode": (deps.store.project(t.project_id) or {}).get("mode", "live")})
    tier = {"sonnet": "default", "opus": "complex", "gpt": "gpt"}[body.judge]
    owners = [t.project_id for t, _v in versions] + [p.project_id for p in meta_pairs]
    owner = next((pid for pid in owners if deps.store.active_job(pid) is None), owners[0])

    def content_judge(p: dict):
        from app.llm import CallContext

        if body.judge == "gpt":
            return oj.judge(system, p["user"], ms.ModelSelectionJudgement)
        provider = deps.workflow.provider_for(p["mode"])
        jm = mm.judge(provider, system, p["user"], tier,
                      CallContext(project=p["target"].project_id, step="eval:model_selection"), schema=ms.ModelSelectionJudgement)
        return jm, None

    def fn(progress, _jid):
        content, usage = [], []
        for n, p in enumerate(prepared, 1):
            t, runs = p["target"], []
            for j in range(body.judge_reps):
                progress(f"내용 judge 생성 {n}/{len(prepared)} · {j + 1}/{body.judge_reps}")
                jm, u = content_judge(p)
                usage.append(u or {})
                runs.append({**ms.link_summary(p["cur"], jm), "self_directed": jm.self_directed.verdict,
                             "self_directed_evidence": jm.self_directed.evidence,
                             "self_directed_reason": jm.self_directed.reason})
            content.append({"version": f"{t.project_id} v{t.version}", "model": p["process"]["model"],
                            **ms.generation_result(runs), "runs": runs})
        meta = []
        for n, m in enumerate(pairs, 1):
            runs = _metamorphic_runs(m, body.metamorphic_reps, tier, progress,
                                     f"메타몰픽 쌍 {n}/{len(pairs)} · ", usage)
            fpid, fno = m["followup_target"]
            fv = deps.store.version(fpid, fno)
            meta.append({"scenario": m["label"], "source": m["source"], "followup": m["followup"],
                         "model": _process_row(fpid, fno, fv)["model"] if fv else None,
                         "stability": mm.stability(runs), "runs": runs})
        process = [p["process"] for p in prepared]
        from app.llm.base import MODELS

        name = oj.model_name() if body.judge == "gpt" else MODELS[tier]
        return {"judge": {"content": name, "metamorphic": name},
                "by_model": {"content": ms.summarize(content), "process": pr.summarize(process),
                             "metamorphic": mm.summarize(meta) if meta else {}},
                "content": content, "process": process, "metamorphic": meta,
                "judge_usage": {"calls": len(usage), "input_tokens": sum(u.get("input_tokens", 0) for u in usage),
                                "output_tokens": sum(u.get("output_tokens", 0) for u in usage)}}   # opus 비용은 비용 기록(llm_calls)에

    try:
        return deps.workflow.start_job(owner, "eval_model_selection", fn)
    except FlowError as e:
        raise HTTPException(409, str(e)) from e
