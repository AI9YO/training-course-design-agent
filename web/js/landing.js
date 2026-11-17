// 서비스 소개 페이지: 서비스 이름·테마·스크롤 장면·여덟 단계·마지막 권유의 엮인 실.
// 스크롤 장면은 화면을 고정해 두고 스크롤 위치 p(0~5.2)로 그림을 진행한다.
// 스크롤 진행은 사용자가 직접 움직일 때만 일어나서 '동작 줄이기'에서도 그대로 두고, 저절로 도는 연출(첫 화면·스캔 빛·숫자 세기)만 끈다.
import { DEFAULT_NAME, wordmark } from './brand.js';
import { setupThemeButton } from './theme.js';

document.documentElement.classList.add('js');
document.body.classList.add('js');
const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;

const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
// a~b 구간을 0~1로 바꾸고 부드럽게(smoothstep) 만든다
const seg = (p, a, b) => { const t = clamp((p - a) / (b - a)); return t * t * (3 - 2 * t); };
// 살짝 넘쳤다 돌아오는 감속(도장이 쾅 찍히는 느낌)
const backOut = (t) => { const c = 1.9; return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2; };

// 장면이 시작하는 p. 0 공고 · 1 규정 · 2 베틀 · 3 검증 지도 · 4 승인 · 5 서류
export const SCENE_START = [0, 0.55, 1.7, 2.85, 3.9, 4.55];
export const sceneAt = (p) => SCENE_START.reduce((k, s, i) => (p >= s ? i : k), 0);

// 장면별 그림 값. 이름은 landing.css의 .stage 변수와 같다.
export function stageAt(p, intro = 0) {
  const s = clamp((p - 4.12) / 0.24);
  const v = {
    tease: 1 - seg(p, 0.55, 0.9),   // 첫 화면에서만. 규정 칩이 나오면 걷힌다
    beam: 1 - seg(p, 0.15, 0.5),
    ann: 1 - seg(p, 1.6, 1.9),
    shift: seg(p, 0.55, 1.2),
    hl: Math.max(seg(p, 0.25, 0.8), intro),
    chips: seg(p, 0.6, 1.5),
    morph: seg(p, 1.6, 1.9),
    warp: seg(p, 1.95, 2.3),
    weave: seg(p, 2.05, 2.4),
    bar: seg(p, 2.4, 2.7),
    loomout: seg(p, 2.8, 2.95),
    mapin: seg(p, 2.95, 3.2),
    fill: seg(p, 3.0, 3.5),
    counts: seg(p, 3.2, 3.4),
    quote: seg(p, 3.35, 3.6) * (1 - seg(p, 3.85, 4.05)),
    flip: seg(p, 3.95, 4.2),
    stamp: seg(p, 4.12, 4.2),
    stamps: s > 0 ? 2.6 - 1.6 * backOut(s) : 2.6,
    spark: seg(p, 4.3, 4.65),
    mapout: seg(p, 4.5, 4.68),
  };
  for (let r = 0; r < 4; r++) v[`r${r}`] = seg(p, 2.1 + r * 0.12, 2.4 + r * 0.12);
  for (let k = 0; k < 5; k++) v[`d${k}`] = seg(p, 4.7 + k * 0.05, 5.0 + k * 0.05);
  return v;
}

// 숫자를 0부터 세어 올린다(장면이 바뀔 때 한 번)
function countUp(el) {
  const to = +el.dataset.to;
  if (reduce || !to) { el.textContent = to; return; }
  const t0 = performance.now();
  const step = (now) => {
    const t = clamp((now - t0) / 750);
    el.textContent = Math.round(to * (1 - Math.pow(2, -10 * t)));
    if (t < 1) requestAnimationFrame(step); else el.textContent = to;
  };
  requestAnimationFrame(step);
}

