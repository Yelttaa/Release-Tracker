import {home,navigation,duration,unread,releases,btn,escape as safe,title,short,clock} from './ui.js'
import {repos,alerts,transfers,settings,sheet,repoList} from './pages.js'
import {icon} from './art.js'

const $=sel=>document.querySelector(sel)
const view=$('#view'),nav=$('nav'),dlg=$('dialog'),toast=$('#toast')
const tabs=['home','repo','bell','download','settings']
const cacheKey='rt-demo'
let etag='',lastSync=0
let state,page='home',filter='all',query='',alertFilter='all',popup='',item='',busy=false
let lastSheet,lastBody,revision,offline=false,nextSync=0,stamp='',timer,toastTimer,noticeTimer,sequence=0
let lastNotice=localStorage.getItem('rt-notice')
function message(text){
  if(!text)return
  ;(dlg.open?dlg:$('#phone')).append(toast)
  toast.textContent=text
  clearTimeout(toastTimer)
  toastTimer=setTimeout(()=>toast.textContent='',2900)
}
function notice(n){
  $('#notice')?.remove()
  clearTimeout(noticeTimer)
  $('#phone').insertAdjacentHTML('beforeend',btn('detail','<img src="/logo.svg" width="38" alt=""><span class="grow"><strong>Release Tracker · Démo</strong>'+safe(n.text)+'</span>'+icon('right',16),'notice','',n.release))
  $('.notice').id='notice'
  noticeTimer=setTimeout(()=>$('#notice')?.remove(),6800)
}
function updateBadge(n){
  if(n)navigator.setAppBadge?.(n).catch(()=>{})
  else navigator.clearAppBadge?.().catch(()=>{})
}
function tick(){
  if(!state)return
  if($('#next'))$('#next').textContent=offline?'En pause':state.next>Date.now()?'Dans '+duration((state.next-Date.now())/1000):'Imminent'
}
function readOnly(){
  for(const control of document.querySelectorAll('[data-action],input[data-hour],form[data-form=add] button')){
    const name=control.dataset.action
    if(!name||['add','pc','pair','open','check','star','read','readAll','ignore','remind','download','pref','color','revoke','logout','pause','resume','cancel','follow','withdraw','publish','test','confirm'].includes(name)){
      control.disabled=offline
    }
  }
}
function render(animated=false){
  if(!state)return
  const hash=page
  const body={
    home:()=>home(state,offline),repo:()=>repos(state,filter,query),bell:()=>alerts(state,alertFilter),
    download:()=>transfers(state,offline),settings:()=>settings(state)
  }[page]()
  if(view.dataset.render!==hash||lastBody!==body){
    const focus=document.activeElement
    const focused=focus?.id==='query'
    const cursor=focused?focus.selectionStart:0
    view.innerHTML=body
    view.dataset.render=hash
    lastBody=body
    if(focused&&$('#query')){$('#query').focus({preventScroll:true});$('#query').setSelectionRange(cursor,cursor)}
  }
  if(animated){view.classList.remove('enter');void view.offsetWidth;view.classList.add('enter')}
  const bar=navigation(state,page)
  if(nav.innerHTML!==bar)nav.innerHTML=bar
  nav.hidden=false
  $('#offline').hidden=!offline
  if(offline)$('#offline').textContent='Hors ligne · Données du '+short(lastSync)+' à '+clock(lastSync)
  if(dlg.open&&!$('.pincode')&&['devices','diag','detail','repoInfo','history'].includes(popup)){
    const [,html]=sheet(state,popup,item,offline)
    const content=$('#sheet-body')
    if(content&&lastSheet!==html){
      const offset=dlg.scrollTop
      content.innerHTML=html
      lastSheet=html
      dlg.scrollTop=offset
    }
  }
  readOnly()
  document.documentElement.dataset.tone=state.prefs.color
  tick()
  $('#splash').hidden=true
}
function hide(){
  popup='';item=''
  $('#phone').append(toast)
  if(dlg.open)dlg.close()
  dlg.replaceChildren()
}
function modal(heading,body){
  $('#phone').append(toast)
  dlg.innerHTML='<div class="handle"><h2 id="modal-title">'+safe(heading)+'</h2>'+btn('close',icon('cross'),'round','Fermer')+'</div><div id="sheet-body">'+body+'</div>'
  lastSheet=body
  if(!dlg.open)dlg.showModal()
  dlg.scrollTop=0
  readOnly()
}
function show(type,id=''){
  popup=type;item=id
  const content=sheet(state,type,id,offline)
  if(content)modal(...content)
}
function go(name){
  if(!state||!tabs.includes(name))return
  hide()
  if(name!=='repo'){query='';filter='all'}
  if(name!=='bell')alertFilter='all'
  page=name
  history.replaceState(null,'','#'+name)
  render(true)
  window.scrollTo(0,0)
}
function clear(){
  sequence++
  hide()
  state=null;stamp='';etag='';lastNotice=null;offline=false
  localStorage.removeItem(cacheKey)
  localStorage.removeItem('rt-notice')
  localStorage.removeItem('rt-contact')
  $('#notice')?.remove()
  $('#splash').hidden=true;$('#offline').hidden=true
  nav.hidden=true;nav.innerHTML=''
  lastBody=null
  updateBadge(0)
  view.innerHTML=title('<img width="35" height="35" src="/logo.svg" alt="">Release Tracker')+
    '<h2>Associer cet appareil</h2><p class="muted">Utilise le code temporaire proposé dans Réglages → Appareils associés sur le premier navigateur local.</p>'+
    '<form data-form="join"><input aria-label="Code temporaire" name="value" autocomplete="off" autocapitalize="off" required placeholder="Code à usage unique"><button class="primary wide space">Associer</button></form>'
}
async function request(path,data,match=''){
  const res=await fetch('/api/'+path,{method:data?'POST':'GET',headers:{'X-RT-Client':'mobile','Content-Type':'application/json',...(match?{'If-None-Match':match}:{})},
    credentials:'same-origin',cache:'no-store',body:data?JSON.stringify(data):undefined,signal:AbortSignal.timeout(7000)})
  if(res.status===304)return {same:true}
  const result=await res.json()
  if(res.status===401)clear()
  if(!res.ok)throw Object.assign(new Error(result.error||'Demande refusée'),{status:res.status})
  return path==='state'?{value:result,tag:res.headers.get('etag')||''}:result
}
function apply(value){
  const previous=offline
  offline=false
  const json=JSON.stringify(value)
  if(json!==stamp||previous){
    stamp=json;state=value
    if(value.demo){
      // Strictly for the isolated fixtures. Never store session data or association codes.
      const {devices,commands,notices,...snapshot}=value
      const cached={...snapshot,commands:[],notices:[],devices:[],saved:Date.now()}
      try{localStorage.setItem(cacheKey,JSON.stringify(cached))}catch{}
    }
    const n=value.notices[0]
    if(n&&lastNotice!==n.id){
      if(n.at>Date.now()-90000)notice(n)
      lastNotice=n.id
      localStorage.setItem('rt-notice',n.id)
    }
    updateBadge(unread(state))
    render()
  }
}
function plan(){
  const moving=state?.pc&&state.jobs.some(j=>['running','checking','extracting','queued'].includes(j.state))
  nextSync=Date.now()+(offline?4500:moving?950:state?.prefs.sync?15000:60000)
}
async function sync(force=false){
  const seq=++sequence
  try{
    const answer=await request('state',null,state&&!offline?etag:'')
    if(seq!==sequence)return false
    lastSync=Date.now()
    if(!answer.same&&(force||!state||state.prefs.sync||offline)){
      etag=answer.tag
      apply(answer.value)
    }else if(answer.same){
      if(page==='home'&&!dlg.open)render()
      if(Date.now()-(Number(localStorage.getItem('rt-contact'))||0)>60000){
        try{localStorage.setItem('rt-contact',String(lastSync))}catch{}
      }
    }
    return true
  }catch(err){
    if(seq!==sequence||err.status===401)return false
    if(!state){
      const cached=JSON.parse(localStorage.getItem(cacheKey)||'null')
      lastSync=Math.max(cached?.saved||0,Number(localStorage.getItem('rt-contact'))||0)
      if(cached?.demo&&Date.now()-lastSync<86400000)state=cached
    }
    offline=true
    if(state)render()
    else{
      view.innerHTML=title('Release Tracker')+'<p class="muted">Serveur local indisponible. Reconnexion en cours…</p>'
      $('#splash').hidden=true;nav.hidden=true
    }
    return false
  }finally{plan()}
}
async function act(kind,target,value){
  if(busy)return false
  if(offline){message('Hors connexion · Consultation uniquement');return false}
  busy=true;sequence++
  const control=kind==='check'?$('[data-action=check]'):null
  control?.classList.add('spinning')
  try{
    const res=await request('action',{kind,target,value,stamp:Date.now(),nonce:crypto.randomUUID()})
    if(res.exit){clear();return true}
    if(control)await new Promise(r=>setTimeout(r,370))
    if(!await sync(true))return false
    if(res.pin){
      modal('Association locale','<p class="muted">Code à usage unique, valable deux minutes dans un second navigateur de ce PC.</p><code class="pincode">'+safe(res.pin)+'</code>')
      const issued=$('.pincode')
      setTimeout(()=>{if(issued.isConnected)issued.textContent='Code expiré'},120000)
    }
    if((kind!=='test'&&kind!=='publish')||res.message?.includes('différé'))message(res.message)
    return true
  }catch(err){
    if(!err.status){offline=true;render();plan()}
    message(err.status?err.message:'Connexion interrompue · Vérifie l’état avant de réessayer');return false
  }
  finally{control?.classList.remove('spinning');busy=false}
}
async function detail(id){
  const v=releases(state).find(({p})=>p.id===id)
  $('#notice')?.remove()
  if(v&&!v.p.read&&!offline)await act('read',id,true)
  if(state)show('detail',id)
}
function route(){
  if(!state)return
  const key=location.hash.slice(1)
  if(/^p\/[\w-]{1,60}$/.test(key)){
    go('bell');detail(key.slice(2))
  }else go(tabs.includes(key)?key:'home')
}
document.addEventListener('click',async ev=>{
  if(ev.target===dlg && ev.clientY<dlg.getBoundingClientRect().top)return hide()
  const b=ev.target.closest('button[data-action]')
  if(!b||!state||busy)return
  const {action:k,id}=b.dataset
  if(k==='go')return go(id)
  if(k==='updates'){filter='updates';return go('repo')}
  if(k==='filter'){filter=id;return render()}
  if(k==='alerts'){alertFilter=id;return render()}
  if(k==='close')return hide()
  if(k==='detail')return detail(id)
  if(k==='sample')return detail('sample250')
  if(['add','repoInfo','devices','history','diag','cancel','logout','revoke'].includes(k))return show(k,id)
  if(k==='confirm'){
    if(await act(popup,id))hide()
    return
  }
  if(k==='star'||k==='follow'){
    const r=state.repos.find(v=>v.id===id)
    if(await act(k,id,!(k==='star'?r.star:r.active))){
      if(k==='follow')hide()
      else if(popup==='repoInfo')show(popup,item)
    }
    return
  }
  if(k==='pc'){
    if(await act('pc','',!state.pc))show('devices')
    return
  }
  if(k==='pref')return act(k,id,!state.prefs[id])
  if(k==='color')return act('pref','color',id)
  if(k==='test'){
    const newest=releases(state)[0]
    return newest?act('test',newest.p.id):message('Aucune publication à tester')
  }
  if(k==='read'){
    const v=releases(state).find(({p})=>p.id===id)
    if(v&&await act('read',id,!v.p.read))hide()
    return
  }
  if(await act(k,id)){
    if(k==='download')go('download')
    if(k==='publish'&&!$('#notice'))message('Publication reçue · Consulte les notifications')
    if(['ignore','remind','open'].includes(k))hide()
  }
})
document.addEventListener('input',ev=>{
  if(ev.target.id==='query'){
    query=ev.target.value
    $('#results').innerHTML=repoList(state,filter,query)
    readOnly()
  }
})
document.addEventListener('change',async ev=>{
  if(ev.target.dataset.hour&&!await act('pref',ev.target.dataset.hour,ev.target.value))ev.target.value=state?.prefs[ev.target.dataset.hour]||''
})
document.addEventListener('submit',async ev=>{
  ev.preventDefault()
  const value=new FormData(ev.target).get('value').trim()
  if(ev.target.dataset.form==='join'){
    try{await request('join',{pin:value});await sync(true);go('home')}
    catch(err){message(err.status?err.message:'Service indisponible')}
  }else if(await act('add','',value)){filter='all';query='';go('repo')}
})
dlg.addEventListener('cancel',e=>{e.preventDefault();hide()})
let pull=null
const strip=$('#pull')
document.addEventListener('touchstart',ev=>{
  pull=!dlg.open&&state&&scrollY<=0&&ev.touches.length===1?ev.touches[0].clientY:null
},{passive:true})
document.addEventListener('touchmove',ev=>{
  if(pull===null)return
  const dy=ev.touches[0].clientY-pull
  if(dy<=0||ev.touches.length!==1){strip.style.height='0';pull=null;return}
  if(ev.cancelable)ev.preventDefault()
  strip.style.height=Math.min(62,dy*.48)+'px'
  strip.textContent=dy>90?'Relâche pour actualiser':'Tire pour actualiser'
},{passive:false})
async function finishPull(ev){
  const update=pull!==null&&strip.offsetHeight>43&&ev.type!=='touchcancel'
  pull=null
  if(update&&!busy){
    strip.textContent='Actualisation…'
    if(await sync(true))message('Données actualisées')
  }
  strip.style.height='0';strip.textContent=''
}
document.addEventListener('touchend',finishPull)
document.addEventListener('touchcancel',finishPull)
window.addEventListener('hashchange',route)
window.addEventListener('online',()=>sync(true))
window.addEventListener('offline',()=>{offline=true;render()})
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&!busy)sync(true)})
navigator.serviceWorker?.addEventListener('message',async event=>{
  const id=event.data?.release
  if(typeof id==='string'&&/^[\w-]{1,60}$/.test(id)){
    await sync(true)
    if(state){go('bell');detail(id)}
  }
})
async function live(){
  try{
    const screen=innerWidth+'x'+innerHeight+'-'+(screenX<0?'left':'primary')
    const r=await (await fetch('/live',{cache:'no-store',headers:{'X-Preview':screen,'X-Visible':document.hidden?'no':'yes'}})).json()
    if(!r.hot)return
    if(revision&&revision!==r.revision){
      sessionStorage.setItem('reload',JSON.stringify({y:scrollY,query,filter,alertFilter,popup,item}))
      return location.reload()
    }
    revision=r.revision
  }catch{}
  setTimeout(live,1050)
}
if(location.hostname==='127.0.0.1')live()
if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js',{updateViaCache:'none'}).catch(()=>{})
async function start(){
  try{await request('start',{})}catch(err){if(err.status===401)return}
  await sync(true)
  if(!state)return
  const last=JSON.parse(sessionStorage.getItem('reload')||'null')
  sessionStorage.removeItem('reload')
  if(last){query=last.query;filter=last.filter;alertFilter=last.alertFilter}
  route()
  if(last){
    window.scrollTo(0,last.y)
    if(['detail','devices','repoInfo','diag','history'].includes(last.popup))show(last.popup,last.item)
  }
}
setInterval(()=>{
  tick()
  if(!document.hidden&&!busy&&Date.now()>=nextSync&&(state||offline)){
    nextSync=Date.now()+15000
    sync()
  }
},500)
start()
