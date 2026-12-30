// 画报与经典版共用同一份行程和照片数据。全部坐标以渲染前的 CSS 像素计。
const Journal = (() => {
  const pad = n => String(n).padStart(2,'0');
  const palette = d => ({青山:'forest',暖沙:'dune'}[d.look] || 'coast');
  const sun = '<svg viewBox="0 0 48 48" aria-hidden="true">' +
    Array.from({length:12},(_,i)=>`<path transform="rotate(${30*i} 24 24)" d="M24 0V48" stroke="var(--bright-j)" stroke-width="3.6"/>`).join('')+'</svg>';
  function header(left,right) {
    return `<header class="jrun"><span>${sun}${left}</span><span>${right}</span></header>`;
  }
  function fit(el,w,max,min,say,label) {
    if (el && !fitLine(el,w,max,min)) say('✗'+label+'太长，请缩短或换成经典版式');
  }
  function check(n,say,label) {
    const narrow = [...n.querySelectorAll('.jrun,.jrow,.jhead,.jday,.jroute,.jmast')].some(x=>x.scrollWidth>x.clientWidth+2);
    if (narrow || n.scrollHeight>n.clientHeight+2) say('✗'+label+'内容超出版心，请精简标题、站名或署名');
  }
  function photo(p,focus,k) {
    return `<div class="jpic jphoto">${k.photo(p,focus)}</div>`;
  }

  // 独立海报：竖图上下排，横图左右排；照片和文字不会互相遮挡。
  function cover(d,k,out,{w,h,name,low}) {
    const wide=w>h, title=k.lines(d.title), en=k.lines(d.en).join('  ');
    const n=k.add(`<div class="poster journal ${palette(d)} ${h===1920?"reel":""} ${wide?'jwide':'jtall'} ${low?'flip':''}" style="width:${w}px;height:${h}px">
      ${header(bold(d.column || '旅行手记'), k.mark(false)||'')}
      <div class="jcopy">
        ${en?`<div class="jword jfit">${esc(en)}</div>`:''}
        ${title.map(x=>`<h1 class="jfit">${bold(x)}</h1>`).join('')}
        ${d.kicker?`<div class="jdesc">${words(d.kicker)}</div>`:''}
      </div>${photo(d.photo,d.focus,k)}</div>`);
    const width=n.querySelector('.jcopy').clientWidth;
    fit(n.querySelector('.jword'),width,30,22,k.say,'英文');
    const heads=[...n.querySelectorAll('h1')];
    heads.forEach(x=>fit(x,width,wide?115:h<1200?115:158,48,k.say,name+'标题'));
    const px=Math.min(...heads.map(x=>parseFloat(x.style.fontSize)));
    heads.forEach(x=>x.style.fontSize=px+'px');
    if(n.querySelector('.jpic').offsetHeight<h*.42) k.say('✗'+name+'的标题占用空间过大，减少行数');
    check(n,k.say,name);
    out.push({name:'封面_'+name,node:n});
  }

  function build(d,k,out) {
    const {lines,say}=k, days=d.days || [], title=lines(d.title).join('');
    const en=lines(d.en).join('  /  '), time=lines(d.time).join('  ·  ');
    const byline=[k.B.credit,k.B.license].filter(Boolean).map(esc);
    const start=out.length;
    function page(name,type,left,right,content,source=d.source) {
      const fine=[...byline,source && words(source)].filter(Boolean).join('　');
      const n=k.add(`<div class="poster journal ${palette(d)} ${type}">
        ${header(left,right)}${content}
        <footer class="jfoot"><span data-fine>${fine}</span><span class="jcount">00 / 00</span></footer></div>`);
      out.push({name:pad(out.length-start+1)+'_'+name,node:n});
      return n;
    }
    const ride=d.ride && d.ride!=='不画'?d.ride:'';
    const stops=(d.stops||[]).map(esc).join('<i></i>');
    const route=stops || ride ? `<div class="jroute">${ride?'<b>'+esc(ride)+'</b>':''}${stops}</div>`:'';
    const n=page('画报封面','jcover', k.mark(false)||'旅行手记',esc(time),
      `<div class="jmast"><h1 class="jfit">${bold(title)}</h1>
        <div class="jmeta">${en?`<div class="jword jfit">${esc(en)}</div>`:''}
        ${d.sub?`<b class="jfit">${bold(d.sub)}</b>`:''}</div></div>
        ${photo(d.photo,d.focus,k)}${route}${d.note?'<div class="jday">'+words(d.note)+'</div>':''}`,
      days.length && d.plan!==false ? d.sourceShort || d.source : d.source || d.sourceShort);
    const meta=n.querySelector('.jmeta');
    fit(meta.querySelector('.jword'),430,28,22,say,'封面英文');
    fit(meta.querySelector('b'),450,36,24,say,'封面副标题');
    let room=944-meta.offsetWidth;
    if([...title].length>5 && meta.childElementCount) {
      Object.assign(n.querySelector('.jmast').style,{flexDirection:'column',alignItems:'start'});
      Object.assign(meta.style,{flexDirection:'row',justifyContent:'space-between',width:'100%',alignItems:'center'});
      room=966;
    }
    fit(n.querySelector('h1'),room,192,64,say,'封面标题');
    const r=n.querySelector('.jroute');
    if(r) for(let size=36;size>=24;size-=2) {
      r.style.fontSize=size+'px';
      if(r.scrollWidth<=r.clientWidth+1) break;
    }

    Subject.place(n.querySelector('.jpic .ph'),d,say,'画报封面');

    function head(main,sub) {
      return `<div class="jhead"><h2 class="jfit">${bold(main)}</h2>${sub?`<span class="jfit">${bold(sub)}</span>`:''}</div>`;
    }
    function fitHead(p) {
      const s=p.querySelector('.jhead span');
      fit(s,442,34,23,say,'页内副标题');
      fit(p.querySelector('h2'),s?932-s.offsetWidth:965,86,40,say,'页内标题');
    }

    // 有单独照片页的景点在索引只列名字，其他日期保留文字说明。
    const pictured=x=>x.page===false?[]:(x.spots||[]).filter(s=>s.photo);
    function row(x,i) {
      const parts=(x.spots||[]).map(s=>s.t+(s.d && (!s.photo || x.page===false)?'：'+s.d:''));
      const desc=[parts.join('  /  '),...lines(x.lines)].filter(Boolean);
      return `<section class="jstop"><div class="jnum">${pad(i+1)}</div><div>
        <div class="jrow"><h3>${bold(x.t)}</h3>${x.stay?`<b class="jstay">宿 · ${bold(x.stay)}</b>`:''}</div>
        ${x.sub?`<b>${bold(x.sub)}</b>`:''}
        ${desc.length?`<div class="jdetails">${desc.map(words).join('<br>')}</div>`:''}
        </div></section>`;
    }
    function plan(from,to) {
      const slice=days.slice(from,to);
      const pics=slice.flatMap(x=>x.photos===true?pictured(x):[]).slice(0,3);
      const banner=pics.length>=2?pics.map(s=>photo(s.photo,s.focus,k)).join(''):d.back?photo(d.back,d.backFocus || [0.5,0.82],k):'';
      const p=page('行程一览','jplan','行程索引',`DAY ${pad(from+1)} – ${pad(to)}`,
        head(d.planTitle||title,d.plan||'行程一览')+
        (banner?`<div class="jstrip">${banner}</div>`:'')+
        `<div class="jlist">${slice.map((x,j)=>row(x,from+j)).join('')}</div>`);
      fitHead(p);
      const list=p.querySelector('.jlist');
      for(const size of [36,34,32,30,28]) {
        list.style.fontSize=size+'px';
        if(list.scrollHeight<=list.clientHeight+1) return;
      }
      if(to-from>1) {
        p.remove();out.pop();
        const mid=Math.ceil((from+to)/2);
        plan(from,mid);plan(mid,to);
      } else say('✗行程第'+(from+1)+'天内容过长，请精简说明');
    }
    if(d.plan!==false && days.length) plan(0,days.length);

    days.forEach((day,i)=>{
      const spots=pictured(day);
      if(!spots.length && day.page!==false && d.plan===false) say('✗第'+(i+1)+'天没有照片，请开启行程一览或添加照片');
      for(let from=0;from<spots.length;from+=3) {
        const group=spots.slice(from,from+3);
        const lead=group[0].photo;
        const portrait=group.length===3 && lead.h>lead.w;
        const columns=group.map((s,j)=>`<figure>${photo(s.photo,s.focus,k)}
          <figcaption><strong><i>${pad(from+j+1)}</i>${bold(s.t)}</strong>
          ${s.d?`<section>${words(s.d)}</section>`:''}</figcaption></figure>`).join('');
        const extra=(day.spots||[]).filter(s=>!s.photo).map(s=>[s.t,s.d].filter(Boolean).join(' · '));
        const stay=[day.stay?'宿 · '+day.stay:'',...(d.plan===false?[...lines(day.lines),...extra]:[])].filter(Boolean);
        const p=page('D'+(i+1)+(from?'_续'+from/3:''),'jdetail', 'DAY '+pad(i+1),bold(day.line||d.line||title),
          head(day.t,day.sub)+`<div class="jgrid n${group.length} ${portrait?"portrait":""}">${columns}</div>`+
          (stay.length?`<div class="jday">${stay.map(words).join('　')}</div>`:''));
        fitHead(p);
        const pair=portrait?[]:[...p.querySelectorAll('.n3 figure:not(:first-child) figcaption')];
        const height=Math.max(0,...pair.map(x=>x.offsetHeight));
        pair.forEach(x=>x.style.minHeight=height+'px');
        for(const [j,fig] of [...p.querySelectorAll('figure')].entries()) {
          Subject.place(fig.querySelector('.jpic .ph'),group[j],say,group[j].t);
          if(fig.querySelector('.jpic').clientHeight<200) say('✗第'+(i+1)+'天图片空间不足，请精简景点说明');
        }
      }
    });
    out.slice(start).forEach(({node,name},i)=>{
      node.querySelector('.jcount').textContent=pad(i+1)+' / '+pad(out.length-start);
      check(node,say,name);
    });
    if(out.length>18) say('图片较多，可以按地点拆成多套笔记');
  }
  function article(d,p,i,total,k,out) {
    const list=(p.points||[]).map((x,j)=>`<li><i>${pad(j+1)}</i><div>${words(x.t||x)}${x.d?`<small>${words(x.d)}</small>`:''}</div></li>`).join('');
    const n=k.add(`<div class="poster journal ${palette(d)}">
      ${header(bold(d.column||'旅行手记'),k.mark(false)||'')}
      <div class="jhead"><h2 class="jfit">${bold(p.head)}</h2></div>
      ${photo(p.photo,p.focus,k)}<ol class="jpoints">${list}</ol>
      <footer class="jfoot"><span data-fine>${words(p.source||d.source||'')}</span>
      <span class="jcount">${pad(i+1)} / ${pad(total)}</span></footer></div>`);
    fit(n.querySelector('h2'),965,86,40,k.say,'图文标题');
    if(n.querySelector('.jpic').clientHeight<400) k.say('✗第'+(i+1)+'张图文要点过多，请分两页');
    check(n,k.say,p.head);
    out.push({name:'图文_'+pad(i+1)+'_'+p.head,node:n});
  }
  return {build,cover,article};
})();
