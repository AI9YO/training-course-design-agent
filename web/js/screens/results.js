import { api } from '../api.js';
import { $, $$, L, badge, busy, esc, evidencePanel, icon, quote, screenHead, src } from '../ui.js';
import { refresh, setVersionBar } from './project.js';

const CRIT = { difficulty: '난이도', workload: '분량', flow: '흐름', career: '취업 연계', motivation: '동기' };
const LV = { high: ['상', 'lv-high'], mid: ['중', 'lv-mid'], low: ['하', 'lv-low'] };
const SOURCE = { persona: '페르소나', reviewer: '심사위원', rule: '규정 검사', crosscheck: '교차 검사', intent: '의도 대조', student: '학생 시뮬레이션', calibration: '보정', practitioner: '현업' };
const SEV = { critical: ['fail', '치명적'], major: ['warn', '중요'], minor: ['info', '개선 권장'] };
const AI_SOURCES = new Set(['persona', 'reviewer', 'intent', 'student']);

export function versionTabs(p, current, step) {
  // 버전 선택기는 과정 바로 옮겼다(디자인 §5). 화면 안에는 그리지 않는다
  setVersionBar(p, current, step);
  return '';
}

export function pickVersion(p, r) {
  return r.version || (p.versions.length ? p.versions[p.versions.length - 1].no : null);
}

// ── 펼침 섹션: 열림 상태를 브라우저에 기억 ──
const SEC_KEY = (k) => `uca.sec.${k}`;
function secOpen(k, dflt) {
  try { const v = localStorage.getItem(SEC_KEY(k)); return v === null ? dflt : v === '1'; } catch { return dflt; }
}
export function sec(key, title, { tag = '', chip = '', body = '', open = false, ic = '' } = {}) {
  return `<details class="sec" data-sec="${esc(key)}" ${secOpen(key, open) ? 'open' : ''}>
    <summary>${ic ? icon(ic) : ''}<span>${title}</span>${tag}${chip ? `<span class="sec-chip">${chip}</span>` : ''}${icon('chevron-down', 'chev')}</summary>
    <div class="sec-body">${body}</div></details>`;
}
export function bindSecs(el) {
  $$(el, 'details.sec[data-sec]').forEach((d) => {
    d.addEventListener('toggle', () => { try { localStorage.setItem(SEC_KEY(d.dataset.sec), d.open ? '1' : '0'); } catch { /* 저장 불가 */ } });
  });
}

/** 비율 막대(인라인 스타일 없이 SVG 속성으로). value·max·threshold */
export function meterSvg(value, max, threshold = null, tone = '') {
  const w = Math.max(0, Math.min(100, (value / max) * 100));
  const th = threshold == null ? '' : `<rect class="m-th" x="${Math.min(99, (threshold / max) * 100)}" y="0" width="1.2" height="10"/>`;
  return `<svg class="mbar ${tone}" viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true">
    <rect class="m-bg" x="0" y="2" width="100" height="6" rx="3"/><rect class="m-fg" x="0" y="2" width="${w}" height="6" rx="3"/>${th}</svg>`;
}

/** 지적 하나를 근거 서랍에 연다(4단계·5단계 공용). */
export function showFinding(f) {
  const ai = AI_SOURCES.has(f.source);
  const [sc, st] = SEV[f.severity] || ['info', L(f.severity)];
  const ev = f.evidence || [];
  evidencePanel(`<div class="row">${badge(sc, st)}${src(ai ? 'ai' : 'calc', ai ? 'AI 판단' : '계산')}<span class="small muted">${esc(SOURCE[f.source] || f.source)}${f.consistency ? ` · ${esc(f.consistency)}` : ''}</span></div>
    <h3>${esc(f.problem)}</h3>
    ${f.target?.subject_id ? `<p class="small muted">${icon('book-open', 'sm')} ${esc(f.target.subject_id)}</p>` : ''}
    ${f.suggestion ? `<p><b>제안</b> ${esc(f.suggestion)}</p>` : ''}
    <b class="small">인용된 근거</b>
    ${ev.length ? ev.map((e) => quote(e.quote, e.matched, `${esc(e.location || '')}
      ${e.matched === false ? ` ${badge('clue', '근거 미확인')}` : e.matched ? ` ${badge('pass', '원문 대조 일치')}` : ''}`)).join('')
      : '<p class="small muted">이 지적에는 인용된 근거가 없어요.</p>'}
    ${f.tags?.length ? `<div class="row">${f.tags.map((t) => `<span class="b info">${esc(t)}</span>`).join('')}</div>` : ''}`, '지적 근거');
}

/** 지적 목록(버튼 행). */
export function findingList(fs, { addable = false } = {}) {
  if (!fs.length) return '<p class="small muted">지적이 없어요.</p>';
  return `<ul class="flist">${fs.map((f) => {
    const [sc, st] = SEV[f.severity] || ['info', L(f.severity)];
    const ai = AI_SOURCES.has(f.source);
    return `<li><button type="button" class="frow" data-fid="${esc(f.id)}">
        <span class="fmeta">${badge(sc, st)}${src(ai ? 'ai' : 'calc', SOURCE[f.source] || f.source)}${(f.evidence || []).length ? `<span class="small muted">${icon('quote', 'sm')} 근거 ${f.evidence.length}</span>` : ''}</span>
        <span class="ftext">${esc(f.problem)}</span>${f.suggestion ? `<span class="small muted">${esc(f.suggestion)}</span>` : ''}</button>
      ${addable && f.suggestion ? `<button class="btn link sm" type="button" data-add="${esc(f.suggestion)}">${icon('plus', 'sm')}지시에 넣기</button>` : ''}</li>`;
  }).join('')}</ul>`;
}
export function bindFindings(el, findings) {
  $$(el, '[data-fid]').forEach((b) => { b.onclick = () => showFinding(findings.find((f) => f.id === b.dataset.fid)); });
}

