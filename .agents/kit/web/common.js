// 视频和海报共用：转义、按词断行、字号自适应
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const seg = new Intl.Segmenter('zh-CN', { granularity: 'word' });
const STAR = /^\*\*[^*]+\*\*$/;  // 前后都有两个星号才算强调，没配对的原样留着，由出图后的检查报出来
// 一个词不拆到两行；标点跟着前一个词走；**重点** 变强调色
function words(s) {
  const parts = String(s ?? '').split(/(\*\*[^*]+\*\*|\n)/).filter((x) => x !== '');
  return parts.map((p) => {
    if (p === '\n') return '<br>';
    const hi = STAR.test(p), t = (hi ? p.slice(2, -2) : p).replace(/(\d) +(?=[\u4e00-\u9fff])/g, '$1\u00a0').replace(/([约第满共近月前]) +(?=\d)/g, '$1\u00a0'), out = [];
    const cut = t.split(/(有裁切|裁切|示意图|授权标记 ?[\w-]*|CC BY(?:-SA)? \d\.\d|CC0)/).flatMap((x, i) => (i % 2 ? [x] : [...seg.segment(x)].map((y) => y.segment)));
    for (const w of cut) {
      const last = out.length - 1;
      if (/^\u00a0+$/.test(w) && last >= 0) { out[last] += w; continue; }
      if (/^[\s]+$/.test(w)) { out.push(' '); continue; }
      const glue = (last >= 0 && /\u00a0$/.test(out[last])) || /^[，。！？；：、,.!?;:)）】」』》%％°～~\-—·]+$/.test(w) || (last >= 0 && /[（(【「『《¥$第]$/.test(out[last])) || (last >= 0 && /\d$/.test(out[last]) && /^[\u4e00-\u9fff]/.test(w) && w.length <= 2);
      if (glue && last >= 0 && out[last] !== ' ') out[last] += w; else out.push(w);
    }
    const h = out.map((w) => (w === ' ' ? ' ' : `<span class="w">${esc(w)}</span>`)).join('');
    return hi ? `<b class="hi">${h}</b>` : h;
  }).join('');
}
// 一句话按标点分成几小节，每一节尽量不拆行；**重点** 跨了标点也接得上
function clause(s) {
  const out = []; let hi = false, cur = '';
  for (const p of String(s ?? '').split(/(\*\*)/)) {
    if (p === '**') { hi = !hi; cur += p; continue; }
    p.split(/(?<=[，。！？；])/).forEach((x) => { cur += x; if (/[，。！？；]$/.test(x)) { out.push(hi ? cur + '**' : cur); cur = hi ? '**' : ''; } });
  }
  if (cur && cur !== '**') out.push(cur);
  return out.map((x) => `<span class="cl">${words(x)}</span>`).join('');
}
// 标题这种整行的字：不分词，**重点** 照样变强调色
const bold = (s) => String(s ?? '').split(/(\*\*[^*]+\*\*)/).map((p) => (STAR.test(p) ? `<b class="hi">${esc(p.slice(2, -2))}</b>` : esc(p))).join('');
const el = (html) => { const d = document.createElement('div'); d.innerHTML = html.trim(); return d.firstElementChild; };
// 单行字撑到给定宽度，字号不超过 max、不低于 min；放不下时返回 false
function fitLine(node, width, max, min) {
  node.style.fontSize = '100px';
  const w = node.scrollWidth || 1;
  const px = Math.min(max, Math.floor((width / w) * 100 * 2) / 2);
  node.style.fontSize = Math.max(px, min) + 'px';
  return px >= min;
}
async function fontsReady() {
  await Promise.all([document.fonts.load('900 60px "Kit Serif"', '旅行'), document.fonts.load('500 40px "Kit Sans"', '旅行'), document.fonts.load('800 40px "Kit Sans"', '旅行')]);
  await document.fonts.ready;
  return document.fonts.check('900 60px "Kit Serif"', '旅') && document.fonts.check('500 40px "Kit Sans"', '旅');
}
