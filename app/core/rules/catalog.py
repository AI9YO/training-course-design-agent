"""사업 프리셋(템플릿) 읽기.

기본 제공판은 app/core/rules/presets/*.json(저장소에 들어 있는 판, rev 0)이다.
화면에서 고친 판은 저장소(app/store/templates.py)에 rev 1, 2 … 로 쌓이고, 등록된 덮어쓰기(overlay)가
가장 최근 판을 돌려준다. 덮어쓰기가 없으면(테스트·스크립트) 파일만 읽는다.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from app.core.models import RulePreset

PRESETS = Path(__file__).with_name("presets")

# (id) -> 최신 저장판 JSON 또는 None, () -> 저장소에만 있는 id들
_overlay_get: Callable[[str], str | None] | None = None
_overlay_ids: Callable[[], list[str]] | None = None


def set_overlay(get: Callable[[str], str | None] | None, ids: Callable[[], list[str]] | None) -> None:
    global _overlay_get, _overlay_ids
    _overlay_get, _overlay_ids = get, ids


def builtin_ids() -> list[str]:
    return sorted(p.stem for p in PRESETS.glob("*.json"))


def load_builtin(pid: str) -> RulePreset:
    path = PRESETS / f"{pid}.json"
    if not path.exists():
        raise KeyError(f"없는 기본 프리셋: {pid}")
    return RulePreset.model_validate_json(path.read_text(encoding="utf-8"))


def list_presets() -> list[str]:
    ids = set(builtin_ids())
    if _overlay_ids:
        ids |= set(_overlay_ids())
    return sorted(ids)


def load_preset(pid: str) -> RulePreset:
    if _overlay_get:
        body = _overlay_get(pid)
        if body is not None:
            return RulePreset.model_validate_json(body)
    path = PRESETS / f"{pid}.json"
    if not path.exists():
        raise KeyError(f"없는 사업 프리셋: {pid} (가능: {', '.join(list_presets())})")
    return RulePreset.model_validate_json(path.read_text(encoding="utf-8"))