export async function renderResults(el, p, r) {
  if (!p.versions.length) {
    const est = await api(`/api/projects/${p.id}/estimate`);
    el.innerHTML = `${screenHead('4단계 · 생성·검증', '편성표 만들고 검증하기', 'AI가 편성표를 만들고, 코드가 규정·편성을 검사해요. 객관적인 위반은 최대 2번 자동으로 다시 고쳐요. 그다음 평가 명단 전원이 읽고 평가하고, 심사위원 관점 검토와 수정 지시까지 정리해요.')}
      <section class="card"><div class="bento">
        <div class="kpi w4"><span class="k">${icon('sparkles', 'sm')}예상 AI 호출</span><span class="v">${est.total_calls}<small>회</small></span>
          <span class="small muted">${est.calls['agent:student'] != null
            ? `생성 에이전트 1 · 학생 에이전트 ${est.calls['agent:student']}명 · 검증 에이전트 1 · 지시 1 (에이전트는 도구를 여러 번 불러요)`
            : `생성 1 · 페르소나 ${est.calls.persona} · 심사 1 · 지시 1`}</span></div>
        <div class="kpi w4"><span class="k">${icon('calculator', 'sm')}예상 비용</span><span class="v">$${esc(est.cost_usd)}</span><span class="small muted">${esc(est.basis)}</span></div>
        <div class="kpi w4"><span class="k">${icon('clock', 'sm')}걸리는 시간</span><span class="v">2~4<small>분</small></span><span class="small muted">화면을 떠나도 계속돼요</span></div>
      </div>
      <div class="row gap-top"><button class="btn primary lg" id="run" ${p.job ? 'disabled' : ''}>${icon('wand-sparkles', 'sm')}편성표 생성·검증 시작</button>
        ${importBtn(p)}</div></section>`;
    $(el, '#run').onclick = (e) => busy(e.target, async () => { await api(`/api/projects/${p.id}/generate`, {}); refresh(); });
    bindImport(el, p);
    return;
  }
  const no = pickVersion(p, r);
  const [v, tt] = await Promise.all([api(`/api/projects/${p.id}/versions/${no}`),
    api(`/api/projects/${p.id}/versions/${no}/timetable`).catch(() => null)]);
  versionTabs(p, no, 'generate');
  const personas = v.persona_results;
  const subjects = v.curriculum.courses.flatMap((c) => c.subjects);
  const vd = v.verdict;
  const live = v.findings.filter((f) => !f.merged_into);
  const order = { critical: 0, major: 1, minor: 2 };
  live.sort((a, b) => (order[a.severity] ?? 3) - (order[b.severity] ?? 3));
  const meta = [`v${v.no}${v.parent ? ` (v${v.parent}에서)` : ''}`, v.change_summary,
    v.diff ? `바뀐 교과 ${v.diff.changed.length} · 추가 ${v.diff.added.length} · 삭제 ${v.diff.removed.length}` : '',
    (v.locks || []).length ? `잠금 ${v.locks.length}` : ''].filter(Boolean).map(esc).join(' · ');

  el.innerHTML = `
    ${screenHead('4단계 · 생성·검증', v.curriculum.title || '편성표', `${meta}${v.status !== 'validated' ? ` ${badge('warn', v.status === 'validating' ? '검증 중이거나 중단됨' : v.status)}` : ''}`,
      `<button class="btn sm" id="regen" ${p.job || p.status === 'approved' ? 'disabled' : ''}>${icon('refresh-cw', 'sm')}처음부터 새로 생성</button>${importBtn(p)}`)}
    ${vd ? verdictHtml(vd, p.versions, v.no) : ''}
    ${diagnosisHtml(v, p)}
    ${summaryBento(v, live, p.versions.find((x) => x.no === v.parent)?.avg)}
    ${calendarEntry(p, no, tt)}
    ${v.detail ? detailHtml(v, p) : (v.status === 'validated' ? `<section class="card inset"><div class="row">
      <button class="btn" id="detail" ${p.job ? 'disabled' : ''}>${icon('list-checks', 'sm')}상세화 (4단계 상세 설계)</button>
      <span class="small muted">편성은 그대로 두고 목표·지식 요소(KC)·교과별 단원·자료 목록을 붙여요. 교과 수만큼 AI 호출이 들어요.</span></div></section>` : '')}
    ${sec('heat', '문제 지도', { ic: 'grid-3x3', open: true, chip: `주의 줄 ${subjects.filter((s) => isRisk(s, personas)).length}`, body: heatHtml(subjects, personas) })}
    ${sec('findings', `지적 ${live.length}건`, { ic: 'list-checks', tag: '', chip: `치명적 ${live.filter((f) => f.severity === 'critical').length}`, open: live.some((f) => f.severity === 'critical'),
      body: `<p class="small muted">누르면 근거 서랍에 인용된 근거와 출처가 나와요. 고칠 지적은 5단계 수정에서 골라요.</p>${findingList(live)}` })}
    ${personas.length ? sec('personas', '페르소나 평가', { ic: 'users', tag: src('ai'), body: `<div class="pgrid">${personas.map(personaCard).join('')}</div>` }) : ''}
    ${v.review ? sec('review', '심사위원 관점 검토', { ic: 'scale', tag: `${src('ai')}<span class="b info">참고용</span>`, body: reviewHtml(v.review) }) : ''}
    ${v.practitioner ? sec('practitioner', '현업 관점 검토', { ic: 'user-check', tag: `${src('ai')}<span class="b info">참고용</span>`, body: practitionerHtml(v.practitioner) }) : ''}
    ${v.intent_check ? sec('intent', '의도 대조', { ic: 'eye', tag: `${intentBadge(v.intent_check)}${src('ai')}`, body: intentHtml(v.intent_check, v.findings) }) : ''}
    ${sec('checks', '규정·편성 검사', { ic: 'calculator', tag: src('calc'), body: checksHtml(v) })}
    ${regulationHtml(v, p)}
    ${v.auto_fixes.length ? sec('autofix', '자동 재시도 기록', { ic: 'refresh-cw', tag: src('calc'), body: `<ol class="tl">${v.auto_fixes.map((a) => `<li>${icon('circle-check')}
      <span><b>${a.round}회차 위반 ${a.violations.length}건</b><span class="small block">${a.violations.map(esc).join('<br>')}</span>
      ${a.remaining.length || a.resolved.length ? `<span class="small muted block">해결 ${a.resolved.length} · 남음 ${a.remaining.length}</span>` : ''}</span><time></time></li>`).join('')}</ol>` }) : ''}
    <section class="card inset"><div class="row">
      <a class="btn primary" href="#/p/${p.id}/revise/v${no}">${icon('pencil-line', 'sm')}5단계 수정 지시 보기</a>
      <a class="btn" href="#/p/${p.id}/approve/v${no}">${icon('badge-check', 'sm')}6단계 승인으로</a>
      <a class="btn link" href="/api/projects/${p.id}/versions/${no}/export.xlsx">${icon('download', 'sm')}엑셀로 받기</a></div></section>`;

  bindSecs(el);
  bindFindings(el, v.findings);
  revisionArrival(el, p, v);
  $$(el, '[data-sid]').forEach((b) => { b.onclick = (e) => { e.stopPropagation(); showSubject(subjects.find((s) => s.id === b.dataset.sid), personas, v.findings); }; });
  $$(el, 'tr[data-row]').forEach((tr) => { tr.onclick = () => tr.querySelector('[data-sid]')?.click(); });
  $(el, '#regen').onclick = (e) => busy(e.target, async () => { await api(`/api/projects/${p.id}/generate`, {}); refresh(); });
  const second = el.querySelector('#second');
  if (second) second.onclick = (e) => busy(e.currentTarget, async () => { await api(`/api/projects/${p.id}/versions/${no}/second-attempt`, {}); refresh(); });
  bindImport(el, p);
  const d = el.querySelector('#detail');
  if (d) d.onclick = () => busy(d, async () => { await api(`/api/projects/${p.id}/versions/${no}/detail`, {}); refresh(); });
  el.querySelectorAll('[data-resolve]').forEach((b) => { b.onclick = () => busy(b, async () => {
    await api(`/api/projects/${p.id}/versions/${no}/detail/resolve`, { choice: b.dataset.resolve });
    refresh();
  }); });
}

