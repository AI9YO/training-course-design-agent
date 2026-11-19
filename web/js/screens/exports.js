import { api } from '../api.js';
import { renderMarkdown } from '../md.js';
import { $$, badge, busy, esc, evidencePanel, icon, screenHead, src, toast } from '../ui.js';
import { refresh } from './project.js';

const BLOCKS = {
  overview: '과정 개요', goals: '훈련 목표', structure: '교과 편성 설명', projects: '프로젝트 계획',
  instructors: '교사 배치', learning_mgmt: '학습 관리·평가', employment: '취업 연계 계획', differentiation: '차별성',
};
const COVER = { 충분: 'pass', 보완필요: 'warn', 없음: 'fail' };

const md = (text) => renderMarkdown(text, { placeholders: true });

export async function renderExports(el, p) {
  const approved = p.data.approved_version;
  const rows = [...p.versions].reverse();
  const drafts = p.data.drafts || {};
  const sel = Number(sessionStorage.getItem(`uca.doc.${p.id}`)) || approved || (rows[0] && rows[0].no);
  const draft = drafts[String(sel)];
  const forms = p.docs.filter((d) => d.kind === 'form');
  const fdata = (d) => (p.data.forms || {})[`${sel}:${d.id}`];
  const formNeed = forms.flatMap((d) => (fdata(d)?.needed || []).map((n) => ({ n, d })));
  const total = (draft ? draft.operator_needed.length : 0) + formNeed.length;

  el.innerHTML = `
    ${screenHead('8단계 · 제출 서류', '제출 서류 만들기', `기관 서식을 원래 모양 그대로 채우고, 운영계획서 초안·발표 자료·편성표를 받아요.
      ${approved ? `승인된 버전은 <b>v${approved}</b>이에요.` : '아직 승인된 버전이 없어요. 제출용은 6단계 승인 뒤에 만드는 걸 권해요.'}`,
      rows.length > 1 ? `<div class="tabs" role="group" aria-label="기준 버전">${rows.map((v) => `<button class="tab ${v.no === sel ? 'on' : ''}" type="button"
        data-view="${v.no}" aria-pressed="${v.no === sel}">v${v.no}${v.no === approved ? ` ${icon('badge-check', 'sm', '승인')}` : ''}</button>`).join('')}</div>` : '')}

    <section class="card needcard ${total ? 'has' : ''}" id="need">
      <h2>${icon(total ? 'triangle-alert' : 'circle-check')}제출 전 확인 ${total}건 <span class="small muted">v${sel}</span></h2>
      ${total ? `<p class="small muted">AI가 입력에 없어 비워 둔 칸이에요. 지어내지 않고 <mark class="ph">[확인 필요]</mark>로 남겼어요. 모두 채운 뒤 제출하세요. 체크는 이 브라우저에만 저장돼요.</p>
      <ul class="needlist checks">
        ${(draft ? draft.operator_needed : []).map((n, i) => `<li><label><input type="checkbox" data-ph="${i}"><span><mark class="ph">확인 필요</mark> ${esc(n)}
          <span class="small muted">· 운영계획서 초안</span></span></label><a class="btn link sm" href="#draft" data-jump="draft">초안에서 보기</a></li>`).join('')}
        ${forms.filter((d) => (fdata(d)?.needed || []).length).map((d) => `<li><span class="nf">${icon('file-text', 'sm')}<span><mark class="ph">확인 필요 ${fdata(d).needed.length}칸</mark>
          <b>${esc(d.filename)}</b><span class="small muted needwrap">${fdata(d).needed.map(esc).join(' · ')}</span></span></span>
          <a class="btn link sm" href="#form-${d.id}" data-jump="form-${d.id}">서식에서 보기</a></li>`).join('')}
      </ul>` : `<p class="small muted">${draft || forms.some(fdata) ? '남은 빈칸이 없어요.' : '초안이나 서식을 만들면 AI가 채우지 못한 칸이 여기 모여요.'}</p>`}
    </section>

    <section class="card">
      <h2>${icon('file-check-2')}제출 서식 <span class="small muted">원본 모양 그대로</span></h2>
      <p class="small muted">1단계 서류에서 '제출 서식'으로 올린 DOCX·HWPX의 표 빈 칸(옆 항목명·머리행 열 이름으로 찾음)과 {{항목}} 자리를 채워요.
        HWPX는 '[작성 필요]'·'000만원'처럼 자리 표시만 있는 칸도 채워요. 운영계획서 초안을 먼저 만들면 서술형 칸도 채워져요. 없는 사실은 [확인 필요]로 남아요.</p>
      ${forms.length ? `<div class="formgrid">${forms.map((d) => formCard(p, sel, d, fdata(d))).join('')}</div>`
        : `<div class="empty-state">${icon('upload', 'lg')}<h3>제출 서식이 없어요</h3><p>1단계 서류에서 기관 서식(DOCX·HWPX)을 '제출 서식'으로 올려 주세요.</p>
          <a class="btn" href="#/p/${p.id}/documents">1단계 서류로</a></div>`}
    </section>

    <section class="card">
      <h2>${icon('package')}검토·설명 자료</h2>
      <div class="dlgrid">
        <div class="dl"><span class="k">${icon('file-text', 'sm')}운영계획서 초안</span>
          <p class="small muted">공통 서술 블록 + 제출 전 확인 목록 + 채점표 대응</p>
          <div class="row">${draft ? `<a class="btn sm" href="/api/projects/${p.id}/versions/${sel}/documents.docx" download>${icon('download', 'sm')}DOCX</a>` : ''}
            <button class="btn sm ${draft ? 'link' : 'primary'}" type="button" data-make="${sel}" ${p.job ? 'disabled' : ''}>${draft ? '다시 만들기' : `${icon('sparkles', 'sm')}초안 만들기`}</button></div></div>
        <div class="dl"><span class="k">${icon('book-open', 'sm')}발표 자료</span><p class="small muted">초안에서 만들어요(추가 AI 호출 없음)</p>
          <div class="row">${draft ? `<a class="btn sm" href="/api/projects/${p.id}/versions/${sel}/documents.pptx" download>${icon('download', 'sm')}PPTX</a>` : '<span class="small muted">초안을 먼저 만들어요</span>'}</div></div>
        <div class="dl"><span class="k">${icon('grid-3x3', 'sm')}편성표·검사 결과</span><p class="small muted">엑셀(일차별 편성표·훈련일 목록 포함) · 일람 CSV ${src('calc')}</p>
          <div class="row"><a class="btn sm" href="/api/projects/${p.id}/versions/${sel}/export.xlsx" download>${icon('download', 'sm')}XLSX</a>
            <a class="btn sm" href="/api/projects/${p.id}/versions/${sel}/export.csv" download>${icon('download', 'sm')}CSV</a>
            <a class="btn sm link" href="#/p/${p.id}/calendar/v${sel}">${icon('calendar-days', 'sm')}일차별 편성표 보기</a></div></div>
      </div>
    </section>

    ${draft && draft.criteria_map.length ? `<details class="sec"><summary>${icon('list-checks', 'sm')}심사채점표 대응 <span class="small muted">${draft.criteria_map.length}항목</span>${icon('chevron-down', 'chev')}</summary>
      <div class="sec-body"><div class="scroll"><table><thead><tr><th>항목</th><th>다룬 곳</th><th>충실도</th><th>메모</th></tr></thead><tbody>
      ${draft.criteria_map.map((x) => `<tr><td class="small">${esc(x.item)}</td><td class="small">${esc(x.where)}</td><td>${badge(COVER[x.coverage] || 'info', x.coverage)}</td><td class="small">${esc(x.memo)}</td></tr>`).join('')}
      </tbody></table></div></div></details>` : ''}
    ${draft ? `<article class="card draft paper" id="draft">
      <header class="paper-head"><h2>운영계획서 초안 · v${sel}</h2>${src('ai', 'AI 작성')}</header>
      ${Object.entries(BLOCKS).map(([k, t], i) => `<h3>${i + 1}. ${t}</h3>${md(draft.blocks[k] || '')}`).join('')}
    </article>` : ''}`;

  const key = `uca.ph.${p.id}.${sel}`;
  let checked = [];
  try { checked = JSON.parse(localStorage.getItem(key) || '[]'); } catch { checked = []; }
  $$(el, '[data-ph]').forEach((cb) => {
    cb.checked = checked.includes(Number(cb.dataset.ph));
    cb.onchange = () => {
      const now = $$(el, '[data-ph]').filter((x) => x.checked).map((x) => Number(x.dataset.ph));
      try { localStorage.setItem(key, JSON.stringify(now)); } catch { /* 저장 불가 */ }
    };
  });
  $$(el, '[data-jump]').forEach((a) => { a.onclick = (e) => {
    const t = document.getElementById(a.dataset.jump);
    if (!t) return;
    e.preventDefault();
    t.scrollIntoView({ behavior: 'smooth', block: 'start' });
    const m = t.querySelector('mark.ph');
    if (m) m.classList.add('flash');
  }; });
  $$(el, '[data-form]').forEach((b) => { b.onclick = () => busy(b, async () => {
    await api(`/api/projects/${p.id}/versions/${sel}/forms/${b.dataset.form}`, {});
    refresh();
  }); });
  $$(el, '[data-preview]').forEach((b) => { b.onclick = () => busy(b, () => openPreview(p, sel, b.dataset.preview)); });
  $$(el, '[data-view]').forEach((b) => { b.onclick = () => { sessionStorage.setItem(`uca.doc.${p.id}`, b.dataset.view); refresh(); }; });
  $$(el, '[data-make]').forEach((b) => { b.onclick = () => busy(b, async () => {
    sessionStorage.setItem(`uca.doc.${p.id}`, b.dataset.make);
    await api(`/api/projects/${p.id}/versions/${b.dataset.make}/documents`, {});
    refresh();
  }); });
}

