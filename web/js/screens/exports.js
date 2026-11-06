import { api } from '../api.js';
import { $$, badge, busy, esc } from '../ui.js';
import { refresh } from './project.js';

const BLOCKS = {
  overview: '과정 개요', goals: '훈련 목표', structure: '교과 편성 설명', projects: '프로젝트 계획',
  instructors: '교사 배치', learning_mgmt: '학습 관리·평가', employment: '취업 연계 계획', differentiation: '차별성',
};
const COVER = { 충분: 'pass', 보완필요: 'warn', 없음: 'fail' };

function md(text) {
  // 최소 마크다운: ### 소제목, - 목록, **굵게**, [확인 필요: …] 강조. 먼저 이스케이프한다.
  return esc(text).split('\n').map((l) => {
    const t = l.replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>').replace(/\[확인 필요:([^\]]+)\]/g, '<mark class="ph">[확인 필요:$1]</mark>');
    if (/^#{1,6}\s/.test(l)) return `<h4>${t.replace(/^#+\s*/, '')}</h4>`;
    if (/^\s*[-*]\s+/.test(l)) return `<li>${t.replace(/^\s*[-*]\s+/, '')}</li>`;
    return t.trim() ? `<p>${t}</p>` : '';
  }).join('').replace(/(<li>.*?<\/li>)+/g, (m) => `<ul>${m}</ul>`);
}

export async function renderExports(el, p) {
  const approved = p.data.approved_version;
  const rows = [...p.versions].reverse();
  const drafts = p.data.drafts || {};
  const sel = Number(sessionStorage.getItem(`uca.doc.${p.id}`)) || approved || (rows[0] && rows[0].no);
  const draft = drafts[String(sel)];
  const forms = p.docs.filter((d) => d.kind === 'form');
  el.innerHTML = `
    <section class="card">
      <h2>⑧ 제출 서류 · 내보내기</h2>
      <p class="muted small">편성표·검사 결과(엑셀·CSV)와 운영계획서 초안(DOCX)을 받아요.
        ${approved ? `승인된 버전은 v${approved}이에요.` : '아직 승인된 버전이 없어요. 제출용은 ⑥ 승인 뒤에 만드는 걸 권해요.'}</p>
      <div class="scroll" style="margin-top:10px"><table><thead><tr><th>버전</th><th>판정</th><th>편성표</th><th>운영계획서·발표 초안</th></tr></thead><tbody>
      ${rows.map((v) => `<tr class="${v.no === sel ? 'sel' : ''}"><td class="mono">v${v.no}${v.no === approved ? ' ' + badge('pass', '승인') : ''}</td>
        <td>${v.passed === null ? badge('info', '검증 중') : badge(v.passed ? 'pass' : 'fail', v.passed ? '통과' : '미통과')}</td>
        <td><a class="btn sm" href="/api/projects/${p.id}/versions/${v.no}/export.xlsx" download>엑셀</a>
          <a class="btn sm" href="/api/projects/${p.id}/versions/${v.no}/export.csv" download>CSV</a></td>
        <td>${drafts[String(v.no)] ? `<button class="btn sm" data-view="${v.no}">보기</button>
              <a class="btn sm" href="/api/projects/${p.id}/versions/${v.no}/documents.docx" download>DOCX</a>
              <a class="btn sm" href="/api/projects/${p.id}/versions/${v.no}/documents.pptx" download>PPT</a>` : ''}
          <button class="btn sm ${drafts[String(v.no)] ? 'link' : ''}" data-make="${v.no}" ${p.job ? 'disabled' : ''}>${drafts[String(v.no)] ? '다시 만들기' : '초안 만들기'}</button></td></tr>`).join('')}
      </tbody></table></div>
    </section>
    ${draft ? `
    <section class="card">
      <h2>제출 전 확인 목록 · v${sel} ${badge(draft.operator_needed.length ? 'warn' : 'pass', `${draft.operator_needed.length}건`)}</h2>
      <p class="muted small">AI가 입력에 없어 비워 둔 칸이에요. 모두 채운 뒤 제출하세요. 체크는 이 브라우저에만 저장돼요.</p>
      <ul class="plain checks">${draft.operator_needed.map((n, i) => `<li><label><input type="checkbox" data-ph="${i}"> <span>${esc(n)}</span></label></li>`).join('') || '<li class="muted">없음</li>'}</ul>
    </section>
    ${draft.criteria_map.length ? `<section class="card"><h2>심사채점표 대응</h2><div class="scroll"><table><thead><tr><th>항목</th><th>다룬 곳</th><th>충실도</th><th>메모</th></tr></thead><tbody>
      ${draft.criteria_map.map((x) => `<tr><td class="mono small">${esc(x.item)}</td><td class="small">${esc(x.where)}</td><td>${badge(COVER[x.coverage] || 'info', x.coverage)}</td><td class="small">${esc(x.memo)}</td></tr>`).join('')}
      </tbody></table></div></section>` : ''}
    <section class="card draft"><h2>운영계획서 초안 <span class="b">AI 작성</span></h2>
      ${Object.entries(BLOCKS).map(([k, t], i) => `<h3>${i + 1}. ${t}</h3>${md(draft.blocks[k] || '')}`).join('')}
    </section>` : ''}
    <section class="card">
      <h2>기관 서식 원본 채우기 · v${sel}</h2>
      <p class="small muted">① 서류에서 '제출 서식'으로 올린 DOCX·HWPX를 원래 모양 그대로 채워요. DOCX는 표의 '항목명 | 빈 칸'과 {{항목}} 자리를,
        HWPX는 {{항목}} 자리만 채워요. 운영계획서 초안을 먼저 만들면 서술형 칸도 채워져요. 없는 사실은 [확인 필요]로 남아요.</p>
      <div class="scroll"><table><thead><tr><th>서식</th><th>결과</th><th></th></tr></thead><tbody>
      ${forms.map((d) => {
        const f = (p.data.forms || {})[`${sel}:${d.id}`];
        const ok = ['.docx', '.hwpx'].some((x) => d.filename.toLowerCase().endsWith(x));
        return `<tr><td>${esc(d.filename)}</td>
          <td class="small">${!ok ? 'DOCX·HWPX만 가능 (한글에서 HWPX로 저장해 올려 주세요)' : f ? `칸 ${f.slots}개 중 ${f.filled}개 채움 · 확인 필요 ${f.needed.length}
            ${f.needed.length ? `<div class="warn-text">${f.needed.map(esc).join(' · ')}</div>` : ''}${f.empty.length ? `<div class="muted">빈 칸: ${f.empty.map(esc).join(' · ')}</div>` : ''}` : ''}</td>
          <td>${f ? `<a class="btn sm" href="/api/projects/${p.id}/versions/${sel}/forms/${d.id}/file" download>받기</a>` : ''}
            ${ok ? `<button class="btn sm ${f ? 'link' : ''}" data-form="${d.id}" ${p.job ? 'disabled' : ''}>${f ? '다시 채우기' : '채우기'}</button>` : ''}</td></tr>`;
      }).join('') || '<tr><td colspan="3" class="muted">제출 서식으로 분류된 서류가 없어요. ① 서류에서 올려 주세요.</td></tr>'}
      </tbody></table></div>
    </section>`;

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
  $$(el, '[data-form]').forEach((b) => { b.onclick = () => busy(b, async () => {
    await api(`/api/projects/${p.id}/versions/${sel}/forms/${b.dataset.form}`, {});
    refresh();
  }); });
  $$(el, '[data-view]').forEach((b) => { b.onclick = () => { sessionStorage.setItem(`uca.doc.${p.id}`, b.dataset.view); refresh(); }; });
  $$(el, '[data-make]').forEach((b) => { b.onclick = () => busy(b, async () => {
    sessionStorage.setItem(`uca.doc.${p.id}`, b.dataset.make);
    await api(`/api/projects/${p.id}/versions/${b.dataset.make}/documents`, {});
    refresh();
  }); });
}
