import { api } from './api.js';
import { MODE, state, STEPS } from './state.js';
import { renderRules } from './screens/rules.js';
import { renderPlanned } from './screens/planned.js';

const SCREENS = { rules: renderRules };
const READY = new Set(Object.keys(SCREENS));

// 주소: #/step/<단계> · #/console · #/library — 새로고침·뒤로 가기에도 같은 화면
function parseHash() {
  const [, a, b] = location.hash.split('/');
  if (a === 'console' || a === 'library') return { view: a, step: state.step };
  return { view: 'course', step: a === 'step' && STEPS.some((s) => s.id === b) ? b : 'rules' };
}

function go(step) { location.hash = `#/step/${step}`; }

function renderRail(view) {
  const rail = document.getElementById('rail');
  rail.innerHTML = '<div class="lbl">진행 단계</div>' + STEPS.map((s, i) => `
    <button class="st ${view === 'course' && s.id === state.step ? 'on' : ''} ${READY.has(s.id) ? '' : 'todo'}" data-step="${s.id}">
      <span class="i">${i + 1}</span><span class="t">${s.t}${s.gate ? ' 🔒' : ''}</span>
      <span class="s">${READY.has(s.id) ? s.s : '준비 중'}</span>
    </button>`).join('');
  rail.querySelectorAll('[data-step]').forEach((b) => b.addEventListener('click', () => go(b.dataset.step)));
}

function render() {
  const { view, step } = parseHash();
  state.step = step;
  document.querySelectorAll('.top nav a').forEach((a) => a.classList.toggle('on', a.dataset.view === view));
  renderRail(view);
  const main = document.getElementById('main');
  document.getElementById('panel').hidden = !(view === 'course' && READY.has(step));
  if (view !== 'course') return renderPlanned(view, main, go);
  return SCREENS[step] ? SCREENS[step](main) : renderPlanned(step, main, go);
}

window.addEventListener('hashchange', render);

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
  try {
    const [h, labels] = await Promise.all([api('/api/health'), api('/api/labels')]);
    state.labels = labels;
    state.claude = h.claude;
    if (MODE === 'live') {
      const c = h.claude;
      ai.textContent = !c.installed ? 'AI: Claude Code 없음' : c.logged_in === false ? 'AI: Claude Code 로그인 필요'
        : 'AI: Claude Code 헤드리스';
      if (!c.installed || c.logged_in === false) ai.classList.add('bad');
    }
  } catch (e) {
    ai.textContent = 'AI: 서버 연결 실패';
    ai.classList.add('bad');
  }
  render();
}
boot();
