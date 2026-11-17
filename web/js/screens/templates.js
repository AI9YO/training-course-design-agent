// 템플릿(사업 프리셋) 관리: 목록 · 규칙 편집 · 근거 문서 · 변경 기록 · 사용 중인 과정
// 주소: #/templates · #/templates/<id>[/<탭>]
import { api } from '../api.js';
import { $, $$, badge, busy, closeDrawer, emptyState, esc, evidencePanel, fmtTime, icon, safeUrl, screenHead, share, toast } from '../ui.js';

const TABS = [['rules', '규칙', 'list-checks'], ['sources', '근거 문서', 'file-text'], ['history', '변경 기록', 'git-compare'],
  ['usage', '사용 중인 과정', 'users'], ['info', '기본 정보', 'info']];
const GRADE = { required: '필수', conditional: '조건부', recommended: '권장', human_check: '사람 확인' };
const METHOD = { compute: '계산', judge: '판단', statement: '기재', human_check: '사람 확인' };
const SCOPE = { course: '과정', institution: '기관', submission: '제출' };
const GRADE_ST = { required: 'fail', conditional: 'warn', recommended: 'info', human_check: 'unverified' };

let meta = null;
// 편집 중인 판(저장 전). 같은 템플릿을 다시 그릴 때만 유지한다
let ed = null;

const operator = () => { try { return localStorage.getItem('uca.operator') || ''; } catch { return ''; } };
const clone = (x) => JSON.parse(JSON.stringify(x));
const metricLabel = (m) => meta.metrics.find((x) => x.id === m)?.label || m;
const condText = (c) => (c ? `${metricLabel(c.metric)} ${c.op} ${Array.isArray(c.value) ? c.value.join('~') : c.value}` : '—');

export async function renderTemplates(el, r) {
  meta = meta || await api('/api/templates/meta');
  if (!r.tid) return renderList(el);
  if (ed && ed.dirty && ed.id !== r.tid) return renderLeaveGuard(el, r);
  if (!ed || ed.id !== r.tid || !ed.dirty) await load(r.tid);     // 고치는 중이 아니면 늘 최신 판을 다시 읽는다
  renderDetail(el, r.tab || 'rules');
}

async function load(tid) {
  const d = await api(`/api/templates/${encodeURIComponent(tid)}`);
  ed = { id: tid, saved: d, draft: clone(d.template), dirty: false };
}

// 다른 템플릿으로 가려는데 고치던 내용이 있으면 먼저 묻는다(브라우저 대화상자 대신 화면 안에서)
function renderLeaveGuard(el, r) {
  el.innerHTML = `<section class="card"><div class="empty-state"><h3>${esc(ed.draft.name)}에 저장하지 않은 변경이 있어요</h3>
    <p>다른 템플릿을 열면 고친 내용이 사라져요.</p>
    <div class="row"><a class="btn primary" href="#/templates/${esc(ed.id)}">${esc(ed.draft.name)}로 돌아가기</a>
      <button class="btn" type="button" id="t-leave">변경 버리고 열기</button></div></div></section>`;
  $(el, '#t-leave').onclick = () => { ed = null; renderTemplates(el, r); };
}

