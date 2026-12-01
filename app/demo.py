"""시연 모드(/demo) 고정 응답. AI를 부르지 않는다.

재료: 팀원 D 가상 공고 실행 기록(F1 규정 · F3 편성표 1과정 · F42단계 심사). 페르소나·수정 지시는
편성표 내용으로 결정적으로 만든다(같은 입력 → 같은 결과). 화면에는 '시연용 · 고정 응답'으로 표시한다.
"""

from __future__ import annotations

import hashlib
import json
import re

from app import config
from app.agents.notice_rules import f1_ko_to_en
from app.core.models import Conditions
from app.llm import MockProvider

TRACK = {"공통": "common", "트랙": "track", "통합프로젝트": "capstone"}


def _load(name: str) -> dict:
    return json.loads((config.SAMPLES / name).read_text(encoding="utf-8"))


def demo_conditions() -> Conditions:
    return Conditions(
        course_name="게임 프로그래머 과정", target_job="게임 클라이언트 프로그래머 (Unity 기반 신입)",
        total_hours=920, months=6, days_per_week=5, daily_hours=8, start_date="2027-03-02", class_size=30,
        job_code="GM-02", min_project_ratio=0.3, target="만 34세 이하 미취업 청년 (전공 무관)", non_major_ratio=60,
        purpose="게임 회사 신입 클라이언트 프로그래머 취업", track="Unity·C#",
        required_subjects=["C#", "Unity"], design_intent="비전공자도 따라오도록 기초를 앞에 두고, 생성형 AI 활용을 프로젝트에 실제로 묶는다.",
    )


def _schedule(step: str, system: str, user: str) -> dict:
    c = _load("demo_schedule_f3.json")["과정"][0]
    subjects = []
    for s in c["교과"]:
        w = [int(x) for x in re.findall(r"\d+", str(s["주차"]))]
        subjects.append({
            "name": s["교과명"], "track": TRACK.get(s["구분"], "common"), "week_start": w[0], "week_end": w[-1],
            "theory": s["이론"], "practice": s["실습"], "project": s["프로젝트"], "remote_live": s["실시간원격"],
            "remote_async": s["비실시간원격"], "instructor_type": s["교사구분"], "prerequisites": s.get("선수교과", []),
            "objectives": s["학습목표"], "assessment": s["평가방법"], "topics": s["학습목표"][:3],
            "rationale": s.get("AI활용", "") or "기초 → 엔진 → 심화 → 프로젝트 순서",
        })
    revised = "[수정 요청]" in user
    if revised:  # 수정 요청을 받으면 C# 교과의 이론 8시간을 보충 실습으로 바꾼다(총 시간·주차 용량 유지)
        subjects[2]["theory"] -= 8
        subjects[2]["practice"] += 8
    return {"title": c["과정명"], "summary": c.get("목표직무", ""), "subjects": subjects,
            "change_summary": "C# 교과 이론 8시간을 비전공자 보충 실습으로 전환" if revised else ""}


def _persona(step: str, system: str, user: str) -> dict:
    pid = step.split(":", 1)[-1]
    seed = int(hashlib.sha256((pid + str("[수정 요청]" in user)).encode()).hexdigest(), 16)
    base = {"nonmajor": 2.8, "beginner": 3.2, "csmajor": 3.8, "career_change": 3.3}.get(pid, 3.4)
    subjects = re.findall(r'"name": "([^"]+)"', user)
    def sc(k, off):
        return max(1, min(5, round(base + off + ((seed >> k) % 3 - 1) * 0.4)))
    weak = subjects[2] if len(subjects) > 2 else "기초 교과"
    return {
        "levels": [{"subject": s, "level": "하" if (pid == "nonmajor" and i in (2, 5)) else ("상" if pid == "csmajor" else "중")}
                   for i, s in enumerate(subjects)],
        "blockers": [f"{weak}: 3주 만에 자료구조까지 가는 속도가 빠름"] if pid in ("nonmajor", "beginner") else [],
        "completion": "위험" if pid == "nonmajor" else "가능",
        "portfolio_level": "엔진 기본 기능을 쓴 팀 프로젝트 1건" if pid == "nonmajor" else "멀티플레이·AI NPC 포함 포트폴리오",
        "scores": {k: {"score": sc(i, off), "reason": f"{weak} 기준 판단 (시연용)"}
                   for i, (k, off) in enumerate([("difficulty", -0.3), ("workload", -0.2), ("flow", 0.2),
                                                 ("career", 0.3), ("motivation", 0.1)])},
        "issues": [{"severity": "개선권장", "problem": f"{weak}의 진도가 비전공자에게 빠르다",
                    "suggestion": f"{weak} 실습을 8시간 늘리고 AI 코딩 보조 이론에서 8시간을 가져온다", "subject": weak, "quote": weak}]
        if pid in ("nonmajor", "beginner") else
        [{"severity": "사소함", "problem": f"{weak}가 전공자에게는 길어 지루하다",
          "suggestion": f"{weak} 이론을 8시간 줄이고 Unity 엔진 실습에 배정한다", "subject": weak, "quote": weak}]
        if pid == "csmajor" and "[수정 요청]" not in user else [],
    }


