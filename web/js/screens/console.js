import { api, modeQ } from '../api.js';
import { DEFAULT_NAME } from '../brand.js';
import { inboxCard } from '../inbox.js';
import { MODE, STEPS, state } from '../state.js';
import { $, badge, busy, emptyState, esc, fmtTime, icon, share } from '../ui.js';
import { tourList } from '../tour.js';

const STATUS = {
  draft: ['규정 확인 전', 'gate'], rules_confirmed: ['조건 입력 전', 'info'], conditions_set: ['생성 전', 'info'],
  in_review: ['검토 중', 'calc'], approved: ['승인됨', 'pass'],
};
// 카드 진행도(목록 API에는 단계별 상태가 없어 과정 상태로 근사)
const PROGRESS = { draft: 1 / 6, rules_confirmed: 2 / 6, conditions_set: 3 / 6, in_review: 4 / 6, approved: 1 };

export async function renderConsole(el) {
  const [projects, presets, domains, health] = await Promise.all([api(`/api/projects?${modeQ}`), api('/api/presets'),
    api('/api/domains').catch(() => []), api('/api/health').catch(() => null)]);
  const filter = sessionStorage.getItem('uca.filter') || 'all';
  const shown = projects.filter((p) => filter === 'all' || (filter === 'active' ? p.status !== 'approved' : p.status === 'approved'));
  const gates = projects.filter((p) => p.next_action?.tone === 'gate').length;
  const running = projects.filter((p) => p.job).length;
  const approved = projects.filter((p) => p.status === 'approved').length;
  const brand = state.brand || { name: DEFAULT_NAME, tagline: '' };
  const first = projects.length === 0;
  const tour = await tourList();     // 둘러보기(demo)에서만: 단계별 안내 순서
  const newForm = `<form id="new" class="new-project" aria-label="새 과정 만들기">
        <label class="sr-only" for="np-title">과정 이름</label>
        <input id="np-title" name="title" required maxlength="120" placeholder="과정 이름 (예: 2027 게임 프로그래머 과정)">
        <label class="sr-only" for="np-preset">사업 유형</label>
        <select id="np-preset" name="preset_id">${presets.map((p) => `<option value="${p.id}" ${p.id === 'kdt_regular' ? 'selected' : ''}>${esc(p.name)}</option>`).join('')}</select>
        ${domains.length ? `<label class="sr-only" for="np-domain">과정 분야</label>
        <select id="np-domain" name="domain_id" title="과정 분야: 평가 명단·트랙 기본값이 여기서 와요">${domains.map((d) => `<option value="${esc(d.id)}" ${d.id === 'game_dev' ? 'selected' : ''}>${esc(d.name)}</option>`).join('')}</select>` : ''}
        <button class="btn primary">${icon('plus', 'sm')}새 과정 만들기</button>
      </form>`;

  el.innerHTML = `
    <section class="card hero">
      <span class="eyebrow">${MODE === 'demo' ? '둘러보기' : '운영자 콘솔'}</span>
      <h1>${first ? `${esc(brand.name)}에 오신 걸 환영해요` : '오늘 정할 일부터 보여 드릴게요'}</h1>
      <p class="lead">${first ? '공고를 올리면 규정을 뽑고, 편성표를 짜고, 근거와 함께 검증해요. 마지막 결정은 언제나 운영자가 해요.'
        : `과정 ${projects.length}개 중 관문에서 기다리는 것 ${gates}개, AI가 작업 중인 것 ${running}개예요.`}</p>
      ${first && MODE === 'live' ? `<div class="fork">
        <div class="fork-card"><span class="eyebrow">AI 비용 없이</span><h2>예시로 둘러보기</h2>
          <p class="small muted">저장된 예시 과정으로 공고부터 제출 서류까지 끝까지 따라가 봐요. 아무것도 저장되지 않아요.</p>
          <a class="btn" href="/demo">예시로 둘러보기${icon('arrow-right', 'sm')}</a></div>
        <div class="fork-card main"><span class="eyebrow">실제 작업</span><h2>내 공고로 시작하기</h2>
          <p class="small muted">과정 이름·사업 유형·과정 분야를 정하면 공고를 올리는 1단계로 가요.</p>${newForm}</div>
      </div>` : newForm}
    </section>
    ${inboxCard(projects)}
    ${tour}
    ${first ? `<section class="card steps8-card" aria-labelledby="s8-h">
      <div class="row"><h2 id="s8-h">공고 한 장이 제출 서류가 되기까지</h2><a class="small" href="/intro">서비스 소개 보기</a></div>
      <p class="small muted">여덟 단계 중 자물쇠가 있는 세 곳은 사람이 확인해야 다음으로 넘어가요.</p>
      <ol class="steps8">${STEPS.map((s, i) => `<li><span class="n">${i + 1}</span><b>${esc(s.t)}${s.gate ? ` <span class="gate-tag">${icon('lock', 'sm')}사람 확인</span>` : ''}</b>
        <span class="small muted">${esc(s.s)}</span></li>`).join('')}</ol>
    </section>` : `<div class="kpis" role="list">
      ${kpi('관문 대기', gates, 'lock', gates ? 'gate' : '', '사람이 확인해야 다음으로 가요', share(gates, projects.length))}
      ${kpi('AI 작업 중', running, 'clock', '', '화면을 떠나도 계속돼요')}
      ${kpi('승인됨', approved, 'badge-check', approved ? 'pass' : '', '제출 서류를 만들 수 있어요', share(approved, projects.length))}
      ${MODE === 'live' && health?.month ? kpi('이번 달 AI 비용', `$${health.month.cost_usd.toFixed(2)}`, 'calculator', '', `호출 ${health.month.calls}회 · 환산값`) : kpi('전체 과정', projects.length, 'file-text', '', '')}
    </div>
    <div class="row">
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
      const body = { mode: MODE, title: f.get('title'), preset_id: f.get('preset_id') };
      if (f.get('domain_id')) body.domain_id = f.get('domain_id');
      const p = await api('/api/projects', body);
      location.hash = `#/p/${p.id}/documents`;
    });
  };
}

