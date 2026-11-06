import { api } from '../api.js';
import { $, $$, L, badge, busy, esc } from '../ui.js';
import { refresh } from './project.js';
import { pickVersion, versionTabs } from './results.js';

const STATUS = { proposed: '제안', accepted: '선택', rejected: '반영 안 함', applied: '반영함' };

export async function renderRevise(el, p, r) {
  const no = pickVersion(p, r);
  const v = await api(`/api/projects/${p.id}/versions/${no}`);
  const objective = v.findings.filter((f) => f.nature === 'objective' && f.severity === 'critical');
  const ambiguous = v.findings.filter((f) => f.nature === 'ambiguous' && !f.merged_into);
  const done = v.instructions.some((i) => i.status === 'applied');
  const locked = p.status === 'approved' || !!p.job;
  el.innerHTML = `
    <section class="card">
      <h2>⑤ 수정</h2>
      ${versionTabs(p, no, 'revise')}
      <p class="muted small" style="margin-top:8px">객관적인 위반(코드 판정)은 자동으로 수정 지시에 들어가요. 애매한 지적은 운영자가 골라요. 고른 지시와 직접 쓴 지시로 v${no}을 고친 새 버전을 만들어요.</p>
      ${done ? `<p class="small">${badge('info', '이미 수정본을 만든 버전')} 다시 수정하면 새 버전이 하나 더 생겨요.</p>` : ''}
    </section>
    <section class="card">
      <h2>자동 반영 (객관 문제) <span class="b calc">계산</span></h2>
      ${objective.length ? `<ul>${objective.map((f) => `<li>${esc(f.problem)}<div class="small muted">${esc(f.suggestion)}</div></li>`).join('')}</ul>`
        : '<p class="small muted">자동으로 고칠 위반이 없어요.</p>'}
    </section>
    <section class="card">
      <h2>수정 지시 <span class="b">AI 제안</span></h2>
      <p class="muted small">반영할 지시를 고르세요. 판정·지적을 바탕으로 정리한 것이에요.</p>
      <ul class="plain checks">${v.instructions.filter((i) => i.source === 'instructor').map((i) => `<li><label>
        <input type="checkbox" value="${esc(i.id)}" ${i.status === 'proposed' || i.status === 'applied' ? 'checked' : ''} ${locked ? 'disabled' : ''}>
        <span>${esc(i.text)} ${i.status !== 'proposed' ? badge(i.status === 'applied' ? 'pass' : 'info', STATUS[i.status]) : ''}</span></label></li>`).join('')
        || '<li class="muted small">지시가 없어요.</li>'}</ul>
      ${v.operator_review.length ? `<h3 style="font-size:15px;margin-top:12px">운영자 검토 필요 (편성표로 해결 안 되는 것)</h3>
        <ul class="small">${v.operator_review.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
      <label class="fl" style="margin-top:12px"><span>직접 지시 (자연어)</span>
        <textarea id="free" placeholder="예: 14주차 네트워크 교과를 12주차 앞으로 옮겨 주세요" ${locked ? 'disabled' : ''}></textarea></label>
      <details style="margin-top:10px"><summary>바꾸지 않을 교과 잠그기 (c8b)</summary>
        <p class="small muted">잠근 교과는 수정본에서 그대로 두고, AI가 건드리면 코드가 원래대로 되돌려요.</p>
        <div class="lockgrid">${v.curriculum.courses.flatMap((c) => c.subjects).map((s) => `<label class="small"><input type="checkbox" class="lock" value="${esc(s.name)}" ${(v.locks || []).includes(s.name) ? 'checked' : ''} ${locked ? 'disabled' : ''}> ${esc(s.name)}</label>`).join('')}</div>
      </details>
      <div class="row" style="margin-top:10px">
        <button class="btn primary" id="go" ${locked ? 'disabled' : ''}>선택한 지시로 수정본 만들기</button>
        <span class="small muted">${p.status === 'approved' ? '승인된 과정은 승인을 취소해야 수정할 수 있어요.' : p.job ? '진행 중인 작업이 끝나면 할 수 있어요.' : ''}</span>
      </div>
    </section>
    ${(v.debates || []).filter((d) => d.trigger === 'direction').length ? `<section class="card"><h2>미합의 쟁점 ${v.debates.filter((d) => d.trigger === 'direction').length}건 <span class="b warn">방향 충돌</span></h2>
      <p class="muted small">같은 교과에 서로 반대 방향의 제안이 있어요. 한쪽을 골라 지시에 넣거나, 에이전트 토론을 열어 합의안을 받아 보세요
        (참여자 최대 4명 × 2~3라운드 + 사회자, 근거 없는 반론·이의는 무효 처리).</p>
      ${v.debates.filter((d) => d.trigger === 'direction').map((d) => {
        const pick = (ids) => ids.map((id) => v.findings.find((f) => f.id === id)).filter(Boolean);
        const side = (t, fs) => `<div class="axis"><b class="small">${t}</b><ul class="small plain">${fs.map((f) => `<li>${esc(f.suggestion)}
          <div class="muted">${esc(f.problem)} · ${esc((f.tags.find((x) => x.startsWith('근거 ')) || ''))}</div>
          ${locked ? '' : `<button class="btn link sm" data-add="${esc(f.suggestion)}">이 쪽으로</button>`}</li>`).join('')}</ul></div>`;
        return `<h3 style="font-size:15px;margin-top:10px">${esc(d.subject)}</h3><div class="axes">${side('늘리기·앞당기기', pick(d.up))}${side('줄이기·미루기', pick(d.down))}</div>
          ${d.thread ? threadHtml(d.thread, locked) : `<button class="btn sm" data-debate="${esc(d.id)}" style="margin-top:8px" ${locked ? 'disabled' : ''}>에이전트 토론 열기</button>`}`;
      }).join('')}</section>` : ''}
    <section class="card">
      <h2>운영자 검증이 필요한 지적 ${ambiguous.length}건 <span class="b">AI 판단</span></h2>
      <div class="scroll"><table><thead><tr><th>출처</th><th>심각도</th><th>문제</th><th>제안</th><th>일관성</th></tr></thead><tbody>
      ${ambiguous.map((f) => `<tr><td class="small">${esc({ persona: '페르소나', reviewer: '심사', rule: '규정', intent: '의도' }[f.source] || f.source)}</td>
        <td>${badge(f.severity === 'critical' ? 'fail' : f.severity === 'major' ? 'warn' : 'info', L(f.severity))}</td>
        <td class="small">${esc(f.problem)}${f.tags.length ? ` <span class="muted">(${f.tags.map(esc).join(', ')})</span>` : ''}</td>
        <td class="small">${esc(f.suggestion)} ${locked ? '' : `<button class="btn link sm" data-add="${esc(f.suggestion)}">지시에 넣기</button>`}</td>
        <td class="small">${esc(f.consistency || '')}</td></tr>`).join('') || '<tr><td colspan="5" class="muted">없음</td></tr>'}
      </tbody></table></div>
    </section>`;

  $$(el, '[data-debate]').forEach((b) => { b.onclick = () => busy(b, async () => {
    await api(`/api/projects/${p.id}/versions/${no}/debates/${b.dataset.debate}`, {});
    refresh();
  }); });
  $$(el, '[data-add]').forEach((b) => { b.onclick = () => {
    const t = $(el, '#free');
    t.value = (t.value ? `${t.value}\n` : '') + b.dataset.add;
    t.focus();
  }; });
  $(el, '#go').onclick = (e) => busy(e.target, async () => {
    const accepted = $$(el, '.checks input:checked').map((x) => x.value);
    const locks = $$(el, 'input.lock:checked').map((x) => x.value);
    await api(`/api/projects/${p.id}/versions/${no}/revise`, { accepted, free_text: $(el, '#free').value, locks });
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
        ${locked ? '' : `<button class="btn link sm" data-add="${esc(r.proposal)}">지시에 넣기</button>`}</p>`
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