def _review(step: str, system: str, user: str) -> dict:
    f = _load("demo_review_f4b.json")
    sev = {"치명적": "치명적", "개선권장": "개선권장", "사소함": "사소함"}
    return {
        "summary": f["총평"],
        "items": [{"item": i["항목"], "points": i["배점"], "expected": i["예상"], "reason": i["이유"]} for i in f["예상점수"]],
        "issues": [{"severity": sev.get(i["심각도"], "개선권장"), "target": i.get("대상", ""), "problem": i["문제"],
                    "suggestion": i["수정지시"], "quote": i.get("대상", "")} for i in f["지적"][:5]],
    }


def _instruct(step: str, system: str, user: str) -> dict:
    return {
        "instructions": [
            "C# 프로그래밍과 자료구조(3~5주) 실습을 8시간 늘려 비전공자 보충 실습을 넣고, AI 코딩 보조 활용 개발(12~13주) 이론에서 8시간을 가져온다.",
            "Unity 엔진 기초(6~7주) 평가를 개인 빌드에서 팀 단위 체크리스트로 바꿔 출발선 차이를 줄인다.",
            "네트워크·서버 기초(14주)를 LLM API 연동 교과보다 앞에 두어 HTTP·REST 선수지식 순서를 맞춘다.",
        ],
        "conflicts": "전공자의 '기초가 길다' 의견과 비전공자의 '진도가 빠르다' 의견은 비전공자 비율(60%)을 따라 보충 쪽으로 정리",
        "operator_review": ["시설·장비, 취업 지원, 성과 관리 서술이 없어 심사 예상 점수가 낮음 → 제출 서류(8단계)에서 기관 정보로 보완"],
    }


def _intent(step: str, system: str, user: str) -> dict:
    ids = re.findall(r'"id": "(f\d+)"', user)
    return {"reflection": "부분", "evidence": ["1~2주차 입문·생성형 AI 기초를 앞에 둠", "통합 팀 프로젝트에 LLM NPC 산출물을 묶음"],
            "burdens": [{"finding_id": ids[0], "reason": "생성형 AI를 일찍 넣는 의도 때문에 C# 기초 앞 진도가 빨라짐"}] if ids else []}


def _suggest(step: str, system: str, user: str) -> dict:
    return {"personas": [
        {"name": "고졸 게임 QA 아르바이트생", "profile": "고졸, 게임 QA 아르바이트 1년. 코딩 경험 없음. 저녁 아르바이트를 병행해야 함.",
         "reason": "학습 시간 제약이 있는 지원자가 명단에 없음"},
        {"name": "독학 유니티 개발자", "profile": "전문대 졸업, 유튜브로 Unity를 6개월 독학. 기초 개념이 비어 있음.",
         "reason": "부분 경험자의 '아는 척 공백'을 볼 사람이 없음"},
    ]}


