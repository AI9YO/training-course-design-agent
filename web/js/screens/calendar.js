import { api } from '../api.js';
import { $, $$, badge, busy, closeDrawer, esc, evidencePanel, icon, screenHead, src, toast } from '../ui.js';
import { setVersionBar } from './project.js';

/*
 * 일차별 편성표(달력 배치).
 * 교과는 4단계에서 정한 그대로 두고, 실제 달력(월~금, 공휴일·기관 휴강일 제외)에 오전·오후 칸으로 놓는다.
 * 보기 3가지: 주간표(제출용 모양) · 월 달력(휴일 한눈에) · 교과별(계획 주차 대비 실제 기간).
 * 칸을 누르면 교과 고정·교과 외 일정·휴강을 정하고, 나머지 칸은 서버가 다시 배치한다.
 */

const WD = ['월', '화', '수', '목', '금', '토', '일'];
const TRACK = { common: '공통', track: '직무', capstone: '프로젝트' };
const VIEWS = [['week', '주간표', 'grid-3x3'], ['month', '월 달력', 'calendar-days'], ['subject', '교과별', 'list-checks']];
const VIEW_KEY = 'uca.tt.view';

let S = null;   // { p, no, data, course, view, focus }

const md = (iso) => `${Number(iso.slice(5, 7))}.${Number(iso.slice(8, 10))}`;
const mdw = (iso) => `${Number(iso.slice(5, 7))}/${Number(iso.slice(8, 10))}(${WD[(new Date(`${iso}T00:00`).getDay() + 6) % 7]})`;
const h = (x) => `${Math.round(x * 10) / 10}`;
const pct = (x) => `${(x * 100).toFixed(1)}%`;
const daysBetween = (a, b) => Math.round((new Date(`${b}T00:00`) - new Date(`${a}T00:00`)) / 86400000);

export async function renderCalendar(el, p, r) {
  if (!p.versions.length) {
    el.innerHTML = `${screenHead('4단계 · 일차별 편성표', '일차별 편성표', '')}
      <section class="card"><div class="empty-state">${icon('calendar-days', 'lg')}<h3>먼저 편성표를 만들어 주세요</h3>
      <p>4단계에서 교과와 시간을 정하면, 실제 달력의 훈련일에 오전·오후로 나눠 놓아 드려요.</p>
      <a class="btn primary" href="#/p/${p.id}/generate">${icon('arrow-right', 'sm')}생성·검증으로</a></div></section>`;
    return;
  }
  const no = r.version || p.versions[p.versions.length - 1].no;
  setVersionBar(p, no, 'calendar');
  const data = await api(`/api/projects/${p.id}/versions/${no}/timetable`);
  let view = 'week';
  try { view = localStorage.getItem(VIEW_KEY) || 'week'; } catch { /* 저장 불가 */ }
  const keep = S && S.p.id === p.id && S.no === no;
  S = { p, no, data, el, course: keep ? Math.min(S.course, data.courses.length - 1) : 0,
    view: VIEWS.some((v) => v[0] === view) ? view : 'week', focus: keep ? S.focus : null };
  draw();
}

// ── 그리기 ────────────────────────────────────────────────

function draw() {
  const { el, data, p, no } = S;
  const c = data.courses[S.course];
  const tone = toneMap(c);
  const ver = p.versions.find((v) => v.no === no);
  el.innerHTML = `
    ${screenHead('4단계 · 일차별 편성표', `일차별 편성표 · v${no}`,
      '교과를 실제 달력의 훈련일(월~금)에 오전·오후로 놓았어요. 공휴일과 기관 휴강일은 건너뛰고, 칸을 누르면 교과를 고정하거나 교과 외 일정을 넣을 수 있어요.',
      `<a class="btn sm" href="#/p/${p.id}/generate/v${no}">${icon('chevron-left', 'sm')}편성표·판정</a>
       <button class="btn sm" type="button" id="tt-print">${icon('printer', 'sm')}인쇄</button>
       <a class="btn sm primary" href="/api/projects/${p.id}/versions/${no}/export.xlsx">${icon('download', 'sm')}엑셀로 받기</a>`)}
    ${data.locked ? `<section class="decision gate"><span class="di">${icon('lock')}</span><p>v${no}은 승인된 버전이라 배치를 고칠 수 없어요. 고치려면 6단계에서 승인을 취소해 주세요.</p></section>` : ''}
    ${data.courses.length > 1 ? `<div class="tabs" role="tablist" aria-label="과정">${data.courses.map((x, i) => `<button type="button" role="tab" aria-selected="${i === S.course}" data-course="${i}" class="tab ${i === S.course ? 'on' : ''}">${esc(x.course)}</button>`).join('')}</div>` : ''}
    ${settingsCard(c)}
    ${kpis(c)}
    ${issues(c)}
    <section class="card tt-card">
      <div class="tt-bar">
        <div class="tabs" role="tablist" aria-label="보기">${VIEWS.map(([k, t, ic]) => `<button type="button" role="tab" aria-selected="${S.view === k}" class="tab ${S.view === k ? 'on' : ''}" data-view="${k}">${icon(ic, 'sm')}${t}</button>`).join('')}</div>
        ${legend(c, tone)}
      </div>
      <div id="tt-body" class="${S.focus ? 'focusing' : ''}">${S.view === 'month' ? monthView(c, tone) : S.view === 'subject' ? subjectView(c, tone) : weekView(c, tone)}</div>
      <p class="small muted tt-foot">${icon('info', 'sm')} 이론·실습·프로젝트 시간은 교과의 시간 비율대로 나눠 셌어요. ${ver?.approved ? '' : '배치를 바꿔도 교과 내용과 검증 결과는 그대로예요.'}
        ${data.meta?.inherited_from ? ` v${data.meta.inherited_from}의 개강일·휴강일·교과 외 일정을 이어받았어요(교과 고정은 제외).` : ''}
        ${data.meta?.updated_at ? ` 마지막 배치 수정 ${esc(data.meta.updated_at.replace('T', ' ').slice(0, 16))} · ${esc(data.meta.updated_by || '')}` : ''}</p>
    </section>`;
  bind(c);
}

