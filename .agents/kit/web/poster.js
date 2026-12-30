// 海报排版。Python 调 kit.build(数据)，返回每张图的名字和发现的问题；文字全在 海报.json 里。
(() => {
  const { CARD, place, state } = Kit;
  let D, B, out, issues, cut, dims = {};
  const add = (html) => { const n = el(html); document.body.appendChild(n); return n; };
  const say = (x) => issues.push(x);
  const photo = (p, focus, low) => (p ? `<div class="ph" style="background-image:url('${p.uri}');background-position:${(focus?.[0] ?? 0.5) * 100}% ${(focus?.[1] ?? 0.5) * 100}%"></div>` : (D.slots || say('✗还有一处照片没放'), `<div class="ph empty${low ? ' under' : ''}"><span>把照片放进「素材」，再写上文件名</span></div>`));
  const slot = (k, name) => (B[k] ? null : D.slots ? `<span class="slot">待填：${name}</span>` : '');
  const mark = (light) => { const l = light ? B.logoOnDark || B.logo : B.logo || B.logoOnDark; return l ? `<img src="${l}" width="${dims[l]?.[0] || 400}" height="${dims[l]?.[1] || 120}">` : B.name ? esc(B.name) : slot('name', '标志或昵称'); };
  const qr = (note) => (B.qr ? `<div class="qr"><img src="${B.qr}">${words(note || B.qrNote || '扫码查看')}</div>` : D.slots ? `<div class="qr"><div class="no">待填：二维码</div>${words(note || B.qrNote || '扫码查看')}</div>` : '');
  const fit = (n, w, max, min, what) => { if (!fitLine(n, w, max, min)) say(`✗${what}太长，会被切掉：${n.textContent}`); };
  const lines = (t) => (Array.isArray(t) ? t : [t]).filter(Boolean);
  const titles = (node, w, max, min) => { const l = [...node.querySelectorAll('.big')]; l.forEach((x) => fit(x, w, max, min, '标题')); const px = l.map((x) => parseFloat(x.style.fontSize)); if (px.length === 2) { const lo = Math.min(...px); l.forEach((x, i) => { if (px[i] > lo * 1.4) x.style.fontSize = lo * 1.4 + 'px'; }); } };
  const final = (f) => f.forEach((g) => g(1e6));
  const isNum = (v) => typeof v === 'number' || /^[\d,]+(\.\d+)?$/.test(String(v ?? '').trim());
  const money = (v) => (typeof v === 'number' ? v.toLocaleString('en-US') : String(v));
  function card(host, data, box, no, big, loose, drop) {
    state.host = host;
    const rows = data.rows || data.stops || [], [node, f] = CARD[data.type]({ ...data, times: rows.map((_, i) => i) }, box);
    host.appendChild(node); final(f); place(node, box, no, big, loose, drop); return node;
  }

  // 大图上的字：英文小标、宋体大标题、一条细线。攻略、节日、封面共用
  const veil = '<div class="veil t"></div><div class="veil b"></div>', latin = (d) => lines(d.en).map(esc).join('<br>');
  const logo = (cls) => { const m = mark(true); return m ? `<div class="lg ${cls}">${m}</div>` : ''; };
  const OUTLINE = '<svg class="nol" width="0" height="0"><filter id="nol" x="-2%" y="-10%" width="104%" height="120%"><feMorphology in="SourceAlpha" operator="dilate" radius="1.500" result="a"/><feComposite in="a" in2="SourceAlpha" operator="out" result="b"/><feFlood flood-color="#fff"/><feComposite in2="b" operator="in"/></filter></svg>';
  const TICK = '<svg class="tick" viewBox="0 0 44 44"><path d="M36.500 12.500A18 18 0 1 0 40 22" fill="none" stroke="currentColor" stroke-width="3.200" stroke-linecap="round"/><path d="M13.500 21.500l8 8L39 9.500" fill="none" stroke="currentColor" stroke-width="3.600" stroke-linecap="round" stroke-linejoin="round"/></svg>';

  // 照片放进比它宽得多的框：没写 focus 的竖照片取偏上那一段，免得切掉楼顶和人头；裁得太狠的记下来提醒
  const crop = (p, shape) => { const f = p.photo; if (!f?.w || p.focus) return p.focus; const a = f.w / f.h; if (Math.min(a / shape, shape / a) < 0.5) cut.push(p.t || p.head || '有一张'); return f.h > f.w * 1.15 ? [0.5, 0.2] : undefined; };
  // 标题压在人、楼、树这些花的地方，字和画面都看不清；有更干净的另一半就说出来
  const quiet = (n, p, focus, els, name, way = '挪一下 focus，或者换一张这里干净的照片') => {
    if (D.slots) return; // 界线照二十来张照片量过：雪地沙纹上的小字到 32，压在楼和人上的从 35 起；大字各是 21 和 25
    const size = (x) => Math.max(...[x, ...x.querySelectorAll('*')].map((y) => ([...y.childNodes].some((c) => c.nodeType === 3 && c.textContent.trim()) ? parseFloat(getComputedStyle(y).fontSize) : 0))), line = (x) => { const px = size(x); return px >= 60 && !x.closest('.nprice') ? 23 : px >= 36 ? 29 : 34; };  // 价格另有一道「看不清就不让出」，这里放宽
    const hit = els.filter(Boolean).map((x) => [Tone.busy(n, p, focus, [x]) / line(x), x]).filter(([b]) => b > 1).sort((a, b) => b[0] - a[0]);
    if (hit.length) say(`${name}里${hit.slice(0, 3).map(([, x]) => (x.tagName === 'svg' ? '路线小图' : `「${(x.textContent.trim() || '标志').slice(0, 12)}」`)).join('、')}压在画面花的地方（人、楼、树或灯光），${way}`);
  };
  // 照片裁成这个比例以后，真正用到的那一块够不够大
  const crisp = (p, W, H, name) => { if (!p?.w || D.slots) return; const s = Math.max(W / p.w, H / p.h); if (s > 1.4 && Math.min(p.w, p.h) >= 1080) say(`${name}：照片裁完只用到 ${Math.round(W / s)}×${Math.round(H / s)}，放大会糊，换一张${H > W ? '竖的' : ''}大的`); };

  const T = {
    // 攻略套图：封面是一张大图，后面每页一张白色圆角纸，讲一件事
    guide(d) {
      const total = d.pages.length + (d.cover === false ? 0 : 1), w3 = lines(d.words).slice(0, 3);
      if (d.cover !== false) {
        const n = add(`<div class="poster air gc">${photo(d.photo, d.focus)}${veil}${logo('mid')}<div class="tt">${lines(d.title).map((x) => `<div class="big">${bold(x)}</div>`).join('')}</div><div class="rule"></div>${w3.length ? `<div class="w3" aria-hidden="true">${w3.map((x) => `<span>· ${esc(x)}</span>`).join('')}</div>` : ''}<div class="ms">${d.kicker ? `<b>${words(d.kicker)}</b>` : ''}${d.sub ? `<div>${words(d.sub)}</div>` : ''}${d.badge ? `<em>${words(d.badge)}</em>` : ''}</div>${d.big ? `${OUTLINE}<div class="outl" aria-hidden="true">${esc(d.big)}</div>` : ''}<div class="btm"><span data-fine>${d.source ? words(d.source) : ''}</span><span class="pg">1 / ${total}</span></div></div>`), at = (q) => n.querySelector(q);
        titles(n, 984, 176, 84);
        const t = at('.tt'); t.style.top = at('.lg') ? '112px' : '64px'; const y = t.offsetTop + t.offsetHeight + 14; at('.rule').style.top = y + 'px'; if (w3.length) at('.w3').style.top = y + 16 + 'px'; at('.ms').style.top = y + (w3.length ? 82 : 34) + 'px';
        if (d.big) fitLine(at('.outl'), 984, 190, 60);
        const heads = [at('.lg'), ...n.querySelectorAll('.tt .big'), at('.ms')];
        Tone.paint(n, at('.veil.t'), d.photo, d.focus, heads, { need: 1.95, pad: 180 }); Tone.paint(n, at('.veil.b'), d.photo, d.focus, [at('.outl'), at('.btm')], { side: 'bottom', need: 2.3, pad: 160 });
        crisp(d.photo, 1080, 1440, '封面'); quiet(n, d.photo, d.focus, heads, '封面'); out.push({ name: '01_封面', node: n });
      }
      const made = [];
      d.pages.forEach((p, i) => {
        const has = p.photo !== undefined, no = i + 1 + (d.cover === false ? 0 : 1), n = add(`<div class="poster air gp"><div class="bgp">${photo(d.photo, d.focus)}</div><div class="sheet"></div>${has ? `<div class="top">${photo(p.photo, crop(p, 2.2))}</div>` : ''}<div class="h" style="top:${has ? 412 : 62}px"><div class="no">${i + 1}</div><div class="tx">${words(p.head)}</div></div><div class="btm"><span data-fine>${words(p.source || d.source || '')}</span><span class="pg">${no} / ${total}</span></div></div>`);
        fit(n.querySelector('.h .tx'), 860, 70, 44, '小标题');
        const y = has ? 528 : 172, h = 1440 - y - 126;
        if (p.card) {
          const c = card(n, p.card, { x: 70, y, w: 940, h }, `第 ${i + 1} 页`, has ? 1.35 : 1.62, has ? 1 : 1.4, 0);
          made.push({ n, c, y, h, has });
        }
        out.push({ name: `${String(no).padStart(2, '0')}_${p.head}`, node: n });
      });
      // 每一页的照片一样高、标题在同一个位置，连着滑才不会上下跳：照最挤的那一页定，别的页把行距撑开
      const spare = (m) => m.h - m.c.scrollHeight, grow = Math.max(0, Math.min(200, ...made.filter((m) => m.has).map((m) => spare(m) - 40)));
      for (const m of made) {
        const up = m.has ? grow : 0; let rest = spare(m) - up;
        if (m.has) { m.n.querySelector('.top').style.height = 336 + up + 'px'; m.n.querySelector('.h').style.top = 412 + up + 'px'; }
        if (m.c.classList.contains('ways') && rest > 110) { const px = parseFloat(getComputedStyle(m.c).fontSize); m.c.style.setProperty('--row', 2.5 + Math.min(1.3, (rest * 0.62) / m.c.children.length / px) + 'em'); rest = spare(m) - up; }
        m.c.style.top = m.y + up + Math.min(m.has ? 56 : 60, Math.max(0, rest / 2)) + 'px';
      }
      if (!D.slots && d.pages.some((p) => p.photo) && d.pages.some((p) => p.photo === undefined)) say(`第 ${d.pages.map((p, i) => (p.photo === undefined ? i + 1 : 0)).filter(Boolean).join('、')} 页没有照片，和别的页放在一起会断档，配一张横的照片`);
    },

    // 节日、活动：整幅画面，字越少越好
    festival(d) {
      const H = D.size === '3:4' ? 1440 : 1920, v = d.layout === 'vertical', up = d.layout !== 'bottom', q = d.qr ? qr() : '', name = mark(true), has = B.credit || B.license || B.phone;
      // 竖排的日期：12.22 写成 12月22日，两位数字并成一格，不会一个个摞起来
      const stand = (t) => {
        let x = String(t).trim(); const bare = x.replace(/\d{4}\s*(?:[.\/-]|年)\s*(?=\d)/g, ''); if (bare !== x && !D.slots) say('竖排的日期不画年份，图上只有几月几日'); x = bare;
        x = x.replace(/^(\d{1,2})-(\d{1,2})$/, '$1.$2').replace(/(\d{1,2})[.\/](\d{1,2})/g, '$1月$2日').replace(/\s*[-–—~～]+\s*/g, '至').replace(/(日至\d{1,2})(?![月日\d])/g, '$1日').replace(/\s+/g, '　');
        return esc(x).replace(/\d+/g, (m) => (m.length < 3 ? `<span class="tcy">${m}</span>` : m));
      };
      const n = add(`<div class="poster air fe" style="height:${H}px">${photo(d.photo, d.focus, up)}<div class="veil ${up ? 't' : 'b tall'}"></div><div class="veil b foot"></div>${v ? `<div class="vert"><div class="big">${bold(lines(d.title).join(''))}</div>${d.lines?.length || d.date ? `<div class="v2">${d.date ? `<div>${stand(d.date)}</div>` : ''}${(d.lines || []).map((x) => `<div>${bold(x)}</div>`).join('')}</div>` : ''}</div>` : `<div class="copy">${d.en ? `<div class="en" aria-hidden="true">${latin(d)}</div>` : ''}${lines(d.title).map((x) => `<div class="big">${bold(x)}</div>`).join('')}${d.date || d.lines?.length ? '<div class="hr"></div>' : ''}${d.date ? `<div class="date">${bold(d.date)}</div>` : ''}${(d.lines || []).map((x) => `<div class="ln">${words(x)}</div>`).join('')}</div>`}<div class="low ${q ? '' : 'mid'}"><div>${name ? `<div class="lg">${name}</div>` : ''}${B.slogan ? `<div>${esc(B.slogan)}</div>` : ''}${has ? `<small>${[esc(B.credit), ...[B.license && `${B.licenseLabel}：${B.license}`, B.phone].filter(Boolean).map((x) => `<span class="w">${esc(x)}</span>`)].filter(Boolean).join('　')}</small>` : ''}${d.source ? `<small data-fine>${esc(d.source)}</small>` : ''}</div>${q}</div></div>`), at = (x) => n.querySelector(x);
      let heads;
      if (v) {
        const t = at('.vert .big'), c = [...t.textContent].length;
        t.style.fontSize = Math.min(240, (H * 0.52 - 210) / c / 1.06) + 'px'; heads = [at('.vert')];  // 不超过上半截，免得压到下面的人
        if (c > 6) say(`✗竖排标题有 ${c} 个字，太长了不好看，留 6 个字以内，或者 layout 改成 top`);
        if (d.en && !D.slots) say('竖排的节日图不画英文，en 没有画上。想要英文就把 layout 改成 top');
      } else {
        titles(n, 920, 250, 90); const e = at('.en'), c = at('.copy'); if (e) fitLine(e, 900, 92, 34);
        c.style.top = (up ? H * 0.1 : H - 400 - c.offsetHeight) + 'px'; heads = [...c.children].filter((x) => x.className !== 'hr');
      }
      Tone.paint(n, at(up ? '.veil.t' : '.veil.tall'), d.photo, d.focus, heads, { side: up ? 'top' : 'bottom', need: 1.85, pad: v ? Math.max(150, Math.min(460, H * 0.62 - Tone.box(n, heads)[3])) : 260 }); Tone.paint(n, at('.veil.foot'), d.photo, d.focus, [at('.low > div')], { side: 'bottom', need: 2.4, pad: 160, max: 0.78, floor: 0.7 });
      crisp(d.photo, 1080, H, '节日海报'); quiet(n, d.photo, d.focus, v ? [...n.querySelectorAll('.vert > div')] : heads, '节日海报', d.layout === 'bottom' ? '人和景在下半截的照片，layout 改成 top；或者换一张下半截空着的' : '挪一下 focus，或者换一张天空留得多的照片');
      const count = text(lines(d.title).join('') + (d.lines || []).join(''));
      if (count > 34) say(`节日海报字越少越好，现在有 ${count} 个字，建议 30 个以内`);
      out.push({ name: '节日海报', node: n });
    },

    // 封面几种比例，加图文页
    social(d) {
      const SIZE = { '9:16': [1080, 1920, '竖版'], '3:4': [1080, 1440, '3比4'], '1:1': [1080, 1080, '方版'], '4:3': [1280, 960, '4比3'], '2.35:1': [1410, 600, '公众号头图'] };
      for (const r of d.covers || ['9:16', '3:4']) {
        if (!SIZE[r]) { say(`封面比例 ${r} 不认识，能写 ${Object.keys(SIZE).join('、')}`); continue; }
        const [w, h, name] = SIZE[r], wide = w > h, pad = wide ? 70 : 54, low = d.pos === 'bottom', m = mark(true);
        if (d.edition === '画报') {
          Journal.cover(d, { add, say, photo, lines, mark, B }, out, { w, h, name, low });
          continue;
        }
        const n = add(`<div class="poster air cv ${low ? 'low' : ''}" style="width:${w}px;height:${h}px">${photo(d.photo, d.focus)}<div class="veil ${low ? 'b tall' : 't'}"></div>${low ? '' : '<div class="veil b"></div>'}<div class="copy" style="left:${pad}px;width:${w - pad * 2}px">${d.en && r !== '2.35:1' ? `<div class="en" aria-hidden="true">${latin(d)}</div>` : ''}${lines(d.title).map((x) => `<div class="big">${bold(x)}</div>`).join('')}${d.kicker ? `<div class="kk">${clause(d.kicker)}</div>` : ''}</div>${m ? `<div class="lg ft">${m}</div>` : ''}${d.column ? `<div class="col">${words(d.column)}</div>` : ''}</div>`);
        const c = n.querySelector('.copy'), v = n.querySelector('.veil'), en = n.querySelector('.en'); if (en) fitLine(en, w - pad * 2, wide ? 96 : 116, 40);
        titles(c, w - pad * 2, r === '9:16' ? 190 : r === '3:4' ? 184 : r === '1:1' ? 164 : r === '4:3' ? 158 : 146, 60);
        // 竖版封面在平台主页会被裁成 3:4 显示，字和昵称都放在中间那一块里
        const top = r === '9:16' ? 300 : wide ? 60 : 56, foot = r === '9:16' ? 290 : wide ? 44 : 52, y = low ? h - foot - 70 - c.offsetHeight : top; c.style.top = y + 'px';
        n.querySelectorAll('.ft,.col').forEach((x) => { x.style.bottom = foot + 'px'; x.style[x.classList.contains('col') ? 'right' : 'left'] = pad + 'px'; });
        const heads = [...c.children]; Tone.paint(n, v, d.photo, d.focus, heads, { side: low ? 'bottom' : 'top', need: 1.95, pad: wide ? 120 : 200 });
        if (!low) Tone.paint(n, n.querySelector('.veil.b'), d.photo, d.focus, [n.querySelector('.ft')], { side: 'bottom', need: 2.2, pad: 130 });
        crisp(d.photo, w, h, `${name}封面`); quiet(n, d.photo, d.focus, heads, `${name}封面`, r === '2.35:1' ? 'focus 第二个数往 0 或者 1 调，露出一块干净的' : low ? '挪一下 focus，或者 pos 改成 top' : '挪一下 focus，或者 pos 改成 bottom');
        if (y < 40 || c.offsetHeight > h - top - foot - 80) say(`✗${name}封面放不下这么多字，标题少写一行`);
        out.push({ name: `封面_${name}`, node: n });
      }
      const total = (d.pages || []).length;
      (d.pages || []).forEach((p, i) => {
        if (d.edition === '画报' && !p.card) {
          Journal.article(d,p,i,total,{add,say,photo,mark},out);
          return;
        }
        const n = add(`<div class="poster air sp ${p.card ? 'cd' : ''}"><div class="bgp soft">${photo(d.back || p.photo, d.back ? d.backFocus : p.focus)}</div>${p.card ? '<div class="sheet"></div>' : ''}<div class="top">${photo(p.photo, crop(p, p.card ? 2.6 : 1.4))}</div><div class="h"><div class="tx">${words(p.head)}</div></div>${p.points ? `<div class="pts">${p.points.map((x) => `<div>${TICK}<span>${words(x.t || x)}${x.d ? `<small>${words(x.d)}</small>` : ''}</span></div>`).join('')}</div>` : ''}<div class="btm"><span data-fine>${words(p.source || d.source || '')}</span><span class="pg">${i + 1} / ${total}</span></div></div>`);
        fit(n.querySelector('.h .tx'), 950, 74, 44, '小标题');
        if (p.card) card(n, p.card, { x: 70, y: 560, w: 940, h: 750 }, `第 ${i + 1} 张`, 1.35);
        const pts = n.querySelector('.pts');
        if (pts && pts.scrollHeight > pts.clientHeight + 1) say(`✗第 ${i + 1} 张的要点太多，压到底部了`);
        out.push({ name: `图文_${String(i + 1).padStart(2, '0')}_${p.head}`, node: n });
      });
    },
  };
  T.tour = (d) => {
    const k = { add, say, photo, lines, isNum, money, B, D }, day = d.sections.find((s) => s.type === 'days'), has = (t) => d.sections.some((s) => s.type === t);
    const daily = d.sections.some(Tour.isDaily) || (!!day && !has('spots') && !has('cards')), want = d.versions || (daily ? ['长图'] : ['长图', '朋友圈版']);
    if (want.includes('长图')) out.push({ name: daily ? `行程长图${day?.from > 1 ? `_D${day.from}起` : ''}` : '旅行长图', node: Tour.build(d, k) });
    if (want.includes('朋友圈版')) out.push({ name: '朋友圈版', node: Tour.build(d, k, true) });
  };
  T.note = (d) => {
    const special = d.prices?.length || d.points?.length || d.covers || d.words?.length || d.big;
    if (special && d.edition === '画报') say('指定了经典封面字段，这套图将使用经典版式');
    const layout = d.edition === '画报' && !special ? Journal : Note;
    layout.build(d, { add, say, photo, lines, isNum, money, B, D, mark, crop, quiet }, out);
  };
  const text = (s) => (s.match(/[\u4e00-\u9fff]/g) || []).length;
  const size = (src) => new Promise((ok) => { const i = new Image(); i.onload = () => { dims[src] = [i.naturalWidth || 400, i.naturalHeight || 120]; ok(); }; i.onerror = () => { say('✗个性化设置里的图片打不开：' + decodeURI(src).split('/').pop()); ok(); }; i.src = src; });  // 标志先量好大小，排版时才知道占多宽
  const load = (src) => new Promise((ok) => { const i = new Image(); i.onload = ok; i.onerror = () => { say('✗工具自带的图打不开：' + src); ok(); }; i.src = src; });

  async function build(data) {
    D = data; B = data.brand; out = []; issues = []; cut = []; state.issues.length = 0;
    document.querySelectorAll('.poster').forEach((n) => n.remove());
    if (!(await fontsReady())) say('✗字体没加载出来');
    await Promise.all([B.logo, B.logoOnDark, B.qr].filter(Boolean).map(size));
    if (D.template === 'tour') { await Promise.all([document.fonts.load('60px "Kit Brush"', '旅行'), ...Tour.need(D.data).map(load)]); }
    if (D.template !== 'tour') await Promise.all([document.fonts.load('700 60px "Kit Latin Sans"', 'SEOUL'), document.fonts.load('500 60px "Kit Latin Serif"', 'HOKKAIDO 1899'), document.fonts.load('600 40px "Kit Latin Sans"', 'SEOUL'), document.fonts.load('300 60px "Kit Serif"', '参考行程'), document.fonts.load('700 60px "Kit Serif"', '旅行'), document.fonts.load('300 30px "Kit Sans"', '旅行')]);
    T[D.template](D.data);
    if (cut.length && !D.slots) say(`这几张照片放进框里要裁掉一大半：${[...new Set(cut)].slice(0, 6).join('、')}。竖的默认取偏上那一段，看一眼主体在不在，不在就写 focus，或者换一张横的`);
    await Promise.all([...document.images].map((im) => im.decode().catch(() => say('✗有图片打不开：' + decodeURI(im.src).split('/').pop()))));
    issues.push(...state.issues);
    const seen = new Set();
    for (const { node, name } of out) {
      const tiny = new Map(), cutoff = [];
      node.style.height = Math.round(node.getBoundingClientRect().height) + 'px';  // 高度取整，不然边上会带一条细线
      const edge = node.getBoundingClientRect();
      for (const x of node.querySelectorAll('.lg img,.logo img,.nlogo img,.qr')) {
        const a = x.getBoundingClientRect(), what = { qr: '二维码' }[x.className.split(' ')[0]] || '标志';
        if (a.right > edge.right + 1 || a.left < edge.left - 1 || a.bottom > edge.bottom + 1 || a.top < edge.top - 1) seen.add(`✗${name}：${what}超出画面了`);
      }
      for (const x of node.querySelectorAll('*')) {
        // 没配对的星号会原样印出来。分词把两个星号拆开了，所以找「合起来有、哪个孩子里都没有」的那一层
        if (x.textContent.includes('**') && ![...x.children].some((c) => c.textContent.includes('**'))) seen.add(`✗${name}里「${x.textContent.trim().slice(0, 14)}」把两个星号原样印出来了。强调要前后各写两个星号；标题和名字这类地方不能强调，去掉星号`);
        if (!x.childNodes.length || ![...x.childNodes].some((c) => c.nodeType === 3 && c.textContent.trim())) continue;
        const a = x.getBoundingClientRect(), b = node.getBoundingClientRect(), t = x.textContent.trim().slice(0, 14); if (!a.width) continue;
        if (a.right > b.right + 1 || a.left < b.left - 1 || a.bottom > b.bottom + 1) cutoff.push(t);
        else if (a.right > b.right - 8 || a.left < b.left + 8 || a.bottom > b.bottom - 6) seen.add(`${name}里「${t}」快出边了`);
        const px = parseFloat(getComputedStyle(x).fontSize); if (px < (x.closest('.one .fn') ? 19 : x.closest('[data-fine]') ? 18 : x.closest('.plan .rows') ? 19 : 22)) tiny.set(t, Math.round(px));
      }
      if (cutoff.length) seen.add(`✗${name}里有字超出画面，会被切掉：${[...new Set(cutoff)].slice(0, 4).map((x) => `「${x}」`).join('')}${cutoff.length > 4 ? `……一共 ${cutoff.length} 处` : ''}`);
      if (tiny.size) seen.add(`${name}里有 ${tiny.size} 处字只有 ${Math.min(...tiny.values())} 像素，手机上看不清：${[...tiny.keys()].slice(0, 3).join('、')}${tiny.size > 3 ? '……' : ''}。少写几个字，字会自动变大`);
      // 最后一行只剩一个字的，列出来
      for (const x of node.querySelectorAll('.sub,.t,.d,p,li,.fine,.points div,small,.nnote,.kk,.tx .cl')) {
        const w = [...x.querySelectorAll('.w')]; if (w.length < 3) continue;
        const y = w[w.length - 1].getBoundingClientRect().top, tail = w.filter((s) => Math.abs(s.getBoundingClientRect().top - y) < 4).map((s) => s.textContent).join('');
        if (w[0].getBoundingClientRect().top < y - 4 && tail.replace(/[，。！？、\s]/g, '').length <= 1) seen.add(`${name}里有一行只剩「${tail}」，改几个字让它别单独掉下来`);
      }
    }
    issues.push(...seen);
    return { pages: out.map(({ name, node }) => { const r = node.getBoundingClientRect(); return { name, x: r.x + scrollX, y: r.y + scrollY, w: Math.round(r.width), h: Math.round(r.height) }; }), issues };
  }

  function texts() {
    const res = [], w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const cv = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
    while (w.nextNode()) {
      const n = w.currentNode, p = n.parentElement; if (!n.textContent.trim() || p.closest('script,style,[aria-hidden],[data-solid]')) continue;
      const c = getComputedStyle(p), r = document.createRange(); r.selectNodeContents(n); const b = r.getBoundingClientRect(); if (b.width < 4) continue;
      cv.clearRect(0, 0, 1, 1); cv.fillStyle = p.closest('[data-ink]')?.dataset.ink || (p.tagName === 'text' ? c.fill : c.color); cv.fillRect(0, 0, 1, 1); const d = cv.getImageData(0, 0, 1, 1).data;
      res.push({ text: n.textContent.trim().slice(0, 14), x: b.x + scrollX, y: b.y + scrollY, w: b.width, h: b.height, px: parseFloat(c.fontSize), weight: +c.fontWeight, rgb: [d[0], d[1], d[2]], keep: !!p.closest('[data-keep]'), air: !!p.closest('.note,.gc,.fe,.cv'), price: !!p.closest('.nprice .p b') });
    }
    return res;
  }
  // 只把字藏起来，阴影留着：看不看得清，要连阴影一起算
  document.head.appendChild(el('<style>.ghost .poster * { color: transparent !important; } .ghost .poster svg text { fill: transparent !important; } .ghost .poster .hi { background: none !important; }</style>'));
  window.kit = { build, texts, ghost: (on) => document.documentElement.classList.toggle('ghost', on) };
})();