// ── 목록 ──
async function renderList(el) {
  const rows = await api('/api/templates');
  const active = rows.filter((x) => !x.archived);
  const archived = rows.filter((x) => x.archived);
  const card = (t) => `<a class="tcard ${t.archived ? 'archived' : ''}" href="#/templates/${esc(t.id)}">
      <div class="tc-top"><b>${esc(t.name)}</b>${t.archived ? badge('info', '보관') : ''}${t.rev ? badge('calc', `rev ${t.rev}`) : badge('info', '기본 제공')}</div>
      <span class="mono small muted">${esc(t.id)}${t.as_of ? ` · 기준 ${esc(t.as_of)}` : ''}</span>
      ${t.description ? `<p class="small">${esc(t.description)}</p>` : ''}
      <dl class="tc-stats">
        <div><dt>규칙 확인</dt><dd>${t.rules_verified}<span class="muted">/${t.rules}</span>${share(t.rules_verified, t.rules)}</dd></div>
        <div><dt>근거 문서</dt><dd>${t.sources}<span class="muted"> · 1차 ${t.sources_primary}</span>${share(t.sources_primary, t.sources)}</dd></div>
        <div><dt>근거 연결</dt><dd>${t.linked}<span class="muted">/${t.rules}</span>${share(t.linked, t.rules)}</dd></div>
      </dl>
      <div class="tc-foot small muted">${t.warnings ? `${icon('triangle-alert', 'sm')} 점검 ${t.warnings}건` : `${icon('circle-check', 'sm')} 점검 통과`}
        · 사용 과정 ${t.usage}${t.updated_at ? ` · ${esc(t.updated_by || '이름 없음')} ${fmtTime(t.updated_at)}` : ''}</div></a>`;
  const pending = ed && ed.dirty ? `<p class="tpending small">${icon('pencil-line', 'sm')} <b>${esc(ed.draft.name)}</b>에 저장하지 않은 변경이 있어요.
    <a href="#/templates/${esc(ed.id)}">이어서 고치기</a></p>` : '';
  el.innerHTML = `${pending}${screenHead('템플릿', '사업 템플릿', '과정을 만들 때 고르는 사업별 규칙 묶음이에요. 규칙마다 어느 문서의 몇 조항에서 왔는지 연결하고, 고칠 때마다 판(rev)을 남겨요.',
    '<button class="btn primary" type="button" id="t-new">새 템플릿</button>')}
    <section class="card" id="t-new-box" hidden>
      <form id="t-new-form"><fieldset class="formgroup"><legend>새 템플릿</legend><div class="grid2">
        <label class="fl"><span>id <em class="unit">영문 소문자·숫자·_</em></span><input name="id" required pattern="[a-z][a-z0-9_]{1,40}" placeholder="knewdeal_2027"></label>
        <label class="fl"><span>이름</span><input name="name" required maxlength="80" placeholder="K-뉴딜 아카데미 (2027)"></label>
        <label class="fl"><span>시작</span><select name="copy_from"><option value="">빈 템플릿</option>
          ${active.map((t) => `<option value="${esc(t.id)}">${esc(t.name)} 복사</option>`).join('')}</select></label></div>
        <div class="row mt"><button class="btn primary" type="submit">만들기</button><button class="btn" type="button" id="t-new-cancel">취소</button></div></fieldset></form></section>
    <div class="tgrid">${active.map(card).join('')}</div>
    ${archived.length ? `<details class="more mt"><summary>보관한 템플릿 ${archived.length}</summary><div class="tgrid">${archived.map(card).join('')}</div></details>` : ''}`;
  const box = $(el, '#t-new-box');
  $(el, '#t-new').onclick = () => { box.hidden = false; $(box, 'input').focus(); };
  $(el, '#t-new-cancel').onclick = () => { box.hidden = true; };
  $(el, '#t-new-form').onsubmit = (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    busy(e.submitter, async () => {
      const out = await api('/api/templates', { id: f.get('id'), name: f.get('name'), copy_from: f.get('copy_from') || null, author: operator() });
      toast('새 템플릿을 만들었어요');
      location.hash = `#/templates/${out.id}`;
    });
  };
}

// ── 상세 ──
function sourceTrace(t) {
  const by = Object.fromEntries(t.sources.map((s) => [s.id, []]));
  t.rules.forEach((r) => r.evidence.forEach((e) => { if (by[e.source_id]) by[e.source_id].push({ r, e }); }));
  return by;
}

function renderDetail(el, tab) {
  const s = ed.saved; const t = ed.draft; const b = s.brief;
  const back = `<nav class="tback"><a class="btn link sm" href="#/templates">${icon('chevron-left', 'sm')} 템플릿 목록</a></nav>`;
  const right = `<a class="btn" href="/api/templates/${esc(t.id)}/export" download>${icon('download', 'sm')} JSON 내보내기</a>
    <button class="btn" type="button" id="t-archive">${b.archived ? '보관 풀기' : '보관'}</button>`;
  const counts = { rules: t.rules.length, sources: t.sources.length, history: s.history.length, usage: s.usage.length };
  el.innerHTML = `${back}${screenHead(`템플릿 · ${t.id}`, t.name, `${esc(t.description || '')}`, right)}
    <div class="tmeta small">
      ${b.rev ? badge('calc', `rev ${b.rev}`) : badge('info', '기본 제공판(rev 0)')}
      ${b.archived ? badge('info', '보관됨 — 새 과정 목록에 안 보여요') : ''}
      ${t.as_of ? `<span>기준일 ${esc(t.as_of)}</span>` : ''}
      <span>규칙 확인 ${t.rules.filter((r) => r.verified).length}/${t.rules.length}</span>
      <span>근거 문서 ${t.sources.length} (1차 ${t.sources.filter((x) => x.grade === '1차').length})</span>
      ${b.updated_at ? `<span>마지막 저장 ${esc(b.updated_by || '이름 없음')} · ${fmtTime(b.updated_at)}</span>` : ''}</div>
    ${b.file_changed ? `<div class="tpending small">${icon('triangle-alert', 'sm')} 저장소의 기본판 파일(presets/${esc(t.id)}.json)이 rev ${b.rev} 저장 이후 바뀌었어요.
      지금 쓰이는 건 화면에서 저장한 rev ${b.rev}이고, 새 파일 내용은 가려져 있어요. <button class="btn link sm" type="button" id="t-filediff">파일 판과 비교</button></div>` : ''}
    ${checkBox(s.check)}
    <div class="tabs mt" role="group" aria-label="템플릿 보기">${TABS.map(([k, n, ic]) => `<a class="tab ${k === tab ? 'on' : ''}" href="#/templates/${esc(t.id)}/${k}" ${k === tab ? 'aria-current="page"' : ''}>
      ${icon(ic, 'sm')} ${n}${counts[k] != null ? ` <span class="muted">${counts[k]}</span>` : ''}</a>`).join('')}</div>
    <div id="t-body" class="mt">${{ rules: rulesTab, sources: sourcesTab, history: historyTab, usage: usageTab, info: infoTab }[tab]()}</div>
    ${ed.dirty ? `<form class="sticky-foot" id="t-save"><span class="small"><b>저장하지 않은 변경</b> — 저장하면 rev ${b.rev + 1}로 남아요</span>
      <input name="note" required minlength="2" maxlength="500" placeholder="바꾼 이유 (예: 2027 공고 제2027-12호 반영)" class="t-note" aria-label="바꾼 이유">
      <button class="btn" type="button" id="t-discard">변경 버리기</button><button class="btn primary" type="submit">저장</button></form>` : ''}`;
  wire(el, tab);
}