/** 교과 → 색 칸 이름. 같은 구분 안에서 이웃 교과가 다른 농도가 되도록 차례로 돌린다 */
function toneMap(c) {
  const n = { common: 0, track: 0, capstone: 0 };
  const m = {};
  c.subjects.forEach((s) => { const k = s.track in n ? s.track : 'common'; m[s.id] = `tk-${k} tn-${n[k] % 4}`; n[k] += 1; });
  return m;
}

function settingsCard(c) {
  const { data } = S;
  const st = data.settings;
  const dis = data.locked ? 'disabled' : '';
  const daily = c.daily_hours;
  const splits = [...new Set([daily / 2, Math.floor(daily / 2), Math.ceil(daily / 2), Math.floor(daily / 2) - 1, Math.ceil(daily / 2) + 1])]
    .filter((x) => x > 0 && x < daily).sort((a, b) => a - b);
  const am = c.slot_hours.am;
  const years = data.holiday_years;
  return `<section class="card tt-set" aria-label="배치 설정">
    <div class="tt-fields">
      <label class="fld"><span>개강일 ${c.provisional_start ? badge('warn', '임시') : ''}</span>
        <input type="date" id="tt-start" value="${esc(c.start_date)}" ${dis}></label>
      <label class="fld"><span>하루 나눔 (${h(daily)}시간)</span>
        <select id="tt-am" ${dis}>${splits.map((x) => `<option value="${x}" ${Math.abs(x - am) < 1e-6 ? 'selected' : ''}>오전 ${h(x)} · 오후 ${h(daily - x)}시간</option>`).join('')}</select></label>
      <div class="fld"><span>훈련 요일</span><div class="tt-wd" aria-label="월요일부터 금요일">${WD.slice(0, 5).map((d) => `<i>${d}</i>`).join('')}${WD.slice(5).map((d) => `<i class="off">${d}</i>`).join('')}</div></div>
      <div class="fld"><span>공휴일</span><button type="button" class="btn link sm" id="tt-hol">${icon('calendar-days', 'sm')}관공서 공휴일 ${years.length ? `${years[0]}~${years[years.length - 1]}년` : '자료 없음'} 반영 ${src('calc', '규정')}</button></div>
    </div>
    <div class="tt-closures">
      <span class="small muted">기관 휴강일</span>
      ${st.closures.length ? st.closures.slice().sort((a, b) => a.date.localeCompare(b.date)).map((x) => `<span class="tt-chip">${esc(mdw(x.date))} ${esc(x.label)}
        ${data.locked ? '' : `<button type="button" class="tt-x" data-unclose="${esc(x.date)}" aria-label="${esc(x.date)} 휴강 지우기">${icon('x', 'sm')}</button>`}</span>`).join('') : '<span class="small muted">없음</span>'}
      ${data.locked ? '' : `<button type="button" class="btn link sm" id="tt-addclose">${icon('plus', 'sm')}휴강일 추가</button>`}
      ${optionalHtml(c)}
    </div>
  </section>`;
}

/** 관공서 공휴일은 아니지만 기관이 고를 수 있는 휴일(예: 2025년 근로자의 날) */
function optionalHtml(c) {
  const opts = c.optional_days || [];
  if (!opts.length) return '';
  return `<span class="tt-opt">${opts.map((o) => `<label class="small"><input type="checkbox" data-opt="${esc(o.date)}" ${o.observed ? 'checked' : ''} ${S.data.locked ? 'disabled' : ''}>
    ${esc(mdw(o.date))} ${esc(o.name)} 쉼</label>`).join('')}</span>`;
}

