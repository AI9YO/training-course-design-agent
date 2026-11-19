"""사업 프리셋(템플릿) 읽기.

기본 제공판은 app/core/rules/presets/*.json(저장소에 들어 있는 판, rev 0)이다.
화면에서 고친 판은 저장소(app/store/templates.py)에 rev 1, 2 … 로 쌓이고, 등록된 덮어쓰기(overlay)가
가장 최근 판을 돌려준다. 덮어쓰기가 없으면(테스트·스크립트) 파일만 읽는다.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

from app.core.models import RulePreset

PRESETS = Path(__file__).with_name("presets")
_SAFE_ID = re.compile(r"^[a-z][a-z0-9_]{0,40}$")      # 파일 경로로 쓰이므로 경로 문자를 막는다


def _path(pid: str) -> Path:
    if not _SAFE_ID.match(pid or ""):
        raise KeyError(f"잘못된 템플릿 id: {pid!r}")
    return PRESETS / f"{pid}.json"

# (id) -> 최신 저장판 JSON 또는 None, () -> 저장소에만 있는 id들
_overlay_get: Callable[[str], str | None] | None = None
_overlay_ids: Callable[[], list[str]] | None = None


def set_overlay(get: Callable[[str], str | None] | None, ids: Callable[[], list[str]] | None) -> None:
    global _overlay_get, _overlay_ids
    _overlay_get, _overlay_ids = get, ids


def builtin_ids() -> list[str]:
    return sorted(p.stem for p in PRESETS.glob("*.json") if not p.name.startswith("."))


def load_builtin(pid: str) -> RulePreset:
    path = _path(pid)
    if not path.exists():
        raise KeyError(f"없는 기본 프리셋: {pid}")
    return RulePreset.model_validate_json(path.read_text(encoding="utf-8"))


def builtin_sha(pid: str) -> str:
    """저장소 기본판 파일 내용 해시(없으면 빈 문자열)."""
    import hashlib

    try:
        path = _path(pid)
    except KeyError:
        return ""
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16] if path.exists() else ""


def list_presets() -> list[str]:
    ids = set(builtin_ids())
    if _overlay_ids:
        ids |= set(_overlay_ids())
    return sorted(ids)


def load_preset(pid: str) -> RulePreset:
    path = _path(pid)
    if _overlay_get:
        body = _overlay_get(pid)
        if body is not None:
            return RulePreset.model_validate_json(body)
    if not path.exists():
        raise KeyError(f"없는 사업 프리셋: {pid} (가능: {', '.join(list_presets())})")
    return RulePreset.model_validate_json(path.read_text(encoding="utf-8"))