function checkBox(chk) {
  if (!chk.errors.length && !chk.warnings.length) return '';
  return `<details class="tcheck mt" ${chk.errors.length ? 'open' : ''}><summary>${icon('triangle-alert', 'sm')} 저장된 판 점검:
    ${chk.errors.length ? `오류 ${chk.errors.length} · ` : ''}확인할 것 ${chk.warnings.length}</summary>
    <ul class="small">${chk.errors.map((x) => `<li class="err">${esc(x)}</li>`).join('')}${chk.warnings.map((x) => `<li>${esc(x)}</li>`).join('')}</ul></details>`;
}

function rulesTab() {
  const t = ed.draft;
  const srcBy = Object.fromEntries(t.sources.map((s) => [s.id, s]));
  if (!t.rules.length) return emptyState('규칙이 없어요', '규칙을 추가하고 근거 문서와 연결하세요.', '<button class="btn primary" type="button" data-add-rule>규칙 추가</button>');
  return `<section class="card"><div class="row"><span class="small muted">행을 누르면 오른쪽에서 고칠 수 있어요. 근거 칩은 어느 문서의 어느 조항인지 보여 줘요.</span><span class="spacer"></span>
    <button class="btn sm" type="button" data-add-rule>${icon('plus', 'sm')} 규칙 추가</button></div>
    <div class="scroll"><table class="ttable"><thead><tr><th>규칙</th><th>등급·방식</th><th>조건</th><th>근거</th><th>확인</th></tr></thead><tbody>
    ${t.rules.map((r, i) => `<tr data-rule="${i}" tabindex="0"><td><b>${esc(r.item)}</b><div class="mono small muted">${esc(r.id)} · ${SCOPE[r.scope] || esc(r.scope)}</div></td>
      <td>${badge(GRADE_ST[r.grade], GRADE[r.grade])} <span class="small muted">${METHOD[r.method]}</span></td>
      <td class="small">${esc(condText(r.condition))}</td>
      <td>${r.evidence.length ? r.evidence.map((e) => { const s = srcBy[e.source_id]; return `<span class="echip ${s ? (s.grade === '1차' ? 'p1' : 'p2') : 'none'}" title="${esc(s ? s.title : '근거 문서와 연결 안 됨')}">
        ${s ? `${esc(s.grade)} · ${esc(srcLabel(s))}` : '연결 안 됨'}${e.location ? ` <em>${esc(shortLoc(e.location))}</em>` : ''}</span>`; }).join('') : '<span class="small err">근거 없음</span>'}</td>
      <td>${r.verified ? badge('pass', '확인됨') : badge('unverified', '미확인')}</td></tr>`).join('')}
    </tbody></table></div></section>`;
}
// 칩에는 번호(있으면)를 쓴다 — 같은 공고의 본문·서식처럼 제목 앞부분이 같은 문서를 구분하려고
const srcLabel = (s) => { const n = (s.number || '').replace(/^(고용노동부|과학기술정보통신부|산업통상부)\s*/, ''); const x = n || s.title; return x.length > 20 ? `${x.slice(0, 19)}…` : x; };
const shortLoc = (s) => { const p = s.split('>').pop().trim(); return p.length > 16 ? `${p.slice(0, 15)}…` : p; };

