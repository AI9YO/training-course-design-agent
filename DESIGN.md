---
name: 훈련과정 설계 에이전트
description: 공고 분석부터 편성표 검증·제출 서류까지. 쪽빛·먹·명주·실마리 노랑으로 짠 차분한 업무 도구.
colors:
  jjokbit: "#2B55C8"
  jjokbit-hover: "#2448AD"
  jjokbit-deep: "#1D3B8F"
  jjokbit-soft: "#EEF2FC"
  meok: "#11151D"
  meok-body: "#3C4555"
  meok-subtle: "#6B7484"
  myeongju: "#F7F5F0"
  text-paper: "#1E2129"
  silmari: "#FFE27A"
  silmari-soft: "#FFF1BC"
  silmari-ink: "#7A5C00"
  surface-app: "#F4F5F8"
  surface-card: "#FFFFFF"
  surface-inset: "#F8F9FB"
  surface-pressed: "#ECEEF2"
  border-subtle: "#E3E6EB"
  border-default: "#D5D9E0"
  border-strong: "#B9BFCA"
  status-pass: "#1D8653"
  status-pass-soft: "#E6F4EC"
  status-warn: "#C8372D"
  status-warn-soft: "#FCEBE9"
  status-fail: "#C8372D"
  status-fail-soft: "#FCEBE9"
typography:
  display:
    fontFamily: "Pretendard Variable, Pretendard, -apple-system, Apple SD Gothic Neo, Malgun Gothic, system-ui, sans-serif"
    fontSize: "clamp(2rem, 3.6vw, 3.25rem)"
    fontWeight: 800
    lineHeight: 1.16
    letterSpacing: "-0.035em"
  metric:
    fontFamily: "Pretendard Variable, Pretendard, system-ui, sans-serif"
    fontSize: "clamp(3.5rem, 8vw, 6rem)"
    fontWeight: 800
    lineHeight: 0.95
    letterSpacing: "-0.05em"
  headline:
    fontFamily: "Pretendard Variable, Pretendard, system-ui, sans-serif"
    fontSize: "clamp(1.75rem, 3.2vw, 2.5rem)"
    fontWeight: 800
    lineHeight: 1.22
    letterSpacing: "-0.03em"
  title:
    fontFamily: "Pretendard Variable, Pretendard, system-ui, sans-serif"
    fontSize: "1.25rem"
    fontWeight: 700
    lineHeight: 1.35
  body:
    fontFamily: "Pretendard Variable, Pretendard, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.6
  label:
    fontFamily: "Pretendard Variable, Pretendard, system-ui, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 700
    lineHeight: 1.2
rounded:
  sm: "6px"
  md: "8px"
  lg: "12px"
  xl: "16px"
  full: "999px"
spacing:
  space-1: "4px"
  space-2: "8px"
  space-3: "12px"
  space-4: "16px"
  space-5: "20px"
  space-6: "24px"
  space-7: "32px"
  space-8: "40px"
  space-9: "48px"
  space-10: "64px"
components:
  button-default:
    backgroundColor: "{colors.surface-card}"
    textColor: "{colors.meok}"
    rounded: "{rounded.md}"
    padding: "0 16px"
    height: "40px"
  button-default-hover:
    backgroundColor: "{colors.surface-inset}"
  button-primary:
    backgroundColor: "{colors.jjokbit}"
    textColor: "{colors.surface-card}"
    rounded: "{rounded.md}"
    padding: "0 16px"
    height: "40px"
  button-primary-hover:
    backgroundColor: "{colors.jjokbit-hover}"
  button-lg:
    rounded: "{rounded.md}"
    padding: "0 22px"
    height: "48px"
  source-tag-notice:
    backgroundColor: "{colors.silmari-soft}"
    textColor: "{colors.silmari-ink}"
    typography: "{typography.label}"
    rounded: "{rounded.sm}"
    padding: "3px 8px 3px 6px"
  source-tag-calc:
    backgroundColor: "{colors.jjokbit-soft}"
    textColor: "{colors.jjokbit}"
    typography: "{typography.label}"
    rounded: "{rounded.sm}"
    padding: "3px 8px 3px 6px"
  check-needed-chip:
    backgroundColor: "{colors.silmari-soft}"
    textColor: "{colors.silmari-ink}"
    typography: "{typography.label}"
    rounded: "{rounded.full}"
    padding: "3px 8px"
  card:
    backgroundColor: "{colors.surface-card}"
    rounded: "{rounded.lg}"
    padding: "24px"
  paper-sheet:
    backgroundColor: "{colors.surface-card}"
    textColor: "{colors.text-paper}"
    rounded: "{rounded.sm}"
