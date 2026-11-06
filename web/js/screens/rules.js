import { api } from '../api.js';
import { state } from '../state.js';

const GROUPS = [
  ['conflict', '충돌'], ['preset_only', '프리셋만(누락 의심)'], ['notice_only', '공고 고유'], ['both', '둘 다'],
];
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const L = (k) => state.labels[k] || k;
const badge = (st) => `<span class="b ${st}">${L(st)}</span>`;

export async function renderRules(el) {
  const presets = await api('/api/presets');
  el.innerHTML = `
    <section class="card">
      <h2>② 규정 확인</h2>
      <p class="muted small">사업 프리셋과 공고에서 뽑은 규정을 합쳐 편성표를 코드로 검사해요. 프리셋 값은 아직 검증 전이라 위반이어도 '주의'로만 표시해요.</p>
      <div class="row" style="margin-top:12px">
        <select id="preset">${presets.map((p) => `<option value="${p.id}" ${p.id === 'kdt_regular' ? 'selected' : ''}>${esc(p.name)} (${p.rules})</option>`).join('')}</select>
        <button class="btn primary" id="run">가상 공고로 검사하기</button>
        <span class="small muted" id="msg"></span>
      </div>
    </section>
    <div id="out"></div>`;
  el.querySelector('#run').addEventListener('click', () => run(el));
  if (state.result) draw(el.querySelector('#out'), state.result);
}

async function run(el) {
  const msg = el.querySelector('#msg');
  msg.textContent = '검사 중…';
  try {
    const demo = await api('/api/samples/demo');
    state.result = await api('/api/rules/check', {
      preset_id: el.querySelector('#preset').value, notice_text: demo.notice_text, curriculum_f3: demo.curriculum_f3,
    });
    msg.textContent = '';
    draw(el.querySelector('#out'), state.result);
  } catch (e) {
    msg.innerHTML = `<span class="err">${esc(e.message)}</span>`;
  }
}

function draw(out, res) {
  const rules = Object.fromEntries(res.rules.map((r) => [r.id, r]));
  const rep = res.report;
  let tab = res.groups.conflict.length ? 'conflict' : 'preset_only';
  out.innerHTML = `
    <section class="card">
      <h2>검사 결과 <span class="b calc">계산</span></h2>
      <div class="kpis" style="margin-top:10px">
        <div class="kpi"><span class="small muted">판정</span><b>${rep.passed ? '통과' : '위반 있음'}</b></div>
        <div class="kpi"><span class="small muted">필수 위반</span><b>${rep.required_violations}</b></div>
        <div class="kpi"><span class="small muted">조건부 위반</span><b>${rep.conditional_violations}</b></div>
        <div class="kpi"><span class="small muted">확인해야 할 규정</span><b>${res.gate_blockers.length}</b></div>
      </div>
      ${rep.courses.map((c) => `
        <h3 style="margin:18px 0 6px">${esc(c.course)} ${badge(c.passed ? 'pass' : 'fail')}</h3>
        <div class="scroll"><table><thead><tr><th>규정</th><th>기준</th><th>실제</th><th>결과</th><th>출처</th></tr></thead><tbody>
        ${c.results.filter((r) => r.status !== 'pass').map((r) => `
          <tr class="pick" data-id="${r.rule_id}"><td>${esc(r.item)}</td><td class="mono small">${esc(r.criterion)}</td>
          <td class="mono">${esc(r.actual)}</td><td>${badge(r.status)}</td><td class="small">${L(r.origin)}</td></tr>`).join('')
          || '<tr><td colspan="5" class="muted">통과하지 못한 규정이 없어요.</td></tr>'}
        ${c.integrity_issues.map((i) => `<tr><td colspan="5">${badge('fail')} ${esc(i)}</td></tr>`).join('')}
        </tbody></table></div>`).join('')}
    </section>
    <section class="card">
      <h2>규정 목록</h2>
      <p class="muted small">충돌과 누락 의심을 모두 확인해야 다음 단계로 넘어갈 수 있어요(관문 연결은 Phase 1).</p>
      <div class="tabs" id="tabs" style="margin:10px 0"></div>
      <div class="scroll"><table><thead><tr><th>ID</th><th>규정</th><th>등급</th><th>방식</th><th>근거 대조</th></tr></thead><tbody id="list"></tbody></table></div>
    </section>`;

  const drawList = () => {
    out.querySelector('#tabs').innerHTML = GROUPS.map(([k, t]) =>
      `<button class="tab ${k === tab ? 'on' : ''}" data-k="${k}">${t} ${res.groups[k].length}</button>`).join('');
    out.querySelectorAll('.tab').forEach((b) => b.addEventListener('click', () => { tab = b.dataset.k; drawList(); }));
    out.querySelector('#list').innerHTML = res.groups[tab].map((id) => {
      const r = rules[id];
      const ev = r.evidence.filter((e) => e.matched !== null && e.matched !== undefined);
      const m = ev.length ? (ev.every((e) => e.matched) ? badge('pass') : badge('warn')) : '<span class="small muted">—</span>';
      return `<tr class="pick" data-id="${id}"><td class="mono small">${id}</td><td>${esc(r.item)}</td>
        <td>${L(r.grade)}</td><td>${L(r.method)}</td><td>${m}</td></tr>`;
    }).join('') || '<tr><td colspan="5" class="muted">없음</td></tr>';
    bindPick(out, rules);
  };
  drawList();
  bindPick(out, rules);
}

function bindPick(root, rules) {
  root.querySelectorAll('tr.pick').forEach((tr) => tr.onclick = () => showEvidence(rules[tr.dataset.id]));
}

function showEvidence(r) {
  if (!r) return;
  const c = r.condition;
  document.getElementById('panel').innerHTML = `
    <h3>${esc(r.item)}</h3>
    <p class="small muted">${esc(r.id)} · ${L(r.grade)} · ${L(r.origin)}${r.verified ? '' : ' · 미검증 프리셋'}</p>
    ${c ? `<p class="mono small" style="margin-top:8px">${esc(c.metric)} ${esc(c.op)} ${esc(JSON.stringify(c.value))}</p>` : ''}
    ${r.conflict_with ? `<p class="small" style="margin-top:6px">${badge('warn')} 프리셋 값: <span class="mono">${esc(JSON.stringify(r.conflict_with.value))}</span> — 공고 값을 우선 적용</p>` : ''}
    ${r.evidence.map((e) => `<blockquote>${esc(e.quote)}<div class="small muted">${esc(e.location)}
      ${e.matched === true ? ' · 원문 일치' : e.matched === false ? ' · <span class="err">원문에서 찾지 못함</span>' : ''}
      ${e.url ? ` · <a href="${esc(e.url)}" target="_blank" rel="noopener">출처</a>` : ''}</div></blockquote>`).join('')}
    ${r.description ? `<p class="small" style="margin-top:8px">${esc(r.description)}</p>` : ''}
    ${r.on_violation ? `<p class="small" style="margin-top:6px"><b>위반 시</b> ${esc(r.on_violation)}</p>` : ''}`;
  // 좁은 화면에서는 근거 패널이 아래로 내려가므로 눌린 근거가 보이게 이동
  if (matchMedia('(max-width: 1040px)').matches) document.getElementById('panel').scrollIntoView({ behavior: 'smooth', block: 'start' });
}