function kpis(c) {
  const t = c.totals;
  const slack = c.end_date ? daysBetween(c.end_date, c.limit_date) : null;
  const over = slack != null && slack < 0;
  const r = t.ratios;
  const floor = t.project_floor || 0;
  const pOk = r.project + 1e-9 >= floor;
  const hoursOk = Math.abs(t.placed_hours - t.target_hours) < 0.01;
  return `<section class="bento tt-kpis" aria-label="배치 요약">
    <div class="kpi w4 ${over ? 'fail' : 'pass'}"><span class="k">${icon('calendar-days', 'sm')}개강 → 수료</span>
      <span class="v small-v">${esc(mdw(c.start_date))} → ${c.end_date ? esc(mdw(c.end_date)) : '—'}</span>
      <span class="small muted">기간 상한 ${esc(mdw(c.limit_date))} · ${over ? `<b class="t-fail">${-slack}일 넘음</b>` : `여유 ${slack}일`}</span></div>
    <div class="kpi w2"><span class="k">${icon('clock', 'sm')}훈련일</span><span class="v">${t.train_days}<small>일</small></span>
      <span class="small muted">${t.calendar_weeks}주 · 공휴일 ${t.holiday_days}일${t.closure_days ? ` · 휴강 ${t.closure_days}일` : ''} 뺌</span></div>
    <div class="kpi w2 ${hoursOk ? 'pass' : 'warn'}"><span class="k">${icon('calculator', 'sm')}교과 시간</span><span class="v">${h(t.placed_hours)}<small>/${h(t.target_hours)}h</small></span>
      <span class="small muted">${t.event_hours ? `교과 외 일정 ${h(t.event_hours)}h 별도` : '교과 외 일정 없음'}</span></div>
    <div class="kpi w4 ${pOk ? 'pass' : 'fail'}"><span class="k">${icon('scale', 'sm')}이론 · 실습 · 프로젝트</span>
      ${stackBar(t.split, floor, true)}
      <span class="small tt-split"><i class="sw th"></i>이론 ${pct(r.theory)} <i class="sw pr"></i>실습 ${pct(r.practice)} <i class="sw pj"></i>프로젝트 <b class="${pOk ? '' : 't-fail'}">${pct(r.project)}</b>${floor ? ` <span class="muted">(하한 ${Math.round(floor * 100)}%)</span>` : ''}</span></div>
  </section>`;
}

/** 이론·실습·프로젝트 누적 막대. floor가 있으면 프로젝트 하한선을 오른쪽 끝에서 잰다 */
function stackBar(sp, floor = 0, big = false) {
  const tot = sp.theory + sp.practice + sp.project;
  if (!tot) return `<svg class="stack ${big ? 'big' : ''}" viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true"><rect class="s-bg" width="100" height="10" rx="2"/></svg>`;
  const a = (sp.theory / tot) * 100; const b = (sp.practice / tot) * 100;
  const label = `이론 ${pct(sp.theory / tot)}, 실습 ${pct(sp.practice / tot)}, 프로젝트 ${pct(sp.project / tot)}`;
  return `<svg class="stack ${big ? 'big' : ''}" viewBox="0 0 100 10" preserveAspectRatio="none" role="img" aria-label="${esc(label)}"><title>${esc(label)}</title>
    <rect class="s-th" x="0" width="${a}" height="10"/><rect class="s-pr" x="${a}" width="${b}" height="10"/><rect class="s-pj" x="${a + b}" width="${100 - a - b}" height="10"/>
    ${floor ? `<rect class="s-floor" x="${Math.max(0, 100 - floor * 100) - 0.4}" width="0.8" height="10"/>` : ''}</svg>`;
}

function issues(c) {
  if (!c.issues.length) return '';
  const ic = { fail: 'circle-x', warn: 'triangle-alert', info: 'info' };
  return `<section class="tt-issues" aria-label="배치 점검">${c.issues.map((x) => `<p class="callout ${x.level}">${icon(ic[x.level] || 'info', 'sm')}<span>${esc(x.text)}</span>
    ${x.code === 'provisional_start' && !S.data.locked ? '<button type="button" class="btn link sm" data-focus-start>개강일 넣기</button>' : ''}</p>`).join('')}</section>`;
}

function legend(c, tone) {
  return `<div class="tt-legend" role="group" aria-label="교과 강조 (누르면 그 교과 칸만 진하게)">${c.subjects.map((s) => `<button type="button" class="lg ${tone[s.id]} ${S.focus === s.id ? 'on' : ''}" data-lg="${esc(s.id)}" aria-pressed="${S.focus === s.id}" title="${esc(s.name)} · ${h(s.hours)}시간">
    <i></i>${esc(short(s.name, 14))}</button>`).join('')}</div>`;
}

const short = (s, n) => (s.length > n ? `${s.slice(0, n - 1)}…` : s);

// ── 주간표 ──

