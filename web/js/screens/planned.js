// 아직 구현 전인 화면: 눌렀을 때 무엇을 하는 화면인지, 언제 붙는지, 지금 대신 할 수 있는 것을 보여 준다.
const PLANNED = {
  documents: {
    title: '① 서류', phase: 'Phase 1', ids: 'c2a · c2b', from: '박지수 F1·F2',
    does: ['공고문·심사기준·서식 파일 올리기 (HWP · HWPX · PDF · DOCX · TXT)', '본문 텍스트 자동 추출', '여러 서류가 합쳐진 공고를 서류별로 자동 분할하고, 채울 서식 고르기'],
    now: '② 규정 확인에서 공고 본문을 붙여 넣거나 .md·.txt 파일을 불러올 수 있어요.',
  },
  conditions: {
    title: '③ 조건·의도·평가 명단', phase: 'Phase 1', ids: 'c1a · c1b · [J]', from: '이익준 F1 · joupark F1 · 박지수 F4',
    does: ['총 훈련시간·기간·주당 일수·대상 등 과정 조건 입력과 실행 전 점검·예상 비용', '강사 설계 의도 입력 (생성에만 쓰고 검증에는 숨김)', '평가 명단: 기본 페르소나 4명 + 조건 추천 + 운영자 추가'],
  },
  generate: {
    title: '④ 생성·검증', phase: 'Phase 1', ids: 'c5a · c6a · c6d · c7a · c7f', from: '이익준 · 신예은 · 박지수',
    does: ['AI가 편성표 생성', '규정 검사(코드) + 페르소나 평가 + 심사위원 검토', '설계 판정(2축)과 문제 지도'],
    now: '② 규정 확인에서 편성표 JSON을 불러와 규정 검사만 해 볼 수 있어요.',
  },
  revise: {
    title: '⑤ 수정', phase: 'Phase 1', ids: 'c8a · c8d · c8e · [F]', from: '이익준 · 박지수 · joupark',
    does: ['객관 문제는 자동 재시도, 애매한 문제는 운영자 검증', '자연어로 부분 수정 지시', '에이전트 토론 합의안 확인 (Phase 2)'],
  },
  approve: {
    title: '⑥ 승인', phase: 'Phase 1', ids: 'p4 사람 관문', from: '신예은 단계 게이팅',
    does: ['검사·판정 결과를 확인하고 버전 확정', '승인 기록(누가·언제·무엇을) 남기기'],
  },
  experience: {
    title: '⑦ 체험', phase: 'Phase 3', ids: 'c6b · c6c · c9c', from: 'joupark 학습 플레이어',
    does: ['학생 에이전트가 실제로 학습해 막히는 곳 측정', '예측(페르소나 평가) vs 실측 대조표', '학습자용 플레이어'],
  },
  exports: {
    title: '⑧ 제출 서류', phase: 'Phase 2', ids: 'c10a · c10b · c10c', from: '박지수 · 이익준 · 신예은',
    does: ['기관 서식(HWPX·DOCX) 그대로 채우기', '신청서·운영계획서·제안서·PPT 초안', '[확인 필요] 목록을 제출 전 한 화면에서 확인'],
    now: '엑셀·CSV 내보내기(c10c)는 Phase 1에 먼저 붙어요.',
  },
  console: {
    title: '운영자 콘솔', phase: 'Phase 1', ids: 'c11a', from: 'joupark F12',
    does: ['과정 카드 목록: 사업 유형 · 현재 단계 · 최근 판정 · 대기 중인 관문', '과정별 버전 타임라인, 규정 검사, 승인 기록', '"지금 무엇을 결정해야 하나" 중심'],
    note: '과정·버전을 저장하는 저장소가 Phase 1에 붙어야 열 수 있어요. 지금은 검사 결과가 저장되지 않아요.',
  },
  library: {
    title: '나의 자료실', phase: 'Phase 1', ids: 'c11b', from: '박지수 F10',
    does: ['만든 산출물을 생성안 · 수정안 · 검증 반영안으로 보기', '이어서 검증·수정, 다른 과정으로 가져오기', '운영자 콘솔과 같은 데이터의 다른 보기'],
    note: '과정·버전 저장소가 Phase 1에 붙어야 열 수 있어요.',
  },
};

export const PLANNED_IDS = Object.keys(PLANNED);

export function renderPlanned(id, el, go) {
  const p = PLANNED[id];
  el.innerHTML = `
    <section class="card">
      <div class="row" style="justify-content:space-between">
        <h2>${p.title}</h2><span class="b warn">준비 중 · ${p.phase}</span>
      </div>
      <p class="muted small">아직 만들지 않은 화면이에요. 설계서 기능 ${p.ids} · 원본 ${p.from}</p>
      <h3 style="margin:16px 0 6px;font-size:15px">이 화면에서 할 일</h3>
      <ul style="margin:0;padding-left:20px">${p.does.map((d) => `<li>${d}</li>`).join('')}</ul>
      ${p.note ? `<p class="small" style="margin-top:12px">${p.note}</p>` : ''}
      <div class="row" style="margin-top:16px">
        ${p.now ? `<span class="small">${p.now}</span>` : ''}
        <button class="btn primary" id="go-rules">② 규정 확인으로 가기</button>
      </div>
    </section>`;
  el.querySelector('#go-rules').onclick = () => go('rules');
}
