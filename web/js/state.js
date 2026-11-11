export const STEPS = [
  { id: 'documents', t: '서류', s: '공고·서식 올리기' },
  { id: 'rules', t: '규정 확인', s: '프리셋과 공고 대조', gate: true },
  { id: 'conditions', t: '조건·의도·명단', s: '과정 조건' },
  { id: 'generate', t: '생성·검증', s: '편성표와 판정' },
  { id: 'revise', t: '수정', s: '자동 재시도·운영자 검증', gate: true },
  { id: 'approve', t: '승인', s: '버전 확정', gate: true },
  { id: 'experience', t: '학습 자료·체험', s: '자료·퀴즈' },
  { id: 'exports', t: '제출 서류', s: '내보내기' },
];
// 경로로 모드를 정한다: / = 실제 작동(Claude Code 헤드리스), /demo = 시연용 고정 응답
export const MODE = location.pathname.replace(/\/+$/, '').endsWith('/demo') ? 'demo' : 'live';
export const state = { labels: {}, claude: null, project: null, versionNo: null, poll: null };
