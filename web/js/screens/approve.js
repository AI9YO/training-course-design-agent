import { api } from '../api.js';
import { $, badge, busy, esc, fmtTime, icon, screenHead, toast } from '../ui.js';
import { refresh } from './project.js';
import { pickVersion, versionTabs } from './results.js';

const GATE = {
  rules_confirmed: '규정 확인', rules_reopened: '규정 확인 다시 열기', revision_requested: '수정 요청',
  approved: '승인', approval_revoked: '승인 취소',
};

// 관문 체크리스트 한 줄: ok = true(통과) · false(주의) · null(참고)
const item = (ok, title, detail) => `<li class="ck ${ok === true ? 'ok' : ok === false ? 'no' : 'na'}">
  ${icon(ok === true ? 'circle-check' : ok === false ? 'triangle-alert' : 'info')}
  <div><b>${esc(title)}</b><span class="small muted">${esc(detail)}</span></div></li>`;

export async function renderApprove(el, p, r) {
  const approvedNo = p.data.approved_version;
  const no = pickVersion(p, { version: r.version || approvedNo });
  const v = await api(`/api/projects/${p.id}/versions/${no}`);
  const vd = v.verdict;
  versionTabs(p, no, 'approve');
  const req = v.checks ? v.checks.required_violations : null;
  const draft = (p.data.drafts || {})[String(no)];
  const formNeed = Object.entries(p.data.forms || {}).filter(([k]) => k.startsWith(`${no}:`))
    .reduce((n, [, f]) => n + (f.needed || []).length, 0);
  const need = (draft ? draft.operator_needed.length : 0) + formNeed;
  const failed = vd && !vd.passed;

  el.innerHTML = `
    ${screenHead('6단계 · 승인', `v${no} 승인하기`, '승인한 버전이 제출 서류와 내보내기의 기준이 돼요. 확인할 것만 짧게 모았어요.',
      vd ? (vd.passed ? badge('pass', '판정 통과') : badge('fail', '판정 미통과')) : badge('warn', '검증 안 됨'))}
    <section class="card">
      <h2>${icon('list-checks')}승인 전 확인</h2>
      <ul class="cklist">
        ${item(p.status !== 'draft', '규정 확인 관문', p.status !== 'draft' ? '운영자가 규정을 확인했어요' : '2단계 규정 확인 관문을 아직 통과하지 않았어요')}
        ${item(req === null ? null : req === 0, '필수 규정 위반', req === null ? '검사 결과 없음' : req === 0 ? '0건 — 코드 검사 통과' : `${req}건 남아 있어요`)}
        ${item(vd ? vd.passed : null, '설계 판정', vd ? (vd.passed ? (vd.coverage ? `통과 · 커버 대상 ${vd.coverage.covered.length}명 수료 가능` : `통과 · 학습자 평균 ${vd.avg.toFixed(2)}`) : [...vd.rules.reasons, ...vd.learners.reasons].join(' / ')) : '검증 결과가 없어요')}
        ${item(draft || formNeed ? need === 0 : null, '남은 [확인 필요]', draft || formNeed ? (need ? `${need}건 — 8단계 제출 서류에서 채워 주세요` : '없어요') : '초안·서식을 아직 만들지 않았어요(승인 뒤에 만들어도 돼요)')}
      </ul>
      ${vd && vd.warnings.length ? `<div class="warns"><b>경고 (합격에는 영향 없음)</b><ul>${vd.warnings.map((w) => `<li>${esc(w)}</li>`).join('')}</ul></div>` : ''}
    </section>
    ${v.approved ? `
    <section class="card record">
      <div class="rec">${icon('badge-check', 'lg')}<div><h2>v${no} 승인됨</h2>
        <p class="small">${esc(v.approved.by || '이름 없음')} · ${fmtTime(v.approved.at)}</p>
        ${v.approved.note ? `<blockquote>${esc(v.approved.note)}</blockquote>` : ''}</div></div>
      <div class="row"><a class="btn primary" href="#/p/${p.id}/exports">${icon('package', 'sm')}제출 서류 만들기</a>
        <button class="btn" type="button" id="unapprove" data-perm="approve">승인 취소</button></div>
    </section>`
    : approvedNo ? `
    <section class="card"><p>${icon('info', 'sm')} v${approvedNo}이 이미 승인돼 있어요. 다른 버전을 승인하려면 먼저
      <a href="#/p/${p.id}/approve/v${approvedNo}">v${approvedNo} 승인을 취소</a>하세요.</p></section>`
    : `
    <section class="card">
      <label class="field" for="note"><span class="lbl">승인 메모 ${failed ? '<span class="req">(판정 미통과라 사유 필수)</span>' : '<span class="muted">(선택)</span>'}</span>
        <textarea id="note" class="prose" ${failed ? 'required aria-required="true"' : ''} placeholder="${failed ? '미통과인데도 승인하는 이유' : '예: 팀 회의 결과 확정'}"></textarea></label>
      <p class="small muted" id="note-err" role="alert"></p>
    </section>
    <div class="sticky-foot">${icon('lock', 'sm')}<span class="small">승인하면 관문 기록에 이름과 시각이 남아요.</span><span class="grow"></span>
      <button class="btn primary lg" type="button" id="approve" data-perm="approve" ${v.status !== 'validated' ? 'disabled' : ''}>${icon('badge-check', 'sm')}v${no} 승인하기</button></div>`}
    <details class="sec"><summary>${icon('clock', 'sm')}관문 기록 <span class="muted small">${p.gates.length}건</span>${icon('chevron-down', 'chev')}</summary>
      <div class="sec-body"><ol class="gatelog">${p.gates.map((g) => `<li><time class="mono small">${fmtTime(g.at)}</time><b>${esc(GATE[g.gate] || g.gate)}</b>
        <span class="small">${esc(g.by)}${g.note ? ` · ${esc(g.note)}` : ''}</span></li>`).join('') || '<li class="muted">없음</li>'}</ol></div></details>`;

  const btn = $(el, '#approve');
  if (btn) {
    btn.onclick = (e) => {
      const note = $(el, '#note').value.trim();
      if (failed && !note) {
        $(el, '#note-err').textContent = '판정을 통과하지 못한 버전은 승인 사유를 적어야 해요.';
        $(el, '#note').focus();
        return;
      }
      busy(e.currentTarget, async () => {
        await api(`/api/projects/${p.id}/versions/${no}/approve`, { note });
        toast(`v${no}을 승인했어요`);
        refresh();
      });
    };
  }
  const un = $(el, '#unapprove');
  if (un) un.onclick = (e) => busy(e.currentTarget, async () => { await api(`/api/projects/${p.id}/unapprove`, {}); toast('승인을 취소했어요'); refresh(); });
}