function sourcesTab() {
  const t = ed.draft; const by = sourceTrace(t);
  const add = `<button class="btn sm" type="button" data-add-src>${icon('plus', 'sm')} 근거 문서 추가</button>`;
  if (!t.sources.length) return emptyState('근거 문서가 없어요', '법령·고시·공고 원문을 먼저 등록하고 규칙과 연결하세요.', add.replace('btn sm', 'btn primary'));
  return `<div class="row"><span class="small muted">1차 = 법령·고시·공고 원문, 2차 = 안내·보도·전재. 규칙을 '확인됨'으로 두려면 1차 문서의 조항 근거가 있어야 해요.</span><span class="spacer"></span>${add}</div>
    <div class="slist">${t.sources.map((s, i) => `<section class="card scard" id="src-${esc(s.id)}">
      <div class="row"><span class="echip ${s.grade === '1차' ? 'p1' : 'p2'}">${esc(s.grade)} · ${esc(s.kind)}</span><b>${esc(s.title)}</b><span class="spacer"></span>
        <button class="btn sm" type="button" data-edit-src="${i}">${icon('pencil-line', 'sm')} 고치기</button></div>
      <dl class="sdl small">
        ${s.number ? `<div><dt>번호</dt><dd>${esc(s.number)}</dd></div>` : ''}${s.issuer ? `<div><dt>발행</dt><dd>${esc(s.issuer)}</dd></div>` : ''}
        ${s.issued ? `<div><dt>발행·시행일</dt><dd>${esc(s.issued)}</dd></div>` : ''}
        <div><dt>원문 확인</dt><dd>${s.checked_at ? esc(s.checked_at) : '<span class="err">기록 없음</span>'}</dd></div>
        <div><dt>원문</dt><dd>${safeUrl(s.url) ? `<a href="${esc(safeUrl(s.url))}" target="_blank" rel="noopener noreferrer">링크 ${icon('external-link', 'sm')}</a>` : ''}
          ${s.file ? ` <a href="/api/templates/files/${encodeURIComponent(s.file)}" target="_blank" rel="noopener">보관 파일 ${icon('file-text', 'sm')}</a>` : ''}
          ${!safeUrl(s.url) && !s.file ? '<span class="err">없음</span>' : ''}</dd></div></dl>
      ${s.note ? `<p class="small muted">${esc(s.note)}</p>` : ''}
      <details class="more" ${by[s.id].length ? '' : 'open'}><summary>이 문서를 인용하는 규칙 ${by[s.id].length}</summary>
        ${by[s.id].length ? `<ul class="plain small">${by[s.id].map(({ r, e }) => `<li><a href="#" data-goto-rule="${esc(r.id)}">${esc(r.item)}</a>
          <span class="muted">· ${esc(e.location || '위치 없음')}</span>${e.quote && e.quote !== s.title && !s.title.startsWith(e.quote) ? `<blockquote class="q"><span class="hl">${esc(e.quote)}</span></blockquote>` : ' <span class="small warn-text">원문 문장 미기록</span>'}</li>`).join('')}</ul>`
          : '<p class="small muted">아직 이 문서를 인용하는 규칙이 없어요.</p>'}</details></section>`).join('')}</div>`;
}

function historyTab() {
  const h = ed.saved.history;
  return `<section class="card"><p class="small muted">저장할 때마다 전체 내용을 새 판으로 남겨요. 지우거나 덮어쓰지 않아요.</p>
    <ol class="thist">${h.map((x, i) => `<li><div class="row"><b class="mono">rev ${x.rev}</b>
      ${x.archived ? badge('info', '보관') : ''}
      <span class="small muted">${esc(x.author || '이름 없음')}${x.created_at ? ` · ${fmtTime(x.created_at)}` : ''}</span><span class="spacer"></span>
      ${i < h.length - 1 || (x.rev > 0 && !h.some((y) => y.rev === 0)) ? `<button class="btn sm" type="button" data-diff="${x.rev}" data-prev="${i < h.length - 1 ? h[i + 1].rev : -1}">${icon('git-compare', 'sm')} 직전 판과 비교</button>` : ''}
      ${i > 0 ? `<button class="btn sm" type="button" data-restore="${x.rev}">이 판으로 되돌리기</button>` : ''}</div>
      <p class="small">${esc(x.note)}</p>${x.summary ? `<p class="small muted">${esc(x.summary)}</p>` : ''}</li>`).join('')}</ol></section>`;
}

function usageTab() {
  const u = ed.saved.usage; const cur = ed.saved.brief.rev;
  if (!u.length) return emptyState('이 템플릿을 쓰는 과정이 없어요', '운영자 콘솔에서 과정을 만들 때 이 템플릿을 고르면 여기에 나와요.');
  return `<section class="card"><p class="small muted">과정을 만들 때의 판을 기록해요. 공고 규정과 합치는 '규정 확인' 단계는 그때의 최신 판을 읽어요.</p>
    <div class="scroll"><table><thead><tr><th>과정</th><th>모드</th><th>만들 때 판</th><th>상태</th><th>마지막 수정</th></tr></thead><tbody>
    ${u.map((p) => `<tr><td><a href="${p.mode === 'demo' ? '/demo' : '/'}#/p/${esc(p.id)}/rules"><b>${esc(p.title)}</b></a></td><td class="small">${p.mode === 'demo' ? '둘러보기' : '실제'}</td>
      <td class="mono small">${p.rev == null ? '기록 전' : `rev ${p.rev}`}${p.rev != null && p.rev !== cur ? ` ${badge('warn', `지금 rev ${cur}`)}` : ''}</td>
      <td class="small">${esc(p.status)}</td><td class="small muted">${fmtTime(p.updated_at)}</td></tr>`).join('')}</tbody></table></div></section>`;
}

