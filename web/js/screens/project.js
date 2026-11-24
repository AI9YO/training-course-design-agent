import { api } from '../api.js';
import { DEFAULT_NAME } from '../brand.js';
import { STEP_ICON } from '../palette.js';
import { applyLocks } from '../auth.js';
import { STEPS, state } from '../state.js';
import { badge, esc, icon, toast } from '../ui.js';
import { renderDocuments } from './documents.js';
import { renderRules } from './rules.js';
import { renderConditions } from './conditions.js';
import { renderResults } from './results.js';
import { renderRevise } from './revise.js';
import { renderApprove } from './approve.js';
import { renderExports } from './exports.js';
import { renderMaterials } from './materials.js';
import { renderCalendar } from './calendar.js';

const SCREENS = {
  documents: renderDocuments, rules: renderRules, conditions: renderConditions, generate: renderResults,
  revise: renderRevise, approve: renderApprove, experience: renderMaterials, exports: renderExports,
  calendar: renderCalendar,   // 4단계 안의 하위 화면(일차별 편성표). 단계 줄에는 생성·검증으로 표시
};
const PARENT = { calendar: 'generate' };
const STATUS = {
  draft: ['규정 확인 전', 'gate'], rules_confirmed: ['조건 입력 전', 'info'], conditions_set: ['생성 전', 'info'],
  in_review: ['검토 중', 'calc'], approved: ['승인됨', 'pass'],
};
const KIND = { rules: '규정 추출', generate: '편성표 생성·검증', revise: '수정본 생성·검증', documents: '제출 서류 초안 작성', materials: '학습 자료 작성',
  debate: '에이전트 토론', import: '가져온 편성표 검증', detail: '상세 설계', forms: '서식 채우기', simulate: '학습 시뮬레이션', prefill: '서류에서 조건 가져오기' };

/** 단계 상태: done · ready · 잠김 이유(문장) */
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

// 직전에 그린 단계 상태(같은 과정일 때만 비교해 '방금 끝낸 단계'를 찾는다)
let prevDone = { pid: null, ids: new Set() };

function renderRail(rail, p, step) {
  const nowDone = new Set(STEPS.filter((s) => stepState(p, s.id) === 'done').map((s) => s.id));
  const fresh = prevDone.pid === p.id ? new Set([...nowDone].filter((id) => !prevDone.ids.has(id))) : new Set();
  prevDone = { pid: p.id, ids: nowDone };
  const done = STEPS.filter((s) => stepState(p, s.id) === 'done').length;
  const min = (() => { try { return localStorage.getItem('uca.rail') === 'min'; } catch { return false; } })();
  document.getElementById('shell').classList.toggle('rail-min', min);
  rail.innerHTML = `<div class="rhead"><span class="lbl">단계 ${done}/${STEPS.length}</span>
      <button class="icon-btn" type="button" id="rail-toggle" aria-label="${min ? '단계 목록 펼치기' : '단계 목록 접기'}">${icon(min ? 'panel-left-open' : 'panel-left-close')}</button></div>` +
    STEPS.map((s, i) => {
      const st = stepState(p, s.id);
      const locked = !['done', 'ready'].includes(st);
      const need = s.id === 'rules' && p.blockers.length && p.status === 'draft' ? `<span class="need">확인 필요 ${p.blockers.length}</span>` : '';
      const sub = locked ? '아직 시작할 수 없어요' : need || (st === 'done' ? '완료' : s.s);
      // 날실: 단계 사이를 잇는 선. 이 단계를 끝냈으면 다음 단계까지 쪽빛으로 이어진다
      const cls = `${s.gate ? 'gate' : ''} ${i === STEPS.length - 1 ? 'last' : ''} ${st === 'done' ? 'woven' : ''} ${fresh.has(s.id) ? 'just' : ''}`;
      const inner = `<span class="i">${st === 'done' && s.id !== step ? icon('check') : icon(STEP_ICON[s.id])}</span>
        <span class="t">${i + 1}. ${esc(s.t)}${s.gate ? `<span class="gate-tag" title="사람이 확인해야 다음으로 가요">${icon('user-check', 'sm')}관문</span>` : ''}</span><span class="s">${sub}</span>`;
      // GOV.UK 작업 목록처럼: 잠긴 단계는 링크로 만들지 않고 이유를 붙인다
      return locked
        ? `<div class="st locked ${cls}" aria-disabled="true" title="${esc(st)}">${inner}<span class="sr-only">잠김: ${esc(st)}</span></div>`
        : `<a class="st ${cls} ${s.id === step ? 'on' : ''} ${st === 'done' ? 'done' : ''}" href="#/p/${p.id}/${s.id}" ${s.id === step ? 'aria-current="step"' : ''}
            title="${esc(s.t)}">${inner}</a>`;
    }).join('');
  rail.querySelector('#rail-toggle').onclick = () => {
    try { localStorage.setItem('uca.rail', min ? 'full' : 'min'); } catch { /* 무시 */ }
    renderRail(rail, p, step);
  };
  const del = document.createElement('button');
  del.className = 'btn link sm del';
  del.type = 'button';
  del.innerHTML = `${icon('trash-2', 'sm')} 과정 삭제`;
  del.dataset.perm = 'work';
  let armed = false;
  del.onclick = async () => {
    // 되돌릴 수 없는 동작: 브라우저 대화상자 대신 같은 자리에서 한 번 더 확인
    if (!armed) { armed = true; del.innerHTML = `${icon('triangle-alert', 'sm')} 한 번 더 누르면 영구 삭제`; del.classList.add('armed'); return; }
    try {
      await api(`/api/projects/${p.id}`, undefined, 'DELETE');
      location.hash = '#/console';
    } catch (e) { del.textContent = e.message; }
  };
  rail.append(del);
}