def _writers(step: str, system: str, user: str) -> dict:
    names = re.findall(r'"name": "([^"]+)"', user)
    return {
        "blocks": [
            {"key": "overview", "body": "- 목표 직무: 게임 클라이언트 프로그래머(Unity 기반 신입)\n- 대상: 만 34세 이하 미취업 청년(전공 무관)\n- 기간: 23주, 총 920시간(주 5일·1일 8시간)"},
            {"key": "goals", "body": "- C#과 Unity로 플레이 가능한 게임을 구현할 수 있다\n- 생성형 AI 도구를 개발 과정에 활용할 수 있다\n- 팀 프로젝트에서 Git으로 협업할 수 있다"},
            {"key": "structure", "body": "### 단계 흐름\n- 입문·기초 → 엔진 → 심화 → 트랙 프로젝트 → 통합 프로젝트 순\n- " + (", ".join(names[:4]) or "기초 교과") + "을 앞에 두어 비전공자 선수지식을 먼저 채움"},
            {"key": "projects", "body": "- 미니 게임잼 → 트랙 팀 프로젝트 → 기업 과제 통합 프로젝트 3단계\n- 협약 기업: [확인 필요: 협약 기업 이름과 과제 내용]"},
            {"key": "instructors", "body": "- 현직자·기업인증 교사가 엔진·프로젝트 교과 담당\n- 교사 명단과 경력: [확인 필요: 교사 이름·경력·자격]"},
            {"key": "learning_mgmt", "body": "- 출석률 80% 이상 수료\n- 8주차 중간 평가, 22주차 최종 시연 심사\n- 미달자 보충 학습(멘토링)"},
            {"key": "employment", "body": "- 23주차 포트폴리오·모의 면접\n- 취업 실적과 연계 기업: [확인 필요: 최근 3년 취업률과 채용 연계 기업]"},
            {"key": "differentiation", "body": "- 생성형 AI 활용을 교과와 프로젝트 산출물에 실제로 묶음\n- 시설·장비: [확인 필요: 실습 PC 사양과 수량]"},
        ],
        "operator_needed": ["기관 현황과 최근 실적", "훈련비 예산 계획"],
        "criteria_map": [{"item": "1-1", "where": "과정 개요, 훈련 목표", "coverage": "충분", "memo": ""},
                         {"item": "2-3", "where": "차별성", "coverage": "보완필요", "memo": "시설·장비 내용 필요"},
                         {"item": "3-2", "where": "취업 연계 계획", "coverage": "보완필요", "memo": "실적 수치 필요"}],
    }


def _materials(step: str, system: str, user: str) -> dict:
    name = re.search(r"\[교과\] ([^(]+)", user)
    subj = name.group(1).strip() if name else "교과"
    return {
        "summary": f"{subj}의 핵심 개념을 예시와 실습으로 익힌다. (시연용 고정 자료)",
        "sections": [
            {"title": "개념", "body": f"- {subj}에서 다루는 기본 용어와 흐름\n- 왜 필요한지: 다음 교과의 선수 지식"},
            {"title": "예시", "body": "- 작은 예제를 따라 하며 결과를 확인한다\n- 흔한 실수와 고치는 방법"},
            {"title": "정리", "body": "- 오늘 배운 것 3줄 요약\n- 다음 시간 준비물"},
        ],
        "practice": {"goal": "배운 개념으로 작은 기능 하나 만들기", "steps": ["예제 열기", "값 바꿔 보기", "결과 기록"],
                     "done_when": "동작하는 결과를 동료에게 시연"},
        "quiz": [{"question": f"{subj} 확인 문항 {i + 1}", "options": ["보기 A", "보기 B", "보기 C", "보기 D"],
                  "answer_index": i % 4, "explanation": "개념 절의 둘째 줄 참고"} for i in range(5)],
    }


def _quiz_check(step: str, system: str, user: str) -> dict:
    # 시연: 4번 문항만 다르게 풀어 '불일치' 표시를 보여 준다
    return {"answers": [{"index": (i % 4) if i != 3 else 0, "ambiguous": i == 3,
                         "note": "보기 A와 D가 모두 맞아 보임" if i == 3 else ""} for i in range(5)]}


