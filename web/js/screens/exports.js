import { badge, esc } from '../ui.js';

export async function renderExports(el, p) {
  const approved = p.data.approved_version;
  const rows = [...p.versions].reverse();
  el.innerHTML = `
    <section class="card">
      <h2>⑧ 제출 서류 · 내보내기</h2>
      <p class="muted small">편성표와 검사 결과를 엑셀(시트 5개: 편성표 · 규정 검사 · 페르소나 평가 · 판정 · 지적)이나 CSV로 받아요.
        ${approved ? `승인된 버전은 v${approved}이에요.` : '아직 승인된 버전이 없어요. 제출용은 ⑥ 승인 뒤에 받는 걸 권해요.'}</p>
      <div class="scroll" style="margin-top:10px"><table><thead><tr><th>버전</th><th>판정</th><th>바뀐 점</th><th>받기</th></tr></thead><tbody>
      ${rows.map((v) => `<tr><td class="mono">v${v.no}${v.no === approved ? ' ' + badge('pass', '승인') : ''}</td>
        <td>${v.passed === null ? badge('info', '검증 중') : badge(v.passed ? 'pass' : 'fail', v.passed ? '통과' : '미통과')}</td>
        <td class="small">${esc(v.change_summary || '')}</td>
        <td><a class="btn sm" href="/api/projects/${p.id}/versions/${v.no}/export.xlsx" download>엑셀</a>
          <a class="btn sm" href="/api/projects/${p.id}/versions/${v.no}/export.csv" download>CSV</a></td></tr>`).join('')}
      </tbody></table></div>
    </section>
    <section class="card">
      <h2>기관 서식 채우기 ${badge('warn', '준비 중 · Phase 2')}</h2>
      <ul class="small"><li>공고 서식(HWPX·DOCX)을 원래 모양 그대로 채우기 (c10a)</li>
        <li>신청서·운영계획서·제안서·발표 자료 초안 (c10b)</li>
        <li>'[확인 필요]' 항목을 제출 전에 한 화면에서 모아 확인</li></ul>
      <p class="small muted">지금은 엑셀로 받은 편성표를 기관 서식에 옮겨 주세요.</p>
    </section>`;
}
