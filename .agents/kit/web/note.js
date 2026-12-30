// 小红书套图：封面、参考行程、每天一页，都是 3:4。大图留白、宋体大标题配英文、天蓝加白。poster.js 把工具函数传进来，这里只管排。
const Note = (() => {
  const LOOK = { 晴空: 'sky', 暖沙: 'sand', 青山: 'hill' };
  const PIN = '<path d="M0 0c-7-9.500-11-15-11-20.500a11 11 0 0 1 22 0C11-15 7-9.500 0 0z" fill="#fff"/><circle cy="-20.500" r="4.200" fill="var(--ac)"/>';
  const PLANE = '<path d="M21 0c0-1.700-3-3-6.500-3H7L-3-17h-4l4.500 14H-11l-3.500-4.500h-3.500L-15.800 0-18 7.500h3.500L-11 3h8.500L-7 17h4L7 3h7.500C18 3 21 1.700 21 0z" fill="#fff"/>';
  const TICK = '<svg class="tick" viewBox="0 0 44 44"><path d="M36.500 12.500A18 18 0 1 0 40 22" fill="none" stroke="currentColor" stroke-width="3.200" stroke-linecap="round"/><path d="M13.500 21.500l8 8L39 9.500" fill="none" stroke="currentColor" stroke-width="3.600" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  const RIDE = {  // 路线小图两头画什么：[图形, 来的时候转多少度, 走的时候转多少度]。车和船不倾斜，只掉个头
    飞机: [PLANE, 158, -24],
    高铁: ['<path fill-rule="evenodd" d="M-23 8V-5q0-4 4-4H2C12-9 20-1 23 5q1 3-2 3zM-19-5v5h6v-5zm9 0v5h6v-5zm9 0v5H8Q4-5 1-5z" fill="#fff"/><path d="M-23 11.500h46" stroke="#fff" stroke-width="2"/>'],
    大巴: ['<path fill-rule="evenodd" d="M-21 8v-15q0-4 4-4h34q4 0 4 4V8h-4a5 5 0 0 1-10 0H-6a5 5 0 0 1-10 0zm4-15v6h8v-6zm11 0v6H2v-6zm11 0v6h12v-6z" fill="#fff"/><circle cx="-11" cy="8.500" r="3.200" fill="#fff"/><circle cx="12" cy="8.500" r="3.200" fill="#fff"/>'],
    自驾: ['<path fill-rule="evenodd" d="M-22 8V1q0-3 3-4l5-1 5-6q1.500-2 4-2H4q3 0 5 2l6 6 5 1.500q3 1 3 4V8h-5a5 5 0 0 1-10 0H-6a5 5 0 0 1-10 0zM-9-4h8v-5h-3.500q-1 0-1.500 1zM2-9v5h8L6-8q-1-1-2-1z" fill="#fff"/><circle cx="-11" cy="8.500" r="3.200" fill="#fff"/><circle cx="13" cy="8.500" r="3.200" fill="#fff"/>'],
    轮船: ['<path d="M-20 2h40l-6 10h-28zM-13-1v-6H-4v-6h6v6h10v6z" fill="#fff"/>'],
  };
  const pen = document.createElement('canvas').getContext('2d');

  // 路线小图：站点沿一条开口朝右的弧线排，两头画怎么来、怎么走（飞机、高铁、大巴……）。只画先后，不是地图
  function route(stops, ride, say) {
    const W = 410, H = 286, n = stops.length, wob = [0, -0.07, 0.06, -0.04, 0.07, -0.05, 0.04];
    const at = (t, i = 0) => { const a = ((-52 - 256 * t) * Math.PI) / 180, r = 1 + wob[i % 7]; return [232 + Math.cos(a) * 135 * r, H * 0.53 + Math.sin(a) * H * 0.33 * r]; };
    const go = RIDE[ride], p = stops.map((_, i) => at(n === 1 ? 0.5 : i / (n - 1), i)), a = [p[0][0] + 74, p[0][1] - 4], z = [p[n - 1][0] + 72, p[n - 1][1] - 16], all = go ? [a, ...p, z] : p, line = [];
    let d = `M${all[0][0]} ${all[0][1]}`;
    for (let i = 0; i < all.length - 1; i++) {
      const [q0, q1, q2, q3] = [all[i - 1] || all[i], all[i], all[i + 1], all[i + 2] || all[i + 1]], c1 = [q1[0] + (q2[0] - q0[0]) / 6, q1[1] + (q2[1] - q0[1]) / 6], c2 = [q2[0] - (q3[0] - q1[0]) / 6, q2[1] - (q3[1] - q1[1]) / 6];
      d += `C${c1} ${c2} ${q2}`; for (let t = 0; t <= 1; t += 0.04) line.push([0, 1].map((k) => (1 - t) ** 3 * q1[k] + 3 * (1 - t) ** 2 * t * c1[k] + 3 * (1 - t) * t * t * c2[k] + t ** 3 * q2[k]));
    }
    // 站名放在图钉的哪一边：八个位置挨个打分，不出界、不压别的字、不压虚线的先选
    const pins = p.map(([x, y]) => [x - 13, y - 34, x + 13, y + 3]).concat(go ? [a, z].map(([x, y]) => [x - 22, y - 18, x + 22, y + 18]) : []), over = (b, o) => Math.max(0, Math.min(b[2], o[2]) - Math.max(b[0], o[0])) * Math.max(0, Math.min(b[3], o[3]) - Math.max(b[1], o[1]));
    const place = (px) => {
      pen.font = `600 ${px}px ${getComputedStyle(document.documentElement).getPropertyValue('--title')}`;
      const w = stops.map((s) => pen.measureText(s).width + [...s].length * px * 0.04 + 2), up = px * 0.9, dn = px * 0.24, pick = [];
      const spots = ([x, y], k) => [[x, y - 43, 'middle', x - w[k] / 2], [x, y + 34, 'middle', x - w[k] / 2], [x - 20, y - 5, 'end', x - 20 - w[k]], [x + 20, y - 5, 'start', x + 20], [x + 13, y - 43, 'end', x + 13 - w[k]], [x - 13, y - 43, 'start', x - 13], [x + 13, y + 34, 'end', x + 13 - w[k]], [x - 13, y + 34, 'start', x - 13]].map((s) => ({ s, b: [s[3], s[1] - up, s[3] + w[k], s[1] + dn] }));
      const cost = (b, k, rank) => { const out = Math.max(0, -14 - b[0]) + Math.max(0, b[2] - W - 8) + Math.max(0, -10 - b[1]) + Math.max(0, b[3] - H - 6); return out * 60 + pins.reduce((s, o) => s + over(b, o), 0) * 3 + pick.reduce((s, o, j) => s + (o && j !== k ? over(b, o.b) * 6 : 0), 0) + line.filter((q) => q[0] > b[0] - 3 && q[0] < b[2] + 3 && q[1] > b[1] && q[1] < b[3]).length * 26 + rank * 2; };
      for (let turn = 0; turn < 3; turn++) p.forEach((q, k) => { const order = q[0] < 175 ? [2, 0, 1, 4, 6, 3, 5, 7] : q[1] < H * 0.53 ? [0, 5, 4, 3, 1, 2, 7, 6] : [1, 7, 6, 3, 0, 2, 5, 4], all8 = spots(q, k); pick[k] = order.map((o, rank) => ({ ...all8[o], c: cost(all8[o].b, k, rank) })).sort((x, y) => x.c - y.c)[0]; });
      return { pick, px, bad: pick.findIndex((o) => o.c > 300) };
    };
    let r = place(27); for (const px of [24, 21]) if (r.bad >= 0) r = place(px);
    if (r.bad >= 0) say(`✗路线小图放不下「${stops[r.bad]}」，站名留四五个字以内，或者少写一站`);
    else if (r.px < 27) say('路线小图的站名偏长，字缩小了、挨得也近。站多的时候，每个名字留四个字以内');
    return `<svg class="nrt" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}"><path d="${d}" fill="none" stroke="#fff" stroke-width="2" stroke-dasharray="7 7" opacity=".9"/>${go ? `<g transform="translate(${a}) ${go[1] ? `rotate(${go[1]})` : 'scale(-1 1)'}">${go[0]}</g><g transform="translate(${z}) rotate(${go[2] || 0})">${go[0]}</g>` : ''}${p.map((q) => `<g transform="translate(${q[0]} ${q[1]})">${PIN}</g>`).join('')}${r.pick.map(({ s }, i) => `<text x="${s[0]}" y="${s[1]}" text-anchor="${s[2]}" style="font-size:${r.px}px">${esc(stops[i])}</text>`).join('')}</svg>`;
  }

  function build(d, k, out) {
    const { add, photo, lines, isNum, money, B, D, say, mark, crop, quiet } = k, look = LOOK[d.look] || 'sky', days = d.days || [];
    const logo = (cls, dark) => { const m = mark(!dark); return m ? `<div class="nlogo ${cls}">${m}</div>` : ''; };
    const paper = [B.credit && esc(B.credit), B.license && `${esc(B.licenseLabel || '授权标记')} ${esc(B.license)}`].filter(Boolean).join('　');
    const small = (t, cls = '', first = paper) => (first || t ? `<div class="nfine ${cls}" data-fine>${[first, t && words(t)].filter(Boolean).join('<br>')}</div>` : '');
    // 行程页和每天那几页的底：有底图用底图；没有就用浅色渐变，不拿封面垫底，不然字后面会有人影
    const back = (cls) => `<div class="nbg ${cls}${d.back ? '' : ' plain'}">${d.back ? photo(d.back, d.backFocus) : ''}</div>`;
    const page = (cls, html) => add(`<div class="poster note ${look} ${cls}">${html}</div>`);
    const fit = (n, w, max, min, what) => { if (n && !fitLine(n, w, max, min)) say(`✗${what}太长，放不下：${n.textContent}`); };
    const en = lines(d.en), words3 = lines(d.words), plus = d.line || words3.slice(0, 2).join('+') || en[0] || '';
    const src = d.sourceShort || d.source, top = (x, n) => x.getBoundingClientRect().top - n.getBoundingClientRect().top;

    // ---------- 封面 ----------
    const want = d.covers?.length ? d.covers.map(x=>({'路线':'价格','亮点':'卖点'}[x] || x)) : [d.prices?.length && '价格', d.points?.length && '卖点'].filter(Boolean);
    if (!want.length) want.push('价格');
    if (d.prices?.length && !want.includes('价格')) say('指定的亮点封面不显示费用，要展示费用请在 covers 加上路线');
    if (d.points?.length && !want.includes('卖点')) say('指定的路线封面不显示亮点，要展示亮点请在 covers 加上亮点');
    if (want.includes('价格')) {
      const map = d.stops?.length > 1;
      const n = page('c1', `${photo(d.photo, d.focus)}<div class="veil t"></div><div class="veil b"></div><div class="veil s"></div>
        <div class="top">${en.length ? `<div class="nen" aria-hidden="true">${en.map((x) => `<div>${esc(x)}</div>`).join('')}${logo('in')}</div>` : logo('solo')}<div class="ntt">${bold(lines(d.title).join(''))}</div>${d.sub ? `<div class="nsub">${bold(d.sub)}</div>` : ''}${d.time ? `<div class="ntime">${lines(d.time).map((x) => `<div>${esc(x)}</div>`).join('')}</div>` : ''}</div>
        <div class="nprice">${(d.prices || []).map((p) => `<div class="p"><span>${esc(p.name || '价格')}：</span><div><b>${esc(isNum(p.amount) ? money(p.amount).replace(/,/g, '') : p.amount)}</b>${isNum(p.amount) ? `<i>${[...(p.unit || '元')].map((c) => `<em>${esc(c)}</em>`).join('')}</i>` : ''}</div></div>`).join('')}${d.note ? `<div class="nnote">${clause(d.note)}</div>` : ''}${small(src)}</div>
        ${map ? route(d.stops, d.ride || '不画', say) : ''}`); n.classList.toggle('mapped', map);
      const e = [...n.querySelectorAll('.nen > div:not(.nlogo)')], lg = n.querySelector('.nlogo.in');
      if (e.length) {
        const px = e.map((x) => { fit(x, 992, 126, 40, '英文标题'); return parseFloat(x.style.fontSize); }), m = Math.min(...px), last = e[e.length - 1]; e.forEach((x) => (x.style.fontSize = m + 'px'));
        if (lg) { const free = 992 - last.scrollWidth; if (free > lg.offsetWidth + 50) { lg.style.left = last.scrollWidth + 34 + 'px'; lg.style.bottom = m * 0.2 + 'px'; } else { lg.className = 'nlogo solo'; e[0].before(lg); } }  // 英文那行放不下昵称，就把昵称放到最上面
      }
      fit(n.querySelector('.ntt'), 980, 180, 76, '标题'); fit(n.querySelector('.nsub'), 900, 64, 36, '副标题');
      const nums = [...n.querySelectorAll('.nprice .p b')], room = map ? 470 : 760; nums.forEach((x) => fitLine(x, room, nums.length > 1 ? 142 : 178, 60)); if (nums.length > 1) { const m = Math.min(...nums.map((x) => parseFloat(x.style.fontSize))); nums.forEach((x) => (x.style.fontSize = m + 'px')); }
      const a = n.querySelector('.top').getBoundingClientRect(), b = n.querySelector('.nprice').getBoundingClientRect(), fine = n.querySelector('.nprice .nfine');
      if (a.bottom > b.top - 10) say(fine && fine.offsetHeight > 100 ? '✗封面_旅行记录：最底下的小字太长，把价格顶上去了，另写一句短的 sourceShort' : '✗封面_旅行记录：上面的字和价格碰到一起了，sub 或者 time 去掉一样');
      // 罩色三条：上面管标题和「几天几晚」，左下管价格，最底下管小字和路线图。一块字只归一条管，叠两层会糊成一团
      const head = [...n.querySelectorAll('.nen > div,.ntt,.nsub,.ntime,.top > .nlogo')], low = [...n.querySelectorAll('.nprice > *')], at = (s) => n.querySelector(s);
      const focus = Subject.cover(n,d,say,'路线封面');
      Tone.paint(n, at('.veil.t'), d.photo, focus, head, { need: 1.85, pad: 200, max: 0.7, more: at('.ntime') && [at('.ntime'), 2.6] });
      Tone.paint(n, at('.veil.b'), d.photo, focus, [at('.nrt') || fine], { side: 'bottom', need: 2.2, pad: 180 });
      Tone.paint(n, at('.veil.s'), d.photo, focus, low, { side: 'bottom', need: 2.55, pad: 170, width: 0.6, max: 0.74 });
      quiet(n, d.photo, focus, [at('.ntt'), at('.nsub'), ...n.querySelectorAll('.nprice > *'), at('.nrt')], '封面_旅行记录');
      out.push({ name: '01_封面_旅行记录', node: n });
    }
    if (want.includes('卖点')) {
      const pt = d.points || [], n = page('c2', `${photo(d.photo, d.focus)}<div class="veil t"></div><div class="veil b"></div>${logo('mid')}
        <div class="ntt">${bold(lines(d.title).join(''))}</div><div class="rule"></div>${words3.length ? `<div class="nw3" aria-hidden="true">${words3.slice(0, 3).map((x) => `<span>· ${esc(x)}</span>`).join('')}</div>` : ''}
        <div class="npt">${pt.slice(0, 4).map((p) => `<div class="p"><h4>${bold(p.t)}</h4>${lines(p.d).map((x) => `<p>${bold(x)}</p>`).join('')}</div>`).join('')}</div>
        ${d.big ? `<svg class="nol" width="0" height="0"><filter id="nol" x="-2%" y="-10%" width="104%" height="120%"><feMorphology in="SourceAlpha" operator="dilate" radius="1.500" result="a"/><feComposite in="a" in2="SourceAlpha" operator="out" result="b"/><feFlood flood-color="#fff"/><feComposite in2="b" operator="in"/></filter></svg><div class="nbig" aria-hidden="true">${esc(d.big)}</div>` : ''}${small(src, 'mid')}`);
      const at = (s) => n.querySelector(s), t = at('.ntt'), w = at('.nw3'), q = at('.npt'); t.style.top = at('.nlogo') ? '116px' : '70px';
      fit(t, 984, 172, 84, '标题'); const h = t.offsetTop + t.offsetHeight + 10; at('.rule').style.top = h + 'px'; if (w) w.style.top = h + 16 + 'px'; q.style.top = h + (w ? 96 : 50) + 'px';
      if (at('.nbig')) fit(at('.nbig'), 984, 190, 60, '底部英文');
      if (w && w.scrollWidth>w.clientWidth+1) say('✗封面关键词太长，请缩短');
      if (words3.length>3) say('✗封面关键词最多三组');
      if (!pt.length) say('✗亮点封面请填写 points，或改用路线封面');
      if ([...q.querySelectorAll('h4,p')].some(el=>el.scrollWidth>el.clientWidth+5) || top(q,n)+q.offsetHeight>700)
        say('✗封面亮点占用过多画面，请缩短到每组一个标题和两句短话');
      if (at('.nbig') && at('.nfine') && top(at('.nfine'),n)<1355)
        at('.nbig').style.bottom=(1460-top(at('.nfine'),n))+'px';
      if (at('.nbig') && top(at('.nbig'),n)<1020) say('✗封面底部说明过长，请缩短 sourceShort');
      if (pt.length > 4) say('✗亮点封面最多四组，请把其余内容移到行程页');
      const focus = Subject.cover(n,d,say,'亮点封面');
      Tone.paint(n, at('.veil.t'), d.photo, focus, [at('.nlogo'), t, q], { need: 2.65, pad: 170, max: 0.72 });
      Tone.paint(n, at('.veil.b'), d.photo, focus, [at('.nbig'), at('.nfine')], { side: 'bottom', need: 2.3, pad: 150 });
      quiet(n, d.photo, focus, [t, ...n.querySelectorAll('.npt .p'), at('.nfine')], '封面_旅行亮点');
      out.push({ name: out.length?'02_封面_旅行亮点':'01_封面_旅行亮点', node: n });
    }

    // ---------- 参考行程 ----------
    if (d.plan !== false && days.length) {
      const row = (x, i) => { const sp = x.spots || [], pics = sp.filter((s) => s.photo).slice(0, 3), show = x.photos === true && pics.length > 1, said = sp.filter((s) => s.d), bare = sp.filter((s) => !s.d).map((s) => s.t); return `<div class="r"><div class="dot"></div><div class="lb">Day ${i + 1}</div><div class="bd"><div class="h"><b>${bold(x.t)}${x.sub ? `<span class="cl"><i>｜</i>${bold(x.sub)}</span>` : ''}</b>${x.stay ? `<em>住：${String(x.stay).split(/(?=或)/).map((s) => `<span class="cl">${words(s)}</span>`).join('')}</em>` : ''}</div>${said.map((s) => `<p>${clause(`${s.t}：${s.d}`)}</p>`).join('')}${bare.length ? `<p>${words(bare.join('、'))}</p>` : ''}${lines(x.lines).map((s) => `<p>${clause(s)}</p>`).join('')}${show ? `<div class="ps${pics.length === 2 ? ' two' : ''}">${pics.map((s) => photo(s.photo, crop(s, 1.75))).join('')}</div>` : ''}</div></div>`; };
      const name = lines(d.planTitle || d.title).join('').replace(/\*\*/g, '');
      const make = (from, to, tag) => { const n = page('plan', `${back('')}<div class="sheet"><div class="ttl"><b>${esc(name)}</b><span>${esc(d.plan || '参考行程')}${tag}</span></div><div class="rows">${days.slice(from, to).map((x, i) => row(x, from + i)).join('')}</div>${small(d.source)}</div>`); fit(n.querySelector('.ttl'), 976, 84, 44, '行程标题'); return n; };
      // 天数少就把字放大一点，天数多就缩一点，缩到 0.88 还放不下才分页
      const full = (n) => { const s = n.querySelector('.rows'); for (const [z, gap] of [[1.14, 34], [1.07, 30], [1, 26], [0.96, 22], [0.92, 18], [0.88, 14]]) { s.style.setProperty('--z', z); s.style.gap = gap + 'px'; if (s.scrollHeight <= s.clientHeight + 1) return true; } return false; };
      // 按完整日期分组，长行程可连续分多页。每次先尝试整段，放不下再平分。
      function paginate(from, to) {
        const tag = to-from === days.length ? '' : ' · D'+(from+1)+(to>from+1?'–'+to:'');
        const n = make(from, to, tag);
        if (full(n) || to-from === 1) return [n];
        n.remove();
        const mid = Math.ceil((from+to)/2);
        return [...paginate(from,mid), ...paginate(mid,to)];
      }
      const list = paginate(0,days.length);
      const fits = list.map(full), z = Math.min(...list.map((n) => +n.querySelector('.rows').style.getPropertyValue('--z'))), short = [];  // 分成两张的，字号一样、白纸一样高
      list.forEach((n, i) => {
        if (!fits[i]) say(`✗参考行程${list.length > 1 ? `第 ${i + 1} 张` : ''}放不下，每天少写一两条，或者有的天把 photos 关掉`);
        const s = n.querySelector('.rows'); s.style.setProperty('--z', z);
        n.querySelectorAll('.h > b > .cl').forEach((c) => { if (top(c, n) > top(c.parentNode, n) + 8) c.classList.add('nl'); });  // 副标题整段换到第二行时，前面那条竖线不画。要等字号定了再看
        const used = [...s.children].reduce((a, x) => a + x.offsetHeight, 0), gaps = Math.max(1, s.children.length - 1), gap = Math.max(10, Math.min((s.clientHeight - used) / gaps, 50)); s.style.gap = gap + 'px';
        short.push(s.clientHeight - used - gap * gaps > 130);
        out.push({ name: `${String(out.length+1).padStart(2,'0')}_参考行程${list.length > 1 ? '_'+String(i+1).padStart(2,'0') : ''}`, node: n });
      });
      if (short.every(Boolean)) list.forEach((n) => n.querySelector('.sheet').classList.add('short'));  // 天数少，白纸缩到内容那么高，摆在中间
    }

    // ---------- 每天一页 ----------
    function detail(x, i, sp, part) {
      const ink = !d.back || d.back.foot > 0.55, tag = x.line || plus, n = page(sp.length===1?'day single':'day', `${back('soft')}<div class="hd"><div class="t"><b>D${i + 1} ${bold(x.t)}</b>${x.sub ? `<span>${bold(x.sub)}</span>` : ''}</div>${tag ? `<div class="e" aria-hidden="true">${esc(tag)}</div>` : ''}</div>
        <div class="ls">${sp.map((s) => `<div class="s"><div class="pc">${photo(s.photo, crop(s, sp.length > 2 ? 2.3 : sp.length===1 ? 0.75 : 1.5))}</div><div class="tx"><h3>${TICK}<span>${words(s.t)}</span></h3>${s.d ? `<p>${clause(s.d)}</p>` : ''}</div></div>`).join('')}</div><div class="ft${ink ? ' ink' : ''}">${logo('foot', ink)}${small(d.source, '', '')}</div>`);
      const hd = n.querySelector('.hd'), t = hd.querySelector('.t'), b = t.querySelector('b'), u = t.querySelector('span'), e = hd.querySelector('.e');
      fitLine(b, 952, 78, 52); if (b.scrollWidth > 952) say(`✗第 ${i + 1} 天的标题太长，留八个字以内`);
      if (u) { const free = 952 - b.scrollWidth - 18; u.style.fontSize = '34px'; const f = Math.min(34, (34 * free) / u.scrollWidth); if (f >= 25) u.style.fontSize = f + 'px'; else { t.classList.add('two'); fit(u, 952, 34, 25, '每日副标题'); } }
      if (e) {
        const position = document.createElement('span');
        position.className='dayIndex';
        position.textContent = (part?'续 '+part+'  ·  ':'')+String(i+1).padStart(2,'0')+' / '+String(days.length).padStart(2,'0');
        hd.appendChild(position);
        fit(e, 952-position.offsetWidth-32, t.classList.contains('two') ? 34 : 42, 24, '每日英文');
      }
      // 标题多占一行时整块往下让，竖照按主体框分配图高。
      const y = Math.max(262, Math.ceil(top(hd,n)) + hd.offsetHeight + 40);
      const room = 1132-y-19*(sp.length-1);
      const heights = Subject.heights(sp,room);
      if (!heights && sp.length>1) {
        n.remove();
        return false;
      }
      n.querySelector('.ls').style.top = y + 'px';
      [...n.querySelectorAll('.s')].forEach((r, j) => {
        const each = heights ? heights[j] : room;
        r.style.height = each+'px';
        Subject.place(r.querySelector('.pc .ph'),sp[j],say,'第'+(i+1)+'天「'+sp[j].t+'」');
        const tx = r.querySelector('.tx'), s = r.querySelector('h3 span'), g = document.createRange(); g.selectNodeContents(s);
        const title = r.querySelector('h3');
        // 优先让短地名单行，长地名分行，图框与右边文字保持相同的中心线。
        for (let size=35;size>=29;size-=2) {
          title.style.fontSize=size+'px';
          if(s.offsetHeight <= size*1.45) break;
        }
        Object.assign(s.style, { width: Math.ceil(g.getBoundingClientRect().width) + 1 + 'px', flex: 'none' });  // 名字折成两行时，对勾还是紧挨着字
        if (tx.scrollHeight > each + 4) say(`✗第 ${i + 1} 天「${sp[j].t}」的字太多，说明留两小句，每句十二个字以内`);
      });
      out.push({ name: `${String(out.length+1).padStart(2, '0')}_D${i+1}${part?'_续'+part:''}`, node: n });
      return true;
    }
    days.forEach((x,i)=>{
      if (x.page===false) return;
      const pics=(x.spots||[]).filter(s=>s.photo!==undefined);
      if (!pics.length && d.plan===false) say('✗第'+(i+1)+'天没有配图，请开启行程页或补照片');
      // 四张分成两组双图，避免最后一页只剩一张。
      let part=0;
      while (pics.length) {
        let count=pics.length===4?2:Math.min(3,pics.length);
        while (count>0 && !detail(x,i,pics.slice(0,count),part)) {
          // 三张放不下时，优先将竖拍主图单独放大，保留后两张横图的宽度。
          const first=pics[0].photo, last=pics[count-1].photo;
          count = count===3 && first?.h/first?.w > last?.h/last?.w ? 1 : count-1;
        }
        if (!count) { say('✗第'+(i+1)+'天无法分组'); break; }
        pics.splice(0,count);
        part++;
      }
    });
    if (!d.back && days.length && !D.slots) say('没写底图（back），行程页和每天那几页先用浅色渐变垫着。放一张没有人、天空干净的竖照片会更好看');
    if (out.length > 18) say(`一共 ${out.length} 张，一条笔记可能放不下，发布页说能放几张就挑几张`);
  }
  return { build, looks: Object.keys(LOOK) };
})();
