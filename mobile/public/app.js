import {home,navigation,duration,unread,releases,findRelease,btn,escape as safe,title,short,clock,urlFor,feedback,levelIcon,noticeLevel,failureMessage} from './ui.js'
import {MAX_ACTIVE,MAX_TOTAL,limitMessage,historyLimit,invalidAddress,duplicateMessage} from './versions.js'
import {repos,alerts,transfers,settings,sheet,repoList,cleanupLabel,withdrawable} from './pages.js'
import {icon,refreshAvatars,clearAvatars} from './art.js'
import {enqueue,lookup,replay} from './outbox.js'
import {appVersion} from './build.js'
import {downloadOptions} from './downloads73.js'
import {translationOptions,translationCopy,settingsFrom,stateOf,statusText,available} from './translation-view.js'

document.title='Release Tracker · V'+appVersion+' Unified'

const editsKey='rt71-pending'
let synchronizing=false,conflictKey='',rejected='',activationRefused=false
function edits(){
  try{
    // Écarte les options retirées des anciennes files, sans bloquer les autres modifications.
    const fields=['star','active','category','repoType','followBeta','zipOnly','silentHours','local','read','ignore','mute',
      'transferAlert','translate','pushMode','alerts','quiet','sync','keepZip','confirmTransfer','notifyFailure','priority',
      'digest','digestStars','digestEmpty','digestAt','color','start','end']
    return JSON.parse(localStorage.getItem(editsKey)||'[]').filter(p=>p?.kind==='change'&&fields.includes(p.value?.field))
  }catch{return []}
}
function retain(changes){
  if(changes.length)localStorage.setItem(editsKey,JSON.stringify(changes))
  else localStorage.removeItem(editsKey)
}
async function flush(value){
  let changed=false
  rejected=''
  for(const p of edits()){
    const row=lookup(value,p)
    if(!row){message('Modification en attente · élément indisponible','warning');break}
    const current=row[p.value.field]??null
    if(current!==p.value.next){
      if(current!==p.value.before){message('Conflit · touche Synchroniser pour choisir la valeur à garder','warning');break}
      try{await request('action',{...p,stamp:Date.now(),nonce:crypto.randomUUID()})}
      catch(e){if(e.status===401)throw e
        // Le plafond a pu être atteint sur un autre appareil pendant la coupure.
        // Ne pas retenter ce changement ou jeter les autres écritures en attente.
        if(e.status===422&&p.value.field==='active'&&p.value.next===true){
          retain(edits().filter(x=>JSON.stringify(x)!==JSON.stringify(p)))
          activationRefused=true
          stamp=''
          message(connectionError(e)+' Suivi non réactivé.','error')
          continue
        }
        if([400,404].includes(e.status))rejected=JSON.stringify(p)
        message(connectionError(e)+' Modification conservée en attente.','error');break}
      changed=true
    }
    retain(edits().filter(x=>JSON.stringify(x)!==JSON.stringify(p)))
  }
  return changed
}
async function change(row,field,next,passive=false){
  if(field==='active'&&next&&state.repos.filter(r=>r.active).length>=MAX_ACTIVE){
    message(limitMessage,'error')
    return false
  }
  const patch={kind:'change',target:row.id||'global',value:{field,before:row[field]??null,next}}
  if(!offline&&!edits().length){
    const ok=await act(patch.kind,patch.target,patch.value,passive)
    if(ok||!offline||!state)return ok
  }
  if(!state.demo&&!state.prefs.cache){message('Active le cache local pour modifier hors ligne','warning');return false}
  try{retain(enqueue(edits(),patch))}catch{message('Stockage local indisponible','error');return false}
  if(field==='local')row.localOrigin='manual'
  row[field]=next;render();message('Modification en attente de synchronisation','info')
  return true
}
async function resync(){
  if(!await sync(true))return message(syncError||'Erreur de synchronisation.','error')
  const [p]=edits()
  if(!p)return activationRefused?undefined:message('Synchronisation terminée')
  const row=lookup(state,p)
  conflictKey=JSON.stringify(p)
  if(!row||rejected===conflictKey)return modal('Modification en attente',
    '<p>La cible a disparu ou la valeur a été refusée. Ferme cette fiche pour conserver la modification.</p>'+
    btn('theirs','Abandonner cette modification','danger wide space'))
  const current=row[p.value.field]??null
  if(current===p.value.before)return message('Envoi en attente','neutral')
  const names={category:'Catégorie',star:'Favori',active:'Suivi',local:'Version installée',followBeta:'Préversions',read:'Lecture'}
  modal('Conflit de synchronisation','<p>'+safe(names[p.value.field]||'Préférence')+' · '+safe(row.name||row.tag||'Réglages')+'</p>'+
    btn('mine','Garder ma valeur · '+safe(p.value.next??'vide'),'primary wide')+btn('theirs','Garder celle du relais · '+safe(current??'vide'),'secondary wide space'))
}


