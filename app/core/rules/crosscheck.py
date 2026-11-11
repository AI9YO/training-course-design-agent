"""[B] 조문 근거 메모 ↔ 코드 검사 교차 — LLM 없음.

생성기가 교과마다 "이 교과로 규정 X를 지킨다"(compliance_notes)고 적었는데 코드 검사에서 그 규정이
위반·주의이면 `근거-결과 불일치` 지적을 만든다. AI가 근거를 대며 틀린 경우를 드러낸다.
판단형 규정(method=judge·statement)은 코드로 못 보므로 메모를 심사위원 입력으로 넘긴다(judge_claims).
"""

from __future__ import annotations

from app.core.models import CheckReport, Curriculum, Finding, Location, Rule


def crosscheck(cur: Curriculum, report: CheckReport, rules: list[Rule],
               articles: list[str] | None = None) -> list[Finding]:
    """articles: c4b 검색으로 생성기에 넘긴 조문 머리 목록. 생성기가 그 밖의 조문을 인용하면 지적한다."""
    from app.docio.regulations import article_key

    status = {(c.course, r.rule_id): r for c in report.courses for r in c.results}
    known = {article_key(a) for a in (articles or [])}
    out: list[Finding] = []
    for course in cur.courses:
        for s in course.subjects:
            for note in s.compliance_notes:
                if note.article and articles is not None and article_key(note.article) not in known:
                    out.append(Finding(
                        id=f"x{len(out) + 1}", source="crosscheck", nature="ambiguous", severity="minor",
                        target=Location(course=course.name, subject_id=s.name),
                        problem=f"근거 조문 확인 안 됨: '{s.name}'가 인용한 {note.article}은 이번에 찾은 운영 규정 조문에 없어요",
                        suggestion="8단계 제출 전에 해당 조문이 실제로 있는지 규정집에서 확인하기",
                        tags=["근거 조문 불일치"],
                    ))
                r = status.get((course.name, note.rule_id or ""))
                if r is None or r.status not in ("fail", "warn"):
                    continue
                out.append(Finding(
                    id=f"x{len(out) + 1}", source="crosscheck", nature="ambiguous", severity="major",
                    target=Location(course=course.name, subject_id=s.name),
                    problem=f"근거-결과 불일치: '{s.name}'에서 {note.rule_id} 충족이라고 했지만 코드 검사는 "
                            f"{r.criterion}, 현재 {r.actual}",
                    suggestion=f"{s.name}의 시간 배분을 {r.criterion}에 맞게 고치거나 메모를 바로잡기",
                    tags=["근거-결과 불일치"],
                ))
    return out


def judge_claims(cur: Curriculum, rules: list[Rule]) -> list[dict]:
    judge_ids = {r.id for r in rules if r.method in ("judge", "statement")}
    return [{"subject": s.name, "rule_id": n.rule_id, "claim": n.claim}
            for c in cur.courses for s in c.subjects for n in s.compliance_notes if n.rule_id in judge_ids]
