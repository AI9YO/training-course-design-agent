import { api } from '../api.js';
import { $, $$, L, badge, busy, esc, evidencePanel } from '../ui.js';
import { refresh } from './project.js';

const CRIT = { difficulty: '난이도', workload: '분량', flow: '흐름', career: '취업 연계', motivation: '동기' };
const ORIGIN = { generated: '생성안', revised: '수정안', feedback_applied: '검증 반영안', manual: '가져온 편성표' };
const LV = { high: ['상', 'lv-high'], mid: ['중', 'lv-mid'], low: ['하', 'lv-low'] };

export function versionTabs(p, current, step) {
  return `<div class="tabs" role="tablist" aria-label="버전">${p.versions.map((v) => `<a class="tab ${v.no === current ? 'on' : ''}"
    href="#/p/${p.id}/${step}/v${v.no}">v${v.no} · ${ORIGIN[v.origin] || v.origin}${v.depth === 'detailed' ? ' · 상세' : ''}${v.approved ? ' ✓' : ''}
    ${v.passed === null ? '' : v.passed ? ' <span class="dot ok" aria-label="통과"></span>' : ' <span class="dot bad" aria-label="미통과"></span>'}</a>`).join('')}</div>`;
}

export function pickVersion(p, r) {
  return r.version || (p.versions.length ? p.versions[p.versions.length - 1].no : null);
}