function infoTab() {
  const t = ed.draft;
  return `<section class="card"><form id="t-info"><div class="grid2">
    <label class="fl"><span>이름</span><input name="name" required maxlength="80" value="${esc(t.name)}"></label>
    <label class="fl"><span>기준일 <em class="unit">규칙을 원문과 마지막으로 맞춘 날</em></span><input name="as_of" type="date" value="${esc(t.as_of || '')}"></label></div>
    <label class="fl mt"><span>설명</span><textarea name="description" rows="3">${esc(t.description || '')}</textarea></label>
    <label class="fl mt"><span>출처 메모</span><textarea name="source_note" rows="2">${esc(t.source_note || '')}</textarea></label>
    <label class="row mt small"><input type="checkbox" name="verified" ${t.verified ? 'checked' : ''}> 템플릿 전체를 1차 출처로 확인함</label>
    <div class="row mt"><button class="btn primary" type="submit">변경에 넣기</button></div></form></section>`;
}

// ── 편집 서랍 ──
const opt = (pairs, v) => pairs.map(([k, n]) => `<option value="${esc(k)}" ${k === v ? 'selected' : ''}>${esc(n)}</option>`).join('');

function evRow(e, sources) {
  return `<fieldset class="evrow"><div class="grid2">
    <label class="fl"><span>근거 문서</span><select name="ev_source">${opt([['', '(연결 안 함)'], ...sources.map((s) => [s.id, `${s.grade} · ${s.title}`])], e.source_id || '')}</select></label>
    <label class="fl"><span>위치 <em class="unit">조항·장·별표</em></span><input name="ev_location" value="${esc(e.location || '')}" placeholder="제19조②"></label></div>
    <label class="fl"><span>원문 문장</span><textarea name="ev_quote" rows="2" placeholder="원문에서 그대로 옮긴 문장">${esc(e.quote || '')}</textarea></label>
    <input type="hidden" name="ev_url" value="${esc(e.url || '')}">
    <button class="btn link sm" type="button" data-ev-del>${icon('x', 'sm')} 이 근거 빼기</button></fieldset>`;
}