function renderProjectBar(p) {
  const bar = document.getElementById('projectbar');
  const [st, cls] = STATUS[p.status] || [p.status, 'info'];
  bar.hidden = false;
  bar.innerHTML = `<a class="icon-btn back" href="#/console" aria-label="운영자 콘솔로">${icon('chevron-left')}</a>
    <div class="ptitle"><div><b>${esc(p.title)}</b><div class="sub">${esc(p.preset_name)} · 환산 비용 $${p.spent_usd}</div></div></div>
    ${badge(cls, st)}<span class="spacer"></span><span id="vbar"></span>
    ${p.job ? `<button class="jobchip" type="button" id="jobchip" aria-label="진행 중 작업 보기">${icon('clock', 'sm')}${esc(KIND[p.job.kind] || p.job.kind)} 중</button>` : ''}`;
  bar.querySelector('#jobchip')?.addEventListener('click', () => document.getElementById('jobcard')?.scrollIntoView({ behavior: 'smooth', block: 'center' }));
}

/** 버전 선택기를 과정 바에 그린다(버전에 따라 내용이 바뀌는 단계에서만). */
export function setVersionBar(p, current, step) {
  const el = document.getElementById('vbar');
  if (!el || !p.versions.length) return;
  const ORIGIN = { generated: '생성', revised: '수정', feedback_applied: '반영', manual: '가져옴' };
  el.innerHTML = `<nav class="vsel" aria-label="버전">${p.versions.map((v) => `<a href="#/p/${p.id}/${step}/v${v.no}" class="${v.no === current ? 'on' : ''}"
      ${v.no === current ? 'aria-current="page"' : ''} title="v${v.no} · ${ORIGIN[v.origin] || v.origin}${v.depth === 'detailed' ? ' · 상세' : ''}${v.approved ? ' · 승인' : ''}">
      <span class="vd ${v.passed === null ? 'none' : v.passed ? 'pass' : 'fail'}" aria-hidden="true"></span>v${v.no}${v.approved ? icon('badge-check', 'sm', '승인') : ''}</a>`).join('')}</nav>`;
}

function decisionBar(p, step) {
  const na = p.next_action;
  if (!na || p.job) return '';
  const here = na.step === step;
  const ic = { wait: 'clock', gate: 'lock', act: 'arrow-right', done: 'circle-check' }[na.tone] || 'info';
  return `<section class="decision ${esc(na.tone)}" aria-label="다음 할 일"><span class="di">${icon(ic)}</span><p>${esc(na.text)}</p>
    ${!here && na.step && na.cta ? `<a class="btn primary" href="#/p/${p.id}/${na.step}">${esc(na.cta)}${icon('arrow-right', 'sm')}</a>` : ''}</section>`;
}