/** 일차별 편성표(달력 배치)로 가는 카드: 수료일·훈련일·공휴일 요약 */
function calendarEntry(p, no, tt) {
  const c = tt?.courses?.[0];
  if (!c) return '';
  const md = (iso) => (iso ? `${Number(iso.slice(5, 7))}/${Number(iso.slice(8, 10))}` : '—');
  const bad = c.issues.filter((x) => x.level === 'fail').length;
  return `<section class="card inset tt-entry">${icon('calendar-days', 'lg')}
    <div class="tt-mini"><div><span class="small muted">개강 → 수료${c.provisional_start ? ' (개강일 임시)' : ''}</span><b>${md(c.start_date)} → ${md(c.end_date)}</b></div>
      <div><span class="small muted">훈련일</span><b>${c.totals.train_days}일</b></div>
      <div><span class="small muted">빠지는 공휴일</span><b>${c.totals.holiday_days}일</b></div>
      ${bad ? `<div><span class="small muted">배치 점검</span><b class="t-fail">${bad}건</b></div>` : ''}</div>
    <a class="btn" href="#/p/${p.id}/calendar/v${no}">${icon('calendar-days', 'sm')}일차별 편성표 보기</a></section>`;
}

/**
 * 판정 교차 그림: 가로 = 규정 축(날실), 세로 = 학습자 축(씨실). 오른쪽 위 칸이 통과.
 * 지난 버전은 흐린 점과 선으로 남겨 v1 → v2 → … 로 옮겨 간 길을 보여 준다.
 * 가로 위치는 규정 축 통과 여부와 필수 위반 수로만 정한다(점수 아님).
 * 세로: 커버 판정이 있으면 학습자 축 통과 여부와 수료 불가 커버 대상 수(판정과 같은 기준), 없으면(예전 버전) 학습자 평균 점수.
 */
