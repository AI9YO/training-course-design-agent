// 화면 테마: 자동(시스템 설정) · 밝게 · 어둡게. 선택은 이 브라우저에만 저장한다.
const KEY = 'uca.theme';
const NEXT = { auto: 'light', light: 'dark', dark: 'auto' };
const LABEL = { auto: '테마: 자동(시스템 설정)', light: '테마: 밝게', dark: '테마: 어둡게' };
const ICON = { auto: 'monitor', light: 'sun', dark: 'moon' };

function read() {
  try { return localStorage.getItem(KEY) || 'auto'; } catch { return 'auto'; }
}

export function applyTheme(mode = read()) {
  if (mode === 'auto') document.documentElement.removeAttribute('data-theme');
  else document.documentElement.setAttribute('data-theme', mode);
  return mode;
}

export function cycleTheme() {
  const mode = NEXT[read()];
  try { localStorage.setItem(KEY, mode); } catch { /* 저장 불가 환경 */ }
  applyTheme(mode);
  window.dispatchEvent(new CustomEvent('uca:theme', { detail: mode }));
  return mode;
}

export function setupThemeButton(btn) {
  const draw = (mode = read()) => {
    btn.innerHTML = `<svg class="ic" aria-hidden="true"><use href="/static/icons.svg#i-${ICON[mode]}"/></svg>`;
    btn.setAttribute('aria-label', `${LABEL[mode]} — 누르면 바꿔요`);
    btn.title = LABEL[mode];
  };
  applyTheme();
  draw();
  btn.onclick = () => draw(cycleTheme());
  window.addEventListener('uca:theme', (e) => draw(e.detail));
}

applyTheme();
