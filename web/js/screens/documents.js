import { api } from '../api.js';
import { $, $$, badge, busy, emptyState, esc, evidencePanel, icon, screenHead, toast } from '../ui.js';
import { refresh } from './project.js';

// 원본 형식 표시 이름(내부 값은 영어 소문자)
const FMT = { pasted: '붙여넣기', split: '합본에서 나눔', hwp: 'HWP', hwpx: 'HWPX', pdf: 'PDF', docx: 'DOCX', txt: 'TXT', md: 'MD' };
const fmtLabel = (f) => FMT[f] || String(f || '').toUpperCase();

const KINDS = [['announcement', '공고문'], ['criteria', '심사기준'], ['form', '제출 서식'], ['institution', '기관 정보'], ['regulation', '규정·지침'], ['other', '기타']];
const kindOptions = (sel) => KINDS.map(([k, t]) => `<option value="${k}" ${k === sel ? 'selected' : ''}>${t}</option>`).join('');
const KIND_HELP = {
  announcement: 'AI가 규정을 뽑는 본 공고예요.', criteria: '심사·배점 기준이에요. 공고와 함께 읽어요.',
  form: '8단계에서 원래 모양 그대로 채울 서식이에요(DOCX·HWPX).', institution: '교사·시설·협약 기업 등 기관 사실이에요. 초안·서식 채우기 근거로 써요.',
  regulation: '편성표를 만들 때 관련 조문을 찾아 근거로 넘겨요.', other: 'AI가 읽지 않아요.',
};

