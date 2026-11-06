import { state } from './state.js';

export const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const L = (k) => state.labels[k] || k;
export const badge = (st, text) => `<span class="b ${esc(st)}">${esc(text ?? L(st))}</span>`;
export const fmtTime = (iso) => (iso ? iso.replace('T', ' ').slice(0, 16) : '');
export const $ = (root, sel) => root.querySelector(sel);
export const $$ = (root, sel) => [...root.querySelectorAll(sel)];

export function toast(msg, kind = 'ok') {
  let box = document.getElementById('toasts');
  if (!box) { box = document.createElement('div'); box.id = 'toasts'; document.body.append(box); }
  const t = document.createElement('div');
  t.className = `toast ${kind}`;
  t.setAttribute('role', 'status');
  t.textContent = msg;
  box.append(t);
  setTimeout(() => t.remove(), kind === 'bad' ? 7000 : 3500);
}

/** 버튼을 누르는 동안 막고, 오류는 토스트로. */
export async function busy(btn, fn) {
  if (btn) btn.disabled = true;
  try { return await fn(); } catch (e) { toast(e.message, 'bad'); return undefined; } finally { if (btn) btn.disabled = false; }
}

export function evidencePanel(html) {
  const p = document.getElementById('panel');
  p.hidden = false;
  p.innerHTML = html;
  if (matchMedia('(max-width: 1040px)').matches) p.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

export function clearPanel(text = '규정이나 결과 행을 누르면 공고 원문 인용과 대조 결과가 여기에 나와요.') {
  const p = document.getElementById('panel');
  p.innerHTML = `<h3>근거</h3><p class="muted small">${esc(text)}</p>`;
}
