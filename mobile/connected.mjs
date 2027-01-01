import {allowedName,filesFor,isArchive,format} from './public/assets.js'
import {presentation} from './notifications71.mjs'
import {downloaded,desktop,seed} from './desktop.mjs'
import {preview,MAX_ACTIVE,MAX_TOTAL,limitMessage,invalidAddress} from './public/versions.js'
import {checkCapacity} from './domain.mjs'
import {migrateDownloads,downloadAction,reconcile,scheduleDownload,refreshProject,retention,retentionPoll} from './downloads73.mjs'
import {downloadOptions,cleanupStates} from './public/downloads73.js'
// Code commun au Worker et au serveur HTTP de recette. Aucun état de démonstration.
import {createHash,randomBytes,timingSafeEqual} from 'node:crypto'
import {act,activity,alert,can,find,id,need,Problem,tick,pendingView,requestedFile,unavailable,unavailableMessage} from './domain.mjs'
import {comparison,observe} from './parallel.mjs'
import {expiryDate} from './token-watch.mjs'
import {translationAction,translationView} from './notes71.mjs'
import {buildPushPayload} from '@block65/webcrypto-web-push'

export const hash=v=>createHash('sha256').update(v).digest('hex')
const token=()=>randomBytes(32).toString('base64url')
const day=86400000
const month=28*day
// L'ouverture de l’app renouvelle l’association. Les contrôles en arrière-plan ne la prolongent pas.
function renew(dev,session,now){
  if(dev.pending)return {}
  if(now-(dev.rotated||0)>=day){
    const cookie=token()
    // La réponse peut se perdre. Le premier appel avec le nouveau cookie confirme sa réception.
    dev.pending={digest:hash(cookie),at:now,deadline:now+120000}
    return {cookie}
  }
  dev.until=now+month
  return {cookie:session}
}
function deviceFor(db,session,now){
  if(!session)return
  const digest=hash(session)
  const dev=db.devices.find(d=>d.digest===digest||d.pending?.digest===digest)
  if(dev?.pending?.digest===digest){
    dev.digest=digest
    dev.rotated=now
    dev.until=dev.pending.at+month
    delete dev.pending
  }
  return dev
}
const maxAge=90000
const validKey=/^[\w-]{43}$/
const namePattern=/^[A-Za-z0-9][A-Za-z0-9-]{0,38}\/[\w][\w.-]{0,99}$/
const key=(r)=>(r.owner+'/'+r.slug).toLowerCase()
const count=s=>s.repos.reduce((n,r)=>n+(r.active?r.releases.filter(p=>!p.read&&!p.dismissed).length:0),0)
const short=(v,n)=>typeof v==='string'&&v.length>0&&v.length<=n&&!/[\x00-\x1f]/.test(v)
const slug=/^[\w.+-]{1,90}$/
const plain=v=>v&&typeof v==='object'&&!Array.isArray(v)
export function initial(now){
  return {devices:[],used:[],out:[],s:{live:true,pc:null,seen:0,last:0,next:0,checked:0,
    activity:[],repos:[],jobs:[],commands:[],reminders:[],notices:[],
    prefs:{alerts:true,quiet:false,start:'22:00',end:'07:00',sync:true,color:'menthe'}}}
}
function replay(db,b,now){
  need(Number.isSafeInteger(b.stamp)&&Math.abs(b.stamp-now)<=maxAge&&typeof b.nonce==='string'&&/^[a-f0-9-]{36}$/.test(b.nonce),'Requête expirée',409)
  db.used=db.used.filter(v=>v[1]>=now)
  need(db.used.length<600,'Trop de requêtes',429)
  need(!db.used.some(v=>v[0]===b.nonce),'Déjà traité',409)
  db.used.push([b.nonce,now+2*maxAge])
}
export function agentAuth(auth,env){
  const key=auth?.match(/^Bearer ([\w-]{43})$/)?.[1]
  need(key&&/^[a-f0-9]{64}$/.test(env.PC_HASH||'')&&timingSafeEqual(Buffer.from(hash(key)),Buffer.from(env.PC_HASH)),'PC non autorisé',403)
}
function validateSubscription(sub){
  need(plain(sub)&&plain(sub.keys)&&short(sub.endpoint,2048))
  const {p256dh,auth}=sub.keys
  need(/^https:\/\/web\.push\.apple\.com\/[A-Za-z0-9_.~%/-]+$/.test(sub.endpoint)&&
    /^[\w-]{87}$/.test(p256dh)&&/^[\w-]{22}$/.test(auth),'Abonnement Apple invalide')
  return {endpoint:sub.endpoint,keys:{p256dh,auth}}
}
export async function transmit(sub,env,notification,send=fetch){
  const subscription=validateSubscription(sub)
  const {release,unread,type,display,notice}=notification
  const data=JSON.stringify(notification.recovery?
    {v:71,type:'reconnect',proof:notification.recovery}:
    {v:71,release,unread,type,display,event:notice})
  need(new TextEncoder().encode(data).length<=3000,'Alerte trop longue')
  const payload=await buildPushPayload({data,options:{ttl:notification.recovery?120:3600}},
    subscription,{subject:env.VAPID_SUBJECT,publicKey:env.VAPID_PUBLIC,privateKey:env.VAPID_PRIVATE})
  const headers=new Headers(payload.headers)
  if(notice)headers.set('Topic',hash(notice).slice(0,32))
  headers.set('Urgency',notification.high?'high':'normal')
  return (await send(subscription.endpoint,{...payload,headers,redirect:'manual',signal:AbortSignal.timeout(8000)})).status
}
export function collect(db,now){
  const {s}=db
  s.notices=s.notices.filter(n=>!n.command||s.commands.some(c=>c.id===n.command))
  for(const n of s.notices){
    if(n.deferred||n.dispatched)continue
    n.dispatched=true
    for(const device of db.devices)if(device.subscription&&device.until>now&&(!n.recipient||device.id===n.recipient))
      db.out.push({id:id(),notice:n.id,type:n.type,release:n.release,high:n.high,summary:n.summary,device:device.id,tries:0,due:now,expires:now+3600000})
  }
  db.out=db.out.filter(x=>x.expires>now&&db.devices.some(v=>v.id===x.device&&v.subscription&&v.until>now)
    &&s.notices.some(n=>(x.notice?n.id===x.notice:n.release===x.release)&&!n.deferred)).slice(-1536).sort((a,b)=>Number(!!b.high)-Number(!!a.high)||a.due-b.due)
}
function addSource(s,repo){
  need(namePattern.test(repo),invalidAddress,422)
  checkCapacity(s)
  const [owner,slug]=repo.split('/')
  const r={owner,slug,art:'mountain',name:slug,id:id(),active:true,star:false,local:null,tag:null,releases:[],repoType:'unknown',repoTypeManual:false}
  r.fetchStatus='pending'
  s.repos.push(r)
  return r
}
// La liste du PC initialise le profil. Ensuite les modifications mobiles font autorité.
// Les anciennes pulsations Windows n’écrasent jamais une déclaration de version.
function syncSources(s,items,now,suspended){
  need(Array.isArray(items)&&items.length<=MAX_TOTAL)
  // Les autorisations Windows peuvent inclure des sources retirées du suivi.
  need(items.filter(i=>!s.repos.some(r=>!r.active&&key(r)===i?.repo?.toLowerCase?.())).length<=MAX_ACTIVE,limitMessage,422)
  for(const r of s.repos)if(!suspended.has(r.id))r.approved=false
  for(const item of items){
    need(plain(item)&&typeof item.repo==='string'&&namePattern.test(item.repo))
    let r=s.repos.find(r=>key(r)===item.repo.toLowerCase())
    if(!r){
      r=addSource(s,item.repo)
      r.star=item.star===true
    }
    r.approved=true
    if(item.downloadOnly===true)r.downloadOnly=true
    else delete r.downloadOnly
    // Amorçage en lecture seule par le PC associé, uniquement pour une liste encore vide.
    if(!r.releases.length&&r.active&&Array.isArray(item.bootstrap)&&item.bootstrap.length){
      const entries=item.bootstrap.slice(0,100)
      need(entries.every(x=>plain(x)&&Number.isSafeInteger(x.id)&&typeof x.tag_name==='string'&&
        typeof x.body==='string'&&x.body.length<=5000&&Array.isArray(x.assets)&&x.assets.length<=100&&
        x.assets.every(a=>plain(a)&&typeof a.name==='string'&&Number.isSafeInteger(a.id))))
      mergeFeed(s,r,entries,now)
      if(r.releases.length)r.fetchStatus='ok'
      if(r.releases.length&&!s.last)s.monitor='Import initial du PC'
    }
    if(Array.isArray(item.translations))for(const t of item.translations.slice(0,100)){
      const p=r.releases.find(v=>v.id===t.id)
      if(!p||p.summaryRevision>=3||p.aiStatus||!Array.isArray(t.notes))continue
      if(t.revision===2)p.summaryRevision=2
      if(!t.notes.length)continue
      need(t.notes.length<=10&&t.notes.every(g=>Array.isArray(g)&&g.length<=12&&g.every(v=>short(v,1300))))
      p.notes=t.notes;p.translated=true
    }
  }
}
export function recordRelease(s,r,data,now,silent=!r.releases.length,index,backfill=false){
  if(!data||data.draft)return
  const tag=data.tag_name
  if(typeof tag!=='string'||!slug.test(tag)||tag==='..'||tag==='.'||!Number.isSafeInteger(data.id))return
  const rid='gh-'+data.id
  const prior=index?index.get(rid):find(s,rid,false)
  if(prior&&prior.r!==r)return
  const at=Date.parse(data.published_at)
  if(!Number.isFinite(at)||at>now+300000)return
  // Les liens tarball_url/zipball_url générés par GitHub ne sont jamais des assets.
  const seen=new Set()
  const archives=(data.assets||[]).filter(a=>{
    if(!a||!Number.isSafeInteger(a.id)||a.id<=0||seen.has(a.id)||!allowedName(a.name)||
       a.state!=null&&a.state!=='uploaded'||!Number.isSafeInteger(a.size)||a.size<=0||a.size>1073741824)return false
    seen.add(a.id)
    return true
  })
  const ambiguousAssets=archives.length>100||new Set(archives.map(a=>a.name.toLowerCase())).size!==archives.length
  if(archives.length>100)archives.length=100
  const first=archives[0]
  const original=String(data.body||'')
  need(original.length<=250000,'Notes trop longues pour une lecture fiable',413)
  const p={id:rid,tag,at,beta:!!data.prerelease,original,read:silent,
    notes:[],size:first?first.size/1048576:0,file:first?.name||null,asset:first?.id||null}
  if(archives.length>1){
    p.archives=archives.map(a=>({file:a.name,asset:a.id,size:a.size/1048576}))
  }
  if(ambiguousAssets)p.ambiguousAssets=true
  p.fingerprint=hash(JSON.stringify((data.assets||[]).map(a=>[a.id,a.name,a.size,a.digest||null]).sort()))
  if(r.fetchStatus==='pending')r.fetchStatus='ok'
  if(prior){
    const old=prior.p
    const changed=old.fingerprint&&old.fingerprint!==p.fingerprint
    const message=old.withdrawn?'Publication rétablie':preview(old)&&!preview(p)?'Version devenue stable':
      old.tag!==tag?'Version renommée':changed?'Fichiers mis à jour':''
    const revision=old.tag!==p.tag||(old.detail?old.detail!==hash(p.original):old.original!==p.original)
    if(!p.archives)delete old.archives
    if(!ambiguousAssets)delete old.ambiguousAssets
    Object.assign(old,{...p,read:old.read,notes:revision?[]:old.notes,withdrawn:false})
    if(!revision&&old.detail)old.original=''
    if(revision){
      delete old.detail
      delete old.aiStatus
      for(const field of ['aiRequested','aiKey','aiDetail','aiLength','aiKind','aiFailedView'])delete old[field]
      delete old.preview71
      old.aiRevision=(old.aiRevision||0)+1
      delete old.aiAfter
      delete old.translated
      delete old.summaryRevision
    }
    if(message&&r.scanned&&!backfill&&r.ignore!==tag&&(!preview(p)||r.followBeta!==false)){
      old.read=false
      activity(s,message+' · '+r.name+' '+p.tag,'box',now)
      alert(s,rid,message+' · '+r.name,now)
    }
    return
  }
  const muted=r.ignore===tag||preview(p)&&r.followBeta===false
  if(muted)p.read=true
  r.releases.unshift(p)
  r.tag=tag
  const today=new Date(now).toISOString().slice(0,10)
  if(!silent&&r.days?.[today])r.days[today][2]++
  if(!silent&&!muted){
    activity(s,r.name+' '+tag+' disponible','box',now)
    alert(s,rid,'Nouvelle publication · '+r.name+' '+tag,now)
  }
  return p
}
export function health(s,r,success,now){
  const was=r.failures||0
  r.failed=!success
  r.failures=success?0:was+1
  const label=success&&was>=3?'Suivi rétabli':r.failures===3?'Dépôt inaccessible':''
  if(label){
    activity(s,label+' · '+r.name,success?'check':'warning',now)
    if(!r.mute)alert(s,null,label+' · '+r.name,now,'health',undefined,{source:r.id,availability:success?'up':'down'})
  }
}
export function mergeFeed(s,r,items,now,db,backfill=false){
  // L'absence sur une page pleine ne prouve jamais un retrait.
  if(items==null){
    if(!r.completeFeed)return
    items=[]
  }else{
    r.completeFeed=items.complete??(items.length<100&&items.every(x=>Number.isSafeInteger(x?.id)))
    r.visible=items.map(x=>'gh-'+x.id)
  }
  for(const p of r.releases){
    if(!r.completeFeed||r.visible.includes(p.id)){
      delete p.missing
      continue
    }
    if(p.withdrawn)continue
    p.missing=(p.missing||0)+1
    if(p.missing===3){
      p.withdrawn=true
      if(backfill)continue
      p.read=false
      activity(s,'Publication retirée · '+r.name+' '+p.tag,'warning',now)
      alert(s,p.id,'Publication retirée · '+r.name,now,'withdrawn')
    }
  }
  const first=!r.scanned&&!r.releases.length
  // Le passage à une fenêtre plus large complète l'historique sans alerter sur les anciennes versions.
  const baseline=r.releases[0]?.at||0
  const seen=new Set(),fresh=[]
  // Plusieurs milliers de publications possibles. Une seule recherche globale par flux.
  const index=new Map()
  if(items.length)for(const repo of s.repos)for(const p of repo.releases)index.set(p.id,{r:repo,p})
  for(const entry of items.slice(0,100).reverse()){
    if(!entry||seen.has(entry.id))continue
    seen.add(entry.id)
    const at=Date.parse(entry.published_at)
    const silent=backfill||at<baseline||(r.since?at<r.since:first)
    const publication=recordRelease(s,r,entry,now,silent,index,backfill)
    if(db&&publication&&!silent)observe(db,r,publication,now)
    if(publication&&!silent){publication.detected=now;fresh.push(publication)}
  }
  r.scanned=true
  r.releases.sort((a,b)=>b.at-a.at)
  const pinned=new Set([...s.jobs.map(j=>j.release),...s.commands.map(c=>c.target),...s.reminders.map(m=>m.release)])
  const current=new Set(r.visible)
  if(items.length)r.releases=r.releases.filter((p,i)=>current.has(p.id)||pinned.has(p.id)||i<100)
  r.tag=r.releases.find(p=>!p.withdrawn)?.tag||null
  refreshProject(s,r,items)
  // Lors d’un amorçage PC les autres autorisations sont encore en cours de lecture.
  if(!first){
    reconcile(s,now)
    scheduleDownload(s,r,fresh,now)
  }
}
// Une seule porte de sortie pour les requêtes authentifiées. Ni une URL issue
// des en-têtes Link/Location ni un autre domaine ne reçoivent le jeton.
export async function githubRead(path,send,cache,credential,etag){
  need(/^\/(?:repos|users)\//.test(path))
  if(credential)need(typeof credential==='string'&&/^[a-zA-Z0-9_]{20,255}$/.test(credential),'Accès de lecture invalide',403)
  const res=await send('https://api.github.com'+path,{
    headers:{Accept:'application/vnd.github+json','User-Agent':'Release-Tracker-Mobile',
      ...(etag?{'If-None-Match':etag}:{}),
      ...(credential?{Authorization:'Bearer '+credential}:{})},
    redirect:'manual',signal:AbortSignal.timeout(9000)})
  if(credential&&(res.ok||res.status===304)){
    cache.expires=expiryDate(res.headers.get('github-authentication-token-expiration'))||cache.expires
  }
  const now=Date.now(),exhausted=res.headers.get('x-ratelimit-remaining')==='0'
  const limit=Number(res.headers.get('x-ratelimit-reset'))*1000
  const retry=res.headers.get('retry-after')
  const delay=retry&&(/^\d+$/.test(retry)?now+Number(retry)*1000:Date.parse(retry))
  if(delay>now&&Number.isSafeInteger(delay))cache.retryAfter=delay
  if(exhausted||res.status===429||res.status===403&&cache.retryAfter){
    cache.wait=Math.max(now+60000,exhausted&&Number.isSafeInteger(limit)?limit:0,cache.retryAfter||0)
  }
  if(res.status===304&&etag)return res
  if(!res.ok){
    // GitHub signale aussi des limites secondaires par 403 sans Retry-After.
    // Ne jamais renvoyer le corps d'erreur ni le journaliser.
    if(res.status===403&&!cache.wait){
      const error=await res.json().catch(()=>null)
      if(/rate limit|abuse detection/i.test(error?.message||''))cache.wait=now+60000
    }else await res.body?.cancel()
    throw new Problem('Source indisponible',res.status)
  }
  return res
}
export async function scanSource(repo,send=fetch,cache={},credential){
  need(namePattern.test(repo))
  const base='/repos/'+repo+'/releases'
  const found=new Map()
  let etag,complete=false
  for(let page=1;page<=4;page++){
    if(page>1&&cache.more)need(cache.more(),'Pagination différée',503)
    const res=await githubRead(base+'?per_page=100'+(page===1?'':'&page='+page),
      send,cache,credential,page===1&&cache.tag)
    if(res.status===304)return null
    const list=await res.json()
    need(Array.isArray(list)&&list.length<=100,'Flux incomplet',502)
    for(const entry of list){
      need(Number.isSafeInteger(entry?.id)&&entry.id>0,'Flux incomplet',502)
      if(!entry.draft&&!found.has(entry.id))found.set(entry.id,entry)
    }
    const next=/;\s*rel="next"/i.test(res.headers.get('link')||'')
    const tag=res.headers.get('etag')
    etag=page===1&&short(tag,200)?tag:null
    if(!next){complete=found.size<100&&list.length<100;break}
    if(found.size>=100)break
    // Ne jamais suivre une URL Link avec l'identifiant GitHub. Reconstruire la page sur la même API.
    need(page<4&&list.length,'Flux incomplet',502)
  }
  cache.tag=etag
  const rows=[...found.values()].sort((a,b)=>Date.parse(b.published_at)-Date.parse(a.published_at)).slice(0,100)
  Object.defineProperty(rows,'complete',{value:complete})
  return rows
}
export function avatarId(s,r,data){
  const author=data?.author
  if(Number.isSafeInteger(author?.id)&&author.id>0&&typeof author.login==='string'&&
    author.login.toLowerCase()===r.owner.toLowerCase())r.avatar=author.id
}
function requestCheck(db,now){
  need(!(db.throttled>now),'Quota GitHub atteint · Reprise au prochain contrôle autorisé',429)
  need(now-(db.s.checked||0)>=1800000,'Contrôle déjà demandé dans les 30 dernières minutes',429)
  db.s.checked=now
  return {scan:true,message:'Vérification demandée'}
}
// Un changement de disponibilité du dossier n’est pas un nouveau transfert.
// Ne pas altérer les dates, les volumes, la version installée ou les alertes.
function recycle(s,x,j){
  if(j){
    j.recycled=true
    delete j.cleanupAt
    j.cleanupStatus='recycled'
    j.cleanupManaged=false
    if(s.retention72?.length)s.retention72=s.retention72.filter(c=>c.target!==j.id)
    j.seq=x.seq
    s.commands=s.commands.filter(c=>c.kind!=='folder'||c.target!==j.id)
  }
  // La dernière copie du dépôt peut déjà être sortie de la fenêtre des 40 transferts.
  const r=s.repos.find(r=>r.downloadedJob===x.id)||
    (j&&s.repos.find(r=>!r.downloadedJob&&r.downloadedRelease===j.release&&r.downloadedAt===(j.completedAt||j.at)))
  if(!r)return
  r.downloadRecycled=true
}
// Seul le rapport authentifié Windows définit le délai et la raison.
// Ne jamais exposer de message système, nom de fichier ou chemin du PC.
function cleanupReport(j,x,now){
  // Une ancienne fiche peut ne pas avoir conservé l’instant exact du reçu.
  // Ne jamais altérer une date établie, ni rejouer l’entrée d’historique.
  if(!j.completedAt&&x.cleanupManaged===true&&Number.isSafeInteger(x.completedAt)&&
      x.completedAt>0&&x.completedAt<=now+300000)j.completedAt=x.completedAt
  if(x.cleanupAt==null)delete j.cleanupAt
  else j.cleanupAt=x.cleanupAt
  if(x.cleanupStatus===undefined)delete j.cleanupStatus
  else j.cleanupStatus=x.cleanupStatus
  if(x.cleanupManaged===undefined)delete j.cleanupManaged
  else j.cleanupManaged=x.cleanupManaged
}
function report(s,x,now){
  const j=s.jobs.find(j=>j.id===x.id)
  if(!j){
    if(x.recycled===true&&x.state==='done'&&x.verified===true&&typeof x.id==='string'&&Number.isSafeInteger(x.seq)&&x.seq>0)
      recycle(s,x)
    return
  }
  if(j.undispatched||x.seq<=j.seq)return
  if(x.state==='cancelled'&&['cancelled','done'].includes(j.state))return
  need(Number.isSafeInteger(x.seq)&&['running','checking','extracting','paused','queued','done','error','cancelled'].includes(x.state))
  if(x.recycled===true){
    need(x.state==='done'&&x.verified===true&&x.bytes===j.total)
    if(j.state==='done'&&j.verified)return recycle(s,x,j)
  }
  const cleanup=x.cleanupAt!==undefined||x.cleanupStatus!==undefined||x.cleanupManaged!==undefined
  if(cleanup){
    need(x.state==='done'&&x.verified===true&&x.bytes===j.total&&!j.recycled&&
      (x.cleanupAt==null||Number.isSafeInteger(x.cleanupAt)&&x.cleanupAt>=0&&x.cleanupAt<=8640000000000000)&&
      (x.cleanupManaged===undefined||typeof x.cleanupManaged==='boolean')&&
      (x.cleanupStatus===undefined||cleanupStates.includes(x.cleanupStatus))&&
      (x.cleanupStatus!=='recycled'||x.recycled===true)&&
      (x.cleanupStatus!=='scheduled'||x.cleanupAt>0))
    if(j.state==='done'&&j.verified){
      j.seq=x.seq
      cleanupReport(j,x,now)
      return
    }
  }
  // Une reprise du PC peut renouveler le numéro de séquence sans modifier
  // le résultat. Cette répétition ne recrée ni version ni confirmation.
  if(j.state==='done'&&x.state==='done'&&j.verified&&x.verified===true&&x.bytes===j.total&&
      x.extracted===j.extracted&&x.count===j.count){
    j.seq=x.seq
    return
  }
  need(!['done','cancelled'].includes(j.state))
  need(Number.isSafeInteger(x.bytes)&&x.bytes>=0&&x.bytes<=j.total&&Number.isFinite(x.speed)&&x.speed>=0)
  const retained=j.zipOnly||j.fileOnly||x.retained===true&&['RAR','7Z'].includes(format(j.file))
  if(x.state==='done')need(x.verified===true&&x.bytes===j.total&&
    (retained?x.extracted===false&&x.removed===false&&x.count===0:x.extracted===true&&Number.isSafeInteger(x.count)&&x.count>0))
  if(x.state==='done'&&retained&&!j.fileOnly)j.zipOnly=true
  const wasError=j.state==='error'
  if(x.state==='error'&&x.issue==='unavailable')j.issue='unavailable'
  else delete j.issue
  Object.assign(j,{seq:x.seq,bytes:x.bytes,speed:x.speed,state:x.state,percent:x.bytes*100/j.total,
    extraction:Number.isFinite(x.extraction)?Math.max(0,Math.min(x.extraction,100)):0,
    verified:x.verified===true,extracted:x.state==='done'&&!retained,removed:x.state==='done'&&x.removed===true,
    count:x.state==='done'?x.count:0,at:now,error:j.issue?unavailableMessage:x.state==='error'?'Échec du transfert ou de la vérification':null})
  if(j.state==='error'&&!wasError&&s.prefs.notifyFailure!==false){
    activity(s,'Échec du transfert · '+find(s,j.release,false).r.name,'warning',now)
    alert(s,j.release,'Transfert interrompu',now,'failure')
  }
  if(j.state==='done'){
    if(cleanup)cleanupReport(j,x,now)
    // Une coupure après extraction peut différer la réception du rapport.
    if(Number.isSafeInteger(x.completedAt)&&x.completedAt>0&&x.completedAt<=now+300000)j.completedAt=x.completedAt
    downloaded(s,j,true)
    // Première synchronisation après une longue coupure, dossier déjà recyclé.
    if(x.recycled===true)return recycle(s,x,j)
    const label=retained?format(j.file)+' vérifié':'Téléchargement et extraction terminés'
    activity(s,label+' · '+find(s,j.release,false).r.name,'check',now)
    alert(s,j.release,label,now,retained?'zip':'transfer',undefined,{bytes:j.total,format:format(j.file)})
  }
}
function selection(p,c){
  if(c.asset==null)return p
  const asset=filesFor(p).find(a=>a.asset===c.asset)
  need(asset,'Fichier retiré',409)
  return asset
}
function exchange(db,b,now){
  const {s}=db
  const discovery=b.discovery73===true
  if(discovery)need(b.trust71===true&&b.downloads73===true&&Array.isArray(b.sources)&&
    !b.ack&&!b.reports?.length&&!b.retentionAck?.length)
  if(b.pendingTrust73!==undefined)need(b.trust71===true&&b.downloads73===true&&
    Array.isArray(b.pendingTrust73)&&b.pendingTrust73.length<=MAX_ACTIVE&&
    b.pendingTrust73.every(name=>typeof name==='string'&&namePattern.test(name)))
  // Au démarrage, l’agent reconstruit les autorisations temporaires depuis
  // l’identité GitHub publique. Ne pas perdre les demandes arrivées hors ligne.
  // Une panne de GitHub ne suspend ensuite que les sources concernées.
  const suspended=new Set(db.pendingTrust73)
  if(b.sources)suspended.clear()
  if(discovery||b.pendingTrust73?.length){
    const waiting=new Set(b.pendingTrust73?.map(name=>name.toLowerCase()))
    for(const r of s.repos)if(r.active&&r.approved&&r.downloadOnly&&
        (discovery||waiting.has(key(r))))suspended.add(r.id)
  }
  if(suspended.size)db.pendingTrust73=[...suspended]
  else delete db.pendingTrust73
  s.seen=now;s.pc=true
  if(b.sources){
    syncSources(s,b.sources,now,suspended)
    enforceTrust(db)
    s.machine=short(b.machine,48)?b.machine:'PC Windows'
    s.version=short(b.version,32)?b.version:null
    s.synced=now
  }
  reconcile(s,now)
  const compatible=c=>!(c.auto72||c.requiresAck)||b.downloads73===true
  // Ne pas accuser réception d'un ordre avant la fin de la revalidation
  // GitHub, même si le client a déjà écrit son identifiant sur disque.
  const blocked=new Set()
  if(suspended.size){
    for(const r of s.repos)if(suspended.has(r.id))for(const p of r.releases)blocked.add(p.id)
    for(const job of s.jobs)if(blocked.has(job.release))blocked.add(job.id)
  }
  let pendingAck73
  if(b.ack){
    const index=s.commands.findIndex(c=>c.id===b.ack&&c.sent&&compatible(c))
    if(b.downloads73&&b.accepted&&(blocked.has(b.ack)||index>=0&&blocked.has(s.commands[index].target))){
      pendingAck73=b.ack
    }else if(index>=0){
      const [c]=s.commands.splice(index,1)
      if(b.accepted===true&&c.kind==='download'){
        const p=find(s,c.target)?.p
        const a=requestedFile(p,c)
        if(!a)unavailable(s,c,now)
        else if(can(s,c.kind,c.target,c.repeat,c.asset)){
          s.jobs.unshift({id:c.id,release:p.id,file:a.file,asset:a.asset,fileOnly:!isArchive(a.file),zipOnly:!!c.zipOnly,state:'queued',seq:0,total:c.total,bytes:0,
            speed:0,percent:0,at:now,order:now,tag:c.tag,requestedAt:c.requestedAt,order73:c.order73,batchSize73:c.batchSize73})
          if(c.device!=='pc')(db.downloadOwners??={})[c.id]=c.device
        }
      }
      if(!b.accepted)activity(s,'Commande refusée par le PC','warning',now)
      else if(c.kind==='open'||c.kind==='folder')activity(s,'Ouverture demandée sur le PC','pc',now)
    }
  }
  if(b.reports){
    need(Array.isArray(b.reports)&&b.reports.length<=32)
    for(const x of b.reports)report(s,x,now)
  }
  // Conserver les volumes antérieurs à la fenêtre de détail, sans conserver d’URL.
  s.jobs=s.jobs.filter((j,i)=>{
    if(i<40||!j.undispatched&&!['done','cancelled'].includes(j.state))return true
    if(j.state==='done'){
      const source=find(s,j.release,false)
      if(source)(s.transfers71??=[]).push({source:source.r.id,tag:source.p.tag,total:j.total,at:j.completedAt||j.at})
    }
    return false
  })
  if(s.transfers71?.length>500)s.transfers71=s.transfers71.sort((a,b)=>b.at-a.at).slice(0,500)
  if(db.downloadOwners){
    const queued=new Set(s.jobs.filter(j=>j.state==='queued').map(j=>j.id))
    for(const id of Object.keys(db.downloadOwners))if(!queued.has(id))delete db.downloadOwners[id]
  }
  // Les téléchargements suivent l'ordre de la file, y compris si le premier
  // est temporairement suspendu. Les actions de contrôle restent possibles.
  let c
  while(!discovery){
    const first=s.commands.find(item=>item.kind==='download')
    const hold=!!pendingAck73||b.holdDownloads73===true||first?.auto72&&find(s,first.target)?.p.missing
    c=s.commands.find(item=>(item.kind!=='download'||item===first&&!hold)&&
      (item.kind!=='retry'||!hold)&&compatible(item)&&!blocked.has(item.target))
    if(!c)break
    if(c.kind==='download'){
      const p=find(s,c.target)?.p
      if(!requestedFile(p,c)){
        s.commands.splice(s.commands.indexOf(c),1)
        unavailable(s,c,now)
        continue
      }
    }
    if(can(s,c.kind,c.target,c.repeat,c.asset))break
    s.commands.splice(s.commands.indexOf(c),1)
    activity(s,'Commande devenue indisponible','warning',now)
  }
  let command=null
  if(c){
    const job=s.jobs.find(j=>j.id===c.target)
    const source=find(s,job?.release||c.target,false)
    if(source){
      const {r,p}=source
      const policy=downloadOptions(s,r)
      if(c.kind==='download'&&!c.sent){
        const {file,asset,size}=selection(p,c)
        c.dispatchedFile={file,asset,size}
        c.requiresAck=b.downloads73===true
        c.zipOnly=isArchive(file)&&!!(r.zipOnly??s.prefs.zipOnly)
        c.keepZip=!policy.deleteZip
      }
      c.sent=true
      const a=c.kind==='download'?c.dispatchedFile||selection(p,c):p
      // L'enveloppe Windows est de courte durée, indépendamment de l'âge
      // de la demande persistante. Une remise réutilise toujours le même UUID.
      command={id:c.id,kind:c.kind,target:c.target,expires:c.kind==='download'?now+300000:c.expires,
        requestedAt:c.requestedAt,repo:key(r),tag:c.tag||p.tag,
        release:p.id,asset:a.asset,file:a.file,total:Math.round(a.size*1048576),repeat:!!c.repeat,
        keepZip:!!c.keepZip,zipOnly:!!c.zipOnly}
      if(b.downloads73===true&&c.kind==='download'){
        Object.assign(command,{auto72:!!c.auto72,browserExtension72:!!r.browserExtension72||r.repoType==='extension',
          openFolder:policy.openFolder,keepOld:policy.keepOld,downloads73:policy})
        if((r.downloads73?.keepOld??s.prefs.downloads73?.keepOld)===true)command.keepOldExplicit=true
      }
    }
  }
  return {command,pendingAck73,sources:b.sources?s.repos.map(r=>({repo:key(r),star:r.star,active:r.active,
    pending:r.active&&r.approved!==false&&r.translate!==false?r.releases.filter(p=>p.original&&(b.summaryRevision===2?p.summaryRevision!==2:!p.translated)).slice(0,1).map(({id,tag,original})=>({id,tag,original})):[]})):undefined}
}
function enforceTrust(db){
  // Une révocation doit s'appliquer avant la prochaine commande, même si le PC
  // n'a pas encore mis à jour son instantané local des appareils.
  for(const r of db.s.repos){
    if(!r.downloadOnly||db.desktopOrigins73?.[r.id]===true||db.devices.some(d=>d.id===db.provenance?.[r.id]))continue
    r.approved=false
    db.s.commands=db.s.commands.filter(c=>c.kind!=='download'||!r.releases.some(v=>v.id===c.target))
  }
}
export function advance(db,now){
  migrateDownloads(db)
  const {s}=db
  for(const r of s.repos){
    if(!r.repoType)refreshProject(s,r)
    if(r.repoType==='extension')r.browserExtension72=true
  }
  db.devices=db.devices.filter(d=>d.until>now)
  for(const d of db.devices){
    if(d.recovery?.until<=now)delete d.recovery
    if(d.pending?.deadline<=now)delete d.pending
  }
  enforceTrust(db)
  reconcile(s,now,db.devices)
  s.commands=s.commands.filter(c=>c.device==='pc'||db.devices.some(d=>d.id===c.device))
  // Reprendre une seule fois les extractions antérieures, sans réémettre leurs alertes.
  if(!db.downloadHistoryV1){
    for(const job of s.jobs)downloaded(s,job)
    db.downloadHistoryV1=true
  }
  s.pc=s.seen?now-s.seen<75000:null
  tick(s,now)
}
function note(s,target){
  const found=find(s,target)
  need(found&&!found.p.withdrawn,'Publication indisponible',404)
  const {p}=found
  return {id:p.id,tag:p.tag,detail:p.detail,original:p.original,notes:p.notes,aiStatus:p.aiStatus,aiRevision:p.aiRevision,
    aiKey:p.aiKey,aiDetail:p.aiDetail,aiKind:p.aiKind}
}
// Cette publication sans fichier sert exclusivement à la recette. Le minuteur
// du relais peut la détecter une fois le dernier battement Windows expiré.
export function publishLabReference(db,b,env,now){
  need(env.LAB71==='isolated'&&env.AI,'Recette seulement',403)
  const {s}=db
  const r=s.repos.find(r=>r.active&&key(r)==='demo/azur')
  need(r?.approved,'Source de test indisponible',409)
  const was=r.scanned
  r.scanned=false
  try{
    for(const [id,tag,body,beta] of [[710001,b.tag,b.body,false],[710002,'v3.0.0-beta1','Préversion de démonstration.',true]]){
      const at=beta?new Date(now).toISOString():b.at
      recordRelease(s,r,{id,tag_name:tag,body,prerelease:beta,published_at:at,assets:[]},now,true)
      const match=find(s,'gh-'+id)
      need(match?.r===r)
      const {p}=match
      p.labOnly=true
      p.detected=now
      p.labOffline=s.pc===false
      if(!beta&&typeof b.previous==='string'&&slug.test(b.previous))p.labPrevious=b.previous
    }
  }finally{r.scanned=was}
  r.releases.sort((a,b)=>b.at-a.at)
  r.tag=r.releases[0].tag
  db.labBytes=Number.isSafeInteger(b.bytes)&&b.bytes>0&&b.bytes<=1073741824?b.bytes:0
  return {labReference:true}
}
export function route(db,{path,body:b,session,auth},env,now){
  const {s}=db
  advance(db,now)
  if(path==='/api/pc'){
    agentAuth(auth,env)
    replay(db,b,now)
    if(['adopt','evidence','restore','finish'].includes(b.op))return comparison(db,b,now,addSource)
    if(b.op==='desktop-seed'){
      if(b.legacy)need(b.revision===hash(JSON.stringify(desktop(translationView(db,now,!!env.AI)))),'Catalogue modifié',409)
      return seed(db,b.items,now,b.legacy)
    }
    if(b.op==='desktop-history')return {historyPage:true}
    if(b.op==='desktop-import-history'){
      need(db.legacyImported,'Import initial requis',409)
      return {importEvents:true}
    }
    if(b.op==='desktop-notes')return note(s,b.target)
    if(b.op==='desktop'){
      const view=desktop(translationView(db,now,!!env.AI))
      const revision=hash(JSON.stringify(view))
      return b.revision===revision?{unchanged:true}:{...view,revision}
    }
    if(b.op==='desktop-action'){
      if(['translationSettings','translationRequest'].includes(b.kind))return translationAction(db,b,now,!!env.AI)
      if(['download-pref','asset-policy'].includes(b.kind))return {message:downloadAction(s,b,now)}
      if(b.kind==='retention')return {message:retention(s,b.target,b.value,'pc',now)}
      if(b.kind==='check')return requestCheck(db,now)
      need(['change','add','download','again','folder','pause','resume','cancel','retry','withdraw','withdrawAll','readAll','remind','ignore'].includes(b.kind))
      const message=act(s,b,'pc',now)
      if(b.kind==='add'){
        s.repos[0].approved=false
        ;(db.desktopOrigins73??={})[s.repos[0].id]=true
      }
      return {message}
    }
    if(b.op==='lab-reference'){
      need(env.LAB71==='isolated'&&env.AI,'Recette seulement',403)
      const r=s.repos.find(r=>r.active&&key(r)==='demo/azur')
      need(r&&r.approved&&typeof b.body==='string'&&b.body.length>0&&b.body.length<16000&&
        typeof b.tag==='string'&&slug.test(b.tag)&&Number.isFinite(Date.parse(b.at))&&Date.parse(b.at)<=now)
      need(!db.labPublish,'Essai déjà programmé',409)
      if(b.whenOffline===true){
        need(s.seen,'Connecte une première fois le client d’essai.',409)
        const {tag,body,at,bytes,previous}=b
        const due=Math.max(now+10000,s.seen+76000)
        db.labPublish={tag,body,at,bytes,previous,due}
        return {due}
      }
      return publishLabReference(db,b,env,now)
    }
    if(b.op==='lab-translation'){
      need(env.LAB71==='isolated'&&env.AI,'Recette seulement',403)
      return {demoText:true}
    }
    if(b.op==='status'){
      return {ai:db.ai,aiConfigured:!!env.AI,translations:db.translationQueue?.length||0,labResult:db.labResult,scanUsage:db.scanUsage,devices:db.devices.length,subscriptions:db.devices.filter(d=>d.subscription).length,
        online:s.pc,seen:s.seen,queue:s.commands.length,transfers:s.jobs.length,push:db.out.length,
        tracked:s.repos.filter(r=>r.active).length,stars:s.repos.filter(r=>r.active&&r.star).length,
        monitor:s.monitor,last:s.last,next:s.next,githubConfigured:!!env.V7_PUBLIC_GITHUB_READ,
        expires:s.expires,expiryConfirmed:s.expiryConfirmed,checks:db.checks||[],lastCron:s.lastCron,
        pushStatus:db.devices.map(d=>d.delivery).filter(Boolean).map(({status,type,at})=>({status,type,at})),
        jobs:s.jobs.slice(0,4).map(({state,percent,verified,extracted,removed,count})=>({state,percent,verified,extracted,removed,count}))}
    }
    if(b.op==='test-push'){
      const devices=db.devices.filter(d=>d.subscription)
      need(devices.length===1,'Un seul appareil abonné est nécessaire',409)
      const dev=devices[0]
      const entry=find(s,b.release)
      need(entry&&entry.r.approved&&entry.p.file&&!preview(entry.p)&&!entry.p.dismissed,'Publication stable indisponible',409)
      need(!dev.testAt||now-dev.testAt>=60000,'Test récent',429)
      need(s.prefs.alerts,'Notifications désactivées')
      dev.testAt=now
      alert(s,entry.p.id,'Test de notification · '+entry.r.name,now,'test',dev.id)
      return {deferred:s.notices[0].deferred}
    }
    if(b.op==='pair'){
      const pin=token()
      db.pair={digest:hash(pin),until:now+120000}
      return {pin}
    }
    need(b.op==='poll')
    const reply=exchange(db,b,now)
    enforceTrust(db)
    if(b.downloads73===true&&!b.discovery73){
      // Démarrage du transfert seulement après confirmation de l'inscription
      // du PC dans la file. Une réponse perdue peut être redemandée sans doublon.
      if(b.accepted===true&&b.ack&&!reply.pendingAck73){
        const job=s.jobs.find(j=>j.id===b.ack&&j.state==='queued')
        const source=job&&find(s,job.release)
        const owner=db.downloadOwners?.[b.ack]
        if(source?.r.approved&&source.r.repoType!=='watch'&&!source.p.withdrawn&&source.r.ignore!==job.tag&&
           (!owner||db.devices.some(d=>d.id===owner)))reply.ackDownload73=b.ack
      }
      const keep=retentionPoll(s,b,db.pendingTrust73)
      if(keep.length)reply.retention72=keep
      // Signaler au PC un changement de délai sans attendre la revue périodique.
      reply.cleanupRevision=hash(JSON.stringify([s.prefs.downloads73?.cleanupHours,
        s.repos.map(r=>[r.id,r.active,r.approved,r.repoType,r.browserExtension72,r.repoTypeConflict,r.downloadOnly,r.downloads73?.cleanupHours])]))
    }
    // Seule l'API du PC expose les identifiants de confiance, sans cookie ni jeton.
    if(b.trust71)reply.reconcile=hash(JSON.stringify([s.repos.map(r=>[r.id,r.active,r.star]),db.devices.map(d=>d.id)]))
    if(reply.sources&&b.trust71){
      reply.paired=db.devices.map(d=>hash(d.id))
      for(const row of reply.sources){
        const source=s.repos.find(v=>key(v)===row.repo)
        const owner=db.provenance?.[source.id]
        if(owner&&db.devices.some(d=>d.id===owner))row.addedBy=hash(owner)
        if(b.downloads73===true&&!owner&&db.desktopOrigins73?.[source.id]===true)row.addedOnPC=true
      }
    }
    return reply
  }
  const dev=deviceFor(db,session,now)
  // L'empreinte choisit seulement la destination déjà inscrite. Elle n'ouvre
  // aucun accès. La preuve n'est livrée qu'au service worker de cet appareil.
  if(path==='/api/reconnect'){
    if(dev||!env.VAPID_PRIVATE||!env.VAPID_PUBLIC||!env.VAPID_SUBJECT||
      typeof b.hint!=='string'||!/^[a-f0-9]{64}$/.test(b.hint))return {}
    const owner=db.devices.find(d=>d.subscription&&hash(d.subscription.endpoint+'\n'+d.subscription.keys.auth)===b.hint)
    if(!owner||owner.recovery?.until>now)return {}
    const proof=token()
    owner.recovery={digest:hash(proof),until:now+120000}
    return {recovery:{subscription:owner.subscription,proof}}
  }
  if(path==='/api/reconnect/finish'){
    need(typeof b.proof==='string'&&validKey.test(b.proof),'Accès refusé',401)
    const digest=hash(b.proof)
    const owner=db.devices.find(d=>d.subscription&&d.recovery?.until>now&&d.recovery.digest===digest)
    need(owner&&(!dev||dev===owner),'Accès refusé',401)
    delete owner.recovery
    if(dev)return {}
    // Ne jamais réinscrire un appareil. La session précédente reste valide
    // jusqu'à la première requête du téléphone avec son nouveau cookie.
    const cookie=token()
    owner.pending={digest:hash(cookie),at:now,deadline:now+120000}
    return {cookie}
  }
  if(path==='/api/join'){
    need(!dev&&typeof b.pin==='string'&&validKey.test(b.pin)&&db.pair?.until>now&&
      db.pair.digest===hash(b.pin)&&db.devices.length<6,'Code invalide, expiré ou déjà utilisé',403)
    delete db.pair
    const cookie=token()
    db.devices.push({digest:hash(cookie),until:now+month,rotated:now,id:id()})
    return {cookie}
  }
  need(dev,'Association nécessaire',401)
  if(path==='/api/start')return renew(dev,session,now)
  if(path==='/api/history')return {historyPage:true}
  if(path==='/api/notes')return note(s,b.target)
  if(path==='/api/state'){
    const {commands,notices,retention72,...rest}=translationView(db,now,!!env.AI)
    return {...rest,retention72:retention72?.map(({target,value})=>({target,value})),lab71:env.LAB71==='isolated',labResult:env.LAB71==='isolated'?db.labResult:undefined,prefs:{...s.prefs,cache:!!dev.cache},commands:commands.map(pendingView),
      notices:notices.filter(n=>!n.deferred&&(!n.recipient||n.recipient===dev.id)).map(({recipient,...n})=>n),
      delivery:dev.delivery,demo:false,associationUntil:dev.until,labClock:env.LAB71==='isolated'?now:undefined,
      vapid:env.VAPID_PRIVATE&&env.VAPID_SUBJECT?env.VAPID_PUBLIC:null,subscribed:!!dev.subscription,
      devices:db.devices.map(d=>({id:d.id,self:d===dev,mark:hash(d.id).slice(0,10)}))}
  }
  if(path.startsWith('/api/avatar/')){
    const num=Number(path.slice(12))
    need(Number.isSafeInteger(num)&&num>0&&s.repos.some(r=>r.avatar===num),'Image inconnue',404)
    return {avatar:num}
  }
  need(path==='/api/action','Route inconnue',404)
  need(Object.keys(b).every(k=>['kind','target','value','stamp','nonce'].includes(k)))
  replay(db,b,now)
  const {kind,target,value}=b
  need(typeof kind==='string'&&(!target||typeof target==='string'))
  switch(kind){
    case 'translationSettings':
    case 'translationRequest':return translationAction(db,b,now,!!env.AI)
    case 'retention':return {message:retention(s,target,value,dev.id,now)}
    case 'asset-policy':
    case 'download-pref':
      return {message:downloadAction(s,b,now)}
    case 'logout':
    case 'revoke':{
      const key=kind==='logout'?dev.id:target
      need(db.devices.some(d=>d.id===key))
      db.devices=db.devices.filter(d=>d.id!==key)
      enforceTrust(db)
      reconcile(s,now,db.devices)
      s.commands=s.commands.filter(c=>c.device!==key)
      return {exit:key===dev.id,message:'Accès révoqué'}
    }
    case 'pref':
      if(target!=='cache')break
      need(typeof value==='boolean')
      dev.cache=value
      return {message:value?'Copie locale activée':'Copie locale supprimée'}
    case 'subscribe':
      need(env.VAPID_PUBLIC&&env.VAPID_PRIVATE&&env.VAPID_SUBJECT,'Web Push non configuré')
      dev.subscription=validateSubscription(value)
      delete dev.recovery
      // Un abonnement Apple réutilisé après réassociation ne doit pas recevoir deux exemplaires.
      for(const other of db.devices)if(other!==dev&&other.subscription?.endpoint===dev.subscription.endpoint){
        delete other.subscription
        delete other.recovery
        delete other.delivery
      }
      delete dev.delivery
      return {message:'Notifications activées'}
    case 'unsubscribe':
      delete dev.recovery
      delete dev.subscription
      delete dev.delivery
      return {message:'Notifications désactivées'}
    case 'check':
      return requestCheck(db,now)
    case 'add':{
      const message=act(s,b,dev.id,now)
      s.repos[0].approved=false
      ;(db.provenance??={})[s.repos[0].id]=dev.id
      return {message}
    }
    case 'lab-series':{
      need(env.LAB71==='isolated'&&dev.subscription&&s.prefs.alerts,'Recette avec Web Push requise',403)
      need(!db.labSeries&&!db.labTrial&&(!dev.testAt||now-dev.testAt>=120000),'Test déjà demandé',409)
      const ref=find(s,'gh-710001')?.p
      need(ref?.labOnly&&ref.aiStatus==='ready'&&find(s,'gh-710002')?.p.labOnly,'Traduction de référence en préparation',409)
      dev.testAt=now
      db.labSeries={due:now+25000,device:dev.id,index:0}
      return {message:'Quatre essais dans 25 s · verrouille ton iPhone'}
    }
    case 'lab-delay':{
      need(env.LAB71==='isolated'&&dev.subscription&&s.prefs.alerts,'Recette avec Web Push requise',403)
      need(!db.labTrial&&!db.labSeries&&(!dev.testAt||now-dev.testAt>=60000),'Test déjà demandé',409)
      const r=s.repos.find(r=>r.active&&key(r)==='demo/azur')
      need(r&&r.approved&&r.releases.some(v=>v.id==='gh-803'&&v.file&&!v.withdrawn))
      dev.testAt=now
      db.labTrial={due:now+120000,id:'gh-803',device:dev.id}
      return {message:'Essai programmé dans 2 min · ferme l’application'}
    }
    case 'test':
      need(dev.subscription,'Active Web Push sur cet appareil')
      need(!dev.testAt||now-dev.testAt>=30000,'Attends 30 secondes entre deux tests',429)
      dev.testAt=now
      break
    case 'publish':case 'pc':case 'pair':
      throw new Problem('Action réservée',403)
  }
  const message=act(s,b,dev.id,now)
  if(kind==='test')return {message:message.includes('différé')?message:'Notification de test demandée'}
  return {message}
}
export async function decode(req,origin){
  const u=new URL(req.url)
  const path=u.pathname
  const get=path==='/api/state'||path.startsWith('/api/avatar/')
  need(u.origin===origin&&!u.search,'Origine refusée',403)
  need(get?req.method==='GET':req.method==='POST','Méthode refusée',405)
  const h=req.headers
  if(path!=='/api/pc'){
    need(!['cross-site','same-site'].includes(h.get('sec-fetch-site'))&&
      (get||h.get('origin')===origin)&&(path.startsWith('/api/avatar/')||h.get('x-rt-client')==='mobile'),'Origine refusée',403)
  }
  let body={}
  if(!get){
    need(h.get('content-type')==='application/json','Format refusé',415)
    // Seul le PC authentifié peut importer le catalogue et ses statistiques.
    const max=path==='/api/pc'?262144:4096
    need(+h.get('content-length')<=max,'Requête trop grande',413)
    const reader=req.body?.getReader()
    need(reader)
    let text='',len=0
    const utf=new TextDecoder()
    while(true){
      const {value,done}=await reader.read()
      if(done)break
      len+=value.byteLength
      need(len<=max,'Requête trop grande',413)
      text+=utf.decode(value,{stream:true})
    }
    try{body=JSON.parse(text+utf.decode())}catch{throw new Problem('Format invalide')}
    need(plain(body))
  }
  return {path,session:h.get('cookie')?.match(/(?:^|; *)__Host-rt7=([\w-]{43})(?:;|$)/)?.[1],
    body,auth:h.get('authorization')}
}
export function answer(data,req){
  const {cookie,recovery,...result}=data
  const headers={'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'}
  if(cookie||data.exit)headers['Set-Cookie']='__Host-rt7='+(cookie||'')+'; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age='+(cookie?month/1000:0)
  if(req.method==='GET'){
    // Une pulsation du PC ne modifie pas l’interface tant qu’il reste en ligne.
    // L’heure réelle reste disponible dès le changement d’état et sur une lecture complète.
    const snapshot=result.pc?{...result,seen:0}:result
    headers.ETag='W/"'+hash(JSON.stringify(snapshot))+'"'
    if(req.headers.get('if-none-match')===headers.ETag)return new Response(null,{status:304,headers})
  }
  return Response.json(result,{headers})
}
export function failure(e){
  return Response.json({error:e instanceof Problem?e.message:'Relais indisponible'},{status:e instanceof Problem?e.status:500,headers:{'Cache-Control':'no-store'}})
}
export async function dispatchPush(db,env,now,send=fetch){
  const item=db.out.find(x=>x.due<=now)
  if(!item)return
  const dev=db.devices.find(d=>d.id===item.device)
  let status=0
  if(dev?.subscription){
    const notice=db.s.notices.find(n=>n.id===item.notice)||item
    const display=presentation(db.s,notice)
    try{status=await transmit(dev.subscription,env,{release:item.release,unread:count(db.s),
      type:item.type,high:item.high,notice:item.notice,display},send)}catch{}
  }
  if(dev)dev.delivery={at:now,type:item.type,status:status>=200&&status<300?'accepted':
    [404,410].includes(status)?'expired':item.tries>=3?'failed':'retry'}
  if(dev&&(status===410||status===404))delete dev.subscription
  if(status>=200&&status<300||status===410||status===404||++item.tries>=4){
    db.out=db.out.filter(x=>x.id!==item.id)
    if(status<200||status>=300)activity(db.s,'Échec de livraison Web Push','warning',now)
  }else item.due=now+30000*2**item.tries
}