export async function renderResults(el, p, r) {
  if (!p.versions.length) {
    const est = await api(`/api/projects/${p.id}/estimate`);
    el.innerHTML = `<section class="card"><h2>④ 생성·검증</h2>
      <p class="muted small">AI가 편성표를 만들고, 코드가 규정·편성을 검사해요. 객관적인 위반은 최대 2번 자동으로 다시 고쳐요.
        그다음 평가 명단 전원이 읽고 평가하고, 심사위원 관점 검토와 수정 지시까지 정리해요.</p>
      <p class="small" style="margin-top:10px">예상 AI 호출 ${est.total_calls}회 (생성 1 · 페르소나 ${est.calls.persona} · 심사 1 · 지시 1, 자동 재시도 시 추가) ·
        환산 약 $${est.cost_usd} · ${esc(est.basis)}</p>
      <div class="row" style="margin-top:12px"><button class="btn primary" id="run" ${p.job ? 'disabled' : ''}>편성표 생성·검증 시작</button>
        ${importBtn(p)}</div></section>`;
    $(el, '#run').onclick = (e) => busy(e.target, async () => { await api(`/api/projects/${p.id}/generate`, {}); refresh(); });
    bindImport(el, p);
    return;
  }
  const no = pickVersion(p, r);
  const v = await api(`/api/projects/${p.id}/versions/${no}`);
  const personas = v.persona_results;
  const subjects = v.curriculum.courses.flatMap((c) => c.subjects);
  const vd = v.verdict;
  el.innerHTML = `
    <section class="card">
      <div class="row" style="justify-content:space-between"><h2>④ 생성·검증</h2>
        <span class="row"><button class="btn sm" id="regen" ${p.job || p.status === 'approved' ? 'disabled' : ''}>처음부터 새로 생성</button>${importBtn(p)}</span></div>
      ${versionTabs(p, no, 'generate')}
      <p class="small muted" style="margin-top:8px">${esc(v.curriculum.title)} · v${v.no}${v.parent ? ` (v${v.parent}에서)` : ''} ${v.change_summary ? `· ${esc(v.change_summary)}` : ''}
        ${v.diff ? ` · 바뀐 교과 ${v.diff.changed.length} · 추가 ${v.diff.added.length} · 삭제 ${v.diff.removed.length}` : ''}${(v.locks || []).length ? ` · 잠금 ${v.locks.length}` : ''}
        ${v.status !== 'validated' ? ` · ${badge('warn', v.status === 'validating' ? '검증 중이거나 중단됨' : v.status)}` : ''}</p>
    </section>
    ${vd ? verdictHtml(vd) : ''}
    ${v.detail ? detailHtml(v, p) : (v.status === 'validated' ? `<section class="card"><div class="row">
      <button class="btn" id="detail" ${p.job ? 'disabled' : ''}>상세화 (4단계 상세 설계)</button>
      <span class="small muted">편성은 그대로 두고 목표·지식 요소(KC)·교과별 단원·자료 목록을 붙여요. 교과 수만큼 AI 호출이 들어요.</span></div></section>` : '')}
    <section class="card">
      <h2>문제 지도</h2>
      <p class="muted small">교과 × 페르소나 예상 이해도. 누군가 '하'이거나 막힘으로 꼽은 교과는 노란 줄로 표시해요. 행을 누르면 교과 상세가 나와요.</p>
      <div class="scroll"><table class="heat"><thead><tr><th>주차</th><th>교과</th><th>이론</th><th>실습</th><th>프로젝트</th><th>원격</th>
        ${personas.map((x) => `<th title="${esc(x.name)}">${esc(x.name.slice(0, 6))}</th>`).join('')}</tr></thead><tbody>
      ${subjects.map((s) => {
        const lv = personas.map((x) => x.levels[s.name]);
        const stuck = personas.some((x) => x.blockers.some((b) => b.startsWith(s.name)));
        const yellow = lv.includes('low') || stuck;
        return `<tr class="pick ${yellow ? 'yellow' : ''}" data-sid="${s.id}"><td class="mono small">${s.week_start}${s.week_end !== s.week_start ? `–${s.week_end}` : ''}</td>
          <td>${esc(s.name)}${stuck ? ' <span class="small warn-text">막힘</span>' : ''}</td>
          <td class="mono">${s.hours.theory}</td><td class="mono">${s.hours.practice}</td><td class="mono">${s.hours.project}</td>
          <td class="mono">${s.hours.remote_live + s.hours.remote_async || ''}</td>
          ${lv.map((l) => (l ? `<td class="lv ${LV[l][1]}">${LV[l][0]}</td>` : '<td class="muted small">—</td>')).join('')}</tr>`;
      }).join('')}
      </tbody></table></div>
    </section>
    ${personas.length ? `<section class="card"><h2>페르소나 평가 <span class="b">AI 판단</span></h2>
      <div class="pgrid">${personas.map(personaCard).join('')}</div></section>` : ''}
    ${v.intent_check ? intentHtml(v.intent_check, v.findings) : ''}
    ${v.review ? reviewHtml(v.review) : ''}
    ${checksHtml(v)}
    ${regulationHtml(v, p)}
    ${v.auto_fixes.length ? `<section class="card"><h2>자동 재시도 기록 <span class="b calc">계산</span></h2>
      <ul>${v.auto_fixes.map((a) => `<li><b>${a.round}회차 위반 ${a.violations.length}건</b><div class="small">${a.violations.map(esc).join('<br>')}</div>
        ${a.remaining.length || a.resolved.length ? `<div class="small muted">해결 ${a.resolved.length} · 남음 ${a.remaining.length}</div>` : ''}</li>`).join('')}</ul></section>` : ''}
    <section class="card"><div class="row">
      <a class="btn primary" href="#/p/${p.id}/revise/v${no}">⑤ 수정 지시 보기</a>
      <a class="btn" href="#/p/${p.id}/approve/v${no}">⑥ 승인으로</a>
      <a class="btn link" href="/api/projects/${p.id}/versions/${no}/export.xlsx">엑셀로 받기</a></div></section>`;

  $$(el, 'tr[data-sid]').forEach((tr) => { tr.onclick = () => showSubject(subjects.find((s) => s.id === tr.dataset.sid), personas, v.findings); });
  $(el, '#regen').onclick = (e) => busy(e.target, async () => { await api(`/api/projects/${p.id}/generate`, {}); refresh(); });
  bindImport(el, p);
  const d = el.querySelector('#detail');
  if (d) d.onclick = () => busy(d, async () => { await api(`/api/projects/${p.id}/versions/${no}/detail`, {}); refresh(); });
  el.querySelectorAll('[data-resolve]').forEach((b) => { b.onclick = () => busy(b, async () => {
    await api(`/api/projects/${p.id}/versions/${no}/detail/resolve`, { choice: b.dataset.resolve });
    refresh();
  }); });
}

