import { api } from '../api.js';
import { $, $$, badge, busy, esc, evidencePanel, toast } from '../ui.js';
import { refresh } from './project.js';

const FIELDS = [
  ['course_name', '과정명', 'text', '게임 프로그래머 과정'],
  ['target_job', '목표 직무', 'text', '게임 클라이언트 프로그래머 (신입)'],
  ['total_hours', '총 훈련시간', 'number', '920'],
  ['months', '훈련 기간(개월)', 'number', '6'],
  ['days_per_week', '주당 훈련일', 'number', '5'],
  ['daily_hours', '1일 훈련시간', 'number', '8'],
  ['start_date', '개강일', 'date', ''],
  ['class_size', '정원(명)', 'number', '30'],
  ['job_code', '직종 코드', 'text', 'GM-02'],
  ['min_project_ratio', '최소 프로젝트 비율(0~1)', 'number', '0.3'],
  ['target', '훈련 대상', 'text', '만 34세 이하 미취업 청년'],
  ['non_major_ratio', '비전공자 예상 비율(%)', 'number', '60'],
  ['purpose', '교육 목적', 'text', '신입 취업'],
];
const ORIGIN = { base: '기본', condition: '조건 추천', operator: '운영자 추가' };
const eligBadge = (r) => (r.eligible === true ? badge('pass', '요건 맞음') : r.eligible === false ? badge('fail', '요건 밖')
  : r.eligibility_note ? badge('warn', '판단 보류') : '<span class="small muted">검사 전</span>');