function verdictMap(vd, versions, current) {
  const W = 300; const H = 220; const L0 = 48; const R0 = 288; const T0 = 12; const B0 = 182;
  const th = vd.threshold;
  const cov = !!vd.coverage;
  const pts = versions.filter((x) => x.avg != null && x.rules_ok != null).sort((a, b) => a.no - b.no);
  if (!pts.length) return '';
  const axisF = (ok, bad) => (ok ? 0.76 : Math.max(0.1, 0.3 - 0.04 * Math.max(0, (bad || 1) - 1)));
  const xOf = (x, i) => L0 + (axisF(x.rules_ok, x.req) + ((i % 3) - 1) * 0.06) * (R0 - L0);
  const yAvg = (avg) => B0 - ((Math.max(1, Math.min(5, avg)) - 1) / 4) * (B0 - T0);   // 1~5점
  const yOf = (x) => (cov ? B0 - axisF(x.learners_ok ?? x.avg >= th, x.uncovered) * (B0 - T0) : yAvg(x.avg));
  const mx = L0 + 0.5 * (R0 - L0); const my = cov ? (T0 + B0) / 2 : yAvg(th);
  const xy = pts.map((x, i) => [xOf(x, i), yOf(x), x]);
  const path = xy.length > 1 ? `<polyline class="vm-path" points="${xy.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(' ')}"/>` : '';
  const dots = xy.map(([x, y, ver]) => {
    const cur = ver.no === current;
    return `<g class="vm-pt ${cur ? 'cur' : ''} ${ver.passed ? 'pass' : 'fail'}"><circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${cur ? 7 : 4.5}"/>
      <text x="${(cur ? x + 11 : x).toFixed(1)}" y="${(cur ? y + 4 : y - 9).toFixed(1)}" ${cur ? '' : 'text-anchor="middle"'}>v${ver.no}${ver.approved ? ' ✓' : ''}</text></g>`;
  }).join('');
  const me = pts.find((x) => x.no === current);
  const learner = (x) => (cov
    ? `학습자 축 ${x.learners_ok ? '통과' : `미통과(${x.uncovered ? `수료 불가 커버 대상 ${x.uncovered}명` : `평균 ${x.avg?.toFixed(2)} < ${th}`})`}`
    : `학습자 평균 ${x.avg.toFixed(2)}점(기준 ${th}점)`);
  const label = me ? `v${me.no}: 규정 축 ${me.rules_ok ? '통과' : `미통과(필수 위반 ${me.req}건)`}, ${learner(me)}` : '';
  return `<figure class="vmap"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="판정 교차 그림. ${esc(label)}">
      <rect class="vm-q pass" x="${mx}" y="${T0}" width="${R0 - mx}" height="${my - T0}"/>
      <rect class="vm-frame" x="${L0}" y="${T0}" width="${R0 - L0}" height="${B0 - T0}"/>
      <line class="vm-warp" x1="${mx}" y1="${T0}" x2="${mx}" y2="${B0}"/><line class="vm-weft" x1="${L0}" y1="${my}" x2="${R0}" y2="${my}"/>
      <text class="vm-ql pass" x="${R0 - 6}" y="${T0 + 14}" text-anchor="end">통과</text>
      <text class="vm-ql" x="${L0 + 6}" y="${T0 + 14}">규정 보완</text>
      <text class="vm-ql" x="${R0 - 6}" y="${B0 - 8}" text-anchor="end">학습자 보완</text>
      <text class="vm-ql" x="${L0 + 6}" y="${B0 - 8}">둘 다 보완</text>
      ${cov ? '' : `<text class="vm-th" x="${L0 - 6}" y="${my + 4}" text-anchor="end">${th}</text>`}
      <text class="vm-ax" x="${(L0 + R0) / 2}" y="${H - 14}" text-anchor="middle">규정 축 (날실) →</text>
      <text class="vm-ax" transform="translate(12 ${(T0 + B0) / 2}) rotate(-90)" text-anchor="middle">${cov ? '커버 대상 수료 (씨실) →' : '학습자 평균 (씨실) →'}</text>
      ${path}${dots}</svg>
    <figcaption class="small muted">${pts.length > 1 ? '흐린 점은 지난 버전이에요. 선을 따라 어떻게 나아졌는지 볼 수 있어요.' : '수정본을 만들면 버전마다 점이 늘어나요.'}</figcaption></figure>`;
}

const DIAG_KIND = { subjects: '교과 문제', capacity: '수준·분량 문제', unstable: '평가 흔들림', rules: '규정 위반', unknown: '원인 미분류' };
const DIAG_NEXT = {
  revise: ['막힌 교과 표적 수정으로 2회차 실행', '반드시 고칠 교과를 지정하고, 자동 반려를 더 넉넉하게(3회) 허용해요.'],
  revalidate: ['같은 편성표로 학생 평가만 다시', '편성표는 그대로 두고 수료 판정을 다시 해요.'],
  conditions: ['3단계 조건을 바꾼 뒤 2회차 실행', '교과 수정만으로는 같은 실패가 반복돼요. 아래 중 하나를 바꾸고 다시 오세요.'],
};

/** 1회차 실패 진단 → 2회차 경로 (코드 진단, AI 호출 없음) */
function diagnosisHtml(v, p) {
  const d = v.diagnosis;
  if (!d || d.passed !== false) return '';
  const [title, hint] = DIAG_NEXT[d.next] || ['2회차 실행', ''];
  const cause = (c) => `<li><b>${esc(DIAG_KIND[c.kind] || c.kind)}</b>${c.persona ? ` · ${esc(c.persona)}` : ''}
    <span class="small block">${esc(Array.isArray(c.detail) ? c.detail.join(' / ') : c.detail)}</span>
    ${c.target_names ? `<span class="small block">반드시 고칠 교과: ${c.target_names.map(esc).join(', ')}</span>` : ''}
    ${c.options ? `<ul class="small">${c.options.map((o) => `<li>${esc(o.label)}${o.add.length ? `: ${o.add.map(esc).join(', ')}` : ''}</li>`).join('')}</ul>` : ''}</li>`;
  return `<section class="card diagnosis" aria-label="실패 진단">
    <h2>${icon('list-checks')}실패 진단 ${src('calc')}</h2>
    <ul class="plain">${d.causes.map(cause).join('')}</ul>
    <div class="row">${d.next === 'conditions'
      ? `<a class="btn" href="#/p/${p.id}/conditions">${icon('sliders-horizontal', 'sm')}3단계 조건 바꾸기</a>
         <button class="btn primary" type="button" id="second">${icon('play', 'sm')}${esc(title)}</button>`
      : `<button class="btn primary" type="button" id="second">${icon('play', 'sm')}${esc(title)}</button>`}
      <span class="small muted">${esc(hint)}</span></div>
  </section>`;
}

