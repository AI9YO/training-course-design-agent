# 짜임 UI 재설계를 위한 UX 리서치

- 작성일: 2026-11-10
- 대상: "짜임" (직업훈련기관 운영 담당자용 AI 편성 도구) UI 재설계
- 방법: WebSearch로 1차 출처(NN/g, W3C WAI, GOV.UK, USWDS, KRDS, Carbon, Atlassian, Primer, Material, Fluent, Google PAIR, Microsoft HAX, web.dev)를 찾고, 핵심 페이지는 WebFetch로 직접 읽어 대조했다. 직접 본문을 확인한 출처는 `[본문 확인]`, 검색 요약·2차 자료로만 확인한 내용은 `[검색 요약]`, 1차 출처로 확인하지 못한 내용은 `[확인 필요]`로 표시했다.
- 원칙: 수치·인용은 출처에 있는 것만 적었다. 인용은 짧게 의역했다. 출처 버전(예: Carbon v10과 v11)마다 수치가 다르면 함께 적었다.

---

## 1. 장시간 작업·진행 표시 UX

1. **응답 시간 3단계 기준**: 0.1초는 즉시 반응으로 느끼고, 1초까지는 흐름이 끊기지 않으며, 10초를 넘으면 주의가 다른 데로 간다. 10초를 넘는 작업에는 진행 표시가 필요하다. [검색 요약] https://www.nngroup.com/articles/response-times-3-important-limits/ (영상 요약: https://www.nngroup.com/videos/3-response-time-limits-interaction-design/)
2. **지연 시간에 맞는 표시기 선택**: 1초 미만에는 표시기를 쓰지 않는다. 약 2~10초에는 무엇을 하는 중인지 적은 문구와 함께 스피너를 쓴다. 10초 이상에는 percent-done(진행률) 표시를 쓴다. 클릭 직후에는 버튼 상태 변경 같은 즉시 피드백을 준다. [본문 확인] https://www.nngroup.com/articles/progress-indicators/
3. **단계 수와 대략적 시간 표시**: "3/7단계"처럼 단계 수를 보여 주면 퍼센트가 없어도 남은 시간을 가늠할 수 있다. 10초가 넘는 작업은 "약 3분 남음"처럼 대략적인 시간을 보여 주고 여유 있게 잡는다. 90%까지 빨리 갔다가 멈추는 진행 막대는 피한다. 긴 작업에는 중단 수단을 준다. [본문 확인] https://www.nngroup.com/articles/progress-indicators/
4. **"Loading…" 정적 문구와 "다시 누르지 마세요" 경고는 쓰지 않는다**: 대신 첫 클릭이 접수되었음을 보여 준다. [본문 확인] https://www.nngroup.com/articles/progress-indicators/
5. **확정형과 불확정형 구분**: 진행을 측정할 수 없을 때만 불확정(indeterminate) 표시를 쓴다. 라벨은 한 줄로 짧게 쓰고, 진행 중에는 바꾸지 않는다. 텍스트는 막대 안이 아니라 가까이에 둔다. 짧은 작업의 기준은 현행 문서가 5초, v10 문서가 10초로 서로 다르다. [검색 요약] https://carbondesignsystem.com/components/progress-bar/usage/
6. **상태 변화는 보조기술에도 알린다**: 로딩 완료와 오류 상태를 스크린리더에 전달한다. 포커스를 옮기지 않는 상태 메시지는 WCAG 4.1.3(Status Messages)에 해당한다. [검색 요약] https://carbondesignsystem.com/components/loading/accessibility/ · https://www.w3.org/WAI/WCAG22/Understanding/status-messages.html
7. **백그라운드 작업과 부분 결과**: NN/g 진행 표시 글은 백그라운드 처리를 직접 다루지 않는다. `[확인 필요]` 백그라운드 작업 칩이나 부분 결과 노출에 관한 1차 지침은 찾지 못했다. 아래 "짜임 적용 결정"의 해당 항목은 1~6을 응용한 설계 판단이다.

## 2. 다단계 위저드·스테퍼·사람 승인 게이트

