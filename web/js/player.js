// c9c 학습자 플레이어: 교과 자료 읽기 → 퀴즈 풀기 → 즉시 채점·해설. 운영 정보는 받지 않는다.
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const app = document.getElementById('app');
const [, , pid, no] = location.pathname.split('/');

function md(text) {
  return esc(text).split('\n').map((l) => {
    const t = l.replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>').replace(/`([^`]+)`/g, '<code>$1</code>');
    if (/^\s*[-*]\s+/.test(l)) return `<li>${t.replace(/^\s*[-*]\s+/, '')}</li>`;
    return t.trim() ? `<p>${t}</p>` : '';
  }).join('').replace(/(<li>.*?<\/li>)+/g, (m) => `<ul>${m}</ul>`);
}

function storeKey(subject) { return `uca.player.${pid}.${no}.${subject}`; }
function load(subject) { try { return JSON.parse(localStorage.getItem(storeKey(subject)) || '{}'); } catch { return {}; } }
function save(subject, v) { try { localStorage.setItem(storeKey(subject), JSON.stringify(v)); } catch { /* 저장 불가 */ } }

async function main() {
  const res = await fetch(`/api/player/${encodeURIComponent(pid)}/${encodeURIComponent(no)}`);
  if (!res.ok) { app.innerHTML = '<section class="card"><h2>학습 자료가 없어요</h2><p class="muted">운영자가 교과 학습 자료를 만든 뒤 열 수 있어요.</p></section>'; return; }
  const data = await res.json();
  let idx = 0;
  const draw = () => {
    const s = data.subjects[idx];
    const ans = load(s.name);
    const done = s.material.quiz.filter((_, i) => ans[i] !== undefined).length;
    const right = s.material.quiz.filter((q, i) => ans[i] === q.answer_index).length;
    app.innerHTML = `
      <header><h1 style="font-size:22px">${esc(data.title)}</h1><p class="small muted">교과 ${data.subjects.length}개 · 진도는 이 브라우저에 저장돼요</p></header>
      <nav aria-label="교과">${data.subjects.map((x, i) => `<button class="tab ${i === idx ? 'on' : ''}" data-i="${i}">${esc(x.weeks)}주 · ${esc(x.name)}</button>`).join('')}</nav>
      <section class="card draft">
        <h2>${esc(s.name)}</h2><p class="small muted">${esc(s.weeks)}주차</p><p>${esc(s.material.summary)}</p>
        ${s.material.sections.map((x) => `<h3>${esc(x.title)}</h3>${md(x.body)}`).join('')}
        <h3>실습</h3><p><b>목표</b> ${esc(s.material.practice.goal)}</p>
        <ol>${s.material.practice.steps.map((x) => `<li>${esc(x)}</li>`).join('')}</ol><p><b>완료 기준</b> ${esc(s.material.practice.done_when)}</p>
      </section>
      <section class="card">
        <h2>확인 퀴즈</h2><div class="progress" aria-hidden="true"><i style="width:${(done / s.material.quiz.length) * 100}%"></i></div>
        <p class="small">${done}/${s.material.quiz.length}문항 · 정답 ${right}</p>
        ${s.material.quiz.map((q, i) => `<div class="q"><b>${i + 1}. ${esc(q.question)}</b><ol>${q.options.map((o, j) => {
          const cls = ans[i] === undefined ? '' : j === q.answer_index ? 'right' : j === ans[i] ? 'wrong' : '';
          return `<li><button class="opt ${cls}" data-q="${i}" data-o="${j}" ${ans[i] !== undefined ? 'disabled' : ''}>${String.fromCharCode(65 + j)}. ${esc(o)}</button></li>`;
        }).join('')}</ol>${ans[i] !== undefined ? `<p class="small">${ans[i] === q.answer_index ? '정답이에요.' : '다시 확인해 보세요.'} ${esc(q.explanation)}</p>` : ''}</div>`).join('')}
        <button class="btn link" id="reset">이 교과 다시 풀기</button>
      </section>`;
    app.querySelectorAll('[data-i]').forEach((b) => { b.onclick = () => { idx = Number(b.dataset.i); draw(); }; });
    app.querySelectorAll('[data-q]').forEach((b) => { b.onclick = () => { const a = load(s.name); a[b.dataset.q] = Number(b.dataset.o); save(s.name, a); draw(); }; });
    app.querySelector('#reset').onclick = () => { save(s.name, {}); draw(); };
  };
  draw();
}
main();
