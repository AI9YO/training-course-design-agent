import { api, modeQ } from '../api.js';
import { badge, esc, fmtTime } from '../ui.js';

const ORIGIN = [['generated', '생성안'], ['revised', '수정안'], ['feedback_applied', '검증 반영안'], ['manual', '가져온 편성표']];

export async function renderLibrary(el) {
  const rows = await api(`/api/library?${modeQ}`);
  let tab = sessionStorage.getItem('uca.lib') || 'generated';
  const draw = () => {
    const list = rows.filter((r) => r.origin === tab);
    el.innerHTML = `
      <section class="card">
        <h2>나의 자료실</h2>
        <p class="muted small">만든 편성표를 생성안 · 수정안 · 검증 반영안으로 모아 봐요. 행을 누르면 그 과정의 결과 화면으로 가요.</p>
        <div class="tabs" style="margin-top:12px">${ORIGIN.map(([k, t]) => `<button class="tab ${k === tab ? 'on' : ''}" data-k="${k}">${t} ${rows.filter((r) => r.origin === k).length}</button>`).join('')}</div>
        <div class="scroll" style="margin-top:10px"><table><thead><tr><th>과정</th><th>버전</th><th>판정</th><th>평균</th><th>바뀐 점</th><th>만든 때</th></tr></thead><tbody>
        ${list.map((r) => `<tr class="pick" data-href="#/p/${r.project_id}/generate/v${r.no}">
          <td>${esc(r.project_title)}</td><td class="mono">v${r.no}${r.approved ? ' ✓' : ''}</td>
          <td>${r.passed === null ? badge('info', '검증 중') : badge(r.passed ? 'pass' : 'fail', r.passed ? '통과' : '미통과')}</td>
          <td class="mono">${r.avg == null ? '' : r.avg.toFixed(2)}</td><td class="small">${esc(r.change_summary || (r.parent ? `v${r.parent}에서` : '첫 생성'))}</td>
          <td class="small">${fmtTime(r.created_at)}</td></tr>`).join('') || '<tr><td colspan="6" class="muted">없음</td></tr>'}
        </tbody></table></div>
      </section>`;
    el.querySelectorAll('[data-k]').forEach((b) => b.onclick = () => { tab = b.dataset.k; sessionStorage.setItem('uca.lib', tab); draw(); });
    el.querySelectorAll('tr[data-href]').forEach((tr) => tr.onclick = () => { location.hash = tr.dataset.href; });
  };
  draw();
}
