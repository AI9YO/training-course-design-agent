import { MODE } from './state.js';

function stored(k) {
  try { return localStorage.getItem(k) || ''; } catch { return ''; }
}

export async function api(path, body, method) {
  const headers = { 'X-Operator': encodeURIComponent(stored('uca.operator')) };
  const role = stored('uca.role');
  if (role) headers['X-Role'] = role;   // 담당자별 권한: 서버가 역할로 요청을 검사한다
  const opts = { method: method || (body === undefined ? 'GET' : 'POST'), headers };
  if (body instanceof FormData) opts.body = body;
  else if (body !== undefined) { headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body); }
  const res = await fetch(path, opts);
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = data.detail;
    const msg = Array.isArray(d) ? d.map((x) => `${(x.loc || []).slice(-1)[0]}: ${x.msg}`).join(' · ')
      : d && typeof d === 'object' ? (d.errors || []).join(' · ') : d;
    const err = new Error(msg || `요청 실패 (${res.status})`);
    err.status = res.status; err.detail = d;
    throw err;
  }
  return data;
}

export const modeQ = `mode=${MODE}`;
