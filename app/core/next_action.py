"""결정 바·콘솔 카드의 '다음 할 일' — 과정 상태에서 코드로 계산한다(AI 호출 없음).

화면 맨 위 결정 바는 이 문장 하나와 버튼 하나만 보여 준다(디자인 원칙 1 '결정 먼저').
tone: wait(작업 중) · gate(사람 관문) · act(할 일 있음) · done(끝).
"""

from __future__ import annotations


def next_action(p: dict, versions: list[dict], blockers: int, job: dict | None, needed: int = 0) -> dict:
    s = p["status"]
    data = p.get("data") or {}
    docs = p.get("docs_count", 0)
    if job:
        return {"step": None, "tone": "wait", "text": "AI 작업이 진행 중이에요. 끝나면 결과를 이어서 보여 드려요.", "cta": None}
    if not docs and s == "draft" and not data.get("notice"):
        return {"step": "documents", "tone": "act", "text": "공고문을 올리면 AI가 규정을 뽑아요. 공고 없이 사업 프리셋만으로 시작할 수도 있어요.",
                "cta": "공고 올리기"}
    if s == "draft":
        if not data.get("notice") and not p.get("rules_count"):
            return {"step": "rules", "tone": "act", "text": "올린 공고에서 규정을 뽑을 차례예요.", "cta": "규정 뽑기"}
        if blockers:
            return {"step": "rules", "tone": "gate", "text": f"공고와 프리셋이 다르거나 빠진 규정 {blockers}건을 정해야 관문이 열려요.",
                    "cta": "규정 결정하기"}
        return {"step": "rules", "tone": "gate", "text": "규정을 확인하고 관문을 통과해 주세요.", "cta": "규정 확인하기"}
    if s == "rules_confirmed" or not data.get("conditions"):
        return {"step": "conditions", "tone": "act", "text": "과정 조건과 평가 명단을 정하면 실행 전 점검과 예상 비용을 보여 드려요.",
                "cta": "조건 정하기"}
    if not versions:
        return {"step": "generate", "tone": "act", "text": "조건이 준비됐어요. 편성표를 만들고 검증할 수 있어요.", "cta": "생성·검증 시작"}
    last = versions[-1]
    if s == "approved":
        if needed:
            return {"step": "exports", "tone": "act", "text": f"승인했어요. 제출 전에 확인할 빈칸 {needed}건이 남았어요.", "cta": "빈칸 확인하기"}
        return {"step": "exports", "tone": "done", "text": "승인한 버전으로 제출 서류를 만들 수 있어요.", "cta": "제출 서류로"}
    if last.get("passed") is False:
        return {"step": "revise", "tone": "gate", "text": f"v{last['no']}이 판정 기준에 못 미쳐요. 고칠 지적을 골라 다음 버전을 만들어 주세요.",
                "cta": "수정하기"}
    if last.get("passed") is True:
        return {"step": "approve", "tone": "gate", "text": f"v{last['no']}이 판정을 통과했어요. 내용을 확인하고 승인해 주세요.", "cta": "승인하기"}
    return {"step": "generate", "tone": "act", "text": f"v{last['no']} 검증 결과를 확인해 주세요.", "cta": "결과 보기"}
