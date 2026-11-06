import { api } from './api.js';
import { state, STEPS } from './state.js';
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
  try {
    const [h, labels] = await Promise.all([api('/api/health'), api('/api/labels')]);
    state.labels = labels;
    document.getElementById('ai').textContent =
      `AI: ${h.provider === 'mock' ? '시연용 고정 응답' : 'Claude Code 헤드리스'}${h.claude_cli_installed ? '' : ' · CLI 없음'}`;
  } catch (e) {
    document.getElementById('ai').textContent = 'AI: 서버 연결 실패';
  }
  render();
}
boot();
