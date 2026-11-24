/**
 * 둘러보기 안내 (demo 모드 전용): 실제로 돌린 과정 사본을 단계별로 따라가며
 * 그때 무엇이 문제였고(고민) 어떻게 바꿨는지(결정), 어느 브랜치 기능인지, 화면에서 무엇을 보면 되는지 보여 준다.
 * 내용은 data/tour/stages.json — GET /api/tour.
 */
import { api } from './api.js';
import { MODE } from './state.js';
import { esc, icon } from './ui.js';

let cache = null;

export async function loadTour() {
  if (MODE !== 'demo') return null;
  if (!cache) cache = api('/api/tour').catch(() => ({ stages: [] }));
  return cache;
}

/** 지금 주소에 맞는 단계: 주소가 같으면 그 단계, 아니면 같은 과정·같은 단계 화면(버전만 다름) */
function current(stages, hash) {
  const exact = stages.find((s) => s.href === hash);
  if (exact) return exact;
  const base = (h) => h.replace(/\/v\d+$/, '');
  return stages.find((s) => s.project_id && base(s.href) === base(hash)) || null;
}

const branchBadge = (b) => `<span class="tour-branch">${icon('git-compare', 'sm')}${esc(b)}</span>`;

/** 화면 위에 붙는 안내 카드 */
export async function tourNote(hash) {
  const t = await loadTour();
  if (!t || !t.stages.length) return '';
  const s = current(t.stages, hash);
  if (!s) return '';
  const prev = t.stages[s.no - 2];
  const next = t.stages[s.no];
  return `<aside class="card tour-note" aria-label="둘러보기 안내 ${s.no}단계">
    <div class="tour-head"><span class="eyebrow">둘러보기 ${s.no} / ${t.stages.length}</span>${branchBadge(s.branch)}</div>
    <h2>${esc(s.title)}</h2>
    <dl class="tour-dl">
      <div><dt>${icon('circle-help', 'sm')}고민</dt><dd>${esc(s.problem)}</dd></div>
      <div><dt>${icon('circle-check', 'sm')}결정</dt><dd>${esc(s.decision)}</dd></div>
      <div><dt>${icon('list-checks', 'sm')}이 화면에서 볼 것</dt><dd><ul>${s.look.map((x) => `<li>${esc(x)}</li>`).join('')}</ul></dd></div>
    </dl>
    <nav class="tour-nav" aria-label="둘러보기 이동">
      ${prev ? `<a class="btn sm" href="${esc(prev.href)}">${icon('chevron-left', 'sm')}${prev.no}. ${esc(prev.title)}</a>` : '<span></span>'}
      <a class="btn sm ghost" href="#/console">${icon('list-checks', 'sm')}전체 순서</a>
      ${next ? `<a class="btn sm primary" href="${esc(next.href)}">${next.no}. ${esc(next.title)}${icon('chevron-right', 'sm')}</a>` : '<span></span>'}
    </nav>
  </aside>`;
}

/** 둘러보기 첫 화면의 단계 목록 */
export async function tourList() {
  const t = await loadTour();
  if (!t || !t.stages.length) return '';
  return `<section class="card tour-list" aria-label="둘러보기 순서">
    <div class="tour-head"><span class="eyebrow">둘러보기 순서</span><span class="small muted">실제로 돌린 과정을 그대로 떠 둔 사본이에요. AI를 부르지 않아요.</span></div>
    <h2>지금까지의 고민과 기능을 단계별로 따라가기</h2>
    <ol class="tour-steps">${t.stages.map((s) => `<li><a href="${esc(s.href)}">
      <span class="tour-no">${s.no}</span>
      <span class="tour-body"><b>${esc(s.title)}</b><span class="small muted">${esc(s.problem)}</span>${branchBadge(s.branch)}</span></a></li>`).join('')}</ol>
  </section>`;
}
