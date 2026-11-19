// 내 차례 알림: 로그인한 역할이 처리해야 하는 과정을 모아 알려 준다.
// 서버가 과정마다 '다음 할 일'에 필요한 권한(next_action.perm)을 붙여 주고, 여기서 내 권한과 맞는 것만 고른다.
import { api, modeQ } from './api.js';
import { session } from './auth.js';
import { esc, icon, toast } from './ui.js';

/** 과정 목록에서 지금 계정 차례인 것만 */
export function mine(projects) {
  const s = session();
  if (!s.role) return [];
  return projects.filter((p) => !p.job && p.next_action?.perm && s.perms.includes(p.next_action.perm));
}

const href = (p) => `#/p/${p.id}/${p.next_action.step || 'documents'}`;

/** 계정 버튼의 건수 배지 */
export function drawBadge(n) {
  const b = document.getElementById('op-count');
  if (!b) return;
  b.hidden = !n;
  b.textContent = n > 9 ? '9+' : String(n);
  b.setAttribute('aria-label', `내 차례인 과정 ${n}건`);
}

/** 콘솔 맨 위 '내 차례' 목록(역할을 골랐을 때만) */
export function inboxCard(projects) {
  const s = session();
  if (!s.role) return '';
  const list = mine(projects);
  drawBadge(list.length);
  if (!list.length) {
    return `<section class="card inbox empty" aria-label="내 차례"><div class="inbox-head">${icon('bell')}<h2>내 차례</h2><span class="b info">${esc(s.label)}</span></div>
      <p class="small muted">지금 ${esc(s.label)}가 처리할 과정이 없어요. 차례가 오면 여기에 모아 보여 드려요.</p></section>`;
  }
  return `<section class="card inbox" aria-label="내 차례"><div class="inbox-head">${icon('bell')}<h2>내 차례 <span class="muted">${list.length}</span></h2><span class="b info">${esc(s.label)}</span></div>
    <ul class="inbox-list">${list.map((p) => `<li><a href="${esc(href(p))}">
      <span class="inbox-body"><b>${esc(p.title)}</b><span class="small muted">${esc(p.next_action.text)}</span></span>
      <span class="btn sm primary">${esc(p.next_action.cta || '열기')}${icon('arrow-right', 'sm')}</span></a></li>`).join('')}</ul></section>`;
}

/** 로그인 직후 한 번: 내 차례가 몇 건인지 알림으로 */
export async function announce() {
  const s = session();
  if (!s.role) { drawBadge(0); return; }
  try {
    const list = mine(await api(`/api/projects?${modeQ}`));
    drawBadge(list.length);
    toast(list.length ? `${s.label} 차례인 과정이 ${list.length}건 있어요. 운영자 콘솔 맨 위에서 확인하세요.` : `${s.label}로 로그인했어요. 지금 처리할 과정은 없어요.`);
  } catch { /* 알림은 못 띄워도 화면은 그대로 쓴다 */ }
}

/** 화면을 옮겨 다니는 동안 배지를 최신으로 */
export async function refreshBadge() {
  if (!session().role) { drawBadge(0); return; }
  try { drawBadge(mine(await api(`/api/projects?${modeQ}`)).length); } catch { /* 무시 */ }
}
