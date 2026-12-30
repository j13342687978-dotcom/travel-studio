// 视频文字层。Python 先调 stage.setup(数据)，再对每一帧调 stage.seek(秒)，返回这一帧画面的指纹；
// 指纹和上一帧一样就不用重新截图，字不动的时候省一大半时间。
(() => {
  const root = document.getElementById('stage');
  const { at, n2, put, rise, pop, CARD, place, state } = Kit;
  let D, scenes = [], globals = [], ends = [], issues = state.issues, subs;
  state.host = root;

  // 字后面的暗影：从画面的上边或下边淡进来，盖过字就收，像加了一片渐变滤镜，看不出一块一块的
  const veil = (x) => `color-mix(in srgb, var(--shade) ${x}%, transparent)`;
  function band(box, y, h, fromTop) {
    const css = fromTop ? `top:0;height:${y + h + 330}px;background:linear-gradient(180deg, ${veil(36)} 0, ${veil(51)} ${y}px, ${veil(50)} ${y + h}px, ${veil(24)} ${y + h + 120}px, ${veil(8)} ${y + h + 230}px, transparent 100%)`
      : `top:${y - 300}px;height:${2220 - y}px;background:linear-gradient(180deg, transparent 0, ${veil(9)} 100px, ${veil(27)} 200px, ${veil(45)} 296px, ${veil(47)} ${h + 300}px, ${veil(38)} 100%)`;
    const q = el(`<div class="scrim" style="${css}"></div>`);
    box.appendChild(q);
    return q;
  }

  function build(s, i) {
    const R = el('<div class="scene"><div class="shades"></div></div>'), S = R.firstElementChild, f = [], a = s.s, z = s.fade ? s.e : null, hasSubs = D.subs.some((x) => !x.quiet && x.s >= s.s - 0.05 && x.s < s.e), light = s.layout !== 'split' && s.layout !== 'paper';
    root.appendChild(R);
    const low = hasSubs ? 1300 : 1420, stay = (n) => f.push(rise(n, a - 1, { y: 0, z }));  // 换场第一帧就在，不做进场
    if (light && (s.end || s.head)) S.appendChild(el('<div class="scrim mid"></div>'));
    if (!light) R.append(el(`<div class="under ${s.layout}"></div>`), el(`<div class="sheet ${s.layout}"></div>`));
    if (s.head) {
      const y = s.layout === 'split' ? 772 : s.layout === 'paper' ? 262 : 620;
      const h = el(`<div class="head ${light ? 'light' : ''}" style="top:${y}px">${s.step ? `<div class="no">${s.step}</div>` : ''}<div class="tx">${words(s.head)}</div></div>`);
      R.appendChild(h);
      const tx = h.querySelector('.tx'), room = s.step ? 868 : 960;
      if (!fitLine(tx, room, s.layout === 'paper' ? 72 : 62, 44)) issues.push(`✗第 ${i + 1} 场的小标题太长，会被切掉：${s.head}`);
      stay(h);
    }
    if (s.card) {
      const srcH = s.source || D.source ? 56 : 0;
      const box = s.layout === 'split' ? { x: 60, y: 882, w: 960, h: (hasSubs ? 1318 : 1500 - srcH) - 882 } : s.layout === 'paper' ? { x: 60, y: 392, w: 960, h: (hasSubs ? 1300 : 1490 - srcH) - 392 } : { x: 84, y: 742, w: 912, h: (hasSubs ? 1290 : 1400) - 742 };
      const [node, g] = CARD[s.card.type]({ ...s.card, times: s.card.times }, box);
      if (light) R.appendChild(el(`<div class="float" style="top:${box.y - 32}px;height:${box.h + 56}px"></div>`));
      R.appendChild(node);
      place(node, box, `第 ${i + 1} 场`, s.layout === 'paper' ? 1.62 : hasSubs ? 1.15 : 1.3, s.layout === 'paper' ? 1.6 : 1);
      f.push(...g);
    }
    if (s.source || (s.card && D.source)) {
      const q = el(`<div class="src ${light ? 'light' : ''}" style="top:${light ? 1470 : 1492}px">${words(s.source || D.source)}</div>`);
      R.appendChild(q);
      if (s.end) f.push(rise(q, a + 1.1, { y: 0 })); else stay(q);
    }
    // 标题还在的时候，这一场的地名条、大字先不出来
    const b0 = D.title && D.title.e > a + 0.01 && !s.card ? D.title.e : a;
    let floor = low;
    if (s.place) {
      const d = el(`<div class="place ${s.placePos || 'left'}"><b>${words(s.place)}</b>${s.note ? `<i>${words(s.note)}</i>` : ''}</div>`);
      R.appendChild(d);
      d.style.top = (s.placePos === 'top' ? 250 : low - d.offsetHeight) + 'px';
      if (s.placePos !== 'top') floor = low - d.offsetHeight - 56;
      if (d.offsetWidth > 960) issues.push(`✗第 ${i + 1} 场的地名条太宽，会被切掉：${s.place}`);
      if (light && s.placePos === 'top') f.push(rise(band(S, 250, d.offsetHeight, true), b0 + 0.04, { y: 0, z }));
      else if (light && !s.text) f.push(rise(band(S, low - d.offsetHeight, d.offsetHeight), b0 + 0.04, { y: 0, z }));
      f.push(rise(d, b0 + 0.1, { z }));
    }
    if (s.text) {
      const d = el(`<div class="caption">${words(s.text)}</div>`);
      R.appendChild(d);
      for (let px = 66; px >= 46 && d.offsetHeight > px * 1.38 * 2.2; px -= 4) d.style.fontSize = px + 'px';
      if (d.offsetHeight > 270) issues.push(`✗第 ${i + 1} 场画面中间的字太多，删到两行以内`);
      d.style.top = floor - d.offsetHeight + 'px';
      if (light) f.push(rise(band(S, floor - d.offsetHeight, low - floor + d.offsetHeight), b0 + 0.04, { y: 0, z }));
      f.push(rise(d, b0 + 0.12, { z }));
    }
    if (s.end) {
      const b = D.brand, logo = s.layout === 'paper' ? b.logo || b.logoOnDark : b.logoOnDark || b.logo;
      const d = el(`<div class="end ${light ? '' : 'paper'}">${s.end.lines.map((x) => `<div class="ln">${words(x)}</div>`).join('')}${s.end.cta ? `<div><div class="cta">${words(s.end.cta)}</div></div>` : ''}${b.name || logo ? `<div class="brand">${logo ? `<img src="${logo}">` : ''}${logo ? '' : esc(b.name)}${b.slogan ? `<div>${words(b.slogan)}</div>` : ''}${b.license ? `<small>${esc(b.credit || '')} ${esc(b.licenseLabel)}：${esc(b.license)}</small>` : ''}</div>` : ''}</div>`);
      R.appendChild(d);
      [...d.querySelectorAll('.ln')].forEach((x, k) => f.push(rise(x, a + 0.08 + k * 0.14)));
      const cta = d.querySelector('.cta'), br = d.querySelector('.brand');
      if (cta) f.push(pop(cta, a + 0.5));
      if (br) f.push(rise(br, a + 0.8));
      ends.push(() => { if (d.offsetTop + d.offsetHeight > 1450) issues.push('✗结尾那一场内容太多，压到平台按钮的位置了'); });
    }
    return { root: R, f };
  }

  async function setup(data) {
    D = data; root.innerHTML = ''; scenes = []; globals = []; ends = []; issues.length = 0; state.log = '';
    if (!(await fontsReady())) issues.push('字体没加载出来');
    const paperAt = (t) => { const s = D.scenes.find((x) => t < x.e - 1e-4) || D.scenes[D.scenes.length - 1]; return s.layout; };
    scenes = D.scenes.map(build);
    // 角上的标志和栏目：纸面上换深色
    const b = D.brand;
    const tip = el('<div class="scrim tip"></div>');
    const onDark = b.logoOnDark || b.logo, onPaper = b.logo || b.logoOnDark;  // 标志两个版本：实拍上用白的，纸面上用深的
    const mark = el(`<div id="mark">${onDark ? `<img src="${onDark}"><img src="${onPaper}">` : esc(b.name || '')}</div>`), col = el(`<div id="column">${esc(D.column)}</div>`), pics = [...mark.querySelectorAll('img')];
    if (b.name || onDark || D.column) root.appendChild(tip);
    if (b.name || onDark) root.appendChild(mark);
    if (D.column) root.appendChild(col);
    globals.push((t) => { const p = paperAt(t) === 'paper'; pics.forEach((x, k) => put(x, 'display', (k === 1) === p ? 'block' : 'none')); put(tip, 'visibility', p ? 'hidden' : 'visible'); put(mark, 'color', p ? 'var(--primary)' : '#fff'); put(col, 'background', p ? 'var(--primary)' : 'color-mix(in srgb, var(--dark) 64%, transparent)'); put(mark, 'textShadow', p ? 'none' : '0 0 22px rgba(4,14,20,.5), 0 1px 5px rgba(4,14,20,.55)'); });
    const total = D.scenes.find((s) => s.steps)?.steps;
    if (total) {
      const dots = el(`<div class="dots">${'<i><b></b></i>'.repeat(total)}</div>`);
      root.appendChild(dots);
      globals.push((t) => {
        const cur = D.scenes.find((s) => t < s.e - 1e-4) || D.scenes[D.scenes.length - 1];
        put(dots, 'visibility', cur.step ? 'visible' : 'hidden'); dots.classList.toggle('paper', cur.layout === 'paper'); state.log += cur.layout;
        D.scenes.filter((s) => s.step).forEach((s, i) => put(dots.children[i].firstElementChild, 'transform', `scaleX(${Math.round(at(t, s.s, s.e - s.s) * 40) / 40})`));
      });
    }
    if (D.title) {
      const T = D.title, wrap = el(`<div class="abs" style="inset:0"><div class="scrim title ${T.pos}"></div><div id="title">${T.kicker ? `<div class="kick"><span>${words(T.kicker)}</span></div>` : ''}${T.lines.map((x) => `<div class="ln">${bold(x)}</div>`).join('')}</div></div>`);
      root.appendChild(wrap);
      const box = wrap.querySelector('#title'), ln = [...box.querySelectorAll('.ln')];
      ln.forEach((x) => { if (!fitLine(x, 936, T.lines.length > 1 ? 156 : 176, 76)) issues.push(`✗标题太长，会被切掉：${x.textContent}`); });
      const px = ln.map((x) => parseFloat(x.style.fontSize));
      if (px.length === 2 && Math.max(...px) / Math.min(...px) > 1.45) ln[px.indexOf(Math.max(...px))].style.fontSize = Math.min(...px) * 1.45 + 'px';
      const h = box.offsetHeight, talk = D.subs.some((x) => !x.quiet && x.s < T.e);
      box.style.top = (T.pos === 'top' ? 260 : T.pos === 'center' ? 860 - h / 2 : (talk ? 1290 : 1400) - h) + 'px';
      // 第一帧就是完整封面，所以标题不做进场，只做退场
      globals.push((t) => { put(wrap, 'visibility', t < T.e - 1e-4 ? 'visible' : 'hidden'); put(wrap, 'opacity', String(n2(1 - at(t, T.e - 0.2, 0.2)))); });
    }
    subs = el('<div id="subs"><span></span></div>'); root.appendChild(subs);
    for (const x of D.subs) { subs.firstElementChild.textContent = x.text; subs.firstElementChild.style.fontSize = '50px'; const w = subs.firstElementChild.offsetWidth; x.px = w > 1010 ? Math.max(38, Math.floor((50 * 1010) / w)) : 50; if (w * (x.px / 50) > 1040) issues.push(`✗字幕太长，会被切掉：${x.text}`); }
    globals.push((t) => {
      const x = D.subs.find((q) => !q.quiet && t >= q.s - 1e-4 && t < q.e - 1e-4);
      put(subs, 'visibility', x ? 'visible' : 'hidden');
      if (!x) return;
      put(subs.firstElementChild, 'text', x.text); put(subs.firstElementChild, 'fontSize', x.px + 'px');
      const p = paperAt(t); subs.classList.toggle('paper', p === 'paper' || p === 'split'); state.log += p;
    });
    await Promise.all([...document.images].map((im) => im.decode().catch(() => issues.push('✗标志图片打不开'))));
    ends.forEach((g) => g());  // 标志图片读完，高度才量得准
    return issues;
  }

  function seek(t) {
    state.log = '';
    let k = D.scenes.findIndex((s) => t < s.e - 1e-4);
    if (k < 0) k = D.scenes.length - 1;
    scenes.forEach((s, i) => put(s.root, 'visibility', i === k ? 'visible' : 'hidden'));
    for (const f of scenes[k].f) f(t);
    for (const f of globals) f(t);
    const log = state.log;
    let h1 = 0xdeadbeef, h2 = 0x41c6ce57;
    for (let i = 0; i < log.length; i++) { const c = log.charCodeAt(i); h1 = Math.imul(h1 ^ c, 2654435761); h2 = Math.imul(h2 ^ c, 1597334677); }
    return k + ':' + (h1 >>> 0).toString(36) + (h2 >>> 0).toString(36);
  }

  // 每段字在哪、什么颜色、多大，用来查「字压在亮处看不清」
  function texts() {
    const out = [], w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) {
      const n = w.currentNode; if (!n.textContent.trim()) continue;
      const p = n.parentElement, c = getComputedStyle(p); if (c.visibility !== 'visible') continue;
      let o = 1; for (let q = p; q && q !== document.body; q = q.parentElement) o *= parseFloat(getComputedStyle(q).opacity);
      const r = document.createRange(); r.selectNodeContents(n); const b = r.getBoundingClientRect();
      if (o < 0.9 || b.width < 4 || b.bottom < 0 || b.top > 1920) continue;
      const cv = document.createElement('canvas').getContext('2d'); cv.fillStyle = c.color; cv.fillRect(0, 0, 1, 1); const d = cv.getImageData(0, 0, 1, 1).data;
      out.push({ text: n.textContent.trim().slice(0, 14), x: b.x, y: b.y, w: b.width, h: b.height, px: parseFloat(c.fontSize), weight: +c.fontWeight, rgb: [d[0], d[1], d[2]] });
    }
    return out;
  }
  const ghost = (on) => { document.documentElement.classList.toggle('ghost', on); };
  // 只把字藏起来，阴影和暗影留着：看不看得清，要连阴影一起算
  document.head.appendChild(el('<style>.ghost #stage * { color: transparent !important; } .ghost #stage .hi { background: none !important; }</style>'));
  window.stage = { setup, seek, texts, ghost };
})();
