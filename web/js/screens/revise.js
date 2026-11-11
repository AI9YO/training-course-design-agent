import { api } from '../api.js';
import { $, $$, badge, busy, esc, icon, screenHead, src, toast } from '../ui.js';
import { refresh } from './project.js';
import { bindFindings, findingList, pickVersion, versionTabs } from './results.js';

const STATUS = { proposed: '제안', accepted: '선택', rejected: '반영 안 함', applied: '반영함' };

export async function renderRevise(el, p, r) {
  const no = pickVersion(p, r);
  const v = await api(`/api/projects/${p.id}/versions/${no}`);
  versionTabs(p, no, 'revise');
  const objective = v.findings.filter((f) => f.nature === 'objective' && f.severity === 'critical');
  const ambiguous = v.findings.filter((f) => f.nature === 'ambiguous' && !f.merged_into);
  const done = v.instructions.some((i) => i.status === 'applied');
  const locked = p.status === 'approved' || !!p.job;
  const ins = v.instructions.filter((i) => i.source === 'instructor');
  const directions = (v.debates || []).filter((d) => d.trigger === 'direction');
  const subjects = v.curriculum.courses.flatMap((c) => c.subjects);
  const inDispute = new Set(directions.flatMap((d) => [...d.up, ...d.down]));
  const why = p.status === 'approved' ? '승인된 과정은 승인을 취소해야 수정할 수 있어요.' : p.job ? '진행 중인 작업이 끝나면 할 수 있어요.' : '';

  el.innerHTML = `
    ${screenHead('5단계 · 수정', `v${no} 고쳐서 다음 버전 만들기`, `객관적인 위반(코드 판정)은 자동으로 수정 지시에 들어가요. 애매한 지적은 운영자가 골라요. 고른 지시와 직접 쓴 지시로 v${no}을 고친 새 버전을 만들어요.`)}
    ${done ? `<p class="small">${badge('info', '이미 수정본을 만든 버전')} 다시 수정하면 새 버전이 하나 더 생겨요.</p>` : ''}
    <div class="rev-cols">
      <section class="card rev-col ${objective.length ? '' : 'compact'}">
        <h2>${icon('refresh-cw')}자동 반영 ${src('calc')}</h2>
        ${objective.length ? `<p class="small muted">코드가 판정한 객관 문제예요. 따로 고르지 않아도 다음 버전에 들어가요.</p>${findingList(objective)}`
          : `<p class="small">${badge('pass', '없음')} 코드가 자동으로 고칠 위반이 없어요.</p>`}
      </section>
      <section class="card rev-col">
        <h2>${icon('user')}운영자 검증 ${src('ai', 'AI 제안')}</h2>
        <p class="small muted">반영할 지시를 고르세요. 판정·지적을 바탕으로 정리한 것이에요.</p>
        <fieldset class="formgroup"><legend class="sr-only">반영할 수정 지시</legend>
        <ul class="plain checks">${ins.map((i) => `<li><label>
          <input type="checkbox" value="${esc(i.id)}" ${i.status === 'proposed' || i.status === 'applied' ? 'checked' : ''} ${locked ? 'disabled' : ''}>
          <span>${esc(i.text)} ${i.status !== 'proposed' ? badge(i.status === 'applied' ? 'pass' : 'info', STATUS[i.status]) : ''}</span></label></li>`).join('')
          || '<li class="muted small">지시가 없어요.</li>'}</ul></fieldset>
        ${v.operator_review.length ? `<div class="warns"><b class="small">${icon('triangle-alert', 'sm')} 운영자 검토 필요 (편성표로 해결 안 되는 것)</b>
          <ul class="small">${v.operator_review.map((x) => `<li>${esc(x)}</li>`).join('')}</ul></div>` : ''}
        <label class="fl gap-top" for="free"><span>직접 지시 (자연어)</span></label>
        <textarea id="free" placeholder="예: 14주차 네트워크 교과를 12주차 앞으로 옮겨 주세요" ${locked ? 'disabled' : ''}></textarea>
        <details class="inner"><summary>${icon('lock', 'sm')} 바꾸지 않을 교과 잠그기</summary>
          <p class="small muted">잠근 교과는 수정본에서 그대로 두고, AI가 건드리면 코드가 원래대로 되돌려요.</p>
          <div class="lockgrid">${subjects.map((s) => `<label class="small"><input type="checkbox" class="lock" value="${esc(s.name)}" ${(v.locks || []).includes(s.name) ? 'checked' : ''} ${locked ? 'disabled' : ''}> ${esc(s.name)}</label>`).join('')}</div>
        </details>
      </section>
    </div>
    ${directions.length ? disputesHtml(directions, v, ins, locked) : ''}
    <section class="card">
      <h2>${icon('list-checks')}운영자 검증이 필요한 지적 ${ambiguous.length - inDispute.size}건 ${src('ai')}</h2>
      <p class="small muted">지적을 누르면 근거 서랍에 인용된 근거가 나와요. '지시에 넣기'는 위 직접 지시 칸에 제안을 더해요.
        ${inDispute.size ? `의견이 갈린 지적 ${inDispute.size}건은 위 '의견이 갈린 교과'에서 정해요.` : ''}</p>
      ${findingList(ambiguous.filter((f) => !inDispute.has(f.id)), { addable: !locked })}
    </section>
    <div class="sticky-foot" role="region" aria-label="수정본 만들기">
      <span class="small"><b id="sel-n">0</b>개 지시 선택 · 잠금 <b id="lock-n">0</b>개 · 자동 반영 ${objective.length}건${directions.length ? ` · 갈린 의견 <b id="dsp-n">0</b>/${directions.length} 정함` : ''}</span>
      <span class="small muted">${esc(why)}</span>
      <span class="spacer"></span>
      <button class="btn primary" id="go" type="button" ${locked ? 'disabled' : ''}>${icon('wand-sparkles', 'sm')}다음 버전 만들기</button>
    </div>`;

  const count = () => {
    $(el, '#sel-n').textContent = $$(el, '.checks input:checked').length;
    $(el, '#lock-n').textContent = $$(el, 'input.lock:checked').length;
    const dn = $(el, '#dsp-n');
    if (dn) dn.textContent = $$(el, '.dispute input[type=radio]:checked').filter((x) => x.value !== 'none').length;
  };
  bindDisputes(el, directions, v, ins, count);
  count();
  $$(el, '.checks input, input.lock').forEach((x) => { x.onchange = count; });
  bindFindings(el, v.findings);
  $$(el, '[data-debate]').forEach((b) => { b.onclick = () => busy(b, async () => {
    await api(`/api/projects/${p.id}/versions/${no}/debates/${b.dataset.debate}`, {});
    refresh();
  }); });
  $$(el, '[data-add]').forEach((b) => { b.onclick = () => {
    const t = $(el, '#free');
    t.value = (t.value ? `${t.value}\n` : '') + b.dataset.add;
    t.focus();
  }; });
  $(el, '#go').onclick = (e) => busy(e.currentTarget, async () => {
    const accepted = $$(el, '.checks input:checked').map((x) => x.value);
    const locks = $$(el, 'input.lock:checked').map((x) => x.value);
    const free = [$(el, '#free').value.trim(), ...disputeTexts(el, directions, v, ins)].filter(Boolean).join('\n');
    await api(`/api/projects/${p.id}/versions/${no}/revise`, { accepted, free_text: free, locks });
    location.hash = `#/p/${p.id}/generate`;
    refresh();
  });
}

