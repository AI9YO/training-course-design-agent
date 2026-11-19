import { api } from '../api.js';
import { $, $$, badge, busy, esc, evidencePanel, icon, screenHead, src, toast } from '../ui.js';
import { refresh } from './project.js';

// [이름, 라벨, 형식, 예시, 단위]
const GROUPS = [
  ['기본', [
    ['course_name', '과정명', 'text', '게임 프로그래머 과정', ''],
    ['target_job', '목표 직무', 'text', '게임 클라이언트 프로그래머 (신입)', ''],
    ['job_code', '직종 코드', 'text', 'GM-02', ''],
  ]],
  ['기간', [
    ['total_hours', '총 훈련시간', 'number', '920', '시간'],
    ['months', '훈련 기간', 'number', '6', '개월'],
    ['days_per_week', '주당 훈련일', 'number', '5', '일'],
    ['daily_hours', '1일 훈련시간', 'number', '8', '시간'],
    ['start_date', '개강일', 'date', '', ''],
    ['min_project_ratio', '최소 프로젝트 비율', 'number', '0.3', '0~1'],
  ]],
  ['대상', [
    ['target', '훈련 대상', 'text', '만 34세 이하 미취업 청년', ''],
    ['non_major_ratio', '비전공자 예상 비율', 'number', '60', '%'],
    ['class_size', '정원', 'number', '30', '명'],
    ['purpose', '교육 목적', 'text', '신입 취업', ''],
  ]],
];
const ORIGIN = { base: '기본', condition: '조건 추천', operator: '운영자 추가' };
const SCOPE = [['cover', '커버 — 수료시킴'], ['support', '불가피 포함 — 대책 필요'], ['exclude', '선발에서 제외']];
const LEVEL = { 1: '기초 없음', 2: '입문', 3: '인접 경력', 4: '전공 기초', 5: '실무 경험' };
const eligBadge = (r) => (r.eligible === true ? badge('pass', '요건 맞음') : r.eligible === false ? badge('fail', '요건 밖')
  : r.eligibility_note ? badge('warn', '판단 보류') : badge('info', '요건 검사 전'));

const field = (c, [k, t, type, ph, unit]) => `<label class="fl"><span>${t}${unit ? ` <em class="unit">${esc(unit)}</em>` : ''}</span>
  <input name="${k}" type="${type}" ${type === 'number' ? 'step="any" inputmode="decimal"' : ''} placeholder="${esc(ph)}" value="${esc(c[k] ?? '')}"
    ${['total_hours', 'months'].includes(k) ? 'required' : ''}></label>`;