1. **위저드는 순서가 정해져 있고 뒤 단계가 앞 입력에 의존할 때 쓴다**: 초보자나 가끔 하는 작업에 맞고, 클릭이 늘고 통제권이 줄어드는 단점이 있다. [검색 요약] https://www.nngroup.com/articles/wizards/
2. **단계 표시기는 3단계 이상 선형 흐름에만 쓴다**: 단계 수가 입력에 따라 달라지는 흐름에는 쓰지 않는다. 라벨은 한 단어 수준으로 짧게 쓴다. 표시기 아래에 제목과 "3/5" 같은 위치를 함께 쓴다. 현재 단계에는 `aria-current`를 달고, 완료 상태는 숨김 텍스트로 알린다. USWDS는 표시기 자체를 내비게이션으로 쓰지 말라고 한다. [본문 확인] https://designsystem.digital.gov/components/step-indicator/
3. **잠긴 단계는 "아직 시작할 수 없음" 상태와 이유로 보여 준다**: GOV.UK 작업 목록 패턴은 선행 작업이 끝나야 하는 항목에 회색 "Cannot start yet" 태그를 붙인다. 잠긴 항목은 링크로 만들지 않는다. 스코틀랜드 정부 디자인 시스템은 상태 태그를 설명할 문구를 붙이라고 한다. 스크린리더 사용자가 비링크 항목을 잘 인지하는지는 GOV.UK도 추가 연구가 필요하다고 적었다. [검색 요약] https://design-system.service.gov.uk/patterns/complete-multiple-tasks/ · https://designsystem.gov.scot/patterns/task-list
4. **승인 게이트에서는 결과를 미리 알린다**: HAX 지침 16은 사용자 행동의 결과를 전달하라고 하고, 지침 9는 효율적으로 수정할 수 있게 하라고 한다. 승인 버튼 옆에 승인하면 무엇이 확정·잠기는지 적는다. [본문 확인] https://www.microsoft.com/en-us/haxtoolkit/library/
5. **USWDS와 짜임의 차이**: USWDS 표시기는 내비게이션이 아니지만, 짜임의 좌측 단계 레일은 작업 공간 이동 수단이다. 그래서 레일은 GOV.UK 작업 목록(이동 가능 + 상태 태그) 모델에 더 가깝게 설계한다. (설계 판단)

## 3. AI UX: 출처·신뢰도·AI 값과 계산 값 구분·검증과 수정

1. **HAX 18개 지침 중 직접 관련 항목**: 1(시스템이 무엇을 할 수 있는지), 2(얼마나 잘하는지), 9(효율적 수정), 11(왜 그렇게 했는지), 15(세분화된 피드백), 16(행동의 결과), 18(변경 사항 알림). [본문 확인] https://www.microsoft.com/en-us/haxtoolkit/library/
2. **인용은 해당 주장 바로 옆에, 본문과 시각적으로 구분해서 둔다**: 가능하면 근거가 있는 정확한 위치로 연결한다. 라벨은 "출처" 같은 일반어 대신 구체적으로 쓴다. 사람들은 인용 링크를 잘 누르지 않고, 인용이 많아 보이면 과신하기 쉽다. [본문 확인] https://www.nngroup.com/articles/explainable-ai/
3. **단계별 추론 설명으로 투명성을 흉내 내지 않는다**: 사후 합리화일 수 있으므로 출처와 한계를 제시한다. 1인칭이나 의인화 대신 "이 답은 다음 근거를 바탕으로 합니다" 같은 중립 표현을 쓴다. 한계 고지는 각주가 아니라 입력 위치 가까이에 둔다. [본문 확인] https://www.nngroup.com/articles/explainable-ai/
4. **신뢰도 표시 형식**: 범주형(높음·중간·낮음)을 쓸 때는 기준값과 각 범주에서 할 행동을 정한다. 신뢰도가 낮을 때는 N개 대안을 보여 판단을 유도한다. 숫자 %는 맥락 없이 쓰지 않는다. 신뢰도 표시가 결정을 바꾸지 않는다면 생략한다. [본문 확인] https://pair.withgoogle.com/chapter/explainability-trust/
5. **신뢰 보정**: 신뢰할 만한 곳은 신뢰하고 그렇지 않은 곳은 확인하게 만드는 것이 목표다. 데이터가 부족하면 사용자 판단이 필요하다고 명시한다. 위험도가 높은 결정에는 "무엇"과 함께 "왜"를 준다. [본문 확인] https://pair.withgoogle.com/chapter/explainability-trust/
6. **AI 값과 코드 계산 값을 시각적으로 구분하는 표준 패턴은 확인하지 못했다** `[확인 필요]`: 1차 출처 중 이를 명시한 지침은 찾지 못했다. 짜임의 "숫자는 코드가 계산" 원칙과 PAIR의 데이터 출처 설명 권고(위 4~5)를 근거로 자체 규칙을 정한다.

## 4. 엔터프라이즈 데이터 테이블

