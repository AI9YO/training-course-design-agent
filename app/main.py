"""FastAPI 앱: API + 빌드 없는 ES 모듈 화면(web/)."""

from __future__ import annotations

import base64
import hmac
import json
import shutil
import subprocess
from datetime import datetime
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import config, deps, tour
from app.agents.agentic import tracing
from app.api.eval import router as eval_router
from app.api.projects import router as projects_router
from app.api.templates import router as templates_router
from app.api.timetable import router as timetable_router
from app.core.models import LABELS, Curriculum
from app.core.rules.adapters import curriculum_from_f3
from app.core.rules.catalog import list_presets, load_preset
from app.core.rules.merge import groups
from app.llm import LLMError
from app.llm.ledger import BudgetExceeded
from app.services.rule_check import RuleCheckResult, notice_to_check
from app.services.workflow import list_domains

app = FastAPI(title=config.BRAND_NAME)
print(f"LangSmith 기록: {tracing.status()}", flush=True)   # 서버 로그(journalctl)에서 켜졌는지 확인
MAX_REQUEST_BYTES = 25 * 1024 * 1024   # 업로드 20MB + 여유. 큰 요청은 본문을 읽기 전에 거절


@app.middleware("http")
async def basic_auth(request: Request, call_next):
    """UCA_BASIC_AUTH가 있으면 모든 요청에 기본 인증. 비교는 상수 시간."""
    if config.BASIC_AUTH:
        header = request.headers.get("authorization", "")
        ok = False
        if header.startswith("Basic "):
            try:
                ok = hmac.compare_digest(base64.b64decode(header[6:]).decode(), config.BASIC_AUTH)
            except (ValueError, UnicodeDecodeError):
                ok = False
        if not ok:
            return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="curriculum-agent", charset="UTF-8"'})
    try:
        size = int(request.headers.get("content-length") or 0)
    except ValueError:
        size = 0
    if size > MAX_REQUEST_BYTES:
        return JSONResponse({"detail": "요청이 너무 커요. 파일은 20MB 이하로 올려 주세요."}, status_code=413)
    response = await call_next(request)
    path = request.url.path
    if path.startswith(("/static/", "/player/")) or path in ("/", "/demo", "/intro"):
        # 업데이트 뒤 예전 화면 코드가 남지 않게: 캐시는 하되 매번 변경 여부를 확인(ETag)
        response.headers["Cache-Control"] = "no-cache"
    return response


app.include_router(projects_router)
app.include_router(timetable_router)
app.include_router(templates_router)
app.include_router(eval_router)
ledger = deps.ledger


Mode = Literal["live", "demo"]


def provider(mode: Mode):
    """live = Claude Code 헤드리스 실제 호출, demo = 시연용 고정 응답. 두 모드는 섞이지 않는다."""
    return deps.provider(mode)


def claude_status() -> dict:
    if shutil.which("claude") is None:
        return {"installed": False, "logged_in": False}
    try:
        r = subprocess.run(["claude", "auth", "status"], check=False, capture_output=True, text=True, timeout=15)
        info = json.loads(r.stdout or "{}")
        return {"installed": True, "logged_in": bool(info.get("loggedIn")), "auth": info.get("authMethod")}
    except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError):
        return {"installed": True, "logged_in": None}


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "claude": claude_status(),
            "brand": {"name": config.BRAND_NAME, "tagline": config.BRAND_TAGLINE},
            # 상단 바 '이번 달 비용'. 실제 호출(claude_cli)만, 환산 비용
            "month": ledger.month_spent(datetime.now().strftime("%Y-%m"), provider="claude_cli")}


@app.get("/api/labels")
def labels() -> dict[str, str]:
    return LABELS


@app.get("/api/presets")
def presets() -> list[dict]:
    # 보관한 템플릿은 새 과정 목록에서 뺀다(이미 쓰는 과정은 그대로 읽힌다)
    hidden = {t for t in list_presets() if (row := deps.templates.latest(t)) and row["archived"]}
    return [{"id": p.id, "name": p.name, "as_of": p.as_of, "verified": p.verified, "rules": len(p.rules)}
            for p in map(load_preset, list_presets()) if p.id not in hidden]