export async function renderConditions(el, p) {
  const d = await api(`/api/projects/${p.id}/conditions/defaults`);
  const c = d.conditions || {};
  let roster = d.roster.map((x) => ({ ...x }));
  el.innerHTML = `
    <form id="f">
    <section class="card">
      <h2>③ 과정 조건</h2>
      <p class="muted small">숫자 조건은 코드가 실행 전에 점검해요. 공고 규정과 어긋나면 아래에 바로 표시돼요.</p>
      <div class="grid2">
        ${FIELDS.map(([k, t, type, ph]) => `<label class="fl"><span>${t}</span>
          <input name="${k}" type="${type}" ${type === 'number' ? 'step="any"' : ''} placeholder="${esc(ph)}" value="${esc(c[k] ?? '')}"
            ${['total_hours', 'months'].includes(k) ? 'required' : ''}></label>`).join('')}
        <label class="fl"><span>트랙</span><select name="track"><option value="">(없음)</option>
          ${d.tracks.map((t) => `<option ${t === c.track ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select></label>
        <label class="fl"><span>필수 포함 교과 (쉼표로 구분)</span><input name="required_subjects" value="${esc((c.required_subjects || []).join(', '))}" placeholder="C#, Unity"></label>
      </div>
    </section>
    <section class="card">
      <h2>설계 의도 <span class="small muted">c1b</span></h2>
      <p class="muted small">강사·운영자가 이 과정에서 가장 중요하게 여기는 것. 생성기는 규정 다음으로 이 의도를 따르고, 검증(페르소나·심사)에는 보여 주지 않아요(블라인드).</p>
      <textarea name="design_intent" placeholder="예: 비전공자도 따라오도록 기초를 앞에 두고, 프로젝트는 협약 기업 과제로 묶는다">${esc(c.design_intent || '')}</textarea>
    </section>
    <section class="card">
      <h2>평가 명단</h2>
      <p class="muted small">명단의 모든 페르소나가 같은 무게로 평가해요. 기준 ${d.threshold}점은 기본 4명으로 보정한 값이라 명단을 바꾸면 결과 해석에 주의하세요.</p>
      <div id="roster"></div>
      <div class="grid2" style="margin-top:10px">
        <input id="np-name" placeholder="추가할 페르소나 이름 (예: 고졸 게임 QA 경력자)" maxlength="40" aria-label="페르소나 이름">
        <input id="np-profile" placeholder="배경·경험·목표 한두 문장" maxlength="300" aria-label="페르소나 설명">
      </div>
      <div class="row" style="margin-top:8px"><button class="btn" type="button" id="np-add">명단에 추가</button>
        <button class="btn" type="button" id="suggest">조건에 맞는 페르소나 추천받기</button>
        <button class="btn" type="button" id="elig">대상 요건 검사</button>
        <span class="small muted">추천은 체크하기 전까지 평가에 쓰지 않아요. 요건 검사는 공고 훈련 대상에 드는지 표시만 해요(빼기는 운영자가).</span></div>
      <div class="grid2" style="margin-top:14px">
        <label class="fl"><span>페르소나별 반복 평가 횟수</span><input name="runs" type="number" min="1" max="5" value="${d.runs}"></label>
        <label class="fl"><span>학습자 축 합격 기준(평균 점수)</span><input name="threshold" type="number" step="0.1" min="1" max="5" value="${d.threshold}"></label>
      </div>
    </section>
    <section class="card">
      <div class="row"><button class="btn primary" id="save">조건 저장하고 점검하기</button><span class="small muted" id="msg"></span></div>
      <div id="pre" style="margin-top:12px">${p.data.preflight ? preflightHtml(p.data.preflight) : ''}</div>
      <div id="next" style="margin-top:12px"></div>
    </section>
    </form>`;

  const drawRoster = () => {
    $(el, '#roster').innerHTML = `<div class="scroll"><table><thead><tr><th>사용</th><th>이름</th><th>배경</th><th>출처</th><th>대상 요건</th><th></th></tr></thead><tbody>
      ${roster.map((r, i) => `<tr><td><input type="checkbox" data-i="${i}" ${r.status === 'active' ? 'checked' : ''} aria-label="${esc(r.name)} 사용"></td>
        <td>${esc(r.name)}</td><td class="small">${esc(r.profile)}</td><td class="small">${ORIGIN[r.origin] || r.origin}</td>
        <td class="small" title="${esc(r.eligibility_note || '')}">${eligBadge(r)}${r.eligibility_note ? `<div class="muted">${esc(r.eligibility_note)}</div>` : ''}</td>
        <td>${r.origin !== 'base' ? `<button class="btn link sm" type="button" data-del="${i}">빼기</button>` : ''}</td></tr>`).join('')}
      </tbody></table></div>`;
    $$(el, '#roster [data-i]').forEach((cb) => { cb.onchange = () => { roster[cb.dataset.i].status = cb.checked ? 'active' : 'inactive'; }; });
    $$(el, '#roster [data-del]').forEach((b) => { b.onclick = () => { roster.splice(Number(b.dataset.del), 1); drawRoster(); }; });
  };
  drawRoster();
  decoratePrefill(el, p, d);
  $(el, '#np-add').onclick = () => {
    const name = $(el, '#np-name').value.trim();
    const profile = $(el, '#np-profile').value.trim();
    if (!name || !profile) { toast('이름과 설명을 모두 적어 주세요', 'bad'); return; }
    roster.push({ id: `op_${Date.now().toString(36)}`, name, profile, origin: 'operator', status: 'active', eligible: null, eligibility_note: '' });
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
      $(el, '#next').innerHTML = blocked ? '' : `<p class="small">예상 AI 호출 ${est.total_calls}회 · 환산 비용 약 $${est.cost_usd} (${esc(est.basis)})${p.mode === 'demo' ? ' — 시연용은 실제 호출 없음' : ''}</p>
        <a class="btn primary" href="#/p/${p.id}/generate" style="margin-top:8px;display:inline-block">다음: ④ 생성·검증</a>`;
      toast('조건을 저장했어요');
    });
  };
}

function preflightHtml(items) {
  const cls = { fail: 'fail', warn: 'warn', info: 'info' };
  const txt = { fail: '불가', warn: '주의', info: '참고' };
  return `<h3 style="font-size:15px;margin-bottom:6px">실행 전 점검 <span class="b calc">계산</span></h3><ul class="plain">
    ${items.map((x) => `<li>${badge(cls[x.level], txt[x.level])} <b>${esc(x.item)}</b> <span class="small">${esc(x.detail)}</span></li>`).join('')}</ul>`;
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
  evidencePanel(`<h3>${esc(FIELD_LABEL[k] || k)} ${badge('calc', '서류에서 가져옴')}</h3>
    <p class="small muted">${esc(f.source)}</p>
    ${f.value !== null ? `<p class="small">채운 값 <b class="mono">${esc(asText(f.value))}</b></p>` : ''}
    ${f.constraint ? `<p class="small">서류의 조건 <b>${esc(f.constraint)}</b> — 값은 운영자가 정해요</p>` : ''}
    <blockquote>${esc(f.quote)}<div class="small muted">원문 일치 (코드 대조)</div></blockquote>`);
}

/** 서류에서 가져온 칸에 하이라이트·출처 배지·조건 힌트를 붙인다. 운영자가 값을 바꾸면 하이라이트가 꺼진다. */
function decoratePrefill(el, p, d) {
  const pf = d.prefill || {};
  const keys = Object.keys(pf);
  const head = el.querySelector('section.card p.muted');
  const box = document.createElement('div');
  box.className = 'prefill-note';
  const filled = keys.filter((k) => pf[k].value !== null).length;
  const hints = keys.length - filled;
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
    const label = input.closest('label') || input.closest('section');
    const tag = document.createElement('button');
    tag.type = 'button';
    tag.className = 'doc-tag';
    tag.textContent = f.value !== null ? '서류' : '서류 조건';
    tag.title = `${f.source}: ${f.quote}`;
    tag.onclick = (e) => { e.preventDefault(); showSource(k, f); };
    (label.querySelector('span') || label.querySelector('h2') || label).append(tag);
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