1. **표가 지원할 네 가지 과업**: 조건에 맞는 레코드 찾기, 비교, 한 행 보기·편집·추가, 레코드에 대한 액션. [검색 요약] https://www.nngroup.com/articles/data-tables/
2. **밀도는 단계로 제공하고 헤더와 본문을 맞춘다**: Carbon 현행 문서는 행 높이 5단계(XL~XS)를 두고, 헤더와 본문의 행 높이를 섞지 말라고 한다. XL은 셀이 두 줄일 때만 쓴다. v10 문서의 높이는 compact 24px, short 32px, default 48px였다. [검색 요약] https://carbondesignsystem.com/components/data-table/usage/ · https://v10.carbondesignsystem.com/components/data-table/style
3. **확장 행**: 많은 정보를 좁은 공간에 담는 수단이다. 확장 아이콘은 선택 체크박스 왼쪽에 둔다. 모든 행을 한꺼번에 펼치면 장점이 사라진다. 확장 내용 로딩에는 스피너보다 스켈레톤을 쓴다. [검색 요약] https://carbondesignsystem.com/components/data-table/usage/
4. **숫자 열은 오른쪽 정렬**: 비교할 숫자는 셀 안에서 오른쪽으로 맞춘다. GOV.UK 매크로에서는 `format: "numeric"`을 쓴다. [검색 요약] https://design-system.service.gov.uk/components/table/
5. **sticky 헤더와 포커스 가림**: 고정 헤더·푸터는 포커스 요소를 가리는 대표 원인이다. `scroll-padding`이 충족 기법(C43)이다. [본문 확인] https://www.w3.org/WAI/WCAG22/Understanding/focus-not-obscured-minimum.html
6. **반응형 표** `[확인 필요]`: 좁은 화면에서 표를 카드로 바꾸는 것에 대한 1차 지침은 이번에 확인하지 못했다.

## 5. 사이드 패널·드로어와 모달, 점진적 노출

1. **본문과 동시에 봐야 하면 인라인(비모달) 드로어를 쓴다**: Fluent 2 기준이다. 오버레이 드로어는 뭔가를 거의 항상 가리므로 신중히 쓴다. 드로어 안의 다단계 작업은 2~3단계로 제한한다. 데이터 손실 위험이 있는 동작에는 확인을 둔다. [검색 요약] https://fluent2.microsoft.design/components/web/react/core/drawer/usage
2. **모달은 중요하고 짧고 명확한 작업에만 쓴다**: 모달 안에 위저드나 탭을 넣지 말고, 복잡한 작업은 사이드 패널이나 별도 페이지로 보낸다. [검색 요약] https://www.smashingmagazine.com/2026/03/modal-separate-page-ux-decision-tree/
3. **모달 포커스 관리**: 열 때 포커스를 내부로 옮긴다. 긴 내용이면 제목 같은 정적 요소에 `tabindex="-1"`을 주고 거기로 포커스한다. 되돌릴 수 없는 작업에서는 가장 덜 파괴적인 버튼에 초기 포커스를 둔다. Tab은 내부에서 순환하고, Esc로 닫는다. 닫으면 연 요소로 포커스를 되돌린다. [본문 확인] https://www.w3.org/WAI/ARIA/apg/patterns/dialog-modal/
4. **비모달 패널의 가림 문제**: 포커스를 가져가지도 가두지도 않는 오버레이가 포커스 요소를 덮으면 2.4.11 위반 위험이 있다. 사용자가 연 비모달 패널은 Esc로 닫아 가려진 요소를 드러낼 수 있으면 통과한다. [본문 확인] https://www.w3.org/WAI/WCAG22/Understanding/focus-not-obscured-minimum.html
5. **편집 드로어가 배경 클릭이나 Esc로 닫혀 입력이 사라지는 것은 대표적 실패다**: 미저장 변경이 있으면 닫기 전에 확인한다. [검색 요약] Fluent 2(위 1번 URL)

## 6. 대시보드·KPI 요약 카드·벤토 레이아웃

1. **대시보드는 한눈에 보고 행동하기 위한 단일 화면이다**: 자유 탐색용이 아니다. 운영형(시간 민감 모니터링)과 분석형을 구분한다. [본문 확인] https://www.nngroup.com/articles/dashboards-preattentive/
2. **양은 길이와 2D 위치로 표현한다**: 막대·선·산점도를 쓰고 막대는 정렬한다. 파이·도넛, 단순 대시보드의 트리맵, 원형 게이지, 3D 차트는 피한다. [본문 확인] 같은 URL
3. **색은 양 표현이 아니라 범주 보조 단서로 쓴다**: 모양, 테두리, 근접성과 함께 쓴다. [본문 확인] 같은 URL
4. **카드 개수와 벤토 레이아웃** `[확인 필요]`: NN/g 글에는 항목 수 지침이 없다. "벤토 그리드"는 시각 트렌드 용어이고, 1차 사용성 지침은 찾지 못했다. 카드 크기 차이가 중요도 차이로 읽힐 수 있다는 점은 설계 판단으로만 다룬다.

## 7. 커맨드 팔레트와 키보드 단축키