function weekView(c, tone) {
  const weeks = new Map();
  c.days.forEach((d) => { if (!weeks.has(d.week)) weeks.set(d.week, []); weeks.get(d.week).push(d); });
  const wInfo = Object.fromEntries(c.weeks.map((w) => [w.no, w]));
  const rows = [...weeks.entries()].filter(([no]) => wInfo[no]).map(([no, days]) => {
    const w = wInfo[no];
    const train = days.filter((d) => d.status === 'train');
    const range = train.length ? `${md(days.find((d) => d.status !== 'before')?.date || days[0].date)}~${md([...days].reverse().find((d) => d.status !== 'after')?.date || days[days.length - 1].date)}` : '';
    const am = []; const pm = [];
    days.forEach((d) => {
      if (d.status === 'before' || d.status === 'after') {
        am.push(`<td class="tt-c out ${d.label ? 'hol' : ''}" rowspan="2"><span class="cd">${esc(md(d.date))}</span><span class="cn">${esc(d.label || (d.status === 'before' ? '개강 전' : '수료 후'))}</span></td>`);
        return;
      }
      if (d.status !== 'train') { am.push(offCell(d)); return; }
      const [a, b] = d.slots;
      if (sameOne(a, b)) { am.push(slotCell(d, a, tone, true, b)); return; }
      am.push(slotCell(d, a, tone)); pm.push(slotCell(d, b, tone));
    });
    return `<tr class="am"><th scope="rowgroup" rowspan="2" class="wk"><b>${no}주차</b><small>(${esc(range)})</small></th><th class="sl">오전<small>${h(c.slot_hours.am)}h</small></th>${am.join('')}
        <td rowspan="2" class="wsum">${w.hours ? `<b>${h(w.hours)}h</b>${stackBar(w)}` : ''}${w.off_days ? `<small class="t-hol">휴일 ${w.off_days}</small>` : ''}${w.event_hours ? `<small>일정 ${h(w.event_hours)}h</small>` : ''}</td></tr>
      <tr class="pm"><th class="sl">오후<small>${h(c.slot_hours.pm)}h</small></th>${pm.join('')}</tr>`;
  }).join('');
  return `<div class="scroll tt-scroll"><table class="tt">
    <caption class="sr-only">${esc(c.course)} 주간 편성표. 행은 주차와 오전·오후, 열은 월요일부터 금요일.</caption>
    <thead><tr><th scope="col">일정</th><th scope="col">시간</th>${WD.slice(0, 5).map((d) => `<th scope="col">${d}</th>`).join('')}<th scope="col" class="wsum">주 합계</th></tr></thead>
    <tbody>${rows}</tbody></table></div>`;
}

/** 오전·오후를 한 칸으로 합칠지: 같은 교과 하나뿐이거나 같은 교과 외 일정일 때(고정 여부도 같아야 한다) */
const sameOne = (a, b) => a.pinned === b.pinned && (a.event ? a.event === b.event
  : !b.event && a.segments.length === 1 && b.segments.length === 1 && a.segments[0].subject_id === b.segments[0].subject_id);

function offCell(d) {
  const kind = d.status === 'closure' ? '기관 휴강' : d.status === 'optional' ? '선택 휴일' : '공휴일';
  return `<td class="tt-c off ${d.status}" rowspan="2"><button type="button" class="cbtn" data-day="${esc(d.date)}" aria-label="${esc(`${mdw(d.date)} ${kind} ${d.label}`)}">
    <span class="cd">${esc(md(d.date))}</span><span class="cn">${esc(d.label)}</span></button></td>`;
}

function slotCell(d, s, tone, merged = false, s2 = null) {
  const segs = s.segments;
  const sid = segs.length === 1 ? segs[0].subject_id : '';
  const cls = s.event ? 'ev' : segs.length ? tone[segs[0].subject_id] || '' : 'empty';
  const hours = merged ? s.hours + s2.hours : s.hours;
  const label = s.event ? s.event : segs.map((g) => g.name).join(', ') || '빈 칸';
  const body = s.event ? `<span class="cn">${esc(s.event)}</span>`
    : segs.length > 1 ? segs.map((g) => `<span class="cn part ${tone[g.subject_id] || ''}" data-sid="${esc(g.subject_id)}">${esc(g.name)} <small>${h(g.hours)}h</small></span>`).join('')
      : segs.length ? `<span class="cn">${esc(segs[0].name)}</span>` : '<span class="cn muted">빈 칸</span>';
  const slotName = merged ? '오전·오후' : s.slot === 'am' ? '오전' : '오후';
  return `<td class="tt-c ${cls} ${merged ? 'm2' : ''}" ${merged ? 'rowspan="2"' : ''} ${sid ? `data-sid="${esc(sid)}"` : ''}>
    <button type="button" class="cbtn" data-date="${esc(d.date)}" data-slot="${merged ? 'day' : s.slot}"
      aria-label="${esc(`${mdw(d.date)} ${slotName} ${d.day_no}일차, ${label} ${h(hours)}시간${s.pinned ? ', 고정' : ''}`)}">
      ${s.slot === 'am' ? `<span class="cd">${esc(md(d.date))}<i>${d.day_no}일차</i></span>` : ''}${body}${s.pinned ? `<span class="pin" title="고정한 칸">${icon('pin', 'sm')}</span>` : ''}</button></td>`;
}

// ── 월 달력 ──