// En mode installé, le viewport fixe de WebKit peut perdre la hauteur de la barre d’état.
// La barre est une sœur du panneau défilant et se positionne dans le plein écran iPhone.
function alignDock(){
  const root=document.documentElement
  const installed=navigator.standalone||matchMedia('(display-mode: standalone)').matches
  if(!installed||!/iPhone/.test(navigator.userAgent))return
  root.dataset.iphone=''
  const portrait=matchMedia('(orientation: portrait)').matches
  const height=portrait?Math.max(screen.height,screen.width):Math.min(screen.height,screen.width)
  if(Math.abs(height-innerHeight)<132&&height>=innerHeight){
    root.style.setProperty('--app-height',height+'px')
  }else root.style.removeProperty('--app-height')
}
alignDock()
for(const event of ['pageshow','resize','orientationchange'])window.addEventListener(event,alignDock)
document.addEventListener('visibilitychange',()=>{if(!document.hidden)alignDock()})
const $=sel=>document.querySelector(sel)
const view=$('#view'),nav=$('nav'),dlg=$('dialog'),toast=$('#toast')
const tabs=['home','repo','bell','download','settings']
const pane=$('#phone'),positions={}
let alertQuery='',alertSource='',alertLimit=60,syncError=''
const cacheKey='rt-demo'
// Une fiche peut contenir de longues notes. Garder de l’espace pour la file
// hors ligne au lieu de saturer localStorage avec les gros catalogues.
const catalogueDB='rt-catalogue-v1'
let cacheWrite=0,largeCache=!!localStorage.getItem(cacheKey)?.startsWith('{"bulk":true,'),cacheWarning=false
function forgetCatalogue(){
  cacheWrite++
  localStorage.removeItem(cacheKey)
  localStorage.removeItem('rt-contact')
  if(largeCache)try{indexedDB.deleteDatabase(catalogueDB)}catch{}
  largeCache=false
}
function catalogue(json){
  return new Promise((resolve,reject)=>{
    const request=indexedDB.open(catalogueDB,1)
    request.onerror=reject
    request.onupgradeneeded=()=>request.result.createObjectStore('catalogue')
    request.onsuccess=()=>{
      const db=request.result
      try{
        const tx=db.transaction('catalogue',json?'readwrite':'readonly')
        const store=tx.objectStore('catalogue')
        const op=json?store.put(json,1):store.get(1)
        tx.oncomplete=()=>resolve(op.result)
        tx.onabort=reject
      }catch(err){reject(err)}
      finally{db.close()}
    }
  })
}
async function saveCatalogue(snapshot){
  const revision=++cacheWrite
  const json=JSON.stringify(snapshot)
  if(json.length<2000000){
    try{
      localStorage.setItem(cacheKey,json)
      if(largeCache)indexedDB.deleteDatabase(catalogueDB)
      largeCache=false
      cacheWarning=false
      return
    }catch{}
  }
  try{
    largeCache=true
    await catalogue(json)
    if(revision!==cacheWrite)return
    localStorage.setItem(cacheKey,JSON.stringify({bulk:true,saved:snapshot.saved}))
    cacheWarning=false
  }catch{
    if(revision!==cacheWrite)return
    forgetCatalogue()
    if(!cacheWarning)message('Cache indisponible. Le catalogue reste consultable en ligne.','warning')
    cacheWarning=true
  }
}
let etag='',lastSync=0,failures=0,pendingRelease=''
let state,page='home',filter='all',query='',repoFilter='',alertFilter='all',popup='',item='',busy=false
let lastSheet,lastBody,revision,offline=false,nextSync=0,stamp='',timer,toastTimer,noticeTimer,sequence=0
let lastNotice=localStorage.getItem('rt-notice')
let translationView=''
const recentTranslations=new Map()
function message(text,level='success'){
  if(!text)return
  if(level==='error'&&/^Quota GitHub atteint/.test(text))level='warning'
  const submit=dlg.open&&dlg.querySelector('form[data-form="add"] button.primary')
  if(submit)submit.before(toast)
  else (dlg.open?dlg:$('#phone')).append(toast)
  toast.dataset.level=level
  toast.setAttribute('role',level==='error'?'alert':'status')
  toast.innerHTML=feedback(text,level)
  if(submit)toast.scrollIntoView({block:'nearest'})
  clearTimeout(toastTimer)
  toastTimer=setTimeout(()=>toast.textContent='',level==='error'||level==='warning'?5800:3200)
}
function notice(n){
  $('#notice')?.remove()
  clearTimeout(noticeTimer)
  const level=noticeLevel(n)
  $('#phone').insertAdjacentHTML('beforeend',btn(n.type?.startsWith('expiry-')?'diag':n.release?'detail':'history',levelIcon(level)+'<span class="grow"><strong>Release Tracker'+(state.demo?' · Démo':'')+'</strong>'+safe(n.text)+'</span>'+icon('right',16),'notice','',n.release))
  $('.notice').id='notice'
  $('#notice').dataset.level=level
  noticeTimer=setTimeout(()=>$('#notice')?.remove(),6800)
}
function updateBadge(n){
  if(n)navigator.setAppBadge?.(n).catch(()=>{})
  else navigator.clearAppBadge?.().catch(()=>{})
}
function tick(){
  if(!state)return
  const marker=dlg.querySelector('[data-ai-status]')
  if(marker){
    const p=currentNote(marker.dataset.aiStatus)
    const text=p&&statusText(p)
    if(text&&marker.textContent!==text)marker.querySelector('.feedback>span').textContent=text
  }
  const retry=dlg.querySelector('[data-action=retryTranslation]')
  if(retry)retry.disabled=offline||recentTranslations.get(retry.dataset.id)>Date.now()
  for(const el of document.querySelectorAll('[data-cleanup]')){
    const text=cleanupLabel(Number(el.dataset.cleanup))
    if(el.textContent!==text)el.textContent=text
  }
  if($('#sync-label'))$('#sync-label').textContent=offline?'Hors ligne · Réessayer':synchronizing?'Synchronisation…':edits().length?'Synchroniser · '+edits().length+' en attente':'Synchroniser · '+(lastSync?clock(lastSync):'—')
  if($('#next'))$('#next').textContent=offline||!state.next?'En pause':state.next>Date.now()?'Dans '+duration((state.next-Date.now())/1000):'Imminent'
}
function readOnly(){
  if(state)refreshAvatars(!!(state.demo||state.prefs.cache),!offline)
  for(const el of dlg.querySelectorAll('form[data-form=translation] button')){
    el.disabled=offline||!!el.form.dataset.saving||el.form.dataset.conflict==='true'&&el.dataset.action!=='reloadTranslation'
  }
  for(const control of document.querySelectorAll('select[data-option],select[data-repo-type],[data-action=roles],form[data-form=roles] button,form[data-form=roles] select'))control.disabled=offline
  for(const control of document.querySelectorAll('[data-action],input[data-hour],form[data-form=add] button')){
    const name=control.dataset.action
    if(['star','follow','followBeta','sourceZip','installed','markDownloaded','read','pref','sourceMute','sourceAlert'].includes(name)&&
      (state.demo||state.prefs.cache)&&control.dataset.id!=='cache'){control.disabled=false;continue}
    if(!name||['installed','markDownloaded','followBeta','sourceZip','keepFolder','delayFolder','cleanFolder','sourceMute','sourceAlert','again','subscribe','unsubscribe','retry','folder','toggleRead','dismiss','undo','add','pc','pair','open','check','star','read','readAll','ignore','remind','download','pref','color','revoke','logout','pause','resume','cancel','follow','withdraw','withdrawAll','publish','test','confirm'].includes(name)){
      control.disabled=offline
    }
  }
}
// Un changement depuis Windows rafraîchit une fiche intacte. Une saisie
// locale attend une relecture explicite pour ne pas écraser le choix distant.
function editingTranslation(form){
  return [...form.querySelectorAll('input,select')].some(el=>el.tagName==='SELECT'?
    !el.selectedOptions[0]?.defaultSelected:el.type==='checkbox'?el.checked!==el.defaultChecked:el.value!==el.defaultValue)
}
function refreshTranslationForm(){
  const form=dlg.querySelector('form[data-form=translation]')
  if(!form||form.dataset.saving==='sending')return
  const [,html]=sheet(state,popup,item,offline)
  if(html===lastSheet)return
  if(editingTranslation(form)){
    if(form.dataset.conflict)return
    form.dataset.conflict='true'
    form.insertAdjacentHTML('afterbegin','<div class="translationHead" role="alert">'+
      '<p class="muted">Les réglages ont changé sur un autre appareil. Ta saisie est conservée ici. Relire remplacera ce brouillon.</p>'+
      btn('reloadTranslation','Relire les réglages synchronisés','secondary wide space','',item)+'</div>')
    dlg.scrollTop=0
    return
  }
  const y=dlg.scrollTop
  $('#sheet-body').innerHTML=html
  lastSheet=html
  dlg.scrollTop=y
}
async function saveTranslation(form,prefs){
  if(!form||offline||busy||form.dataset.conflict||form.dataset.saving)return
  const {id}=form.dataset
  form.dataset.saving='checking'
  readOnly()
  try{
    if(!await sync(true)||!form.isConnected||form.dataset.conflict)return
    if(prefs&&JSON.stringify(prefs)!==JSON.stringify(settingsFrom(form)))return
    form.dataset.saving='sending'
    latestNote=null
    if(await act('translationSettings',id,prefs)&&form.isConnected){
      if(id==='global')hide()
      else show('repoInfo',id)
    }
  }finally{
    delete form.dataset.saving
    if(form.isConnected)readOnly()
  }
}
function render(animated=false){
  if(!state)return
  // Le dépôt filtré peut avoir été retiré sur un autre appareil.
  if(alertSource&&!state.repos.some(r=>r.id===alertSource&&r.active))alertSource=''
  const hash=page
  const body={
    home:()=>home(state,offline),repo:()=>repos(state,filter,query,repoFilter),bell:()=>alerts(state,alertFilter,alertQuery,alertSource,alertLimit),
    download:()=>transfers(state,offline),settings:()=>settings(state)
  }[page]()
  if(view.dataset.render!==hash||lastBody!==body){
    const focus=document.activeElement
    const focused=['query','alerts-query'].includes(focus?.id)
    const cursor=focused?focus.selectionStart:0
    const bars=new Map([...view.querySelectorAll('.job')].map(el=>[el.querySelector('.profile')?.dataset.id,el.querySelector('progress')]))
    view.innerHTML=body
    for(const job of view.querySelectorAll('.job')){
      const next=job.querySelector('progress')
      const previous=bars.get(job.querySelector('.profile')?.dataset.id)
      if(next&&previous){
        const value=next.value
        next.replaceWith(previous)
        previous.value=value
      }
    }
    view.dataset.render=hash
    lastBody=body
    const input=focused&&document.getElementById(focus.id)
    if(input){input.focus({preventScroll:true});input.setSelectionRange(cursor,cursor)}
  }
  if(animated){view.classList.remove('enter');void view.offsetWidth;view.classList.add('enter')}
  const bar=navigation(state,page)
  if(nav.innerHTML!==bar)nav.innerHTML=bar
  nav.hidden=false
  $('#offline').hidden=!offline
  if(offline)$('#offline').innerHTML=feedback('Hors ligne · '+(syncError||'Connexion Internet indisponible.')+' Données du '+short(lastSync)+' à '+clock(lastSync),'warning')
  if(dlg.open&&popup==='translationSettings')refreshTranslationForm()
  if(dlg.open&&!$('.pincode')&&['devices','connection','jobInfo','alternatives','diag','detail','repoInfo','downloadSettings','history'].includes(popup)){
    const [,html]=sheet(state,popup,item,offline,translationView)
    const content=$('#sheet-body')
    if(content&&lastSheet!==html){
      const offset=dlg.scrollTop
      const expanded=[...content.querySelectorAll('details')].map(el=>el.open)
      const selected=new Set([...content.querySelectorAll('input[name=asset]:checked')].map(el=>el.value))
      const hadChoices=!!content.querySelector('input[name=asset]')
      content.innerHTML=html
      if(hadChoices)for(const el of content.querySelectorAll('input[name=asset]'))el.checked=selected.has(el.value)
      content.querySelectorAll('details').forEach((el,i)=>{if(expanded[i])el.open=true})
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
  stopNotes()
  if(state&&item){
    const r=state.repos.find(r=>r.id===item||r.releases.some(p=>p.id===item))
    if(r&&!translationOptions(state,r).keepOriginal)latestNote=null
  }
  translationView=''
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
  if(popup==='detail'&&(type!=='detail'||id!==item))stopNotes()
  translationView=''
  popup=type;item=id
  // Réouverture après un changement de préférences depuis l'autre appareil :
  // conserver l'affichage en cache et revalider seulement la révision.
  if(type==='detail')void loadNotes(id,false,true)
  const content=sheet(state,type,id,offline)
  if(content)modal(...content)
  if(['repoInfo','downloadSettings','translationSettings'].includes(type)&&state.prefs.sync)nextSync=Math.min(nextSync,Date.now()+3000)
}
function go(name){
  if(!state||!tabs.includes(name))return
  hide()
  if(page!==name&&!toast.querySelector('button'))toast.textContent=''
  positions[page]=pane.scrollTop
  const destination=name===page?0:positions[name]||0
  page=name
  if(page==='download'&&state.prefs.sync&&!offline)nextSync=Math.min(nextSync,lastSync+3500)
  history.replaceState(null,'','#'+name)
  render(true)
  pane.scrollTop=destination
}
function clear(keepPending=false,showJoin=false){
  clearAvatars()
  alertLimit=60
  syncError=''
  toast.textContent=''
  latestNote=null
  recentTranslations.clear()
  sequence++
  hide()
  state=null;renewedAt=0;stamp='';etag='';lastNotice=null;offline=false;pendingRelease=''
  page='home';filter='all';query='';repoFilter='';alertQuery='';alertSource='';alertFilter='all'
  for(const key of Object.keys(positions))delete positions[key]
  pane.scrollTop=0
  forgetCatalogue()
  if(!keepPending)localStorage.removeItem(editsKey)
  conflictKey='';rejected=''
  localStorage.removeItem('rt-notice')
  $('#notice')?.remove()
  $('#splash').hidden=true;$('#offline').hidden=true
  nav.hidden=true;nav.innerHTML=''
  lastBody=null
  updateBadge(0)
  const logo=title('<img width="35" height="35" src="/logo.svg" alt="">Release Tracker')
  if(!showJoin&&/iPhone|iPad/.test(navigator.userAgent)){
    const help=navigator.standalone?
      'Vérifie ta connexion et les notifications de cette app, puis réessaie. Si ton accès a expiré ou a été révoqué, utilise un nouveau code.':
      'Ouvre l’app depuis son icône sur l’écran d’accueil de ton iPhone pour retrouver ta session.'
    view.innerHTML=logo+'<h2>Retrouver mon accès</h2><p class="muted">'+help+'</p>'+
      '<button class="primary wide space" id="restore-phone">Réessayer</button><button class="secondary wide space" id="new-phone">Utiliser un nouveau code</button>'
    $('#restore-phone').onclick=()=>location.reload()
    $('#new-phone').onclick=()=>clear(false,true)
    return
  }
  view.innerHTML=logo+
    '<h2>Associer cet appareil</h2><p class="muted">Saisis le code à usage unique pour autoriser un nouvel appareil.</p>'+
    '<form data-form="join"><input aria-label="Code temporaire" name="value" autocomplete="off" autocapitalize="off" required placeholder="Code à usage unique"><button class="primary wide space">Associer</button></form>'
}
let reconnecting,signalRestored
async function restorePhone(){
  if(!navigator.serviceWorker||!window.PushManager||window.Notification?.permission!=='granted')return false
  const reg=await registration||await navigator.serviceWorker.getRegistration()
  const sub=await reg?.pushManager?.getSubscription()
  if(!sub)return false
  // Ne pas adresser le défi à l'ancienne version lors d'une mise à jour.
  const ready=await new Promise(resolve=>{
    const channel=new MessageChannel()
    const finish=ok=>{
      clearTimeout(timer)
      navigator.serviceWorker.removeEventListener('controllerchange',ask)
      channel.port1.close()
      resolve(ok)
    }
    const ask=()=>{
      const worker=reg.active
      if(!worker||reg.installing||reg.waiting)return
      navigator.serviceWorker.removeEventListener('controllerchange',ask)
      worker.postMessage({type:'can-restore'},[channel.port2])
    }
    channel.port1.onmessage=e=>finish(e.data===true)
    const timer=setTimeout(()=>finish(false),4000)
    navigator.serviceWorker.addEventListener('controllerchange',ask)
    ask()
  })
  if(!ready)return false
  const {endpoint,keys}=sub.toJSON()
  if(!endpoint||!keys?.auth)return false
  const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(endpoint+'\n'+keys.auth))
  const hint=Array.from(new Uint8Array(bytes),n=>n.toString(16).padStart(2,'0')).join('')
  if(!state){
    $('#splash').hidden=true
    view.innerHTML=title('Release Tracker')+'<p class="muted">Reconnexion à cet iPhone…</p>'
  }
  const done=new Promise(resolve=>{signalRestored=resolve})
  const response=await fetch('/api/reconnect',{method:'POST',credentials:'same-origin',cache:'no-store',
    redirect:'error',headers:{'X-RT-Client':'mobile','Content-Type':'application/json'},
    body:JSON.stringify({hint}),signal:AbortSignal.timeout(7000)})
  if(!response.ok)return false
  let timeout
  await Promise.race([done,new Promise(resolve=>{timeout=setTimeout(resolve,9500)})])
  clearTimeout(timeout)
  const check=await fetch('/api/start',{method:'POST',headers:{'X-RT-Client':'mobile','Content-Type':'application/json'},
    credentials:'same-origin',cache:'no-store',body:'{}',signal:AbortSignal.timeout(7000)})
  return check.ok
}
async function request(path,data,match='',retried=false){
  const res=await fetch('/api/'+path,{method:data?'POST':'GET',headers:{'X-RT-Client':'mobile','Content-Type':'application/json',...(match?{'If-None-Match':match}:{})},
    credentials:'same-origin',cache:'no-store',body:data?JSON.stringify(data):undefined,signal:AbortSignal.timeout(7000)})
  if(res.status===304)return {same:true}
  const result=await res.json().catch(()=>null)
  if(res.status===401){
    if(!retried&&path!=='join'){
      reconnecting??=restorePhone().catch(()=>false).finally(()=>{reconnecting=null;signalRestored=null})
      if(await reconnecting){
        if(path==='start')return {}
        if(['state','notes','history'].includes(path))return request(path,data,'',true)
        // Ne pas rejouer une commande après une coupure.
        throw Object.assign(new Error('Accès rétabli. Vérifie la commande avant de réessayer.'),{status:409})
      }
    }
    clear()
  }
  if(!res.ok||!result||typeof result!=='object'){
    const status=res.ok?502:res.status
    throw Object.assign(new Error(failureMessage(status,result?.error)),{status})
  }
  return path==='state'?{value:result,tag:res.headers.get('etag')||''}:result
}
function apply(value){
  const previous=offline
  offline=false
  const json=JSON.stringify(value)
  if(json!==stamp||previous){
    stamp=json;state=value
    if(value.demo||value.prefs.cache){
      localStorage.removeItem('rt-contact')
      // Le cache connecté est volontaire. Ne garder ni appareil, ni commande, ni identifiant de session.
      const {devices,commands,retention72,notices,vapid,...snapshot}=value
      snapshot.repos=snapshot.repos.map(r=>translationOptions(value,r).keepOriginal?r:
        {...r,releases:r.releases.map(p=>{
          if(!p.original)return p
          const {original,...kept}=p
          return {...kept,onlineOriginal:true}
        })})
      const cached={...snapshot,commands:[],notices:[],devices:[],saved:Date.now()}
      void saveCatalogue(cached)
    }else{
      forgetCatalogue()
    }
    // Réhydrater la fiche en mémoire seulement après avoir écrit le cache autorisé.
    if(popup==='detail'&&dlg.open)void loadNotes(item)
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
  const moving=state?.prefs.sync&&(page==='download'||['repoInfo','downloadSettings','translationSettings'].includes(popup)||
    state.pc&&(state.retention72?.length||state.commands.length||state.jobs.some(j=>['running','checking','extracting','queued'].includes(j.state))))
  nextSync=Date.now()+(offline?Math.min(60000,4500*2**Math.min(4,failures)):moving?(state?.demo?1000:3500):state?.prefs.sync?(state.demo?1700:9000):60000)
}
async function sync(force=false){
  const seq=++sequence
  activationRefused=false
  synchronizing=true
  try{
    let answer=await request('state',null,state&&!edits().length&&!offline&&!force?etag:'')
    if(seq===sequence&&!answer.same&&edits().length&&await flush(answer.value))answer=await request('state',null)
    if(seq!==sequence)return false
    const reconnect=offline
    syncError=''
    lastSync=Date.now();failures=0
    if(!answer.same&&(force||!state||state.prefs.sync||offline)){
      etag=answer.tag
      apply(answer.value)
      if(reconnect&&state){
        const id=pendingRelease||location.hash.match(/^#p\/([\w-]{1,60})$/)?.[1]
        if(id){
          pendingRelease=''
          go('bell')
          await detail(id)
        }
      }
    }else if(answer.same){
      if(page==='home'&&!dlg.open)render()
      if(Date.now()-(Number(localStorage.getItem('rt-contact'))||0)>60000){
        try{localStorage.setItem('rt-contact',String(lastSync))}catch{}
      }
    }
    return true
  }catch(err){
    if(seq!==sequence||err.status===401)return false
    syncError=connectionError(err)
    if(offline)failures++
    if(!state){
      let cached
      try{
        cached=JSON.parse(localStorage.getItem(cacheKey)||'null')
        if(cached?.bulk){
          largeCache=true
          const value=JSON.parse(await catalogue())
          cached=value?.saved===cached.saved?value:null
        }
      }catch{cached=null}
      if(seq!==sequence)return false
      lastSync=Math.max(cached?.saved||0,Number(localStorage.getItem('rt-contact'))||0)
      if((cached?.demo||cached?.prefs?.cache)&&Date.now()>=lastSync&&Date.now()-lastSync<86400000)state=cached
      else{forgetCatalogue();clearAvatars()}
    }
    offline=true
    if(state){replay(state,edits());render()}
    else{
      view.innerHTML=title('Release Tracker')+feedback(syncError+' Reconnexion en cours…','error')
      $('#splash').hidden=true;nav.hidden=true
    }
    return false
  }finally{synchronizing=false;plan();tick()}
}
function connectionError(error){
  if(error?.status)return error.message
  if(navigator.onLine===false)return 'Connexion Internet indisponible.'
  return error?.name==='TimeoutError'?'Le relais Cloudflare ne répond pas.':
    error instanceof TypeError?'Connexion au relais interrompue.':'Erreur de synchronisation.'
}
async function act(kind,target,value,passive=false){
  if(busy)return false
  if(offline){message('Hors connexion · Consultation uniquement','warning');return false}
  if(!passive){busy=true;sequence++}
  const control=kind==='check'?$('[data-action=check]'):null
  control?.classList.add('spinning')
  try{
    const res=await request('action',{kind,target,value,stamp:Date.now(),nonce:crypto.randomUUID()})
    if(res.exit){clear(false,true);return true}
    // Marquer comme lu ne bloque ni la fermeture ni les commandes de la fiche.
    // Une commande concurrente relit déjà le catalogue après sa validation.
    if(passive&&busy)return true
    if(control)await new Promise(r=>setTimeout(r,370))
    if(!await sync(true)){
      if(syncError)message(syncError+' Vérifie la synchronisation avant de réessayer.','error')
      return false
    }
    if(res.pin){
      modal('Association locale','<p class="muted">Code à usage unique, valable deux minutes dans un second navigateur de ce PC.</p><code class="pincode">'+safe(res.pin)+'</code>')
      const issued=$('.pincode')
      setTimeout(()=>{if(issued.isConnected)issued.textContent='Code expiré'},120000)
    }
    if(!['test','publish'].includes(kind)||res.message?.includes('différé')){
      const level=/différé/i.test(res.message)?'warning':/attente|demandé|programmé|à venir|en cours|verrouille/i.test(res.message)?'info':'success'
      message(res.message,level)
    }
    return true
  }catch(err){
    if(err.status===409&&(kind==='withdraw'||kind==='withdrawAll')){
      // Le PC ou un autre appareil a déjà traité la demande. Relire sans rejouer.
      if(popup==='withdrawAll')hide()
      await sync(true)
    }
    if(!err.status){syncError=connectionError(err);offline=true;render();plan()}
    message(connectionError(err)+(err.status?'':' Vérifie l’état avant de réessayer.'),'error');return false
  }
  finally{control?.classList.remove('spinning');if(!passive)busy=false}
}
let latestNote=null
let inflightNote=null,noteTimer,noteFailure,pollTimer,pollCount=0
const pollDelays=[900,1500,2200,3200,5000,8000,15000,30000]
function stopNotes(){
  inflightNote=null
  clearTimeout(noteTimer)
  clearTimeout(pollTimer)
  pollTimer=noteFailure=null
  pollCount=0
}
function currentNote(id){
  return findRelease(state,id)?.p
}
// Les changements de position et le passage en traitement n’invalident pas le corps.
const noteKey=p=>[p.id,p.detail,p.aiRevision||0].join(':')
function planNote(p){
  if(!p||p.withdrawn||offline||document.hidden||!['queued','working'].includes(stateOf(p))||
     p.aiAfter>Date.now()||pollCount>=pollDelays.length||noteFailure||popup!=='detail'||item!==p.id){
    clearTimeout(pollTimer)
    pollTimer=null
    return
  }
  if(pollTimer)return
  pollTimer=setTimeout(()=>{
    pollTimer=null
    if(state&&!document.hidden&&dlg.open&&popup==='detail'&&item===p.id){
      pollCount++
      void loadNotes(p.id,false,true)
    }
  },pollDelays[pollCount])
}
async function loadNotes(id,force=false,check=false){
  const p=currentNote(id)
  if(!p?.detail||p.withdrawn||offline)return planNote(null)
  if(latestNote?.id===id&&latestNote.detail===p.detail){
    // Une réponse du catalogue commencée avant celle des notes peut arriver après.
    if(latestNote.rev>(p.aiRevision||0))Object.assign(p,latestNote.meta)
    if(latestNote.key===noteKey(p))Object.assign(p,latestNote.value)
    else p.original??=latestNote.value.original
  }
  const key=noteKey(p)
  if(force||noteFailure?.key!==key){clearTimeout(noteTimer);noteFailure=null}
  if(noteFailure?.after>Date.now()){p.notesError=true;return}
  if(inflightNote?.key===key)return
  const cached=latestNote?.key===key
  if(cached&&!check&&!force&&!noteFailure)return planNote(p)
  const task=inflightNote={key}
  try{
    const body={target:id}
    if(cached&&!force)Object.assign(body,{afterDetail:p.detail,afterRevision:p.aiRevision||0})
    const answer=await request('notes',body)
    if(!state||inflightNote!==task||popup!=='detail'||item!==id)return
    const current=currentNote(id)
    if(!current||current.withdrawn||noteKey(current)!==key)return
    const {detail,original,notes,summaryNotes,fullNotes,aiRevision,aiState,aiKind,aiAfter,aiPosition,unchanged}=answer
    if(answer.id!==id||p.detail!==detail||aiRevision!=null&&aiRevision<(current.aiRevision||0)||
       unchanged&&(!cached||aiRevision!==body.afterRevision))throw new Error('Notes non synchronisées')
    noteFailure=null
    clearTimeout(noteTimer)
    const meta={aiRevision:aiRevision??current.aiRevision,aiState:aiState??current.aiState,aiKind:aiKind??current.aiKind,
      aiAfter,aiPosition}
    const value=unchanged?latestNote.value:{original,notes:notes||current.notes,summaryNotes,fullNotes,notesError:false}
    const changed=!unchanged||current.notesError||Object.keys(meta).some(k=>current[k]!==meta[k])
    Object.assign(current,meta,value)
    latestNote={key:noteKey(current),id,detail,rev:current.aiRevision||0,value,meta}
    if(changed)render()
    planNote(current)
  }catch{
    if(state&&item===id&&task===inflightNote){
      const current=currentNote(id)
      if(current&&noteKey(current)===key){
        const n=(noteFailure?.n||0)+1
        const delay=[3000,10000,30000,60000][n-1]
        noteFailure={n,key,after:delay?Date.now()+delay:Infinity}
        clearTimeout(noteTimer)
        if(delay)noteTimer=setTimeout(()=>{
          if(state&&!document.hidden&&item===id&&popup==='detail')void loadNotes(id)
        },delay+40)
        current.notesError=true
        render()
      }
    }
  }finally{if(inflightNote===task)inflightNote=null}
}
let journalCursor=[null],journalIndex=0,journalNext=null
async function journal(index){
  if(offline||!state)return message('Reconnecte-toi pour consulter les archives.','warning')
  const snap=state
  try{
    const data=await request('history',{cursor:journalCursor[index]})
    if(!state||state!==snap||!['history','journal'].includes(popup))return
    const entries=data.events.map(a=>'<div class="row history"><div class="grow">'+safe(a.text)+'</div><time>'+short(a.at)+' · '+clock(a.at)+'</time></div>')
    popup='journal'
    journalIndex=index
    journalNext=data.next
    modal('Historique complet',btn('history','Retour au bilan','row')+
      (entries.join('')||'<p class="muted">Aucun événement pour le moment.</p>')+
      (index?btn('journalBack','Plus récents','row'):'')+(journalNext?btn('journalNext','Plus anciens','row'):''))
  }catch(error){if(state)message(connectionError(error),'error')}
}
async function detail(id){
  const v=findRelease(state,id)
  $('#notice')?.remove()
  if(!v){message('Cette publication n’est plus disponible','error');return}
  show('detail',id)
  if(!v.p.read&&(!offline||state.demo||state.prefs.cache))await change(v.p,'read',true,true)
}
function route(){
  if(!state)return
  const key=location.hash.slice(1)
  if(/^p\/[\w-]{1,60}$/.test(key)){
    if(offline&&!findRelease(state,key.slice(2)))pendingRelease=key.slice(2)
    go('bell');detail(key.slice(2))
  }else go(tabs.includes(key)?key:'home')
}
document.addEventListener('click',async ev=>{
  if(ev.target===dlg){
    const box=dlg.getBoundingClientRect()
    if(ev.clientY<box.top||ev.clientY>box.bottom||ev.clientX<box.left||ev.clientX>box.right)return hide()
  }
  const b=ev.target.closest('button[data-action]')
  if(!b||!state||busy||b.disabled||Date.now()<preventTap)return
  if(b.closest('.reveal')&&b.classList.contains('publication')){b.parentElement.classList.remove('reveal');return}
  const {action:k,id}=b.dataset
  if(k==='translationSettings'||k==='reloadTranslation')return show('translationSettings',id)
  if(k==='inheritTranslation')return saveTranslation(b.form,null)
  if(k==='refreshNotes')return loadNotes(id,true)
  if(['chooseTranslation','copyTranslation','retryTranslation'].includes(k)){
    const p=findRelease(state,id)?.p
    if(!p||p.withdrawn||popup!=='detail'||item!==id)return
    if(k==='copyTranslation'){
      const text=translationCopy(p,translationView)
      if(!text)return
      try{await navigator.clipboard.writeText(text);message('Traduction copiée')}
      catch{message('Copie indisponible sur cet appareil','error')}
      return
    }
    const mode=k==='retryTranslation'?'retry':b.dataset.view
    if(mode!=='retry'&&available(p,mode)){translationView=mode;render();return}
    if(recentTranslations.get(id)>Date.now())return message('Une demande vient d’être envoyée','info')
    recentTranslations.set(id,Date.now()+30000)
    translationView=mode==='retry'?'':mode
    stopNotes()
    latestNote=null
    if(!await act('translationRequest',id,mode))translationView=''
    if(state&&popup==='detail'&&item===id){render();void loadNotes(id)}
    return
  }
  if(k==='cleanFolder'||k==='delayFolder'||k==='keepFolder')
    return act('retention',id,k==='cleanFolder'?'clean':k==='keepFolder'?'keep':'delay')
  if(k==='roles')return show('roles',id)
  if(k==='clearRoles'){
    const release=b.closest('form').dataset.release
    if(await act('asset-policy',id,null))show('detail',release)
    return
  }
  if(k==='downloadSettings')return show(k,id)
  if(k==='resync')return resync()
  if(k==='lab-delay'||k==='lab-series')return act(k)
  if(k==='ignore'){
    const found=findRelease(state,id)
    if(found&&await change(found.r,'ignore',found.r.ignore===found.p.tag?null:found.p.tag))hide()
    return
  }
  if(k==='mine'||k==='theirs'){
    const [p,...rest]=edits()
    if(!p||JSON.stringify(p)!==conflictKey){hide();return resync()}
    if(k==='mine'){const row=lookup(state,p);if(!row)return;p.value.before=row[p.value.field]??null;rest.unshift(p)}
    retain(rest);hide();return resync()
  }
  if(k==='editVersion'||k==='editCategory')return show(k,id)
  if(k==='again'){
    const multi=!!dlg.querySelector('.assets')
    const asset=multi?Number(id):findRelease(state,id)?.p.asset
    if(confirm('Télécharger une nouvelle copie sans remplacer le dossier existant ?')&&
       await act('again',multi?item:id,asset))go('download')
    return
  }
  if(k==='installed'||k==='markDownloaded'){
    const r=state.repos.find(r=>k==='installed'?r.releases.some(p=>p.id===id):r.id===id)
    if(!r||(k==='markDownloaded'&&!r.downloaded))return message('Cette version n’est plus disponible','error')
    const v=k==='installed'?r.releases.find(p=>p.id===id).tag:r.downloaded
    if(await change(r,'local',v))show('repoInfo',r.id)
    return
  }
  if(['sourceMute','sourceAlert'].includes(k)){
    const r=state.repos.find(r=>r.id===id)
    const field={sourceMute:'mute',sourceAlert:'transferAlert'}[k]
    return change(r,field,field==='mute'?!r.mute:(r.transferAlert??state.prefs.confirmTransfer)===false)
  }
  if(k==='followBeta'||k==='sourceZip'){
    const r=state.repos.find(r=>r.id===id)
    if(k==='followBeta')await change(r,'followBeta',!r.followBeta)
    else await change(r,'zipOnly',r.zipOnly==null?true:r.zipOnly?false:null)
    return
  }
  if(k==='diag')$('#notice')?.remove()
  if(k==='go')return go(id)
  if(k==='updates'||k==='tracked'){query='';repoFilter='';filter=k==='updates'?'updates':'all';positions.repo=0;return go('repo')}
  if(k==='filter'){filter=id;return render()}
  if(k==='alerts'){alertFilter=id;alertLimit=60;return render()}
  if(k==='moreAlerts'){alertLimit+=60;return render()}
  if(k==='close')return hide()
  if(k==='journal'){journalCursor=[null];return journal(0)}
  if(k==='journalBack'&&journalIndex)return journal(journalIndex-1)
  if(k==='journalNext'&&journalNext){journalCursor[journalIndex+1]=journalNext;return journal(journalIndex+1)}
  if(k==='detail')return detail(id)
  if(k==='sample')return detail('sample250')
  if(['connection','context','jobInfo','alternatives','add','repoInfo','devices','history','diag','cancel','logout','revoke'].includes(k))return show(k,id)
  if(k==='withdrawAll'){
    // Figé à l’ouverture pour exclure les demandes arrivées pendant la confirmation.
    const ids=withdrawable(state)
    if(ids.length)show(k,ids)
    return
  }
  if(k==='confirm'){
    if(await act(popup,id,popup==='withdrawAll'?item:undefined))hide()
    return
  }
  if(k==='star'||k==='follow'){
    const r=state.repos.find(v=>v.id===id)
    if(!r)return message('Ce dépôt n’est plus disponible','error')
    if(await change(r,k==='star'?'star':'active',!(k==='star'?r.star:r.active))){
      if(k==='follow'||popup==='context')hide()
      else if(popup==='repoInfo')show(popup,item)
    }
    return
  }
  if(k==='pc'){
    if(await act('pc','',!state.pc))show('devices')
    return
  }
  if(k==='pref')return id==='cache'?act('pref',id,!state.prefs[id]):change(state.prefs,id,!(state.prefs[id]??(['priority','confirmTransfer','notifyFailure'].includes(id))))
  if(k==='color')return act('pref','color',id)
  if(k==='test'){
    const available=releases(state).filter(({p})=>!p.dismissed)
    const newest=(!state.demo&&available.find(({p})=>!p.beta))||available[0]
    return newest?act('test',newest.p.id):message('Aucune publication à tester','neutral')
  }
  if(k==='subscribe')return subscribe()
  if(['copy','share','repoCopy'].includes(k)){
    const info=k==='repoCopy'?{r:state.repos.find(r=>r.id===id)}:findRelease(state,id)
    if(!info?.r)return
    const url=urlFor(info.r,info.p)
    try{
      if(k==='share'&&navigator.share)return await navigator.share({title:info.r.name,url})
      await navigator.clipboard.writeText(url)
      message('Lien copié')
    }catch(error){if(error.name!=='AbortError')message('Copie indisponible sur cet appareil','error')}
    return
  }
  if(k==='dismiss'){
    if(await act(k,id)){
      hide()
      message('Notification supprimée')
      toast.insertAdjacentHTML('beforeend',btn('undo','Annuler','','',id))
      clearTimeout(toastTimer)
      toastTimer=setTimeout(()=>toast.textContent='',8000)
    }
    return
  }
  if(k==='undo'){if(await act(k,id))message('Notification restaurée');return}
  if(k==='read'||k==='toggleRead'){
    const v=findRelease(state,id)
    if(v&&await change(v.p,'read',!v.p.read))hide()
    return
  }
  let selection=k==='download'?findRelease(state,id)?.p.asset:undefined
  if(k==='download'&&dlg.querySelector('.assets')){
    selection=[...dlg.querySelectorAll('input[name=asset]:checked')].map(el=>Number(el.value))
    if(!selection.length)return message('Sélectionne au moins un fichier.','error')
    if(selection.length>50)return message('Sélectionne au maximum 50 fichiers à la fois.','error')
  }
  if(await act(k,id,selection)){
    if(k==='download'||k==='retry')go('download')
    if(k==='publish'&&!$('#notice'))message('Publication reçue · Consulte les notifications','info')
    if(['ignore','remind','open'].includes(k))hide()
  }
})
document.addEventListener('input',ev=>{
  if(ev.target.id==='alerts-query'){alertQuery=ev.target.value;alertLimit=60;return render()}
  if(ev.target.id==='query'){
    query=ev.target.value
    $('#results').innerHTML=repoList(state,filter,query,repoFilter)
    readOnly()
  }
})
document.addEventListener('change',async ev=>{
  if(ev.target.id==='repo-filter'){repoFilter=ev.target.value;return render()}
  if(ev.target.dataset.repoType){
    const select=ev.target
    const r=state.repos.find(row=>row.id===select.dataset.repoType)
    if(!r)return
    select.disabled=true
    if(!await act('change',r.id,{field:'repoType',before:r.repoType??null,next:select.value}))select.value=r.repoType||'unknown'
    select.disabled=offline
    return
  }
  if(ev.target.dataset.option){
    const select=ev.target
    const {option:field,target}=select.dataset
    const row=target==='global'?state?.prefs:state?.repos.find(r=>r.id===target)
    if(!row)return
    const before=row.downloads73?.[field]??null
    const original=target==='global'?String(downloadOptions(state)[field]):String(before??'')
    const next=select.value===''?null:field==='cleanupHours'?Number(select.value):select.value==='true'
    select.disabled=true
    if(!await act('download-pref',target,{field,before,next}))select.value=original
    select.disabled=offline
    return
  }
  if(ev.target.id==='source'){alertSource=ev.target.value;alertLimit=60;render();return}
  if(ev.target.id==='pushMode'){
    if(!await change(state.prefs,'pushMode',ev.target.value))ev.target.value=state?.prefs.pushMode||'detailed'
    return
  }
  if(ev.target.dataset.hour&&!await act('pref',ev.target.dataset.hour,ev.target.value))ev.target.value=state?.prefs[ev.target.dataset.hour]||''
})
document.addEventListener('submit',async ev=>{
  ev.preventDefault()
  if(ev.target.dataset.form==='translation'){
    const prefs=settingsFrom(ev.target)
    if(prefs.summaryAt<=prefs.simpleAt)return message('Le seuil du résumé doit dépasser celui de la simplification.','error')
    return saveTranslation(ev.target,prefs)
  }
  if(ev.target.dataset.form==='roles'){
    const {id,release,tag}=ev.target.dataset
    const items=Array.from(ev.target.querySelectorAll('select[data-asset-name]'),el=>({file:el.dataset.assetName,role:el.value}))
    if(items.filter(a=>a.role==='primary').length!==1)return message('Choisis un seul fichier principal','error')
    if(await act('asset-policy',id,{tag,items}))show('detail',release)
    return
  }
  const value=new FormData(ev.target).get('value').trim()
  if(['editVersion','editCategory'].includes(ev.target.dataset.form)){
    const r=state.repos.find(r=>r.id===ev.target.dataset.id)
    const version=ev.target.dataset.form==='editVersion'
    if(!r)return message('Ce dépôt n’est plus disponible','error')
    if(version&&/github_pat_|gh[pousr]_/i.test(value))return message('Version incorrecte.','error')
    if(version&&value&&!r.releases.some(p=>p.tag===value)&&!/^[\p{L}\d][\p{L}\p{M}\d ._+-]{0,89}$/u.test(value))
      return message('Commence par une lettre ou un chiffre. Espaces, points, tirets, + et _ autorisés.','error')
    if(await change(r,version?'local':'category',version?value||null:value))show('repoInfo',r.id)
    return
  }
  if(ev.target.dataset.form==='join'){
    try{await request('join',{pin:value});retain([]);await sync(true);go('home')}
    catch(err){message(connectionError(err),'error')}
  }else if(ev.target.dataset.form==='add'){
    const valid=/^https:\/\/github\.com\/([a-z0-9][a-z0-9-]{0,38})\/([a-z0-9_][a-z0-9_.-]{0,99})\/?$/i.exec(value)
    if(!valid)return message(invalidAddress,'error')
    const key=(valid[1]+'/'+valid[2]).toLowerCase()
    const duplicate=state.repos.find(r=>(r.owner+'/'+r.slug).toLowerCase()===key)
    if(duplicate)return message(duplicate.active?duplicateMessage:'Ce dépôt est hors suivi. Rétablis-le depuis la liste des dépôts.','error')
    if(state.repos.filter(r=>r.active).length>=MAX_ACTIVE)return message(limitMessage,'error')
    if(state.repos.length>=MAX_TOTAL)return message(historyLimit,'error')
    if(await act('add','',value)){filter='all';query='';repoFilter='';go('repo')}
  }
})
dlg.addEventListener('cancel',e=>{e.preventDefault();hide()})
document.addEventListener('error',ev=>{
  if(ev.target.matches?.('.avatar img'))ev.target.remove()
},true)
let hold,gesture,preventTap=0
pane.addEventListener('pointerdown',ev=>{
  if(dlg.open||!ev.isPrimary)return
  const source=ev.target.closest('.source .profile')
  const row=ev.target.closest('.swipe')
  document.querySelectorAll('.reveal').forEach(el=>{if(el!==row)el.classList.remove('reveal')})
  gesture={row,x:ev.clientX,y:ev.clientY}
  clearTimeout(hold)
  if(source)hold=setTimeout(()=>{pull=null;preventTap=Date.now()+220;show('context',source.dataset.id)},550)
})
pane.addEventListener('contextmenu',ev=>{
  const source=ev.target.closest('.source .profile')
  if(source){ev.preventDefault();clearTimeout(hold);show('context',source.dataset.id)}
})
pane.addEventListener('pointermove',ev=>{
  if(!gesture)return
  const dx=ev.clientX-gesture.x,dy=ev.clientY-gesture.y
  if(Math.abs(dx)+Math.abs(dy)>10)clearTimeout(hold)
  if(gesture.row&&Math.abs(dx)>39&&Math.abs(dx)>Math.abs(dy)*1.5){
    pull=null
    preventTap=Date.now()+150
    gesture.row.classList.toggle('reveal',dx<0)
    gesture=null
  }
})
for(const type of ['pointercancel','pointerup'])window.addEventListener(type,()=>{clearTimeout(hold);gesture=null})
function keyboard(){
  const h=window.visualViewport?.height||innerHeight
  const shift=Math.max(0,window.visualViewport?.offsetTop||0)
  const inset=Math.max(0,innerHeight-h-shift)
  const typing=innerHeight-h>110&&document.activeElement?.matches('input,textarea')
  if(!typing&&!document.body.classList.contains('typing'))return
  document.body.classList.toggle('typing',Boolean(typing))
  pane.style.setProperty('--visible',h+'px')
  pane.style.setProperty('--kbd',inset+'px')
  pane.style.setProperty('--shift',shift+'px')
  if(typing)document.activeElement.scrollIntoView({block:'nearest'})
}
window.visualViewport?.addEventListener('resize',keyboard)
window.visualViewport?.addEventListener('scroll',keyboard)
document.addEventListener('focusin',()=>requestAnimationFrame(keyboard))
document.addEventListener('focusout',()=>requestAnimationFrame(keyboard))
let pull=null
const strip=$('#pull')
document.addEventListener('touchstart',ev=>{
  pull=!dlg.open&&state&&pane.scrollTop<=0&&ev.touches.length===1?ev.touches[0].clientY:null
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
    if(await sync(true)&&!activationRefused)message('Données actualisées')
  }
  strip.style.height='0';strip.textContent=''
}
document.addEventListener('touchend',finishPull)
document.addEventListener('touchcancel',finishPull)
window.addEventListener('hashchange',route)
window.addEventListener('online',()=>sync(true))
window.addEventListener('pageshow',ev=>{if(ev.persisted)resume()})
window.addEventListener('offline',()=>{syncError='Connexion Internet indisponible.';offline=true;render()})
let renewedAt=0,renewing
async function foreground(){
  if(document.hidden||state?.demo)return
  if(renewing)return renewing
  if(Date.now()-renewedAt<3600000)return
  renewing=request('start',{}).then(()=>{renewedAt=Date.now()}).finally(()=>{renewing=null})
  return renewing
}
async function resume(){
  if(document.hidden||busy)return
  try{await foreground()}catch(err){if(err.status===401)return}
  await sync(true)
  if(state&&dlg.open&&popup==='detail')void loadNotes(item)
}
document.addEventListener('visibilitychange',resume)
for(const event of ['pointerup','keydown'])document.addEventListener(event,ev=>{
  if(ev.isTrusted&&state&&!offline&&!state.demo&&Date.now()-renewedAt>=3600000)resume()
},{passive:true})
navigator.serviceWorker?.addEventListener('message',async event=>{
  if(event.data?.restored){
    if(signalRestored)signalRestored()
    else if(!state){
      await resume()
      if(state)route()
    }
    return
  }
  const id=event.data?.release
  if(typeof id==='string'&&/^[\w-]{1,60}$/.test(id)){
    if(!await sync(true)&&(!state||!findRelease(state,id))){
      pendingRelease=id
      message('Fiche disponible à la reconnexion','info')
      return
    }
    if(state){go('bell');detail(id)}
  }
})
async function live(){
  try{
    const screen=innerWidth+'x'+innerHeight+'-'+(screenX<0?'left':'primary')
    const r=await (await fetch('/live',{cache:'no-store',headers:{'X-Preview':screen,'X-Visible':document.hidden?'no':'yes'}})).json()
    if(!r.hot)return
    if(revision&&revision!==r.revision){
      sessionStorage.setItem('reload',JSON.stringify({y:pane.scrollTop,query,filter,repoFilter,alertFilter,alertQuery,alertSource,popup,item:popup==='withdrawAll'?'':item}))
      return location.reload()
    }
    revision=r.revision
  }catch{}
  setTimeout(live,1050)
}
if(location.hostname==='127.0.0.1')live()
const registration=navigator.serviceWorker?.register('/sw.js',{updateViaCache:'none'}).catch(()=>null)
if(registration){
  let checked=Date.now()
  registration.then(reg=>{
    if(!reg)return
    document.addEventListener('visibilitychange',()=>{
      if(!document.hidden&&Date.now()-checked>=3600000){
        checked=Date.now()
        reg.update().catch(()=>{})
      }
    })
  }).catch(()=>{})
}
async function subscribe(){
  if(!state.vapid||!window.PushManager||!window.Notification||!navigator.serviceWorker){
    return message('Web Push indisponible · Vérifie l’installation et la configuration du relais.','error')
  }
  try{
    if(!state.subscribed&&await Notification.requestPermission()!=='granted')return message('Permission de notification requise','warning')
    const reg=await navigator.serviceWorker.ready
    if(state.subscribed){
      if(await act('unsubscribe'))await (await reg.pushManager.getSubscription())?.unsubscribe()
      return
    }
    const encoded=state.vapid.replaceAll('-','+').replaceAll('_','/')
    const key=Uint8Array.from(atob(encoded),c=>c.charCodeAt(0))
    const sub=await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:key})
    await act('subscribe','',sub.toJSON())
  }catch{message('Impossible d’activer les notifications sur cet appareil','error')}
}
async function start(){
  const pin=location.hash.match(/^#pair=([a-zA-Z0-9_-]{32,64})$/)?.[1]
  if(pin){
    history.replaceState(null,'','/')
    if(!navigator.standalone&&/iPhone|iPad/.test(navigator.userAgent)){
      $('#splash').hidden=true
      view.innerHTML=title('Associer l’iPhone')+
        '<p class="muted">Copie le code. Dans Safari, touche Partager puis Sur l’écran d’accueil. Ouvre ensuite Release Tracker depuis son icône et colle le code dans l’application. Il expire dans deux minutes.</p>'+
        '<code class="pincode"></code><button class="primary wide">Copier le code</button>'
      $('.pincode').textContent=pin
      const copy=$('#view button')
      copy.addEventListener('click',async()=>{
        try{await navigator.clipboard.writeText($('.pincode').textContent);copy.textContent='Code copié'}catch{copy.textContent='Sélectionne le code ci-dessus'}
      })
      const expire=()=>{$('.pincode').textContent='Code expiré';copy.remove()}
      window.addEventListener('pagehide',expire,{once:true})
      setTimeout(expire,120000)
      return
    }
    try{await request('join',{pin});retain([])}catch(err){message(connectionError(err),'error')}
  }
  try{await foreground()}catch(err){if(err.status===401)return}
  await sync(true)
  if(!state)return
  const last=JSON.parse(sessionStorage.getItem('reload')||'null')
  sessionStorage.removeItem('reload')
  if(last){query=last.query;filter=last.filter;repoFilter=last.repoFilter||'';alertFilter=last.alertFilter;alertQuery=last.alertQuery||'';alertSource=last.alertSource||''}
  route()
  if(last){
    pane.scrollTop=last.y
    if(['detail','devices','jobInfo','connection','repoInfo','downloadSettings','diag','history'].includes(last.popup))show(last.popup,last.item)
  }
}
setInterval(()=>{
  tick()
  if(offline&&state&&lastSync&&Date.now()-lastSync>=86400000){
    // La copie de consultation expire. Le journal reste lié à l’association courante.
    clear(true)
    offline=true
    view.innerHTML=title('Release Tracker')+'<p class="muted">Copie locale expirée. Reconnexion en cours…</p>'
  }
  if(!document.hidden&&!busy&&Date.now()>=nextSync&&(state||offline)){
    nextSync=Date.now()+15000
    sync()
  }
},500)
start()