1. **문자 하나짜리 단축키는 끄거나 재지정할 수 있어야 한다**: 아니면 해당 컴포넌트에 포커스가 있을 때만 동작해야 한다(WCAG 2.1.4, A). 수정키(Ctrl·⌘·Alt) 조합은 적용 대상이 아니다. [검색 요약] https://www.w3.org/WAI/WCAG21/Understanding/character-key-shortcuts
2. **팔레트 결과 옆에 해당 단축키를 표시해 학습시킨다**: 팔레트를 유일한 실행 경로로 만들지 않는다. 결과가 없을 때도 빈 상태를 보여 준다. `?` 같은 키로 여는 단축키 목록을 둔다. [검색 요약, 실무 자료] https://developer.dynatrace.com/develop/guides/keyboard-shortcuts/plan-keyboard-shortcuts/ · https://knock.app/blog/how-to-design-great-keyboard-shortcuts
3. **브라우저·OS 기본 단축키와 충돌하지 않게 하고, 라벨은 플랫폼별로 표시한다**: 예를 들어 ⌘K와 Ctrl+K. [검색 요약, 실무 자료] https://gitlab.com/gitlab-org/gitlab/-/issues/468434
4. **한글 IME 조합 중 keydown은 무시한다**: `event.isComposing`과 `keyCode === 229`를 함께 확인해야 한다. 그렇지 않으면 조합 확정용 Enter가 제출로 처리될 수 있고, Safari에서 특히 그렇다. [검색 요약] https://developer.chrome.com/docs/modern-web-guidance/guides/forms/ime-safe-enter-submit · https://w3c.github.io/uievents/split/composition-events.html
5. **입력 필드에 포커스가 있을 때는 단일 문자 단축키를 꺼야 한다**: 위 1번과 4번에서 나오는 설계 판단이다.

## 8. 폼: 라벨·검증 시점·출처가 표시된 기본값·오류 문구

1. **placeholder를 라벨 대신 쓰지 않는다**: NN/g는 placeholder가 사용성에 득보다 실이 크다고 보고 7가지 이유를 든다. [검색 요약] https://www.nngroup.com/articles/form-design-placeholders/
2. **라벨은 입력 위에 둔다**: 이 근거는 Wroblewski(2008) 시선추적 연구 등 2차 자료다. `[확인 필요]` NN/g 원문에서 직접 확인하지는 못했다.
3. **인라인 검증은 필드 입력을 마친 뒤에 한다**: 아직 실수하지 않은 사용자에게 조기 오류를 보여 주지 않는다. 비밀번호처럼 규칙이 복잡한 입력은 예외로 입력 중 검증한다. [검색 요약] https://www.nngroup.com/articles/errors-forms-design-guidelines/ · https://www.nngroup.com/articles/hostile-error-messages/
4. **오류 문구는 무엇이 잘못됐고 어떻게 고치는지 적는다**: 라벨과 같은 말을 쓴다. 빈 값에는 "입력하세요" 같은 지시를, 규칙 위반에는 "35자 이하여야 합니다" 같은 설명을 쓴다. "유효하지 않음", "죄송", "오류가 발생했습니다" 같은 일반 문구는 쓰지 않는다. 오류가 나도 입력값을 지우지 않는다. 상단에는 오류 요약을 같은 문구로 둔다. [본문 확인] https://design-system.service.gov.uk/components/error-message/
5. **AI가 미리 채운 값에 출처를 표시하는 표준 패턴** `[확인 필요]`: 1차 지침은 찾지 못했다. NN/g의 "주장 옆 인용" 원칙(3장 2번)과 HAX 9(효율적 수정)를 폼 필드에 적용한다.

## 9. 빈 상태·B2B 온보딩·토스트/실행취소와 확인 대화상자

1. **빈 상태는 학습성을 높이고 핵심 작업으로 곧장 가는 통로가 된다**: 미설정 상태의 복잡한 앱에서 특히 그렇다. 로딩 중인데 "내용 없음"이라고 잘못 보여 주는 것은 실패 사례다. [검색 요약] https://www.nngroup.com/articles/empty-state-interface-design/
2. **되돌릴 수 있는 작업에는 확인 대화상자보다 실행취소가 낫다**: 확인 대화상자는 되돌릴 수 없는 심각한 작업에만 쓴다. 자주 쓰면 습관적으로 누르게 된다. 버튼은 "예/아니요" 대신 구체적 동사로 쓴다. 파괴적 버튼과 무해한 버튼을 나란히 두지 않는다. [검색 요약] https://www.nngroup.com/articles/confirmation-dialog/ · https://www.nngroup.com/articles/proximity-consequential-options/
3. **토스트 주의**: Primer는 토스트에 접근성 문제가 커서 권장하지 않는다. 토스트를 쓴다면 포커스를 뺏지 않고, 닫기 외의 상호작용 요소는 넣지 않는다. [검색 요약] https://primer.style/accessibility/toasts/
4. **자동으로 사라지는 알림**: Atlassian 자동 닫힘 flag는 8초 뒤 사라진다. 액션이나 링크가 있는 토스트는 자동으로 닫지 않는다(영국 ICDS). 시간 제한 콘텐츠에는 WCAG 2.2.1(Timing Adjustable)을 함께 검토한다. [검색 요약] https://atlassian.design/components/flag/auto-dismiss-flag · https://design.sis.gov.uk/components/toast · https://www.w3.org/WAI/WCAG22/Understanding/timing-adjustable.html
5. **실행취소 토스트와 3번 지침의 충돌**: 실행취소는 상호작용 요소다. 그래서 실행취소 토스트는 자동으로 닫지 않거나, 같은 동작을 다른 고정 위치(예: 작업 기록)에서도 할 수 있게 한다. (2~4번을 종합한 설계 판단)
6. **B2B 온보딩** `[확인 필요]`: 별도 1차 지침은 확인하지 못했다. PAIR의 "초기에 이점과 한계를 알린다" 권고(3장 5번)와 HAX 1·2를 대신 적용한다.

