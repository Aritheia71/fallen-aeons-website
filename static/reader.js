(() => {
  const source = document.getElementById('chapter-source');
  if (!source) return;
  const book = document.getElementById('book'), left = document.getElementById('left-page'), right = document.getElementById('right-page');
  const prev = document.getElementById('previous-page'), next = document.getElementById('next-page'), status = document.getElementById('page-status');
  const mode = document.getElementById('reading-mode');
  const chapter = book.dataset.chapter, saving = !('preview' in book.dataset);
  const total = [...source.children].reduce((sum,block)=>sum+block.textContent.length,0);
  let settled = false;
  // Book text scales with the book, so a smaller window does not mean many more pages.
  if ('scrollRestoration' in history) history.scrollRestoration='manual';
  let pages = [], starts = [], place = 0, spread = 0, step = 0, continuous = matchMedia('(max-width: 900px)').matches;
  // A range preserves inline emphasis when a paragraph continues on the next page.
  function fragment(element, start, end) {
    const clone = element.cloneNode(false), walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
    const nodes = []; let n, offset = 0;
    while((n=walker.nextNode())) { nodes.push({node:n,start:offset,end:offset+n.length}); offset += n.length; }
    if(!nodes.length) return element.cloneNode(true);
    const a=nodes.find(n=>n.end>start)||nodes[nodes.length-1];
    const b=nodes.find(n=>n.end>=end)||nodes[nodes.length-1];
    const range=document.createRange(); range.setStart(a.node,Math.max(0,start-a.start)); range.setEnd(b.node,Math.min(b.node.length,end-b.start));
    clone.append(range.cloneContents()); return clone;
  }
  function paginate() {
    if(continuous) return;
    // Remember the place by its text, so resizing never loses the reader's page.
    let used=0; starts=[]; pages=[]; left.replaceChildren(); right.replaceChildren();
    const size=Math.max(14,Math.min(18,book.clientWidth*.0122))+step;
    left.style.setProperty('--story-size',size+'px'); right.style.setProperty('--story-size',size+'px');
    const fits=()=>left.scrollHeight<=left.clientHeight+1;
    function finish(){ if(left.childNodes.length){pages.push(left.innerHTML);starts.push(used);used+=left.textContent.length;left.replaceChildren();} }
    for(const block of [...source.children]) {
      const trial=block.cloneNode(true); left.append(trial);
      if(fits()) continue;
      trial.remove();
      const text=block.textContent;
      if(!text.trim()) {finish();left.append(block.cloneNode(true));continue;}
      let start=0;
      const breaks=[...text.matchAll(/\S+\s*/g)].map(m=>m.index+m[0].length);
      if(breaks.at(-1)!==text.length) breaks.push(text.length);
      while(start<text.length) {
        const options=breaks.filter(i=>i>start);
        let low=0,high=options.length-1,best=-1;
        while(low<=high) {
          const mid=Math.floor((low+high)/2), piece=fragment(block,start,options[mid]); left.append(piece);
          const ok=fits(); piece.remove();
          if(ok){best=mid;low=mid+1;}else high=mid-1;
        }
        if(best<0) {
          if(left.childNodes.length){finish();continue;}
          // A single very long word must wrap rather than drop text.
          best=0;
        }
        left.append(fragment(block,start,options[best]));start=options[best];
        if(start<text.length) finish();
      }
    }
    finish(); spread=Math.floor(Math.max(0,starts.findLastIndex(start=>start<=place))/2)*2;
    show();
  }
  function show(animate=false) {
    left.innerHTML=pages[spread]||'';right.innerHTML=pages[spread+1]||'';
    prev.disabled=spread===0;next.disabled=spread+2>=pages.length;
    status.textContent=`Pages ${spread+1}–${Math.min(spread+2,pages.length)} of ${pages.length}`;
    left.setAttribute('aria-label',`Page ${spread+1}`);right.setAttribute('aria-label',spread+1<pages.length?`Page ${spread+2}`:'End of chapter');
    if(animate){const el=document.getElementById('spread');el.classList.remove('turning');void el.offsetWidth;el.classList.add('turning');}
  }
  function turn(direction){const target=spread+direction*2;if(target>=0&&target<pages.length){spread=target;place=starts[spread];keep(spread+2>=pages.length);show(true);}}
  prev.addEventListener('click',()=>turn(-1));next.addEventListener('click',()=>turn(1));
  document.addEventListener('keydown',e=>{if(continuous||/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName))return;if(e.key==='ArrowRight'){e.preventDefault();turn(1);}if(e.key==='ArrowLeft'){e.preventDefault();turn(-1);}});
  function keep(finished){if(saving)bookmark.save(chapter,place,total,finished);}
  // In continuous reading the place is the text just below the top of the window.
  const readingLine=90;
  function visiblePlace() {
    let used=0;
    for(const block of source.children) {
      const box=block.getBoundingClientRect(), length=block.textContent.length;
      if(box.bottom>readingLine) return used+Math.round(length*Math.max(0,(readingLine-box.top)/box.height));
      used+=length;
    }
    return used;
  }
  function scrollToPlace() {
    let used=0;
    for(const block of source.children) {
      const length=block.textContent.length;
      if(place>0&&used+length>place) {
        const box=block.getBoundingClientRect();
        scrollBy({top:box.top+box.height*(place-used)/length-readingLine,behavior:'instant'}); return;
      }
      used+=length;
    }
  }
  let scrolled;
  window.addEventListener('scroll',()=>{
    clearTimeout(scrolled);
    scrolled=setTimeout(()=>{
      if(!continuous||!settled) return;
      const now=visiblePlace(), finished=source.getBoundingClientRect().bottom<=innerHeight+40;
      // Going back to the top for the menu does not lose the reader's place.
      if(!now||(Math.abs(now-place)<40&&!finished)) return;
      place=now; keep(finished);
    },250);
  },{passive:true});
  function setMode(){document.body.classList.toggle('reader-continuous',continuous);mode.textContent=continuous?'Two-page book':'Continuous reading';if(!continuous)requestAnimationFrame(paginate);}
  mode.addEventListener('click',()=>{if(continuous)place=visiblePlace()||place;continuous=!continuous;setMode();if(continuous)scrollToPlace();});
  // Full view: only the story on screen. The browser's own full screen is used where it exists.
  const full=document.getElementById('full-view'), page=document.documentElement;
  const isFull=()=>document.body.classList.contains('full-view');
  function setFull(on) {
    if(on===isFull()) return;
    const before=source.getBoundingClientRect().top;
    document.body.classList.toggle('full-view',on);
    full.textContent=on?'Exit full view':'Full view';
    if(continuous&&before<0) scrollBy({top:source.getBoundingClientRect().top-before,behavior:'instant'}); else scrollTo({top:0,behavior:'instant'});
    if(on) page.requestFullscreen?.().catch(()=>{});
    else if(document.fullscreenElement) document.exitFullscreen().catch(()=>{});
    if(!continuous) requestAnimationFrame(paginate);
  }
  full.addEventListener('click',()=>setFull(!isFull()));
  document.addEventListener('fullscreenchange',()=>{if(!document.fullscreenElement)setFull(false);});
  document.addEventListener('keydown',e=>{if(e.key==='Escape')setFull(false);});
  function resume() {
    // Coming back from posting a comment: stay with the comments, not with the bookmark.
    if(location.hash==='#comments') {
      place=Math.min(bookmark.placeIn(chapter),total-1);
      if(!continuous) paginate();
      document.getElementById('comments')?.scrollIntoView({behavior:'instant'});
      setTimeout(()=>{settled=true;},400); return;
    }
    const elsewhere=location.pathname==='/chapters'&&saving?bookmark.next():null;
    if(elsewhere&&elsewhere.id!==chapter) {
      const note=document.getElementById('elsewhere'), link=note.querySelector('a');
      note.querySelector('span').textContent=elsewhere.name; link.href=elsewhere.href;
      if(elsewhere.isNew){note.firstChild.textContent='Next up for you: ';link.textContent='Read it now';}
      note.hidden=false;
    } else if(saving&&(place=Math.min(bookmark.placeIn(chapter),total-1))>0) {
      const note=document.getElementById('resumed'); note.hidden=false;
      if(continuous) scrollToPlace(); else paginate();
      setTimeout(()=>{note.hidden=true;},15000);
      document.getElementById('start-over').addEventListener('click',()=>{
        note.hidden=true; place=0; keep(false);
        if(continuous) scrollTo({top:0,behavior:'instant'}); else {spread=0;show(true);}
      });
    }
    setTimeout(()=>{settled=true;},400);
  }
  function resizeText(delta){step=Math.max(0,Math.min(8,step+delta));source.style.fontSize=17+step+'px';if(!continuous)paginate();document.getElementById('smaller').disabled=step===0;document.getElementById('larger').disabled=step===8;}
  document.getElementById('smaller').addEventListener('click',()=>resizeText(-1));document.getElementById('larger').addEventListener('click',()=>resizeText(1));
  let timer;window.addEventListener('resize',()=>{clearTimeout(timer);timer=setTimeout(paginate,180);});
  document.fonts.ready.then(()=>{document.body.classList.add('reader-ready');setMode();resizeText(0);resume();});
})();
