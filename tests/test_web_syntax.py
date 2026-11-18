"""화면 JS 문법 검사 — 깨진 ES 모듈이 커밋되지 않게(2026-11-06 실제로 한 번 깨진 채 커밋됨)."""

import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1] / "web" / "js"
NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="node 없음")
@pytest.mark.parametrize("path", sorted(p for p in WEB.rglob("*.js") if not p.name.startswith("._")), ids=lambda p: p.name)
def test_es_module_syntax(path):
    r = subprocess.run([NODE, "--input-type=module", "--check"], input=path.read_text(encoding="utf-8"),
                       capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stderr[-800:]
