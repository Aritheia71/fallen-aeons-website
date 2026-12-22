(() => {
  const viewport=document.querySelector('#map-viewport');
  if(!viewport)return;
  const scene=document.querySelector('#map-scene'),image=document.querySelector('#world-map');
  const pins=[...document.querySelectorAll('.map-pin')],panels=[...document.querySelectorAll('.place-panel')];
  const picker=document.querySelector('#map-location'),prompt=document.querySelector('#map-prompt');
  const zoomLabel=document.querySelector('#map-zoom'),zoomIn=document.querySelector('#map-in'),zoomOut=document.querySelector('#map-out');
  let fit=1,zoom=1,x=0,y=0,ready=false;
  const pointers=new Map();
  const scale=()=>fit*zoom;
  function bounds(){
    const w=image.naturalWidth*scale(),h=image.naturalHeight*scale();
    x=w<=viewport.clientWidth?(viewport.clientWidth-w)/2:Math.min(32,Math.max(viewport.clientWidth-w-32,x));
    y=h<=viewport.clientHeight?(viewport.clientHeight-h)/2:Math.min(32,Math.max(viewport.clientHeight-h-32,y));
  }
  function paint(){
    if(!ready)return;
    bounds();scene.style.transform=`translate(${x}px,${y}px) scale(${scale()})`;
    scene.style.setProperty('--pin-scale',1/scale());
    zoomLabel.textContent=Math.round(zoom*100)+'%';zoomOut.disabled=zoom<=1;zoomIn.disabled=zoom>=6;
  }
  function fitMap(){
    if(!image.naturalWidth)return;
    fit=Math.min((viewport.clientWidth-24)/image.naturalWidth,(viewport.clientHeight-24)/image.naturalHeight);
    zoom=1;x=0;y=0;paint();
  }
  function setZoom(value,cx=viewport.clientWidth/2,cy=viewport.clientHeight/2){
    const before=scale();zoom=Math.max(1,Math.min(6,value));const ratio=scale()/before;
    x=cx-(cx-x)*ratio;y=cy-(cy-y)*ratio;paint();
  }
  function selectPlace(key,recenter=true){
    const pin=pins.find(p=>p.dataset.place===key);
    panels.forEach(p=>p.hidden=p.id!==key);prompt.hidden=!!pin;picker.value=pin?key:'';
    pins.forEach(p=>p.setAttribute('aria-pressed',String(p===pin)));
    if(pin&&recenter){
      zoom=Math.max(2,zoom);
      x=viewport.clientWidth/2-Number(pin.dataset.x)/100*image.naturalWidth*scale();
      y=viewport.clientHeight/2-Number(pin.dataset.y)/100*image.naturalHeight*scale();paint();
    }
  }
  function start(){
    if(ready||!image.naturalWidth)return;
    ready=true;viewport.classList.add('map-enhanced');scene.style.width=image.naturalWidth+'px';
    pins.forEach(pin=>{pin.style.left=pin.dataset.x+'%';pin.style.top=pin.dataset.y+'%';pin.addEventListener('click',()=>selectPlace(pin.dataset.place,false));});
    panels.forEach(p=>p.hidden=true);fitMap();
  }
  image.addEventListener('load',start);if(image.complete)start();
  zoomIn.addEventListener('click',()=>setZoom(zoom*1.35));zoomOut.addEventListener('click',()=>setZoom(zoom/1.35));
  document.querySelector('#map-fit').addEventListener('click',fitMap);
  document.querySelector('#map-pins').addEventListener('click',e=>{const visible=e.currentTarget.getAttribute('aria-pressed')!=='true';e.currentTarget.setAttribute('aria-pressed',visible);pins.forEach(p=>p.hidden=!visible);});
  picker.addEventListener('change',()=>selectPlace(picker.value));
  viewport.addEventListener('wheel',e=>{e.preventDefault();const r=viewport.getBoundingClientRect();setZoom(zoom*Math.exp(-e.deltaY*.0015),e.clientX-r.left,e.clientY-r.top);},{passive:false});
  viewport.addEventListener('keydown',e=>{
    if(e.target!==viewport)return;
    if(['+','=','-','0','ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key))e.preventDefault();
    if(e.key==='+'||e.key==='=')setZoom(zoom*1.35);
    if(e.key==='-')setZoom(zoom/1.35);
    if(e.key==='0')fitMap();
    if(e.key==='ArrowLeft')x+=60;if(e.key==='ArrowRight')x-=60;
    if(e.key==='ArrowUp')y+=60;if(e.key==='ArrowDown')y-=60;paint();
  });
  function position(e){const r=viewport.getBoundingClientRect();return {x:e.clientX-r.left,y:e.clientY-r.top};}
  viewport.addEventListener('pointerdown',e=>{
    if(e.target.closest('button')||e.button!==0)return;
    pointers.set(e.pointerId,position(e));viewport.setPointerCapture(e.pointerId);viewport.classList.add('dragging');
  });
  viewport.addEventListener('pointermove',e=>{
    if(!pointers.has(e.pointerId))return;
    const old=[...pointers.values()],previous=pointers.get(e.pointerId);pointers.set(e.pointerId,position(e));
    const current=[...pointers.values()];
    if(current.length===1){x+=current[0].x-previous.x;y+=current[0].y-previous.y;paint();}
    else if(current.length===2){
      const distance=a=>Math.hypot(a[1].x-a[0].x,a[1].y-a[0].y);
      const mid=a=>({x:(a[0].x+a[1].x)/2,y:(a[0].y+a[1].y)/2});
      const a=mid(old),b=mid(current),d=distance(old);
      if(d>0){setZoom(zoom*distance(current)/d,a.x,a.y);x+=b.x-a.x;y+=b.y-a.y;paint();}
    }
  });
  ['pointerup','pointercancel','lostpointercapture'].forEach(type=>viewport.addEventListener(type,e=>{pointers.delete(e.pointerId);if(!pointers.size)viewport.classList.remove('dragging');}));
  new ResizeObserver(()=>{if(ready)fitMap();}).observe(viewport);
})();