function openRule(i) {
  const t = ed.draft; const isNew = i == null;
  const r = isNew ? { id: nextRuleId(t), item: '', grade: 'required', method: 'compute', condition: { metric: 'total_hours', op: '>=', value: '', unit: '' },
    description: '', on_violation: '', scope: 'course', evidence: [], confidence: 0.5, verified: false, origin: 'preset' } : t.rules[i];
  const c = r.condition || { metric: 'total_hours', op: '>=', value: '', unit: '' };
  evidencePanel(`<form id="rule-form" class="tform">
    <p class="mono small muted">${esc(r.id)}</p>
    <label class="fl"><span>규칙</span><input name="item" required value="${esc(r.item)}" placeholder="총 훈련시간 400시간 이상"></label>
    <div class="grid2"><label class="fl"><span>등급</span><select name="grade">${opt(Object.entries(GRADE), r.grade)}</select></label>
      <label class="fl"><span>판정 방식</span><select name="method">${opt(Object.entries(METHOD), r.method)}</select></label>
      <label class="fl"><span>범위</span><select name="scope">${opt(Object.entries(SCOPE), r.scope)}</select></label></div>
    <fieldset class="formgroup mt" id="cond-box"><legend>조건 — '계산' 규칙만 검사 엔진이 편성표에서 계산해요</legend><div class="grid2">
      <label class="fl"><span>측정 항목</span><select name="metric">${opt(meta.metrics.map((m) => [m.id, m.label]), c.metric)}</select></label>
      <label class="fl"><span>비교</span><select name="op">${opt(meta.ops.map((o) => [o, o]), c.op)}</select></label>
      <label class="fl"><span>값 <em class="unit">범위는 400,600</em></span><input name="value" value="${esc(Array.isArray(c.value) ? c.value.join(',') : c.value)}"></label>
      <label class="fl"><span>단위</span><input name="unit" value="${esc(c.unit || '')}"></label></div></fieldset>
    <label class="fl mt"><span>설명 <em class="unit">해석·확인 필요 사항</em></span><textarea name="description" rows="2">${esc(r.description)}</textarea></label>
    <fieldset class="formgroup mt"><legend>근거</legend><div id="ev-list">${r.evidence.map((e) => evRow(e, t.sources)).join('')}</div>
      <button class="btn sm" type="button" id="ev-add">${icon('plus', 'sm')} 근거 추가</button></fieldset>
    <label class="row mt small"><input type="checkbox" name="verified" ${r.verified ? 'checked' : ''}> 1차 출처 원문과 대조해 확인함</label>
    <div class="row mt"><button class="btn primary" type="submit">${isNew ? '규칙 추가' : '변경에 넣기'}</button>
      ${isNew ? '' : '<button class="btn quiet" type="button" id="rule-del">이 규칙 삭제</button>'}</div></form>`, isNew ? '새 규칙' : '규칙 고치기');
  const f = document.getElementById('rule-form');
  const condBox = $(f, '#cond-box');
  const syncCond = () => { const on = f.method.value === 'compute'; condBox.hidden = !on; f.value.required = on; };
  f.method.onchange = syncCond; syncCond();
  const wireEv = () => $$(f, '[data-ev-del]').forEach((b) => { b.onclick = () => b.closest('.evrow').remove(); });
  $(f, '#ev-add').onclick = () => { $(f, '#ev-list').insertAdjacentHTML('beforeend', evRow({}, t.sources)); wireEv(); };
  wireEv();
  f.onsubmit = (e) => {
    e.preventDefault();
    const val = f.value.value.trim();
    const v = f.op.value === 'between' || f.op.value === 'in' ? val.split(',').map((x) => (isNaN(+x) ? x.trim() : +x)) : (val === '' || isNaN(+val) ? val : +val);
    const evidence = $$(f, '.evrow').map((row) => ({ source_id: $(row, '[name=ev_source]').value || null, location: $(row, '[name=ev_location]').value.trim(),
      quote: $(row, '[name=ev_quote]').value.trim(), url: $(row, '[name=ev_url]').value || null })).filter((x) => x.source_id || x.quote || x.location);
    const next = { ...r, item: f.item.value.trim(), grade: f.grade.value, method: f.method.value, scope: f.scope.value,
      condition: f.method.value === 'compute' ? { metric: f.metric.value, op: f.op.value, value: v, unit: f.unit.value.trim() } : null,
      description: f.description.value.trim(), evidence, verified: f.verified.checked };
    if (isNew) t.rules.push(next); else t.rules[i] = next;
    change('rules');
  };
  const del = $(f, '#rule-del');
  if (del) del.onclick = () => { t.rules.splice(i, 1); change('rules'); toast('규칙을 뺐어요. 저장해야 반영돼요.'); };
}

function nextRuleId(t) {
  let n = t.rules.length + 1;
  while (t.rules.some((r) => r.id === `${t.id}-${String(n).padStart(2, '0')}`)) n += 1;
  return `${t.id}-${String(n).padStart(2, '0')}`;
}

function openSource(i) {
  const t = ed.draft; const isNew = i == null;
  const s = isNew ? { id: '', title: '', kind: '고시', grade: '1차', issuer: '', number: '', issued: '', url: '', file: '', checked_at: '', note: '' } : t.sources[i];
  const used = isNew ? 0 : sourceTrace(t)[s.id].length;
  evidencePanel(`<form id="src-form" class="tform">
    <label class="fl"><span>id <em class="unit">${isNew ? '영문·숫자·_' : '연결된 규칙이 있으면 못 바꿔요'}</em></span><input name="id" required pattern="[A-Za-z0-9_]+" value="${esc(s.id)}" ${used ? 'readonly' : ''} placeholder="card_reg_2026_39"></label>
    <label class="fl"><span>문서 제목</span><input name="title" required value="${esc(s.title)}"></label>
    <div class="grid2"><label class="fl"><span>종류</span><select name="kind">${opt(meta.source_kinds.map((k) => [k, k]), s.kind)}</select></label>
      <label class="fl"><span>등급</span><select name="grade">${opt([['1차', '1차 — 원문'], ['2차', '2차 — 안내·보도']], s.grade)}</select></label>
      <label class="fl"><span>발행 기관</span><input name="issuer" value="${esc(s.issuer)}"></label>
      <label class="fl"><span>번호</span><input name="number" value="${esc(s.number)}" placeholder="고용노동부 고시 제2026-39호"></label>
      <label class="fl"><span>발행·시행일</span><input name="issued" type="date" value="${esc(s.issued)}"></label>
      <label class="fl"><span>원문 확인일</span><input name="checked_at" type="date" value="${esc(s.checked_at)}"></label></div>
    <label class="fl"><span>링크</span><input name="url" type="url" value="${esc(s.url)}" placeholder="https://"></label>
    <label class="fl"><span>보관 파일 <em class="unit">data/regulations/</em></span><select name="file">${opt([['', '(없음)'], ...meta.files.map((x) => [x, x])], s.file)}</select></label>
    <label class="fl"><span>메모</span><textarea name="note" rows="2">${esc(s.note)}</textarea></label>
    <div class="row mt"><button class="btn primary" type="submit">${isNew ? '문서 추가' : '변경에 넣기'}</button>
      ${!isNew ? `<button class="btn quiet" type="button" id="src-del" ${used ? `disabled title="이 문서를 인용하는 규칙 ${used}개를 먼저 바꿔 주세요"` : ''}>삭제</button>` : ''}</div></form>`, isNew ? '새 근거 문서' : '근거 문서 고치기');
  const f = document.getElementById('src-form');
  f.onsubmit = (e) => {
    e.preventDefault();
    const next = Object.fromEntries(['id', 'title', 'kind', 'grade', 'issuer', 'number', 'issued', 'checked_at', 'url', 'file', 'note'].map((k) => [k, f[k].value.trim()]));
    if (t.sources.some((x, j) => x.id === next.id && j !== i)) { toast(`이미 있는 id예요: ${next.id}`, 'bad'); return; }
    if (isNew) t.sources.push(next); else t.sources[i] = next;
    change('sources');
  };
  const del = $(f, '#src-del');
  if (del) del.onclick = () => { t.sources.splice(i, 1); change('sources'); };
}

