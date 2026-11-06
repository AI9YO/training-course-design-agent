// 학습 자료·서류 초안용 작은 마크다운 변환기. 입력은 AI가 쓴 글이므로 먼저 모두 이스케이프한다.
// 지원: ``` 코드 블록(언어 표시), # 제목, - 목록, 1. 번호 목록, **굵게**, `인라인 코드`, [확인 필요: …] 강조.
const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ESC[c]);

function inline(raw, opts) {
  // 인라인 코드 안은 다른 변환을 하지 않는다
  return raw.split(/(`[^`]+`)/).map((part) => {
    if (part.length > 1 && part.startsWith('`') && part.endsWith('`')) return `<code>${esc(part.slice(1, -1))}</code>`;
    let t = esc(part).replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>');
    if (opts.placeholders) t = t.replace(/\[확인 필요:([^\]]+)\]/g, '<mark class="ph">[확인 필요:$1]</mark>');
    return t;
  }).join('');
}

export function renderMarkdown(text, opts = {}) {
  const lines = String(text ?? '').replace(/\r\n?/g, '\n').split('\n');
  const out = [];
  let para = [];
  let list = null; // { tag, items }
  const flushPara = () => { if (para.length) { out.push(`<p>${para.join('<br>')}</p>`); para = []; } };
  const flushList = () => { if (list) { out.push(`<${list.tag}>${list.items.map((x) => `<li>${x}</li>`).join('')}</${list.tag}>`); list = null; } };
  const flush = () => { flushPara(); flushList(); };

  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i];
    const fence = line.match(/^\s*(`{3,}|~{3,})\s*([\w+#.-]*)\s*$/);
    if (fence) {
      flush();
      const body = [];
      i += 1;
      while (i < lines.length && !lines[i].trim().startsWith(fence[1])) { body.push(lines[i]); i += 1; }
      const lang = fence[2] ? ` data-lang="${esc(fence[2])}"` : '';
      out.push(`<pre class="code"${lang}><code>${esc(body.join('\n'))}</code></pre>`);
      continue;
    }
    const h = line.match(/^(#{1,6})\s+(.*)$/);
    if (h) { flush(); const lv = Math.min(h[1].length + 2, 6); out.push(`<h${lv}>${inline(h[2], opts)}</h${lv}>`); continue; }
    const ul = line.match(/^\s*[-*+]\s+(.*)$/);
    const ol = line.match(/^\s*\d+[.)]\s+(.*)$/);
    if (ul || ol) {
      flushPara();
      const tag = ul ? 'ul' : 'ol';
      if (!list || list.tag !== tag) { flushList(); list = { tag, items: [] }; }
      list.items.push(inline((ul || ol)[1], opts));
      continue;
    }
    if (!line.trim()) { flush(); continue; }
    flushList();
    para.push(inline(line.trim(), opts));
  }
  flush();
  return out.join('');
}
