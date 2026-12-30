// Surveillance Cloudflare. La file, la réservation du lot et les ETag persistent
// dans le même profil SQLite que les publications, y compris après éviction du DO.
import {avatarId,githubRead,scanSource,health,mergeFeed} from './connected.mjs'
import {need,Problem,id} from './domain.mjs'
import {recordCheck,updateAccess} from './token-watch.mjs'
import {storeNotes,queueTranslation} from './notes71.mjs'

const interval=1800000, day=86400000
const batchSize=20, maxRequests=44, perSource=6  // 4 pages, 1 liste de tags, 1 propriétaire
const nextSlot=now=>(Math.floor(now/interval)+1)*interval

function message(error,cache){
  if(cache.wait)return ['quota','Quota GitHub atteint.',429]
  if(error?.status>=300&&error.status<400)return ['inaccessible','Dépôt déplacé, vérifie son adresse GitHub.',409]
  switch(error?.status){
    case 401:return ['error','Accès GitHub non autorisé.',503]
    case 404:return ['inaccessible','Dépôt introuvable ou privé.',404]
    case 403:case 451:return ['inaccessible','Dépôt privé ou inaccessible.',403]
    case 502:case 413:
      if(error instanceof Problem&&error.message!=='Source indisponible')return ['error','Réponse GitHub invalide.',502]
  }
  if(error instanceof SyntaxError)return ['error','Réponse GitHub invalide.',502]
  return ['error','GitHub temporairement indisponible.',503]
}
function describe(db,r){
  const owner=r.owner.toLowerCase()
  const known=db.s.repos.find(v=>v.owner.toLowerCase()===owner&&v.avatar)
  return {id:r.id,owner:r.owner,slug:r.slug,avatar:known?.avatar,
    avatarDue:db.ownerRetry735?.[r.id],etag:db.etags?.[r.id],
    empty:r.visible?.length===0||(!r.visible&&!r.releases.length),
    tags:db.tags735?.[r.id]}
}
async function checkTags(repo,previous,cache,send,credential){
  const res=await githubRead('/repos/'+repo+'/tags?per_page=1',send,cache,credential,previous?.etag)
  if(res.status===304)return previous
  const list=await res.json()
  need(Array.isArray(list)&&list.length<=1&&(!list.length||typeof list[0]?.name==='string'),'Tags invalides',502)
  const etag=res.headers.get('etag')
  return {exists:!!list.length,etag:etag?.length<=200?etag:null}
}
function slim(data){
  // GitHub répète le profil complet de chaque contributeur et de chaque asset.
  // Les lots volumineux ne doivent conserver que les champs utilisés par mergeFeed.
  if(!data)return
  for(const [index,entry] of data.entries()){
    need((entry.assets==null||Array.isArray(entry.assets))&&
      (entry.body==null||typeof entry.body==='string'&&entry.body.length<=250000),'Flux incomplet',502)
    const assets=(entry.assets||[]).map(asset=>{
      need(asset&&typeof asset==='object','Flux incomplet',502)
      const {id,name,size,state,digest}=asset
      return {id,name,size,state,digest}
    })
    const {id,tag_name,published_at,body,prerelease,author}=entry
    data[index]={id,tag_name,published_at,body,prerelease,assets,
      author:author&&{id:author.id,login:author.login}}
  }
}
async function inspect(repo,send,credential,usage,owners){
  const cache={tag:repo.etag},key=repo.owner+'/'+repo.slug
  const row={id:repo.id,owner:repo.owner,avatar:repo.avatar,cache}
  const counted=(url,options)=>{
    need(!cache.wait&&usage.requests+usage.avatars<maxRequests,'Pagination différée',503)
    usage.requests++
    return send(url,options)
  }
  try{
    row.data=await scanSource(key,counted,cache,credential)
    slim(row.data)
    const empty=row.data===null?repo.empty:!row.data.length
    if(empty)row.tags=await checkTags(key,repo.tags,cache,counted,credential)
    row.status=empty?(row.tags.exists?'tags':'empty'):'ok'
  }catch(error){
    const [status,text,http]=message(error,cache)
    return {id:repo.id,status,error:new Problem(text,http),cache,unauthorized:error?.status===401}
  }
  // Aucun clic n'est requis pour réparer les anciens avatars, y compris sur
  // 304 et les dépôts d'organisation dont les auteurs sont des contributeurs.
  const owner=repo.owner.toLowerCase()
  for(const entry of row.data||[])avatarId(null,row,entry)
  if(!row.avatar&&owners.has(owner))Object.assign(row,owners.get(owner))
  if(!row.avatar&&!owners.has(owner)&&!(repo.avatarDue>Date.now())&&!cache.wait&&!cache.retryAfter){
    usage.avatars++
    try{
      const res=await githubRead('/users/'+owner,send,cache,credential)
      const user=await res.json()
      if(user?.login?.toLowerCase()===owner&&Number.isSafeInteger(user.id)&&user.id>0)row.avatar=user.id
    }catch{} // L'avatar seul ne doit pas rendre le dépôt inaccessible.
    if(!row.avatar)row.avatarDue=Date.now()+day
  }
  if(row.avatar||row.avatarDue)owners.set(owner,{avatar:row.avatar,avatarDue:row.avatarDue})
  return row
}