function monthView(c, tone) {
  const byDate = Object.fromEntries(c.days.map((d) => [d.date, d]));
  const first = c.days.find((d) => d.status !== 'before')?.date || c.start_date;
  const last = [...c.days].reverse().find((d) => d.status !== 'after')?.date || first;
  const months = [];
  let y = Number(first.slice(0, 4)); let m = Number(first.slice(5, 7));
  const ly = Number(last.slice(0, 4)); const lm = Number(last.slice(5, 7));
  while (y < ly || (y === ly && m <= lm)) { months.push([y, m]); m += 1; if (m > 12) { m = 1; y += 1; } }
  const holidays = Object.fromEntries((c.holidays || []).map((x) => [x.date, x.name]));
  return `<div class="tt-months">${months.map(([yy, mm]) => {
    const start = new Date(yy, mm - 1, 1); const lead = (start.getDay() + 6) % 7;
    const n = new Date(yy, mm, 0).getDate();
    const cells = [];
    for (let i = 0; i < lead; i += 1) cells.push('<div class="mc blank" aria-hidden="true"></div>');
    for (let dd = 1; dd <= n; dd += 1) {
      const iso = `${yy}-${String(mm).padStart(2, '0')}-${String(dd).padStart(2, '0')}`;
      const wd = (lead + dd - 1) % 7;
      const d = byDate[iso];
      const hn = holidays[iso] || (d && d.status !== 'train' && d.label) || '';
      if (wd >= 5) { cells.push(`<div class="mc we ${hn ? 'hol' : ''}"><span class="md">${dd}</span>${hn ? `<span class="mh">${esc(short(hn, 6))}</span>` : ''}</div>`); continue; }
      if (!d || d.status === 'before' || d.status === 'after') { cells.push(`<div class="mc out"><span class="md">${dd}</span>${hn ? `<span class="mh">${esc(short(hn, 8))}</span>` : ''}</div>`); continue; }
      if (d.status !== 'train') {
        cells.push(`<button type="button" class="mc off ${d.status}" data-day="${iso}" aria-label="${esc(`${mdw(iso)} ${d.label}`)}"><span class="md">${dd}</span><span class="mh">${esc(short(d.label, 10))}</span></button>`);
        continue;
      }
      cells.push(`<button type="button" class="mc tr" data-date="${iso}" data-slot="am" aria-label="${esc(`${mdw(iso)} ${d.day_no}일차, 오전 ${slotText(d.slots[0])}, 오후 ${slotText(d.slots[1])}`)}">
        <span class="md">${dd}<i>${d.day_no}일차</i></span>
        ${d.slots.map((s) => `<span class="ms ${s.event ? 'ev' : s.segments.length ? tone[s.segments[0].subject_id] || '' : 'empty'}" ${s.segments.length === 1 ? `data-sid="${esc(s.segments[0].subject_id)}"` : ''}>${esc(short(slotText(s), 11))}</span>`).join('')}</button>`);
    }
    return `<section class="tt-month"><h3>${yy}년 ${mm}월</h3><div class="mgrid">${WD.map((w, i) => `<div class="mh-d ${i >= 5 ? 'we' : ''}">${w}</div>`).join('')}${cells.join('')}</div></section>`;
  }).join('')}</div>`;
}

const slotText = (s) => s.event || s.segments.map((g) => g.name).join(' · ') || '빈 칸';

// ── 교과별 ──

function subjectView(c, tone) {
  const W = c.weeks.length ? Math.max(...c.weeks.map((w) => w.no)) : 1;
  const maxPlan = Math.max(W, ...c.subjects.map((s) => s.plan_weeks[1] || 0));
  const x = (wk) => ((wk - 1) / maxPlan) * 100;
  const ticks = []; for (let w = 1; w <= maxPlan; w += 4) ticks.push(w);
  const grid = ticks.map((w) => `<line class="g-grid" x1="${x(w)}" x2="${x(w)}" y1="0" y2="14"/>`).join('');
  const scale = `<div class="g-scale" aria-hidden="true">${ticks.map((w) => `<span style="left:${x(w)}%">${w}주</span>`).join('')}</div>`;
  return `<div class="scroll"><table class="tt-subj">
    <caption class="sr-only">교과별 계획 주차와 실제 배치 기간</caption>
    <thead><tr><th>교과</th><th>구분</th><th class="num">시간</th><th>실제 기간</th><th class="gantt-h">주차 <span class="small muted">(옅은 띠 = 계획, 진한 띠 = 실제)</span>${scale}</th></tr></thead>
    <tbody>${c.subjects.map((s) => {
      const [ps, pe] = s.plan_weeks; const [as, ae] = s.actual_weeks || [ps, pe];
      return `<tr data-sid="${esc(s.id)}"><td><button type="button" class="cell-btn" data-lg="${esc(s.id)}">${esc(s.name)}</button></td>
        <td><span class="tchip ${tone[s.id]}">${esc(TRACK[s.track] || s.track)}</span></td>
        <td class="num mono">${h(s.placed)}${s.placed < s.hours ? `<small class="t-fail">/${h(s.hours)}</small>` : ''}${s.over ? `<small class="t-warn block">+${h(s.over)} 초과</small>` : ''}</td>
        <td class="small">${s.first ? `${esc(mdw(s.first))} ~ ${esc(mdw(s.last))}<span class="muted block">${s.sessions}칸 · ${as}~${ae}주차${s.shift > 1 ? ` <b class="t-warn">계획보다 +${s.shift}주</b>` : s.shift === 1 ? ' · 계획보다 +1주' : ''}</span>` : '—'}</td>
        <td class="gantt"><svg viewBox="0 0 100 14" preserveAspectRatio="none" role="img" aria-label="${esc(`계획 ${ps}~${pe}주차, 실제 ${as}~${ae}주차`)}">${grid}
          <rect class="g-plan" x="${x(ps)}" y="1.5" width="${Math.max(0.8, x(pe + 1) - x(ps))}" height="11" rx="1"/>
          <rect class="g-act ${tone[s.id]}" x="${x(as)}" y="4" width="${Math.max(0.8, x(ae + 1) - x(as))}" height="6" rx="1"/></svg></td></tr>`;
    }).join('')}</tbody></table></div>`;
}

