// 信息卡：视频和海报共用同一份。每种卡返回 [节点, 一串按时间更新的函数]；海报只要最后的样子，把时间拨到很后面就行。
const Kit = (() => {
  const clamp = (x) => (x < 0 ? 0 : x > 1 ? 1 : x);
  const ease = (x) => 1 - (1 - x) ** 3;
  const io = (x) => (x < 0.5 ? 4 * x ** 3 : 1 - (-2 * x + 2) ** 3 / 2);
  const back = (x) => 1 + 2.2 * (x - 1) ** 3 + 1.2 * (x - 1) ** 2;
  const at = (t, a, d) => clamp((t - a) / d);
  const n2 = (x) => Math.round(x * 1000) / 1000;
  const state = { log: '', issues: [], host: document.body };

  function put(node, key, val) {
    state.log += val + '|';
    const c = (node._c ??= {});
    if (c[key] === val) return;
    c[key] = val;
    if (key === 'text') node.textContent = val; else node.style[key] = val;
  }
  // 进场：淡入加一点点上浮，0.4 秒内停稳；z 是退场时刻（硬切的场不用退，跟着画面一起换）
  const rise = (node, a, { d = 0.4, y = 18, z = null } = {}) => (t) => {
    const e = ease(at(t, a, d)), o = z === null ? 1 : 1 - at(t, z - 0.22, 0.22);
    put(node, 'opacity', String(n2(e * o)));
    put(node, 'transform', `translateY(${n2((1 - e) * y)}px)`);
  };
  const pop = (node, a) => (t) => { const x = at(t, a, 0.32); put(node, 'opacity', String(n2(clamp(x * 3)))); put(node, 'transform', `scale(${n2(x ? 0.6 + 0.4 * back(x) : 0.6)})`); };
  const dim = (node, a, low = 0.3) => (t) => put(node, 'opacity', String(n2(low + (1 - low) * ease(at(t, a, 0.3)))));
  // 数字从 0 数上来；先把最后的数写上，量宽度才准
  const count = (node, a, to, digits, d = 0.7) => {
    const show = (v) => v.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits });
    node.textContent = show(to);
    return (t) => put(node, 'text', show(to * ease(at(t, a, d))));
  };
  // 还没轮到的数不画出来，免得暂停时看到「0 元」
  const wait = (node, a) => (t) => put(node, 'opacity', t < a ? '0' : '1');

  // ---------- 信息卡 ----------
  const num = (v) => { const m = String(v).replace(/,/g, '').match(/^-?\d+(\.\d+)?$/); return m ? { v: parseFloat(m[0]), d: (m[1] || '.').length - 1 } : null; };
  const cents = (x) => Math.round(x * 100) / 100, places = (x) => (String(cents(x)).split('.')[1] || '').length;
  const hour = (s, blank = 9) => { if (/【/.test(String(s))) return blank; const [h, m] = String(s).split(':').map(Number); return h + (m || 0) / 60; };  // 占位还没换的先画个大概
  const always = (s) => /^(全天|24 ?小时)$/.test(String(s ?? '').trim());
  const CARD = {
    ways(c) {
      const cols = c.cols || ['怎么去', '多久', '多少钱', '最晚'], keys = ['name', 'time', 'price', 'last'].slice(0, cols.length);
      const grid = `grid-template-columns:${['minmax(0,1.35fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,1fr)'].slice(0, cols.length).join(' ')}`;
      const node = el(`<div class="ways"><div class="row th" style="${grid}">${cols.map((x) => `<span class="c">${words(x)}</span>`).join('')}</div>${c.rows.map((r) => `<div class="row" style="${grid}"><div class="bg"></div>${keys.map((k, j) => `<span class="c ${j ? '' : 'c0'} ${r.best === k ? 'best' : ''}">${words(r[k] ?? '—')}</span>`).join('')}</div>`).join('')}</div>`);
      const rows = [...node.querySelectorAll('.row:not(.th)')], f = [];
      rows.forEach((r, i) => {
        const a = c.times[i], z = c.times[i + 1] ?? a + 1.4, bg = r.firstElementChild;
        [...r.children].slice(1).forEach((x) => f.push(dim(x, a)));
        f.push((t) => put(bg, 'opacity', String(n2(ease(at(t, a, 0.25)) * (1 - at(t, z, 0.3))))));
      });
      return [node, f];
    },
    list(c) {
      const node = el(`<div class="list">${c.rows.map((r, i) => `<div class="row"><div class="n">${i + 1}</div><div><div class="t">${words(r.t)}</div>${r.d ? `<div class="d">${words(r.d)}</div>` : ''}</div></div>`).join('')}</div>`);
      return [node, [...node.children].map((r, i) => dim(r, c.times[i], 0.32))];
    },
    price(c) {
      const v = c.rows.map((r) => num(r.amount)), max = Math.max(...v.map((x) => x?.v || 0), 1), sum = cents(v.reduce((a, x) => a + (x?.v || 0), 0)), unit = c.unit || '元';
      const total = c.total === false ? null : c.total || { name: '一共' };
      const node = el(`<div class="price">${c.rows.map((r, i) => `<div class="row"><div class="name">${words(r.name)}${r.note ? `<small>${words(r.note)}</small>` : ''}</div><div class="track"><div class="bar" style="width:${((v[i]?.v || 0) / max) * 100}%"></div></div><div class="amt"><span></span><small>${v[i] ? esc(unit) : ''}</small></div></div>`).join('')}${total ? `<div class="row total"><div class="name">${words(total.name || '一共')}${total.note ? `<small>${words(total.note)}</small>` : ''}</div><div class="amt"><span></span><small>${esc(unit)}</small></div></div>` : ''}</div>`);
      const f = [], rows = [...node.children];
      c.rows.forEach((r, i) => {
        const a = c.times[i], amt = rows[i].querySelector('.amt'), s = amt.firstElementChild, bar = rows[i].querySelector('.bar');
        f.push(dim(rows[i], a, 0.42), wait(amt, a), (t) => put(bar, 'transform', `scaleX(${n2(ease(at(t, a, 0.6)))})`));
        if (v[i]) f.push(count(s, a, v[i].v, v[i].d)); else s.textContent = r.amount;
      });
      if (total) {
        const a = (c.times[c.times.length - 1] ?? 0) + 0.7, last = rows[rows.length - 1], s = last.querySelector('.amt span'), given = total.amount === undefined ? { v: sum, d: places(sum) } : num(total.amount) || { v: sum, d: places(sum) };
        if (total.amount !== undefined && Math.abs(given.v - sum) > 0.01 && !total.note) state.issues.push(`✗花费卡的合计写的是 ${total.amount}，各项加起来是 ${sum}。有别的算法就在 total 里写 note`);
        f.push(rise(last, a, { y: 10 }), count(s, a, given.v, given.d));
      }
      return [node, f];
    },
    hours(c) {
      const lo = c.from ?? 6, hi = c.to ?? 24, X = (h) => ((h - lo) / (hi - lo)) * 100, tick = [], edge = (h) => (X(h) > 94 ? -100 : X(h) < 6 ? 0 : -50);
      for (let h = Math.ceil(lo / 3) * 3; h <= hi; h += hi - lo > 14 ? 6 : 3) tick.push(h);
      const node = el(`<div class="hours"><div class="axis">${tick.map((h) => `<i style="left:${X(h)}%;transform:translateX(${edge(h)}%)">${h > 24 ? '次日' + (h - 24) : h}点</i>`).join('')}</div>${c.rows.map((r) => {
        const all = always(r.open), a = all ? lo : hour(r.open);
        let z = all ? hi : hour(r.close, 18); if (z <= a) z += 24;
        let l = r.last && !all ? hour(r.last, 17) : null; if (l !== null && l < a) l += 24;
        if (!all && !r.close) state.issues.push(`✗「${r.name}」没写几点关门（close）`);
        if (z > hi + 0.01 || a < lo - 0.01) state.issues.push(`✗开放时间条画不下「${r.name}」，把 from、to 放宽`);
        // 「最晚几点进场」写在红线正下方，一眼对得上；红线靠左时改成往右写
        const tip = r.last && !all ? `最晚 ${r.last} 进场` : '', left = l !== null && X(l) < 45;
        const tag = tip || r.note ? `<div class="tag">${tip ? `<b style="${left ? `left:${X(l)}%` : `right:${100 - X(l)}%`}">${esc(tip)}</b>` : ''}${r.note ? `<i style="${tip && left ? 'right:0' : 'left:0'}">${words(r.note)}</i>` : ''}</div>` : '';
        return `<div class="row"><div class="name">${words(r.name)}</div><div class="track"><div class="bar${X(z) > 68 ? ' l' : ''}" style="left:${X(a)}%;width:${X(z) - X(a)}%"><span>${all ? '全天开放' : `${esc(r.open)}–${esc(r.close)}`}</span></div>${l !== null ? `<div class="last" style="left:${X(l)}%"></div>` : ''}</div>${tag}</div>`;
      }).join('')}</div>`);
      const f = [];
      node._fit = () => node.querySelectorAll('.bar').forEach((b) => { b.classList.remove('out'); b.classList.toggle('out', b.firstElementChild.offsetWidth + 10 > b.clientWidth); });  // 条子太短，时间写到外面
      [...node.querySelectorAll('.row')].forEach((r, i) => {
        const a = c.times[i], bar = r.querySelector('.bar'), l = r.querySelector('.last'), g = r.querySelector('.tag');
        f.push(dim(r.querySelector('.name'), a), (t) => { const p = ease(at(t, a, 0.6)); put(bar, 'clipPath', p < 1 ? `inset(0 ${n2((1 - p) * 100)}% 0 0)` : 'none'); });
        if (l) f.push((t) => put(l, 'opacity', String(n2(at(t, a + 0.55, 0.2)))));
        if (g) f.push(rise(g, a + 0.6, { y: 8 }));
      });
      return [node, f];
    },
    facts(c) {
      const node = el(`<div class="facts">${c.rows.map((r) => `<div class="row"><div class="num"><span></span><small>${esc(r.unit || '')}</small></div><div class="t">${words(r.t)}</div></div>`).join('')}</div>`), f = [];
      c.rows.forEach((r, i) => {
        const s = node.children[i].querySelector('.num span'), v = num(r.n);
        f.push(dim(node.children[i], c.times[i], 0.22));
        if (v && v.v > 9 && !/^(19|20)\d\d$/.test(String(r.n)) && !(/^\d{3,4}$/.test(String(r.n)) && /^年(?!费|票|卡)/.test(r.unit || ''))) f.push(count(s, c.times[i], v.v, v.d)); else s.textContent = r.n;
      });
      return [node, f];
    },
    day(c) {
      const node = el(`<div class="day"><div class="rail"><b></b></div>${c.rows.map((r) => `<div class="row"><div class="time">${esc(r.time)}</div><div class="pin"></div><div><div class="t">${words(r.t)}</div>${r.d ? `<div class="d">${words(r.d)}</div>` : ''}</div></div>`).join('')}</div>`);
      const bar = node.querySelector('.rail b'), rows = [...node.querySelectorAll('.row')], n = rows.length, f = rows.map((r, i) => dim(r, c.times[i], 0.3));
      f.push((t) => { let k = 0; for (let i = 1; i < n; i++) k += io(at(t, c.times[i] - 0.35, 0.35)); put(bar, 'transform', `scaleY(${n2(n > 1 ? k / (n - 1) : 1)})`); });
      return [node, f];
    },
    route(c, box) {
      // 高的格子竖着排：点左右错开，地名紧跟在点的右边；矮的格子横着排
      const n = c.stops.length, tall = box.h > 640, W = box.w, H = tall ? Math.min(box.h, 230 * n) : box.h, node = el(`<div class="route" style="height:${H}px"></div>`);
      const P = c.stops.map((_, i) => (tall ? { x: i % 2 ? W * 0.42 : W * 0.22, y: 52 + (i * (H - 150)) / Math.max(1, n - 1) } : { x: 40 + (i * (W - 80)) / Math.max(1, n - 1), y: H * (i % 2 ? 0.63 : 0.33) }));
      const piece = (a, b) => (tall ? `C${a.x} ${(a.y + b.y) / 2} ${b.x} ${(a.y + b.y) / 2} ${b.x} ${b.y}` : `C${(a.x + b.x) / 2} ${a.y} ${(a.x + b.x) / 2} ${b.y} ${b.x} ${b.y}`);
      if (tall && c.stops.some((s) => s.by)) node._max = (H - 150) / Math.max(1, n - 1) / 119;  // 站多的时候字要跟着缩，不然「坐什么车」那块牌子会盖住站名
      const full = `M${P[0].x} ${P[0].y}` + P.slice(1).map((p, i) => piece(P[i], p)).join('');
      node.innerHTML = `<svg viewBox="0 0 ${W} ${H}"><path d="${full}" fill="none" stroke="var(--line)" stroke-width="10" stroke-linecap="round"/><path class="go" d="${full}" fill="none" stroke="var(--accent)" stroke-width="10" stroke-linecap="round"/>${P.map((p) => `<circle cx="${p.x}" cy="${p.y}" r="15" fill="var(--card)" stroke="var(--primary)" stroke-width="8"/>`).join('')}<circle class="me" r="17" fill="var(--accent)" stroke="var(--card)" stroke-width="6"/></svg>`;
      const go = node.querySelector('.go'), me = node.querySelector('.me'), L = [0], f = [];
      state.host.appendChild(node);
      for (let i = 1; i < n; i++) { const q = document.createElementNS('http://www.w3.org/2000/svg', 'path'); q.setAttribute('d', `M${P[i - 1].x} ${P[i - 1].y}` + piece(P[i - 1], P[i])); L.push(L[i - 1] + q.getTotalLength()); }
      const sum = go.getTotalLength();
      go.style.strokeDasharray = `${sum} ${sum}`;
      c.stops.forEach((s, i) => {
        const d = el(`<div class="stop"><b>${words(s.name)}</b>${s.note ? `<i>${words(s.note)}</i>` : ''}</div>`);
        if (tall) Object.assign(d.style, { left: P[i].x + 52 + 'px', top: P[i].y + 'px', width: W - P[i].x - 60 + 'px', fontSize: '1.24em', display: 'flex', alignItems: 'baseline', gap: '.55em', whiteSpace: 'nowrap', transform: 'translateY(-.64em)' });
        else {
          const w = Math.min((W - 80) / Math.max(1, n - 1) * 1.6, 330), x = Math.min(Math.max(P[i].x - w / 2, 0), W - w);
          Object.assign(d.style, { left: x + 'px', width: w + 'px', textAlign: x === 0 ? 'left' : x >= W - w - 0.5 ? 'right' : 'center' });
          if (i % 2) d.style.top = P[i].y + 26 + 'px'; else d.style.bottom = H - P[i].y + 24 + 'px';
        }
        node.appendChild(d);
        f.push(dim(d, c.times[i], 0.42));
        if (i && s.by) {  // 怎么走写成小牌子，压在两站中间的线上
          const q = go.getPointAtLength((L[i - 1] + L[i]) / 2), b = el(`<div class="by"><span>${words(s.by)}</span></div>`), w = tall ? W * 0.4 : Math.min(300, ((W - 80) / Math.max(1, n - 1)) * 0.84);
          node.appendChild(b);
          Object.assign(b.style, { left: Math.max(0, q.x - w / 2) + 'px', width: w + 'px', top: q.y + 'px', transform: 'translateY(-50%)' });
          f.push((t) => put(b, 'opacity', String(n2(at(t, c.times[i] - 0.45, 0.25)))));
        }
      });
      if (c.hint !== false) node.appendChild(el('<div class="hint">示意图，不按比例</div>'));
      // 站名挤到一起了没有：横排时隔一站的两个名字在同一边，量一下真实宽度
      node._check = (no) => {
        const box = [...node.querySelectorAll('.stop')].map((d) => { const q = [...d.children].map((x) => { const r = document.createRange(); r.selectNodeContents(x); return r.getBoundingClientRect(); }); return { left: Math.min(...q.map((r) => r.left)), right: Math.max(...q.map((r) => r.right)) }; });
        for (let i = 0; !tall && i + 2 < n; i++) if (box[i].right + 14 > box[i + 2].left) state.issues.push(`✗${no}的站名挤在一起了：${c.stops[i].name.replace(/\*/g, '')}、${c.stops[i + 2].name.replace(/\*/g, '')}。名字改短，或者分成两场`);
      };
      f.push((t) => {
        let len = 0;
        for (let i = 1; i < n; i++) len += (L[i] - L[i - 1]) * io(at(t, c.times[i] - 0.6, 0.6));
        const q = go.getPointAtLength(len);
        put(go, 'strokeDashoffset', String(n2(sum - len)));
        put(me, 'transform', `translate(${n2(q.x)}px,${n2(q.y)}px)`);
      });
      return [node, f];
    },
  };

  // 卡片放进给定的格子里：先用大字，放不下再一档一档缩，缩到底还放不下就报出来；有富余就把行距撑开，不留一大块空
  function place(node, box, no, big, loose = 1, drop = 0.12 * loose) {
    node.classList.add('card');
    Object.assign(node.style, { left: box.x + 'px', right: 'auto', width: box.w + 'px', top: box.y + 'px' });
    const wide = (q) => [...node.querySelectorAll(q)].some((x) => x.scrollWidth > x.clientWidth + 1 && x.clientWidth > 0);
    const over = () => { node._fit?.(); return node.scrollHeight > box.h + 1 || node.scrollWidth > box.w + 1 || wide('.c,.name,.num,.t,.d,.amt,.time,.stop'); };
    // 数字太长：两列放不下就改成一列，数字才不会缩得太小
    const facts = node.classList.contains('facts');
    if (facts) {
      node.style.setProperty('--k', n2(big)); node.style.setProperty('--n', '0.75');
      if (wide('.num')) { node.style.gridTemplateColumns = 'minmax(0, 1fr)'; if (![1, 0.9, 0.8, 0.7, 0.6].some((m) => { node.style.setProperty('--n', String(m)); return !over(); })) node.style.gridTemplateColumns = ''; }
      node.style.setProperty('--n', '1');
    }
    let k = Math.min(big, node._max || 9);
    for (; k >= 0.7; k -= 0.03) {
      node.style.setProperty('--k', n2(k));
      for (let m = 1; m >= 0.5; m -= 0.1) { node.style.setProperty('--n', n2(m)); if (!wide('.num')) break; }  // 数字太宽只缩数字
      if (!over()) break;
    }
    if (over()) state.issues.push(`✗${no}的卡片放不下，字会被切掉。` + (node.classList.contains('route') ? '站名留六个字以内，说明写短一点' : '少写几行或拆成两场'));
    else if (k < 0.8) state.issues.push(`${no}的卡片字缩得比较小（${Math.round(k * 36)} 像素），删几个字会更清楚`);
    node._check?.(no);
    const rows = [...node.children].filter((x) => x.classList.contains('row')), room = box.h - node.scrollHeight;
    if (rows.length > 1 && !node.classList.contains('ways') && !facts && room > 40) {
      const gap = parseFloat(getComputedStyle(node).rowGap) || 0;
      node.style.rowGap = gap + Math.min((room * 0.62 * loose) / (rows.length - 1), 30 * k * loose) + 'px';
    }
    const pins = node.querySelectorAll('.pin'), rail = node.querySelector('.rail');
    if (rail && pins.length) {  // 竖线从第一个点画到最后一个点，不多不少
      const top = (x) => { let y = x.offsetHeight / 2, q = x; while (q && q !== node) { y += q.offsetTop; q = q.offsetParent; } return y; };
      Object.assign(rail.style, { top: top(pins[0]) + 'px', bottom: 'auto', height: top(pins[pins.length - 1]) - top(pins[0]) + 'px', left: pins[0].offsetLeft + pins[0].offsetWidth / 2 - 2.5 + 'px' });
    }
    node.style.top = box.y + Math.min((box.h - node.scrollHeight) / 2, box.h * drop) + 'px';
  }

  return { clamp, ease, io, at, n2, put, rise, pop, dim, count, CARD, place, state };
})();
