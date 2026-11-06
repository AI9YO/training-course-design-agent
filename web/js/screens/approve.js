import { api } from '../api.js';
import { $, badge, busy, esc, fmtTime, toast } from '../ui.js';
import { refresh } from './project.js';
import { pickVersion, versionTabs } from './results.js';

export async function renderApprove(el, p, r) {
  const approvedNo = p.data.approved_version;
  const no = pickVersion(p, { version: r.version || approvedNo });
  const v = await api(`/api/projects/${p.id}/versions/${no}`);
  const vd = v.verdict;
  el.innerHTML = `
    <section class="card">
      <h2>⑥ 승인</h2>
      ${versionTabs(p, no, 'approve')}
      <p class="muted small" style="margin-top:8px">승인은 사람이 하는 관문이에요. 승인한 버전이 제출 서류와 내보내기의 기준이 돼요.</p>
    </section>
    <section class="card">
      <h2>v${no} ${vd ? (vd.passed ? badge('pass', '판정 통과') : badge('fail', '판정 미통과')) : badge('warn', '검증 안 됨')}</h2>
      ${vd ? `<ul class="small"><li>규정 축: ${vd.rules.passed ? '통과' : esc(vd.rules.reasons.join(' / '))}</li>
        <li>학습자 축: ${vd.learners.passed ? `통과 (평균 ${vd.avg.toFixed(2)})` : esc(vd.learners.reasons.join(' / '))}</li>
        ${vd.warnings.map((w) => `<li>경고: ${esc(w)}</li>`).join('')}</ul>` : ''}
      ${v.approved ? `<p style="margin-top:10px">${badge('pass', '승인됨')} ${esc(v.approved.by)} · ${fmtTime(v.approved.at)} ${esc(v.approved.note)}</p>
          <button class="btn" id="unapprove" style="margin-top:10px">승인 취소</button>`
        : approvedNo ? `<p class="small" style="margin-top:10px">v${approvedNo}이 이미 승인돼 있어요. 다른 버전을 승인하려면 먼저 <a href="#/p/${p.id}/approve/v${approvedNo}">v${approvedNo} 승인을 취소</a>하세요.</p>`
          : `<label class="fl" style="margin-top:10px"><span>승인 메모 ${vd && !vd.passed ? '(판정 미통과라 사유 필수)' : '(선택)'}</span>
             <textarea id="note" placeholder="${vd && !vd.passed ? '미통과인데도 승인하는 이유' : '예: 팀 회의 결과 확정'}"></textarea></label>
             <button class="btn primary" id="approve" style="margin-top:10px" ${v.status !== 'validated' ? 'disabled' : ''}>v${no} 승인하기</button>`}
    </section>
    <section class="card">
      <h2>관문 기록</h2>
      <ul class="small plain">${p.gates.map((g) => `<li><span class="mono">${fmtTime(g.at)}</span> · <b>${esc(GATE[g.gate] || g.gate)}</b> · ${esc(g.by)} ${esc(g.note)}</li>`).join('') || '<li class="muted">없음</li>'}</ul>
    </section>`;
  if ($(el, '#approve')) {
    $(el, '#approve').onclick = (e) => busy(e.target, async () => {
      await api(`/api/projects/${p.id}/versions/${no}/approve`, { note: $(el, '#note').value });
      toast(`v${no}을 승인했어요`);
      refresh();
    });
  }
  if ($(el, '#unapprove')) {
    $(el, '#unapprove').onclick = (e) => busy(e.target, async () => { await api(`/api/projects/${p.id}/unapprove`, {}); refresh(); });
  }
}

const GATE = {
  rules_confirmed: '규정 확인', rules_reopened: '규정 확인 다시 열기', revision_requested: '수정 요청',
  approved: '승인', approval_revoked: '승인 취소',
};
