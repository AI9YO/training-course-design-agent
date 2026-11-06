import { api } from './api.js';
import { MODE, state, STEPS } from './state.js';
import { renderRules } from './screens/rules.js';

const SCREENS = { rules: renderRules };

function renderRail() {
  const rail = document.getElementById('rail');
  rail.innerHTML = '<div class="lbl">진행 단계</div>' + STEPS.map((s, i) => `
    <button class="st ${s.id === state.step ? 'on' : ''}" data-step="${s.id}" ${SCREENS[s.id] ? '' : 'disabled'}
      title="${SCREENS[s.id] ? '' : 'Phase 1 이후 구현'}">
      <span class="i">${i + 1}</span><span class="t">${s.t}${s.gate ? ' 🔒' : ''}</span><span class="s">${s.s}</span>
    </button>`).join('');
  rail.querySelectorAll('[data-step]').forEach((b) => b.addEventListener('click', () => { state.step = b.dataset.step; render(); }));
}

function render() {
  renderRail();
  const main = document.getElementById('main');
  (SCREENS[state.step] || ((el) => { el.innerHTML = '<div class="card">준비 중인 단계예요.</div>'; }))(main);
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
