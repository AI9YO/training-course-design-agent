// 짜임 소개 페이지: 브랜드 이름·테마·첫 화면 직조 그림·스크롤 등장. 장식 동작은 '동작 줄이기' 설정을 따른다.
import { markSvg, wordmark } from './brand.js';
import { setupThemeButton } from './theme.js';

document.documentElement.classList.add('js');
const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;

// 첫 화면 베틀: 날실(세로·쪽빛) 5줄 × 씨실(가로·먹) 5줄이 차례로 그려지며 엮이고, 마지막에 실마리 노랑 교차점이 나타난다
function loom() {
  const svg = document.getElementById('loom');
  if (!svg) return;
  const P = [60, 120, 180, 240, 300];
  const W = 14;
  let s = '';
  let n = 0;
  const line = (x1, y1, x2, y2, color, delay, gap = true) => {
    const len = Math.hypot(x2 - x1, y2 - y1);
    const st = `style="--len:${len};animation-delay:${delay}ms"`;
    return (gap ? `<line class="draw" ${st} x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="var(--surface-1)" stroke-width="${W + 8}"/>` : '')
      + `<line class="draw" ${st} x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${color}" stroke-width="${W}"/>`;
  };
  const weft = (r) => (r === 2 ? 'var(--text-strong)' : 'var(--gray-400)');   // 씨실: 가운데 한 줄만 먹색
  P.forEach((y, r) => { s += line(24, y, 336, y, weft(r), 120 * n++, false); });
  P.forEach((x, i) => { s += line(x, 24, x, 336, i === 3 ? 'var(--accent)' : 'var(--indigo-200)', 260 + 120 * i); });
  P.forEach((y, r) => P.forEach((x, c) => {
    if ((r + c) % 2 === 0) s += line(x - 20, y, x + 20, y, weft(r), 900 + 30 * (r * 5 + c));
  }));
  s += `<circle class="clue" cx="${P[3]}" cy="${P[1]}" r="15" fill="var(--clue)" stroke="var(--surface-1)" stroke-width="6"/>`;
  svg.innerHTML = s;
}

function finalWeave() {
  const svg = document.getElementById('finalWeave');
  if (!svg) return;
  let s = '';
  for (let x = 20; x < 600; x += 40) s += `<line x1="${x}" y1="0" x2="${x}" y2="200" stroke="#fff" stroke-width="10" stroke-linecap="round"/>`;
  for (let y = 20; y < 200; y += 40) s += `<line x1="0" y1="${y}" x2="600" y2="${y}" stroke="#fff" stroke-width="10" stroke-linecap="round" opacity=".6"/>`;
  svg.innerHTML = s;
}

function reveal() {
  const els = [...document.querySelectorAll('.reveal')];
  if (reduce || !('IntersectionObserver' in window)) { els.forEach((e) => e.classList.add('in')); return; }
  const io = new IntersectionObserver((entries) => entries.forEach((en) => {
    if (en.isIntersecting) { en.target.classList.add('in'); io.unobserve(en.target); }
  }), { rootMargin: '0px 0px -10% 0px', threshold: 0.12 });
  els.forEach((e, i) => { e.style.transitionDelay = `${(i % 4) * 70}ms`; io.observe(e); });
}

async function brand() {
  let name = '짜임';
  try { const h = await (await fetch('/api/health')).json(); name = h.brand?.name || name; } catch { /* 기본 이름 */ }
  document.getElementById('brand').innerHTML = wordmark(name);
  document.getElementById('foot-brand').innerHTML = `<span class="wordmark">${markSvg({ size: 22 })}<span class="wm-text">${name}</span></span>`;
  document.querySelectorAll('[data-brand]').forEach((e) => { e.textContent = name; });
}

const nav = document.querySelector('.lp-nav');
addEventListener('scroll', () => nav.classList.toggle('scrolled', scrollY > 8), { passive: true });
setupThemeButton(document.getElementById('theme'));
loom();
finalWeave();
reveal();
brand();