function story() {
  const sec = document.getElementById('story');
  const stage = document.getElementById('stage');
  if (!sec || !stage) return;
  const scenes = [...sec.querySelectorAll('.scene')];
  const ticks = [...sec.querySelectorAll('.weft-rail i')];
  const pass = stage.querySelector('[data-pass]');
  const warn = stage.querySelector('[data-warn]');

  // 베틀의 실: 세로 실 = 규정(4가닥), 가로 실 = 학습자(4줄). 가로 실은 먼저 그려 기본은 세로 실 아래로 지나가고,
  // 번갈아 한 칸씩 위로 지나가는 짧은 실을 덧그려 엮인 모양을 만든다. 줄마다 그 줄의 진행 값(--r0~3)으로 그어진다.
  const X = [33.9, 51.3, 68.7, 86.1];
  const Y = [27.15, 43.05, 58.95, 74.85];
  const line = (x1, y1, x2, y2, extra = '') => `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" pathLength="1" ${extra}/>`;
  stage.querySelector('.threads .warp').innerHTML = X.map((x) => line(x, 19, x, 80)).join('');
  stage.querySelector('.threads .weft').innerHTML = Y.map((y, r) => line(25, y, 95, y, `style="stroke-dashoffset:calc(1 - var(--r${r}))"`)).join('');
  const shown = (r, x) => `opacity:clamp(0, calc((var(--r${r}) - ${((x - 25) / 70).toFixed(3)}) * 30), 1)`;   // 북이 그 자리를 지나간 뒤에 나타난다
  stage.querySelector('.threads .over').innerHTML = Y.map((y, r) => X.map((x, c) => ((r + c) % 2 ? ''
    : line(x - 2.4, y, x + 2.4, y, `class="gap" style="stroke-dasharray:none;${shown(r, x)}"`)
      + line(x - 2.6, y, x + 2.6, y, `style="stroke-dasharray:none;${shown(r, x)}"`))).join('')).join('');

  let last = -1;
  let queued = false;
  // 첫 화면 움직임(약 2.6초, 한 번): 공고가 기울어진 채 올라오고, 규정 문장에 형광펜이 한 번 칠해졌다가 걷힌다.
  // 걷혀야 장면 1(규정)에서 다시 칠해지는 변화가 보인다. 동작 줄이기면 움직이지 않는다.
  let intro = 0;
  let enter = reduce ? 1 : 0;

  const draw = () => {
    queued = false;
    const r = sec.getBoundingClientRect();
    const room = sec.offsetHeight - innerHeight;
    let p = room > 0 ? clamp(-r.top / room) * 5.4 : 0;
    p = Math.min(p, 5.2);
    const idx = sceneAt(p);
    const v = { enter, ...stageAt(p, intro) };
    for (const k in v) stage.style.setProperty(`--${k}`, v[k].toFixed(3));
    const fixed = v.flip > 0.5;
    if (pass) pass.textContent = fixed ? 15 : 14;
    if (warn) warn.textContent = fixed ? 0 : 1;
    ticks.forEach((t, i) => {
      const a = SCENE_START[i], b = SCENE_START[i + 1] ?? 5.2;
      t.style.setProperty('--f', clamp((p - a) / (b - a)).toFixed(3));
    });
    if (idx !== last) {
      sec.dataset.scene = idx;
      scenes.forEach((s, i) => { s.classList.toggle('on', i === idx); s.classList.toggle('past', i < idx); });
      scenes[idx].querySelectorAll('[data-to]').forEach(countUp);
      last = idx;
    }
  };
  const ask = () => { if (!queued) { queued = true; requestAnimationFrame(draw); } };

  if (!reduce) {
    const t0 = performance.now();
    const out = (t) => 1 - Math.pow(2, -10 * clamp(t));   // 지수형 감속
    const tick = (now) => {
      const t = now - t0;
      enter = out(t / 800);
      intro = out((t - 500) / 900) * (1 - clamp((t - 2000) / 600));
      ask();
      if (t < 2600) requestAnimationFrame(tick); else { enter = 1; intro = 0; ask(); }
    };
    requestAnimationFrame(tick);
  }
  addEventListener('scroll', ask, { passive: true });
  addEventListener('resize', ask);
  draw();
}