function verdictHtml(vd) {
  const axis = (a) => `<div class="axis ${a.passed ? 'ok' : 'bad'}"><b>${esc(a.name)} 축 ${a.passed ? '통과' : '미통과'}</b>
    <ul class="plain small">${a.reasons.map((x) => `<li>${esc(x)}</li>`).join('')}</ul></div>`;
  return `<section class="card verdict ${vd.passed ? 'ok' : 'bad'}" aria-live="polite">
    <div class="row" style="justify-content:space-between"><h2>설계 판정: ${vd.passed ? '통과' : '미통과'}</h2>
      <span class="small">학습자 평균 <b class="mono">${vd.avg.toFixed(2)}</b> / 기준 ${vd.threshold}</span></div>
    <div class="axes">${axis(vd.rules)}${axis(vd.learners)}</div>
    ${vd.warnings.length ? `<div class="warns"><b class="small">경고 (합격에는 영향 없음)</b><ul class="small">${vd.warnings.map((w) => `<li>${esc(w)}</li>`).join('')}</ul></div>` : ''}
    ${vd.review_score ? `<p class="small" style="margin-top:8px">심사 예상 점수 ${esc(vd.review_score)}</p>` : ''}
  </section>`;
}

function personaCard(x) {
  return `<div class="pc"><div class="row" style="justify-content:space-between"><b>${esc(x.name)}</b>
      ${badge(x.completion === 'ok' ? 'pass' : x.completion === 'risk' ? 'warn' : 'fail', `수료 ${L(x.completion)}`)}</div>
    <div class="mono" style="font-size:22px">${x.avg.toFixed(2)}<span class="small muted"> / 5 · ${x.runs}회${x.spread ? ` · 차이 ${x.spread}` : ''}</span></div>
    <div class="bars">${Object.entries(CRIT).map(([k, t]) => `<div class="bar" title="${esc(x.score_reasons[k] || '')}"><span>${t}</span>
      <i style="--w:${(x.scores[k] / 5) * 100}%" class="${x.scores[k] <= 2 ? 'low' : ''}"></i><b class="mono">${x.scores[k]}</b></div>`).join('')}</div>
    ${x.blockers.length ? `<div class="small"><b>막히는 지점</b><br>${x.blockers.map(esc).join('<br>')}</div>` : ''}
    ${x.portfolio_level ? `<div class="small muted" style="margin-top:6px">포트폴리오: ${esc(x.portfolio_level)}</div>` : ''}</div>`;
}

function reviewHtml(rv) {
  return `<section class="card"><h2>심사위원 관점 검토 <span class="b">AI 판단 · 참고용</span></h2>
    <p class="small">${esc(rv.summary)}</p>
    ${rv.items.length ? `<div class="scroll" style="margin-top:8px"><table><thead><tr><th>항목</th><th>배점</th><th>예상</th><th>이유</th></tr></thead><tbody>
      ${rv.items.map((i) => `<tr><td class="mono small">${esc(i.item)}</td><td class="mono">${i.points}</td><td class="mono">${i.expected}</td><td class="small">${esc(i.reason)}</td></tr>`).join('')}
      <tr><td><b>합계</b></td><td class="mono">${rv.max_total}</td><td class="mono"><b>${rv.expected_total}</b></td><td class="small muted">실제 심사와의 상관은 검증되지 않았어요</td></tr>
    </tbody></table></div>` : '<p class="small muted">공고에 심사채점표가 없어 항목별 점수는 내지 않았어요.</p>'}</section>`;
}