async function showDiff(rev, prev) {
  const d = await api(`/api/templates/${encodeURIComponent(ed.id)}/diff?a=${prev}&b=${rev}`);
  const srcBy = Object.fromEntries(ed.draft.sources.map((x) => [x.id, x]));
  const FIELD = { item: '규칙', grade: '등급', method: '판정 방식', condition: '조건', description: '설명', on_violation: '위반 시', scope: '범위',
    evidence: '근거', confidence: '신뢰도', verified: '확인', title: '제목', kind: '종류', issuer: '발행', number: '번호', issued: '발행일',
    url: '링크', file: '보관 파일', checked_at: '원문 확인일', note: '메모', name: '이름', as_of: '기준일', source_note: '출처 메모' };
  const fv = (v, field) => {
    if (field === 'condition') return esc(v ? condText(v) : '(없음)');
    if (field === 'evidence') return (v || []).map((e) => esc(`${srcBy[e.source_id] ? srcLabel(srcBy[e.source_id]) : '연결 안 됨'} ${e.location || ''}`)).join('<br>') || '(없음)';
    if (field === 'grade') return esc(GRADE[v] || v);
    if (field === 'method') return esc(METHOD[v] || v);
    if (field === 'verified') return v ? '확인됨' : '미확인';
    return esc(typeof v === 'object' && v !== null ? JSON.stringify(v) : String(v ?? '') || '(비어 있음)');
  };
  const part = (name, x) => `${x.added.map((a) => `<li><span class="b pass">추가</span> ${name} ${esc(a.label)}</li>`).join('')}
    ${x.removed.map((a) => `<li><span class="b fail">삭제</span> ${name} ${esc(a.label)}</li>`).join('')}
    ${x.changed.map((c) => `<li><span class="b warn">수정</span> ${name} ${esc(c.label)}<ul class="dfield">${c.fields.map((f) => `<li><b>${FIELD[f.field] || esc(f.field)}</b>
      <del>${fv(f.before, f.field)}</del> → <ins>${fv(f.after, f.field)}</ins></li>`).join('')}</ul></li>`).join('')}`;
  evidencePanel(`<p class="small"><b>rev ${prev < 0 ? '(없음)' : prev} → rev ${rev}</b> · ${esc(d.summary)}</p>
    <ul class="plain tdiff">${d.meta.map((m) => `<li><span class="b warn">기본 정보</span> ${FIELD[m.field] || esc(m.field)}: <del>${fv(m.before, m.field)}</del> → <ins>${fv(m.after, m.field)}</ins></li>`).join('')}
    ${part('규칙', d.rules)}${part('근거 문서', d.sources)}</ul>`, '판 비교');
}

function change(tab) {
  ed.dirty = true;
  closeDrawer();
  const main = document.getElementById('main');
  renderDetail(main, tab);
}

