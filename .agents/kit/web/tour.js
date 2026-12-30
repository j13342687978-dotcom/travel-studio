// 旅行长图：大图＋毛笔标题＋价格＋景点、住、吃、玩的小图＋登机牌。poster.js 把工具函数传进来，这里只管排。
const Tour = (() => {
  const LOOK = { 海岛: 'island', 喜庆: 'festive', 大漠: 'desert', 山水: 'hill' };
  const ART = { island: ['panel_island', 'foot_island'], festive: ['panel_festive', 'foot_festive', 'top_festive'], desert: ['panel_desert', 'foot_desert'], hill: ['panel_hill', 'foot_hill'] };
  const need = (d) => ['pin', 'burst', 'seal', 'capsule', ...ART[LOOK[d.look] || 'island']].map((n) => `art/${n}.webp`);

  // 小标题两边的花：一条渐隐的线，挂一个菱形和两个点
  const isDaily = (s) => s.type === 'days' && s.items.some((x) => x.items || x.meals || x.stay || x.ride);
  const orn = (flip, c = 'currentColor') => { const g = Deco.uid(); return `<svg width="150" height="26" viewBox="0 0 150 26" style="${flip ? 'transform:scaleX(-1)' : ''}"><defs><linearGradient id="${g}" x1="0" x2="1"><stop offset="0" stop-color="${c}" stop-opacity="0"/><stop offset="1" stop-color="${c}"/></linearGradient></defs><rect x="0" y="12" width="104" height="2.500" fill="url(#${g})"/><path d="M118 4l9 9-9 9-9-9z" fill="${c}"/><circle cx="137" cy="13" r="3.600" fill="${c}"/><circle cx="147" cy="13" r="2.400" fill="${c}"/></svg>`; };
  const head = (t) => (t ? `<div class="hd">${orn()}<span>${bold(t)}</span>${orn(true)}</div>` : '');
  const lead = (t) => (t ? `<div class="lead2">${words(t)}</div>` : '');

  // 圆贴里的字：四个字起分两行，从词和词之间断开，「赠流量卡」不会断成「赠流／量卡」
  const seg = typeof Intl.Segmenter === 'function' ? new Intl.Segmenter('zh', { granularity: 'word' }) : null;
  const halve = (t) => { const n = t.length; if (n < 4) return [t]; const cuts = seg ? [...seg.segment(t)].map((x) => x.index).filter(Boolean) : [], far = (c) => Math.abs(c - n / 2) + (c > n / 2 ? 0.1 : 0), at = cuts.sort((a, b) => far(a) - far(b))[0] || Math.ceil(n / 2); return [t.slice(0, at), t.slice(at)]; };

  // 日期：同一个月的收在一起，写成「1月 9/16/23/30日」
  function dates(items) {
    const out = [];
    for (const x of items) { const m = String(x).trim().match(/^(\d{1,2})月(\d{1,2})[日号]?$/), last = out[out.length - 1]; if (!m) out.push(String(x)); else if (Array.isArray(last) && last[0] === m[1]) last[1].push(m[2]); else out.push([m[1], [m[2]]]); }
    // 一个月团多，八个一段，免得一行放不下
    const cut = (d) => d.reduce((a, x, i) => (i % 8 ? a[a.length - 1].push(x) : a.push([x]), a), []);
    return out.map((g) => (Array.isArray(g) ? cut(g[1]).map((x, i, all) => `<span class="m">${i ? '' : `<em>${g[0]}月</em> `}${x.join(' / ')}${i === all.length - 1 ? ' 日' : ' /'}</span>`).join('') : `<span class="m">${esc(g)}</span>`)).join('');
  }

  // 没有生图标题时，用毛笔字体拼一个：前半句小而白，地名大而红
  function lettering(parts) {
    const dy = [0, 7, -5, 5, -3, 6], sc = [1.06, 0.97, 1.03, 0.98, 1.05, 1], row = (t, cls, seed) => { const inner = [...t].map((c, i) => `<i style="transform:translateY(${dy[(i + seed) % 6]}px) scale(${sc[(i + seed) % 6]}) rotate(${((i + seed) % 3) - 1}deg)">${c === ' ' ? '&nbsp;' : esc(c)}</i>`).join(''); return `<div class="row ${cls}"${cls === 'lead' ? '' : ` style="font-size:${[340, 340, 330, 292, 246, 208, 180][Math.min(6, [...t].length)]}px"`}><span class="g" aria-hidden="true">${inner}</span><span class="b" aria-hidden="true">${inner}</span><span class="f" data-ink="#D4170F">${inner}</span></div>`; };
    return `<div class="let" data-solid>${parts.length > 1 ? row(parts[0], 'lead', 0) + row(parts.slice(1).join(''), 'main', 2) : row(parts[0], 'only', 0)}</div>`;
  }

  // one：一屏的朋友圈版，3:4，只留大图、价格和四张小图
  function build(d, k, one = false) {
    const { add, photo, lines, isNum, money, B, D } = k, say = one ? (x) => (x[0] === '✗' ? k.say('✗朋友圈版：' + x.slice(1)) : 0) : k.say, look = LOOK[d.look] || 'island', sec = d.sections || [];
    const logo = B.logoOnDark || B.logo, price = d.price || {}, unit = price.unit ?? '元', sign = price.sign ?? (/^\s*(\/|$)/.test(unit) ? '¥' : '');
    const mark = logo ? `<img src="${logo}">` : B.name ? esc(B.name) : D.slots ? '<span class="slot">标志</span>' : '';
    const sticker = (t, cls = '') => { const x = Array.isArray(t) ? t : [t]; return `<div class="seal ${cls}" data-solid><img src="art/seal.webp"><div class="tx">${halve(String(x[0])).map((y) => `<div>${esc(y)}</div>`).join('')}${x[1] ? `<small>${esc(x[1])}</small>` : ''}</div></div>`; };
    const reach = B.qr ? `<div class="qr"><img src="${B.qr}">${words(d.qrNote || B.qrNote || '扫码看行程')}</div>` : D.slots ? `<div class="qr"><div class="no">放二维码</div>扫码看行程</div>` : B.phone ? `<div class="qr"><div style="padding:12px 0 6px;color:var(--hot)">${Deco.icon('phone', 58)}</div>联系<div class="tel" data-max="192">${esc(B.phone)}</div></div>` : '';

    const D1 = (s, i) => `D${(s.from || 1) + i}`;
    // 小图：竖的照片放进横框，默认往上取，免得把楼顶、人头裁掉
    const cropped = [], pic = (p, shape = 1.65) => { const f = p.photo; if (f && !p.focus && !one && !D.slots) { const a = f.w / f.h, keep = Math.min(a / shape, shape / a); if (keep < 0.6) cropped.push(p.t || '每天行程里的照片'); } return photo(f, p.focus || (f && f.h > f.w * 1.15 ? [0.5, 0.2] : undefined)); };
    const S = {
      // 三张、六张、九张排三列；别的张数前几张放大成两列，最后一行才不会空一截
      spots: (s) => { const n = s.photos.length, big = { 2: 2, 4: 4, 5: 2, 7: 4, 8: 2, 10: 4, 11: 2 }[n] || 0, W = (i) => (i < big ? 424 : 284), H = (i) => (i < big ? (n === 7 ? 210 : 250) : 166), tilt = [-2.2, 1.2, 2.4, 1.6, -1.6, -2.4, 2, -1.2, 1.8]; return `<div class="panel"><div class="in">${head(s.head)}${lead(s.lead)}<div class="spots">${s.photos.map((p, i) => `<div class="pol" style="width:${W(i)}px;transform:rotate(${tilt[i % 9]}deg)"><div class="bd"><div class="fitp" style="height:${H(i)}px">${pic(p)}</div><div class="t" data-max="${W(i) - 24}">${esc(p.t || '')}</div>${p.d ? `<div class="d">${words(p.d)}</div>` : ''}</div></div>`).join('')}</div></div></div>`; },
      cards: (s) => `<div class="sec">${head(s.head)}${lead(s.lead)}<div class="cards n${s.items.length}"${s.head ? ' style="margin-top:60px"' : ''}>${s.items.map((c) => `<div class="cd${c.photo !== undefined ? '' : ' bare'}"><img class="pin" src="art/pin.webp"><div class="tt">${Deco.icon(c.icon || 'star', 50)}<div class="t" data-max="${s.items.length === 2 ? 390 : 226}">${esc(c.t)}</div></div><div class="d">${words(c.d || '')}</div>${c.photo !== undefined ? pic(c) : ''}</div>`).join('')}</div></div>`,
      points: (s) => `<div class="sec">${head(s.head)}${lead(s.lead)}<div class="box pts">${s.items.map((p, i) => `<div class="p">${p.tag ? `<div class="n">${esc(p.tag)}</div>` : `<div class="no1">${i + 1}</div>`}<div class="x">${clause(p.t)}</div></div>`).join('')}</div></div>`,
      // 每天行程：只写一句的排成紧凑的一行；写了安排、吃住行的一天一张大卡，字在左、照片在右
      days: (s) => {
        const long = isDaily(s), kv = (x) => [['bowl', '用餐', x.meals], ['bed', '住宿', x.stay], ['bus', '交通', x.ride]].filter((v) => v[2]);
        const card = (x, i) => { const timed = (x.items || []).some((y) => y.time); return `<div class="day${x.photo ? '' : ' no'}"><div class="dl"><div class="dhd"><div class="k">${D1(s, i)}</div><div><div class="dt">${bold(x.t)}</div>${x.d ? `<p class="dd">${words(x.d)}</p>` : ''}</div></div>${x.items ? `<div class="it${timed ? '' : ' plain'}">${x.items.map((y) => `${timed ? `<u>${esc(y.time || '')}</u>` : ''}<div><b>${words(y.t)}</b>${y.d ? `<small>${words(y.d)}</small>` : ''}</div>`).join('')}</div>` : ''}</div>${x.photo ? `<div class="dp">${pic(x)}</div>` : ''}${kv(x).length ? `<div class="kv">${kv(x).map((v) => `<span>${Deco.icon(v[0], 32, 'var(--gold2)')}<em>${v[1]}</em><span class="tx">${words(v[2])}</span></span>`).join('')}</div>` : ''}</div>`; };
        const two = s.items.length > 3 && !s.items.some((x) => x.photo), row = (x, i) => `<div class="dy"><div class="k">${D1(s, i)}</div><div class="c"><b>${words(x.t)}</b>${x.d ? `<p>${words(x.d)}</p>` : ''}</div>${x.photo ? pic(x) : ''}</div>`;
        return `<div class="sec">${head(s.head)}${lead(s.lead)}${long ? s.items.map(card).join('') : `<div class="box days${two ? ' two' : ''}">${s.items.map(row).join('')}</div>`}</div>`;
      },
      prices: (s) => `<div class="sec">${head(s.head)}${lead(s.lead)}<div class="box fees">${s.items.map((x) => `<div class="fr"><div><b>${words(x.name)}</b>${x.note ? `<small>${words(x.note)}</small>` : ''}</div><div class="am">${esc(money(x.amount))}${/\d$/.test(String(x.amount).trim()) ? `<i>${esc(s.unit || '元')}</i>` : ''}</div></div>`).join('')}</div></div>`,
      lists: (s) => `<div class="sec">${head(s.head)}${lead(s.lead)}<div class="box cols">${s.cols.map((c) => `<div class="c ${/不含|不包含|自理/.test(c.head) ? 'no' : ''}"><h3>${Deco.icon(c.icon || (/不含|不包含|自理/.test(c.head) ? 'no' : 'ok'), 40, 'var(--gold2)')}${esc(c.head)}</h3><ul>${c.items.map((x) => `<li>${words(x)}</li>`).join('')}</ul></div>`).join('')}</div></div>`,
      strip: (s) => `<div class="sec">${head(s.head)}${lead(s.lead)}<div class="slant">${s.photos.map((p) => `<div class="s">${pic(p)}${p.t ? `<div class="t">${esc(p.t)}</div>` : ''}</div>`).join('')}</div></div>`,
      gift: (s) => `<div class="sec"><div class="box bag"><div class="rb" data-solid>${Deco.icon('gift', 40)}${esc(s.head)}</div>${lead(s.lead)}<ul>${s.items.map((x) => `<li>${Deco.icon(s.icon || 'star', 27)}<span>${words(x)}</span></li>`).join('')}</ul></div></div>`,
      flights: (s) => `<div class="sec"><div class="tk"><div class="st">${Deco.icon('plane', 58)}<div>${[...(s.head || '参考航班')].reduce((a, c, i) => a + (i === 2 ? '<br>' : '') + esc(c), '')}</div></div><div class="mn">${s.items.map((f) => `<div class="lg"><div class="way">${esc(f.way || '')}${f.day ? `<small>${esc(f.day)}</small>` : ''}</div><div class="ct"><b>${esc(f.from)}</b><u>${esc(f.dep)}</u></div><div class="ln"><em>${esc(f.no || '')}</em><i></i>${Deco.icon('plane', 40)}</div><div class="ct"><b>${esc(f.to)}</b><u>${esc(f.arr)}</u></div></div>`).join('')}${s.note ? `<div class="nt">${words(s.note)}</div>` : ''}</div></div></div>`,
    };

    const src = (one && d.sourceShort) || d.source || '', badges = d.badges?.length ? `<div class="badges">${d.badges.map((b) => `<div class="b"><span class="c">${Deco.icon(b.icon || 'star', 38)}</span><span data-max="${Math.floor(1000 / d.badges.length) - 30}">${esc(b.t)}</span></div>`).join('')}</div>` : '';
    const credit = [B.credit && esc(B.credit), B.license && `${esc(B.licenseLabel || '授权标记')} ${esc(B.license)}`, B.phone && `电话 ${esc(B.phone)}`];
    const minis = one ? sec.flatMap((s) => s.photos || (s.type === 'cards' ? s.items.filter((x) => x.photo) : [])).slice(0, 4) : [];
    const n = add(`<div class="poster tour ${look}${one ? ' one' : ''}">
      <div class="hero">${photo(d.photo, d.focus)}<div class="vb"></div>${look === 'festive' && d.lanterns !== false ? '<img class="topart" src="art/top_festive.webp">' : ''}<div class="vt"></div>
        <div class="bar">${(d.tags || []).map((t) => `<span class="tagb">${esc(t)}</span>`).join('')}<span class="grow"></span>${d.code ? `<span class="code">${esc(d.code)}</span>` : ''}${mark ? `<span class="logo">${mark}</span>` : ''}</div>
        <div class="ttl">${d.kicker ? `<div class="kick">${esc(d.kicker)}</div>` : ''}${d.titleArt ? `<img class="art" src="${d.titleArt.uri}">` : lettering(lines(d.title))}</div>
        ${d.sticker ? sticker(d.sticker, 'st1') : ''}${d.route ? `<div class="cap" data-solid><div class="in">${lines(d.route).map(bold).join('<u></u>')}</div></div>` : ''}
        <div class="deal"><div class="l">${d.promo ? `<div class="promo" data-solid>${esc(d.promo)}</div>` : ''}<div class="pr">${d.price ? `<div class="boom" data-solid><img src="art/burst.webp"><div class="v"><div class="num ${isNum(price.amount) ? '' : 'word'}">${isNum(price.amount) && sign ? `<span class="s">${esc(sign)}</span>` : ''}${esc(isNum(price.amount) ? money(price.amount).replace(/,/g, '') : price.amount)}</div>${isNum(price.amount) ? `<div class="unit">${esc(unit)}</div>` : ''}</div></div>` : ''}${price.was || price.off ? `<div class="off">${price.was ? `<s>原价 ${esc(money(price.was))}</s>` : ''}${price.off ? `<b>${esc(price.off)}</b>` : ''}</div>` : ''}</div>
          ${d.dates?.items?.length || price.note ? `<div class="info">${d.dates?.items?.length ? `<div class="go"><span class="lb">${esc(d.dates.label || '日期')}</span><div class="ds">${dates(d.dates.items)}</div></div>` : ''}${price.note ? `<div class="fee">${words(price.note)}</div>` : ''}</div>` : ''}</div>
          <div class="r">${d.gift ? sticker(d.gift, 'st2') : ''}${reach}</div></div></div>
      ${one ? `<div class="mini">${minis.map((p) => `<div class="mp">${pic(p)}<div class="t" data-max="222">${esc(p.t || '')}</div></div>`).join('')}</div>` : badges + sec.map((s) => S[s.type](s)).join('')}
      <div class="end">${d.end && !one ? `<div class="sl">${orn()}<span>${esc(d.end)}</span>${orn(true)}</div>` : ''}${credit.some(Boolean) ? `<div class="co" data-keep>${credit[0] || ''}<small>${credit.slice(1).filter(Boolean).join('　')}</small></div>` : D.slots ? '<div class="co"><span class="slot">署名、授权标记、电话</span></div>' : ''}<div class="fn">${words(src)}${src ? (one ? '。' : '<br>') : ''}个人旅行记录</div></div>
      ${one ? '' : `<img class="fa" src="art/foot_${look}.webp">`}</div>`);
    if (one && !minis.length) n.style.setProperty('--pg1', getComputedStyle(n).getPropertyValue('--pg3'));  // 没有小图时署名紧贴大图，整个底下都用深的那一档
    if (one) n.querySelector('.hero').style.height = 1440 - n.querySelector('.mini').offsetHeight - n.querySelector('.end').offsetHeight - 40 + 'px';
    n.querySelectorAll('.fitp .ph').forEach((x) => { x.style.height = '100%'; });

    // 摆上半张：标题、胶囊条、圆贴。压到一起就把标题缩小一档再摆，缩了四档还不行才报
    const art = n.querySelector('img.art'), top = n.querySelector('.ttl'), cap = n.querySelector('.cap'), st = n.querySelector('.st1'), hero = n.querySelector('.hero'), deal = n.querySelector('.deal'), L = n.querySelector('.let');
    const rows = L ? [...L.querySelectorAll('.row')].map((r) => { const c = getComputedStyle(r); return [r, parseFloat(c.fontSize), parseFloat(c.marginTop), parseFloat(c.marginLeft)]; }) : [];
    const at = (x) => { const r = (typeof x === 'string' ? n.querySelector(x) : x)?.getBoundingClientRect(), h = n.getBoundingClientRect(); return r && { l: r.left - h.left, r: r.right - h.left, t: r.top - h.top, b: r.bottom - h.top }; };
    const hit = (x, y, slack) => { const p = at(x), q = at(y); return p && q && Math.min(p.r, q.r) - Math.max(p.l, q.l) > slack && Math.min(p.b, q.b) - Math.max(p.t, q.t) > slack; };
    if (cap) { const c = cap.querySelector('.in'); if (c.offsetWidth > 900) { const f = 41 * (900 / c.offsetWidth); if (f < 27) say('✗胶囊条里的字太多，留「从哪出发」和「几天几晚」'); c.style.fontSize = f + 'px'; } }
    const bar = n.querySelector('.bar'), lg = bar.querySelector('.logo'), wide = () => [...bar.children].reduce((a, x) => a + (x.className === 'grow' ? 0 : x.offsetWidth), 0) + 12 * (bar.children.length - 1);
    if (lg && wide() > 1000 && !lg.querySelector('img')) { const f = Math.max(26, (42 * (lg.offsetWidth - (wide() - 1000))) / lg.offsetWidth); lg.style.fontSize = f + 'px'; }
    if (wide() > 1002) say('✗顶上那一条放不下，tags 留一个，或者去掉 code');
    let why = '';
    for (const s of [1, 0.92, 0.84, 0.76, 0.68]) {
      if (art) { const { w, h } = d.titleArt, z = Math.min((one ? 860 : 930) / w, (one ? 380 : 440) / h) * s; art.style.width = w * z + 'px'; art.style.height = h * z + 'px'; } else {
        const set = (z) => rows.forEach(([r, f, mt, ml]) => Object.assign(r.style, { fontSize: f * z + 'px', marginTop: mt * z + 'px', marginLeft: ml * z + 'px' }));
        set(1); set(Math.min(1, (one ? 860 : 930) / Math.max(...rows.map(([r]) => r.offsetLeft + r.offsetWidth)), (one ? 330 : 430) / L.offsetHeight) * s);
      }
      if (cap) Object.assign(cap.style, { top: top.offsetTop + top.offsetHeight + 12 + 'px', left: 540 - cap.offsetWidth / 2 + 'px' });
      if (st) {  // 圆贴找个不压标题的空当：标题图由 Python 量好空白在哪，字体标题挂在右下角
        const r = one ? 90 : 103, box = at(art || L), far = 1080 - r * 2 - 18; let x, y;
        if (art) { const f = d.titleArt.free; x = Math.max(24, Math.min(far, box.l + f[0] * (box.r - box.l) - r)); y = Math.max(96, box.t + f[1] * (box.b - box.t) - r); } else {
          const ink = [...L.querySelectorAll('.f i')].map(at).map((q) => { const m = (q.r - q.l) * 0.1; return { l: q.l + m, r: q.r - m, t: q.t + m, b: q.b - m }; });
          const kick = n.querySelector('.kick'); if (kick) { const g = document.createRange(); g.selectNodeContents(kick); ink.push(at(g)); }
          const over = (px, py) => ink.reduce((a, q) => a + Math.max(0, Math.min(q.r, px + r * 1.8) - Math.max(q.l, px + r * 0.2)) * Math.max(0, Math.min(q.b, py + r * 1.8) - Math.max(q.t, py + r * 0.2)), 0);
          const last = ink.filter((q) => q.b > box.t + 40).reduce((a, q) => (q.b + q.r > a.b + a.r ? q : a)), spots = [[Math.min(far, box.r - r * 1.1), Math.max(96, box.t - r * 0.5)], [far, last.b - r * 0.5], [far, last.b - r * 0.1]];
          [x, y] = spots.find((p) => over(...p) < r * r * 0.12) || spots[2];
        }
        Object.assign(st.style, { left: x + 'px', top: y + 'px', transform: `rotate(${x > 540 ? 9 : -9}deg)` });
        // 胶囊条太长、伸到圆贴底下了，往另一边让一让
        if (cap && hit(cap, st, 24)) { const w = cap.offsetWidth, q = at(st), left = x > 540 ? q.l + 30 - w : q.r - 30; cap.style.left = Math.max(22, Math.min(1058 - w, left)) + 'px'; }
      }
      if (!one) { const room = deal.offsetTop - (cap ? cap.offsetTop + 84 : top.offsetTop + top.offsetHeight); hero.style.height = 1090 + Math.max(0, 116 - room) + 'px'; }
      why = hit('.boom', '.cap', 70) || hit('.promo', '.cap', 12) ? '价格和标题压到一起了。日期少写几个，或者把 price 的 note 写短一点' : cap && st && hit(cap, st, 60) ? '胶囊条太长，伸到圆贴底下了。route 两段各写六七个字' : hit('.st1', '.st2', 24) ? '两个圆贴碰到一起了，去掉 sticker 或者 gift' : '';
      if (!why) break;
      if (!one) break;
    }
    if (why) say('✗' + why);
    if (one) n.style.background = minis.length ? `linear-gradient(180deg, var(--pg1) 0, var(--pg1) ${hero.offsetHeight + 60}px, var(--pg3) 100%)` : 'var(--pg1)';  // 从大图结束的地方才开始变深，不留接缝
    if (L && !D.slots && parseFloat(getComputedStyle(rows[rows.length - 1][0]).fontSize) < 110) say('✗标题太长，字会很小，地名留 2 到 5 个字');
    const num = n.querySelector('.num'); if (num && num.scrollWidth > 330) num.style.fontSize = Math.floor((parseFloat(getComputedStyle(num).fontSize) * 330) / num.scrollWidth) + 'px';
    const bt = [...n.querySelectorAll('.badges [data-max]')]; if (bt.length) { const px = 27, f = Math.min(px, ...bt.map((x) => (px * +x.dataset.max) / x.scrollWidth)); bt.forEach((x) => (x.style.fontSize = f + 'px')); if (f < 22) say(`小图标的字太多，一排都被缩小了。每个留六个字以内，长的是「${bt.map((x) => x.textContent).sort((a, b) => b.length - a.length)[0]}」`); }
    n.querySelectorAll('[data-max]:not(.badges *)').forEach((x) => { const m = +x.dataset.max, px = parseFloat(getComputedStyle(x).fontSize); if (x.scrollWidth > m) { const f = (px * m) / x.scrollWidth; x.style.fontSize = f + 'px'; if (f < (x.className === 'tel' ? 21 : 26)) say(`「${x.textContent}」太长，只能缩成小字，改短一点`); } });
    // 圆贴是圆的，越靠上下越窄：每一行都照着那个高度的宽度收
    n.querySelectorAll('.seal').forEach((g) => g.querySelectorAll('.tx > *').forEach((x) => { const h = g.offsetHeight, y = Math.max(Math.abs(x.offsetTop - h / 2), Math.abs(x.offsetTop + x.offsetHeight - h / 2)), m = 2 * Math.sqrt(Math.max(400, (h * 0.405) ** 2 - y * y)); if (x.scrollWidth > m) x.style.fontSize = (parseFloat(getComputedStyle(x).fontSize) * m) / x.scrollWidth + 'px'; }));
    const count = n.querySelectorAll('.ph:not(.empty)').length;
    if (one) return n;
    const daily = sec.some(isDaily);
    if (cropped.length) say(`这几张照片放进框里要裁掉一大半：${[...new Set(cropped)].slice(0, 6).join('、')}。看一眼主体在不在，不在就写 focus`);
    if (!D.slots && !daily && sec.some((s) => s.type === 'spots' || s.type === 'cards') && count < 9) say(`这张只有 ${count} 张照片，按需补充沿途照片`);
    for (const s of sec) if (s.type === 'cards' && s.items.some((x) => x.photo) && !D.slots) for (const x of s.items) if (x.photo === undefined) say(`「${x.t}」这张卡没有照片，和旁边两张不齐。补一张，或者去掉这张卡，写进 lists`);
    const ratio = n.offsetHeight / 1080; if (ratio > (daily ? 7 : 4.2)) say(`这张高是宽的 ${ratio.toFixed(1)} 倍，在手机上要划很久，` + (daily ? '按天拆成两张：第二张的 days 写上 "from": 从第几天起' : '去掉一两块内容，每天行程放到另一张「行程长图」里'));
    return n;
  }
  return { build, need, isDaily, looks: Object.keys(LOOK) };
})();
