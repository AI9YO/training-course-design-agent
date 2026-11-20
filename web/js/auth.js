// 담당자별 권한 분리(화면 쪽). 로그인에서 고른 이름·역할을 이 브라우저에 저장하고,
// 권한이 없는 버튼은 잠근다. 실제 차단은 서버(app/api/auth.py · app/core/roles.py)가 X-Role 헤더로 한다.
// 처음 접속할 때 고른 역할 하나를 실제 화면(/)과 둘러보기(/demo)가 함께 쓴다. 화면을 오가도 다시 묻지 않는다.
// 둘러보기는 역할을 고르지 않아도 제한 없이 볼 수 있고, '역할 체험'으로 골라 볼 수 있다.
import { MODE } from './state.js';

const KEY_NAME = 'uca.operator';
const KEY_ROLE = 'uca.role';
const OLD_DEMO_ROLE = 'uca.role.demo';   // 예전에 둘러보기만 따로 쓰던 키

// 예전 둘러보기 키에만 역할이 있으면 공통 키로 한 번 옮긴다.
try {
  const old = localStorage.getItem(OLD_DEMO_ROLE);
  if (old && !localStorage.getItem(KEY_ROLE)) localStorage.setItem(KEY_ROLE, old);
  localStorage.removeItem(OLD_DEMO_ROLE);
} catch { /* 저장 불가 환경 */ }

// 서버 역할표(/api/roles)를 받기 전·받지 못했을 때 쓰는 기본값
let catalog = {
  roles: [
    { id: 'staff', label: '실무자', desc: '서류·조건 입력, 편성표 생성·수정, 일차별 편성표, 학습 자료와 제출 서류 작성', perms: ['work'] },
    { id: 'reviewer', label: '검토자', desc: '규정 결정과 규정 확인 관문(2단계), 사업 템플릿 편집', perms: ['rules'] },
    { id: 'approver', label: '승인권자', desc: '버전 승인과 승인 취소(6단계)', perms: ['approve'] },
  ],
  perms: { work: '작업', rules: '규정 확인', approve: '승인' },
};
export function setCatalog(c) { if (c?.roles?.length) catalog = c; }
export const roleList = () => catalog.roles;

const get = (k) => { try { return localStorage.getItem(k) || ''; } catch { return ''; } };
/** 서버로 보낼 이름·역할(역할은 아직 안 골랐으면 빈 값) */
export const stored = () => ({ name: get(KEY_NAME), role: get(KEY_ROLE) });
export function session() {
  const role = catalog.roles.find((r) => r.id === get(KEY_ROLE));
  return { name: get(KEY_NAME), role: role ? role.id : '', label: role ? role.label : '', perms: role ? role.perms : [] };
}
export function signIn(name, role) {
  try { localStorage.setItem(KEY_NAME, name.trim()); localStorage.setItem(KEY_ROLE, role); } catch { /* 저장 불가 환경 */ }
}
export function signOut() {
  try { localStorage.removeItem(KEY_ROLE); } catch { /* 무시 */ }
}
/** 실제 화면은 역할을 골라야 시작한다. 둘러보기는 고르지 않아도 된다. */
export const loginRequired = () => MODE !== 'demo' && !session().role;
export const can = (perm) => session().perms.includes(perm);
/** 이 권한을 가진 역할 이름들 */
export const holders = (perm) => catalog.roles.filter((r) => r.perms.includes(perm)).map((r) => r.label).join('·');

// 단계 화면의 기본 권한. 규정·승인 화면은 버튼마다 data-perm으로 따로 표시한다.
const STEP_PERM = { rules: 'rules', approve: 'approve' };
// 권한 표시가 없어도 '작업'으로 보는 버튼(보기·이동·인쇄 버튼은 제외)
const ACT_SEL = 'button.btn:not(.link):not([data-preview]):not(#next):not(#tt-print), button.doc-del, button.doc-split, button#sample, button#skip, button[data-del], button[data-add]';

function lock(b, perm) {
  if (b.dataset.locked) return;
  b.dataset.locked = perm;
  b.dataset.lockPrev = JSON.stringify([b.disabled, b.getAttribute('title')]);   // 풀 때 원래 상태로 돌린다
  b.disabled = true;
  b.title = `${holders(perm)} 계정만 할 수 있어요`;
}

function unlock(b) {
  const [disabled, title] = (() => { try { return JSON.parse(b.dataset.lockPrev || '[false,null]'); } catch { return [false, null]; } })();
  b.disabled = disabled;
  if (title === null) b.removeAttribute('title'); else b.title = title;
  delete b.dataset.locked;
  delete b.dataset.lockPrev;
}

/**
 * 화면(root) 안에서 지금 계정이 할 수 없는 버튼을 잠근다. 화면이 다시 그려져도 유지한다.
 * step: 과정 단계 id(안내문에 씀) · perm: 표시 없는 버튼의 기본 권한(기본 '작업', 사업 템플릿 화면은 '규정 확인')
 */
export function applyLocks(root, step = '', perm = 'work') {
  root._locks?.disconnect();
  const s = session();
  // 역할을 바꾼 직후: 이전 역할의 감시자가 다시 그린 버튼을 이미 잠갔을 수 있다 → 지금 역할로 할 수 있는 잠금은 푼다
  root.querySelectorAll('[data-locked]').forEach((b) => {
    if (s.perms.includes(b.dataset.locked)) unlock(b);
  });
  root.querySelector('#screen > .perm-note, :scope > .perm-note')?.remove();
  if (!s.role) return;
  const run = () => {
    root.querySelectorAll('[data-perm]').forEach((b) => { if (!s.perms.includes(b.dataset.perm)) lock(b, b.dataset.perm); });
    if (!s.perms.includes(perm)) root.querySelectorAll(ACT_SEL).forEach((b) => { if (!b.dataset.perm) lock(b, perm); });
  };
  run();
  root._locks = new MutationObserver(run);
  root._locks.observe(root, { childList: true, subtree: true });
  const need = STEP_PERM[step] || (step ? perm : '');
  const target = root.querySelector('#screen') || root;
  if (need && !s.perms.includes(need) && !target.querySelector(':scope > .perm-note')) {
    const n = document.createElement('p');
    n.className = 'perm-note';
    n.setAttribute('role', 'note');
    n.innerHTML = `<svg class="ic sm" aria-hidden="true"><use href="/static/icons.svg#i-lock"/></svg><span><b>${s.label}</b> 계정은 이 화면을 볼 수만 있어요. 진행은 <b>${holders(need)}</b> 계정이 해요.</span>`;
    target.prepend(n);
  }
}
