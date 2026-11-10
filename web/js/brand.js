// 짜임 마크: 세로 3줄(날실=규정·공고, 쪽빛) × 가로 3줄(씨실=학습자 경험, 먹)이 번갈아 엮인 격자.
// 교차점 하나(2행 3열)만 실마리 노랑 = '근거로 확인된 지점'. docs/브랜딩_계획.md §3
// progress(0~1)만큼 줄이 엮여 채워진다(날실1→씨실1→날실2→…). 1이면 완성.
const P = [9, 16, 23];          // 줄 위치 (viewBox 32)
const W = 3.6;                  // 줄 두께
const GAP = 1.6;                // 엮임 틈(바탕색 테두리)
const ORDER = [['v', 0], ['h', 0], ['v', 1], ['h', 1], ['v', 2], ['h', 2]];

function line(x1, y1, x2, y2, color, gap) {
  return (gap ? `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="var(--brand-gap)" stroke-width="${W + GAP * 2}" stroke-linecap="round"/>` : '')
    + `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${color}" stroke-width="${W}" stroke-linecap="round"/>`;
}

export function markSvg({ size = 28, progress = 1, title = '짜임', cls = '' } = {}) {
  const woven = Math.round(Math.max(0, Math.min(1, progress)) * ORDER.length);
  const on = new Set(ORDER.slice(0, woven).map(([k, i]) => `${k}${i}`));
  const col = (k, i) => (on.has(`${k}${i}`) ? (k === 'v' ? 'var(--brand-indigo)' : 'var(--brand-ink)') : 'var(--brand-faint)');
  let s = '';
  P.forEach((y, i) => { s += line(4, y, 28, y, col('h', i), false); });           // 씨실(아래)
  P.forEach((x, i) => { s += line(x, 4, x, 28, col('v', i), true); });            // 날실(위)
  // 엮임: (행+열)이 짝수인 교차점은 씨실이 위로 지나간다
  P.forEach((y, r) => P.forEach((x, c) => {
    if ((r + c) % 2 === 0) s += line(x - 3.2, y, x + 3.2, y, col('h', r), true);
  }));
  const full = woven === ORDER.length;
  s += `<circle cx="${P[2]}" cy="${P[1]}" r="3.4" fill="${full ? 'var(--clue)' : 'var(--brand-faint)'}" stroke="var(--brand-gap)" stroke-width="${GAP}" class="mark-clue"/>`;
  return `<svg class="mark ${cls}" width="${size}" height="${size}" viewBox="0 0 32 32" role="img" aria-label="${title}"><title>${title}</title>${s}</svg>`;
}

export function wordmark(name = '짜임') {
  return `<span class="wordmark">${markSvg({ size: 26 })}<span class="wm-text">${name}</span></span>`;
}