// ── 동작 ──

function bind(c) {
  const { el } = S;
  $$(el, '[data-view]').forEach((b) => { b.onclick = () => { S.view = b.dataset.view; try { localStorage.setItem(VIEW_KEY, S.view); } catch { /* */ } draw(); }; });
  $$(el, '[data-course]').forEach((b) => { b.onclick = () => { S.course = Number(b.dataset.course); S.focus = null; draw(); }; });
  $$(el, '[data-lg]').forEach((b) => { b.onclick = () => { S.focus = S.focus === b.dataset.lg ? null : b.dataset.lg; applyFocus(); }; });
  applyFocus();
  $(el, '#tt-print').onclick = () => window.print();
  $(el, '#tt-hol').onclick = () => holidayPanel(c);
  const fs = el.querySelector('[data-focus-start]');
  if (fs) fs.onclick = () => $(el, '#tt-start').focus();
  if (S.data.locked) {
    $$(el, '[data-date],[data-day]').forEach((b) => { b.onclick = lockedPanel; });
    return;
  }
  $(el, '#tt-start').onchange = (e) => { if (e.target.value) save({ start_date: e.target.value, start_provisional: false }, '개강일을 바꿨어요'); };
  $(el, '#tt-am').onchange = (e) => save({ am_hours: Number(e.target.value) }, '하루 나눔을 바꿨어요');
  $$(el, '[data-unclose]').forEach((b) => { b.onclick = () => save({ closures: S.data.settings.closures.filter((x) => x.date !== b.dataset.unclose) }, '휴강일을 지웠어요'); });
  $$(el, '[data-opt]').forEach((b) => { b.onchange = () => {
    const rest = S.data.settings.observe_optional.filter((x) => x !== b.dataset.opt);
    save({ observe_optional: b.checked ? [...rest, b.dataset.opt] : rest }, b.checked ? '선택 휴일을 쉬는 날로 넣었어요' : '선택 휴일을 훈련일로 돌렸어요');
  }; });
  const add = el.querySelector('#tt-addclose');
  if (add) add.onclick = () => closurePanel(null);
  const mark = (b) => { $$(el, '.sel').forEach((x) => x.classList.remove('sel')); b.classList.add('sel'); };
  $$(el, '[data-date]').forEach((b) => { b.onclick = () => { mark(b); slotPanel(c, b.dataset.date, b.dataset.slot); }; });
  $$(el, '[data-day]').forEach((b) => { b.onclick = () => { mark(b); dayPanel(c, b.dataset.day); }; });
}

function applyFocus() {
  const body = S.el.querySelector('#tt-body');
  if (!body) return;
  body.classList.toggle('focusing', !!S.focus);
  $$(body, '[data-sid]').forEach((x) => x.classList.toggle('hit', x.dataset.sid === S.focus));
  $$(S.el, '[data-lg]').forEach((b) => { const on = b.dataset.lg === S.focus; b.classList.toggle('on', on); if (b.classList.contains('lg')) b.setAttribute('aria-pressed', String(on)); });
}

/** 설정 일부를 바꿔 저장하고, 수료일이 어떻게 움직였는지 알려 준다(되돌리기 포함) */
async function save(patch, what, { quiet = false } = {}) {
  const { p, no } = S;
  const before = S.data.settings;
  const beforeEnd = S.data.courses[S.course]?.end_date;
  const body = { ...before, ...patch };
  const put = (b) => api(`/api/projects/${p.id}/versions/${no}/timetable?base=${encodeURIComponent(S.data.meta?.updated_at || '')}`, b, 'PUT');
  try {
    S.data = await put(body);
  } catch (e) {
    toast(e.message, 'bad');
    if (/먼저 배치를 바꿨/.test(e.message)) { S.data = await api(`/api/projects/${p.id}/versions/${no}/timetable`); closeDrawer(); draw(); }
    return false;
  }
  closeDrawer();
  draw();
  const afterEnd = S.data.courses[S.course]?.end_date;
  if (!quiet) {
    const moved = beforeEnd && afterEnd && beforeEnd !== afterEnd
      ? ` 수료일 ${mdw(beforeEnd)} → ${mdw(afterEnd)} (${daysBetween(beforeEnd, afterEnd) > 0 ? '+' : ''}${daysBetween(beforeEnd, afterEnd)}일).` : ' 수료일은 그대로예요.';
    toast(`${what}.${moved}`, 'ok', async () => {
      try { S.data = await put(before); draw(); toast('되돌렸어요'); } catch (e) { toast(e.message, 'bad'); }
    });
  }
  return true;
}

