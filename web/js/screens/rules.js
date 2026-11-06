import { api } from '../api.js';
import { $, $$, L, badge, busy, esc, evidencePanel, toast } from '../ui.js';
import { refresh } from './project.js';

const GROUPS = [['conflict', '충돌'], ['preset_only', '프리셋만(누락 의심)'], ['notice_only', '공고 고유'], ['both', '둘 다']];
const DECISION = { apply: '적용', use_preset: '프리셋 값 사용', exclude: '해당 없음' };

export async function renderRules(el, p) {
  const confirmed = p.status !== 'draft';
  if (!p.rules.length) {
    const hasNotice = p.docs.some((d) => ['announcement', 'criteria'].includes(d.kind));
    el.innerHTML = `<section class="card"><h2>② 규정 확인</h2>
      <p class="muted small">AI가 공고에서 규정을 뽑고, 사업 프리셋(${esc(p.preset_name)})과 합쳐요. 값이 다르면 공고 값을 우선하고, 충돌과 누락 의심은 운영자가 하나씩 확인해요.</p>
      <div class="row" style="margin-top:14px">
        <button class="btn primary" id="extract" ${hasNotice && !p.job ? '' : 'disabled'}>AI로 공고 규정 뽑기</button>
        <button class="btn" id="preset-only" ${p.job ? 'disabled' : ''}>공고 없이 프리셋만으로</button>
        ${hasNotice ? '' : `<span class="small muted">공고문이 없어요. <a href="#/p/${p.id}/documents">① 서류</a>에서 올려 주세요.</span>`}
      </div></section>`;
    $(el, '#extract').onclick = (e) => busy(e.target, async () => { await api(`/api/projects/${p.id}/rules/extract`, {}); refresh(); });
    $(el, '#preset-only').onclick = (e) => busy(e.target, async () => { await api(`/api/projects/${p.id}/rules/preset-only`, {}); refresh(); });
    return;
  }

  const rules = Object.fromEntries(p.rules.map((r) => [r.id, r]));
  const g = p.rule_groups;
  const notice = p.data.notice || {};
  const unmatched = p.data.unmatched_evidence || [];
  let tab = sessionStorage.getItem(`uca.rtab.${p.id}`) || (g.conflict.length ? 'conflict' : g.preset_only.length ? 'preset_only' : 'notice_only');

  el.innerHTML = `
    <section class="card">
      <div class="row" style="justify-content:space-between"><h2>② 규정 확인</h2>
        ${confirmed ? badge('pass', '관문 통과') : p.blockers.length ? badge('warn', `확인 필요 ${p.blockers.length}건`) : badge('info', '확인 완료 · 관문 대기')}</div>
      <p class="muted small">${notice.summary?.title ? esc(notice.summary.title) : '공고 없이 사업 프리셋만 사용 중'} · 프리셋 ${esc(p.preset_name)}
        · 프리셋 값은 검증 전이라 위반이어도 '주의'로만 판정해요.</p>
      <div class="kpis" style="margin-top:12px">
        ${GROUPS.map(([k, t]) => `<div class="kpi"><span class="small muted">${t}</span><b>${g[k].length}</b></div>`).join('')}
      </div>
      ${unmatched.length ? `<p class="small warn-text" style="margin-top:10px">공고 원문에서 찾지 못한 인용 ${unmatched.length}건 — AI가 지어냈을 수 있어요. 해당 규정의 근거를 꼭 확인하세요.</p>` : ''}
    </section>
    <section class="card">
      <div class="tabs" id="tabs"></div>
      <div class="scroll" style="margin-top:10px"><table><thead><tr><th>ID</th><th>규정</th><th>등급</th><th>조건</th><th>근거</th><th>운영자 확인</th></tr></thead>
      <tbody id="list"></tbody></table></div>
    </section>
    ${(notice.operator_questions || []).length ? `<section class="card"><h2>운영자 질문</h2>
      <p class="muted small">공고만으로 정할 수 없어 운영자가 답해야 하는 것들이에요. 답에 따라 ③ 조건에 반영하세요.</p>
      <ul>${notice.operator_questions.map((q) => `<li><b>${esc(q.question)}</b><div class="small muted">${esc(q.reason)} ${q.related_rules?.length ? `(${q.related_rules.map(esc).join(', ')})` : ''}</div></li>`).join('')}</ul></section>` : ''}
    <section class="card">
      <div class="row">${confirmed
        ? `<button class="btn" id="reopen" ${p.status === 'approved' ? 'disabled' : ''}>규정 확인 다시 열기</button><span class="small muted">다시 열면 이후 단계는 규정을 다시 확인한 뒤 진행해요.</span>`
        : `<button class="btn primary" id="confirm" ${p.blockers.length ? 'disabled' : ''}>규정을 확인했어요</button>
           <span class="small muted">${p.blockers.length ? `충돌·누락 의심 ${p.blockers.length}건을 모두 확인해야 열려요.` : '확인하면 ③ 조건으로 넘어가요.'}</span>
           <button class="btn link" id="redo">공고 규정 다시 뽑기</button>`}</div>
    </section>`;

  const draw = () => {
    $(el, '#tabs').innerHTML = GROUPS.map(([k, t]) => `<button class="tab ${k === tab ? 'on' : ''}" data-k="${k}">${t} ${g[k].length}</button>`).join('');
    $$(el, '#tabs .tab').forEach((b) => { b.onclick = () => { tab = b.dataset.k; sessionStorage.setItem(`uca.rtab.${p.id}`, tab); draw(); }; });
    $(el, '#list').innerHTML = g[tab].map((id) => row(rules[id], confirmed)).join('') || '<tr><td colspan="6" class="muted">없음</td></tr>';
    $$(el, '#list tr[data-id]').forEach((tr) => { tr.onclick = (e) => { if (!e.target.closest('button')) showRule(rules[tr.dataset.id]); }; });
    $$(el, '#list [data-decide]').forEach((b) => { b.onclick = () => busy(b, async () => {
      const id = b.closest('tr').dataset.id;
      await api(`/api/projects/${p.id}/rules/${id}/decision`, { decision: b.dataset.decide });
      toast(`${id}: ${DECISION[b.dataset.decide]}`);
      refresh();
    }); });
  };
  draw();
  if ($(el, '#confirm')) $(el, '#confirm').onclick = (e) => busy(e.target, async () => { await api(`/api/projects/${p.id}/rules/confirm`, {}); location.hash = `#/p/${p.id}/conditions`; });
  if ($(el, '#reopen')) $(el, '#reopen').onclick = (e) => busy(e.target, async () => { await api(`/api/projects/${p.id}/rules/reopen`, {}); refresh(); });
  if ($(el, '#redo')) $(el, '#redo').onclick = (e) => busy(e.target, async () => { await api(`/api/projects/${p.id}/rules/extract`, {}); refresh(); });
}