function verdictHtml(vd, versions = [], current = null) {
  const axis = (a) => `<div class="axis ${a.passed ? 'ok' : 'bad'}"><b>${icon(a.passed ? 'circle-check' : 'circle-x', 'sm')} ${esc(a.name)} 축 ${a.passed ? '통과' : '미통과'}</b>
    <ul class="plain small">${a.reasons.map((x) => `<li>${esc(x)}</li>`).join('')}</ul></div>`;
  const failed = [vd.rules, vd.learners].filter((a) => !a.passed).map((a) => a.name);
  const reason = vd.passed
    ? (vd.coverage
      ? `규정 축과 학습자 축을 모두 통과했어요. 커버 대상 ${vd.coverage.covered.length}명이 모두 수료할 수 있어요${vd.coverage.weakest ? ` (가장 약한 대상: ${vd.coverage.weakest})` : ''}.`
      : `규정 축과 학습자 축을 모두 통과했어요. 학습자 평균 ${vd.avg.toFixed(2)}점이 기준 ${vd.threshold}점을 넘었어요.`)
    : `${failed.join('·')} 축을 통과하지 못했어요. 5단계 수정에서 고칠 지적을 골라 다음 버전을 만들어 주세요.`;
  return `<section class="card verdict ${vd.passed ? 'ok' : 'bad'}" aria-live="polite">
    <div class="vhead"><span class="vicon">${icon(vd.passed ? 'circle-check' : 'circle-x', 'lg')}</span>
      <div class="vtext"><h2>설계 판정: ${vd.passed ? '통과' : '미통과'}</h2><p class="small">${esc(reason)}</p></div>${src('calc')}</div>
    <div class="vgrid"><div class="axes">${axis(vd.rules)}${axis(vd.learners)}</div>${verdictMap(vd, versions, current)}</div>
    ${vd.warnings.length ? `<div class="warns"><b class="small">${icon('triangle-alert', 'sm')} 경고 (합격에는 영향 없음)</b><ul class="small">${vd.warnings.map((w) => `<li>${esc(w)}</li>`).join('')}</ul></div>` : ''}
  </section>`;
}

