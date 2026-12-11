"""공고 문장에서 기술 뽑기 (AI). 2026-12-10 결정: 사전 대조 대신 AI로 뽑는다 — 사전에 없는 새 기술도 잡으려고.

- 여러 공고를 한 번에 보낸다 (호출 수를 줄여 비용·시간 절약).
- 같은 기술을 같은 이름으로 쓰게, 이미 쓴 기술 이름 목록을 함께 보여 준다. 받은 뒤 코드가 표기를 한 번 더 맞춘다.
"""

from __future__ import annotations

import re
from datetime import date

from pydantic import BaseModel, Field

from app.llm.base import CallContext, Provider
from app.market.postings import MarketPostings

BATCH = 8            # 한 번에 보내는 공고 수
VOCAB_SHOWN = 300    # 보여 줄 기존 기술 이름 수 (많이 쓴 순)

SYSTEM = """너는 채용공고에서 기술을 뽑는 도우미다. 공고마다 지원 자격 문장과 우대사항 문장을 받는다.

뽑는 것: 프로그래밍 언어, 프레임워크·라이브러리, 도구·플랫폼·클라우드 서비스, DB, 기술 분야·기법 (예: Python, Spring, Docker, AWS, MySQL, RAG, 컴퓨터 비전, REST API, CI/CD)
뽑지 않는 것: 학위·전공, 경력 연수, 영어 등 어학, 협업·소통 같은 태도, 회사 소개, '개발 경험' 같은 일반 표현,
  너무 넓은 말 (AI, 인공지능, IT, 소프트웨어, 개발, 프로그래밍, 백엔드, 서버)

이름 규칙:
- 모두 영어 이름으로 쓴다. 도구는 공식 이름 (스프링 → Spring, 파이토치 → PyTorch, 쿠버네티스 → Kubernetes),
  분야·기법은 널리 쓰는 영어 이름 (자연어처리 → NLP, 강화학습 → Reinforcement Learning, 컴퓨터 비전 → Computer Vision,
  추천 시스템 → Recommender System, 머신러닝 → Machine Learning). 한 기술은 한 이름으로만 쓴다.
- 버전 번호는 뺀다 (Java 17 → Java). 같은 계열은 하나로 (Spring Boot·Spring Framework → Spring, React.js → React).
- '기존 이름'에 같은 기술이 있으면 그 이름을 글자 그대로 쓴다.
- 한 문장에 여럿이면 모두 뽑는다. 'A 또는 B'도 둘 다 뽑는다. 한 문장 안에서 중복은 한 번만.
- 문장에 없는 기술을 지어내지 않는다. 기술이 없으면 빈 목록.
"""


class SentenceSkills(BaseModel):
    n: str = Field(description="문장 번호 그대로 (예: Q1, P2)")
    skills: list[str] = Field(default_factory=list)


class PostingSkills(BaseModel):
    id: str
    sentences: list[SentenceSkills] = Field(default_factory=list)


class SkillBatch(BaseModel):
    postings: list[PostingSkills]


def _key(name: str) -> str:
    return re.sub(r"[\s.\-_·/]+", "", name.lower())


def normalize(names: list[str], vocab: dict[str, str]) -> list[str]:
    """표기 맞추기: 공백·점·대소문자만 다른 이름은 기존 이름으로. 순서 유지, 중복 제거. vocab은 새 이름으로 갱신된다."""
    out: list[str] = []
    for n in names:
        n = re.sub(r"\s+", " ", str(n)).strip()
        if not n or len(n) > 40:
            continue
        name = vocab.setdefault(_key(n), n)
        if name not in out:
            out.append(name)
    return out


def _prompt(batch: list[dict], vocab: list[str]) -> str:
    parts = [f"기존 이름: {', '.join(vocab[:VOCAB_SHOWN]) or '(없음)'}", ""]
    for r in batch:
        quals = [f"Q{i}. {x['text']}" for i, x in enumerate(r["qualifications"], 1)] or ["(없음)"]
        prefs = [f"P{i}. {x['text']}" for i, x in enumerate(r["preferred"], 1)] or ["(없음)"]
        parts += [f"### id: {r['id']}", "[지원 자격]", *quals, "[우대사항]", *prefs, ""]
    parts.append("공고마다 id를 그대로 적고, 기술이 있는 문장만 번호(Q1, P2 …)와 그 문장의 기술을 적어라. 기술이 없는 문장은 빼도 된다.")
    return "\n".join(parts)


def _apply(items: list[dict], prefix: str, got: dict[str, list[str]], vocab: dict[str, str]) -> list[dict]:
    return [{"text": x["text"], "skills": normalize(got.get(f"{prefix}{i}", []), vocab)} for i, x in enumerate(items, 1)]


def extract(store: MarketPostings, job: str, provider: Provider, today: str | None = None, log=print) -> dict:
    """기술을 아직 안 뽑은 공고(새 공고, 내용이 바뀐 공고)만 뽑는다. 반환: {'done': n, 'failed': n}."""
    today = today or date.today().isoformat()
    todo = store.needing_skills(job)
    names = store.skill_names()
    vocab = {_key(n): n for n in reversed(names)}   # 많이 쓴 이름이 이긴다
    done = failed = 0
    for i in range(0, len(todo), BATCH):
        batch = todo[i:i + BATCH]
        try:
            res = provider.ask(SYSTEM, _prompt(batch, names), SkillBatch, tier="quick",
                               ctx=CallContext(project="market", step=f"skills:{job}"))
        except Exception as e:  # noqa: BLE001 — 한 묶음이 실패해도 나머지는 계속, 실패분은 다음에 다시
            log(f"  기술 뽑기 실패 ({len(batch)}건): {str(e)[:120]}")
            failed += len(batch)
            continue
        got = {p.id: p for p in res.postings}
        for r in batch:
            p = got.get(r["id"])
            if p is None:
                failed += 1
                continue
            by_n = {s.n.strip().upper(): s.skills for s in p.sentences}
            store.set_skills(job, r["id"], _apply(r["qualifications"], "Q", by_n, vocab),
                             _apply(r["preferred"], "P", by_n, vocab), today)
            done += 1
        names = list(dict.fromkeys([*names, *vocab.values()]))   # 새로 생긴 이름도 다음 묶음에 보여 준다
        log(f"  기술 뽑기 {min(i + BATCH, len(todo))}/{len(todo)}")
    return {"done": done, "failed": failed}
