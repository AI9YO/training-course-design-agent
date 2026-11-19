import { api } from '../api.js';
import { $, $$, L, badge, busy, esc, evidencePanel, icon, quote, safeUrl, screenHead, share, src, toast } from '../ui.js';
import { state } from '../state.js';
import { refresh } from './project.js';

const GROUPS = [['conflict', '충돌', '공고와 프리셋 값이 달라요'], ['preset_only', '프리셋에만 있음', '공고에 없어 누락인지 확인해요'],
  ['notice_only', '공고에만 있음', '이 공고의 고유 규정이에요'], ['both', '양쪽 일치', '공고와 프리셋이 같아요']];
const DECISION = { apply: '적용', use_preset: '프리셋 값 사용', exclude: '해당 없음' };
const GRADE_CLS = { required: 'fail', conditional: 'warn', recommended: 'info' };

const prevLeft = new Map();   // 과정별 직전 '남은 결정' 수(바뀔 때만 배지를 튀게)

export async function renderRules(el, p) {
  const confirmed = p.status !== 'draft';
  if (!p.rules.length) {
    const hasNotice = p.docs.some((d) => ['announcement', 'criteria'].includes(d.kind));
    el.innerHTML = `
      ${screenHead('2단계 · 규정 확인', '공고에서 규정 뽑기',
        `AI가 공고에서 규정을 뽑고 사업 프리셋(${esc(p.preset_name)})과 합쳐요. 값이 다르면 공고 값을 우선하고, 충돌과 누락 의심은 운영자가 하나씩 확인해요.`)}
      <section class="card">
        <div class="row">
          <button class="btn primary lg" id="extract" data-perm="work" ${hasNotice && !p.job ? '' : 'disabled'}>${icon('sparkles', 'sm')}AI로 공고 규정 뽑기</button>
          <button class="btn" id="preset-only" data-perm="work" ${p.job ? 'disabled' : ''}>공고 없이 프리셋만으로</button>
        </div>
        <p class="small muted rules-note">${hasNotice ? '보통 1~2분 걸려요. 화면을 떠나도 계속돼요.' : `공고문이 없어요. <a href="#/p/${p.id}/documents">1단계 서류</a>에서 올려 주세요.`}</p>
      </section>`;
    $(el, '#extract').onclick = (e) => busy(e.target, async () => { await api(`/api/projects/${p.id}/rules/extract`, {}); refresh(); });
    $(el, '#preset-only').onclick = (e) => busy(e.target, async () => { await api(`/api/projects/${p.id}/rules/preset-only`, {}); refresh(); });
    return;
  }

  const rules = Object.fromEntries(p.rules.map((r) => [r.id, r]));
  const g = p.rule_groups;
  const notice = p.data.notice || {};
  const unmatched = p.data.unmatched_evidence || [];
  let tab = sessionStorage.getItem(`uca.rtab.${p.id}`) || (g.conflict.length ? 'conflict' : g.preset_only.length ? 'preset_only' : 'notice_only');
  const left = p.blockers.length;
  const bump = prevLeft.has(p.id) && prevLeft.get(p.id) !== left;
  prevLeft.set(p.id, left);
  const status = `<span class="${bump ? 'bump' : ''}">${confirmed ? badge('pass', '관문 통과') : left ? badge('warn', `남은 결정 ${left}건`) : badge('info', '확인 완료 · 관문 대기')}</span>`;

  el.innerHTML = `
    ${screenHead('2단계 · 규정 확인', '규정 확인하기',
      `${notice.summary?.title ? `<b>${esc(notice.summary.title)}</b><br>` : '공고 없이 사업 프리셋만 쓰고 있어요.<br>'}프리셋 ${esc(p.preset_name)} · 규정 ${p.rules.length}건. 프리셋 값은 1차 출처로 검증되기 전이라 위반이어도 '주의'로만 판정해요.`, status)}
    <div class="rgroups" id="tabs" role="group" aria-label="규정 묶음 고르기"></div>
    ${unmatched.length ? `<section class="card rules-alert" role="note">${icon('triangle-alert')}<p class="small">공고 원문에서 찾지 못한 인용 ${unmatched.length}건 — AI가 지어냈을 수 있어요. 해당 규정의 근거를 꼭 확인하세요.</p></section>` : ''}
    <section class="card">
      <div class="scroll"><table class="rules-table"><thead><tr><th><span class="sr-only">펼치기</span></th><th>규정</th><th>등급</th><th>조건</th><th>근거</th><th>운영자 확인</th></tr></thead>
      <tbody id="list"></tbody></table></div>
    </section>
    ${(notice.operator_questions || []).length ? `<details class="sec" ${confirmed ? '' : 'open'}><summary>${icon('circle-help')}운영자 질문 <span class="muted">${notice.operator_questions.length}</span>${icon('chevron-down', 'chev')}</summary>
      <div class="sec-body"><p class="muted small">공고만으로 정할 수 없어 운영자가 답해야 하는 것들이에요. 답에 따라 3단계 조건에 반영하세요.</p>
      <ul class="plain rules-qs">${notice.operator_questions.map((q) => `<li><b>${esc(q.question)}</b><div class="small muted">${esc(q.reason)} ${q.related_rules?.length ? `(${q.related_rules.map(esc).join(', ')})` : ''}</div></li>`).join('')}</ul></div></details>` : ''}
    <div class="sticky-foot">${confirmed
      ? `<button class="btn" id="reopen" data-perm="rules" ${p.status === 'approved' ? 'disabled' : ''}>${icon('lock-open', 'sm')}규정 확인 다시 열기</button><span class="small muted">다시 열면 이후 단계는 규정을 다시 확인한 뒤 진행해요.</span>`
      : `<button class="btn primary" id="confirm" data-perm="rules" ${left ? 'disabled aria-describedby="gate-why"' : ''}>${icon('lock', 'sm')}규정을 확인했어요</button>
         <span class="small ${left ? 'warn-text' : 'muted'}" id="gate-why">${left ? `충돌·누락 의심 ${left}건을 모두 정해야 관문이 열려요.` : '확인하면 3단계 조건으로 넘어가요.'}</span>
         <span class="spacer"></span><button class="btn link" id="redo" data-perm="work">공고 규정 다시 뽑기</button>`}</div>`;

  const open = new Set();
  const total = GROUPS.reduce((n, [k]) => n + g[k].length, 0);
  const draw = () => {
    $(el, '#tabs').innerHTML = GROUPS.map(([k, t, h]) => `<button class="rgroup ${k === tab ? 'on' : ''} ${k === 'conflict' && g[k].length ? 'warn' : ''}" type="button" data-k="${k}" aria-pressed="${k === tab}">
      <span class="k">${t}</span><span class="v">${g[k].length}</span>${share(g[k].length, total)}<span class="h">${h}</span></button>`).join('');
    $$(el, '#tabs .rgroup').forEach((b) => { b.onclick = () => { tab = b.dataset.k; sessionStorage.setItem(`uca.rtab.${p.id}`, tab); draw(); }; });
    $(el, '#list').innerHTML = g[tab].map((id) => row(rules[id], confirmed, open.has(id))).join('') || '<tr><td colspan="6" class="muted">이 묶음에는 규정이 없어요.</td></tr>';
    $$(el, '#list [data-toggle]').forEach((b) => { b.onclick = () => { const id = b.dataset.toggle; if (open.has(id)) open.delete(id); else open.add(id); draw(); $(el, `[data-toggle="${CSS.escape(id)}"]`)?.focus(); }; });
    $$(el, '#list [data-show]').forEach((b) => { b.onclick = () => showRule(rules[b.dataset.show]); });
    $$(el, '#list [data-decide]').forEach((b) => { b.onclick = () => busy(b, async () => {
      const id = b.closest('[data-id]').dataset.id;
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
  if (!ev.length) return r.origin === 'preset' ? '<span class="small muted">프리셋 출처</span>' : '<span class="small muted">—</span>';
  return ev.every((e) => e.matched) ? badge('pass', '원문 일치') : badge('fail', '원문에 없음');
}

function originChip(r) {
  const t = { preset: '프리셋', notice: '공고', both: '공고+프리셋' }[r.origin] || r.origin;
  return `<span class="b ${r.origin === 'preset' ? 'info' : 'calc'}">${esc(t)}</span>${r.verified ? '' : ' <span class="b unverified">미검증</span>'}`;
}

function row(r, confirmed, opened) {
  const needs = ['conflict', 'missing_suspect'].includes(r.merge_flag);
  const options = r.merge_flag === 'conflict' ? ['apply', 'use_preset'] : ['apply', 'exclude'];
  const label = (d) => (r.merge_flag === 'conflict' && d === 'apply' ? '공고 값 적용' : DECISION[d]);
  const control = r.decision
    ? `${badge('pass', label(r.decision))}<div class="small muted">${esc(r.confirmed_by || '')}</div>`
    : needs ? (confirmed ? badge('warn', '미확인') : `<div class="row rules-decide">${options.map((d, i) => `<button class="btn sm ${i === 0 ? 'primary' : ''}" type="button" data-perm="rules" data-decide="${d}">${label(d)}</button>`).join('')}</div>`)
      : '<span class="small muted">확인 불필요</span>';
  const redecide = r.decision && needs && !confirmed ? ` <button class="btn link sm" type="button" data-perm="rules" data-decide="${r.decision === options[0] ? options[1] : options[0]}">바꾸기</button>` : '';
  const id = esc(r.id);
  const detail = opened ? `<tr class="rules-detail" data-id="${id}"><td></td><td colspan="5">
      ${r.evidence.length ? r.evidence.map((e) => evQuote(r, e)).join('') : '<p class="small muted">인용 근거가 없어요.</p>'}
      ${r.description ? `<p class="small">${esc(r.description)}</p>` : ''}
      <button class="btn link sm" type="button" data-show="${id}">${icon('panel-right', 'sm')}근거 서랍에서 보기</button></td></tr>` : '';
  return `<tr data-id="${id}" class="${opened ? 'sel' : ''}">
    <td><button class="icon-btn" type="button" data-toggle="${id}" aria-expanded="${opened}" aria-label="${esc(r.item)} 근거 ${opened ? '접기' : '펼치기'}">${icon(opened ? 'chevron-down' : 'chevron-right')}</button></td>
    <td><b>${esc(r.item)}</b><div class="small muted rules-meta"><span class="mono">${id}</span> ${originChip(r)}</div></td>
    <td><span class="b ${GRADE_CLS[r.grade] || 'info'}">${L(r.grade)}</span></td>
    <td>${cond(r)}</td><td>${evidenceMark(r)}</td><td>${control}${redecide}</td></tr>${detail}`;
}

function evQuote(r, e, link = false) {
  // 템플릿 근거(source_id 있음)는 템플릿 화면의 근거 문서로 이어 준다. 같은 규칙에 공고 근거와 템플릿 근거가 섞일 수 있어 근거마다 판단
  const fromTpl = !!e.source_id || (r.origin === 'preset' && e.matched == null);
  const pid = state.project?.preset_id;
  const href = safeUrl(e.url);
  const meta = `${src(fromTpl ? 'calc' : 'notice', fromTpl ? '템플릿 근거' : '공고 원문')} ${esc(e.location)}
    ${e.matched === true ? ' · 원문 일치' : e.matched === false ? ' · <span class="err">원문에서 찾지 못함</span>' : ''}
    ${link && href ? ` · <a href="${esc(href)}" target="_blank" rel="noopener noreferrer">출처 열기</a>` : ''}
    ${link && fromTpl && pid ? ` · <a href="#/templates/${encodeURIComponent(pid)}/sources">템플릿에서 보기</a>` : ''}`;
  return quote(e.quote, e.matched, meta);
}

function showRule(r) {
  if (!r) return;
  evidencePanel(`
    <h3>${esc(r.item)}</h3>
    <p class="small muted">${esc(r.id)} · ${L(r.grade)} · ${L(r.method)} · ${L(r.origin)}${r.verified ? '' : ' · 미검증 프리셋'}</p>
    ${r.condition ? `<p class="mono small">${esc(r.condition.metric)} ${esc(r.condition.op)} ${esc(JSON.stringify(r.condition.value))} ${esc(r.condition.unit || '')}</p>` : ''}
    ${r.conflict_with ? `<p class="small">${badge('warn', '충돌')} 프리셋 값 <span class="mono">${esc(JSON.stringify(r.conflict_with.value))}</span> — 기본은 공고 값 우선</p>` : ''}
    ${r.evidence.map((e) => evQuote(r, e, true)).join('')}
    ${r.description ? `<p class="small">${esc(r.description)}</p>` : ''}
    ${r.on_violation ? `<p class="small"><b>위반 시</b> ${esc(r.on_violation)}</p>` : ''}
    ${r.decision ? `<p class="small"><b>운영자 확인</b> ${esc(DECISION[r.decision])} · ${esc(r.confirmed_by || '')} ${esc(r.decision_note || '')}</p>` : ''}`, '규정 근거');
}