export async function renderConditions(el, p) {
  const d = await api(`/api/projects/${p.id}/conditions/defaults`);
  const c = d.conditions || {};
  let roster = d.roster.map((x) => ({ ...x }));
  el.innerHTML = `
    ${screenHead('3단계 · 조건·의도·명단', '과정 조건 정하기', '숫자 조건은 저장할 때 코드가 공고 규정과 대조해요. 잘못된 조건으로 비싸게 돌리지 않도록 실행 전에 점검과 예상 비용을 보여 줘요.')}
    <p class="small muted" id="prefill-anchor">입력할 값을 서류에서 찾아 미리 채웠어요.</p>
    <form id="f" class="cond-layout">
      <div class="cond-main">
        ${GROUPS.map(([name, fs]) => `<section class="card"><fieldset class="formgroup"><legend>${name}</legend>
          <div class="grid2">${fs.map((x) => field(c, x)).join('')}
          ${name === '기본' ? `<label class="fl"><span>트랙</span><select name="track"><option value="">(없음)</option>
            ${d.tracks.map((t) => `<option ${t === c.track ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select></label>
            <label class="fl"><span>필수 포함 교과 <em class="unit">쉼표로 구분</em></span><input name="required_subjects" value="${esc((c.required_subjects || []).join(', '))}" placeholder="C#, Unity"></label>` : ''}
          </div></fieldset></section>`).join('')}
        <section class="card"><fieldset class="formgroup"><legend>모집·관리</legend>
          <label class="fl"><span>모집·선발과 입과 준비</span>
            <textarea name="selection" placeholder="예: 기초 진단평가로 수준 확인, 입과 전 온라인 C# 기초 사전과정 20시간 이수 후 입과, 취업취약청년 우대 선발">${esc(c.selection || '')}</textarea></label>
          <label class="fl"><span>입과 때 모든 참여자가 갖추는 것 <em class="unit">쉼표로 구분</em></span>
            <input name="entry_knowledge" value="${esc((c.entry_knowledge || []).join(', '))}" placeholder="변수, 조건문, 반복문, 함수 기초, Git 기초"></label>
          <label class="fl"><span>학습 관리·중도이탈 방지</span>
            <textarea name="support_plan" placeholder="예: 주 2회 보충반(각 2시간), 튜터 1명당 8명, 주간 1:1 학습 점검, 결석 2회 시 상담">${esc(c.support_plan || '')}</textarea></label>
          <p class="small muted">편성표 밖의 운영 계획이에요. 학생 에이전트는 입과 준비를 거친 학생으로, 심사 에이전트는 모집·선발·관리 항목의 근거로 봐요. 실제로 운영할 내용만 적으세요.</p>
        </fieldset></section>
        <section class="card"><fieldset class="formgroup"><legend>의도</legend>
          <label class="fl"><span>설계 의도 </span>
            <textarea name="design_intent" placeholder="예: 비전공자도 따라오도록 기초를 앞에 두고, 프로젝트는 협약 기업 과제로 묶는다">${esc(c.design_intent || '')}</textarea></label>
          <p class="small muted">강사·운영자가 가장 중요하게 여기는 것. 생성기는 규정 다음으로 이 의도를 따르고, 검증(페르소나·심사)에는 보여 주지 않아요(블라인드).</p>
        </fieldset></section>
        <section class="card">
          <h2>${icon('users')}평가 명단</h2>
          <p class="muted small">준비도 높은 순이에요. <b>커버</b>는 이 과정이 수료시켜야 하는 학생이고, 전원 수료 가능해야 합격이에요. 수료시킬 수 없는 수준은 <b>선발에서 제외</b>하고 모집·선발 계획에 거를 방법을 적으세요. 어쩔 수 없이 받아야 하면 <b>불가피 포함</b>으로 두고 학습 관리 계획을 꼭 적어요.</p>
          <div id="roster" class="roster"></div>
          <div class="roster-add">
            <label class="fl"><span>추가할 페르소나 이름</span><input id="np-name" placeholder="예: 고졸 게임 QA 경력자" maxlength="40"></label>
            <label class="fl"><span>배경·경험·목표</span><input id="np-profile" placeholder="한두 문장" maxlength="300"></label>
            <button class="btn" type="button" id="np-add">${icon('plus', 'sm')}명단에 추가</button>
          </div>
          <div class="row roster-actions">
            <button class="btn" type="button" id="suggest">${icon('sparkles', 'sm')}조건에 맞는 페르소나 추천받기</button>
            <button class="btn" type="button" id="elig">${icon('list-checks', 'sm')}대상 요건 검사</button>
          </div>
          <p class="small muted">추천은 체크하기 전까지 평가에 쓰지 않아요. 요건 검사는 공고 훈련 대상에 드는지 표시만 해요(빼기는 운영자가).</p>
          <div class="grid2">
            <label class="fl"><span>페르소나별 반복 평가 <em class="unit">회</em></span><input name="runs" type="number" min="1" max="5" value="${d.runs}"></label>
            <label class="fl"><span>학습자 평균 합격 기준 <em class="unit">점 (기본 3.0)</em></span><input name="threshold" type="number" step="0.1" min="1" max="5" value="${d.threshold}"></label>
          </div>
        </section>
      </div>
      <aside class="cond-side">
        <section class="card">
          <h2>${icon('list-checks')}실행 전 점검</h2>
          <div id="pre">${p.data.preflight ? preflightHtml(p.data.preflight) : '<p class="small muted">저장하면 공고 규정과 대조한 결과와 예상 비용이 여기에 나와요.</p>'}</div>
          <div id="next"></div>
          <button class="btn primary cond-save" id="save">${icon('circle-check', 'sm')}조건 저장하고 점검하기</button>
          <span class="small muted" id="msg"></span>
        </section>
      </aside>
    </form>`;

  const drawRoster = () => {
    // 준비도 높은 순 (위가 전공자, 아래가 기초 없음) — 커버 기준선을 위에서 아래로 정한다
    roster.sort((a, b) => (b.level ?? 2) - (a.level ?? 2));
    $(el, '#roster').innerHTML = roster.map((r, i) => `<div class="rcard ${r.status === 'active' ? 'on' : ''} scope-${r.scope || 'cover'}">
      <label class="rhead"><input type="checkbox" data-i="${i}" ${r.status === 'active' ? 'checked' : ''} aria-label="${esc(r.name)} 평가에 사용">
        <b>${esc(r.name)}</b></label>
      <p class="small">${esc(r.profile)}</p>
      <div class="row rscope"><span class="b info">준비도 ${r.level ?? 2} · ${LEVEL[r.level ?? 2] || ''}</span>
        <select data-scope="${i}" aria-label="${esc(r.name)} 범위">${SCOPE.map(([v, t]) => `<option value="${v}" ${(r.scope || 'cover') === v ? 'selected' : ''}>${t}</option>`).join('')}</select></div>
      <div class="row rchips"><span class="b ${r.origin === 'base' ? 'info' : r.origin === 'operator' ? 'calc' : 'unverified'}">${ORIGIN[r.origin] || r.origin}</span>${eligBadge(r)}
        ${r.origin !== 'base' ? `<button class="btn link sm" type="button" data-del="${i}">${icon('x', 'sm')}빼기</button>` : ''}</div>
      ${r.eligibility_note ? `<p class="small muted">${esc(r.eligibility_note)}</p>` : ''}</div>`).join('');
    $$(el, '#roster [data-i]').forEach((cb) => { cb.onchange = () => { roster[cb.dataset.i].status = cb.checked ? 'active' : 'inactive'; cb.closest('.rcard').classList.toggle('on', cb.checked); }; });
    $$(el, '#roster [data-del]').forEach((b) => { b.onclick = () => { roster.splice(Number(b.dataset.del), 1); drawRoster(); }; });
    $$(el, '#roster [data-scope]').forEach((x) => { x.onchange = () => { roster[x.dataset.scope].scope = x.value; drawRoster(); }; });
  };
  drawRoster();
  decoratePrefill(el, p, d);
  $(el, '#np-add').onclick = () => {
    const name = $(el, '#np-name').value.trim();
    const profile = $(el, '#np-profile').value.trim();
    if (!name || !profile) { toast('이름과 설명을 모두 적어 주세요', 'bad'); return; }
    roster.push({ id: `op_${Date.now().toString(36)}`, name, profile, origin: 'operator', status: 'active', eligible: null, eligibility_note: '', level: 2, scope: 'cover' });
    $(el, '#np-name').value = ''; $(el, '#np-profile').value = '';
    drawRoster();
  };

  const readConditions = () => {
    const f = new FormData($(el, '#f'));
    const num = (k) => (f.get(k) === '' ? null : Number(f.get(k)));
    return {
      course_name: f.get('course_name'), target_job: f.get('target_job'), total_hours: num('total_hours'),
      months: num('months'), days_per_week: num('days_per_week') ?? 5, daily_hours: num('daily_hours') ?? 8,
      start_date: f.get('start_date') || null, class_size: num('class_size'), job_code: f.get('job_code') || null,
      min_project_ratio: num('min_project_ratio') ?? 0.3, target: f.get('target'), non_major_ratio: num('non_major_ratio') ?? 50,
      purpose: f.get('purpose'), track: f.get('track'),
      required_subjects: String(f.get('required_subjects') || '').split(',').map((s) => s.trim()).filter(Boolean),
      selection: f.get('selection') || '', support_plan: f.get('support_plan') || '',
      entry_knowledge: String(f.get('entry_knowledge') || '').split(',').map((s) => s.trim()).filter(Boolean),
      design_intent: f.get('design_intent'),
    };
  };
  $(el, '#suggest').onclick = (e) => busy(e.target, async () => {
    const c = readConditions();
    if (!c.total_hours || !c.months) throw new Error('총 훈련시간과 기간을 먼저 적어 주세요');
    const sg = await api(`/api/projects/${p.id}/personas/suggest`, { conditions: c, roster });
    roster = roster.concat(sg);
    drawRoster();
    toast(`추천 ${sg.length}명을 명단 아래에 넣었어요. 쓸 사람만 체크하세요.`);
  });

  $(el, '#elig').onclick = (e) => busy(e.target, async () => {
    const c = readConditions();
    if (!c.total_hours || !c.months) throw new Error('총 훈련시간과 기간을 먼저 적어 주세요');
    roster = await api(`/api/projects/${p.id}/personas/eligibility`, { conditions: c, roster });
    drawRoster();
    const out = roster.filter((r) => r.eligible === false).length;
    toast(out ? `요건 밖 ${out}명 — 실제 대상이 아니면 체크를 빼세요` : '검사했어요. 요건 밖으로 판단된 사람은 없어요', out ? 'bad' : undefined);
  });

  $(el, '#f').onsubmit = (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    const num = (k) => (f.get(k) === '' ? null : Number(f.get(k)));
    const conditions = readConditions();
    busy($(el, '#save'), async () => {
      const r = await api(`/api/projects/${p.id}/conditions`, { conditions, roster, runs: num('runs'), threshold: num('threshold') }, 'PUT');
      $(el, '#pre').innerHTML = preflightHtml(r.preflight);
      const blocked = r.preflight.some((x) => x.level === 'fail');
      const est = r.estimate;
      $(el, '#next').innerHTML = blocked ? '<p class="small err">불가 항목을 고쳐야 생성할 수 있어요.</p>' : `<div class="cond-est"><span class="k">${src('calc', '예상')}</span>
        <p class="small">AI 호출 ${est.total_calls}회 · 환산 비용 약 <b>$${est.cost_usd}</b></p><p class="small muted">${esc(est.basis)}${p.mode === 'demo' ? ' — 둘러보기는 실제 호출 없음' : ''}</p></div>
        <a class="btn primary" href="#/p/${p.id}/generate">다음: 4단계 생성·검증${icon('arrow-right', 'sm')}</a>`;
      toast('조건을 저장했어요');
    });
  };
}

function preflightHtml(items) {
  const cls = { fail: 'fail', warn: 'warn', info: 'info' };
  const txt = { fail: '불가', warn: '주의', info: '참고' };
  return `<p class="small muted pre-src">${src('calc', '코드 계산')} 공고 규정과 대조</p><ul class="plain pre-list">
    ${items.map((x) => `<li>${badge(cls[x.level], txt[x.level])} <b>${esc(x.item)}</b><span class="small">${esc(x.detail)}</span></li>`).join('')}</ul>`;
}

const FIELD_LABEL = {
  course_name: '과정명', target_job: '목표 직무', total_hours: '총 훈련시간', months: '훈련 기간', days_per_week: '주당 훈련일',
  daily_hours: '1일 훈련시간', start_date: '개강일', class_size: '정원', job_code: '직종 코드', min_project_ratio: '최소 프로젝트 비율',
  target: '훈련 대상', non_major_ratio: '비전공자 비율', purpose: '교육 목적', track: '트랙', required_subjects: '필수 포함 교과',
  design_intent: '설계 의도',
};

const asText = (v) => (Array.isArray(v) ? v.join(', ') : v === null || v === undefined ? '' : String(v));
const same = (a, b) => asText(a).replace(/\s+/g, '').toLowerCase() === asText(b).replace(/\s+/g, '').toLowerCase()
  || (a !== '' && b !== '' && !Number.isNaN(Number(a)) && Number(a) === Number(b));

function showSource(k, f) {
  evidencePanel(`<h3>${esc(FIELD_LABEL[k] || k)}</h3><p>${src('notice', '서류에서 가져옴')}</p>
    <p class="small muted">${esc(f.source)}</p>
    ${f.value !== null ? `<p class="small">채운 값 <b class="mono">${esc(asText(f.value))}</b></p>` : ''}
    ${f.constraint ? `<p class="small">서류의 조건 <b>${esc(f.constraint)}</b> — 값은 운영자가 정해요</p>` : ''}
    <blockquote>${esc(f.quote)}<div class="small muted">원문 일치 (코드 대조)</div></blockquote>`, '서류 근거');
}

/** 서류에서 가져온 칸에 하이라이트·출처 배지·조건 힌트를 붙인다. 운영자가 값을 바꾸면 하이라이트가 꺼진다. */
function decoratePrefill(el, p, d) {
  const pf = d.prefill || {};
  const keys = Object.keys(pf);
  const head = el.querySelector('#prefill-anchor');
  const box = document.createElement('div');
  box.className = 'prefill-note';
  const filled = keys.filter((k) => pf[k].value !== null).length;
  const hints = keys.length - filled;
  head.hidden = true;
  box.innerHTML = keys.length
    ? `<span class="small"><mark class="doc">노란 칸</mark>은 서류에서 가져온 값이에요(${filled}칸${hints ? `, 조건 ${hints}개` : ''}). 배지를 누르면 원문이 보여요. 값을 바꾸면 표시가 사라져요.</span>`
    : `<span class="small muted">${d.prefill_error ? `서류에서 칸을 찾지 못했어요: ${esc(d.prefill_error)}` : '서류에서 가져온 칸이 없어요.'}</span>`;
  const again = document.createElement('button');
  again.type = 'button';
  again.className = 'btn sm';
  again.textContent = '서류에서 다시 가져오기';
  again.disabled = !!p.job;
  again.title = '나중에 올린 기관 정보 서류까지 다시 읽어요 (AI 호출 1회)';
  again.onclick = () => busy(again, async () => { await api(`/api/projects/${p.id}/prefill`, {}); refresh(); });
  box.append(again);
  head.after(box);

  for (const k of keys) {
    const f = pf[k];
    const input = el.querySelector(`[name="${k}"]`);
    if (!input) continue;
    const label = input.closest('label') || input.closest('fieldset');
    const tag = document.createElement('button');
    tag.type = 'button';
    tag.className = 'doc-tag';
    tag.textContent = f.value !== null ? '서류' : '서류 조건';
    tag.title = `${f.source}: ${f.quote}`;
    tag.onclick = (e) => { e.preventDefault(); showSource(k, f); };
    (label.querySelector('span') || label.querySelector('legend') || label).append(tag);
    if (f.constraint) {
      const hint = document.createElement('span');
      hint.className = 'doc-hint small';
      hint.textContent = `서류: ${f.constraint}`;
      input.after(hint);
    }
    if (f.value !== null) {
      const mark = () => input.classList.toggle('from-doc', same(input.value, f.value));
      mark();
      input.addEventListener('input', mark);
      input.addEventListener('change', mark);
    }
  }
}
