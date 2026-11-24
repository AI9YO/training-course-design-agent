"""요청 권한 검사. 화면 로그인에서 고른 이름(X-Operator)·역할(X-Role)을 읽어 역할표(app/core/roles.py)로 검사한다.

과정 API·템플릿 API·편성표 API가 함께 쓴다. 역할 헤더가 없는 호출(테스트·스크립트·둘러보기)은 제한하지 않는다.
"""

from __future__ import annotations

from typing import Annotated
from urllib.parse import unquote

from fastapi import Depends, Header, HTTPException

from app.core import roles


def by_name(x_operator: str | None, x_role: str | None = None) -> str:
    """헤더는 ASCII만 실을 수 있어 화면이 encodeURIComponent로 보낸다. 역할이 있으면 이름 뒤에 붙여 기록한다."""
    name = unquote(x_operator or "").strip()[:40] or "운영자"
    return f"{name} ({roles.ROLE_LABEL[x_role]})" if x_role in roles.ROLE_LABEL else name


def require(perm: roles.Perm):
    """권한 검사 의존성. 통과하면 기록에 남길 이름을 돌려준다."""
    def dep(x_operator: Annotated[str | None, Header()] = None,
            x_role: Annotated[str | None, Header()] = None) -> str:
        role = (x_role or "").strip() or None
        if role is not None and role not in roles.ROLE_LABEL:
            raise HTTPException(400, f"없는 역할: {role}")
        if not roles.can(role, perm):
            raise HTTPException(403, f"{roles.ROLE_LABEL[role]} 계정으로는 할 수 없는 일이에요. "
                                     f"{roles.holders(perm)} 계정으로 로그인해 주세요.")
        return by_name(x_operator, role)
    return dep


Work = Annotated[str, Depends(require("work"))]            # 실무자: 서류·조건·생성·수정·편성표·자료·제출 서류
RulesGate = Annotated[str, Depends(require("rules"))]      # 검토자: 규정 결정·확정·다시 열기, 사업 템플릿 편집
ApproveGate = Annotated[str, Depends(require("approve"))]  # 승인권자: 승인·승인 취소
WORK = [Depends(require("work"))]
RULES = [Depends(require("rules"))]
