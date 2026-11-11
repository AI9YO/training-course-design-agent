import { api } from '../api.js';
import { renderMarkdown } from '../md.js';
import { $, $$, badge, busy, esc, icon, screenHead, src } from '../ui.js';
import { refresh } from './project.js';
import { pickVersion, versionTabs } from './results.js';

const md = (text) => renderMarkdown(text);

export async function renderMaterials(el, p, r) {
  const no = pickVersion(p, { version: r.version || p.data.approved_version });
  const v = await api(`/api/projects/${p.id}/versions/${no}`);
  versionTabs(p, no, 'experience');
  const subjects = v.curriculum.courses.flatMap((c) => c.subjects);
  const mats = p.data.materials || {};
  const made = subjects.filter((s) => mats[`${no}:${s.id}`]).length;
  let selSid = sessionStorage.getItem(`uca.mat.${p.id}`) || '';
  if (!mats[`${no}:${selSid}`]) selSid = (subjects.find((s) => mats[`${no}:${s.id}`]) || {}).id || selSid;
  const cur = mats[`${no}:${selSid}`];
  const selName = (subjects.find((s) => s.id === selSid) || {}).name;

  el.innerHTML = `
    ${screenHead('7단계 · 학습 자료·체험', '학습 자료와 퀴즈 만들기', '교과를 골라 학습 자료와 확인 퀴즈(5문항)를 만들고, 학생 에이전트가 실제로 공부해 보게 해요.',
      `<a class="btn" href="/player/${p.id}/${no}" target="_blank" rel="noopener">${icon('external-link', 'sm')}학습자 화면 열기</a>`)}
    <div class="matpane">
      <section class="card matlist" aria-label="교과 목록">
        <div class="ml-head"><h2>교과 ${subjects.length}개</h2><span class="small muted">자료 ${made}개</span></div>
        <label class="row small cross"><input type="checkbox" id="cross"> 퀴즈 교차 검사도 함께 <span class="muted">(호출 1회 추가)</span></label>
        <ul class="mlist">${subjects.map((s) => {
          const m = mats[`${no}:${s.id}`];
          const bad = m?.check ? m.check.filter((x) => !x.ok).length : null;
          const on = s.id === selSid && m;
          return `<li class="${on ? 'on' : ''}">
            <button class="ml-item" type="button" ${m ? `data-view="${s.id}"` : 'disabled'} ${on ? 'aria-current="true"' : ''}>
              <span class="wk mono">${s.week_start === s.week_end ? s.week_start : `${s.week_start}–${s.week_end}`}주</span><span class="nm">${esc(s.name)}</span>
              <span class="ml-st">${m ? (bad === null ? badge('pass', '자료 있음') : badge(bad ? 'warn' : 'pass', bad ? `퀴즈 불일치 ${bad}` : '교차 검사 통과')) : '<span class="small muted">아직 없음</span>'}</span></button>
            <button class="btn sm ${m ? 'link' : ''}" type="button" data-make="${s.id}" ${p.job ? 'disabled' : ''}>${m ? '다시' : `${icon('sparkles', 'sm')}만들기`}</button></li>`;
        }).join('')}</ul>
      </section>
      <div class="matview">${cur ? materialHtml(cur) : `<section class="card draft"><div class="empty-state">${icon('book-open', 'lg')}
        <h3>${selName ? `${esc(selName)} 자료가 아직 없어요` : '교과를 골라 자료를 만들어 보세요'}</h3>
        <p>왼쪽 목록에서 '만들기'를 누르면 AI가 학습 자료와 퀴즈를 써요. 만든 자료는 학습자 화면에서도 그대로 보여요.</p></div></section>`}</div>
    </div>
    ${simHtml(p, no)}`;

  const run = el.querySelector('#sim-run');
  if (run) run.onclick = () => busy(run, async () => {
    await api(`/api/projects/${p.id}/versions/${no}/simulate`, { subjects: Number(el.querySelector('#sim-n').value), cross_check: el.querySelector('#sim-cross').checked });
    refresh();
  });
  $$(el, '[data-view]').forEach((b) => { b.onclick = () => { sessionStorage.setItem(`uca.mat.${p.id}`, b.dataset.view); refresh(); }; });
  $$(el, '[data-make]').forEach((b) => { b.onclick = () => busy(b, async () => {
    sessionStorage.setItem(`uca.mat.${p.id}`, b.dataset.make);
    await api(`/api/projects/${p.id}/versions/${no}/materials`, { subject_id: b.dataset.make, cross_check: $(el, '#cross').checked });
    refresh();
  }); });
}

