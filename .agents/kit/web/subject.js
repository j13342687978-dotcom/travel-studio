// 主体框用原图坐标。背景按 cover 铺满时，只有被裁的那一轴能移动。
const Subject = (() => {
  function focus(item, width, height, obstacles = []) {
    const {photo:p, subject:r} = item;
    if (!r || !p?.w || !width || !height) return item.focus;
    const scale = Math.max(width/p.w, height/p.h);
    const size = [p.w*scale, p.h*scale], frame = [width,height];
    const axis = size[0]-width > 0.01 ? 0 : 1, fixed = 1-axis;
    const shift = Math.max(0, size[axis]-frame[axis]);
    const low = Math.max(0, r[axis+2]*size[axis]-frame[axis]);
    const high = Math.min(shift, r[axis]*size[axis]);
    const result = [...(item.focus || [0.5,0.5])];
    const target = result[axis]*shift;
    // 在所有可行区间里找离原取景最近的位置，包括恰好贴着文字留白的边界。
    const blocked = obstacles.filter(b => b[fixed]-12 < r[fixed+2]*size[fixed] &&
      b[fixed+2]+12 > r[fixed]*size[fixed]).map(b => [
        r[axis]*size[axis]-b[axis+2]-12, r[axis+2]*size[axis]-b[axis]+12
      ]);
    const choices = [target,low,high,...blocked.flat()].filter(x =>
      x>=low-0.01 && x<=high+0.01 && !blocked.some(([a,b]) => x>a && x<b));
    if (!choices.length) return null;
    if (shift>0.01) result[axis] = choices.sort((a,b)=>Math.abs(a-target)-Math.abs(b-target))[0]/shift;
    return result;
  }

  function place(el,item,say,label,obstacles=[]) {
    if (!el || !item.subject || !item.photo?.w) return item.focus;
    const f = focus(item,el.clientWidth,el.clientHeight,obstacles);
    if (!f) {
      const reason = obstacles.length && focus(item,el.clientWidth,el.clientHeight)
        ? '文字或路线遮住主体，精简文案或换一张留白更多的照片'
        : '画框放不下标出的主体，换图或调整分组';
      say('✗'+label+'：'+reason);
      return item.focus;
    }
    el.style.backgroundPosition = f.map(x=>x*100+'%').join(' ');
    return f;
  }

  function cover(node,item,say,label) {
    if (!item.subject) return item.focus;
    const boxes = [...node.querySelectorAll('.nen>div,.ntt,.nsub,.ntime,.nprice>.p,.nnote,.nfine,.nrt,.nlogo,.nw3>span,.npt h4,.npt p,.nbig')]
      .map(x=>Tone.box(node,[x])).filter(Boolean);
    const rule = node.querySelector('.rule');
    if (rule) boxes.push([rule.offsetLeft,rule.offsetTop,rule.offsetLeft+rule.offsetWidth,rule.offsetTop+rule.offsetHeight]);
    return place(node.querySelector(':scope > .ph'),item,say,label,boxes);
  }

  // 先为竖拍主体留足高度，再将余量给同页的横图。
  function minimum(s,width) {
    return s.subject && s.photo?.w ? Math.ceil(width*s.photo.h/s.photo.w*(s.subject[3]-s.subject[1])) : 0;
  }
  function heights(sp,room) {
    const h = sp.map(s=>Math.max(220,minimum(s,sp.length===1?610:642)));
    let left = room-h.reduce((a,b)=>a+b,0);
    if (left<0) return null;
    while(left-->0) h[h.indexOf(Math.min(...h))]++;
    return h;
  }
  return {focus,place,cover,heights};
})();
