"""변환된 사업 프리셋 읽기 (app/core/rules/presets/*.json)."""

from __future__ import annotations

from pathlib import Path

from app.core.models import RulePreset

PRESETS = Path(__file__).with_name("presets")


def list_presets() -> list[str]:
    return sorted(p.stem for p in PRESETS.glob("*.json"))


def load_preset(pid: str) -> RulePreset:
    path = PRESETS / f"{pid}.json"
    if not path.exists():
        raise KeyError(f"없는 사업 프리셋: {pid} (가능: {', '.join(list_presets())})")
    return RulePreset.model_validate_json(path.read_text(encoding="utf-8"))