/** 수정본을 처음 열 때만: 바뀐·추가된 교과 행에 형광이 번졌다 사라지고, 평균 점수가 이전 값에서 올라간다 */
function revisionArrival(el, p, v) {
  if (!v.parent || !v.diff) return;
  const key = `uca.seenv.${p.id}.${v.no}`;
  try { if (sessionStorage.getItem(key)) return; sessionStorage.setItem(key, '1'); } catch { return; }
  const names = new Set([...v.diff.changed, ...v.diff.added]);
  $$(el, 'tr[data-name]').forEach((tr) => { if (names.has(tr.dataset.name)) tr.classList.add('changed-flash'); });
  const n = el.querySelector('[data-count][data-from]');
  if (!n || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const from = Number(n.dataset.from); const to = Number(n.dataset.count); const t0 = performance.now();
  const step = (t) => {
    const k = Math.min(1, (t - t0) / 700); const e = 1 - (1 - k) ** 3;
    n.textContent = (from + (to - from) * e).toFixed(2);
    if (k < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

function summaryBento(v, live, parentAvg = null) {
  const vd = v.verdict;
  const req = (v.checks?.courses || []).reduce((n, c) => n + c.results.filter((x) => x.status === 'fail').length + c.integrity_issues.length, 0)
    + v.schedule_checks.filter((x) => x.status === 'fail').length;
  const crit = live.filter((f) => f.severity === 'critical').length;
  const rv = v.review;
  const tiles = [];
  if (vd) {
    if (vd.coverage) {
      const cv = vd.coverage;
      const total = cv.covered.length + cv.uncovered.length;
      tiles.push(`<div class="kpi w4 ${vd.learners.passed ? 'pass' : 'fail'}"><span class="k">${icon('users', 'sm')}수료 커버 ${src('calc')}</span>
      <span class="v">${cv.covered.length}<small>/ ${total}명 수료 가능</small></span>
      <span class="small muted">${cv.uncovered.length ? `수료 불가: ${esc(cv.uncovered.join(', '))}` : `가장 약한 대상: ${esc(cv.weakest || '-')}`}${
        cv.excluded.length ? ` · 선발 제외 ${cv.excluded.length}명` : ''}${cv.support.length ? ` · 불가피 포함 ${cv.support.length}명` : ''} · 평균 ${vd.avg.toFixed(2)} (기준 ${vd.threshold})</span></div>`);
    } else {
      tiles.push(`<div class="kpi w4 ${vd.avg >= vd.threshold ? 'pass' : 'fail'}"><span class="k">${icon('users', 'sm')}학습 가능성 ${src('calc')}</span>
        <span class="v"><span data-count="${vd.avg.toFixed(2)}" ${parentAvg != null ? `data-from="${parentAvg.toFixed(2)}"` : ''}>${vd.avg.toFixed(2)}</span><small>/ 5 · 기준 ${vd.threshold}</small>${
          parentAvg != null && Math.abs(vd.avg - parentAvg) >= 0.005 ? `<span class="delta ${vd.avg > parentAvg ? 'up' : 'down'}">${vd.avg > parentAvg ? '+' : '−'}${Math.abs(vd.avg - parentAvg).toFixed(2)}</span>` : ''}</span>${meterSvg(vd.avg, 5, vd.threshold, vd.avg >= vd.threshold ? 'ok' : 'bad')}
        <span class="small muted">페르소나 ${v.persona_results.length}명 평균</span></div>`);
    }
  }
  if (rv && rv.max_total) {
    tiles.push(`<div class="kpi w4"><span class="k">${icon('scale', 'sm')}선정 가능성 ${src('ai')}</span>
      <span class="v">${esc(rv.expected_total)}<small>/ ${esc(rv.max_total)}점</small></span>${meterSvg(rv.expected_total, rv.max_total, null, 'ai')}
      <span class="small muted">참고용 — 실제 심사와 상관 미검증</span></div>`);
  } else if (vd?.review_score) {
    tiles.push(`<div class="kpi w4"><span class="k">${icon('scale', 'sm')}선정 가능성 ${src('ai')}</span><span class="v small-v">${esc(vd.review_score)}</span></div>`);
  }
  tiles.push(`<div class="kpi w2 ${req ? 'fail' : 'pass'}"><span class="k">${icon('calculator', 'sm')}필수 위반</span><span class="v">${req}<small>건</small></span>${src('calc')}</div>`);
  tiles.push(`<div class="kpi w2 ${crit ? 'warn' : ''}"><span class="k">${icon('list-checks', 'sm')}지적</span><span class="v">${live.length}<small>건</small></span>
    <span class="small muted">치명적 ${crit}</span></div>`);
  return `<section class="bento" aria-label="요약">${tiles.join('')}</section>`;
}

function isRisk(s, personas) {
  return personas.some((x) => x.levels[s.name] === 'low' || x.blockers.some((b) => b.startsWith(s.name)));
}

function heatHtml(subjects, personas) {
  return `<p class="small muted">교과 × 페르소나 예상 이해도예요. 누군가 '하'이거나 막힘으로 꼽은 교과는 빨간 줄로 표시해요. 교과 이름을 누르면 상세가 나와요.</p>
    <div class="scroll"><table class="heat"><thead><tr><th>주차</th><th>교과</th><th class="num">이론</th><th class="num">실습</th><th class="num">프로젝트</th><th class="num">원격</th>
      ${personas.map((x) => `<th class="ctr" title="${esc(x.name)}">${esc(x.name.slice(0, 6))}</th>`).join('')}</tr></thead><tbody>
    ${subjects.map((s) => {
      const lv = personas.map((x) => x.levels[s.name]);
      const stuck = personas.some((x) => x.blockers.some((b) => b.startsWith(s.name)));
      const remote = s.hours.remote_live + s.hours.remote_async;
      return `<tr class="pick ${isRisk(s, personas) ? 'risk' : ''}" data-row data-name="${esc(s.name)}"><td class="mono small">${s.week_start}${s.week_end !== s.week_start ? `–${s.week_end}` : ''}</td>
        <td><button type="button" class="cell-btn" data-sid="${esc(s.id)}">${esc(s.name)}</button>${stuck ? ` <span class="b warn">막힘</span>` : ''}</td>
        <td class="num mono">${s.hours.theory}</td><td class="num mono">${s.hours.practice}</td><td class="num mono">${s.hours.project}</td>
        <td class="num mono">${remote || '—'}</td>
        ${lv.map((l) => (l ? `<td class="lv ${LV[l][1]}">${LV[l][0]}</td>` : '<td class="lv muted">—</td>')).join('')}</tr>`;
    }).join('')}
    </tbody></table></div>`;
}

function personaCard(x) {
  return `<div class="pc"><div class="pc-head"><b>${esc(x.name)}</b>
      ${badge(x.completion === 'ok' ? 'pass' : x.completion === 'risk' ? 'warn' : 'fail', `수료 ${L(x.completion)}`)}</div>
    <div class="pc-score">${x.avg.toFixed(2)}<span class="small muted"> / 5 · ${x.runs}회${x.spread ? ` · 차이 ${x.spread}` : ''}</span></div>
    <div class="bars">${Object.entries(CRIT).map(([k, t]) => `<div class="bar" title="${esc(x.score_reasons[k] || '')}"><span>${t}</span>
      ${meterSvg(x.scores[k], 5, null, x.scores[k] <= 2 ? 'bad' : '')}<b>${Number(x.scores[k]).toFixed(1)}</b></div>`).join('')}</div>
    ${x.blockers.length ? `<div class="pc-block small"><b>막히는 지점 ${x.blockers.length}</b><ul>${x.blockers.slice(0, 3).map((b) => `<li>${esc(b)}</li>`).join('')}</ul>
      ${x.blockers.length > 3 ? `<details class="more"><summary>${x.blockers.length - 3}개 더 보기</summary><ul>${x.blockers.slice(3).map((b) => `<li>${esc(b)}</li>`).join('')}</ul></details>` : ''}</div>` : ''}
    ${x.portfolio_level ? `<div class="small muted">포트폴리오: ${esc(x.portfolio_level)}</div>` : ''}</div>`;
}

function reviewHtml(rv) {
  return `<p class="small">${esc(rv.summary)}</p>
    ${rv.items.length ? `<div class="scroll"><table><thead><tr><th>항목</th><th class="num">배점</th><th class="num">예상</th><th>이유</th></tr></thead><tbody>
      ${rv.items.map((i) => `<tr><td class="small">${esc(i.item)}</td><td class="num mono">${i.points}</td><td class="num mono">${i.expected}</td><td class="small">${esc(i.reason)}</td></tr>`).join('')}
      <tr class="total"><td><b>합계</b></td><td class="num mono">${rv.max_total}</td><td class="num mono"><b>${rv.expected_total}</b></td><td class="small muted">실제 심사와의 상관은 검증되지 않았어요</td></tr>
    </tbody></table></div>` : '<p class="small muted">공고에 심사채점표가 없어 항목별 점수는 내지 않았어요.</p>'}`;
}

function practitionerHtml(pr) {
  const sevLabel = { critical: '치명적', major: '개선권장', minor: '사소함' };
  return `<p class="small">${esc(pr.summary)}</p>
    ${pr.portfolio_score ? `<p class="small">포트폴리오 경쟁력 <b>${esc(pr.portfolio_score)}</b> / 5 <span class="muted">(현업 에이전트 판단, 참고용)</span></p>` : ''}
    ${pr.issues.length ? `<div class="scroll"><table><thead><tr><th>심각도</th><th>관점</th><th>문제</th><th>제안</th></tr></thead><tbody>
      ${pr.issues.map((i) => `<tr><td>${badge(i.severity === 'critical' ? 'fail' : i.severity === 'major' ? 'warn' : 'info', sevLabel[i.severity] || i.severity)}</td>
        <td class="small">${esc(i.kind)}</td><td class="small">${esc(i.problem)}</td><td class="small">${esc(i.suggestion)}</td></tr>`).join('')}
    </tbody></table></div>` : '<p class="small muted">현업 지적이 없어요.</p>'}`;
}

function checksHtml(v) {
  const rows = [];
  for (const c of v.checks?.courses || []) {
    for (const x of c.results) if (x.status !== 'pass') rows.push([x.rule_id, x.item, x.criterion, x.actual, x.status, L(x.origin)]);
    for (const i of c.integrity_issues) rows.push(['-', `숫자 불일치: ${i}`, '', '', 'fail', '편성표']);
  }
  for (const x of v.schedule_checks) rows.push([x.rule_id, x.item, x.criterion, x.actual, x.status, '편성 검사']);
  const total = (v.checks?.courses || []).reduce((n, c) => n + c.results.length, 0);
  return `<p class="small muted">공고·프리셋 규정 ${total}건 중 통과하지 못한 것과 편성 검사 결과예요.</p>
    ${rows.length ? `<div class="scroll"><table><thead><tr><th>ID</th><th>항목</th><th>기준</th><th>실제</th><th>결과</th><th>출처</th></tr></thead><tbody>
    ${rows.map((x) => `<tr><td class="mono small">${esc(x[0])}</td><td>${esc(x[1])}</td><td class="mono small">${esc(x[2])}</td>
      <td class="mono small">${esc(x[3])}</td><td>${badge(x[4])}</td><td class="small">${esc(x[5])}</td></tr>`).join('')}
    </tbody></table></div>` : `<p class="small">${badge('pass', '모두 통과')} 통과하지 못한 규정·편성 검사가 없어요.</p>`}`;
}

function showSubject(s, personas, findings) {
  const related = findings.filter((f) => f.problem.includes(s.name) || f.target?.subject_id === s.name);
  evidencePanel(`<h3>${esc(s.name)}</h3>
    <p class="small muted">${s.week_start}~${s.week_end}주차 · 이론 ${s.hours.theory} · 실습 ${s.hours.practice} · 프로젝트 ${s.hours.project} · ${esc(s.instructor_type)}</p>
    ${s.objectives.length ? `<b class="small">학습목표</b><ul class="small">${s.objectives.map((o) => `<li>${esc(o)}</li>`).join('')}</ul>` : ''}
    ${s.assessment ? `<p class="small"><b>평가</b> ${esc(s.assessment)}</p>` : ''}
    ${s.prerequisites.length ? `<p class="small"><b>선수</b> ${s.prerequisites.map(esc).join(', ')}</p>` : ''}
    ${s.rationale ? `<p class="small"><b>설계 근거</b> ${esc(s.rationale)} <span class="muted">(검증에는 숨김)</span></p>` : ''}
    <b class="small">페르소나 이해도 ${src('ai')}</b><ul class="small plain">${personas.map((x) => `<li>${esc(x.name)}: ${x.levels[s.name] ? LV[x.levels[s.name]][0] : '—'}</li>`).join('')}</ul>
    ${related.length ? `<b class="small">관련 지적</b>${findingList(related)}` : ''}`, '교과 상세');
  const p = document.getElementById('panel');
  bindFindings(p, findings);
}

function intentBadge(ic) {
  const label = { full: ['pass', '반영'], partial: ['warn', '부분 반영'], none: ['fail', '미반영'] }[ic.reflection] || ['info', ic.reflection];
  return badge(label[0], label[1]);
}

function intentHtml(ic, findings) {
  const byId = Object.fromEntries(findings.map((f) => [f.id, f]));
  return `<p class="muted small">페르소나·심사는 설계 의도를 모른 채 평가했어요. 그 뒤에 의도와 결과를 나란히 비교한 결과이고, 판정은 바꾸지 않아요.</p>
    <ul class="small">${ic.evidence.map((e) => `<li>${esc(e)}</li>`).join('')}</ul>
    ${ic.burdens.length ? `<b class="small">의도 때문에 생긴 부담 (5단계에서 의도를 지킬지 정하세요)</b>
      <ul class="small">${ic.burdens.map((b) => `<li>${esc(byId[b.finding_id]?.problem || b.finding_id)}<div class="muted">${esc(b.reason)}</div></li>`).join('')}</ul>` : ''}`;
}

function importBtn(p) {
  return `<label class="btn sm" title="이 앱이 내보낸 엑셀·CSV 형식"${p.job ? ' aria-disabled="true"' : ''}>${icon('upload', 'sm')}기존 편성표 가져오기
    <input type="file" id="import" accept=".xlsx,.csv" hidden ${p.job ? 'disabled' : ''}></label>`;
}

function bindImport(el, p) {
  const input = el.querySelector('#import');
  if (!input) return;
  input.onchange = () => busy(null, async () => {
    const f = input.files[0];
    if (!f) return;
    const fd = new FormData();
    fd.append('file', f);
    await api(`/api/projects/${p.id}/versions/import`, fd);
    refresh();
  });
}

function detailHtml(v, p) {
  const d = v.detail;
  const g = d.gate;
  const kcName = Object.fromEntries(d.kcs.map((k) => [k.id, k.name]));
  const subjects = v.curriculum.courses.flatMap((c) => c.subjects);
  return `<section class="card"><div class="card-head"><h2>${icon('list-checks')}상세 설계 ${src('ai', 'AI 작성')}</h2>
      ${g.ok ? badge('pass', '코드 관문 통과') : g.deviation ? badge('fail', '편성 이탈') : badge('warn', '관문 확인 필요')}</div>
    ${g.deviation ? `<div class="warns"><b class="small">${icon('triangle-alert', 'sm')} 편성 이탈 — 단원 시간 합이 편성표와 달라요</b>
      <ul class="small">${g.hour_mismatch.map((m) => `<li>${esc(m.subject)}: 편성 ${m.schedule}시간 · 단원 ${m.units}시간</li>`).join('')}
        ${g.notes.map((n) => `<li>${esc(n)}</li>`).join('')}</ul>
      <div class="row gap-top-sm"><button class="btn sm" data-resolve="fit_detail" ${p.job ? 'disabled' : ''}>상세를 편성에 맞추기 (코드 조정)</button>
        <button class="btn sm" data-resolve="update_schedule" ${p.job ? 'disabled' : ''}>편성표에 반영해 새 버전 검증</button></div></div>` : ''}
    ${g.uncovered_kcs.length ? `<p class="small warn-text">단원에서 다루지 않은 KC: ${g.uncovered_kcs.map(esc).join(', ')}</p>` : ''}
    ${g.goals_without_kc.length ? `<p class="small warn-text">KC가 없는 목표: ${g.goals_without_kc.join(', ')}번</p>` : ''}
    <h3 class="sub-h">훈련 목표</h3><ol class="small">${d.goals.map((x) => `<li>${esc(x)}</li>`).join('')}</ol>
    <details class="inner"><summary>지식 요소(KC) ${d.kcs.length}개</summary><ul class="small">${d.kcs.map((k) => `<li><span class="mono">${esc(k.id)}</span> ${esc(k.name)} <span class="muted">목표 ${k.goal_ids.join(', ')}</span></li>`).join('')}</ul></details>
    ${subjects.map((s) => {
      const u = d.units[s.name];
      if (!u) return '';
      return `<details class="inner"><summary>${esc(s.name)} · 단원 ${u.units.length}개 · ${u.units.reduce((n, x) => n + x.hours, 0)}/${s.hours.theory + s.hours.practice + s.hours.project}시간</summary>
        <div class="scroll"><table><thead><tr><th>단원</th><th class="num">시간</th><th>구분</th><th>활동</th><th>KC</th><th>자료</th><th>확인</th></tr></thead><tbody>
        ${u.units.map((x) => `<tr><td>${esc(x.title)}</td><td class="num mono">${x.hours}</td><td class="small">${esc(x.kind)}</td>
          <td class="small">${x.activities.map(esc).join(' · ')}</td><td class="small">${x.kc_ids.map((k) => `<span title="${esc(kcName[k] || '')}">${esc(k)}</span>`).join(' ')}</td>
          <td class="small">${x.materials.map(esc).join(' · ')}</td><td class="small">${esc(x.assessment)}</td></tr>`).join('')}
        </tbody></table></div></details>`;
    }).join('')}
  </section>`;
}

// c4b 생성 전에 찾은 운영 규정 조문과, 생성기가 교과 메모에 인용한 조문
function regulationHtml(v, p) {
  const regs = p.data.regulations || [];
  const cites = {};
  v.curriculum.courses.flatMap((c) => c.subjects).forEach((s) => (s.compliance_notes || []).forEach((n) => {
    if (n.article) (cites[(n.article.match(/제\d+조(의\d+)?/) || [n.article])[0]] ||= []).push({ s: s.name, claim: n.claim });
  }));
  if (!regs.length && !Object.keys(cites).length) return '';
  const key = (a) => (a.match(/제\d+조(의\d+)?/) || [a])[0];
  const known = new Set(regs.map((a) => key(a.article)));
  const extra = Object.keys(cites).filter((k) => !known.has(k));
  return sec('regs', `근거로 찾은 운영 규정 조문 ${regs.length}개`, {
    ic: 'quote', tag: src('notice', '규정집'),
    chip: `인용 ${Object.keys(cites).length}${extra.length ? ` · 확인 안 된 인용 ${extra.length}` : ''}`,
    body: `<p class="small muted">생성 전에 기본 규정집(고용노동부 고시)과 1단계 서류의 '규정·지침'에서 키워드로 찾아 생성기에 넘긴 조문이에요. 숫자 판정은 규정 검사가 해요.</p>
    <div class="scroll"><table><thead><tr><th>조문</th><th>출처</th><th>인용한 교과</th></tr></thead><tbody>
    ${regs.map((a) => `<tr><td><b>${esc(a.article)}</b><div class="small muted">${esc(a.excerpt.slice(0, 160))}…</div></td>
      <td class="small">${esc(a.source)}</td>
      <td class="small">${(cites[key(a.article)] || []).map((c) => `<div><b>${esc(c.s)}</b> ${esc(c.claim)}</div>`).join('') || '<span class="muted">—</span>'}</td></tr>`).join('')}
    ${extra.map((k) => `<tr><td>${badge('warn', '검색 결과에 없음')} <b>${esc(k)}</b></td><td class="small muted">—</td>
      <td class="small">${cites[k].map((c) => `<div><b>${esc(c.s)}</b> ${esc(c.claim)}</div>`).join('')}</td></tr>`).join('')}
    </tbody></table></div>`,
  });
}

