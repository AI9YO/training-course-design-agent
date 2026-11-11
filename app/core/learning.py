"""Phase 3 학습 판정 — LLM 없음 (p1).

- 채점: 학생 답 vs 자료 정답 → 퀴즈 정답률, 실측 이해도(상 ≥0.8 · 중 ≥0.5 · 하)
- c6c 충실도: 페르소나가 낮게 예측된 교과를 막힘 없이 만점 → '충실도 확인 필요'(판정에서 보류)
- [D] 예측-실측 대조: 페르소나 평가(읽고 예측)의 이해도 vs 실측, 적중률, '예측 못한 막힘'
- c7b G1~G8: joupark completion 정의 이식. 포트폴리오(G4·G5)는 시뮬레이션 범위 밖이라 보류로 표시
"""

from __future__ import annotations

from collections import Counter

LEVEL = {"high": 2, "mid": 1, "low": 0}
NAMES = {"G1": "규정 검사", "G2": "콘텐츠 검수", "G3": "시뮬레이션 수료", "G4": "포트폴리오 하한",
         "G5": "포트폴리오 목표", "G6": "이탈 위험 집중", "G7": "시간 현실성", "G8": "사람 승인"}
EXTRA_LIMIT = 0.25     # 수업 밖 추가 학습이 교과 시간의 25%를 넘으면 시간 현실성 미달


def observed_level(rate: float, practice_done: bool, stuck: int) -> str:
    """실측 이해도. 퀴즈만으로 재면 자료 안에 답이 있어 거의 만점이 된다(2026-11-06 실측: 8명 중 7명 100%).
    그래서 실습 완료·막힘 수를 함께 본다: 실습 미완료·막힘 3건 이상·퀴즈 50% 미만 → 하, 막힘 1건 이상·퀴즈 80% 미만 → 중."""
    if not practice_done or stuck >= 3 or rate < 0.5:
        return "low"
    if stuck >= 1 or rate < 0.8:
        return "mid"
    return "high"


def grade(run: dict, material: dict) -> dict:
    answers = run["quiz_answers"]
    quiz = material["quiz"]
    right = sum(1 for i, q in enumerate(quiz) if i < len(answers) and answers[i] == q["answer_index"])
    rate = right / len(quiz) if quiz else 0.0
    level = observed_level(rate, run["practice_done"], len(run["stuck"]))
    return {"quiz_rate": round(rate, 2), "observed": level, "answered": len(answers), "questions": len(quiz)}


def fidelity(predicted: str | None, run: dict, graded: dict) -> str | None:
    if graded["answered"] != graded["questions"]:
        return "문항 수와 답 수가 다름"
    if predicted == "low" and graded["quiz_rate"] == 1.0 and not run["stuck"] and run["extra_hours"] == 0:
        return "낮게 예측된 교과를 막힘·추가 시간 없이 만점 — 페르소나를 벗어났을 수 있음"
    return None


def compare(rows: list[dict]) -> dict:
    """rows: persona, subject, predicted, observed, stuck(n). 적중 = 예측과 실측 이해도 같음."""
    valid = [r for r in rows if r["predicted"] and not r["fidelity"]]
    hits = [r for r in valid if r["predicted"] == r["observed"]]
    surprise = [r for r in valid if LEVEL[r["predicted"]] - LEVEL[r["observed"]] >= 1 and r["observed"] == "low"]
    return {"compared": len(valid), "hits": len(hits), "hit_rate": round(len(hits) / len(valid), 2) if valid else None,
            "unexpected_stuck": [{"persona": r["persona"], "subject": r["subject"], "predicted": r["predicted"],
                                  "observed": r["observed"], "stuck": r["stuck"]} for r in surprise]}


def learning_verdict(rows: list[dict], design_rules_passed: bool, quiz_checks: dict[str, int | None],
                     subject_hours: dict[str, float], approved: bool) -> dict:
    g: dict[str, tuple[str, str]] = {}
    g["G1"] = ("통과" if design_rules_passed else "미달", "설계 판정 규정 축 결과")
    checked = {s: n for s, n in quiz_checks.items() if n is not None}
    bad = [s for s, n in checked.items() if n]
    g["G2"] = ("미달" if bad else "통과" if len(checked) == len(quiz_checks) else "보류",
               ("퀴즈 교차 검사 불일치: " + ", ".join(bad)) if bad else
               f"교차 검사한 교과 {len(checked)}/{len(quiz_checks)}")
    invalid = sorted({r["persona"] for r in rows if r["fidelity"]})
    failed = sorted({r["persona"] for r in rows if not r["fidelity"] and not r["completed"]})
    g["G3"] = ("미달" if failed else "보류" if invalid else "통과",
               ("미수료: " + ", ".join(failed)) if failed else
               ("충실도 확인 필요로 판정 보류: " + ", ".join(invalid)) if invalid else "시뮬레이션한 학생 전원 수료 기준 충족")
    g["G4"] = ("보류", "포트폴리오 시뮬레이션은 범위 밖 — 사람이 확인")
    g["G5"] = ("보류", "포트폴리오 목표 수준은 범위 밖 — 사람이 확인")
    stuck_by = Counter(r["subject"] for r in rows if r["stuck"] >= 1 and not r["fidelity"])
    hot = [s for s, n in stuck_by.items() if n >= 2]
    g["G6"] = ("미달" if hot else "통과", ("2명 이상 막힌 교과: " + ", ".join(hot)) if hot else "집중 구간 없음")
    over = sorted({f"{r['persona']}·{r['subject']}" for r in rows
                   if subject_hours.get(r["subject"]) and r["extra_hours"] > EXTRA_LIMIT * subject_hours[r["subject"]]})
    g["G7"] = ("미달" if over else "통과",
               ("수업 밖 추가 학습이 교과 시간의 25% 초과: " + ", ".join(over)) if over else "추가 학습 시간 현실적")
    g["G8"] = ("통과" if approved else "보류", "버전 승인됨" if approved else "사람 승인 전")
    statuses = [v[0] for v in g.values()]
    overall = "미달" if "미달" in statuses else "통과" if all(s == "통과" for s in statuses) else "보류"
    return {"overall": overall, "gates": [{"id": k, "name": NAMES[k], "status": v[0], "detail": v[1]} for k, v in g.items()]}


def matrix(design_passed: bool, learning_overall: str) -> dict:
    """[E] 판정 매트릭스: 설계 판정 × 학습 판정 → 다음 행동."""
    action = {
        (True, "통과"): "제출 준비: 서류 초안·서식 채우기로",
        (True, "보류"): "보류 항목(포트폴리오·승인·충실도)을 사람이 확인",
        (True, "미달"): "읽기 평가는 통과했지만 실제 학습에서 문제 — 예측 못한 막힘부터 수정",
        (False, "통과"): "학습은 됐지만 설계 판정 미통과 — 규정·평균 기준부터 수정",
        (False, "보류"): "설계 판정부터 통과시키기",
        (False, "미달"): "설계와 학습 모두 문제 — 5단계 수정에서 재설계",
    }[(design_passed, learning_overall)]
    return {"design": "통과" if design_passed else "미통과", "learning": learning_overall, "action": action}