function formCard(p, sel, d, f) {
  const ok = ['.docx', '.hwpx'].some((x) => d.filename.toLowerCase().endsWith(x));
  const ext = (d.filename.split('.').pop() || '').toUpperCase();
  return `<div class="fcard ${f && f.needed.length ? 'need' : ''}" id="form-${d.id}">
    <div class="fh">${icon('file-text')}<div><b>${esc(d.filename)}</b><span class="small muted">${esc(ext)}</span></div>
      ${f ? badge(f.needed.length ? 'clue' : 'pass', f.needed.length ? `확인 필요 ${f.needed.length}` : '채움') : ok ? badge('info', '채우기 전') : badge('unverified', '지원 안 함')}</div>
    ${!ok ? '<p class="small muted">DOCX·HWPX만 채울 수 있어요. 한글에서 HWPX로 저장해 올려 주세요.</p>'
      : f ? `<div class="meter" aria-hidden="true"><i style="width:${f.slots ? Math.round((f.filled / f.slots) * 100) : 0}%"></i></div>
        <p class="small">칸 ${f.slots}개 중 ${f.filled}개 채움${f.skipped && f.skipped.length ? ` · 건너뜀 ${f.skipped.length}` : ''}</p>
        ${f.needed.length ? `<p class="small"><mark class="ph">확인 필요</mark> ${f.needed.map(esc).join(' · ')}</p>` : ''}
        ${f.empty.length ? `<p class="small muted">빈 칸: ${f.empty.map(esc).join(' · ')}</p>` : ''}
        ${f.skipped && f.skipped.length ? `<p class="small muted">자리 표시가 쪼개져 못 쓴 칸: ${f.skipped.map(esc).join(' · ')}</p>` : ''}`
      : '<p class="small muted">아직 채우지 않았어요.</p>'}
    <div class="row">${f ? `<button class="btn sm" type="button" data-preview="${d.id}">${icon('eye', 'sm')}미리보기·고치기</button>
        <a class="btn sm" href="/api/projects/${p.id}/versions/${sel}/forms/${d.id}/file" download>${icon('download', 'sm')}받기</a>` : ''}
      ${ok ? `<button class="btn sm ${f ? 'link' : 'primary'}" type="button" data-form="${d.id}" ${p.job ? 'disabled' : ''}>${f ? '다시 채우기' : `${icon('sparkles', 'sm')}채우기`}</button>` : ''}</div>
  </div>`;
}