def _debate(step: str, system: str, user: str) -> dict:
    rnd = int(re.search(r"\(라운드 (\d+)\)", user).group(1))
    side = re.search(r"\[내 입장\] (\S+)", user).group(1)
    has_prop = "합의안:" in user
    quote = re.search(r"^- (.+)$", user, re.MULTILINE).group(1)
    if rnd == 1:
        return {"kind": "claim", "text": f"{side} 쪽이 학습자에게 맞다고 봐요.", "evidence": [quote]}
    if not has_prop:
        return {"kind": "proposal", "refs": [1, 2], "text": "이론은 4시간만 줄이고 그만큼 비전공자 보충 실습으로 돌리면 양쪽 다 해결돼요.",
                "proposal": "C# 교과 이론 4시간을 비전공자 보충 실습으로 전환(총 시간 유지)", "evidence": [quote]}
    n = int(re.findall(r"#(\d+) [^\n]*· proposal", user)[-1])
    return {"kind": "consent", "refs": [n], "text": "그 합의안이면 제 문제도 해결돼요."}


def _moderator(step: str, system: str, user: str) -> dict:
    return {"flags": [], "mediation_needed": False, "mediation_issue": ""}


def _detail_goals(step: str, system: str, user: str) -> dict:
    names = re.findall(r'"name": "([^"]+)"', user)[1:]   # 첫 "name"은 과정명
    kcs = [{"id": f"KC{i + 1:02d}", "name": f"{n[:12]} 핵심 개념", "goal_ids": [1 + i % 3]} for i, n in enumerate(names)]
    return {"goals": ["C#으로 게임 로직을 구현할 수 있다", "Unity로 플레이 가능한 게임을 만들 수 있다",
                      "팀 프로젝트에서 AI 도구와 Git으로 협업할 수 있다"],
            "kcs": kcs, "subject_kcs": [{"subject": n, "kc_ids": [f"KC{i + 1:02d}"]} for i, n in enumerate(names)]}


def _detail_units(step: str, system: str, user: str) -> dict:
    total = int(float(re.search(r"\[교과 시간\] ([\d.]+)", user).group(1)))
    kc = re.findall(r'"id": "(KC\d+)"', user)
    off = 4 if "C# 프로그래밍" in user else 0   # 시연: 한 교과는 단원 합이 4시간 모자라 '편성 이탈'
    first = total // 2
    return {"units": [
        {"title": "개념과 예제", "hours": first, "kind": "이론", "activities": ["개념 설명", "예제 따라 하기"], "kc_ids": kc,
         "materials": ["교안", "예제 코드"], "assessment": "확인 퀴즈"},
        {"title": "실습 과제", "hours": total - first - off, "kind": "실습", "activities": ["개인 실습", "코드 리뷰"],
         "kc_ids": kc, "materials": ["실습 파일"], "assessment": "실습 결과물 점검"}],
        "deviation": "실습 4시간 부족 — 개발 환경 설정 단원 필요" if off else ""}


def _eligibility(step: str, system: str, user: str) -> dict:
    """시연: 요건에 '미취업'이 있는데 설명에 '재직'이 있으면 요건 밖, 나이·상태 정보가 없으면 판단 보류."""
    req, roster = user.split("[평가 명단]\n", 1)
    out = []
    for line in roster.splitlines():
        m = re.match(r"- id=(\S+) \| ([^:]+): (.*)", line)
        if not m:
            continue
        pid, _, profile = m.groups()
        if "미취업" in req and "재직" in profile:
            out.append({"persona_id": pid, "verdict": "ineligible", "reason": "재직 중이라 미취업 요건을 벗어나요.", "quote": "미취업"})
        elif any(w in profile for w in ("세", "대학", "졸업", "취준", "미취업", "구직", "전역", "전공")):
            out.append({"persona_id": pid, "verdict": "eligible", "reason": "설명의 나이·상태가 훈련 대상에 들어요.",
                        "quote": "미취업" if "미취업" in req else ""})
        else:
            out.append({"persona_id": pid, "verdict": "unknown", "reason": "나이·취업 상태 정보가 없어요.", "quote": ""})
    return {"results": out}