function applyRow(db,r,row,sql,env,now,initial=false){
  const s=db.s
  const date=new Date(now).toISOString().slice(0,10)
  const cutoff=new Date(now-29*day).toISOString().slice(0,10)
  r.days??={}
  for(const d of Object.keys(r.days))if(d<cutoff)delete r.days[d]
  const sample=r.days[date]??=[0,0,0]
  sample[0]++
  const starting=initial||!!db.backfill735?.[r.id]
  r.fetchStatus=row.status
  if(row.error){
    sample[1]++
    if(row.status==='inaccessible')health(s,r,false,now)
    return false
  }
  r.readAt=now
  if(row.avatar)r.avatar=row.avatar
  ;(db.ownerRetry735??={})[r.id]=row.avatar?undefined:row.avatarDue
  ;(db.etags??={})[r.id]=row.cache.tag
  ;(db.tags735??={})[r.id]=row.tags
  if(initial){
    r.addedAt735=now
    if(!s.next)s.next=nextSlot(now)
  }
  if(row.data||r.releases.some(p=>p.missing&&!p.withdrawn)){
    // Au retour d'un dépôt précédemment retiré, importer les versions parues
    // pendant son absence sans rejouer leurs alertes ni leurs téléchargements.
    mergeFeed(s,r,row.data,now,db,starting)
    for(const p of r.releases){
      if(p.original)storeNotes(sql,p)
      if(!starting&&p.detected===now&&env.AI&&r.translate!==false)queueTranslation(db,p,now,true,r)
    }
  }
  if(row.status==='ok'&&!r.releases.some(p=>!p.withdrawn&&r.visible?.includes(p.id))){
    // Des publications existent, mais le flux n'a fourni aucune version exploitable.
    // Ne jamais les présenter comme des tags seuls ou une absence de publications.
    r.fetchStatus='error'
    sample[1]++
    delete db.etags[r.id]
    return false
  }
  health(s,r,true,now)
  if(db.backfill735)delete db.backfill735[r.id]
  return true
}

function budget(db,cache,env,now){
  if(cache.wait>now)db.throttled=Math.max(db.throttled||0,cache.wait)
  if(cache.retryAfter>now)db.retryAfter=Math.max(db.retryAfter||0,cache.retryAfter)
  if(cache.expires)updateAccess(db,env,now,cache.expires)
}
function initialize(db,env,now){
  updateAccess(db,env,now)
  // Les ETag d'avant 7.2 ne garantissent pas la présence des assets individuels.
  if(!db.assets72){db.etags={};db.assets712=true;db.assets72=true}
  if(!(db.throttled>now))db.throttled=0
  if(!(db.retryAfter>now))db.retryAfter=0
}
export function previewAddition(db,r,env,now){
  initialize(db,env,now)
  need(!(db.throttled>now),'Quota GitHub atteint.',429)
  need(!(db.retryAfter>now),'GitHub temporairement indisponible.',503)
  return describe(db,r)
}
export async function inspectAddition(repo,env,send=fetch){
  return inspect(repo,send,env.V7_PUBLIC_GITHUB_READ,{requests:0,avatars:0},new Map())
}
export function acceptAddition(db,r,row,sql,env,now){
  initialize(db,env,now)
  budget(db,row.cache,env,now)
  if(!row.error)applyRow(db,r,row,sql,env,now,true)
}

function start(db,now,scheduled,initial=false){
  return db.scan735={scheduled,initial,due:now,queue:[],failures:0,
    usage:{requests:0,avatars:0,unchanged:0,active:0,batches:0,peak:0}}
}
// L'import historique du PC reste silencieux. Les ajouts non amorcés et les
// réactivations ne dépendent pas de la prochaine échéance de trente minutes.
export function queuePending(db,now){
  const pending=db.s.repos.filter(r=>r.active&&(r.fetchStatus==='pending'||!r.fetchStatus))
  if(!pending.length)return
  const run=db.scan735||start(db,now+400,0,true)
  for(const r of pending){
    if(r.fetchStatus==='pending'&&r.scanned)(db.backfill735??={})[r.id]=true
    if(!run.queue.includes(r.id)){
      run.queue.push(r.id)
      run.usage.active++
    }
  }
  if(!run.lease)run.due=Math.max(run.due,db.throttled||0,db.retryAfter||0)
}

