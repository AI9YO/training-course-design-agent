# unified-curriculum-agent

4개 커리큘럼 에이전트 프로토타입(이익준 · joupark · 박지수 · 신예은)을 기능 투표 결과에 따라 하나로 합친 프로젝트.

- 설계서: [docs/설계서.md](docs/설계서.md)
- 상태: Phase 0(기반) 완료 2026-11-06 · 다음은 Phase 1 설계 루프 MVP

## 실행

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest -q          # mock 공급자로 전 구간 테스트
.venv/bin/uvicorn app.main:app --port 8765   # http://localhost:8765
```

| 주소 | 용도 |
|---|---|
| http://localhost:8765/ | **실제 작동** — 공고를 붙여 넣으면 Claude Code 헤드리스(`claude -p`)가 규정을 뽑고 코드가 검사. 공고 1건 약 1분 |
| http://localhost:8765/demo | **시연용** — AI를 부르지 않고 가상 공고의 미리 저장한 응답으로 즉시 동작 |

- API 키를 읽거나 저장하지 않는다. 실제 작동에는 이 계정에 Claude Code 설치·로그인이 필요하다(상단 바에 상태 표시).
- 원장(`data/app.db`의 `llm_calls`)의 금액은 헤드리스가 알려 주는 **환산 비용**이며 실제 청구액이 아니다.
  상한: `UCA_PROJECT_BUDGET`(기본 20), `UCA_RUN_BUDGET`(기본 5) USD. 시연용 호출은 `demo`, 실제는 `live` 과정으로 따로 쌓인다.
- 코드를 바꾼 뒤에는 서버를 껐다 켜야 반영된다(`--reload`를 붙이면 자동).

## 구조 (Phase 0)

| 경로 | 내용 |
|---|---|
| `app/core/` | LLM 없는 순수 로직 — 공통 모델, 규칙 엔진(신예은 rule_check 이식), 프리셋 ⊕ 공고 병합, 근거 대조 |
| `app/core/rules/presets/` | 사업 프리셋 7종 (joupark 6 + 이익준 kdt_8), 전부 미검증 |
| `app/llm/` | Provider 인터페이스, `claude_cli`, `mock`, 원장 |
| `app/agents/notice_rules.py` | c4d 공고 규정 추출 (신예은 F1 프롬프트) |
| `app/services/rule_check.py` | 공고 → 추출 → 병합 → 검사 |
| `web/` | 빌드 없는 ES 모듈 화면 — 단계 레일, ② 규정 확인, 근거 패널 |
| `scripts/convert_presets.py` | 원본 프로필 → 프리셋 변환 |