const KIND = { claim: '주장', rebuttal: '반론', proposal: '합의안', consent: '동의', objection: '이의', withdraw: '철회' };
const STATUS_TXT = { agreed: ['pass', '합의'], no_consensus: ['warn', '미합의'], mediation: ['warn', '운영자 중재 필요'], open: ['info', '진행 중'] };

function threadHtml(th, locked) {
  const [cls, txt] = STATUS_TXT[th.status] || ['info', th.status];
  const r = th.result || {};
  const result = r.kind === 'agreement'
    ? `<p class="small"><b>토론 합의안</b> (#${r.no}, ${esc(r.by)}) ${esc(r.proposal)}
        ${locked ? '' : `<button class="btn link sm" type="button" data-add="${esc(r.proposal)}">${icon('plus', 'sm')}지시에 넣기</button>`}</p>`
    : r.kind === 'mediation' ? `<p class="small"><b>중재가 필요한 쟁점</b> ${esc(r.issue)}</p>`
      : `<div class="small"><b>양측 최선 근거</b><ul>${Object.entries(r.sides || {}).map(([s, x]) => `<li>${esc(s)}: ${esc(x.text)}</li>`).join('')}</ul></div>`;
  return `<details class="thread" open><summary>토론 ${badge(cls, txt)} · 댓글 ${th.comments.length}개 · ${th.participants.map((x) => esc(x.name)).join(', ')}</summary>
    ${result}
    <ol class="plain small">${th.comments.map((c) => `<li class="cmt ${c.valid ? '' : 'invalid'}"><b>#${c.no}</b> ${esc(c.author)} · ${KIND[c.kind] || c.kind}
      ${c.refs.length ? `<span class="muted">→ ${c.refs.map((x) => `#${x}`).join(' ')}</span>` : ''} <span class="muted">${c.round}라운드</span>
      ${c.valid ? '' : badge('fail', c.blinded || '무효')}
      <div>${esc(c.text)}</div>${c.proposal ? `<div><b>합의안</b> ${esc(c.proposal)}</div>` : ''}
      ${c.evidence.length ? `<div class="muted">근거: ${c.evidence.map(esc).join(' / ')}</div>` : ''}
      ${c.flags.length ? `<div class="warn-text">사회자: ${c.flags.map(esc).join(' / ')}</div>` : ''}</li>`).join('')}</ol></details>`;
}

// ── 의견이 갈린 교과(§4.3 방향 충돌): 같은 교과를 한쪽은 늘리자, 한쪽은 줄이자고 할 때 운영자가 하나를 고른다 ──
const UP = /늘리|늘려|증가|추가|앞당|확대|보강|더 많/;
const DOWN = /줄이|줄여|감소|축소|삭제|미루|뒤로|빼/;
const dirOf = (t) => { const u = UP.test(t); const d = DOWN.test(t); return u && !d ? 'up' : d && !u ? 'down' : null; };
const SIDE = { up: { t: '늘리자 · 앞당기자', i: 'arrow-up' }, down: { t: '줄이자 · 미루자', i: 'arrow-down' } };

/** 이미 고른 AI 수정 지시 중 이 교과를 한 방향으로 다루는 것 */
function matchingInstruction(d, ins) {
  // AI 지시는 교과명을 줄여 쓰기도 한다('C# 프로그래밍과 자료구조(3~5주)') → 교과명 앞 세 낱말로 맞춘다
  const words = d.subject.split(/\s+/);
  const key = words.slice(0, Math.min(3, words.length)).join(' ');
  const norm = (t) => t.replace(/\s+/g, ' ');
  return ins.map((x, n) => ({ ...x, n: n + 1, dir: norm(x.text).includes(key) ? dirOf(x.text) : null })).filter((x) => x.dir);
}

function who(f) {
  const m = f.problem.match(/\(([^()]+)\)\s*$/);
  return m ? m[1] : (f.source === 'reviewer' ? '심사위원' : '');
}

function disputesHtml(directions, v, ins, locked) {
  const byId = (id) => v.findings.find((f) => f.id === id);
  return `<section class="card disputes">
    <h2>${icon('scale')}의견이 갈린 교과 ${directions.length}건 ${badge('warn', '방향 충돌')} ${src('ai')}</h2>
    <p class="small muted">같은 교과를 두고 평가자들의 제안이 반대 방향이에요. 한쪽을 고르면 그 제안이 다음 버전 지시에 들어가요.
      고르기 어렵다면 AI 토론으로 근거를 겨뤄 합의안을 받아 볼 수 있어요.</p>
    ${directions.map((d) => {
      const match = matchingInstruction(d, ins).filter((x) => x.status !== 'rejected');
      const pre = match.length === 1 ? match[0].dir : (d.thread?.result?.kind === 'agreement' ? 'agreed' : 'none');
      const opt = (dir) => {
        const fs = d[dir].map(byId).filter(Boolean);
        const people = [...new Set(fs.map(who).filter(Boolean))].join(', ');
        const rank = fs.map((f) => (f.tags.find((t) => t.startsWith('근거 ')) || '')).find(Boolean) || '';
        return `<label class="dsp-opt ${dir}">
          <input type="radio" name="dsp-${esc(d.id)}" value="${dir}" ${pre === dir ? 'checked' : ''} ${locked ? 'disabled' : ''}>
          <span class="dsp-body"><span class="dsp-head">${icon(SIDE[dir].i)}<b>${SIDE[dir].t}</b>
            ${fs[0]?.consistency ? `<span class="small muted">${esc(fs[0].consistency)}</span>` : ''}</span>
            ${fs.map((f) => `<span class="dsp-sug">${esc(f.suggestion)}</span>`).join('')}
            <span class="small muted">${people ? `의견: ${esc(people)}` : ''}${rank ? ` · ${esc(rank)}` : ''}</span>
            <span class="row">${fs.map((f) => `<button class="btn link sm" type="button" data-fid="${esc(f.id)}">${icon('quote', 'sm')}근거 보기</button>`).join('')}</span>
          </span></label>`;
      };
      const agreed = d.thread?.result?.kind === 'agreement';
      return `<fieldset class="dispute" data-did="${esc(d.id)}">
        <legend><b>${esc(d.subject)}</b> — 시간·순서를 늘릴까요, 줄일까요?</legend>
        ${match.length ? `<p class="small dsp-note">${icon('info', 'sm')} 위 AI 수정 지시 ${match.map((x) => `${x.n}번`).join('·')}이 이미
          '${match.map((x) => SIDE[x.dir].t.split(' ')[0]).join('·')}' 쪽이에요. 반대쪽을 고르면 그 지시는 빼요.</p>` : ''}
        <div class="dsp-opts">${opt('up')}${opt('down')}</div>
        <div class="dsp-alt">
          ${agreed ? `<label class="small"><input type="radio" name="dsp-${esc(d.id)}" value="agreed" ${pre === 'agreed' ? 'checked' : ''} ${locked ? 'disabled' : ''}>
            토론 합의안 따르기: ${esc(d.thread.result.proposal)}</label>` : ''}
          <label class="small"><input type="radio" name="dsp-${esc(d.id)}" value="none" ${pre === 'none' ? 'checked' : ''} ${locked ? 'disabled' : ''}>
            이번에는 정하지 않기(이 교과는 그대로 두기)</label>
          ${d.thread ? '' : `<button class="btn sm" type="button" data-debate="${esc(d.id)}" ${locked ? 'disabled' : ''}>${icon('users', 'sm')}AI 토론으로 합의안 받기</button>
            <span class="small muted">평가자 최대 4명 × 2~3라운드 + 사회자 · 근거 없는 반론은 무효</span>`}
        </div>
        ${d.thread ? threadHtml(d.thread, locked) : ''}
      </fieldset>`;
    }).join('')}
  </section>`;
}

function bindDisputes(el, directions, v, ins, count) {
  directions.forEach((d) => {
    const match = matchingInstruction(d, ins);
    $$(el, `input[name="dsp-${CSS.escape(d.id)}"]`).forEach((r) => {
      r.onchange = () => {
        // 반대 방향의 AI 지시는 뺀다(되돌리기 가능). 같은 방향 지시는 켠다
        const off = [];
        match.forEach((x) => {
          const cb = $(el, `.checks input[value="${CSS.escape(x.id)}"]`);
          if (!cb || !['up', 'down'].includes(r.value)) return;
          if (x.dir !== r.value && cb.checked) { cb.checked = false; off.push(cb); }
          if (x.dir === r.value && !cb.checked) cb.checked = true;
        });
        count();
        if (off.length) {
          toast(`반대 방향인 AI 수정 지시 ${off.length}개를 뺐어요`, 'ok', () => { off.forEach((cb) => { cb.checked = true; }); count(); });
        }
      };
    });
  });
  count();
}

/** 고른 쪽의 제안을 지시 문장으로. 같은 방향의 AI 지시가 이미 체크돼 있으면 중복으로 넣지 않는다 */
function disputeTexts(el, directions, v, ins) {
  const out = [];
  directions.forEach((d) => {
    const val = $(el, `input[name="dsp-${CSS.escape(d.id)}"]:checked`)?.value;
    if (!val || val === 'none') return;
    if (val === 'agreed') { out.push(`[의견이 갈린 교과 · ${d.subject}] 토론 합의안: ${d.thread.result.proposal}`); return; }
    const covered = matchingInstruction(d, ins).some((x) => x.dir === val && $(el, `.checks input[value="${CSS.escape(x.id)}"]`)?.checked);
    if (covered) return;
    d[val].map((id) => v.findings.find((f) => f.id === id)).filter(Boolean)
      .forEach((f) => out.push(`[의견이 갈린 교과 · ${d.subject} · ${SIDE[val].t.split(' ')[0]}] ${f.suggestion}`));
  });
  return out;
}