// 발표 모드: '자동으로 보기'를 누르면 장면을 하나씩 대표 순간으로 옮겨 머문다. 휠·터치·키를 누르면 멈춘다.
// 주소 끝에 #present를 붙이면 열자마자 시작한다(발표용). 동작 줄이기면 미끄러지지 않고 바로 건너뛴다.
const HOLD = [0.25, 1.45, 2.75, 3.6, 4.42, 5.2];
function player() {
  const btn = document.getElementById('play');
  const sec = document.getElementById('story');
  if (!btn || !sec) return;
  const label = btn.querySelector('span');
  const icon = btn.querySelector('use');
  const act = sec.querySelector('.story-act');
  let on = false, raf = 0, timer = 0;
  const room = () => sec.offsetHeight - innerHeight;
  const yAt = (p) => sec.offsetTop + room() * clamp(p / 5.4);
  const pNow = () => clamp(-sec.getBoundingClientRect().top / Math.max(1, room())) * 5.4;
  const stop = () => {
    if (!on) return;
    on = false; cancelAnimationFrame(raf); clearTimeout(timer);
    btn.classList.remove('on'); label.textContent = '자동으로 보기'; icon.setAttribute('href', '/static/icons.svg#i-play');
  };
  const done = () => { stop(); act.classList.add('lp-cue'); setTimeout(() => act.classList.remove('lp-cue'), 2600); };
  const glide = (to, ms, then) => {
    if (reduce) { scrollTo(0, to); then(); return; }
    const from = scrollY, t0 = performance.now();
    const tick = (now) => {
      if (!on) return;
      const t = clamp((now - t0) / ms), e = t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2;   // 천천히 출발해 천천히 멈춘다
      scrollTo(0, from + (to - from) * e);
      if (t < 1) raf = requestAnimationFrame(tick); else then();
    };
    raf = requestAnimationFrame(tick);
  };
  const start = () => {
    on = true; btn.classList.add('on'); label.textContent = '멈추기'; icon.setAttribute('href', '/static/icons.svg#i-circle-stop');
    const now = pNow();
    let i = HOLD.findIndex((h) => h > now + 0.05);
    if (i < 0) { scrollTo(0, yAt(0)); i = 1; }   // 이미 끝이면 처음부터 다시
    const next = () => {
      if (!on) return;
      if (i >= HOLD.length) { done(); return; }
      glide(yAt(HOLD[i]), 1700, () => { i += 1; timer = setTimeout(next, i >= HOLD.length ? 400 : 2300); });
    };
    next();
  };
  btn.addEventListener('click', () => (on ? stop() : start()));
  ['wheel', 'touchstart', 'keydown'].forEach((ev) => addEventListener(ev, (e) => { if (on && !btn.contains(e.target)) stop(); }, { passive: true }));
  if (location.hash === '#present') setTimeout(start, 1200);
}

// 여덟 단계·원칙: 화면에 들어오면 한 번 그어지고 놓인다
function reveal() {
  const els = ['thread', 'tenets'].map((id) => document.getElementById(id)).filter(Boolean);
  if (reduce || !('IntersectionObserver' in window)) { els.forEach((e) => e.classList.add('in')); return; }
  const io = new IntersectionObserver((en) => en.forEach((x) => { if (x.isIntersecting) { x.target.classList.add('in'); io.unobserve(x.target); } }), { threshold: 0.3 });
  els.forEach((e) => io.observe(e));
}

function finalWeave() {
  const svg = document.getElementById('finalWeave');
  if (!svg) return;
  let s = '';
  for (let x = 20; x < 600; x += 40) s += `<line x1="${x}" y1="0" x2="${x}" y2="200" stroke="#fff" stroke-width="6" stroke-linecap="round"/>`;
  for (let y = 20; y < 200; y += 40) s += `<line x1="0" y1="${y}" x2="600" y2="${y}" stroke="#fff" stroke-width="6" stroke-linecap="round" opacity=".6"/>`;
  svg.innerHTML = s;
}

async function brand() {
  let name = DEFAULT_NAME;
  try { const h = await (await fetch('/api/health')).json(); name = h.brand?.name || name; } catch { /* 기본 이름 */ }
  document.getElementById('brand').innerHTML = wordmark(name);
  document.getElementById('foot-brand').innerHTML = wordmark(name);
  document.querySelectorAll('[data-brand]').forEach((e) => { e.textContent = name; });
}

const nav = document.querySelector('.lp-nav');
addEventListener('scroll', () => nav.classList.toggle('scrolled', scrollY > 8), { passive: true });
setupThemeButton(document.getElementById('theme'));
story();
player();
reveal();
finalWeave();
brand();