// La réservation est inscrite AVANT le réseau. Un redémarrage du relais
// pendant le lot rejoue uniquement les lectures, jamais les notifications.
export function reserveScan(db,now,env,scheduled,continuation){
  initialize(db,env,now)
  if(scheduled&&db.checks?.some(c=>c.at===scheduled))return
  let run=db.scan735
  if(continuation&&(!run||run.due>now))return
  if(!continuation&&run&&(!run.initial||run.lease)){
    if(scheduled&&scheduled!==run.scheduled){
      if(run.initial)db.afterScan735=scheduled
      else recordCheck(db,scheduled,db.throttled?'quota':'busy',db.s.pc)
    }
    if(run.due>now)return
    continuation=true
  }
  if(!continuation){
    if(db.throttled||db.retryAfter){
      if(scheduled)recordCheck(db,scheduled,db.throttled?'quota':'error',db.s.pc)
      db.s.monitor=db.throttled?'Quota GitHub temporairement atteint':'GitHub temporairement indisponible'
      db.s.next=Math.max(nextSlot(now),db.throttled,db.retryAfter)
      return
    }
    run=start(db,now,scheduled)
    const active=db.s.repos.filter(r=>r.active)
    run.usage.active=active.length
    // Une lecture initiale déjà plus récente qu'un cron retardé suffit.
    run.queue=active.filter(r=>!scheduled||!(r.addedAt735>=scheduled)).map(r=>r.id)
  }
  if(db.throttled||db.retryAfter){
    run.due=Math.max(db.throttled,db.retryAfter)
    return
  }
  run.queue=run.queue.filter(key=>db.s.repos.some(r=>r.active&&r.id===key))
  run.lease=id()
  run.due=db.scanning=now+120000
  db.s.monitor='Contrôle en cours'
  return {lease:run.lease,repos:run.queue.slice(0,batchSize).map(key=>describe(db,db.s.repos.find(r=>r.id===key)))}
}

export async function inspectBatch(batch,env,send=fetch){
  const usage={requests:0,avatars:0},rows=[],owners=new Map()
  const stop=Date.now()+15000
  let size=0
  for(const repo of batch.repos){
    if(usage.requests+usage.avatars>maxRequests-perSource||Date.now()>=stop||size>=14000000)break
    const row=await inspect(repo,send,env.V7_PUBLIC_GITHUB_READ,usage,owners)
    rows.push(row)
    for(const entry of row.data||[])size+=(entry.body?.length||0)+entry.assets.length*96
    if(row.unauthorized||row.cache.wait||row.cache.retryAfter)break
  }
  return {lease:batch.lease,rows,usage}
}
export function commitBatch(db,now,batch,sql,env){
  const {s}=db,run=db.scan735
  if(!run||run.lease!==batch.lease)return
  const {usage}=run
  usage.batches++
  usage.requests+=batch.usage.requests
  usage.avatars+=batch.usage.avatars
  usage.peak=Math.max(usage.peak,batch.usage.requests+batch.usage.avatars)
  for(const row of batch.rows){
    budget(db,row.cache,env,now)
    const r=s.repos.find(r=>r.active&&r.id===row.id)
    if(row.unauthorized){
      // L'accès est partagé. Ne pas répéter 99 fois les mêmes identifiants refusés.
      for(const source of s.repos)if(source.active&&run.queue.includes(source.id)){
        source.fetchStatus='error'
        run.failures++
      }
      run.unauthorized=true
      run.queue.length=0
      break
    }
    if(r&&row.error&&(row.cache.wait||row.cache.retryAfter)){
      r.fetchStatus=row.status
      break
    }
    run.queue.shift()
    if(!r)continue
    if(!applyRow(db,r,row,sql,env,now))run.failures++
    if(row.data===null)usage.unchanged++
  }
  db.scanning=0
  delete run.lease
  const resume=Math.max(db.throttled||0,db.retryAfter||0)
  if(run.queue.length){
    run.due=Math.max(resume,now+200)
    if(resume>now){
      s.next=resume
      s.monitor=db.throttled?'Quota GitHub temporairement atteint':'GitHub temporairement indisponible'
      if(db.throttled)for(const r of s.repos)if(run.queue.includes(r.id))r.fetchStatus='quota'
    }
    return
  }
  if(run.scheduled)recordCheck(db,run.scheduled,run.failures?'error':usage.active?'ok':'empty',s.pc)
  if(!run.initial){
    db.scanUsage={at:now,...usage}
    if(!run.failures&&usage.active)s.last=now
  }
  s.next=Math.max(nextSlot(now),resume)
  const failures=s.repos.filter(r=>r.active&&['inaccessible','error','quota','full'].includes(r.fetchStatus)).length
  s.monitor=failures?'Sources indisponibles · '+failures:s.repos.some(r=>r.active)?'Active':'Aucun dépôt'
  if(s.repos.some(r=>r.active&&r.fetchStatus==='full'))s.monitor='Profil plein · dernier catalogue conservé'
  if(run.unauthorized)s.monitor='Accès GitHub non autorisé.'
  delete db.scan735
  if(db.afterScan735){
    const delayed=start(db,now,db.afterScan735)
    delayed.queue=s.repos.filter(r=>r.active).map(r=>r.id)
    delayed.usage.active=delayed.queue.length
    delete db.afterScan735
  }
}