---

# Design System: 훈련과정 설계 에이전트

이 문서는 실제로 배포된 코드(`web/styles/tokens.css`, `web/styles/components.css`, 소개 페이지 `web/styles/landing.css`·`web/js/landing.js`)를 기준으로 쓴 기록이다. 색·은유·이름의 근거는 `docs/브랜딩_계획.md`(2026-11-11 결정 갱신이 우선), 토큰 계층·글꼴·간격·모션 규칙의 근거는 `docs/디자인_고도화_설계.md` §4·§15에 있다. 두 문서와 코드가 어긋나는 곳은 코드 값을 적고 아래에 차이를 밝힌다.

## Overview

**Creative North Star: "짜임새 있는 서류철"**

공고 한 장이 근거가 붙은 제출 서류가 되기까지를 보여 주는 업무 도구다. 규정은 날실, 학습자는 씨실이고, 둘이 엮인 자리가 편성표의 칸이 된다. 화면은 차분하고 문서답다. 들뜬 AI 느낌(네온·글로우·장식 그라데이션), 사람 일러스트, 3D, AI 로봇 그림은 쓰지 않는다(브랜딩 계획 §1·§4.3).

앱 화면은 차가운 회색 바탕 위 흰 카드와 쪽빛 강조로 정보를 빽빽하게 담는다. 문서와 소개 페이지는 명주 종이 바탕에 먹 글자를 쓰고, 흰색은 그 위에 놓인 카드·종이에만 쓴다. 색은 뜻을 가진다. 쪽빛은 행동과 현재 위치, 상태색은 판정, 실마리 노랑은 근거와 [확인 필요]뿐이다.

토큰은 3계층(기본값 → 의미 → 컴포넌트)이다. 화면 코드는 의미·컴포넌트 토큰만 쓰고, 다크 모드는 의미 계층만 다시 잇는다.

**Key Characteristics:**
- 명주 종이 바탕 + 먹 글자 + 쪽빛 행동색, 흰색은 종이·카드에만
- 실마리 노랑은 근거·확인 필요 표시 전용
- 판정은 상태색 칸과 글자를 함께 쓴다(색만으로 뜻을 전하지 않음)
- 정보 카드는 그림자 없이 경계선·간격으로 나눈다
- 직조 은유(날실 레일, 씨실 진행 막대, 엮인 실 그림)가 진행과 연결을 보여 준다
- 움직임은 위치·크기·투명도만, 목적이 있을 때만

## Colors

전통 직물 이름을 가진 네 색(쪽빛·먹·명주·실마리 노랑)과, 브랜드 색과 섞지 않는 상태색 한 벌이다.

