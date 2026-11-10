import { markSvg } from './brand.js';
import { renderMarkdown } from './md.js';
import { setupThemeButton } from './theme.js';
// 짜임 학습(c9c 학습자 플레이어): 교과 자료 읽기 → 퀴즈 풀기 → 즉시 채점·해설. 운영 정보(판정·지적)는 받지 않는다.
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const icon = (name, cls = '', label = '') => `<svg class="ic ${cls}" ${label ? `role="img" aria-label="${esc(label)}"` : 'aria-hidden="true"'}><use href="/static/icons.svg#i-${name}"/></svg>`;
const app = document.getElementById('app');
const [, , pid, no] = location.pathname.split('/');

const md = (text) => renderMarkdown(text);
const wk = (w) => String(w ?? '').replace(/^(\d+)[–-]\1$/, '$1');   // '1–1' → '1'

function storeKey(subject) { return `uca.player.${pid}.${no}.${subject}`; }
function load(subject) { try { return JSON.parse(localStorage.getItem(storeKey(subject)) || '{}'); } catch { return {}; } }
function save(subject, v) { try { localStorage.setItem(storeKey(subject), JSON.stringify(v)); } catch { /* 저장 불가 */ } }

function setProgress(done, total, right) {
  const box = document.getElementById('pl-progress');
  box.hidden = false;
  document.getElementById('pl-prog-text').textContent = `퀴즈 ${done}/${total}문항 · 정답 ${right}`;
  document.getElementById('pl-prog-bar').style.width = `${total ? (done / total) * 100 : 0}%`;
}

async function main() {
  setupThemeButton(document.getElementById('theme'));
  document.getElementById('pl-brand').innerHTML = `${markSvg({ size: 26, title: '짜임' })}<span>짜임 학습</span>`;
  const res = await fetch(`/api/player/${encodeURIComponent(pid)}/${encodeURIComponent(no)}`);
  if (!res.ok) {
    app.innerHTML = `<section class="card"><div class="empty-state">${icon('book-open', 'lg')}<h3>학습 자료가 아직 없어요</h3>
      <p>운영자가 교과 학습 자료를 만든 뒤 열 수 있어요.</p></div></section>`;
    return;
  }
  const data = await res.json();
  document.getElementById('pl-course').textContent = data.title;
  document.title = `${data.title} · 짜임 학습`;
  let idx = 0;
  const draw = (focusTop) => {
    const s = data.subjects[idx];
    const ans = load(s.name);
    const quiz = s.material.quiz;
    const done = quiz.filter((_, i) => ans[i] !== undefined).length;
    const right = quiz.filter((q, i) => ans[i] === q.answer_index).length;
    setProgress(done, quiz.length, right);
    app.innerHTML = `
      <nav class="pl-tabs" aria-label="교과">${data.subjects.map((x, i) => `<button type="button" class="pl-tab ${i === idx ? 'on' : ''}" data-i="${i}"
        ${i === idx ? 'aria-current="true"' : ''}><span class="mono small">${esc(wk(x.weeks))}주</span>${esc(x.name)}</button>`).join('')}</nav>
      <article class="card draft paper pl-read">
        <header class="paper-head"><div><span class="eyebrow">${esc(wk(s.weeks))}주차</span><h1>${esc(s.name)}</h1></div></header>
        <p class="lead">${esc(s.material.summary)}</p>
        ${s.material.sections.map((x) => `<h2>${esc(x.title)}</h2>${md(x.body)}`).join('')}
        <section class="pl-practice"><h2>${icon('pencil-line')}실습</h2><p><b>목표</b> ${esc(s.material.practice.goal)}</p>
          <ol>${s.material.practice.steps.map((x) => `<li>${esc(x)}</li>`).join('')}</ol>
          <p><b>완료 기준</b> ${esc(s.material.practice.done_when)}</p></section>
      </article>
      <section class="card pl-quiz" aria-labelledby="quiz-h">
        <div class="row qhead"><h2 id="quiz-h">${icon('list-checks')}확인 퀴즈</h2><span class="grow"></span>
          <span class="small muted">${done}/${quiz.length}문항 · 정답 ${right}</span></div>
        ${quiz.map((q, i) => {
          const a = ans[i];
          const answered = a !== undefined;
          const correct = a === q.answer_index;
          return `<fieldset class="q ${answered ? (correct ? 'is-right' : 'is-wrong') : ''}"><legend><span class="qn">${i + 1}</span>${esc(q.question)}</legend>
            <ol class="opts">${q.options.map((o, j) => {
              const cls = !answered ? '' : j === q.answer_index ? 'right' : j === a ? 'wrong' : '';
              const mark = !answered ? '' : j === q.answer_index ? icon('circle-check', 'sm', '정답') : j === a ? icon('circle-x', 'sm', '고른 답') : '';
              return `<li><button type="button" class="opt ${cls}" data-q="${i}" data-o="${j}" ${answered ? 'disabled' : ''}>
                <span class="ok-key">${String.fromCharCode(65 + j)}</span><span class="ot">${esc(o)}</span>${mark}</button></li>`;
            }).join('')}</ol>
            ${answered ? `<p class="fb ${correct ? 'right' : 'wrong'}" role="status">${icon(correct ? 'circle-check' : 'info', 'sm')}
              <span><b>${correct ? '정답이에요.' : '다시 확인해 보세요.'}</b> ${esc(q.explanation)}</span></p>` : ''}</fieldset>`;
        }).join('')}
        <div class="row"><button class="btn" type="button" id="reset">${icon('refresh-cw', 'sm')}이 교과 다시 풀기</button><span class="grow"></span>
          ${idx < data.subjects.length - 1 ? `<button class="btn primary" type="button" id="next">다음 교과${icon('arrow-right', 'sm')}</button>` : ''}</div>
      </section>`;
    app.querySelectorAll('[data-i]').forEach((b) => { b.onclick = () => { idx = Number(b.dataset.i); draw(true); }; });
    app.querySelectorAll('[data-q]').forEach((b) => { b.onclick = () => {
      const a = load(s.name); a[b.dataset.q] = Number(b.dataset.o); save(s.name, a); draw(false);
      const fb = app.querySelectorAll('fieldset.q')[Number(b.dataset.q)];
      if (fb) fb.scrollIntoView({ block: 'nearest' });
    }; });
    app.querySelector('#reset').onclick = () => { save(s.name, {}); draw(false); };
    const nx = app.querySelector('#next');
    if (nx) nx.onclick = () => { idx += 1; draw(true); };
    if (focusTop) { window.scrollTo({ top: 0 }); app.focus({ preventScroll: true }); }
  };
  draw(false);
}
main();