export async function renderDocuments(el, p) {
  const hasNotice = p.docs.some((d) => ['announcement', 'criteria'].includes(d.kind));
  el.innerHTML = `
    ${screenHead('1단계 · 서류', '공고와 서식 올리기',
      '공고문·심사기준·서식을 올리면 본문 글자를 뽑아요. 공고문과 심사기준으로 분류한 서류만 2단계 규정 확인에서 AI가 읽어요.')}
    <section class="card">
      <div class="docs-upload">
        <div class="drop" id="drop" tabindex="0" role="button" aria-label="파일 올리기 (끌어다 놓거나 Enter)">
          ${icon('upload')}<b>파일을 끌어다 놓거나 눌러서 고르세요</b>
          <span class="small muted">HWP · HWPX · PDF · DOCX · TXT · MD · 파일당 20MB · 여러 개 한 번에</span>
          <input type="file" id="files" multiple accept=".hwp,.hwpx,.pdf,.docx,.txt,.md,.csv" hidden>
        </div>
        <div class="kindbox">
          <label class="fl" for="kind"><span>올릴 서류 분류</span><select id="kind">${kindOptions('announcement')}</select></label>
          <p class="small muted" id="kind-help">${KIND_HELP.announcement}</p>
          <p class="small muted">합본(공고문·별첨·서식이 한 파일)이면 올린 뒤 '서류별로 나누기'가 떠요.</p>
        </div>
      </div>
    </section>
    <details class="sec">
      <summary>${icon('file-text')}본문을 직접 붙여 넣기${icon('chevron-down', 'chev')}</summary>
      <div class="sec-body">
        <div class="field"><label for="paste-name">서류 이름</label><input id="paste-name" placeholder="예: 2027 공모 공고" maxlength="120"></div>
        <div class="field"><label for="paste">본문</label><textarea id="paste" placeholder="공고문 본문과 붙임을 붙여 넣으세요"></textarea></div>
        <div class="row docs-actions"><button class="btn link" id="sample" type="button">${icon('sparkles', 'sm')}가상 공고 예시 넣기</button>
          <button class="btn" id="paste-save" type="button">붙여 넣은 본문 저장</button></div>
      </div>
    </details>
    ${p.docs.length ? `<section class="card">
      <h2>올린 서류 <span class="muted">${p.docs.length}</span></h2>
      <div class="scroll"><table><thead><tr><th>파일</th><th>분류</th><th>형식</th><th class="num">글자 수</th><th><span class="sr-only">동작</span></th></tr></thead><tbody>
      ${p.docs.map((d) => `<tr data-id="${d.id}"><td><button class="btn link doc-view" type="button">${icon('file-text', 'sm')}${esc(d.filename)}</button>
          ${d.warnings.length ? `<div class="small warn-text docs-warn">${icon('triangle-alert', 'sm')}<span>${d.warnings.map(esc).join('<br>')}</span></div>` : ''}
          ${d.split_hint ? `<div class="small docs-split">${badge('warn', `합본으로 보임 · 서류 ${d.split_hint}개`)} <button class="btn link sm doc-split" type="button">${icon('split', 'sm')}서류별로 나누기</button></div>` : ''}</td>
        <td><select class="doc-kind" aria-label="${esc(d.filename)} 분류">${kindOptions(d.kind)}</select></td><td class="small muted">${esc(fmtLabel(d.source_format))}</td>
        <td class="num mono">${d.chars.toLocaleString()}</td><td><button class="btn link sm quiet doc-del" type="button" aria-label="${esc(d.filename)} 삭제">${icon('trash-2', 'sm')}삭제</button></td></tr>`).join('')}
      </tbody></table></div>
    </section>` : emptyState('아직 올린 서류가 없어요', '공고문을 올리면 AI가 규정을 뽑고, 입력할 값은 미리 채워 드려요.')}
    <div class="sticky-foot">
      <button class="btn primary" id="next" ${hasNotice ? '' : 'disabled'}>다음: 2단계 규정 확인${icon('arrow-right', 'sm')}</button>
      <button class="btn link" id="skip" type="button">공고 없이 사업 프리셋만으로 진행</button>
      <span class="small muted" id="skip-msg">${hasNotice ? '' : '공고문이나 심사기준을 올리면 다음 단계가 열려요.'}</span>
    </div>`;

  const input = $(el, '#files');
  const drop = $(el, '#drop');
  $(el, '#kind').onchange = (e) => { $(el, '#kind-help').textContent = KIND_HELP[e.target.value]; };
  const upload = async (files) => {
    for (const f of files) {
      const fd = new FormData();
      fd.append('file', f);
      fd.append('kind', $(el, '#kind').value);
      try {
        const r = await api(`/api/projects/${p.id}/docs`, fd);
        toast(`${f.name}: ${r.chars.toLocaleString()}자 읽음`);
      } catch (e) { toast(`${f.name}: ${e.message}`, 'bad'); }
    }
    refresh();
  };
  drop.onclick = () => input.click();
  drop.onkeydown = (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); input.click(); } };
  input.onchange = () => upload([...input.files]);
  drop.ondragover = (e) => { e.preventDefault(); drop.classList.add('over'); };
  drop.ondragleave = () => drop.classList.remove('over');
  drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove('over'); upload([...e.dataTransfer.files]); };

  $(el, '#sample').onclick = async () => {
    const d = await api('/api/samples/demo');
    $(el, '#paste').value = d.notice_text;
    $(el, '#paste-name').value = '(가상) 2027 게임산업 실무인재 양성훈련 공고';
  };
  $(el, '#paste-save').onclick = (e) => busy(e.target, async () => {
    const text = $(el, '#paste').value;
    if (!text.trim()) throw new Error('본문을 붙여 넣어 주세요');
    await api(`/api/projects/${p.id}/docs/text`, { text, filename: $(el, '#paste-name').value || '붙여 넣은 공고', kind: $(el, '#kind').value });
    toast('저장했어요');
    refresh();
  });
  $$(el, '.doc-kind').forEach((s) => { s.onchange = () => busy(s, async () => {
    await api(`/api/projects/${p.id}/docs/${s.closest('tr').dataset.id}`, { kind: s.value }, 'PATCH');
    refresh();
  }); });
  $$(el, '.doc-del').forEach((b) => { b.onclick = () => busy(b, async () => {
    await api(`/api/projects/${p.id}/docs/${b.closest('tr').dataset.id}`, undefined, 'DELETE');
    refresh();
  }); });
  $$(el, '.doc-view').forEach((b) => { b.onclick = async () => {
    const d = await api(`/api/projects/${p.id}/docs/${b.closest('tr').dataset.id}`);
    evidencePanel(`<h3>${esc(d.filename)}</h3><p class="small muted">${esc(fmtLabel(d.source_format))} · ${d.text.length.toLocaleString()}자</p>
      <pre class="doctext">${esc(d.text.slice(0, 20000))}${d.text.length > 20000 ? '\n…(이하 생략)' : ''}</pre>`, '서류 본문');
  }; });
  $$(el, '.doc-split').forEach((b) => { b.onclick = () => busy(b, async () => {
    const did = b.closest('tr').dataset.id;
    const { parts } = await api(`/api/projects/${p.id}/docs/${did}/split`);
    evidencePanel(`<h3>서류별로 나누기</h3>
      <p class="small muted">'[서식 1]', '&lt;붙임 2&gt;' 같은 구분 표시에서 새 서류가 시작된다고 봤어요. 이름·분류를 고치고, 합칠 곳은 체크를 빼세요.
        나누면 원본은 '기타'로 바뀌어 AI가 두 번 읽지 않아요.</p>
      <div id="sp" class="split-list">${parts.map((x, i) => `<div class="split-item" data-line="${x.start_line}">
        <label class="row small"><input type="checkbox" class="sp-on" ${i === 0 ? 'checked disabled' : 'checked'}> ${x.start_line + 1}번째 줄부터 · ${x.chars.toLocaleString()}자</label>
        <input class="sp-name" value="${esc(x.name)}" maxlength="60" aria-label="서류 이름">
        <select class="sp-kind" aria-label="분류">${kindOptions(x.kind)}</select>
        <div class="small muted">${esc(x.head)}</div></div>`).join('')}</div>
      <div class="row"><button class="btn primary" id="sp-go" type="button">${icon('split', 'sm')}나누기</button></div>`, '합본 나누기');
    const panel = document.getElementById('sp').parentElement;
    panel.querySelector('#sp-go').onclick = (e) => busy(e.target, async () => {
      const sel = [...panel.querySelectorAll('#sp > .split-item')].filter((f) => f.querySelector('.sp-on').checked)
        .map((f) => ({ start_line: Number(f.dataset.line), name: f.querySelector('.sp-name').value || '서류', kind: f.querySelector('.sp-kind').value }));
      if (sel.length < 2) throw new Error('두 곳 이상 체크해 주세요');
      const r = await api(`/api/projects/${p.id}/docs/${did}/split`, { parts: sel });
      toast(`서류 ${r.docs.length}건으로 나눴어요`);
      refresh();
    });
  }); });
  $(el, '#next').onclick = () => { location.hash = `#/p/${p.id}/rules`; };
  let armed = false;
  $(el, '#skip').onclick = (e) => {
    // 이미 공고 규정이 있으면 한 번 더 눌러야 바꾼다(브라우저 대화상자 대신 화면 안 확인)
    if (p.data.notice?.summary && !armed) {
      armed = true;
      $(el, '#skip-msg').textContent = '이미 공고에서 뽑은 규정이 있어요. 한 번 더 누르면 프리셋만으로 바꿔요.';
      return;
    }
    busy(e.target, async () => {
      await api(`/api/projects/${p.id}/rules/preset-only`, {});
      location.hash = `#/p/${p.id}/rules`;
    });
  };
}
