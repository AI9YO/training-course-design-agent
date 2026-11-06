import { api } from '../api.js';
import { $, $$, badge, busy, esc } from '../ui.js';
import { refresh } from './project.js';
import { pickVersion, versionTabs } from './results.js';

function md(text) {
  return esc(text).split('\n').map((l) => {
    const t = l.replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>').replace(/`([^`]+)`/g, '<code>$1</code>');
    if (/^\s*[-*]\s+/.test(l)) return `<li>${t.replace(/^\s*[-*]\s+/, '')}</li>`;
    return t.trim() ? `<p>${t}</p>` : '';
  }).join('').replace(/(<li>.*?<\/li>)+/g, (m) => `<ul>${m}</ul>`);
}

export async function renderMaterials(el, p, r) {
  const no = pickVersion(p, { version: r.version || p.data.approved_version });
  const v = await api(`/api/projects/${p.id}/versions/${no}`);
  const subjects = v.curriculum.courses.flatMap((c) => c.subjects);
  const mats = p.data.materials || {};
  const selSid = sessionStorage.getItem(`uca.mat.${p.id}`) || '';
  const cur = mats[`${no}:${selSid}`];
  el.innerHTML = `
    <section class="card">
      <h2>⑦ 학습 자료·체험</h2>
      ${versionTabs(p, no, 'experience')}
      <p class="muted small" style="margin-top:8px">교과를 골라 학습 자료와 확인 퀴즈(5문항)를 만들어요.
        '퀴즈 교차 검사'를 켜면 다른 AI 호출이 정답을 모른 채 풀어 보고, 코드가 정답과 대조해 애매한 문항을 찾아요(호출 1회 추가).</p>
      <div class="scroll" style="margin-top:10px"><table><thead><tr><th>주차</th><th>교과</th><th>자료</th><th></th></tr></thead><tbody>
      ${subjects.map((s) => {
        const m = mats[`${no}:${s.id}`];
        const bad = m?.check ? m.check.filter((x) => !x.ok).length : null;
        return `<tr class="${s.id === selSid ? 'sel' : ''}"><td class="mono small">${s.week_start}–${s.week_end}</td><td>${esc(s.name)}</td>
          <td>${m ? badge('pass', '있음') + (bad === null ? '' : ' ' + badge(bad ? 'warn' : 'pass', bad ? `퀴즈 불일치 ${bad}` : '교차 검사 통과')) : ''}</td>
          <td>${m ? `<button class="btn sm" data-view="${s.id}">보기</button>` : ''}
            <button class="btn sm ${m ? 'link' : ''}" data-make="${s.id}" ${p.job ? 'disabled' : ''}>${m ? '다시 만들기' : '만들기'}</button></td></tr>`;
      }).join('')}
      </tbody></table></div>
      <label class="row small" style="margin-top:10px"><input type="checkbox" id="cross"> 퀴즈 교차 검사도 함께 (c9b, 기본 꺼짐)</label>
    </section>
    ${cur ? materialHtml(cur) : ''}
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
  return `<section class="card draft"><h2>${esc(m.subject)} <span class="b">AI 작성</span></h2>
    <p class="small">${esc(mat.summary)}</p>
    ${mat.sections.map((s) => `<h3>${esc(s.title)}</h3>${md(s.body)}`).join('')}
    <h3>실습 과제</h3><p class="small"><b>목표</b> ${esc(mat.practice.goal)}</p>
    <ol class="small">${mat.practice.steps.map((x) => `<li>${esc(x)}</li>`).join('')}</ol>
    <p class="small"><b>완료 기준</b> ${esc(mat.practice.done_when)}</p>
    <h3>확인 퀴즈</h3>
    <ol>${mat.quiz.map((q, i) => {
      const c = check[i + 1];
      return `<li style="margin-bottom:10px">${esc(q.question)} ${c ? badge(c.ok ? 'pass' : 'warn', c.ok ? '교차 검사 일치' : c.ambiguous ? '애매함' : '정답 불일치') : ''}
        <ol type="A" class="small">${q.options.map((o, j) => `<li ${j === q.answer_index ? 'class="answer"' : ''}>${esc(o)}${j === q.answer_index ? ' ✓' : ''}</li>`).join('')}</ol>
        <div class="small muted">${esc(q.explanation)}${c && !c.ok ? ` · 교차 검사: ${c.got === null ? '응답 없음' : String.fromCharCode(65 + c.got)} 선택. ${esc(c.note)}` : ''}</div></li>`;
    }).join('')}</ol></section>`;
}

const GATE = { 통과: 'pass', 미달: 'fail', 보류: 'warn' };
const LVK = { high: '상', mid: '중', low: '하' };

function simHtml(p, no) {
  const sim = (p.data.simulations || {})[String(no)];
  const roster = (p.data.roster || []).filter((x) => x.status === 'active').length;
  const controls = `<div class="row" style="margin-top:10px">
      <label class="small">앞에서부터 교과 <select id="sim-n">${[1, 2, 3, 4].map((n) => `<option ${n === 2 ? 'selected' : ''}>${n}</option>`).join('')}</select>개</label>
      <label class="small"><input type="checkbox" id="sim-cross"> 퀴즈 교차 검사 포함</label>
      <button class="btn primary" id="sim-run" ${p.job ? 'disabled' : ''}>${sim ? '다시 시뮬레이션' : '학습 시뮬레이션 시작'}</button>
      <span class="small muted">학생 ${roster}명 × 교과 수만큼 호출(+자료가 없으면 자료 생성)</span></div>`;
  if (!sim) {
    return `<section class="card"><h2>학습 시뮬레이션 <span class="small muted">c6b · c7b</span></h2>
      <p class="small muted">명단의 페르소나가 학생 에이전트로 교과 학습 자료를 실제로 공부하고 퀴즈를 풀어요. 채점·판정은 코드가 해요.
        페르소나 평가(읽고 예측)와 비교해 '예측 못한 막힘'을 찾아요.</p>${controls}</section>`;
  }
  const m = sim.matrix;
  const c = sim.compare;
  return `<section class="card verdict ${m.learning === '통과' && m.design === '통과' ? 'ok' : m.learning === '미달' ? 'bad' : ''}">
      <h2>판정 매트릭스 <span class="small muted">[E]</span></h2>
      <p>설계 판정 <b>${esc(m.design)}</b> × 학습 판정 <b>${esc(m.learning)}</b> → ${esc(m.action)}</p>
      <p class="small muted">교과 ${sim.subjects.map(esc).join(', ')} · 학생 ${sim.personas.length}명 · ${esc(sim.at.replace('T', ' '))}</p>${controls}
    </section>
    <section class="card"><h2>학습 판정 G1~G8 <span class="b calc">계산</span></h2>
      <div class="scroll"><table><thead><tr><th></th><th>항목</th><th>결과</th><th>내용</th></tr></thead><tbody>
      ${sim.verdict.gates.map((g) => `<tr><td class="mono small">${g.id}</td><td>${esc(g.name)}</td><td>${badge(GATE[g.status] || 'info', g.status)}</td><td class="small">${esc(g.detail)}</td></tr>`).join('')}
      </tbody></table></div></section>
    <section class="card"><h2>예측 vs 실측 <span class="small muted">[D]</span></h2>
      <p class="small">적중률 <b class="mono">${c.hit_rate === null ? '—' : Math.round(c.hit_rate * 100) + '%'}</b> (${c.hits}/${c.compared}) ·
        예측 못한 막힘 ${c.unexpected_stuck.length}건${c.unexpected_stuck.length ? ': ' + c.unexpected_stuck.map((u) => `${esc(u.persona)}·${esc(u.subject)}`).join(', ') : ''}</p>
      <div class="scroll"><table><thead><tr><th>학생</th><th>교과</th><th>예측</th><th>실측</th><th>퀴즈</th><th>실습</th><th>막힘</th><th>추가 시간</th><th>충실도</th></tr></thead><tbody>
      ${sim.rows.map((r) => `<tr class="${r.predicted && r.observed !== r.predicted ? 'yellow' : ''}"><td>${esc(r.persona)}</td><td class="small">${esc(r.subject)}</td>
        <td>${r.predicted ? LVK[r.predicted] : '—'}</td><td>${LVK[r.observed]}</td><td class="mono">${Math.round(r.quiz_rate * 100)}%</td>
        <td>${r.practice_done ? '완료' : badge('warn', '미완료')}</td>
        <td class="small" title="${esc(r.stuck_detail.map((x) => `${x.where}: ${x.reason}`).join(' / '))}">${r.stuck || ''}</td>
        <td class="mono">${r.extra_hours}h</td><td class="small">${r.fidelity ? badge('warn', '확인 필요') : '정상'}</td></tr>`).join('')}
      </tbody></table></div>
      ${(p.data.calibration_log || []).length > 1 ? `<p class="small muted" style="margin-top:8px">누적 적중률: ${(p.data.calibration_log).map((x) => `v${x.version} ${x.hit_rate === null ? '—' : Math.round(x.hit_rate * 100) + '%'}`).join(' · ')}</p>` : ''}
    </section>
    <section class="card"><h2>학습자 플레이어 <span class="small muted">c9c</span></h2>
      <p class="small">학습자가 자료를 읽고 퀴즈를 직접 풀어 보는 화면이에요. 운영 정보(판정·지적)는 보이지 않아요.</p>
      <a class="btn" href="/player/${p.id}/${no}" target="_blank" rel="noopener">플레이어 열기</a></section>`;
}