## 10. 접근성 (WCAG 2.2 등)

1. **2.4.11 Focus Not Obscured (Minimum, AA)**: 포커스 요소가 작성자 콘텐츠에 완전히 가려지면 안 된다. 고정 프로젝트 바, 결정 바, 토스트가 대표적 위험이다. `scroll-padding`으로 대응한다. [본문 확인] https://www.w3.org/WAI/WCAG22/Understanding/focus-not-obscured-minimum.html
2. **2.5.8 Target Size (Minimum, AA)**: 포인터 대상은 24×24 CSS px 이상이어야 한다. 더 작으면 충분한 간격이 있어야 예외가 된다. [검색 요약] https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html
3. **2.5.7 Dragging Movements (AA)**: 드래그로 하는 조작(예: 편성표 차시 이동)에는 클릭이나 버튼 같은 단일 포인터 대안을 둔다. [검색 요약] https://www.w3.org/WAI/WCAG22/Understanding/dragging-movements.html
4. **3.2.6 Consistent Help (A)**: 도움말을 제공한다면 모든 화면에서 같은 상대 위치에 둔다. 도움말 제공 자체가 의무는 아니다. [검색 요약] https://www.w3.org/WAI/WCAG22/Understanding/consistent-help.html · 개요: https://www.w3.org/WAI/standards-guidelines/wcag/new-in-22/
5. **대비**: 일반 텍스트는 4.5:1(1.4.3), UI 컴포넌트와 그래픽은 3:1(1.4.11)이 AA 기준이다. 두 테마 모두에서 측정한다. Material 다크 테마도 본문 4.5:1을 기준으로 든다. https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html · https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html
6. **동작 줄이기**: `prefers-reduced-motion: reduce`를 존중한다. CSS는 자동으로 반영되지만 JS 애니메이션은 `matchMedia`의 변경을 듣고 직접 멈춰야 한다. [검색 요약] https://web.dev/articles/prefers-reduced-motion
7. **드로어·대화상자 포커스**: 5장 3~4번을 따른다(APG).

## 11. 한국어 UI 타이포그래피와 UX 라이팅

1. **KRDS 기준값**: 본문 최소 16px이고, Pretendard GOV는 같은 px에서 작아 보이므로 기본 본문은 17px로 둔다. 행간은 150% 이상이며 px가 아닌 상대 단위로 지정한다. 굵기는 400·500·700 정도로 제한하고 본문 400, 제목 700을 쓴다. 제목과 본문의 크기 비율은 약 1.25~1.5배다. [본문 확인] https://www.krds.go.kr/html/site/style/style_03.html
2. **KRDS 크기 체계(PC)**: 본문·라벨은 19/17/15/13px이고 heading은 40/32/24/19/17/15px이다. 자간은 큰 display와 heading xlarge·large에서 1px, 나머지는 0이다. [본문 확인] 같은 URL. 참고로 한글 UI에서 흔히 쓰는 음수 자간(예: -0.01~-0.02em)은 1차 출처로 확인하지 못했다 `[확인 필요]`.
3. **Pretendard 사용법**: 동적 서브셋을 쓰면 페이지에 쓰인 글리프만 받는다. 가변 버전은 `"Pretendard Variable"`이고 공공 서비스용은 GOV다. 권장 CDN은 jsDelivr이며 예시는 버전 1.3.9로 고정되어 있다. README에는 시스템 폰트를 앞에 두는 스택과 Pretendard를 앞에 두는 스택이 모두 있다. 가독성 보정이 되어 있어 별도 자간·행간 조정이 필수는 아니다. [본문 확인] https://github.com/orioncactus/pretendard
4. **줄바꿈**: 한국어 조판은 단어 단위 줄바꿈(`keep-all`)을 선호하는 추세다. CSS WG 논의에서는 `:lang(ko) { word-break: keep-all; }`처럼 언어 범위를 한정하라고 권한다. 긴 URL이나 파일명이 넘치지 않도록 `overflow-wrap: anywhere` 계열을 함께 쓰는 것은 설계 판단이다. [검색 요약] https://lists.w3.org/Archives/Public/www-style/2012May/0095.html · https://developer.mozilla.org/docs/Web/CSS/Reference/Properties/word-break
5. **토스 글쓰기 원칙**: 토스는 기능하지 않는 단어를 걷어내는 "잡초 뽑기"를 하고, 담당자가 달라도 보이스톤을 하나로 맞추며, 과장보다 사용자 효용을 앞세운다. 컴포넌트 규칙으로는 CTA가 하나면 "~하기"를 쓰고, 다음 화면으로 갈 때는 "확인"이나 "다음"을 쓰며, 버튼이 두 개일 때 취소 대신 "닫기"나 "다음에"를 쓴다. [본문 확인] https://toss.im/tossfeed/article/uxwriter-interview
6. **해요체 통일**: 토스가 모든 문구를 해요체로 통일했다는 것은 언론 보도로만 확인되고, 위 토스 공식 인터뷰에는 명시되어 있지 않다. [검색 요약] https://ditoday.com/?p=151644
7. **오류 문구 어조**: GOV.UK는 "please"와 "sorry"를 쓰지 말라고 한다(8장 4번). 한국어 "죄송합니다"에 그대로 적용할지는 팀이 판단한다 `[확인 필요]`.

