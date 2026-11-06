import { api } from './api.js';
import { setupThemeButton } from './theme.js';
import { MODE, state } from './state.js';
import { clearPanel, esc } from './ui.js';
import { renderConsole } from './screens/console.js';
import { renderLibrary } from './screens/library.js';
import { renderProject } from './screens/project.js';

// 주소: #/console · #/library · #/p/<과정 id>/<단계>[/v<번호>]
function parse() {
  const parts = location.hash.replace(/^#\/?/, '').split('/');
  if (parts[0] === 'p' && parts[1]) {
    const v = (parts[3] || '').match(/^v(\d+)$/);
    return { view: 'project', pid: parts[1], step: parts[2] || 'documents', version: v ? Number(v[1]) : null };
  }
  return { view: parts[0] === 'library' ? 'library' : 'console' };
}

async function render() {
  const r = parse();
  document.querySelectorAll('.top nav a').forEach((a) => a.classList.toggle('on', a.dataset.view === r.view));
  if (state.poll) { clearTimeout(state.poll); state.poll = null; }
  const main = document.getElementById('main');
  const rail = document.getElementById('rail');
  document.querySelector('.shell').classList.toggle('wide', r.view !== 'project');
  clearPanel();
  document.getElementById('panel').hidden = r.view !== 'project';
  try {
    if (r.view === 'project') await renderProject(r, main, rail);
    else {
      rail.innerHTML = '';
      if (r.view === 'library') await renderLibrary(main);
      else await renderConsole(main);
    }
  } catch (e) {
    main.innerHTML = `<section class="card"><h2>화면을 불러오지 못했어요</h2><p class="err">${esc(e.message)}</p>
      <p style="margin-top:12px"><a href="#/console">운영자 콘솔로</a></p></section>`;
  }
}
window.addEventListener('hashchange', render);
window.addEventListener('uca:refresh', render);

function setupOperator() {
  const input = document.getElementById('operator');
  try { input.value = localStorage.getItem('uca.operator') || ''; } catch { /* 저장 불가 환경 */ }
  input.addEventListener('change', () => {
    try { localStorage.setItem('uca.operator', input.value.trim()); } catch { /* 무시 */ }
  });
}

async function boot() {
  const ai = document.getElementById('ai');
  const other = document.getElementById('mode-link');
  if (MODE === 'demo') {
    document.body.classList.add('demo');
    ai.textContent = '시연용 · 고정 응답';
    other.href = '/'; other.textContent = '실제 작동 화면으로';
  } else {
    other.href = '/demo'; other.textContent = '시연용 화면';
  }
  document.querySelectorAll('.top nav a').forEach((a) => { a.href = `#/${a.dataset.view === 'project' ? 'console' : a.dataset.view}`; });
  setupOperator();
  setupThemeButton(document.getElementById('theme'));
  try {
    const [h, labels] = await Promise.all([api('/api/health'), api('/api/labels')]);
    state.labels = labels;
    state.claude = h.claude;
    if (MODE === 'live') {
      const c = h.claude;
      ai.textContent = !c.installed ? 'AI: Claude Code 없음' : c.logged_in === false ? 'AI: Claude Code 로그인 필요' : 'AI: Claude Code 헤드리스';
      ai.classList.toggle('bad', !c.installed || c.logged_in === false);
    }
  } catch {
    ai.textContent = 'AI: 서버 연결 실패';
    ai.classList.add('bad');
  }
  render();
}
boot();
