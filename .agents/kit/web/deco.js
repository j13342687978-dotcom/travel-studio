// 旅行长图用的装饰：爆炸贴、圆贴、飘带、图钉、印章、小图标、雪、彩旗、星光、海浪、沙丘。全是现画的 SVG，不用外面的素材。
const Deco = (() => {
  // 固定种子的随机数：同一张图每次出来一模一样
  const rng = (seed) => () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  const uid = (() => { let n = 0; return () => 'g' + ++n; })();
  const pts = (list) => list.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`).join('') + 'Z';
  const svg = (w, h, inner, cls = '', style = '') => `<svg class="${cls}" style="${style}" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" xmlns="http://www.w3.org/2000/svg">${inner}</svg>`;
  const stops = (list) => list.map(([o, c, a]) => `<stop offset="${o}" stop-color="${c}"${a === undefined ? '' : ` stop-opacity="${a}"`}/>`).join('');

  // 尖角星形：n 个角，inner 是凹进去的深浅，jitter 是长短不齐的程度
  function star(cx, cy, rx, ry, n, inner, jitter = 0, seed = 7, turn = 0) {
    const r = rng(seed), out = [];
    for (let i = 0; i < n * 2; i++) {
      const a = turn + (Math.PI * i) / n - Math.PI / 2, k = (i % 2 ? inner : 1) * (1 + (r() - 0.5) * 2 * jitter * (i % 2 ? 0.5 : 1));
      out.push([cx + Math.cos(a) * rx * k, cy + Math.sin(a) * ry * k]);
    }
    return out;
  }
  // 爆炸贴：外圈深、中圈亮、里面渐变
  function burst(w, h, { fill = ['#FF5A36', '#E3160B'], rim = '#FFD23F', edge = '#8E0B05', n = 15, inner = 0.74, jitter = 0.13, seed = 11 } = {}) {
    const g = uid(), m = 14, rx = w / 2 - m, ry = h / 2 - m, p = (k) => pts(star(w / 2, h / 2, rx * k, ry * k, n, inner, jitter, seed));
    return svg(w, h, `<defs><radialGradient id="${g}" cx="50%" cy="42%" r="62%">${stops([[0, fill[0]], [1, fill[1]]])}</radialGradient></defs>
      <path d="${p(1)}" fill="${edge}" stroke="${edge}" stroke-width="10" stroke-linejoin="round" opacity=".9" transform="translate(0 5)"/>
      <path d="${p(1)}" fill="${rim}" stroke="${rim}" stroke-width="9" stroke-linejoin="round"/>
      <path d="${p(0.93)}" fill="url(#${g})"/>`, 'burst');
  }
  // 圆形齿边贴
  function seal(d, { fill = ['#FF4B2E', '#D3130A'], ring = '#FFE08A', n = 26, inner = 0.91 } = {}) {
    const g = uid(), c = d / 2;
    return svg(d, d, `<defs><radialGradient id="${g}" cx="42%" cy="34%" r="72%">${stops([[0, fill[0]], [1, fill[1]]])}</radialGradient></defs>
      <path d="${pts(star(c, c + 4, c - 5, c - 5, n, inner))}" fill="#000" opacity=".22"/>
      <path d="${pts(star(c, c, c - 5, c - 5, n, inner))}" fill="url(#${g})" stroke="${ring}" stroke-width="4" stroke-linejoin="round"/>
      <circle cx="${c}" cy="${c}" r="${c * 0.76}" fill="none" stroke="${ring}" stroke-width="2.5" stroke-dasharray="7 6"/>`, 'seal');
  }
  // 两头有豁口的飘带
  const ribbon = (w, h, a, b, notch = 22) => { const g = uid(); return svg(w, h, `<defs><linearGradient id="${g}" x1="0" x2="1">${stops([[0, a], [1, b]])}</linearGradient></defs><path d="M0 0H${w}L${w - notch} ${h / 2}L${w} ${h}H0L${notch} ${h / 2}Z" fill="url(#${g})"/>`, 'ribbon'); };
  // 图钉
  function pin(d = 52, c = ['#FF7A66', '#C4170C']) {
    const g = uid();
    return svg(d, d, `<defs><radialGradient id="${g}" cx="36%" cy="30%" r="75%">${stops([[0, '#FFC2B8'], [0.28, c[0]], [1, c[1]]])}</radialGradient></defs>
      <ellipse cx="${d * 0.36}" cy="${d * 0.8}" rx="${d * 0.26}" ry="${d * 0.09}" fill="#000" opacity=".22"/>
      <path d="M${d * 0.44} ${d * 0.52}L${d * 0.26} ${d * 0.86}" stroke="#8b8f97" stroke-width="4" stroke-linecap="round"/>
      <circle cx="${d * 0.56}" cy="${d * 0.36}" r="${d * 0.29}" fill="url(#${g})"/><ellipse cx="${d * 0.48}" cy="${d * 0.25}" rx="${d * 0.09}" ry="${d * 0.055}" fill="#fff" opacity=".85" transform="rotate(-28 ${d * 0.48} ${d * 0.25})"/>`, 'pin');
  }
  // 四角星光
  const spark = (d, c = '#FFF6D8') => svg(d, d, `<path d="M${d / 2} 0C${d * 0.53} ${d * 0.4} ${d * 0.6} ${d * 0.47} ${d} ${d / 2}C${d * 0.6} ${d * 0.53} ${d * 0.53} ${d * 0.6} ${d / 2} ${d}C${d * 0.47} ${d * 0.6} ${d * 0.4} ${d * 0.53} 0 ${d / 2}C${d * 0.4} ${d * 0.47} ${d * 0.47} ${d * 0.4} ${d / 2} 0Z" fill="${c}"/>`, 'spark');
  // 雪：大小、虚实不一
  function snow(w, h, n = 90, seed = 5) {
    const r = rng(seed); let s = '';
    for (let i = 0; i < n; i++) { const big = r() > 0.88, d = big ? 9 + r() * 13 : 2 + r() * 4.5; s += `<circle cx="${(r() * w).toFixed(0)}" cy="${(r() * h).toFixed(0)}" r="${d.toFixed(1)}" fill="#fff" opacity="${(big ? 0.16 + r() * 0.2 : 0.45 + r() * 0.5).toFixed(2)}"${big ? ' filter="url(#soft)"' : ''}/>`; }
    return svg(w, h, `<defs><filter id="soft"><feGaussianBlur stdDeviation="3.2"/></filter></defs>${s}`, 'snow');
  }
  // 彩旗：一条下垂的绳子上挂三角旗
  function flags(w, h, colors = ['#E5261C', '#FFC93C', '#F28C28', '#C2185B'], n = 15, sag = 0.62) {
    const at = (t) => [w * t, 8 + 4 * sag * h * t * (1 - t) * 0.62], size = w / n; let s = '';
    for (let i = 0; i < n; i++) {
      const [x0, y0] = at((i + 0.1) / n), [x1, y1] = at((i + 0.9) / n), mx = (x0 + x1) / 2, my = (y0 + y1) / 2, c = colors[i % colors.length];
      s += `<path d="M${x0} ${y0}L${x1} ${y1}L${mx + (y0 - y1) * 0.4} ${my + size * 0.98}Z" fill="${c}"/><path d="M${mx} ${my}L${x1} ${y1}L${mx + (y0 - y1) * 0.4} ${my + size * 0.98}Z" fill="#000" opacity=".13"/>`;
    }
    const rope = Array.from({ length: 41 }, (_, i) => at(i / 40)).map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`).join('');
    return svg(w, h, `<path d="${rope}" fill="none" stroke="#fff" stroke-width="3" opacity=".8"/>${s}`, 'flags');
  }
  // 海浪线、沙丘：垫在底色上，淡淡的
  function waves(w, h, c = '#fff', rows = 5) {
    let s = '';
    for (let k = 0; k < rows; k++) { const y = (h * (k + 0.7)) / rows, a = 13 + k * 3; let d = `M-60 ${y}`; for (let x = -60; x < w + 120; x += 120) d += `q30 ${-a} 60 0t60 0`; s += `<path d="${d}" fill="none" stroke="${c}" stroke-width="3" opacity="${0.16 - k * 0.02}"/>`; }
    return svg(w, h, s, 'waves');
  }
  const dunes = (w, h, a, b) => svg(w, h, `<path d="M0 ${h * 0.55}C${w * 0.2} ${h * 0.2} ${w * 0.42} ${h * 0.3} ${w * 0.6} ${h * 0.52}S${w * 0.9} ${h * 0.75} ${w} ${h * 0.45}V${h}H0Z" fill="${a}" opacity=".5"/><path d="M0 ${h * 0.8}C${w * 0.25} ${h * 0.55} ${w * 0.45} ${h * 0.95} ${w * 0.7} ${h * 0.7}S${w * 0.95} ${h * 0.6} ${w} ${h * 0.68}V${h}H0Z" fill="${b}" opacity=".5"/>`, 'dunes');
  // 一笔飞线，绕在标题旁边
  const swoosh = (w, h, c = '#fff') => { const g = uid(); return svg(w, h, `<defs><linearGradient id="${g}" x1="0" x2="1">${stops([[0, c, 0], [0.18, c, 0.95], [0.72, c, 0.95], [1, c, 0]])}</linearGradient></defs><path d="M0 ${h * 0.7}C${w * 0.22} ${h * 1.05} ${w * 0.45} ${h * 0.2} ${w * 0.68} ${h * 0.32}S${w * 0.9} ${h * 0.9} ${w} ${h * 0.25}" fill="none" stroke="url(#${g})" stroke-width="5" stroke-linecap="round"/>`, 'swoosh'); };

  // 小图标，48×48，实心
  const P = {
    bed: 'M5 12a3 3 0 0 1 6 0v11h32a4 4 0 0 1 4 4v11h-6v-5H11v5H5zM14 14h12a5 5 0 0 1 5 5v1H14z',
    food: 'M13 5v13a3 3 0 0 0 2 2.8V43h5V20.800a3 3 0 0 0 2-2.800V5h-3v11h-1.700V5h-2.600v11H13V5zM31 5c-4 2-5.500 8-5.500 14 0 4 1.700 6 4 6.500V43h5V5z',
    bowl: 'M4 23h40c0 9-6 15-12 17v3H16v-3C10 38 4 32 4 23zM15 6c4 3-1 6 2 11h-4c-3-5 2-7 2-11zm9 0c4 3-1 6 2 11h-4c-3-5 2-7 2-11zm9 0c4 3-1 6 2 11h-4c-3-5 2-7 2-11z',
    heart: 'M24 42C10 32 4 25 4 16.500A10.500 10.500 0 0 1 24 12a10.500 10.500 0 0 1 20 4.500C44 25 38 32 24 42z',
    plane: 'M44 8c-2-2-6-1-8.500 1.500L28 17 9 11l-4 4 15 10-7 7-6-1-3 3 8 4 4 8 3-3-1-6 7-7 10 15 4-4-6-19 7.500-7.500C44 13 46 10 44 8z',
    bus: 'M9 6h30a4 4 0 0 1 4 4v26a3 3 0 0 1-3 3v4h-6v-4H14v4H8v-4a3 3 0 0 1-3-3V10a4 4 0 0 1 4-4zm2 7v12h26V13zm2 16a3 3 0 1 0 0 6 3 3 0 0 0 0-6zm22 0a3 3 0 1 0 0 6 3 3 0 0 0 0-6z',
    gift: 'M5 15h9.500C11 13 11 6 16.500 6 21 6 23 11 24 14c1-3 3-8 7.500-8C37 6 37 13 33.500 15H43v9H26v-7h-4v7H5zm3 12h14v16H8zm18 0h14v16H26z',
    nobuy: 'M24 3a21 21 0 1 1 0 42 21 21 0 0 1 0-42zm-9.500 14-1 17.500 20-20A15.500 15.500 0 0 0 14.500 12zm19 0L15 35.800A15.500 15.500 0 0 0 33.500 36zM18 17c0-8 12-8 12 0h-3.500c0-4-5-4-5 0z',
    ok: 'M24 3l17 6v13c0 11-7 19-17 23C14 41 7 33 7 22V9zm-3 28 14-14-4-4-10 10-5-5-4 4z',
    photo: 'M17 9h14l3 5h7a4 4 0 0 1 4 4v19a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4V18a4 4 0 0 1 4-4h7zm7 8a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm0 5a5 5 0 1 1 0 10 5 5 0 0 1 0-10z',
    pin: 'M24 3a16 16 0 0 1 16 16c0 11-12 21-16 26C20 40 8 30 8 19A16 16 0 0 1 24 3zm0 9.500a6.500 6.500 0 1 0 0 13 6.500 6.500 0 0 0 0-13z',
    ship: 'M22 4h4v5h7v8l8 3-5 17c-3 0-4-2-6-2s-3 2-6 2-4-2-6-2-3 2-6 2L7 20l8-3V9h7zM19 13v3l5-2 5 2v-3zM6 40c3 0 4 2 6 2s3-2 6-2 4 2 6 2 3-2 6-2 4 2 6 2 3-2 6-2v4c-3 0-4 2-6 2s-3-2-6-2-4 2-6 2-3-2-6-2-4 2-6 2-3-2-6-2z',
    sun: 'M24 14a10 10 0 1 1 0 20 10 10 0 0 1 0-20zM22 3h4v7h-4zm0 35h4v7h-4zM3 22h7v4H3zm35 0h7v4h-7zM8 11l3-3 5 5-3 3zm24 24 3-3 5 5-3 3zM8 37l5-5 3 3-5 5zm24-24 5-5 3 3-5 5z',
    snow: 'M22 3h4v9l5-4 2.500 3-7.500 6v4l3.500-2 1.500-9.500 4 .6-1 6.400 7.800-4.500 2 3.500-7.800 4.500 6 2.300-1.400 3.700-9-3.300L28.500 24l3.600 2 9-3.300 1.400 3.700-6 2.300 7.800 4.500-2 3.500-7.800-4.500 1 6.400-4 .6-1.500-9.500-3.500-2v4l7.500 6-2.500 3-5-4v9h-4v-9l-5 4-2.500-3 7.500-6v-4l-3.500 2-1.500 9.500-4-.6 1-6.400-7.800 4.500-2-3.500 7.800-4.500-6-2.300 1.400-3.700 9 3.300 3.600-2-3.600-2-9 3.300-1.400-3.700 6-2.300-7.800-4.500 2-3.500 7.800 4.500-1-6.400 4-.6 1.500 9.500 3.500 2v-4l-7.500-6 2.500-3 5 4z',
    spa: 'M15 5c4 4-2 7 1 12h-4c-3-5 2-7 3-12zm10 0c4 4-2 7 1 12h-4c-3-5 2-7 3-12zm10 0c4 4-2 7 1 12h-4c-3-5 2-7 3-12zM4 24c4 0 5 3 8 3s4-3 8-3 5 3 8 3 4-3 8-3 5 3 8 3v5c-4 0-5-3-8-3s-4 3-8 3-5-3-8-3-4 3-8 3-5-3-8-3zm2 11c5 0 4 3 7 3s4-3 8-3 5 3 8 3 4-3 8-3 4 3 5 3l-3 6H9z',
    tent: 'M24 5l3 5 18 31H29l-5-12-5 12H3l18-31z',
    ticket: 'M5 12h38v8a4 4 0 0 0 0 8v8H5v-8a4 4 0 0 0 0-8zm24 4v3h3v-3zm0 6v4h3v-4zm0 7v3h3v-3z',
    group: 'M16 8a7 7 0 1 1 0 14 7 7 0 0 1 0-14zm17 3a6 6 0 1 1 0 12 6 6 0 0 1 0-12zM3 40c0-9 5-15 13-15s13 6 13 15zm28 0c0-6-1.500-10.500-4-14 8-2 18 1 18 14z',
    sim: 'M13 4h16l9 9v27a4 4 0 0 1-4 4H13a4 4 0 0 1-4-4V8a4 4 0 0 1 4-4zm2 18v15h17V22zm3 3h4v3h-4zm7 0h4v3h-4zm-7 6h4v3h-4zm7 0h4v3h-4z',
    guide: 'M10 3h4v42h-4zM16 6h24l-6 8 6 8H16z',
    phone: 'M14 4c2 0 3 1 4 4l2 6c1 2 0 4-1 5l-3 3c2 4 6 8 10 10l3-3c1-1 3-2 5-1l6 2c3 1 4 2 4 4v6c0 3-2 5-5 5C20 45 3 28 3 9c0-3 2-5 5-5z',
    no: 'M24 3a21 21 0 1 0 0 42 21 21 0 0 0 0-42zM13 21h22v6H13z',
    star: 'M24 3l6.300 13.200 14.200 2-10.300 10.200 2.500 14.300L24 35.900l-12.700 6.800 2.500-14.300L3.500 18.200l14.200-2z',
    camel: 'M4 20c2-6 5-7 7-7l3 4c2-6 5-9 8-9s4 4 6 8c2-3 5-3 7 0l2 5 3-6V9c0-3 6-4 7-1l-1 3-3 1v7c0 6-4 9-7 10l-1 14h-3l-2-12H18l-2 12h-3l-1-14c-2-1-3-3-3-6-2 0-3-2-5-3z',
    wave: 'M3 20c5 0 6-5 11-5s6 5 11 5 6-5 11-5 5 5 9 5v6c-5 0-6-5-10-5s-5 5-10 5-6-5-11-5-6 5-11 5zm0 13c5 0 6-5 11-5s6 5 11 5 6-5 11-5 5 5 9 5v6c-5 0-6-5-10-5s-5 5-10 5-6-5-11-5-6 5-11 5z',
  };
  const icon = (k, d = 48, c = 'currentColor') => `<svg class="ico" width="${d}" height="${d}" viewBox="0 0 48 48"><path fill-rule="evenodd" fill="${c}" d="${P[k] || P.star}"/></svg>`;
  return { burst, seal, ribbon, pin, spark, snow, flags, waves, dunes, swoosh, icon, icons: Object.keys(P), rng, star, pts, svg, stops, uid };
})();