## 12. 다크 모드

1. **순수 검정 대신 짙은 회색 표면을 쓴다**: Material은 #121212를 기본 표면으로 권장한다. 짙은 회색이어야 그림자가 보이고 밝은 글자의 눈부심이 줄어든다. [검색 요약] https://m2.material.io/design/color/dark-theme
2. **높이(elevation)는 표면을 밝게 해서 표현한다**: 높을수록 밝게 한다. 다크에서는 그림자만으로 층위가 드러나지 않는다. [검색 요약] 같은 URL
3. **강조색은 채도를 낮춘다**: 어두운 배경에서 채도 높은 색은 떨려 보인다. 모든 높이의 표면에서 본문 4.5:1을 유지한다. [검색 요약] 같은 URL
4. 표면 단계별 hex 값(#1e1e1e 등)과 오버레이 비율은 커뮤니티 자료에서만 나온다 `[확인 필요]`. 토큰을 정할 때는 대비를 실측해서 결정한다.

## 13. 모션

1. **Carbon의 두 가지 모드**: productive는 버튼, 드롭다운, 표 렌더링 같은 효율 중심 마이크로 인터랙션에 쓰고 빠르다. expressive는 시스템 알림처럼 주목이 필요한 순간에 쓴다. [검색 요약] https://carbondesignsystem.com/elements/motion/overview/
2. **Carbon 지속시간 토큰**: fast-01 70ms, fast-02 110ms, moderate-01 150ms, moderate-02 240ms, slow-01 400ms, slow-02 700ms. 70~110ms는 버튼·토글·페이드에, 400ms는 큰 확장이나 중요한 알림에 쓴다. [검색 요약] https://carbondesignsystem.com/elements/motion/code/ · https://www.npmjs.com/package/@carbon/motion
3. **Carbon easing**: productive standard는 `cubic-bezier(0.2, 0, 0.38, 0.9)`, expressive standard는 `cubic-bezier(0.4, 0.14, 0.3, 1)`이다. 진입용과 퇴장용 곡선은 따로 있다. [검색 요약] 같은 URL
4. **Material 3 토큰**: 2차 자료끼리 값 범위가 충돌해(최대 600ms와 1000ms) 확정하지 못했다 `[확인 필요]`. https://m3.material.io/styles/motion/easing-and-duration/tokens-specs
5. **모션은 상태 변화를 설명할 때만 쓴다**: 반복 애니메이션은 1초 미만의 빠른 동작에서 산만하다(NN/g, 1장 2번). `prefers-reduced-motion` 설정에서는 이동과 확대 애니메이션을 페이드나 즉시 전환으로 바꾼다(10장 6번).

---

## 짜임 적용 결정

| 컴포넌트 | 적용할 지침 | 근거 출처 |
|---|---|---|
| 상단 바 / 도움말 위치 | 도움말 진입점은 모든 화면에서 같은 위치(상단 바 우측)에 둔다. 아이콘 버튼은 24×24px 이상으로 하고, 권장값은 32px 이상이다. | WCAG 3.2.6, 2.5.8 |
| sticky 프로젝트 바 (버전 선택, 실행 중 작업 칩) | 프로젝트 바와 결정 바 높이만큼 `scroll-padding-top`을 줘서 포커스가 가려지지 않게 한다. 작업 칩은 "검토 중 · 2/6단계 · 약 2분" 형식으로 쓰고, 상태 변화는 `role="status"`로 알린다. | WCAG 2.4.11·C43, NN/g 진행 표시, WCAG 4.1.3 |
| 좌측 단계 레일 (8단계, 게이트 포함) | GOV.UK 작업 목록처럼 각 단계에 상태 태그(완료·진행 중·확인 필요·시작할 수 없음)를 붙인다. 잠긴 단계는 링크로 만들지 않고 회색 처리하며, 잠긴 이유("규칙 확정 후 가능")를 함께 쓴다. 현재 단계에는 `aria-current="step"`을 단다. 라벨은 짧게 쓴다. | GOV.UK task list, USWDS step indicator |
| 결정 바 (한 문장 + 주 버튼 1개) | 주 버튼 라벨은 구체적 동사로 쓴다(예: "규칙 확정하기"). 승인 게이트에서는 승인 시 무엇이 잠기는지 한 줄로 알린다. 파괴적 보조 버튼은 주 버튼과 떨어뜨려 둔다. | HAX 16, NN/g 확인 대화상자·근접성, 토스 CTA 규칙 |
| 요약 벤토 (KPI) | 한 화면 안에 들어오게 한다. 수량은 숫자와 막대(길이)로 보여 주고 게이지·도넛은 쓰지 않는다. 색은 상태 보조 단서로만 쓰고 아이콘·텍스트와 함께 쓴다. 숫자 KPI에는 "코드 계산"을 표시한다. 카드 크기는 중요도를 기준으로만 다르게 한다. | NN/g 대시보드 |
| 접이식 상세 섹션 | 요약 다음에 상세를 두는 점진적 노출을 쓴다. 섹션 헤더는 `button[aria-expanded]`로 만들고, 접힌 상태에서도 오류 개수를 헤더에 보여 준다. | NN/g 대시보드(요약 우선), GOV.UK 오류 요약 |
| 우측 근거 드로어 | 본문과 같이 봐야 하므로 인라인(비모달) 드로어로 만든다. Esc로 닫고, 닫으면 연 요소로 포커스를 되돌린다. 근거는 AI 판단 옆에 구체적 라벨(예: "공고 3쪽 '훈련시간'")로 연결하고, 열면 해당 인용으로 이동한다. AI 판단 문구는 1인칭이 아닌 중립 표현으로 쓴다. | Fluent 2 drawer, APG dialog, WCAG 2.4.11, NN/g Explainable AI |
| AI 값·계산 값·[확인 필요] 표기 | 값 출처를 세 종류로 구분한다: AI 추출(근거 링크 필수), 코드 계산(계산 기준 툴팁), 미확인(`[확인 필요]` 태그 + 입력 유도). 신뢰도는 숫자 %보다 범주형(높음·확인 권장)을 쓰고, 범주마다 할 행동을 적는다. 낮은 신뢰도 항목은 대안을 함께 보여 준다. | PAIR Explainability+Trust, HAX 2·11, 3장 6번(자체 규칙) |
| 규칙 확인 폼 (AI가 미리 채운 값) | 라벨은 위에 두고 placeholder로 대신하지 않는다. AI가 채운 필드에는 출처 칩을 달고, 사용자가 수정하면 "직접 수정"으로 표시를 바꾼다. 검증은 blur 시점에 한다. 오류는 라벨과 같은 말로 쓰고 입력값을 지우지 않으며, 상단에 오류 요약을 둔다. | NN/g placeholder·오류 지침, GOV.UK error message, HAX 9 |
| 데이터 테이블 (규칙·편성표·검토 결과) | 행 밀도를 2~3단계로 두고 헤더와 맞춘다. 헤더는 sticky로 고정한다. 숫자 열(시간·차시·인원)은 오른쪽 정렬과 `font-variant-numeric: tabular-nums`(설계 판단)를 쓴다. 확장 행은 하나씩 열고 로딩에는 스켈레톤을 쓴다. 행 액션은 찾기·비교·단건 편집·액션 4과업을 기준으로 배치한다. | NN/g 데이터 테이블, Carbon data table, GOV.UK table |
| 편성표 편집 (드래그) | 드래그로 차시를 옮기는 기능에는 "위로/아래로 이동" 버튼이나 메뉴를 대안으로 둔다. | WCAG 2.5.7 |
| 커맨드 팔레트 (⌘K) | 표시는 플랫폼에 맞게 ⌘K / Ctrl+K로 한다. 결과 옆에 단축키를 보여 주고, 결과가 없을 때도 빈 상태를 띄운다. 최근 명령을 먼저 보여 준다. 모든 명령은 화면 UI로도 실행할 수 있어야 한다. IME 조합 중(`isComposing` 또는 `keyCode 229`)에는 Enter와 화살표를 무시한다. | 실무 자료(Dynatrace·Knock), Chrome IME 가이드 |
| 키보드 단축키 | 단일 문자 단축키는 입력 포커스가 없을 때만 동작하게 하고, 설정에서 끌 수 있게 한다. `?`로 단축키 목록을 연다. 브라우저 기본 단축키는 덮어쓰지 않는다. | WCAG 2.1.4 |
| 작업 타임라인 (AI 검토 2~4분) | 단계 목록(추출 → 생성 → 코드 검증 → 페르소나 4개 → 리뷰어)을 "n/N단계"로 보여 주고 대략적 남은 시간을 표시한다. 진행률이 앞서 달리다 멈추지 않게 한다. 중단 버튼을 둔다. 완료된 단계의 결과(예: 코드 검증 결과)는 먼저 열어볼 수 있게 한다. 다른 화면으로 이동해도 프로젝트 바 칩으로 계속 추적하고, 끝나면 status 알림을 준다. | NN/g 진행 표시·응답 시간, Carbon progress bar, WCAG 4.1.3 (부분 결과는 설계 판단) |
| 토스트 + 실행취소 | 되돌릴 수 있는 작업(수정안 적용·해제)은 확인 대화상자 없이 바로 실행하고 실행취소를 제공한다. 실행취소가 든 토스트는 자동으로 닫지 않거나 작업 기록에서도 되돌릴 수 있게 한다. 포커스는 뺏지 않는다. 중요한 오류는 토스트가 아니라 인라인으로 보여 준다. | NN/g 확인 대화상자, Primer toasts, ICDS toast, WCAG 2.2.1 |
| 확인 대화상자 (승인 확정·버전 삭제 등 되돌릴 수 없는 작업) | 되돌릴 수 없는 작업에만 쓴다. 버튼은 구체적 동사로 쓰고, 초기 포커스는 덜 파괴적인 버튼에 둔다. Esc로 닫고 연 요소로 포커스를 되돌린다. 네이티브 `<dialog>.showModal()` 사용을 검토한다. | NN/g 확인 대화상자, APG dialog |
| 빈 상태 | 무엇이 비어 있는지, 왜 비어 있는지, 다음에 할 일(주 버튼 1개)을 보여 준다. 로딩 중에는 빈 상태가 아니라 스켈레톤을 보여 준다. 첫 프로젝트 화면에서는 AI가 할 수 있는 것과 한계를 알린다. | NN/g 빈 상태, HAX 1·2, PAIR |
| 라이트/다크 테마 | 다크 표면은 #121212 수준의 짙은 회색에서 시작하고, 높을수록 밝게 한다. 강조색은 채도를 낮춘 별도 토큰을 쓴다. 두 테마 모두 텍스트 4.5:1, UI 경계 3:1을 실측한다. | Material dark theme, WCAG 1.4.3·1.4.11 |
| 타이포그래피 (Pretendard) | 동적 서브셋 Pretendard(공공기관 배포를 고려하면 GOV 검토)를 쓰고 jsDelivr에서 버전을 고정해 불러온다. 본문 16~17px, 행간 1.5 이상(단위 없는 값)을 쓴다. 굵기는 400·500·700으로 제한한다. 본문 자간은 0이다. `:lang(ko){word-break:keep-all}`를 쓰고 긴 토큰에는 `overflow-wrap`을 쓴다. | KRDS 타이포그래피, Pretendard README, CSS WG 논의 |
| UX 라이팅 | 해요체로 통일하고(팀 결정, 토스 사례 참고) 쓸모없는 단어를 걷어낸다. CTA는 "~하기"로 쓴다. 오류는 원인과 해결을 같이 쓰고 "유효하지 않음"이나 "오류 발생" 같은 일반 문구는 쓰지 않는다. AI 문구는 1인칭 대신 중립 표현으로 쓴다. | 토스 피드, GOV.UK error message, NN/g Explainable AI |
| 모션 | 마이크로 인터랙션은 70~150ms에 productive 곡선을 쓰고, 드로어와 패널은 약 240ms를 쓴다. 400ms 이상은 중요한 알림에만 쓴다. reduce 설정에서는 페이드나 즉시 전환으로 바꾸고, JS 애니메이션도 `matchMedia`로 끈다. | Carbon motion, web.dev prefers-reduced-motion |
| 학습자 플레이어 (읽기 + 퀴즈) | 퀴즈 오답 피드백에는 오류 문구 원칙(무엇이 틀렸고 어떻게 고치는지)을 응용한다. 버튼은 24px 이상으로 하고, 본문 행간은 1.5 이상으로 한다. | GOV.UK error message, WCAG 2.5.8, KRDS |

### 확인 필요 항목 요약
- 백그라운드 작업 UX와 부분 결과 노출에 관한 1차 지침 없음 (설계 판단으로 대체)
- AI 값과 계산 값을 시각적으로 구분하는 표준 없음 (자체 규칙)
- 벤토 레이아웃과 카드 개수에 관한 사용성 근거 없음
- 상단 라벨 배치의 NN/g 원문, 한글 음수 자간, Material 3 모션 토큰 값, 다크 표면 단계 hex 값
- 해요체 통일이 토스 공식 원칙인지 여부(언론 보도로만 확인)
- KRDS 단계 표시기 컴포넌트의 세부 규격(이번에 본문 확인 못 함)
