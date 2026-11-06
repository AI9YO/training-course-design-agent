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
      <div class="row" style="margin-top:10px">
        <button class="btn primary" id="go" ${locked ? 'disabled' : ''}>선택한 지시로 수정본 만들기</button>
        <span class="small muted">${p.status === 'approved' ? '승인된 과정은 승인을 취소해야 수정할 수 있어요.' : p.job ? '진행 중인 작업이 끝나면 할 수 있어요.' : ''}</span>
      </div>
    </section>
    ${(v.debates || []).filter((d) => d.trigger === 'direction').length ? `<section class="card"><h2>미합의 쟁점 ${v.debates.filter((d) => d.trigger === 'direction').length}건 <span class="b warn">방향 충돌</span></h2>
      <p class="muted small">같은 교과에 서로 반대 방향의 제안이 있어요. 한쪽을 골라 지시에 넣으세요. (여러 라운드 에이전트 토론은 Phase 2)</p>
      ${v.debates.filter((d) => d.trigger === 'direction').map((d) => {
        const pick = (ids) => ids.map((id) => v.findings.find((f) => f.id === id)).filter(Boolean);
        const side = (t, fs) => `<div class="axis"><b class="small">${t}</b><ul class="small plain">${fs.map((f) => `<li>${esc(f.suggestion)}
          <div class="muted">${esc(f.problem)} · ${esc((f.tags.find((x) => x.startsWith('근거 ')) || ''))}</div>
          ${locked ? '' : `<button class="btn link sm" data-add="${esc(f.suggestion)}">이 쪽으로</button>`}</li>`).join('')}</ul></div>`;
        return `<h3 style="font-size:15px;margin-top:10px">${esc(d.subject)}</h3><div class="axes">${side('늘리기·앞당기기', pick(d.up))}${side('줄이기·미루기', pick(d.down))}</div>`;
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

  $$(el, '[data-add]').forEach((b) => { b.onclick = () => {
    const t = $(el, '#free');
    t.value = (t.value ? `${t.value}\n` : '') + b.dataset.add;
    t.focus();
  }; });
  $(el, '#go').onclick = (e) => busy(e.target, async () => {
    const accepted = $$(el, '.checks input:checked').map((x) => x.value);
    await api(`/api/projects/${p.id}/versions/${no}/revise`, { accepted, free_text: $(el, '#free').value });
    location.hash = `#/p/${p.id}/generate`;
    refresh();
  });
}
