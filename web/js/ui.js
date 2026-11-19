import { state } from './state.js';

export const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const L = (k) => state.labels[k] || k;
export const badge = (st, text) => `<span class="b ${esc(st)}">${esc(text ?? L(st))}</span>`;
export const fmtTime = (iso) => (iso ? iso.replace('T', ' ').slice(0, 16) : '');
export const $ = (root, sel) => root.querySelector(sel);
export const $$ = (root, sel) => [...root.querySelectorAll(sel)];

/** Lucide 아이콘(스프라이트). 장식이면 aria-hidden, 뜻이 있으면 label을 준다. */
export const icon = (name, cls = '', label = '') => `<svg class="ic ${cls}" ${label ? `role="img" aria-label="${esc(label)}"` : 'aria-hidden="true"'}><use href="/static/icons.svg#i-${name}"/></svg>`;

/** 출처 태그: 계산 · AI 판단 · 공고 원문 · 운영자 입력 (디자인 원칙 3) */
const SRC = { calc: ['calculator', '계산'], ai: ['sparkles', 'AI 판단'], notice: ['quote', '공고 원문'], operator: ['user', '운영자'] };
export const src = (k, text) => `<span class="src ${k}">${icon(SRC[k][0])}${esc(text ?? SRC[k][1])}</span>`;

/** 인용 블록: 원문 대조 결과에 따라 형광펜(일치)·물결 밑줄(불일치). meta는 아래 작은 글(HTML). */
export const quote = (text, matched, meta = '') => `<blockquote class="q ${matched === true ? 'ok' : matched === false ? 'no' : ''}"><span class="hl">${esc(text)}</span>${meta ? `<div class="small muted">${meta}</div>` : ''}</blockquote>`;

/** 비율 막대(장식 아님: 숫자와 함께 읽힘). 전체가 0이면 빈 막대 */
export const share = (n, total) => `<span class="share" aria-hidden="true"><i style="width:${total ? Math.round((n / total) * 100) : 0}%"></i></span>`;

/** 저장된 링크는 http(s)만 href로 쓴다(javascript: 같은 주소로 스크립트가 돌지 않게) */
export const safeUrl = (u) => (/^https?:\/\//i.test(String(u || '').trim()) ? String(u).trim() : '');

/** 화면 머리: 작은 단계 이름 + 제목 + 설명 */
export const screenHead = (eyebrow, title, desc = '', right = '') => `<header class="screen-head"><div><span class="eyebrow">${esc(eyebrow)}</span>
  <h1>${esc(title)}</h1>${desc ? `<p>${desc}</p>` : ''}</div>${right ? `<div class="row">${right}</div>` : ''}</header>`;

/** 빈 상태: 선 그림 + 한 문장 + 다음 행동 */
export const emptyState = (title, desc, action = '') => `<section class="card"><div class="empty-state">
  <svg class="art" width="96" height="56" viewBox="0 0 96 56" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round">
    <path d="M6 14c20 0 20 10 42 10s22-10 42-10"/><path d="M6 30c20 0 22 8 42 8s22-8 42-8" opacity=".7"/><path d="M30 6v44M48 10v40" opacity=".5"/></svg>
  <h3>${esc(title)}</h3><p>${desc}</p>${action}</div></section>`;

/**
 * 토스트. undo 함수를 주면 '되돌리기' 버튼을 달고 자동으로 닫지 않는다(UX 리서치 §9).
 */
export function toast(msg, kind = 'ok', undo = null) {
  const box = document.getElementById('toasts');
  const t = document.createElement('div');
  t.className = `toast ${kind}`;
  t.setAttribute('role', kind === 'bad' ? 'alert' : 'status');
  t.innerHTML = `${icon(kind === 'bad' ? 'circle-x' : 'circle-check')}<span class="tx">${esc(msg)}</span>`;
  if (undo) {
    const b = document.createElement('button');
    b.type = 'button'; b.textContent = '되돌리기';
    b.onclick = async () => { t.classList.add('out'); setTimeout(() => t.remove(), 160); await undo(); };
    t.append(b);
  }
  const x = document.createElement('button');
  x.type = 'button'; x.setAttribute('aria-label', '알림 닫기'); x.innerHTML = icon('x', 'sm');
  const close = () => { t.classList.add('out'); setTimeout(() => t.remove(), 160); };
  x.onclick = close;
  t.append(x);
  const life = kind === 'bad' ? 8000 : 4000;
  if (!undo) {
    const bar = document.createElement('span');
    bar.className = 'tbar'; bar.style.animationDuration = `${life}ms`;
    t.append(bar);
  }
  box.append(t);
  if (!undo) setTimeout(close, life);
}

/** 버튼을 누르는 동안 막고(로딩 표시), 오류는 토스트로. */
export async function busy(btn, fn) {
  if (btn) { btn.disabled = true; btn.setAttribute('aria-busy', 'true'); }
  try { return await fn(); } catch (e) { toast(e.message, 'bad'); return undefined; } finally {
    if (btn) { btn.disabled = false; btn.removeAttribute('aria-busy'); }
  }
}

// ── 근거 서랍: 비모달. 열 때 누른 곳을 기억했다가 닫으면 그리로 포커스를 돌린다(APG) ──
let opener = null;
let lastHtml = '';
export function evidencePanel(html, title = '근거') {
  const p = document.getElementById('panel');
  opener = document.activeElement;
  lastHtml = html;
  p.innerHTML = `<div class="dh">${icon('quote')}<b>${esc(title)}</b>
    <button class="icon-btn" type="button" id="drawer-close" aria-label="근거 서랍 닫기 (Esc)">${icon('x')}</button></div><div class="db">${html}</div>`;
  p.hidden = false;
  document.getElementById('shell').classList.add('drawer-open');
  p.querySelector('#drawer-close').onclick = closeDrawer;
  p.setAttribute('tabindex', '-1');
  p.focus({ preventScroll: true });
}
export function closeDrawer() {
  const p = document.getElementById('panel');
  if (p.hidden) return;
  p.hidden = true;
  document.getElementById('shell').classList.remove('drawer-open');
  if (opener && document.contains(opener)) opener.focus({ preventScroll: true });
}
export function toggleDrawer() {
  const p = document.getElementById('panel');
  if (!p.hidden) closeDrawer();
  else if (lastHtml) evidencePanel(lastHtml);
}
export function clearPanel() { lastHtml = ''; closeDrawer(); }