export async function renderProject(r, main, rail) {
  const p = await api(`/api/projects/${r.pid}`);
  state.project = p;
  document.title = `${p.job ? '(작업 중) ' : ''}${p.title} · ${state.brand?.name || DEFAULT_NAME}`;
  renderProjectBar(p);
  const railStep = PARENT[r.step] || r.step;
  renderRail(rail, p, railStep);
  if (!SCREENS[r.step]) {   // 주소의 단계 이름이 틀렸을 때(옛 링크·오타) 내부 오류 대신 안내
    main.innerHTML = `<section class="card"><div class="empty-state">${icon('info', 'lg')}<h3>없는 단계 주소예요</h3>
      <p>'${esc(r.step)}' 단계는 없어요. 왼쪽 단계 목록에서 골라 주세요.</p>
      <a class="btn primary" href="#/p/${p.id}/documents">1단계 서류로${icon('arrow-right', 'sm')}</a></div></section>`;
    return watchJob(p);
  }
  const st = stepState(p, railStep);
  const s = STEPS.find((x) => x.id === railStep);
  const head = jobCard(p) + decisionBar(p, railStep);
  if (!['done', 'ready'].includes(st)) {
    main.innerHTML = `${head}<section class="card"><div class="empty-state">${icon('lock', 'lg')}<h3>${esc(s.t)} 단계는 아직 열리지 않았어요</h3>
      <p>${esc(st)}.</p></div></section>`;
    applyLocks(main);
    return watchJob(p);
  }
  main.innerHTML = head + '<div id="screen"></div>';
  await SCREENS[r.step](main.querySelector('#screen'), p, r);
  applyLocks(main, r.step);   // 지금 계정이 할 수 없는 버튼 잠금
  arrive(main, p);
  watchJob(p);
}

/** 작업이 막 끝났으면 새 결과 자리(판정 → 첫 카드)에 쪽빛을 한 번 지나가게 한다 */
function arrive(main, p) {
  let flag = '';
  try { flag = sessionStorage.getItem(`uca.arrive.${p.id}`) || ''; sessionStorage.removeItem(`uca.arrive.${p.id}`); } catch { return; }
  if (!flag) return;
  const t = main.querySelector('.verdict') || main.querySelector('#screen > section.card, #screen .card');
  if (!t) return;
  t.classList.add('arrive');
  setTimeout(() => t.classList.remove('arrive'), 1500);
}

// ── 작업 타임라인 (UX 리서치 §1: 10초 넘는 작업은 진행 단계·남은 시간·취소) ──
function jobCard(p) {
  const last = p.jobs[0];
  if (p.job) {
    return `<section class="card job" id="jobcard" role="status" aria-live="polite">
      <div class="jh">${shuttle()}<div class="jtitle"><b>${esc(KIND[p.job.kind] || p.job.kind)}</b>
        <span class="jnow" id="job-now">${esc(p.job.progress || '대기 중')}</span></div>
        <span class="eta" id="job-eta"></span>
        <button class="btn sm danger" type="button" id="job-cancel" data-perm="work">${icon('circle-stop', 'sm')}작업 취소</button></div>
      <div class="bar indet" id="job-bar"><i></i></div>
      <ol class="tl" id="job-tl"><li class="now">${icon('circle-dot')}<span>${esc(p.job.progress || '대기 중')}</span><time></time></li></ol>
      <p class="small muted mt-2">${p.mode === 'live' ? '이 화면을 떠나도 작업은 계속돼요. 끝나면 알려 드려요.' : '둘러보기 화면은 저장된 응답이라 금방 끝나요.'}
        <button class="btn link sm" type="button" id="job-notify">${icon('bell', 'sm')}끝나면 브라우저 알림 받기</button></p></section>`;
  }
  if (last && ['failed', 'stopped'].includes(last.status) && !sessionStorage.getItem(`uca.seen.${last.id}`)) {
    sessionStorage.setItem(`uca.seen.${last.id}`, '1');
    return `<section class="card job bad" role="alert"><div class="jh">${icon('triangle-alert')}<b>${esc(KIND[last.kind] || last.kind)} ${last.status === 'stopped' ? '멈춤' : '실패'}</b></div>
      <p class="small mt-2">${esc(last.error || '')}</p></section>`;
  }
  return '';
}

/** 북(셔틀): 가로실 위를 오가는 점. '동작 줄이기'면 멈춰 있고 문구만 바뀐다 */
const shuttle = () => `<svg class="shuttle" viewBox="0 0 44 18" aria-hidden="true"><line class="weft" x1="3" y1="9" x2="41" y2="9"/>
  <line class="warp" x1="14" y1="3" x2="14" y2="15"/><line class="warp" x1="22" y1="3" x2="22" y2="15"/><line class="warp" x1="30" y1="3" x2="30" y2="15"/>
  <circle class="bob" cx="7" cy="9" r="4"/></svg>`;