// 서식 미리보기·고치기: 칸 이름 → 값. 고친 값은 원본 파일에 다시 쓴다(운영자가 결정, p4)
async function openPreview(p, sel, did) {
  const url = `/api/projects/${p.id}/versions/${sel}/forms/${did}/preview`;
  let data;
  try { data = await api(url); } catch (e) {
    toast(e.message.includes('404') || e.message.includes('없') ? '아직 채운 결과가 없어요. 먼저 채우기를 눌러 주세요.' : e.message, 'bad');
    return;
  }
  const draw = (x) => {
    evidencePanel(`<p class="small muted">${esc(x.source)} · 칸 ${x.slots.length}개 중 ${x.filled}개 채움. 값을 고치고 저장하면 받을 파일에 그대로 반영돼요.</p>
      <form id="fp-form" class="fpform">
        ${x.slots.map((s) => `<div class="fprow ${s.needs_check ? 'need' : ''}">
          <label for="fp-${esc(s.id)}"><b>${esc(s.label)}</b><span class="small muted">${esc(s.context)}</span>${s.needs_check ? '<mark class="ph">확인 필요</mark>' : ''}</label>
          <textarea id="fp-${esc(s.id)}" data-slot="${esc(s.id)}" rows="${(s.value || '').length > 40 ? 3 : 1}">${esc(s.value || '')}</textarea></div>`).join('')}
        <div class="row fpfoot"><button class="btn primary" type="submit">${icon('check', 'sm')}저장하고 파일에 반영</button>
          <span class="small muted">바꾼 칸만 다시 써요</span></div>
      </form>`, '서식 미리보기');
    const form = document.getElementById('fp-form');
    form.onsubmit = (e) => {
      e.preventDefault();
      const values = {};
      form.querySelectorAll('[data-slot]').forEach((t) => {
        const orig = x.slots.find((s) => s.id === t.dataset.slot);
        if (orig && t.value !== (orig.value || '')) values[t.dataset.slot] = t.value;
      });
      if (!Object.keys(values).length) { toast('바뀐 칸이 없어요'); return; }
      busy(e.submitter, async () => {
        const nx = await api(url, { values }, 'PUT');
        toast(`${Object.keys(values).length}칸을 서식에 반영했어요`);
        draw(nx);
        refresh();
      });
    };
  };
  draw(data);
}
