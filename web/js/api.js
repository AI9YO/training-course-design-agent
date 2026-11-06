import { MODE } from './state.js';

function operator() {
  try { return localStorage.getItem('uca.operator') || ''; } catch { return ''; }
}

export async function api(path, body, method) {
  const headers = { 'X-Operator': encodeURIComponent(operator()) };
  const opts = { method: method || (body === undefined ? 'GET' : 'POST'), headers };
  if (body instanceof FormData) opts.body = body;
  else if (body !== undefined) { headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body); }
  const res = await fetch(path, opts);
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = data.detail;
    const msg = Array.isArray(d) ? d.map((x) => `${(x.loc || []).slice(-1)[0]}: ${x.msg}`).join(' · ') : d;
    throw new Error(msg || `요청 실패 (${res.status})`);
  }
  return data;
}

export const modeQ = `mode=${MODE}`;
