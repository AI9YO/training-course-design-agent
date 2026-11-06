import { api, modeQ } from '../api.js';
import { MODE } from '../state.js';
import { $, badge, busy, esc, fmtTime } from '../ui.js';

const STATUS = {
  draft: ['규정 확인 전', 'warn'], rules_confirmed: ['조건 입력 전', 'info'], conditions_set: ['생성 전', 'info'],
  in_review: ['검토 중', 'calc'], approved: ['승인됨', 'pass'],
};
const NEXT_STEP = { draft: 'rules', rules_confirmed: 'conditions', conditions_set: 'generate', in_review: 'revise', approved: 'approve' };

export async function renderConsole(el) {
  const [projects, presets] = await Promise.all([api(`/api/projects?${modeQ}`), api('/api/presets')]);
  const filter = sessionStorage.getItem('uca.filter') || 'all';
  const shown = projects.filter((p) => filter === 'all' || (filter === 'active' ? p.status !== 'approved' : p.status === 'approved'));
  el.innerHTML = `
    <section class="card">
      <div class="row" style="justify-content:space-between"><h2>운영자 콘솔</h2>
        <span class="small muted">${MODE === 'demo' ? '시연용 과정만 보여요' : '실제 과정'} · ${projects.length}개</span></div>
      <p class="muted small">과정마다 지금 무엇을 결정해야 하는지 보여 줘요. 새 과정은 아래에서 만들어요.</p>
      <form id="new" class="new-project">
        <input name="title" required maxlength="120" placeholder="과정 이름 (예: 2027 게임 프로그래머 과정)" aria-label="과정 이름">
        <select name="preset_id" aria-label="사업 유형">${presets.map((p) => `<option value="${p.id}" ${p.id === 'kdt_regular' ? 'selected' : ''}>${esc(p.name)}</option>`).join('')}</select>
        <button class="btn primary">새 과정 만들기</button>
      </form>
    </section>
    <div class="tabs" role="tablist">
      ${[['all', '전체'], ['active', '진행 중'], ['approved', '승인됨']].map(([k, t]) => `<button class="tab ${k === filter ? 'on' : ''}" data-f="${k}">${t}</button>`).join('')}
    </div>
    <div class="cards">${shown.map(card).join('') || '<section class="card muted">아직 과정이 없어요. 위에서 새 과정을 만들어 보세요.</section>'}</div>`;
  el.querySelectorAll('[data-f]').forEach((b) => b.onclick = () => { sessionStorage.setItem('uca.filter', b.dataset.f); renderConsole(el); });
  $(el, '#new').onsubmit = (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    busy(e.submitter, async () => {
      const p = await api('/api/projects', { mode: MODE, title: f.get('title'), preset_id: f.get('preset_id') });
      location.hash = `#/p/${p.id}/documents`;
    });
  };
}

function card(p) {
  const [st, cls] = STATUS[p.status] || [p.status, 'info'];
  const todo = p.job ? `작업 중: ${esc(p.job.progress || p.job.kind)}`
    : p.status === 'draft' ? (p.blockers ? `확인할 규정 ${p.blockers}건` : '공고 올리고 규정 뽑기')
      : p.status === 'rules_confirmed' ? '과정 조건 입력'
        : p.status === 'conditions_set' ? '편성표 생성'
          : p.status === 'in_review' ? '판정 검토 후 수정 또는 승인' : `v${p.approved_version} 승인됨 — 내보내기 가능`;
  return `<a class="card pcard" href="#/p/${p.id}/${NEXT_STEP[p.status] || 'documents'}">
    <div class="row" style="justify-content:space-between"><b>${esc(p.title)}</b>${badge(cls, st)}</div>
    <div class="small muted">${esc(p.preset_name)} · 버전 ${p.versions}개 · ${fmtTime(p.updated_at)}</div>
    <div class="row small" style="margin-top:8px">${p.last_verdict === null ? '' : badge(p.last_verdict ? 'pass' : 'fail', p.last_verdict ? '최근 판정 통과' : '최근 판정 미통과')}
      <span>다음: ${todo}</span></div></a>`;
}