function kpi(k, v, ic, cls, sub, bar = '') {
  return `<div class="kpi ${cls}" role="listitem"><span class="k">${icon(ic, 'sm')}${esc(k)}</span><span class="v">${esc(v)}</span>${bar}
    ${sub ? `<span class="small muted">${esc(sub)}</span>` : ''}</div>`;
}

function card(p) {
  const [st, cls] = STATUS[p.status] || [p.status, 'info'];
  const na = p.next_action || {};
  return `<a class="card pcard" href="#/p/${p.id}/${na.step || 'documents'}">
    <div class="ph"><div class="grow"><b>${esc(p.title)}</b><span class="small muted">${esc(p.preset_name)}</span></div>${badge(cls, st)}</div>
    <div class="cprog" role="img" aria-label="진행 ${Math.round((PROGRESS[p.status] ?? 0) * 100)}%"><i style="width:${(PROGRESS[p.status] ?? 0) * 100}%"></i></div>
    <div class="na ${na.tone === 'gate' ? 'gate' : ''}">${icon(p.job ? 'clock' : na.tone === 'gate' ? 'lock' : 'arrow-right', 'sm')}<span>${esc(p.job ? `AI 작업 중: ${p.job.progress || p.job.kind}` : na.text || '')}</span></div>
    <div class="meta"><span>${icon('git-compare', 'sm')} 버전 ${p.versions}개</span>
      ${p.last_verdict === null ? '' : `<span>${p.last_verdict ? icon('circle-check', 'sm') : icon('circle-x', 'sm')} 최근 판정 ${p.last_verdict ? '통과' : '미통과'}</span>`}
      <span>${icon('clock', 'sm')} ${fmtTime(p.updated_at)}</span></div></a>`;
}