def _forms(step: str, system: str, user: str) -> dict:
    slots = json.loads(user.split("[서식 칸 목록]\n", 1)[1].split("\n\n[쓸 수 있는 사실]", 1)[0])
    known = {"과정명": "게임 프로그래머 과정", "훈련 기간": "2027-03-02 ~ 2027-08-09 (23주)", "총 훈련시간": "920시간",
             "정원": "30명", "훈련 대상": "만 34세 이하 미취업 청년", "목표 직무": "게임 클라이언트 프로그래머"}
    facts = user.split("[쓸 수 있는 사실]", 1)[1]
    m = re.search(r"기관명\s*[:：|]\s*([^\\\n|\"]+)", facts)
    if m:
        known["기관명"] = m.group(1).strip()
    out = []
    for sl in slots:
        hit = next((v for k, v in known.items() if k in sl["label"]), None)
        out.append({"slot_id": sl["id"], "value": hit or f"[확인 필요: {sl['label']}]"})
    return {"values": out}


def _student(step: str, system: str, user: str) -> dict:
    pid = step.split(":", 1)[-1]
    n = len(re.findall(r'"question":', user))
    weak = pid in ("nonmajor", "beginner")
    hard = "C# 프로그래밍" in user
    answers = [i % 4 for i in range(n)]                     # 시연 자료의 정답 규칙과 같게
    if weak and hard:
        answers = [(a + 1) % 4 if i % 2 else a for i, a in enumerate(answers)]   # 절반쯤 틀림
    return {"quiz_answers": answers, "practice_done": not (pid == "nonmajor" and hard),
            "stuck": [{"where": "실습 과제", "reason": "처음 보는 문법이라 예제를 바꾸기 어려움"}] if weak and hard else [],
            "extra_hours": 12.0 if weak and hard else 1.0, "note": "시연용 학습 기록"}


def _prefill(step: str, system: str, user: str) -> dict:
    """가상 공고 원문 인용으로 칸을 채운다. 인용은 코드가 서류와 대조한다."""
    q = {r["id"]: r["근거"][0]["원문"] for r in _load("f1_notice_rules_mock.json")["rules"]}
    src = re.search(r"===== 서류: (.+?) =====", user).group(1)
    out = [
        {"field": "days_per_week", "value": "5", "quote": q["F1-11"], "source": src},
        {"field": "daily_hours", "value": "8", "quote": q["F1-12"], "source": src},
        {"field": "class_size", "value": "30", "quote": q["F1-19"], "source": src},
        {"field": "min_project_ratio", "value": "0.3", "quote": q["F1-16"], "source": src},
        {"field": "target", "value": "만 34세 이하 미취업 청년 (전공 무관)", "quote": q["F1-03"], "source": src},
        {"field": "total_hours", "constraint": "800~1,000시간", "quote": q["F1-07"], "source": src},
        {"field": "months", "constraint": "5~6개월", "quote": q["F1-10"], "source": src},
        {"field": "start_date", "constraint": "2027년 3월 중", "quote": q["F1-01"], "source": src},
        {"field": "job_code", "value": "GM-02", "quote": "서류에 없는 문장(시연: 인용 대조로 버려짐)", "source": src},
    ]
    m = re.search(r"과정명\s*[:：]\s*([^\n]+)", user)
    if m:
        out.append({"field": "course_name", "value": m.group(1).strip(), "quote": m.group(0).strip(), "source": src})
    return {"fields": out}


def demo_provider(ledger) -> MockProvider:
    return MockProvider({
        "notice_rules": f1_ko_to_en(_load("f1_notice_rules_mock.json")),
        "schedule": _schedule, "persona": _persona, "review": _review, "instruct": _instruct,
        "intent": _intent, "persona_suggest": _suggest, "writers": _writers,
        "materials": _materials, "quiz_check": _quiz_check, "debate": _debate, "moderator": _moderator,
        "detail_goals": _detail_goals, "detail_units": _detail_units, "forms": _forms, "eligibility": _eligibility, "student": _student, "prefill": _prefill,
    }, ledger=ledger)
