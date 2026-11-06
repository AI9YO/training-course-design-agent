"""화면 마크다운 변환기(web/js/md.js): 코드 블록 보존·이스케이프 (2026-11-06 플레이어에서 코드 블록이 깨진 문제)."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

MD = (Path(__file__).resolve().parents[1] / "web" / "js" / "md.js").as_uri()
NODE = shutil.which("node")

SAMPLE = """**예시**
```csharp
Console.Write("나이: ");
    int age = int.Parse(Console.ReadLine()); // **굵게 아님** `틱`
if (age < 20) { Console.WriteLine("<미성년>"); }
```
`$"...{변수}..."` 형태를 문자열 보간이라 해요.
1. 첫째
2. 둘째
- 목록 [확인 필요: 교사 이름]"""


def render(text: str, placeholders: bool = False) -> str:
    js = (f"import {{ renderMarkdown }} from {json.dumps(MD)};"
          f"process.stdout.write(renderMarkdown({json.dumps(text)}, {{ placeholders: {str(placeholders).lower()} }}));")
    r = subprocess.run([NODE, "--input-type=module", "-e", js], capture_output=True, text=True, check=True)
    return r.stdout


@pytest.mark.skipif(NODE is None, reason="node 없음")
def test_fenced_code_block_is_preserved_and_escaped():
    html = render(SAMPLE)
    assert '<pre class="code" data-lang="csharp"><code>' in html and "```" not in html
    block = html.split("<code>", 1)[1].split("</code></pre>", 1)[0]
    assert "\n    int age" in block                                  # 줄바꿈·들여쓰기 보존
    assert "&lt;미성년&gt;" in block and "<b>" not in block           # 이스케이프, 코드 안은 변환 안 함
    assert "<code>$&quot;...{변수}...&quot;</code>" in html          # 인라인 코드
    assert "<ol><li>첫째</li><li>둘째</li></ol>" in html
    assert '<mark class="ph">' not in html and '<mark class="ph">' in render(SAMPLE, placeholders=True)


@pytest.mark.skipif(NODE is None, reason="node 없음")
def test_script_injection_is_escaped():
    html = render('<img src=x onerror="alert(1)">\n```\n</code></pre><script>x</script>\n```')
    assert "<img" not in html and "<script>" not in html
