"""담당자별 권한 분리. 역할마다 할 수 있는 일을 나눠 관문(규정 확정·승인)을 작업자와 분리한다.

프로토타입이라 비밀번호 인증은 없다. 화면의 로그인에서 고른 역할을 X-Role 헤더로 받아
서버가 요청마다 검사한다. 헤더가 없는 호출(테스트·스크립트·둘러보기 기본 상태)은 예전처럼 제한하지 않는다.
"""

from __future__ import annotations

from typing import Literal

Role = Literal["staff", "reviewer", "approver"]
Perm = Literal["work", "rules", "approve"]

ROLE_LABEL: dict[str, str] = {"staff": "실무자", "reviewer": "검토자", "approver": "승인권자"}
ROLE_DESC: dict[str, str] = {
    "staff": "서류·조건 입력, 편성표 생성·수정, 일차별 편성표, 학습 자료와 제출 서류 작성",
    "reviewer": "규정 결정과 규정 확인 관문(2단계), 사업 템플릿 편집",
    "approver": "버전 승인과 승인 취소(6단계)",
}
PERM_LABEL: dict[str, str] = {"work": "작업", "rules": "규정 확인", "approve": "승인"}
ROLE_PERMS: dict[str, frozenset[str]] = {
    "staff": frozenset({"work"}),
    "reviewer": frozenset({"rules"}),
    "approver": frozenset({"approve"}),
}


def can(role: str | None, perm: str) -> bool:
    """역할이 없으면(헤더 없는 호출) 제한하지 않는다."""
    return role is None or perm in ROLE_PERMS.get(role, frozenset())


def holders(perm: str) -> str:
    """이 권한을 가진 역할 이름들 — 거부 안내문에 쓴다."""
    return "·".join(ROLE_LABEL[r] for r, ps in ROLE_PERMS.items() if perm in ps)


def turn(na: dict | None) -> str | None:
    """'다음 할 일'을 처리할 권한 — 로그인 알림과 콘솔 '내 차례' 목록에 쓴다. 기다리는 중·끝난 과정은 None."""
    if not na or na.get("tone") in (None, "wait", "done"):
        return None
    if na.get("step") == "rules" and na.get("tone") == "gate":
        return "rules"
    if na.get("step") == "approve":
        return "approve"
    return "work"


def catalog() -> dict:
    """화면이 로그인과 버튼 잠금에 쓰는 역할표."""
    return {"roles": [{"id": r, "label": ROLE_LABEL[r], "desc": ROLE_DESC[r], "perms": sorted(ROLE_PERMS[r])}
                      for r in ROLE_PERMS],
            "perms": PERM_LABEL}