function checksHtml(v) {
  const rows = [];
  for (const c of v.checks?.courses || []) {
    for (const x of c.results) if (x.status !== 'pass') rows.push([x.rule_id, x.item, x.criterion, x.actual, x.status, L(x.origin)]);
    for (const i of c.integrity_issues) rows.push(['-', `숫자 불일치: ${i}`, '', '', 'fail', '편성표']);
  }
  for (const x of v.schedule_checks) rows.push([x.rule_id, x.item, x.criterion, x.actual, x.status, '편성 검사']);
  const total = (v.checks?.courses || []).reduce((n, c) => n + c.results.length, 0);
  return `<section class="card"><h2>규정·편성 검사 <span class="b calc">계산</span></h2>
    <p class="small muted">공고·프리셋 규정 ${total}건 중 통과하지 못한 것과 편성 검사 결과예요.</p>
    <div class="scroll"><table><thead><tr><th>ID</th><th>항목</th><th>기준</th><th>실제</th><th>결과</th><th>출처</th></tr></thead><tbody>
    ${rows.map((x) => `<tr><td class="mono small">${esc(x[0])}</td><td>${esc(x[1])}</td><td class="mono small">${esc(x[2])}</td>
      <td class="mono small">${esc(x[3])}</td><td>${badge(x[4])}</td><td class="small">${esc(x[5])}</td></tr>`).join('')}
    </tbody></table></div></section>`;
}

function showSubject(s, personas, findings) {
  const related = findings.filter((f) => f.problem.includes(s.name) || f.target?.subject_id === s.name);
  evidencePanel(`<h3>${esc(s.name)}</h3>
    <p class="small muted">${s.week_start}~${s.week_end}주차 · 이론 ${s.hours.theory} · 실습 ${s.hours.practice} · 프로젝트 ${s.hours.project} · ${esc(s.instructor_type)}</p>
    ${s.objectives.length ? `<b class="small">학습목표</b><ul class="small">${s.objectives.map((o) => `<li>${esc(o)}</li>`).join('')}</ul>` : ''}
    ${s.assessment ? `<p class="small"><b>평가</b> ${esc(s.assessment)}</p>` : ''}
    ${s.prerequisites.length ? `<p class="small"><b>선수</b> ${s.prerequisites.map(esc).join(', ')}</p>` : ''}
    ${s.rationale ? `<p class="small"><b>설계 근거</b> ${esc(s.rationale)} <span class="muted">(검증에는 숨김)</span></p>` : ''}
    <b class="small">페르소나 이해도</b><ul class="small plain">${personas.map((x) => `<li>${esc(x.name)}: ${x.levels[s.name] ? LV[x.levels[s.name]][0] : '—'}</li>`).join('')}</ul>
    ${related.length ? `<b class="small">관련 지적</b><ul class="small">${related.map((f) => `<li>${esc(f.problem)}<div class="muted">${esc(f.suggestion)}</div></li>`).join('')}</ul>` : ''}`);
}

function intentHtml(ic, findings) {
  const label = { full: ['pass', '반영'], partial: ['warn', '부분 반영'], none: ['fail', '미반영'] }[ic.reflection];
  const byId = Object.fromEntries(findings.map((f) => [f.id, f]));
  return `<section class="card"><h2>의도 대조 ${badge(label[0], label[1])} <span class="b">AI 판단</span></h2>
    <p class="muted small">페르소나·심사는 설계 의도를 모른 채 평가했어요. 그 뒤에 의도와 결과를 나란히 비교한 결과이고, 판정은 바꾸지 않아요.</p>
    <ul class="small">${ic.evidence.map((e) => `<li>${esc(e)}</li>`).join('')}</ul>
    ${ic.burdens.length ? `<b class="small">의도 때문에 생긴 부담 (⑤에서 의도를 지킬지 정하세요)</b>
      <ul class="small">${ic.burdens.map((b) => `<li>${esc(byId[b.finding_id]?.problem || b.finding_id)}<div class="muted">${esc(b.reason)}</div></li>`).join('')}</ul>` : ''}
  </section>`;
}

