// 大图上的罩色。白字要看得清，又不能像蒙了一层别的颜色：把字底下那一块分成小格，每格从照片自己身上取色、压深一点再罩。
// 天是天的颜色，沙是沙的颜色；近白、奶黄的格子自己没有颜色可取，借旁边格子的。看清楚主要靠字的阴影，罩得轻，不盖成一张色纸。
// Python 给每张大图带一张 16×16 的小色表（tone），和每一格画面花不花（busy）。
const Tone = (() => {
  const lin = (v) => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
  const lum = (c) => 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2]);
  const mix = (a, b, k) => a.map((v, i) => v + (b[i] - v) * k), clip = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
  const hsl = (c) => { const [r, g, b] = c.map((v) => v / 255), hi = Math.max(r, g, b), lo = Math.min(r, g, b), d = hi - lo, l = (hi + lo) / 2; if (d < 1e-4) return [0, 0, l]; const h = hi === r ? ((g - b) / d + 6) % 6 : hi === g ? (b - r) / d + 2 : (r - g) / d + 4; return [h * 60, d / (1 - Math.abs(2 * l - 1)), l]; };
  const rgb = ([h, s, l]) => { const f = (n) => { const k = (n + h / 30) % 12, a = s * Math.min(l, 1 - l); return (l - a * Math.max(-1, Math.min(k - 3, 9 - k, 1))) * 255; }; return [f(0), f(8), f(4)]; };
  const hex = (s) => { const m = String(s).trim().match(/^#([\da-f]{6})$/i); return m ? [0, 2, 4].map((i) => parseInt(m[1].slice(i, i + 2), 16)) : null; };
  const away = (a, b) => Math.abs(((a - b + 540) % 360) - 180);

  // 照片按 cover 铺满：海报上的一点对应小色表的哪里
  const spot = (p, focus, W, H) => { const s = Math.max(W / p.w, H / p.h), dw = p.w * s, dh = p.h * s, ox = (W - dw) * (focus?.[0] ?? 0.5), oy = (H - dh) * (focus?.[1] ?? 0.5); return (x, y) => [((x - ox) / dw) * 16, ((y - oy) / dh) * 16]; };
  const color = (p, at, x, y) => { const [u, v] = at(x, y).map((q) => clip(q - 0.5, 0, 15)), a = Math.floor(u), b = Math.floor(v), c = Math.min(15, a + 1), d = Math.min(15, b + 1), t = (i, j) => p.tone[j * 16 + i]; return mix(mix(t(a, b), t(c, b), u - a), mix(t(a, d), t(c, d), u - a), v - b); };
  const rough = (p, at, x, y) => { const [u, v] = at(x, y).map((q) => clip(Math.floor(q), 0, 15)); return p.busy[v * 16 + u]; };
  // 字真正占的地方：一个文字节点一块，图和路线图按自己的大小。不能用外框，外框常常比字宽一大截
  function ink(n, x) {
    const b = n.getBoundingClientRect(), out = [], put = (q) => { if (q.width > 0 && q.height > 0) out.push([q.left - b.left, q.top - b.top, q.right - b.left, q.bottom - b.top]); };
    if (/^(svg|img)$/i.test(x.tagName)) { put(x.getBoundingClientRect()); return out; }
    x.querySelectorAll('img,svg').forEach((i) => put(i.getBoundingClientRect()));
    const w = document.createTreeWalker(x, NodeFilter.SHOW_TEXT), r = document.createRange(); while (w.nextNode()) if (w.currentNode.textContent.trim() && !w.currentNode.parentElement.closest('svg,filter')) { r.selectNodeContents(w.currentNode); put(r.getBoundingClientRect()); }
    return out;
  }
  // 几块字合起来占多大
  function box(n, els) {
    const r = els.filter(Boolean).flatMap((x) => ink(n, x)).map(([left, top, right, bottom]) => ({ left, top, right, bottom })), b = { left: 0, top: 0 };
    return r.length ? [Math.min(...r.map((q) => q.left)) - b.left, Math.min(...r.map((q) => q.top)) - b.top, Math.max(...r.map((q) => q.right)) - b.left, Math.max(...r.map((q) => q.bottom)) - b.top] : null;
  }
  // 罩多深，白字和它的明暗差才够
  function enough(c, v, need) {
    const ok = (k) => 1.05 / (lum(mix(c, v, k)) + 0.05) >= need; if (ok(0)) return 0; if (!ok(1)) return 1;
    let a = 0, b = 1; for (let i = 0; i < 9; i++) { const m = (a + b) / 2; if (ok(m)) b = m; else a = m; } return b;
  }
  const blur = (g, nx, ny, r) => { const w = Array.from({ length: 2 * Math.ceil(2 * r) + 1 }, (_, i) => Math.exp(-((i - Math.ceil(2 * r)) ** 2) / (2 * r * r))), m = Math.ceil(2 * r), run = (a, dx, dy) => a.map((_, k) => { const x = k % nx, y = Math.floor(k / nx); let s = null, z = 0; w.forEach((q, i) => { const X = x + dx * (i - m), Y = y + dy * (i - m); if (X < 0 || Y < 0 || X >= nx || Y >= ny) return; const v = a[Y * nx + X]; s = s ? s.map((o, j) => o + v[j] * q) : v.map((o) => o * q); z += q; }); return s.map((o) => o / z); }); return run(run(g, 1, 0), 0, 1); };

  // 罩一块：盖住这几块字，再往外慢慢淡掉。need 是白字和背景至少差几倍，max 是最多罩多深；more 是其中要更清楚的一小块 [哪块字, 差几倍]
  function paint(n, veil, p, focus, els, { side = 'top', pad = 240, need = 1.9, width = 1, max = 0.62, floor = 0.55, more = null } = {}) {
    const W = n.offsetWidth, H = n.offsetHeight, t = box(n, els); if (!veil) return; if (!t) { veil.style.display = 'none'; return; } if (!p?.tone) return;
    const css = getComputedStyle(n), mono = p.tone.reduce((a, c) => a + Math.max(...c) - Math.min(...c), 0) / p.tone.length < 2, base = mono ? [[92, 98, 106]] : ['--veil', '--low'].map((k) => hex(css.getPropertyValue(k))).filter(Boolean), at = spot(p, focus, W, H), y0 = side === 'top' ? 0 : Math.max(0, t[1] - pad), y1 = side === 'top' ? Math.min(H, t[3] + pad) : H, X = W * width, nx = 14, ny = Math.max(8, Math.round((y1 - y0) / 50)), g = [];
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
      const px = ((i + 0.5) * X) / nx, py = y0 + ((j + 0.5) * (y1 - y0)) / ny, c = color(p, at, px, py), [h, s, l] = hsl(c), r = rough(p, at, px, py);
      let w = clip(((Math.max(...c) - Math.min(...c)) / 255 - 0.05) / 0.1); if (h > 35 && h < 85 && l > 0.6) w = 0;  // 近白、奶黄的天压深会发灰发土，不拿它自己的颜色
      w *= 1 - clip((r - 12) / 14);  // 人、楼、船的颜色不算，不然一件红衣服会把旁边的雪染红
      g.push({ c, s, l, w, rough: r, h });
    }
    const extra = more && box(n, [more[0]]);
    // 每一格用附近占多数的那种颜色，不取平均：天归天、沙归沙，一件红衣服不会把旁边的雪染红
    const home = hsl(base[0])[0], cell = g.map((q, k) => {
      const X0 = k % nx, Y0 = Math.floor(k / nx), near = [{ h: home, g: 0.3 }];
      for (let dy = -7; dy <= 7; dy++) for (let dx = -6; dx <= 6; dx++) { const x = X0 + dx, y = Y0 + dy; if (x < 0 || y < 0 || x >= nx || y >= ny) continue; const o = g[y * nx + x]; if (o.w > 0.02) near.push({ h: o.h, g: Math.min(o.w, 0.4) * Math.exp(-(dx * dx + dy * dy) / 18) }); }  // 颜色再艳也只算一票，看的是占多少地方
      const h = near.map((a) => [a.h, near.reduce((z, b) => z + b.g * Math.max(0, 1 - away(a.h, b.h) / 40), 0)]).reduce((a, b) => (b[1] > a[1] ? b : a))[0];
      let v = rgb([h, clip(away(h, q.h) < 40 ? q.s * q.w + 0.36 * (1 - q.w) : 0.4, 0.3, 0.58), Math.min(q.l, 0.43)]);
      const b = base.map((x) => [away(hsl(x)[0], h), x]).sort((x, y) => x[0] - y[0])[0]; v = mix(v, b[1], clip(1 - b[0] / 45) * 0.85);  // 和主题色相近的，往主题色靠
      if (mono) v = [...base[0]];  // 黑白照片就用灰，不给它上颜色
      v = mix(v, q.c.map((x) => x * 0.42), clip((0.42 - q.l) / 0.2) * 0.9);  // 本来就暗的（夜色、山影、深色衣服）只往黑里压，不上颜色
      const lv = lum(v), lc = lum(q.c) * 0.75; if (lv > lc) v = v.map((x) => x * ((lc + 0.002) / (lv + 0.002)) ** 0.45);  // 罩上去只许更深，不然夜景上会浮起一层亮蓝
      let want = need; if (extra) { const x = ((X0 + 0.5) * X) / nx, y = y0 + ((Y0 + 0.5) * (y1 - y0)) / ny; want += (more[1] - need) * clip(1 - Math.max(extra[1] - y, y - extra[3], 0) / 110) * clip(1 - Math.max(x - extra[2] - 60, 0) / 280); }
      return { ...q, v, k: Math.max(enough(q.c, v, want), clip((q.rough - 18) / 12) * floor) };  // 亮窗和暗墙挤在一格里，平均下来不亮，字照样看不清，至少罩这么深
    });
    blur(cell.map((q) => q.v), nx, ny, 0.8).forEach((v, k) => { cell[k].v = v; });
    const deep = blur(cell.map((q) => [q.k]), nx, ny, 1.3), art = document.createElement('canvas'), big = document.createElement('canvas'); art.width = nx; art.height = ny; big.width = nx * 8; big.height = ny * 8;
    const ctx = art.getContext('2d'), im = ctx.createImageData(nx, ny);
    // 离字远的那一边罩得更轻
    cell.forEach((q, k) => { const y = y0 + ((Math.floor(k / nx) + 0.5) * (y1 - y0)) / ny, out = side === 'top' ? (y - t[3]) / Math.max(1, y1 - t[3]) : (t[1] - y) / Math.max(1, t[1] - y0), on = 1 - clip(out), px = ((k % nx) + 0.5) * X / nx, far = clip((Math.max(t[0] - px, px - t[2], 0) - 60) / 360), a = Math.min(max, deep[k][0]) * on * on * (3 - 2 * on) * (1 - 0.6 * far); im.data.set([...q.v.map(Math.round), Math.round(a * 255)], k * 4); });
    ctx.putImageData(im, 0, 0); const bx = big.getContext('2d'); bx.imageSmoothingQuality = 'high'; bx.drawImage(art, 0, 0, big.width, big.height);
    Object.assign(veil.style, { left: '0', right: 'auto', width: X + 'px', top: y0 + 'px', bottom: 'auto', height: y1 - y0 + 'px', background: `url(${big.toDataURL()}) 0 0 / 100% 100% no-repeat` });
    // 字的阴影跟着照片走，而且总比背景深，不然夜景上的字边会发光。每块字用它自己底下的颜色
    els.filter(Boolean).forEach((x) => { const q = box(n, [x]); if (!q) return; const own = [0.2, 0.5, 0.8].flatMap((u) => [0.25, 0.75].map((v) => { const X1 = q[0] + (q[2] - q[0]) * u, Y1 = q[1] + (q[3] - q[1]) * v, k = clip(Math.floor(((Y1 - y0) / (y1 - y0)) * ny), 0, ny - 1) * nx + clip(Math.floor((X1 / X) * nx), 0, nx - 1); return cell[k]; })), avg = (f) => [0, 1, 2].map((i) => own.reduce((a, o) => a + f(o)[i], 0) / own.length); let s = mix(avg((o) => o.v), [0, 0, 0], 0.18); const c = avg((o) => o.c); if (lum(s) > lum(c) * 0.6) s = c.map((o) => o * 0.5); x.style.setProperty('--low', `rgb(${s.map(Math.round)})`); });
  }

  // 这一块字底下的画面花不花：人、楼、树、灯光多的地方数字大，天空和海面小。取最花的那一块字
  function busy(n, p, focus, els) {
    if (!p?.tone) return 0; const at = spot(p, focus, n.offsetWidth, n.offsetHeight);
    // 一行字横着切成几段，看最花的那一段：只压住一栋楼的，不会被旁边的天摊薄
    const cut = (t) => { const m = Math.max(1, Math.min(6, Math.round((t[2] - t[0]) / 170))), w = (t[2] - t[0]) / m; return Array.from({ length: m }, (_, i) => [t[0] + w * i, t[1], t[0] + w * (i + 1), t[3]]); };
    return Math.max(0, ...els.filter(Boolean).flatMap((x) => ink(n, x)).flatMap(cut).map((t) => { const [a, b] = at(t[0], t[1]), [c, d] = at(t[2], t[3]); let s = 0, z = 0; for (let j = 0; j < 16; j++) for (let i = 0; i < 16; i++) { const k = Math.max(0, Math.min(c, i + 1) - Math.max(a, i)) * Math.max(0, Math.min(d, j + 1) - Math.max(b, j)); s += p.busy[j * 16 + i] * k; z += k; } return z ? s / z : 0; }));
  }

  return { paint, busy, box };
})();
