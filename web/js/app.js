import { api } from './api.js';
import { applyLocks, loginRequired, roleList, session, setCatalog, signIn, signOut } from './auth.js';
import { announce, refreshBadge } from './inbox.js';
import { DEFAULT_NAME, wordmark } from './brand.js';
import { setupKeys } from './palette.js';
import { setupThemeButton } from './theme.js';
import { MODE, state } from './state.js';
import { clearPanel, esc } from './ui.js';
import { renderConsole } from './screens/console.js';
import { renderLibrary } from './screens/library.js';
import { renderProject } from './screens/project.js';
import { renderTemplates } from './screens/templates.js';
import { tourNote } from './tour.js';

// 주소: #/console · #/library · #/templates[/<id>[/<탭>]] · #/p/<과정 id>/<단계>[/v<번호>]
function parse() {
  const parts = location.hash.replace(/^#\/?/, '').split('/');
  if (parts[0] === 'p' && parts[1]) {
    const v = (parts[3] || '').match(/^v(\d+)$/);
    return { view: 'project', pid: parts[1], step: parts[2] || 'documents', version: v ? Number(v[1]) : null };
  }
  if (parts[0] === 'templates') return { view: 'templates', tid: parts[1] ? decodeURIComponent(parts[1]) : null, tab: parts[2] || null };
  return { view: parts[0] === 'library' ? 'library' : 'console' };
}

let lastKey = '';
async function render() {
  const r = parse();
  document.querySelectorAll('.gnav a').forEach((a) => {
    const on = a.dataset.view === r.view;
    a.classList.toggle('on', on);
    if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  });
  if (state.poll) { clearTimeout(state.poll); state.poll = null; }
  const main = document.getElementById('main');
  const rail = document.getElementById('rail');
  document.getElementById('shell').classList.toggle('wide', r.view !== 'project');
  document.getElementById('shell').classList.toggle('cal', r.view === 'project' && r.step === 'calendar');   // 넓은 표: 단계 줄을 접는다
  const key = `${r.view}/${r.pid || r.tid || ''}/${r.step || r.tab || ''}`;
  if (key !== lastKey) clearPanel();        // 같은 화면 새로 그리기(작업 완료 등)에는 서랍을 그대로 둔다
  if (r.view !== 'project') {
    document.getElementById('projectbar').hidden = true;
    state.project = null;
    document.title = `${{ library: '나의 자료실', templates: '사업 템플릿' }[r.view] || '운영자 콘솔'} · ${state.brand?.name || DEFAULT_NAME}`;
  }
  const fresh = key !== lastKey;
  // 뼈대는 아직 새 화면이 그려지지 않았을 때만 보여 준다. 과정 화면은 단계 틀을 먼저 그리고 버전을 불러오는데,
  // 그 사이에 뼈대가 틀을 덮으면 불러온 내용이 화면에 붙지 못하고 뼈대만 남는다(버전이 큰 과정에서 실제로 생김).
  const before = main.firstChild;
  const sk = fresh ? setTimeout(() => { if (main.firstChild === before) main.innerHTML = skeleton(r.view); }, 120) : null;
  try {
    if (r.view === 'project') await renderProject(r, main, rail);
    else {
      rail.innerHTML = '';
      if (r.view === 'library') await renderLibrary(main);
      else if (r.view === 'templates') await renderTemplates(main, r);
      else await renderConsole(main);
    }
    if (MODE === 'demo' && r.view !== 'console') {
      const note = await tourNote(location.hash);    // 둘러보기 안내 과정이면 그 단계 해설을 화면 위에
      if (note) main.insertAdjacentHTML('afterbegin', note);
    }
  } catch (e) {
    main.innerHTML = `<section class="card"><div class="empty-state"><h3>화면을 불러오지 못했어요</h3><p class="err">${esc(e.message)}</p>
      <a class="btn" href="#/console">운영자 콘솔로</a></div></section>`;
  }
  clearTimeout(sk);
  // 과정 화면은 project.js가 단계에 맞춰 잠근다. 사업 템플릿은 규정을 책임지는 검토자가 고친다
  if (r.view !== 'project') applyLocks(main, r.view === 'templates' ? 'templates' : '', r.view === 'templates' ? 'rules' : 'work');
  if (r.view !== 'console') refreshBadge();     // 콘솔은 '내 차례' 목록을 그리며 배지도 갱신한다
  applyLocks(rail);
  if (fresh) enter(main);
  if (key !== lastKey) {
    lastKey = key;
    window.scrollTo({ top: 0 });
    main.focus({ preventScroll: true });   // 화면이 바뀌면 본문으로 포커스(스크린 리더가 새 화면을 읽게)
  }
}
/** 불러오는 동안 화면 모양 뼈대(내용 없음, 읽기 프로그램에는 '불러오는 중'만) */
function skeleton(view) {
  const card = '<div class="sk card"><i class="sk-l w40"></i><i class="sk-l w90"></i><i class="sk-l w70"></i></div>';
  return `<div class="skel" role="status" aria-label="불러오는 중"><i class="sk-l w20"></i><i class="sk-h"></i>
    ${view === 'project' ? card + card : '<div class="sk-row">' + '<div class="sk tile"></div>'.repeat(4) + '</div>' + card}</div>`;
}

/** 새 화면: 위에서부터 40ms 간격으로 살짝 떠오른다(처음 8개만) */
function enter(main) {
  const items = [...main.children].flatMap((c) => (c.id === 'screen' ? [...c.children] : [c])).slice(0, 8);
  items.forEach((c, i) => { c.style.setProperty('--i', i); c.classList.add('rise'); });
  setTimeout(() => items.forEach((c) => c.classList.remove('rise')), 700);
}

// 입력 오류: 틀린 칸만 한 번 좌우로 움직인다(브라우저가 그 칸으로 이동시킨다)
document.addEventListener('invalid', (e) => {
  const f = e.target;
  f.classList.remove('nudge'); void f.offsetWidth; f.classList.add('nudge');
  f.addEventListener('animationend', () => f.classList.remove('nudge'), { once: true });
}, true);

window.addEventListener('hashchange', render);
window.addEventListener('uca:refresh', render);

// 계정 버튼: 로그인한 이름·역할을 보여 주고, 눌러서 다른 계정으로 바꾼다
function drawOperator() {
  const s = session();
  const btn = document.getElementById('op-btn');
  document.getElementById('op-av').textContent = s.name ? s.name.slice(0, 1) : '?';
  document.getElementById('op-nm').textContent = s.role ? `${s.name} · ${s.label}` : (MODE === 'demo' ? '역할 체험' : '로그인');
  btn.classList.toggle('empty', !s.role);
  btn.setAttribute('aria-label', s.role ? `로그인한 계정: ${s.name}, ${s.label} (바꾸기)` : '로그인');
  document.getElementById('op-name').textContent = s.name;
  document.getElementById('op-role').textContent = s.label;
  document.getElementById('op-can').textContent = roleList().find((r) => r.id === s.role)?.desc || '';
}

function setupOperator() {
  const btn = document.getElementById('op-btn');
  const pop = document.getElementById('op-pop');
  drawOperator();
  btn.onclick = () => {
    if (!session().role) { openLogin(); return; }
    pop.hidden = !pop.hidden;
    btn.setAttribute('aria-expanded', String(!pop.hidden));
  };
  document.getElementById('op-switch').onclick = () => { pop.hidden = true; signOut(); drawOperator(); openLogin(); if (!loginRequired()) render(); };
  document.addEventListener('click', (e) => { if (!pop.hidden && !pop.contains(e.target) && !btn.contains(e.target)) pop.hidden = true; });
}

/** 로그인 화면: 이름과 역할(실무자·검토자·승인권자)을 고른다. 고르기 전에는 닫히지 않는다. */
function openLogin() {
  const dlg = document.getElementById('login');
  const cur = session();
  document.getElementById('login-name').value = cur.name;
  document.getElementById('login-roles').innerHTML = roleList().map((r, i) => `<label class="role"><input type="radio" name="role" value="${esc(r.id)}" required ${i === 0 ? 'checked' : ''}>
    <span><b>${esc(r.label)}</b><span class="small muted">${esc(r.desc)}</span></span></label>`).join('');
  dlg.oncancel = (e) => { if (loginRequired()) e.preventDefault(); };   // 실제 화면은 고르기 전에 닫히지 않는다
  document.getElementById('login-form').onsubmit = (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    const name = String(f.get('name') || '').trim();
    if (!name) { document.getElementById('login-name').focus(); return; }
    signIn(name, String(f.get('role')));
    dlg.close();
    drawOperator();
    render();
    announce();          // 내 차례인 과정이 있으면 알림으로
  };
  const skip = document.getElementById('login-skip');
  skip.hidden = loginRequired();        // 둘러보기에서만: 역할을 고르지 않고 닫기
  skip.onclick = () => dlg.close();
  if (!dlg.open) dlg.showModal();
  document.getElementById('login-name').focus();
}

function setAi(text, kind) {
  const ai = document.getElementById('ai');
  ai.querySelector('.tx').textContent = text;
  ai.classList.toggle('bad', kind === 'bad');
  ai.classList.toggle('demo', kind === 'demo');
}

async function boot() {
  const other = document.getElementById('mode-link');
  if (MODE === 'demo') {
    document.body.classList.add('demo');
    setAi('둘러보기 · 저장된 응답', 'demo');
    other.href = '/'; other.textContent = '실제 화면으로';
  } else {
    other.href = '/demo'; other.textContent = '둘러보기';
  }
  setupOperator();
  setupThemeButton(document.getElementById('theme'));
  setupKeys();
  let brand = { name: DEFAULT_NAME, tagline: '' };
  try {
    const [h, labels, roles] = await Promise.all([api('/api/health'), api('/api/labels'), api('/api/roles').catch(() => null)]);
    state.labels = labels;
    setCatalog(roles);
    state.claude = h.claude;
    brand = h.brand || brand;
    if (MODE === 'live') {
      const c = h.claude;
      const cost = h.month ? ` · 이번 달 $${h.month.cost_usd.toFixed(2)}` : '';
      if (!c.installed) setAi('AI 엔진 없음', 'bad');
      else if (c.logged_in === false) setAi('AI 로그인 필요', 'bad');
      else setAi(`AI 연결됨${cost}`);
      document.getElementById('ai').title = 'Claude Code 헤드리스 · 비용은 환산값(실제 청구액 아님)';
    }
  } catch {
    setAi('서버 연결 실패', 'bad');
  }
  state.brand = brand;
  document.getElementById('brand').innerHTML = `${wordmark(esc(brand.name))}<span class="tag">${esc(brand.tagline)}</span>`;
  drawOperator();
  if (loginRequired()) openLogin(); else render();   // 실제 화면은 역할을 고른 뒤에 그린다. 둘러보기는 바로 시작한다
}
boot();