const fmtS = (s) => (s >= 60 ? `${Math.floor(s / 60)}분 ${Math.round(s % 60)}초` : `${Math.round(s)}초`);

function watchJob(p) {
  if (!p.job) return;
  const started = new Date(p.job.created_at).getTime() || Date.now();
  document.getElementById('job-cancel')?.addEventListener('click', async (e) => {
    e.target.disabled = true;
    try { await api(`/api/jobs/${p.job.id}/cancel`, {}); e.target.textContent = '지금 하던 AI 호출이 끝나면 멈춰요'; } catch (err) { e.target.textContent = err.message; }
  });
  document.getElementById('job-notify')?.addEventListener('click', async (e) => {
    if (!('Notification' in window)) { e.target.textContent = '이 브라우저는 알림을 지원하지 않아요'; return; }
    const r = await Notification.requestPermission();
    e.target.textContent = r === 'granted' ? '끝나면 알려 드릴게요' : '알림이 꺼져 있어요(브라우저 설정)';
  });
  const tick = async () => {
    try {
      const j = await api(`/api/jobs/${p.job.id}`);
      const el = (s) => document.getElementById(s);
      const now = (Date.now() - started) / 1000;
      const nowMsg = (j.log.length ? j.log[j.log.length - 1].msg : j.progress) || '대기 중';
      if (el('job-now') && el('job-now').textContent !== nowMsg) {
        el('job-now').textContent = nowMsg;
        el('job-now').classList.remove('swap'); void el('job-now').offsetWidth; el('job-now').classList.add('swap');
      }
      if (el('job-tl')) {
        const log = j.log.length ? j.log : [{ msg: j.progress || '대기 중', at: j.created_at }];
        el('job-tl').innerHTML = log.slice(-8).map((x, i, a) => `<li class="${i === a.length - 1 ? 'now' : ''}">${icon(i === a.length - 1 ? 'circle-dot' : 'circle-check')}
          <span>${esc(x.msg)}</span><time>${esc((x.at || '').slice(11, 19))}</time></li>`).join('');
      }
      if (el('job-eta')) {
        el('job-eta').textContent = j.typical_s ? `${fmtS(now)} 지남 · 보통 ${fmtS(j.typical_s)}` : `${fmtS(now)} 지남`;
        if (j.typical_s) {
          // 실제 진행률을 모르므로 90%에서 멈추지 않게, 예상 시간을 넘으면 '거의 다 됐어요'로 바꾼다
          el('job-bar').classList.remove('indet');
          el('job-bar').querySelector('i').style.width = `${Math.min(95, (now / j.typical_s) * 90)}%`;
          if (now > j.typical_s) {
            el('job-eta').textContent = `${fmtS(now)} 지남 · 평소보다 오래 걸리고 있어요`;
            el('jobcard')?.classList.add('slow'); el('jobchip')?.classList.add('slow');
          }
        }
      }
      if (['queued', 'running'].includes(j.status)) { state.poll = setTimeout(tick, 1500); return; }
      document.title = document.title.replace('(작업 중) ', '');
      if (document.hidden && 'Notification' in window && Notification.permission === 'granted') {
        new Notification(`${KIND[j.kind] || j.kind} ${j.status === 'done' ? '완료' : '멈춤'}`, { body: p.title });
      }
      const ok = j.status === 'done';
      try { sessionStorage.setItem(`uca.arrive.${p.id}`, ok ? '1' : ''); } catch { /* 무시 */ }
      const chip = el('jobchip');
      if (chip) { chip.classList.add(ok ? 'done' : 'stopped'); chip.innerHTML = `${icon(ok ? 'circle-check' : 'circle-x', 'sm')}${ok ? '완료' : '멈춤'}`; }
      if (ok) toast(`${KIND[j.kind] || j.kind} 완료`);
      setTimeout(() => window.dispatchEvent(new Event('uca:refresh')), chip ? 700 : 0);
    } catch { state.poll = setTimeout(tick, 4000); }
  };
  state.poll = setTimeout(tick, 600);
}

export function refresh() { window.dispatchEvent(new Event('uca:refresh')); }