const findDay = (c, iso) => c.days.find((d) => d.date === iso);
const pinsAt = (iso) => S.data.settings.pins.filter((x) => x.course === S.course && x.date === iso);
/** 그날 고르는 범위(오전·오후·하루)의 고정을 뺀 목록. 하루 전체 고정에서 반만 바꾸면 나머지 반은 남긴다 */
function withoutPins(iso, scope) {
  const out = [];
  S.data.settings.pins.forEach((x) => {
    if (x.course !== S.course || x.date !== iso) { out.push(x); return; }
    if (scope === 'day' || x.slot === scope) return;
    if (x.slot === 'day') out.push({ ...x, slot: scope === 'am' ? 'pm' : 'am' });
    else out.push(x);
  });
  return out;
}

function slotPanel(c, iso, slot) {
  const d = findDay(c, iso);
  if (!d) return;
  const slots = slot === 'day' ? ['am', 'pm'] : [slot];
  const cur = d.slots.filter((s) => slots.includes(s.slot));
  const hours = cur.reduce((a, s) => a + s.hours, 0);
  const pinned = pinsAt(iso).length > 0;
  const curText = cur.map((s) => `${s.slot === 'am' ? '오전' : '오후'}: ${slotText(s)}${s.segments.length > 1 ? ` (${s.segments.map((g) => `${g.name} ${h(g.hours)}h`).join(', ')})` : ''}`).join('<br>');
  evidencePanel(`<p class="small muted">${esc(mdw(iso))} · ${d.day_no}일차 · ${d.week}주차</p>
    <h3>${slot === 'day' ? '하루 전체' : slot === 'am' ? '오전' : '오후'} ${h(hours)}시간</h3>
    <p class="small">${curText}</p>
    ${pinned ? `<p class="callout info">${icon('pin', 'sm')}<span>운영자가 고정한 칸이에요.</span><button type="button" class="btn link sm" id="sp-unpin">고정 풀기</button></p>` : ''}
    <div class="fld-group"><b class="small">이 칸 범위</b>
      <div class="seg" role="radiogroup" aria-label="범위">
        ${['am', 'pm', 'day'].map((k) => `<label><input type="radio" name="sp-scope" value="${k}" ${k === slot ? 'checked' : ''}> ${{ am: '오전', pm: '오후', day: '하루 전체' }[k]}</label>`).join('')}</div></div>
    <div class="fld-group"><b class="small">교과로 고정</b>
      <select id="sp-subj">${c.subjects.map((s) => `<option value="${esc(s.id)}" ${cur[0]?.segments[0]?.subject_id === s.id ? 'selected' : ''}>${esc(s.name)} (${h(s.hours)}h)</option>`).join('')}</select>
      <button type="button" class="btn sm" id="sp-pin">${icon('pin', 'sm')}이 교과로 고정</button>
      <p class="small muted">고정하면 다른 칸은 남은 시간에 맞춰 자동으로 다시 배치돼요.</p></div>
    <div class="fld-group"><b class="small">교과 외 일정</b>
      <div class="tt-chips">${S.data.event_presets.map((x) => `<button type="button" class="tt-chip pick" data-ev="${esc(x)}">${esc(x)}</button>`).join('')}</div>
      <div class="row"><input type="text" id="sp-ev" maxlength="40" placeholder="직접 입력 (예: 기업탐방 2차)"><button type="button" class="btn sm" id="sp-evgo">넣기</button></div>
      <p class="small muted">교과 외 일정 칸은 교과 시간에 세지 않아요. 그만큼 뒤 일정이 밀려요.</p></div>
    <div class="fld-group"><b class="small">이 날 휴강</b>
      <button type="button" class="btn sm danger" id="sp-close">${icon('circle-slash', 'sm')}${esc(mdw(iso))} 휴강으로</button></div>`, '칸 편집');
  const panel = document.getElementById('panel');
  const scope = () => panel.querySelector('input[name="sp-scope"]:checked')?.value || slot;
  const pinWith = (extra, what) => {
    const sc = scope();
    const pins = withoutPins(iso, sc);
    save({ pins: [...pins, { date: iso, slot: sc, course: S.course, ...extra }] }, what);
  };
  panel.querySelector('#sp-pin').onclick = (e) => busy(e.target, async () => pinWith({ subject_id: panel.querySelector('#sp-subj').value }, `${mdw(iso)} 칸을 고정했어요`));
  $$(panel, '[data-ev]').forEach((b) => { b.onclick = () => pinWith({ event: b.dataset.ev }, `${mdw(iso)}에 '${b.dataset.ev}' 일정을 넣었어요`); });
  const evgo = () => { const v = panel.querySelector('#sp-ev').value.trim(); if (v) pinWith({ event: v }, `${mdw(iso)}에 '${v}' 일정을 넣었어요`); };
  panel.querySelector('#sp-evgo').onclick = evgo;
  panel.querySelector('#sp-ev').onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); evgo(); } };
  panel.querySelector('#sp-close').onclick = () => closurePanel(iso);
  const un = panel.querySelector('#sp-unpin');
  if (un) un.onclick = () => save({ pins: withoutPins(iso, scope()) }, '고정을 풀었어요');
}