function cond(r) {
  if (!r.condition) return '<span class="small muted">—</span>';
  const c = r.condition;
  const cur = r.decision === 'use_preset' && r.conflict_with ? r.conflict_with : c;
  return `<span class="mono small">${esc(cur.metric)} ${esc(cur.op)} ${esc(JSON.stringify(cur.value))}</span>`
    + (r.conflict_with ? `<div class="small warn-text">공고 ${esc(JSON.stringify(c.value))} · 프리셋 ${esc(JSON.stringify(r.conflict_with.value))}</div>` : '');
}

function evidenceMark(r) {
  const ev = r.evidence.filter((e) => e.matched === true || e.matched === false);
  if (!ev.length) return r.origin === 'preset' ? '<span class="small muted">출처 링크</span>' : '<span class="small muted">—</span>';
  return ev.every((e) => e.matched) ? badge('pass', '원문 일치') : badge('fail', '원문에 없음');
}

function row(r, confirmed) {
  const needs = ['conflict', 'missing_suspect'].includes(r.merge_flag);
  const options = r.merge_flag === 'conflict' ? ['apply', 'use_preset'] : ['apply', 'exclude'];
  const label = (d) => (r.merge_flag === 'conflict' && d === 'apply' ? '공고 값 적용' : DECISION[d]);
  const control = r.decision
    ? `${badge('pass', label(r.decision))}<div class="small muted">${esc(r.confirmed_by || '')}</div>`
    : needs ? (confirmed ? badge('warn', '미확인') : options.map((d) => `<button class="btn sm" data-decide="${d}">${label(d)}</button>`).join(' '))
      : '<span class="small muted">확인 불필요</span>';
  const redecide = r.decision && needs && !confirmed ? ` <button class="btn link sm" data-decide="${r.decision === options[0] ? options[1] : options[0]}">바꾸기</button>` : '';
  return `<tr class="pick" data-id="${esc(r.id)}"><td class="mono small">${esc(r.id)}</td>
    <td>${esc(r.item)}${r.verified ? '' : ' <span class="small muted">(미검증)</span>'}</td><td class="small">${L(r.grade)}</td>
    <td>${cond(r)}</td><td>${evidenceMark(r)}</td><td>${control}${redecide}</td></tr>`;
}

function showRule(r) {
  if (!r) return;
  evidencePanel(`
    <h3>${esc(r.item)}</h3>
    <p class="small muted">${esc(r.id)} · ${L(r.grade)} · ${L(r.method)} · ${L(r.origin)}${r.verified ? '' : ' · 미검증 프리셋'}</p>
    ${r.condition ? `<p class="mono small" style="margin-top:8px">${esc(r.condition.metric)} ${esc(r.condition.op)} ${esc(JSON.stringify(r.condition.value))} ${esc(r.condition.unit || '')}</p>` : ''}
    ${r.conflict_with ? `<p class="small" style="margin-top:6px">${badge('warn', '충돌')} 프리셋 값 <span class="mono">${esc(JSON.stringify(r.conflict_with.value))}</span> — 기본은 공고 값 우선</p>` : ''}
    ${r.evidence.map((e) => `<blockquote>${esc(e.quote)}<div class="small muted">${esc(e.location)}
      ${e.matched === true ? ' · 원문 일치' : e.matched === false ? ' · <span class="err">원문에서 찾지 못함</span>' : ''}
      ${e.url ? ` · <a href="${esc(e.url)}" target="_blank" rel="noopener noreferrer">출처 열기</a>` : ''}</div></blockquote>`).join('')}
    ${r.description ? `<p class="small" style="margin-top:8px">${esc(r.description)}</p>` : ''}
    ${r.on_violation ? `<p class="small" style="margin-top:6px"><b>위반 시</b> ${esc(r.on_violation)}</p>` : ''}
    ${r.decision ? `<p class="small" style="margin-top:6px"><b>운영자 확인</b> ${esc(DECISION[r.decision])} · ${esc(r.confirmed_by || '')} ${esc(r.decision_note || '')}</p>` : ''}`);
}
