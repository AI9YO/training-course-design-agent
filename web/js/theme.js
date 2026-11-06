// 화면 테마: 자동(시스템 설정) · 밝게 · 어둡게. 선택은 이 브라우저에만 저장한다.
const KEY = 'uca.theme';
const NEXT = { auto: 'light', light: 'dark', dark: 'auto' };
const LABEL = { auto: '테마: 자동', light: '테마: 밝게', dark: '테마: 어둡게' };

function read() {
  try { return localStorage.getItem(KEY) || 'auto'; } catch { return 'auto'; }
}

export function applyTheme(mode = read()) {
  if (mode === 'auto') document.documentElement.removeAttribute('data-theme');
  else document.documentElement.setAttribute('data-theme', mode);
  return mode;
}

export function setupThemeButton(btn) {
  let mode = applyTheme();
  const draw = () => {
    btn.textContent = LABEL[mode];
    btn.title = '누를 때마다 자동(시스템 설정) → 밝게 → 어둡게';
  };
  draw();
  btn.onclick = () => {
    mode = NEXT[mode];
    try { localStorage.setItem(KEY, mode); } catch { /* 저장 불가 환경 */ }
    applyTheme(mode);
    draw();
  };
}

applyTheme();