function materialHtml(m) {
  const mat = m.material;
  const check = Object.fromEntries((m.check || []).map((x) => [x.no, x]));
  return `<article class="card draft paper">
    <header class="paper-head"><h2>${esc(m.subject)}</h2>${src('ai', 'AI 작성')}</header>
    <p class="lead">${esc(mat.summary)}</p>
    ${mat.sections.map((s) => `<h3>${esc(s.title)}</h3>${md(s.body)}`).join('')}
    <h3>실습 과제</h3><p><b>목표</b> ${esc(mat.practice.goal)}</p>
    <ol>${mat.practice.steps.map((x) => `<li>${esc(x)}</li>`).join('')}</ol>
    <p><b>완료 기준</b> ${esc(mat.practice.done_when)}</p>
    <h3>확인 퀴즈</h3>
    <ol class="quizlist">${mat.quiz.map((q, i) => {
      const c = check[i + 1];
      return `<li><p class="q">${esc(q.question)} ${c ? badge(c.ok ? 'pass' : 'warn', c.ok ? '교차 검사 일치' : c.ambiguous ? '애매함' : '정답 불일치') : ''}</p>
        <ol type="A" class="opts">${q.options.map((o, j) => `<li ${j === q.answer_index ? 'class="answer"' : ''}>${esc(o)}${j === q.answer_index ? ` ${icon('check', 'sm', '정답')}` : ''}</li>`).join('')}</ol>
        <p class="small muted">${esc(q.explanation)}${c && !c.ok ? ` · 교차 검사: ${c.got === null ? '응답 없음' : String.fromCharCode(65 + c.got)} 선택. ${esc(c.note)}` : ''}</p></li>`;
    }).join('')}</ol></article>`;
}

const GATE = { 통과: 'pass', 미달: 'fail', 보류: 'warn' };
const LVK = { high: '상', mid: '중', low: '하' };