function wire(el, tab) {
  $$(el, '[data-add-rule]').forEach((b) => { b.onclick = () => openRule(null); });
  $$(el, 'tr[data-rule]').forEach((tr) => {
    const go = () => openRule(+tr.dataset.rule);
    tr.onclick = go; tr.onkeydown = (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } };
  });
  $$(el, '[data-add-src]').forEach((b) => { b.onclick = () => openSource(null); });
  $$(el, '[data-edit-src]').forEach((b) => { b.onclick = () => openSource(+b.dataset.editSrc); });
  $$(el, '[data-goto-rule]').forEach((a) => { a.onclick = (e) => { e.preventDefault(); openRule(ed.draft.rules.findIndex((r) => r.id === a.dataset.gotoRule)); }; });
  $$(el, '[data-diff]').forEach((b) => { b.onclick = () => busy(b, () => showDiff(+b.dataset.diff, +b.dataset.prev)); });
  const fd = $(el, '#t-filediff');
  if (fd) fd.onclick = () => busy(fd, () => showDiff(ed.saved.brief.rev, 0));
  $$(el, '[data-restore]').forEach((b) => { b.onclick = () => busy(b, async () => {
    if (ed.dirty) { toast('저장하지 않은 변경이 있어요. 먼저 저장하거나 버린 뒤 되돌려 주세요.', 'bad'); return; }
    const body = await api(`/api/templates/${encodeURIComponent(ed.id)}/revisions/${b.dataset.restore}`);
    ed.draft = body; ed.dirty = true;
    renderDetail(el, 'rules');
    toast(`rev ${b.dataset.restore} 내용을 불러왔어요. 이유를 적고 저장하면 새 판으로 남아요.`);
  }); });
  const info = $(el, '#t-info');
  if (info) info.onsubmit = (e) => {
    e.preventDefault();
    Object.assign(ed.draft, { name: info.name.value.trim(), as_of: info.as_of.value || null, description: info.description.value.trim(),
      source_note: info.source_note.value.trim(), verified: info.verified.checked });
    change('info');
  };
  const save = $(el, '#t-save');
  if (save) {
    $(save, '#t-discard').onclick = () => busy(null, async () => { ed.dirty = false; await load(ed.id); renderDetail(el, tab); });
    save.onsubmit = (e) => {
      e.preventDefault();
      busy(e.submitter, async () => {
        try {
          const out = await api(`/api/templates/${encodeURIComponent(ed.id)}`, { template: ed.draft, base_rev: ed.saved.brief.rev, note: save.note.value.trim(), author: operator() }, 'PUT');
          toast(`rev ${out.rev}로 저장했어요 · ${out.summary}`);
          await load(ed.id);
          renderDetail(el, tab);
        } catch (err) {
          if (err.status === 409) {
            // 다른 사람이 먼저 저장: 내 변경은 그대로 두고 기준 판만 최신으로 바꾼 뒤, 그사이 바뀐 것을 보여 준다
            const from = ed.saved.brief.rev;
            const latest = await api(`/api/templates/${encodeURIComponent(ed.id)}`);
            ed.saved = latest;
            renderDetail(el, tab);
            await showDiff(latest.brief.rev, from);
            toast(`다른 사람이 rev ${latest.brief.rev}를 먼저 저장했어요. 오른쪽에서 바뀐 것을 확인한 뒤 다시 저장하면 내 변경이 그 위에 올라가요.`, 'bad');
            return;
          }
          if (err.status === 422 && err.detail?.errors) {
            evidencePanel(`<p class="err small">저장하지 못했어요. 아래를 고쳐 주세요.</p><ul class="small">${err.detail.errors.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>`, '저장 오류');
            return;
          }
          throw err;
        }
      });
    };
  }
  const arch = $(el, '#t-archive');
  if (arch) arch.onclick = () => {
    if (ed.dirty) { toast('저장하지 않은 변경이 있어요. 먼저 저장하거나 버려 주세요.', 'bad'); return; }
    const to = !ed.saved.brief.archived;
    evidencePanel(`<form id="arch-form" class="tform"><p class="small">${to ? '보관하면 새 과정을 만들 때 목록에서 빠져요. 이미 이 템플릿을 쓰는 과정은 그대로 읽어요.' : '보관을 풀면 새 과정 목록에 다시 나와요.'}</p>
      <label class="fl"><span>이유</span><input name="note" required minlength="2" placeholder="${to ? '2027 판으로 대체' : '다시 사용'}"></label>
      <div class="row mt"><button class="btn primary" type="submit">${to ? '보관' : '보관 풀기'}</button></div></form>`, to ? '템플릿 보관' : '보관 풀기');
    const f = document.getElementById('arch-form');
    f.onsubmit = (e) => { e.preventDefault(); busy(e.submitter, async () => {
      await api(`/api/templates/${encodeURIComponent(ed.id)}/archive`, { archived: to, note: f.note.value.trim(), author: operator() });
      closeDrawer(); await load(ed.id); renderDetail(el, tab); toast(to ? '보관했어요' : '보관을 풀었어요');
    }); };
  };
}

/** 저장하지 않은 변경이 있으면 다른 화면으로 가기 전에 묻는다 */
export function templatesDirty() { return !!(ed && ed.dirty); }
window.addEventListener('beforeunload', (e) => { if (templatesDirty()) { e.preventDefault(); e.returnValue = ''; } });