### Primary
- **쪽빛** (jjokbit): 주 버튼, 현재 단계, 링크, 날실, 초점 고리(`--ring`, 쪽빛 35%). 다크에서는 `--indigo-400`(#7FA2FF)으로 밝힌다. 소개 페이지 h1의 강조 구절도 쪽빛 글자다.
- **쪽빛 진** (jjokbit-deep): 진한 강조 글자, 베틀의 규정 이름, 소개 페이지 마지막 권유 구획의 바탕(`--indigo-700`).
- **쪽빛 옅음** (jjokbit-soft): 계산 출처 태그, 선택된 탭·단계 바탕, 서류 카드 아이콘 칸.
- **시간 막대 3단**: 소개 페이지 편성 시간 막대는 쪽빛 한 줄기를 밝기로 나눈다(이론 `--indigo-200`, 실습 `--accent`, 프로젝트 `--indigo-700`). 새 색을 만들지 않는다.

### Secondary
- **실마리 노랑** (silmari, `--clue`): 단서·근거. 형광펜, 원문 대조가 맞은 인용, [확인 필요] 칩·배지(`.b.clue`), 검증 지도의 근거 칸. 다크에서는 `--clue-400`(#E8C547). 소개 페이지에서 노랑이 나오는 자리는 여기까지다: 규정 문장 형광펜, 검증 지도 근거 칸과 그 칸에서 원문 카드로 내려오는 노란 실(`--clue-400`), 인용 속 표시, [확인 필요] 칩·서류 카드 표시, 원칙 "모르면 빈칸" 아이콘 테, 승인 도장에서 한 번 퍼지는 고리 하나.
- **실마리 옅음 / 실마리 먹** (silmari-soft / silmari-ink): 노란 칩의 바탕과 글자. 다크에서 #3A3218 / #F2D772.

### Neutral
- **먹** (meok, `--text-strong`): 제목과 강한 글자, 씨실. 다크에서 #F1EEE7.
- **먹 본문 / 먹 옅음** (meok-body / meok-subtle): 본문, 보조 글자.
- **명주** (myeongju, `--surface-paper`): 서류·초안 종이, 소개 페이지 바탕. 공용 다크 값은 #221F19.
- **종이 글자** (text-paper): 종이 위 글자.
- **앱 바탕 / 카드 / 안쪽 칸 / 눌림** (surface-app / surface-card / surface-inset / surface-pressed): 앱 화면의 표면 4단계.
- **경계선 3단계** (border-subtle / default / strong): 카드 테두리, 칸 테두리, 마우스 올림 테두리.

### Status
- **통과·경고·위반** (status-pass / warn / fail, 각 soft 바탕): 판정 칸과 배지. 경고는 위반과 같은 빨강 계열이다(경고 상자, 주의 줄, 막힘·불일치 배지, 오래 걸리는 작업). 미검증은 회색(`--status-unverified`). 브랜드 색과 섞지 않는다.
- **색 세 갈래 (2026-11-17 결정)**: 경고 = 빨강, 근거·[확인 필요] = 실마리 노랑, 관문·사람 결정 대기·안내 = 쪽빛(`.b.gate`, `.kpi.gate`, 결정 바 관문, 둘러보기 띠, 소개 페이지 관문 점·칩·"사람 확인"). 문제 지도의 표시는 이제 "빨간 줄"(`tr.risk`)이다. 팀 결정 c7c의 "노란 줄"을 대신한다.

### Named Rules
**The 실마리 Rule.** 노랑(`--clue` 계열)은 "근거·확인 필요"라는 뜻에만 쓴다. 강조, 장식, 버튼, 제목 밑줄에는 쓰지 않는다. 무너지면 노란 표시가 경고처럼 읽혀 신호가 약해진다.

**The White-Is-Paper Rule.** 소개·문서 화면의 바탕은 명주(`--surface-paper`)이고, 흰색(`--surface-1`)은 그 위에 놓인 카드·종이에만 쓴다. 구획을 바탕색으로 나눌 때는 명주에 먹을 아주 약하게 섞는다(`color-mix(in srgb, var(--surface-paper) 95%, var(--text-strong))`). 노란 띠로 나누지 않는다.

**The Color-Plus-Words Rule.** 상태색은 언제나 글자나 아이콘과 함께 나온다. 출처 태그는 새 색을 만들지 않고 채움·테두리로 구분한다(계산=쪽빛 채움, AI=먹 점선, 공고 원문=노랑 채움, 운영자=회색).

## Typography

**Display Font:** Pretendard Variable (자가 호스팅 동적 서브셋, 실패 시 Apple SD Gothic Neo·Malgun Gothic·system-ui)
**Body Font:** Pretendard Variable
**Label/Mono Font:** `--font-mono` = ui-monospace, SF Mono, JetBrains Mono, Menlo, Consolas (서식 이름표·코드)

**Character:** 한 글꼴로 제목부터 표까지 쓴다. 제목은 무겁고(700~800) 자간을 좁혀 단단하게, 본문은 넉넉한 줄높이로 차분하게.

### Hierarchy
- **Metric** (800, clamp 3.5rem~6rem, 0.95, 자간 -0.05em, tabular-nums): 소개 페이지 장면마다 하나뿐인 큰 숫자(1장·4개·920시간·16칸·v2·5종). 단위는 0.32em 쪽빛 글자로 붙인다. 장면이 바뀔 때 0부터 세어 올라간다(750ms, 한 번).
- **Display** (800, clamp 2rem~3.25rem, 1.16, 자간 -0.035em): 소개 페이지 아래쪽 구획 제목(여덟 단계·원칙·질문·마지막 권유). 앱의 핵심 숫자는 `--fs-display`(2.125rem, 700).
- **Headline** (800, clamp 1.75rem~2.5rem, 1.22, 자간 -0.03em): 소개 장면의 한 줄 제목. 860px 이하에서 `--fs-title1`. 앱 화면 제목은 `--fs-title1`(1.625rem).
- **Title** (700, 1.25rem, 1.35): 카드 제목(`--fs-title2`), 작은 제목은 `--fs-title3`(1.0625rem). 소개 첫 화면 h1도 이 크기(800, 먹 본문색)로 조용히 둔다. 첫 화면의 주인공은 h1이 아니라 큰 숫자와 무대다.
- **Body** (400, 1rem, 1.6): 본문. 소개 장면 밑줄 설명(`.sub`)은 1rem 600 먹 옅음 + 쪽빛 아이콘 한 줄이다.
- **Label** (700, 0.75rem): 배지·출처 태그·칩. 보조 글은 `--fs-cap`(0.8125rem).

### Named Rules
**The Tabular Rule.** 숫자는 `font-variant-numeric: tabular-nums`가 기본이다(body에 걸려 있음).

**The Keep-All Rule.** 한국어는 `word-break: keep-all`, 제목은 `text-wrap: balance`로 어절이 끊기지 않게 한다.

**The One-Number Scene Rule.** 소개 장면의 글은 큰 숫자 하나 + 제목 한 줄 + 짧은 밑줄 하나뿐이다. 문단은 두지 않는다. 설명은 무대 그림이 한다.

## Layout

간격은 4px 배수(`--space-1..10` = 4·8·12·16·20·24·32·40·48·64). 앱 내용 최대 폭은 1200px(`--content-max`), 상단 바 56px, 왼쪽 레일 248px(접으면 68px), 서랍 380px. 쌓임 순서는 과정 바 25, 상단 바 30, 서랍 40, 토스트 50, 대화상자 60.

소개 페이지는 1180px 폭(좁은 글은 820px), 좌우 여백 24px(680px 이하 16px, 안전 영역 반영). 구획 세로 여백 clamp(80px, 11vw, 128px). 첫 화면은 고정 장면 스크롤리텔링이다. `.story`가 660vh(860px 이하 720vh) 높이를 차지하고, 그 안의 `.story-pin`(최대 1280px)이 상단 바(64px) 아래에 붙은 채 왼쪽 글(0.78fr)과 오른쪽 무대(1.22fr) 두 칸을 보여 준다. 장면 글 여섯은 한 칸에 겹쳐 두고 지금 장면만 보인다.

860px 이하에서는 무대가 위(최대 48svh), 글이 아래인 한 칸으로 같은 방식으로 고정한다. 장면 제목은 `--fs-title1`, h1과 밑줄은 `--fs-sm`으로 줄인다. 무대 글자는 휴대폰에서도 읽히게 하한을 둔다(작은 글자 max(11px, 2.4cqi), 카드 제목 max(12px, 3.4cqi)). 검증 지도 칸은 높이 50%로 낮춰 원문 카드 자리를 만들고, 서류 부채꼴은 카드 25%·벌림 `--spread` 15cqi로 좁힌다. 주 버튼은 44px 높이를 지킨다.

여덟 단계는 실 한 가닥 위 8칸(1024px 이하 4칸, 실 숨김; 680px 이하 2칸), 원칙은 4칸(1024px 이하 2칸, 680px 이하 1칸)이다.

**The Container-Unit Stage Rule.** 소개 페이지 무대(`.stage`)는 정사각이며 `container-type: inline-size`다. 안의 모든 크기·간격은 `cqi` 단위라서 화면이 줄어도 장면의 비율이 그대로다(좁은 화면의 글자 하한만 예외). 무대 최대 크기는 min(660px, 100svh − 150px).

중단점: 1599px(브랜드 부제 숨김), 1280px, 1024px, 860px(소개 장면 한 칸), 768px(상단 바 아이콘화), 680px, 480px.

## Elevation & Depth

앱 정보 영역은 평평하다. `.card`는 그림자 없이 1px 경계선과 간격으로 나눈다. 그림자는 떠 있는 것에만 쓴다(결정 바·고정 하단 바 `--shadow-2`, 대화상자 `--shadow-3`). 다크 모드는 그림자 대신 표면 밝기 단계로 층을 나누며 `--shadow-1`은 없음, `--shadow-2`는 1px 테두리가 된다.

소개 페이지 무대의 종이는 예외로 실제로 떠 있다. 공고·서류 종이는 paper-lift, 규정 카드(`0 16px 32px -16px rgba(17,21,29,.35)`)와 원문 인용 카드(`0 22px 44px -20px rgba(17,21,29,.45)`)는 더 들린 같은 계열 그림자로 책상 위 서류처럼 보인다. 여덟 단계의 점에도 작은 처진 그림자(`0 10px 24px -12px rgba(17,21,29,.4)`)가 있다. 모두 아래로 처진 부드러운 그림자이며 단단한 오프셋 그림자는 없다.

### Shadow Vocabulary
- **shadow-1** (`0 1px 2px rgba(16,24,40,.04), 0 1px 3px rgba(16,24,40,.04)`): 접는 상자 등 가장 낮은 층.
- **shadow-2** (`0 2px 6px rgba(16,24,40,.06), 0 10px 24px rgba(16,24,40,.07)`): 고정 바, 과정 카드 마우스 올림.
- **shadow-3** (`0 12px 32px rgba(16,24,40,.14), 0 32px 64px rgba(16,24,40,.12)`): 대화상자·명령 팔레트.
- **paper-lift** (`0 1px 0 var(--border-subtle), 0 18px 40px -18px rgba(17,21,29,.28)`): 소개 페이지 서류 종이. 다크에서는 `0 0 0 1px var(--border-default), var(--shadow-3)`.

### Named Rules
**The Flat-Info Rule.** 정보를 담은 카드는 그림자를 갖지 않는다. 숫자 요약은 상자 대신 윗줄 3px 하나(상태색)로 표시한다.

## Shapes

부드럽지만 둥글지 않은 모서리다. 작은 요소·태그 6px(`--radius-sm`), 버튼·입력 8px(`--radius-md`), 카드 12px(`--radius-lg`), 대화상자 16px(`--radius-xl`), 칩·배지는 알약(`--radius-full`). 소개 페이지 서류 종이는 6px로 카드보다 각지게 해서 "종이"로 읽힌다. 테두리는 1px가 기본이고, 진행·연결은 선(4px 진행 막대, 2px 날실 레일)으로 보여 준다. 관문 단계는 이중 테(매듭)로 표시한다.

## Components

### Buttons
- **Shape:** 살짝 둥근 사각(8px), 높이 40px, 좌우 16px, 글자 600 `--fs-sm`.
- **Default:** 흰 카드 바탕, 기본 경계선, 먹 글자. 마우스 올림 시 안쪽 칸 바탕과 강한 경계선.
- **Primary:** 쪽빛 바탕·흰 글자. 마우스 올림 시 `--accent-hover`. 누르면 1px 내려간다(120ms).
- **Size:** `sm` 32px, `lg` 48px(좌우 22px, `--fs-body`).
- **Link / Danger:** 테두리 없는 쪽빛 글자 버튼, 위반색 테두리 버튼.
- **Focus:** 모든 요소에 2px 쪽빛 윤곽선, 간격 2px.

### Chips
- **상태 배지(`.b`):** 알약, 0.75rem 700, 앞에 6px 점. 상태색 글자 + soft 바탕.
- **출처 태그(`.src`):** 6px 모서리, 아이콘 13px + 글자. 계산=쪽빛 채움, AI=먹 점선 테두리, 공고 원문=노랑 채움, 운영자=회색 테두리.
- **[확인 필요] 칩:** 알약, 실마리 옅음 바탕 + 실마리 먹 글자. 소개 페이지 서류 카드·규정 관문 줄에 쓴다.

### Cards / Containers
- **Corner Style:** 12px.
- **Background:** 흰 카드(`--surface-1`), 안쪽 카드는 `--surface-2`.
- **Shadow Strategy:** 없음(Flat-Info Rule).
- **Border:** 1px `--border-subtle`.
- **Internal Padding:** 24px(`--space-6`).
- **접는 상자(`details.sec`):** 같은 카드 모양, 제목 줄 16px 20px, 오른쪽 화살표가 열리면 180도 돈다(240ms).

### Inputs / Fields
- **Style:** 라벨은 위에 700 `--fs-sm` 먹 글자, 칸 간격 8px.
- **Focus:** 공통 쪽빛 윤곽선.
- **Error:** 그 칸만 좌우 3px 한 번 흔들리고 위반색 테두리(240ms).

### Navigation
- **앱 상단 바:** 56px, 반투명 흰 바탕 + 흐림, 아래 경계선. 메뉴는 `--fs-sm` 500, 올림 시 눌림 바탕, 현재는 쪽빛 옅음 바탕 + 쪽빛 700.
- **날실 레일:** 단계 사이를 2px 선으로 잇는다. 끝낸 구간은 쪽빛, 남은 구간은 옅은 선, 관문은 이중 테.
- **소개 페이지 상단 바:** 64px 고정, 같은 반투명 흐림. 스크롤하면 아래 경계선이 나타난다. 1024px 이하에서 메뉴를 숨기고 680px 이하에서 주 버튼만 남긴다.
- **브랜드 표기:** 로고 없이 글자만(`.wordmark`, 1.0625rem 700). 이름은 서버 설정에서 받아 오며 기본값은 "훈련과정 설계 에이전트".

### 서류 종이 (Signature)
흰 종이, 6px 모서리, paper-lift 그림자, 종이 글자색. 소개 페이지 무대에서 공고·규정·인용·서류 다섯 장이 이 모양이다. 서식 이름표는 먹 바탕에 흰 고정폭 글자.

### 첫 화면 (소개 페이지)
첫 장면에서는 "공고 한 장이 제출 서류가 되기까지" 한 문장이 큰 제목(최대 3.25rem, "제출 서류"는 쪽빛 + 옅은 쪽빛 밑줄)이고 그 아래 안내 한 줄, 주 버튼 "예시로 둘러보기"와 "내 공고로 시작하기"만 둔다. "자동으로 보기"는 테 없는 보조 버튼이다. 장면 1부터 제목은 작은 머리글(1.25rem)로 물러난다. 같은 목적지로 가는 버튼은 페이지·가이드 어디서나 같은 이름을 쓴다.

### 고정 장면 무대 (Signature, 소개 페이지)
스크롤 위치가 장면을 직접 움직인다(scrub). `landing.js`의 `stageAt(p)`가 p(0~5.2)를 받아 smoothstep 구간 함수로 장면 값을 계산해 `.stage`의 CSS 변수(`--beam --ann --shift --hl --chips --morph --warp --weave --r0..3 --bar --mapin --fill --counts --quote --flip --stamp --stamps --spark --mapout --d0..4`, 첫 화면 등장 `--enter`)에 넣는다. 장면 시작점은 `SCENE_START = [0, .55, 1.7, 2.85, 3.9, 4.55]`. 변수 기본값은 마지막 장면이어서 자바스크립트가 없으면 무대는 완성 모습으로 멈추고 장면 글은 모두 차례로 보인다. 진행 막대는 씨실 6가닥(4px)이며 장면마다 지난 만큼 쪽빛으로 채워진다.

1. **공고**: 흰 공고 종이 위를 쪽빛 스캔 빛줄기가 위아래로 훑고(2.4s 왕복), 규정 문장에 실마리 형광펜이 칠해진다. 칠해지는 만큼 글자가 먹색으로 바뀌어 다크에서도 대비를 지킨다.
2. **규정**: 공고가 왼쪽으로 비켜나 작아지고, 규정 카드 넷이 튀어나와 쌓인다. 아래에 노란 운영자 확인 관문 줄.
3. **베틀**: 규정 카드가 세로 실(날실, 쪽빛 4가닥) 머리로 날아가 규정 이름이 되고, 학습자 4명(먹 원 아이콘)이 가로 실(씨실, 먹)로 줄마다 북(`.lp-shuttle`, 먹 알약 + 쪽빛 끝)에 실려 그어진다. 엮인 자리는 자바스크립트가 만든다: 한 칸 건너 가로 실이 세로 실 위로 지나가는 짧은 선을 바탕색 굵은 선(`--surface-paper`, 2.8)으로 먼저 깔고 덧그려, 북이 지나간 뒤에 나타난다. 아래 시간 막대는 184/376/360시간(20/40.9/39.1%)을 쌓고 70% 자리에 "프로젝트 30% 이상" 눈금을 세운다.
4. **검증 지도**: 4×4 칸이 대각선 물결로 터지듯 나타나고(칸마다 지연 `--t`), 위에 통과·주의·근거 개수 알약이 내려온다. 노란 근거 칸에서 실마리 노란 실(`.clue-line`)이 내려와 원문 인용 카드에 닿는다.
5. **승인**: 주의 칸이 뒤집혀 통과가 되고(개수도 14→15, 1→0), 위반색 테두리 도장(−12도)이 크게 떠 있다가 살짝 넘치며 쾅 찍힌다. 그 자리에서 실마리 노랑 고리(`.spark`) 하나가 한 번 퍼진다.
6. **서류**: 지도가 물러나고 서류 다섯 장이 가운데서 부채꼴로 펼쳐진다(`--spread`). 서식 이름표는 먹 바탕 고정폭 글자.

### 검증 지도 칸
4×4 칸, 8px 모서리. 통과=상태 통과 soft + 안쪽 2px 테, 주의=주의 soft(뒷면 통과), 근거 칸=실마리 노랑 채움 + 인용이 나오면 굵어지는 먹 테두리. 개수 알약은 상태색 soft 바탕 + 상태색 글자 + 아이콘. 운영자 승인은 위반색 1cqi 테두리 도장(−12도, 반투명 흰 바탕).

### 여덟 단계 실 (소개 페이지)
쪽빛 4px 실 한 가닥 위에 68px 원 점 여덟 개(680px 이하 56px). 점은 흰 바탕 + 쪽빛 3px 테 + 쪽빛 선 아이콘. 사람이 확인하는 관문 점은 실마리 옅음 바탕 + `--clue-400` 테 + 실마리 먹 아이콘이고, 오른쪽 위에 먹 원 자물쇠 표시가 붙는다. 화면에 들어오면 실이 1.4초에 걸쳐 그어지고 점이 110ms 간격으로 놓인다(한 번).

### 원칙 (소개 페이지)
카드 없이 씨실 한 줄(먹 3px)에 아이콘 넷이 꿰이고, 아이콘마다 위에서 날실 한 가닥(쪽빛 3px)이 내려온다. 아이콘은 60px 원, 흰 바탕 + 쪽빛 테. "모르면 빈칸"만 실마리 테(근거·확인 필요의 뜻). 구획 바탕은 명주에 먹을 5% 섞은 띠.

### 누가 하나요 (소개 페이지)
여덟 단계 실 바로 아래, 같은 8칸·같은 12px 간격 격자(1024px 이하 4칸 두 줄)에 두 줄을 놓는다. "지금까지"는 8칸을 다 차지하는 한 칸("여덟 단계 모두 사람이 직접"), "에이전트와"는 단계마다 한 칸: AI·코드가 하는 칸은 쪽빛 옅음, 공고 값으로 미리 채우는 칸은 쪽빛 점선 테, 관문은 여덟 단계 관문 점과 같은 실마리 옅음 + `--clue-400` 테. 줄인 시간 같은 숫자는 실측이 없어 넣지 않는다.

### 짧게 읽는 가이드 (소개 페이지 + `web/guide/`)
소개 페이지 `#guides`는 잡지 목차처럼 왼쪽에 대표 글 하나(큰 그림 + 큰 제목), 오른쪽에 나머지를 번호(02·03) 붙은 목록으로 둔다. 같은 카드 반복은 쓰지 않는다. 글마다 작은 그림(형광펜 줄 / 시간 막대와 30% 기준선 / [확인 필요] 표시)이 다르다. 글 페이지는 `landing.css` 머리·바닥·테마를 그대로 쓰고 `guide.css`로 820px 읽기 폭, 글보다 24px 넓은 그림 상자, 가는 선으로 나눈 "에이전트는 이 단계에서" 맺음, 둘러보기 권유, 다른 글 링크를 더한다. 글 속 숫자는 모두 `data/samples`의 가상 공고·예시 편성표에서 가져온다.

### 공유 카드
`web/og.png`(1200×630)는 명주 바탕 + 먹 제목(Pretendard) + 오른쪽에 날실 4·씨실 4가 번갈아 엮이고 한 칸만 실마리 노랑. 코드로 그린 그림이며 서비스 이름이 정해지면 다시 렌더링한다. `og:image`는 배포 주소가 정해지면 절대 주소로 바꿔야 한다.

### 모션
`--dur-fast` 120ms(누름), `--dur-in` 200ms(나타남), `--dur-base` 240ms(펼침), `--dur-slow` 320ms(큰 전환), 공통 감속 `--ease`. 위치·크기·투명도만 움직인다. 무한 반복은 작업 중 북(셔틀), 불러오기 뼈대, 소개 첫 장면의 스캔 빛줄기뿐이다. 소개 페이지의 저절로 도는 연출은 첫 화면 등장(약 2.6초, 공고가 기울어진 채 올라오고 형광펜이 한 번 칠해졌다 걷힘), 스캔 빛줄기, 장면이 바뀔 때의 숫자 세기 셋이다.

**The Scrub-Survives Rule.** 스크롤로 진행되는 장면은 사용자가 직접 움직이는 것이므로 `prefers-reduced-motion`에서도 진행 자체(투명도, 실 그어짐, 칸 채움, 개수 변화)는 그대로 둔다. 대신 이동·회전·크기 변화는 모두 마지막 자세로 고정하고, 칸 뒤집기는 앞뒷면 겹쳐 바꾸기(crossfade)로, 북과 축하 고리는 숨긴다. 저절로 도는 연출(첫 화면 등장, 스캔 빛줄기, 숫자 세기)과 여덟 단계·원칙의 그어짐 전환은 끄고 완성 상태로 보인다. 장면 글 전환은 200ms 투명도만 남긴다.

**발표 모드.** "자동으로 보기" 버튼(`#play`, 주소 끝 `#present`면 열자마자 시작)은 장면마다 대표 순간으로 1.7초 동안 천천히 미끄러져 2.3초 머문다. 휠·터치·키 입력이 오면 멈추고, 끝나면 주 버튼이 두 번 은은하게 고리를 낸다(`.lp-cue`). 동작 줄이기에서는 미끄러지지 않고 장면을 바로 건너뛰며 고리는 없다. 첫 화면에는 공고 종이 뒤로 옅은 날실 세 가닥이 미리 걸려 있다가 규정 장면으로 넘어가면 걷힌다. 장면이 바뀔 때는 앞 장면이 다 빠진 뒤 다음 장면이 들어와 그림이 겹치지 않는다.

## Do's and Don'ts

### Do:
- **Do** 화면 코드에서는 의미·컴포넌트 토큰(`--surface-*`, `--text-*`, `--accent`, `--status-*`, `--clue*`)만 쓴다. 기본값(`--gray-*`, `--indigo-*`)을 직접 쓰는 것은 노랑 위 먹 글자처럼 테마와 상관없이 고정해야 할 때뿐이다.
- **Do** 다크 모드는 의미 계층만 다시 잇는다. 앱과 소개 페이지 모두 따뜻한 먹색(`--ink-950` #15130F, `--ink-900` #1E1B16, `--ink-800` #2A2620) 바탕이다. 한 페이지만 다른 온도가 필요하면 그 페이지 루트 안에서 덮는다.
- **Do** 노랑 위 글자는 `--gray-1000` 먹색으로 고정해 다크에서도 대비를 지킨다.
- **Do** 강조 구절은 쪽빛 글자로 한다.
- **Do** 아이콘은 Lucide 선 아이콘 스프라이트(1.75 굵기)를 `<use>`로 쓰고, 글자나 `aria-label`과 함께 둔다.
- **Do** 소개 페이지에 새 클래스를 만들 때 `components.css`의 이름과 겹치지 않는지 확인한다. 겹쳐서 바꾼 적 있는 이름: `.notice`→`.ann`, `.verdict`→`.mapv`, `.thread`→`.lp-thread`, `.dot`→`.lp-dot`, `.shuttle`→`.lp-shuttle`, `.nudge`→`.lp-cue`. 새 이름이 애매하면 `lp-`를 앞에 붙인다.
- **Do** 동작 줄이기에서는 스크롤 진행은 살리고 움직임 모양만 멈춘다(Scrub-Survives Rule).
- **Do** 스크롤 장면 값은 CSS 변수 하나로 받고, 변수 기본값을 자바스크립트 없는 최종 상태로 둔다.

### Don't:
- **Don't** 실마리 노랑을 장식·강조·버튼에 쓰지 않는다.
- **Don't** 장식용 색 그라데이션, 글로우, 네온을 쓰지 않는다. 형광펜 채움과 승인 도장에서 한 번 퍼지는 노란 고리 하나는 근거 표시라서 예외다.
- **Don't** 사람 일러스트, 3D 이미지, AI 로봇 그림, 한지 질감 같은 장식 이미지를 쓰지 않는다.
- **Don't** 정보 카드에 그림자를 주지 않는다.
- **Don't** 상태색을 브랜드 색과 섞거나 색만으로 판정을 전하지 않는다.
- **Don't** 무한 장식 움직임, 폭죽, 페이지 전환 슬라이드, 3D 기울기, 자석 버튼, 화면을 흔드는 경고를 넣지 않는다.
- **Don't** 로고나 마크를 새로 그리지 않는다. 이름은 글자로만 표기한다.

### 문서와 코드의 차이 (코드 기준으로 기록함)
- 본문 크기: 설계 문서 §4.2는 15/24, 코드는 `--fs-body` 1rem(16px)·줄높이 1.6.
- `--dur-base`: 설계 문서 §4.6은 200ms, 코드는 240ms(나타남 200ms는 `--dur-in`).
- 다크 바탕: 브랜딩 계획 §4.1은 차가운 #151A22, 코드는 2026-11-17부터 따뜻한 먹색(#15130F, 명주 종이 #221F19)이다.
- 고정폭 글꼴: 문서는 JetBrains Mono 지정, 코드는 자가 호스팅 없이 시스템 고정폭 목록 안의 한 후보로만 둔다.
- 경고 색: 설계서의 "노란 줄"(c7c)과 앞선 주황 경고(`--amber-*`)는 2026-11-17에 빨강으로 바뀌었다. 관문은 쪽빛. `--amber-*` 기본값은 남아 있지만 의미 토큰은 쓰지 않는다.
- 서류 종이: 설계 문서 §4.7은 "흰 종이", 브랜딩 계획 §4.2는 "명주 종이 바탕". 코드는 명주 바탕 위에 흰 종이를 놓는 방식으로 둘을 함께 따른다.
