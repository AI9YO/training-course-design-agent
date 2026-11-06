"""c10a 서식 칸 배정: 코드가 찾은 칸 목록에 넣을 값을 고른다. 쓰기는 코드(docio/forms.py)."""

from __future__ import annotations

import json

from pydantic import BaseModel, Field

from app.agents.design import _prompt
from app.llm.base import CallContext, Provider


class SlotValue(BaseModel):
    slot_id: str
    value: str = Field(description="칸에 넣을 글. 입력에 없는 사실이면 [확인 필요: 무엇]")


class FormOut(BaseModel):
    values: list[SlotValue]


def map_slots(provider: Provider, slots: list[dict], facts: dict, ctx: CallContext) -> dict[str, str]:
    user = (f"[서식 칸 목록]\n{json.dumps(slots, ensure_ascii=False)}\n\n"
            f"[쓸 수 있는 사실]\n{json.dumps(facts, ensure_ascii=False)}")
    r = provider.ask(_prompt("forms"), user, FormOut, tier="default", ctx=ctx)
    ids = {s["id"] for s in slots}
    return {v.slot_id: v.value for v in r.values if v.slot_id in ids and v.value.strip()}