function importBtn(p) {
  return `<label class="btn sm" title="이 앱이 내보낸 엑셀·CSV 형식"${p.job ? ' aria-disabled="true"' : ''}>기존 편성표 가져오기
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
  return `<section class="card"><div class="row" style="justify-content:space-between"><h2>상세 설계 <span class="b">AI 작성</span></h2>
      ${g.ok ? badge('pass', '코드 관문 통과') : g.deviation ? badge('fail', '편성 이탈') : badge('warn', '관문 확인 필요')}</div>
    ${g.deviation ? `<div class="warns"><b class="small">편성 이탈 — 단원 시간 합이 편성표와 달라요</b>
      <ul class="small">${g.hour_mismatch.map((m) => `<li>${esc(m.subject)}: 편성 ${m.schedule}시간 · 단원 ${m.units}시간</li>`).join('')}
        ${g.notes.map((n) => `<li>${esc(n)}</li>`).join('')}</ul>
      <div class="row" style="margin-top:6px"><button class="btn sm" data-resolve="fit_detail" ${p.job ? 'disabled' : ''}>상세를 편성에 맞추기 (코드 조정)</button>
        <button class="btn sm" data-resolve="update_schedule" ${p.job ? 'disabled' : ''}>편성표에 반영해 새 버전 검증</button></div></div>` : ''}
    ${g.uncovered_kcs.length ? `<p class="small warn-text">단원에서 다루지 않은 KC: ${g.uncovered_kcs.map(esc).join(', ')}</p>` : ''}
    ${g.goals_without_kc.length ? `<p class="small warn-text">KC가 없는 목표: ${g.goals_without_kc.join(', ')}번</p>` : ''}
    <h3 style="font-size:15px;margin-top:10px">훈련 목표</h3><ol class="small">${d.goals.map((x) => `<li>${esc(x)}</li>`).join('')}</ol>
    <details><summary>지식 요소(KC) ${d.kcs.length}개</summary><ul class="small">${d.kcs.map((k) => `<li><span class="mono">${esc(k.id)}</span> ${esc(k.name)} <span class="muted">목표 ${k.goal_ids.join(', ')}</span></li>`).join('')}</ul></details>
    ${subjects.map((s) => {
      const u = d.units[s.name];
      if (!u) return '';
      return `<details><summary>${esc(s.name)} · 단원 ${u.units.length}개 · ${u.units.reduce((n, x) => n + x.hours, 0)}/${s.hours.theory + s.hours.practice + s.hours.project}시간</summary>
        <div class="scroll"><table><thead><tr><th>단원</th><th>시간</th><th>구분</th><th>활동</th><th>KC</th><th>자료</th><th>확인</th></tr></thead><tbody>
        ${u.units.map((x) => `<tr><td>${esc(x.title)}</td><td class="mono">${x.hours}</td><td class="small">${esc(x.kind)}</td>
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
  return `<section class="card"><details><summary><b>근거로 찾은 운영 규정 조문 ${regs.length}개</b>
      <span class="small muted">· 교과 메모에서 인용 ${Object.keys(cites).length}개 ${extra.length ? badge('warn', `확인 안 된 인용 ${extra.length}`) : ''}</span></summary>
    <p class="small muted" style="margin:6px 0">생성 전에 기본 규정집(고용노동부 고시)과 ① 서류의 '규정·지침'에서 키워드로 찾아 생성기에 넘긴 조문이에요(c4b). 숫자 판정은 위 규정 검사가 해요.</p>
    <div class="scroll"><table><thead><tr><th>조문</th><th>출처</th><th>인용한 교과</th></tr></thead><tbody>
    ${regs.map((a) => `<tr><td><b>${esc(a.article)}</b><div class="small muted">${esc(a.excerpt.slice(0, 160))}…</div></td>
      <td class="small">${esc(a.source)}</td>
      <td class="small">${(cites[key(a.article)] || []).map((c) => `<div><b>${esc(c.s)}</b> ${esc(c.claim)}</div>`).join('') || '<span class="muted">—</span>'}</td></tr>`).join('')}
    ${extra.map((k) => `<tr><td>${badge('warn', '검색 결과에 없음')} <b>${esc(k)}</b></td><td class="small muted">—</td>
      <td class="small">${cites[k].map((c) => `<div><b>${esc(c.s)}</b> ${esc(c.claim)}</div>`).join('')}</td></tr>`).join('')}
    </tbody></table></div></details></section>`;
}