@app.get("/api/domains")
def domains() -> list[dict]:
    # 새 과정의 '과정 분야'(평가 명단·트랙·직무 기본값이 여기서 온다)
    return list_domains()


@app.get("/api/presets/{pid}")
def preset(pid: str):
    try:
        return load_preset(pid)
    except KeyError as e:
        raise HTTPException(404, str(e)) from e


@app.get("/api/tour")
def tour_stages() -> dict:
    """둘러보기 안내: 단계별 해설과 열 화면 (data/tour/stages.json)."""
    return tour.view()


@app.get("/api/samples/demo")
def demo_sample() -> dict:
    return {
        "notice_text": (config.SAMPLES / "notice_fictional.md").read_text(encoding="utf-8"),
        "curriculum_f3": json.loads((config.SAMPLES / "curriculum_regression.json").read_text(encoding="utf-8")),
    }


class CheckRequest(BaseModel):
    preset_id: str = "kdt_regular"
    notice_text: str
    curriculum: Curriculum | None = None
    curriculum_f3: dict[str, Any] | None = None       # 신예은 F3 형식도 받는다
    mode: Mode = "live"


class CheckResponse(RuleCheckResult):
    groups: dict[str, list[str]]


@app.post("/api/rules/check", response_model=CheckResponse)
def rules_check(req: CheckRequest):
    cur = req.curriculum or (curriculum_from_f3(req.curriculum_f3) if req.curriculum_f3 else None)
    if cur is None:
        raise HTTPException(422, "curriculum 또는 curriculum_f3가 필요합니다")
    try:
        if not req.notice_text.strip():
            raise HTTPException(422, "공고 내용이 비어 있어요. 본문을 붙여 넣거나 파일을 올려 주세요.")
        res = notice_to_check(provider(req.mode), req.notice_text, req.preset_id, cur, project=req.mode)
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    except BudgetExceeded as e:
        raise HTTPException(402, str(e)) from e
    except LLMError as e:
        raise HTTPException(502, str(e)) from e
    g = {k: [r.id for r in v] for k, v in groups(res.rules).items()}
    return CheckResponse(**res.model_dump(), groups=g)


@app.get("/api/ledger")
def ledger_calls(project: str | None = None) -> dict:
    calls = ledger.calls(project)
    return {"calls": calls, "total_cost_usd": round(sum(c["cost_usd"] for c in calls), 4),
            "note": "Claude Code 헤드리스 환산 비용 — 실제 청구액 아님"}


WEB = config.ROOT / "web"
app.mount("/static", StaticFiles(directory=WEB), name="static")


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")


@app.get("/player/{pid}/{no}")
def player_page(pid: str, no: int):
    """c9c 학습자 플레이어 (운영 화면과 분리된 페이지)."""
    return FileResponse(WEB / "player.html")


@app.get("/api/player/{pid}/{no}")
def player_data(pid: str, no: int) -> dict:
    """학습자에게는 교과 자료만 준다. 판정·지적·운영 정보는 넣지 않는다."""
    p = deps.store.project(pid)
    v = deps.store.version(pid, no) if p else None
    mats = (p or {}).get("data", {}).get("materials", {})
    if v is None:
        raise HTTPException(404, "없는 과정·버전")
    subjects = []
    for c in v.curriculum.courses:
        for s in sorted(c.subjects, key=lambda x: (x.week_start or 0)):
            m = mats.get(f"{no}:{s.id}")
            if m:
                subjects.append({"name": s.name, "weeks": f"{s.week_start}–{s.week_end}", "material": m["material"]})
    if not subjects:
        raise HTTPException(404, "학습 자료가 없어요")
    return {"title": v.curriculum.title or p["title"], "subjects": subjects}


@app.get("/intro")
def intro_page():
    """소개(랜딩) 페이지 — 서비스가 무엇이고 어떻게 쓰는지. 앱(/)·둘러보기(/demo)로 이어진다."""
    return FileResponse(WEB / "landing.html")


@app.get("/demo")
def demo_page():
    """시연용: 같은 화면, 고정 응답(mock). 화면 JS가 경로를 보고 demo 모드로 동작한다."""
    return FileResponse(WEB / "index.html")