function simHtml(p, no) {
  const sim = (p.data.simulations || {})[String(no)];
  const roster = (p.data.roster || []).filter((x) => x.status === 'active').length;
  const controls = `<div class="row simctl">
      <label class="small" for="sim-n">앞에서부터 교과</label><select id="sim-n">${[1, 2, 3, 4].map((n) => `<option ${n === 2 ? 'selected' : ''}>${n}</option>`).join('')}</select><span class="small">개</span>
      <label class="row small"><input type="checkbox" id="sim-cross"> 퀴즈 교차 검사 포함</label>
      <span class="grow"></span>
      <button class="btn ${sim ? '' : 'primary'}" type="button" id="sim-run" ${p.job ? 'disabled' : ''}>${icon('play', 'sm')}${sim ? '다시 시뮬레이션' : '학습 시뮬레이션 시작'}</button></div>
      <p class="small muted">학생 ${roster}명 × 교과 수만큼 AI 호출(자료가 없으면 자료 생성 호출 추가)</p>`;
  if (!sim) {
    return `<section class="card"><h2>${icon('users')}학습 시뮬레이션</h2>
      <p class="small muted">명단의 페르소나가 학생 에이전트로 학습 자료를 실제로 공부하고 퀴즈를 풀어요. 채점·판정은 코드가 해요.
        페르소나 평가(읽고 예측)와 비교해 '예측 못한 막힘'을 찾아요.</p>${controls}</section>`;
  }
  const m = sim.matrix;
  const c = sim.compare;
  const tone = m.learning === '통과' && m.design === '통과' ? 'ok' : m.learning === '미달' ? 'bad' : '';
  return `<section class="card verdict ${tone}">
      <div class="vhead"><span class="vicon">${icon(tone === 'ok' ? 'circle-check' : tone === 'bad' ? 'circle-x' : 'circle-help', 'lg')}</span>
        <div><h2>설계 ${esc(m.design)} × 학습 ${esc(m.learning)}</h2><p class="small">${esc(m.action)}</p></div></div>
      <p class="small muted simmeta">교과 ${sim.subjects.map(esc).join(', ')} · 학생 ${sim.personas.length}명 · ${esc(sim.at.replace('T', ' '))}</p>${controls}
    </section>
    <div class="kpis">
      <div class="kpi"><span class="k">${icon('calculator', 'sm')}예측 적중률</span><span class="v">${c.hit_rate === null ? '—' : Math.round(c.hit_rate * 100)}<small>%</small></span>
        <span class="small muted">${c.hits}/${c.compared}건</span></div>
      <div class="kpi ${c.unexpected_stuck.length ? 'warn' : ''}"><span class="k">${icon('triangle-alert', 'sm')}예측 못한 막힘</span><span class="v">${c.unexpected_stuck.length}<small>건</small></span>
        <span class="small muted">${c.unexpected_stuck.map((u) => `${esc(u.persona)}·${esc(u.subject)}`).join(', ') || '없음'}</span></div>
      <div class="kpi"><span class="k">${icon('list-checks', 'sm')}학습 판정 통과</span><span class="v">${sim.verdict.gates.filter((g) => g.status === '통과').length}<small>/${sim.verdict.gates.length}</small></span>
        <span class="small muted">G1~G8</span></div>
    </div>
    <details class="sec" open><summary>${icon('list-checks', 'sm')}학습 판정 G1~G8 ${src('calc')}${icon('chevron-down', 'chev')}</summary>
      <div class="sec-body"><div class="scroll"><table><thead><tr><th></th><th>항목</th><th>결과</th><th>내용</th></tr></thead><tbody>
      ${sim.verdict.gates.map((g) => `<tr><td class="mono small">${g.id}</td><td>${esc(g.name)}</td><td>${badge(GATE[g.status] || 'info', g.status)}</td><td class="small">${esc(g.detail)}</td></tr>`).join('')}
      </tbody></table></div></div></details>
    <details class="sec" open><summary>${icon('git-compare', 'sm')}예측 vs 실측 ${src('calc')}${icon('chevron-down', 'chev')}</summary>
      <div class="sec-body"><p class="small muted">노란 줄은 읽고 예측한 이해도와 실제 학습 결과가 다른 칸이에요.</p>
      <div class="scroll"><table><thead><tr><th>학생</th><th>교과</th><th>예측</th><th>실측</th><th class="num">퀴즈</th><th>실습</th><th class="num">막힘</th><th class="num">추가 시간</th><th>충실도</th></tr></thead><tbody>
      ${sim.rows.map((r) => `<tr class="${r.predicted && r.observed !== r.predicted ? 'yellow' : ''}"><td>${esc(r.persona)}</td><td class="small">${esc(r.subject)}</td>
        <td>${r.predicted ? LVK[r.predicted] : '—'}</td><td><b>${LVK[r.observed]}</b></td><td class="num mono">${Math.round(r.quiz_rate * 100)}%</td>
        <td>${r.practice_done ? badge('pass', '완료') : badge('warn', '미완료')}</td>
        <td class="num small" title="${esc(r.stuck_detail.map((x) => `${x.where}: ${x.reason}`).join(' / '))}">${r.stuck || ''}</td>
        <td class="num mono">${r.extra_hours}h</td><td class="small">${r.fidelity ? badge('warn', '확인 필요') : '정상'}</td></tr>`).join('')}
      </tbody></table></div>
      ${(p.data.calibration_log || []).length > 1 ? `<p class="small muted">누적 적중률: ${(p.data.calibration_log).map((x) => `v${x.version} ${x.hit_rate === null ? '—' : Math.round(x.hit_rate * 100) + '%'}`).join(' · ')}</p>` : ''}
      </div></details>`;
}
