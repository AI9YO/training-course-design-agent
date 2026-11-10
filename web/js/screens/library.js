import { api, modeQ } from '../api.js';
import { badge, emptyState, esc, fmtTime, icon, screenHead } from '../ui.js';

const ORIGIN = [['generated', '생성안', 'wand-sparkles'], ['revised', '수정안', 'pencil-line'], ['feedback_applied', '검증 반영안', 'list-checks'], ['manual', '가져온 편성표', 'upload']];

export async function renderLibrary(el) {
  const rows = await api(`/api/library?${modeQ}`);
  let tab = sessionStorage.getItem('uca.lib') || 'generated';
  const draw = () => {
    const list = rows.filter((r) => r.origin === tab);
    el.innerHTML = `
      ${screenHead('나의 자료실', '만든 편성표 모아 보기', '생성안·수정안·검증 반영안·가져온 편성표를 한곳에서 찾아 이어서 작업해요. 과정 이름을 누르면 그 버전의 결과로 가요.')}
      <div class="tabs" role="group" aria-label="종류">${ORIGIN.map(([k, t, ic]) => `<button class="tab ${k === tab ? 'on' : ''}" data-k="${k}" aria-pressed="${k === tab}">
        ${icon(ic, 'sm')} ${t} <span class="muted">${rows.filter((r) => r.origin === k).length}</span></button>`).join('')}</div>
      ${list.length ? `<section class="card"><div class="scroll" style="margin-top:0"><table><thead><tr><th>과정</th><th>버전</th><th>판정</th><th class="num">평균</th><th>바뀐 점</th><th>만든 때</th></tr></thead><tbody>
        ${list.map((r) => `<tr><td><a href="#/p/${r.project_id}/generate/v${r.no}"><b>${esc(r.project_title)}</b></a></td>
          <td class="mono">v${r.no}${r.approved ? ` ${icon('badge-check', 'sm', '승인')}` : ''}</td>
          <td>${r.passed === null ? badge('info', '검증 중') : badge(r.passed ? 'pass' : 'fail', r.passed ? '통과' : '미통과')}</td>
          <td class="num mono">${r.avg == null ? '—' : r.avg.toFixed(2)}</td><td class="small">${esc(r.change_summary || (r.parent ? `v${r.parent}에서` : '첫 생성'))}</td>
          <td class="small muted">${fmtTime(r.created_at)}</td></tr>`).join('')}
        </tbody></table></div></section>` : emptyState('아직 없어요', '과정에서 편성표를 만들면 여기에 모여요.', '<a class="btn" href="#/console">운영자 콘솔로</a>')}`;
    el.querySelectorAll('[data-k]').forEach((b) => b.onclick = () => { tab = b.dataset.k; sessionStorage.setItem('uca.lib', tab); draw(); });
  };
  draw();
}
