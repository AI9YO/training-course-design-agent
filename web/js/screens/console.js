import { api, modeQ } from '../api.js';
import { markSvg } from '../brand.js';
import { MODE, state } from '../state.js';
import { $, badge, busy, emptyState, esc, fmtTime, icon } from '../ui.js';

const STATUS = {
  draft: ['규정 확인 전', 'warn'], rules_confirmed: ['조건 입력 전', 'info'], conditions_set: ['생성 전', 'info'],
  in_review: ['검토 중', 'calc'], approved: ['승인됨', 'pass'],
};
// 카드의 짜임 진행도(목록 API에는 단계별 상태가 없어 과정 상태로 근사)
const WEAVE = { draft: 1 / 6, rules_confirmed: 2 / 6, conditions_set: 3 / 6, in_review: 4 / 6, approved: 1 };

export async function renderConsole(el) {
  const [projects, presets, health] = await Promise.all([api(`/api/projects?${modeQ}`), api('/api/presets'), api('/api/health').catch(() => null)]);
  const filter = sessionStorage.getItem('uca.filter') || 'all';
  const shown = projects.filter((p) => filter === 'all' || (filter === 'active' ? p.status !== 'approved' : p.status === 'approved'));
  const gates = projects.filter((p) => p.next_action?.tone === 'gate').length;
  const running = projects.filter((p) => p.job).length;
  const approved = projects.filter((p) => p.status === 'approved').length;
  const brand = state.brand || { name: '짜임', tagline: '' };
  const first = projects.length === 0;

  el.innerHTML = `
    <section class="card hero">
      <svg class="heroart" width="220" height="160" viewBox="0 0 220 160" aria-hidden="true">${weaveArt()}</svg>
      <span class="eyebrow small" style="color:var(--accent);font-weight:700">${MODE === 'demo' ? '둘러보기' : '운영자 콘솔'}</span>
      <h1>${first ? `${esc(brand.name)}에 오신 걸 환영해요` : '오늘 정할 일부터 보여 드릴게요'}</h1>
      <p class="lead">${first ? '공고를 올리면 규정을 뽑고, 편성표를 짜고, 근거와 함께 검증해요. 마지막 결정은 언제나 운영자가 해요.'
        : `과정 ${projects.length}개 중 관문에서 기다리는 것 ${gates}개, AI가 작업 중인 것 ${running}개예요.`}</p>
      <form id="new" class="new-project" aria-label="새 과정 만들기">
        <label class="sr-only" for="np-title">과정 이름</label>
        <input id="np-title" name="title" required maxlength="120" placeholder="과정 이름 (예: 2027 게임 프로그래머 과정)">
        <label class="sr-only" for="np-preset">사업 유형</label>
        <select id="np-preset" name="preset_id">${presets.map((p) => `<option value="${p.id}" ${p.id === 'kdt_regular' ? 'selected' : ''}>${esc(p.name)}</option>`).join('')}</select>
        <button class="btn primary">${icon('plus', 'sm')}새 과정 만들기</button>
      </form>
      ${first ? `<ol class="onboard">
        <li><b>공고 올리기</b><span class="small muted">HWP·PDF·DOCX 공고를 올리면 합본은 서류별로 나누고, 입력할 값은 미리 채워요.</span></li>
        <li><b>규정 확인</b><span class="small muted">AI가 뽑은 규정을 원문 인용과 대조해 확인해요. 사람이 관문을 열어야 다음으로 가요.</span></li>
        <li><b>생성·검증</b><span class="small muted">편성표를 짜고 코드 검사·페르소나·심사위원 관점으로 검증해요. 보통 2~4분 걸려요.</span></li></ol>
        ${MODE === 'live' ? `<p class="small" style="margin-top:12px">먼저 구경하고 싶으면 <a href="/demo">둘러보기 화면</a>에서 저장된 예시로 끝까지 따라가 볼 수 있어요.</p>` : ''}` : ''}
    </section>
    ${first ? '' : `<div class="kpis" role="list">
      ${kpi('관문 대기', gates, 'lock', gates ? 'warn' : '', '사람이 확인해야 다음으로 가요')}
      ${kpi('AI 작업 중', running, 'clock', '', '화면을 떠나도 계속돼요')}
      ${kpi('승인됨', approved, 'badge-check', approved ? 'pass' : '', '제출 서류를 만들 수 있어요')}
      ${MODE === 'live' && health?.month ? kpi('이번 달 AI 비용', `$${health.month.cost_usd.toFixed(2)}`, 'calculator', '', `호출 ${health.month.calls}회 · 환산값`) : kpi('전체 과정', projects.length, 'file-text', '', '')}
    </div>
    <div class="row" style="justify-content:space-between">
      <div class="tabs" role="group" aria-label="과정 거르기">
        ${[['all', '전체', projects.length], ['active', '진행 중', projects.length - approved], ['approved', '승인됨', approved]].map(([k, t, n]) =>
          `<button class="tab ${k === filter ? 'on' : ''}" data-f="${k}" aria-pressed="${k === filter}">${t} <span class="muted">${n}</span></button>`).join('')}
      </div></div>
    <div class="cards">${shown.map(card).join('')}</div>
    ${shown.length ? '' : emptyState('이 조건에 맞는 과정이 없어요', '위에서 거르기를 바꿔 보세요.')}`}`;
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

function kpi(k, v, ic, cls, sub) {
  return `<div class="kpi ${cls}" role="listitem"><span class="k">${icon(ic, 'sm')}${esc(k)}</span><span class="v">${esc(v)}</span>
    ${sub ? `<span class="small muted">${esc(sub)}</span>` : ''}</div>`;
}

function card(p) {
  const [st, cls] = STATUS[p.status] || [p.status, 'info'];
  const na = p.next_action || {};
  return `<a class="card pcard" href="#/p/${p.id}/${na.step || 'documents'}">
    <div class="ph">${markSvg({ size: 40, progress: WEAVE[p.status] ?? 0, title: `진행 ${Math.round((WEAVE[p.status] ?? 0) * 100)}%` })}
      <div style="flex:1;min-width:0"><b>${esc(p.title)}</b><span class="small muted">${esc(p.preset_name)}</span></div>${badge(cls, st)}</div>
    <div class="na ${na.tone === 'gate' ? 'gate' : ''}">${icon(p.job ? 'clock' : na.tone === 'gate' ? 'lock' : 'arrow-right', 'sm')}<span>${esc(p.job ? `AI 작업 중: ${p.job.progress || p.job.kind}` : na.text || '')}</span></div>
    <div class="meta"><span>${icon('git-compare', 'sm')} 버전 ${p.versions}개</span>
      ${p.last_verdict === null ? '' : `<span>${p.last_verdict ? icon('circle-check', 'sm') : icon('circle-x', 'sm')} 최근 판정 ${p.last_verdict ? '통과' : '미통과'}</span>`}
      <span>${icon('clock', 'sm')} ${fmtTime(p.updated_at)}</span></div></a>`;
}

// 히어로 장식: 엮이다 만 실(브랜드 직조 모티프). 장식이라 화면 읽기에서 숨긴다
function weaveArt() {
  let s = '';
  [30, 62, 94, 126].forEach((y, i) => { s += `<path d="M20 ${y} C 80 ${y - 10}, 140 ${y + 10}, 210 ${y - 4}" stroke="var(--border-default)" stroke-width="6" fill="none" stroke-linecap="round" opacity="${1 - i * 0.15}"/>`; });
  [70, 110, 150, 190].forEach((x, i) => { s += `<line x1="${x}" y1="12" x2="${x}" y2="${150 - i * 18}" stroke="${i === 1 ? 'var(--accent)' : 'var(--indigo-200)'}" stroke-width="6" stroke-linecap="round" opacity=".55"/>`; });
  return `${s}<circle cx="150" cy="62" r="7" fill="var(--clue)"/>`;
}
