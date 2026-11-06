import { api } from '../api.js';
import { STEPS, state } from '../state.js';
import { badge, esc } from '../ui.js';
import { renderDocuments } from './documents.js';
import { renderRules } from './rules.js';
import { renderConditions } from './conditions.js';
import { renderResults } from './results.js';
import { renderRevise } from './revise.js';
import { renderApprove } from './approve.js';
import { renderExports } from './exports.js';
import { renderPlanned } from './planned.js';
import { renderMaterials } from './materials.js';

const SCREENS = {
  documents: renderDocuments, rules: renderRules, conditions: renderConditions, generate: renderResults,
  revise: renderRevise, approve: renderApprove, experience: renderMaterials, exports: renderExports,
};

/** 단계 상태: done · ready · locked(이유) */
export function stepState(p, id) {
  const s = p.status;
  const hasV = p.versions.length > 0;
  switch (id) {
    case 'documents': return p.docs.length ? 'done' : 'ready';
    case 'rules': return s !== 'draft' ? 'done' : 'ready';
    case 'conditions': return s === 'draft' ? '규정 확인 관문을 먼저 통과해야 해요' : (p.data.conditions && s !== 'rules_confirmed' ? 'done' : 'ready');
    case 'generate': return ['draft', 'rules_confirmed'].includes(s) ? '과정 조건을 먼저 저장해야 해요' : (hasV ? 'done' : 'ready');
    case 'revise': return hasV ? (p.versions.some((v) => v.parent) ? 'done' : 'ready') : '편성표를 먼저 만들어야 해요';
    case 'approve': return hasV ? (s === 'approved' ? 'done' : 'ready') : '편성표를 먼저 만들어야 해요';
    case 'experience': return hasV ? 'ready' : '편성표를 먼저 만들어야 해요';
    case 'exports': return hasV ? 'ready' : '편성표를 먼저 만들어야 해요';
    default: return 'ready';
  }
}

function renderRail(rail, p, step) {
  rail.innerHTML = `<div class="lbl"><a href="#/console">← 콘솔</a></div>
    <div class="ptitle"><b>${esc(p.title)}</b><span class="small muted">${esc(p.preset_name)}</span></div>` +
    STEPS.map((s, i) => {
      const st = stepState(p, s.id);
      const locked = !['done', 'ready', 'planned'].includes(st);
      const sub = locked ? '잠김' : st === 'planned' ? '준비 중 (Phase 3)' : s.id === 'rules' && p.blockers.length && p.status === 'draft' ? `확인 필요 ${p.blockers.length}건` : s.s;
      return `<button class="st ${s.id === step ? 'on' : ''} ${st === 'done' ? 'done' : ''} ${locked || st === 'planned' ? 'todo' : ''}"
        data-step="${s.id}" title="${locked ? esc(st) : ''}" aria-current="${s.id === step ? 'step' : 'false'}">
        <span class="i">${st === 'done' ? '✓' : i + 1}</span><span class="t">${s.t}${s.gate ? ' 🔒' : ''}</span><span class="s">${esc(sub)}</span>
      </button>`;
    }).join('');
  rail.querySelectorAll('[data-step]').forEach((b) => b.onclick = () => { location.hash = `#/p/${p.id}/${b.dataset.step}`; });
  const del = document.createElement('button');
  del.className = 'btn link sm del';
  del.textContent = '과정 삭제';
  let armed = false;
  del.onclick = async () => {
    if (!armed) { armed = true; del.textContent = '한 번 더 누르면 영구 삭제'; del.classList.add('armed'); return; }
    try {
      await api(`/api/projects/${p.id}`, undefined, 'DELETE');
      location.hash = '#/console';
    } catch (e) { del.textContent = e.message; }
  };
  rail.append(del);
}

export async function renderProject(r, main, rail) {
  const p = await api(`/api/projects/${r.pid}`);
  state.project = p;
  renderRail(rail, p, r.step);
  const st = stepState(p, r.step);
  const head = jobBanner(p);
  if (st === 'planned') return renderPlanned(r.step, main, (s) => { location.hash = `#/p/${p.id}/${s}`; });
  if (!['done', 'ready'].includes(st)) {
    main.innerHTML = `${head}<section class="card"><h2>${STEPS.find((s) => s.id === r.step).t}</h2>
      <p>${badge('warn', '잠김')} ${esc(st)}.</p></section>`;
    return watchJob(p);
  }
  main.innerHTML = head + '<div id="screen"></div>';
  await SCREENS[r.step](main.querySelector('#screen'), p, r);
  watchJob(p);
}

function jobBanner(p) {
  const last = p.jobs[0];
  if (p.job) {
    return `<section class="card job" aria-live="polite"><div class="row"><span class="spinner" aria-hidden="true"></span>
      <b>${esc(KIND[p.job.kind] || p.job.kind)}</b><span id="job-progress" class="small">${esc(p.job.progress || '대기 중')}</span>
      <span class="small muted" id="job-elapsed"></span></div>
      <p class="small muted" style="margin-top:6px">${p.mode === 'live' ? 'Claude Code가 작업 중이에요. 이 화면을 떠나도 계속 돌아요.' : '시연용 고정 응답이라 금방 끝나요.'}</p></section>`;
  }
  if (last && ['failed', 'stopped'].includes(last.status) && !sessionStorage.getItem(`uca.seen.${last.id}`)) {
    sessionStorage.setItem(`uca.seen.${last.id}`, '1');
    return `<section class="card job bad"><b>${esc(KIND[last.kind] || last.kind)} ${last.status === 'stopped' ? '중단됨' : '실패'}</b>
      <p class="small">${esc(last.error || '')}</p></section>`;
  }
  return '';
}

const KIND = { rules: '규정 추출', generate: '편성표 생성·검증', revise: '수정본 생성·검증', documents: '제출 서류 초안 작성', materials: '학습 자료 작성', debate: '에이전트 토론', import: '가져온 편성표 검증', detail: '상세 설계', forms: '서식 채우기', simulate: '학습 시뮬레이션' };

function watchJob(p) {
  if (!p.job) return;
  const started = Date.now();
  const tick = async () => {
    try {
      const j = await api(`/api/jobs/${p.job.id}`);
      const el = document.getElementById('job-progress');
      if (el) el.textContent = j.progress || '대기 중';
      const t = document.getElementById('job-elapsed');
      if (t) t.textContent = `${Math.round((Date.now() - started) / 1000)}초`;
      if (['queued', 'running'].includes(j.status)) { state.poll = setTimeout(tick, 1500); return; }
      window.dispatchEvent(new Event('uca:refresh'));
    } catch { state.poll = setTimeout(tick, 4000); }
  };
  state.poll = setTimeout(tick, 800);
}

export function refresh() { window.dispatchEvent(new Event('uca:refresh')); }
