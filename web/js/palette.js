// 명령 팔레트(⌘K / Ctrl+K)와 한 글자 단축키. 목록은 코드로 만든다(AI 호출 없음).
// - 입력 칸에서는 한 글자 단축키를 쓰지 않는다(WCAG 2.1.4), 끌 수 있다.
// - 한글 조합 중 Enter는 무시한다(isComposing · keyCode 229).
import { api, modeQ } from './api.js';
import { MODE, STEPS, state } from './state.js';
import { cycleTheme } from './theme.js';
import { esc, icon, toggleDrawer } from './ui.js';

const STEP_ICON = { documents: 'upload', rules: 'scale', conditions: 'sliders-horizontal', generate: 'wand-sparkles', revise: 'pencil-line',
  approve: 'badge-check', experience: 'book-open', exports: 'package' };
export { STEP_ICON };

const keysOff = () => { try { return localStorage.getItem('uca.keys') === 'off'; } catch { return false; } };
const typing = (e) => e.isComposing || e.keyCode === 229 || e.target.closest('input, textarea, select, [contenteditable=""], [contenteditable="true"]');
const isMac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);

let items = [];
let sel = 0;

async function build() {
  const out = [
    { g: '이동', t: '운영자 콘솔', i: 'layout-dashboard', k: 'G C', go: '#/console' },
    { g: '이동', t: '나의 자료실', i: 'library', k: 'G L', go: '#/library' },
    { g: '이동', t: '사업 템플릿', i: 'scale', k: 'G T', go: '#/templates' },
  ];
  const p = state.project;
  if (p && location.hash.startsWith(`#/p/${p.id}`)) {
    STEPS.forEach((s, n) => out.push({ g: `지금 과정 · ${p.title}`, t: `${n + 1}. ${s.t}`, i: STEP_ICON[s.id], go: `#/p/${p.id}/${s.id}` }));
    if (p.versions?.length) out.push({ g: `지금 과정 · ${p.title}`, t: '4. 일차별 편성표 (달력)', i: 'calendar-days', go: `#/p/${p.id}/calendar` });
  }
  try {
    const ps = await api(`/api/projects?${modeQ}`);
    ps.forEach((x) => out.push({ g: '과정', t: x.title, sub: x.next_action?.text || '', i: 'file-text', go: `#/p/${x.id}/${x.next_action?.step || 'documents'}` }));
  } catch { /* 목록 실패 시 이동만 */ }
  out.push({ g: '동작', t: '테마 바꾸기 (자동 → 밝게 → 어둡게)', i: 'sun', run: cycleTheme });
  out.push({ g: '동작', t: MODE === 'demo' ? '실제 작동 화면으로' : '둘러보기(시연) 화면으로', i: 'external-link', run: () => { location.href = MODE === 'demo' ? '/' : '/demo'; } });
  out.push({ g: '동작', t: '단축키 도움말', i: 'keyboard', k: '?', run: openHelp });
  out.push({ g: '동작', t: '서비스 소개 페이지 열기', i: 'info', run: () => { location.href = '/intro'; } });
  return out;
}

function draw(q) {
  const list = document.getElementById('pal-list');
  const n = q.trim().toLowerCase();
  const shown = items.filter((x) => !n || `${x.t} ${x.sub || ''} ${x.g}`.toLowerCase().includes(n));
  sel = Math.min(sel, Math.max(0, shown.length - 1));
  let g = '';
  list.innerHTML = shown.map((x, i) => {
    const head = x.g !== g ? `<li class="grp" role="presentation">${esc((g = x.g))}</li>` : '';
    return `${head}<li role="option" id="pal-${i}" data-i="${i}" aria-selected="${i === sel}">${icon(x.i)}<span>${esc(x.t)}${x.sub ? `<span class="small muted"> · ${esc(x.sub)}</span>` : ''}</span>
      ${x.k ? `<span class="hint">${x.k.split(' ').map((k) => `<kbd>${k}</kbd>`).join('')}</span>` : ''}</li>`;
  }).join('') || '<li class="grp" role="presentation">찾는 항목이 없어요</li>';
  document.getElementById('pal-q').setAttribute('aria-activedescendant', shown.length ? `pal-${sel}` : '');
  list.querySelectorAll('[role=option]').forEach((li) => { li.onclick = () => pick(shown[Number(li.dataset.i)]); });
  return shown;
}

function pick(x) {
  const d = document.getElementById('palette');
  d.close();
  if (!x) return;
  if (x.go) location.hash = x.go;
  else x.run();
}

export async function openPalette() {
  const d = document.getElementById('palette');
  const q = document.getElementById('pal-q');
  if (d.open) return;
  q.value = ''; sel = 0;
  items = [{ g: '불러오는 중', t: '…', i: 'clock' }];
  draw('');
  d.showModal();
  q.focus();
  items = await build();
  let shown = draw(q.value);
  q.oninput = () => { sel = 0; shown = draw(q.value); };
  q.onkeydown = (e) => {
    if (e.isComposing || e.keyCode === 229) return;
    if (e.key === 'ArrowDown') { e.preventDefault(); sel = Math.min(sel + 1, shown.length - 1); shown = draw(q.value); scrollSel(); }
    if (e.key === 'ArrowUp') { e.preventDefault(); sel = Math.max(sel - 1, 0); shown = draw(q.value); scrollSel(); }
    if (e.key === 'Enter') { e.preventDefault(); pick(shown[sel]); }
  };
}
const scrollSel = () => document.getElementById(`pal-${sel}`)?.scrollIntoView({ block: 'nearest' });

export function openHelp() {
  const d = document.getElementById('help');
  const off = document.getElementById('keys-off');
  off.checked = keysOff();
  off.onchange = () => { try { localStorage.setItem('uca.keys', off.checked ? 'off' : 'on'); } catch { /* 무시 */ } };
  document.getElementById('help-close').onclick = () => d.close();
  d.showModal();
}

function stepMove(dir) {
  const m = location.hash.match(/^#\/p\/([^/]+)\/([^/]+)/);
  if (!m) return;
  const i = STEPS.findIndex((s) => s.id === (m[2] === 'calendar' ? 'generate' : m[2]));   // 일차별 편성표는 4단계 안
  const n = STEPS[i + dir];
  if (n) location.hash = `#/p/${m[1]}/${n.id}`;
}

export function setupKeys() {
  document.getElementById('cmdk-key').textContent = isMac ? '⌘K' : 'Ctrl K';
  document.getElementById('cmdk').onclick = openPalette;
  document.getElementById('help-btn').onclick = openHelp;
  let g = 0;
  document.addEventListener('keydown', (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); openPalette(); return; }
    if (e.key === 'Escape' && !document.querySelector('dialog[open]')) {
      const pop = document.getElementById('op-pop');
      if (!pop.hidden) { pop.hidden = true; document.getElementById('op-btn').focus(); return; }
      import('./ui.js').then((m) => m.closeDrawer());
      return;
    }
    if (e.metaKey || e.ctrlKey || e.altKey || typing(e) || keysOff() || document.querySelector('dialog[open]')) return;
    const k = e.key.toLowerCase();
    if (g && Date.now() - g < 1200) {
      g = 0;
      if (k === 'c') location.hash = '#/console';
      if (k === 'l') location.hash = '#/library';
      if (k === 't') location.hash = '#/templates';
      return;
    }
    if (k === 'g') { g = Date.now(); return; }
    if (e.key === '[') stepMove(-1);
    else if (e.key === ']') stepMove(1);
    else if (k === 'e') toggleDrawer();
    else if (e.key === '?') openHelp();
  });
}
