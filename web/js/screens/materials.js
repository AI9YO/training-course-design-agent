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
    <section class="card">
      <h2>학습 시뮬레이션 ${badge('warn', '준비 중 · Phase 3')}</h2>
      <ul class="small"><li>학생 에이전트가 실제로 학습해 막히는 곳을 측정 (c6b·c6c)</li>
        <li>페르소나 예측 vs 실측 대조표와 적중률 — 3.1 기준 재보정 근거 (D)</li><li>학습자용 플레이어 (c9c)</li></ul>
    </section>`;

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