function closurePanel(iso) {
  evidencePanel(`<p class="small muted">기관 사정으로 쉬는 날(개원기념일, 시설 점검 등)을 넣으면 그날을 건너뛰고 뒤 일정이 밀려요.</p>
    <label class="fld"><span>날짜</span><input type="date" id="cl-date" value="${esc(iso || '')}"></label>
    <label class="fld"><span>이름</span><input type="text" id="cl-label" maxlength="40" value="기관 휴강"></label>
    <div class="row"><button type="button" class="btn primary sm" id="cl-go">${icon('plus', 'sm')}휴강일 추가</button></div>`, '기관 휴강일');
  const panel = document.getElementById('panel');
  panel.querySelector(iso ? '#cl-label' : '#cl-date').focus();
  panel.querySelector('#cl-go').onclick = (e) => busy(e.target, async () => {
    const date = panel.querySelector('#cl-date').value;
    const label = panel.querySelector('#cl-label').value.trim() || '기관 휴강';
    if (!date) { toast('날짜를 골라 주세요', 'bad'); return; }
    await save({ closures: [...S.data.settings.closures.filter((x) => x.date !== date), { date, label }],
      pins: S.data.settings.pins.filter((x) => !(x.date === date && x.course === S.course)) }, `${mdw(date)} 휴강일을 넣었어요`);
  });
}

function dayPanel(c, iso) {
  const d = findDay(c, iso);
  if (!d) return;
  if (d.status === 'closure') {
    evidencePanel(`<p class="small muted">${esc(mdw(iso))}</p><h3>${esc(d.label)}</h3><p>운영자가 넣은 기관 휴강일이에요.</p>
      <button type="button" class="btn sm" id="dp-open">${icon('undo-2', 'sm')}휴강 취소하고 훈련일로</button>`, '기관 휴강일');
    document.getElementById('dp-open').onclick = () => save({ closures: S.data.settings.closures.filter((x) => x.date !== iso) }, '휴강을 취소했어요');
    return;
  }
  const hol = (c.holidays || []).find((x) => x.date === iso);
  evidencePanel(`<p class="small muted">${esc(mdw(iso))}</p><h3>${esc(d.label)}</h3>
    <p>${d.status === 'optional' ? '기관이 쉬기로 고른 선택 휴일이에요.' : `관공서 공휴일${hol?.kind ? `(${esc(hol.kind)})` : ''}이라 훈련일에서 뺐어요.`}</p>
    ${sourcesHtml()}`, '공휴일');
}

function lockedPanel() {
  evidencePanel('<p>승인된 버전이라 배치를 고칠 수 없어요.</p><p class="small muted">6단계 승인에서 승인을 취소하면 다시 고칠 수 있어요.</p>', '잠긴 편성표');
}

function sourcesHtml() {
  return `<b class="small">근거</b><ul class="plain small">${S.data.sources.map((s) => `<li>${s.url ? `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.title)} ${icon('external-link', 'sm')}</a>` : esc(s.title)}${s.note ? `<span class="muted block">${esc(s.note)}</span>` : ''}</li>`).join('')}</ul>`;
}

function holidayPanel(c) {
  const list = (c.holidays || []).filter((x) => new Date(`${x.date}T00:00`).getDay() % 6 !== 0);
  evidencePanel(`<p class="small muted">훈련 기간 안의 평일 공휴일이에요. 토·일은 원래 훈련하지 않아요. 대체공휴일·선거일·임시공휴일을 포함해요.</p>
    ${list.length ? `<ul class="plain tt-hlist">${list.map((x) => `<li><span class="mono">${esc(mdw(x.date))}</span> ${esc(x.name)} <span class="small muted">${esc(x.kind || '')}</span></li>`).join('')}</ul>` : '<p class="small muted">훈련 기간 안에 평일 공휴일이 없어요.</p>'}
    ${S.data.holiday_years.includes(2028) ? '<p class="small muted">2028년은 월력요항 공고 전 예비 자료예요(확인 필요).</p>' : ''}
    <p class="small muted">임시공휴일이 새로 정해지면 '휴강일 추가'로 넣어 주세요.</p>
    ${sourcesHtml()}`, `공휴일 ${list.length}일`);
}
