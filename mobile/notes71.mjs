import {createHash} from 'node:crypto'
import {find,need} from './domain.mjs'
import {preview} from './public/versions.js'
import {translateBatch,kindFor,displayFrench,isFrenchOriginal} from './french71.mjs'

const hash=t=>createHash('sha256').update(t).digest('hex')
const dayMs=86400000
// Plafonds de l'application. Les autres Workers du compte peuvent consommer le même forfait.
const limit=112, neuronBudget=8500, maxBatch=900, reserve=2200, archiveCalls=72
const defaults={mode:'auto',detail:'balanced',simpleAt:1500,summaryAt:3000,
  preferNew:true,preferStars:true,backfill:false,keepOriginal:true}
const get=(sql,k)=>sql.exec('SELECT content FROM notes71 WHERE k=?',k).toArray()[0]?.content
const put=(sql,k,v)=>sql.exec('INSERT OR REPLACE INTO notes71(k,content) VALUES(?,?)',k,JSON.stringify(v))
const options=(s,r)=>({...defaults,...s.translationPrefs,...r.translationPrefs,preferNew:true,backfill:false,...(r.translate===false?{mode:'original'}:{})})
const prefix=p=>'rt72:'+p.detail+':'+p.tag.toLowerCase()+':'
const keyOf=(p,kind,detail)=>prefix(p)+kind+(kind==='summary'?':'+detail:'')
const legacyKey=p=>'fr5:'+p.detail+':'+p.tag.toLowerCase()
// Les fiches entièrement traduites par la 7.1 n'avaient pas encore de mode.
// Les marquer « original » cacherait la traduction au lecteur Windows.
const legacyFull=p=>!p.aiKey&&(!p.aiKind||p.aiKind==='full')&&p.aiStatus==='ready'&&!!p.detail
export function storeNotes(sql,p){
  if(!p.original)return
  const key=hash(p.original)
  sql.exec('INSERT OR IGNORE INTO notes71(k,content) VALUES(?,?)',key,p.original)
  p.detail=key
  p.aiLength=Array.from(p.original).length
  p.original=''
}
export function readNotes(sql,p){
  if(!p.detail)return p
  const raw=get(sql,p.detail)
  need(raw!==undefined,'Notes indisponibles',503)
  const read=k=>{const str=get(sql,k);return str&&JSON.parse(str)}
  const full=keyOf(p,'full'),summary=keyOf(p,'summary',p.aiDetail||'balanced')
  const translated=k=>displayFrench(read(k),raw,k===summary?p:null)
  const current=p.aiKey&&translated(p.aiKey)
  const complete=k=>read('done:'+k)?.status==='ready'?
    (k===p.aiKey?current:translated(k)):undefined
  const notes=current||read(legacyKey(p))||read('fr:'+p.id+':'+p.detail)||p.notes
  // Après le premier résumé, la traduction 7.1 reste une variante consultable.
  // Une ancienne réponse partielle ne suffit pas à valider une intégrale.
  const fullNotes=complete(full)||(legacyFull(p)?notes:
    read('done:'+legacyKey(p))?.status==='ready'?read(legacyKey(p)):undefined)
  // Un résumé et sa traduction exhaustive sont des variantes distinctes du même original.
  return {...p,aiKind:legacyFull(p)?'full':p.aiKind,original:raw,notes,fullNotes,summaryNotes:complete(summary)}
}
export function meter(db,now){
  const day=Math.floor(now/dayMs)
  if(db.ai?.day!==day)db.ai={day,reserved:0,calls:0,translated:0,failed:0}
  const m=db.ai
  // Les anciennes mesures ne contiennent pas le nombre de jetons. Réserve prudente
  // pour les anciens lots de 1 152 jetons jusqu'au prochain jour UTC.
  m.neurons??=Math.min(neuronBudget,(m.reserved||0)*350)
  for(const field of ['batches','summaries','retries','elapsed','timed','held'])m[field]??=0
  return m
}
const tomorrow=m=>(m.day+1)*dayMs
const indexOf=s=>new Map(s.repos.flatMap(r=>r.releases.map(p=>[p.id,{p,r}])))
// Le drapeau « lu » sert aussi aux imports silencieux. Il ne prouve pas une ouverture.
// La bascule retire uniquement le travail automatique ancien, jamais les notes SQLite.
export function migrateQueue(db,now){
  if(db.queue731)return
  const map=indexOf(db.s)
  db.translationQueue=(db.translationQueue||[]).filter(row=>{
    const item=map.get(row.id)
    if(!item?.r.active||item.p.withdrawn)return false
    const {p}=item
    if(row.manual||row.first&&p.detected>now-dayMs||row.lease>now&&row.lease===db.aiBusy)return true
    delete p.aiAfter
    if(p.aiStatus==='retry')delete p.aiStatus
    return false
  })
  db.queue731=1
}

function sorted(db,now,map=indexOf(db.s)){
  const ranked=(db.translationQueue||[]).map((t,i)=>{
    const row=map.get(t.id)
    const group=t.tries?2:t.first?0:1
    const favorite=!!row?.r.star&&options(db.s,row.r).preferStars
    return {t,i,group,favorite}
  })
  return ranked.sort((a,b)=>(a.t.due>now||b.t.due>now?a.t.due-b.t.due:0)||
    a.group-b.group||b.favorite-a.favorite||(a.t.rounds||0)-(b.t.rounds||0)||a.i-b.i).map(x=>x.t)
}
function indicators(p,t,position,db,m,now,disabled){
  const working=t?.lease>now&&t.lease===db.aiBusy
  const ready=p.aiStatus==='ready'||p.translated&&!p.aiStatus
  const state=working?'working':t&&(m.quota||t.quota&&t.due>now)?'quota':t?.tries?'retry':t?'queued':
    p.aiStatus==='failed'?'failed':p.aiStatus==='original'?'original':ready?'ready':p.aiStatus==='partial'?'partial':'unavailable'
  return {aiKind:t?.kind||p.aiKind||(legacyFull(p)?'full':'original'),
    aiState:disabled&&!ready?'unavailable':state,aiRevision:p.aiRevision||0,
    aiAfter:!working&&t&&m.quota?tomorrow(m):!working&&t?.due>now?t.due:undefined,
    aiPosition:state==='queued'?position:undefined}
}

// Les requêtes d'appairage et de catalogue ne passent jamais ici. Les deux lecteurs
// utilisent le même cache et ne retransmettent pas le corps inchangé pendant l'attente.
export function openNotes(sql,db,now,configured,answer,request){
  const {p,r}=find(db.s,answer.id)
  const disabled=!configured||options(db.s,r).mode==='original'
  if(!disabled)queueTranslation(db,p,now,false,r)
  const q=db.translationQueue?.length?sorted(db,now):[]
  const at=q.findIndex(t=>t.id===p.id)
  const flags=indicators(p,q[at],at+1,db,meter(db,now),now,disabled)
  if(p.detail&&request.afterDetail===p.detail&&request.afterRevision===flags.aiRevision)
    return {id:p.id,detail:p.detail,unchanged:true,...flags}
  return {...readNotes(sql,answer),...flags}
}
export function translationView(db,now,configured=true){
  const m=meter(db,now)
  // Le contrôle courant n’a pas besoin d’indexer les publications si la file est vide.
  const q=db.translationQueue?.length?sorted(db,now):[]
  const positions=new Map(q.map((x,i)=>[x.id,{position:i+1,row:x}]))
  let errors=0
  const repos=db.s.repos.map(r=>{
    const disabled=!configured||options(db.s,r).mode==='original'
    const releases=r.releases.map(p=>{
      const current=positions.get(p.id),t=current?.row
      const flags=indicators(p,t,current?.position,db,m,now,disabled)
      if(r.active&&!p.withdrawn&&['failed','retry'].includes(flags.aiState))errors++
      return {...p,beta:preview(p),...flags}
    })
    return {...r,releases}
  })
  return {...db.s,repos,translationPrefs:{...defaults,...db.s.translationPrefs,backfill:false,preferNew:true},
    translationStats:{translated:m.translated,summaries:m.summaries,waiting:q.length,errors,retries:m.retries,
      calls:m.calls,averageMs:m.timed?Math.round(m.elapsed/m.timed):undefined,lastSuccess:db.lastTranslation,
      lastError:db.lastTranslationError,neurons:m.neurons,remaining:Math.max(0,limit-m.reserved),
      limit,resetAt:tomorrow(m),estimated:true,neuronBudget,lastReason:db.lastTranslationReason,rejections:m.rejections}}
}
function validate(value,parent){
  need(value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).every(k=>Object.hasOwn(defaults,k)))
  const v={...defaults,...parent,...value}
  need(['auto','full','summary','original'].includes(v.mode)&&['short','balanced','long'].includes(v.detail))
  need(Number.isSafeInteger(v.simpleAt)&&v.simpleAt>=200&&v.simpleAt<=10000&&Number.isSafeInteger(v.summaryAt)&&
    v.summaryAt>=500&&v.summaryAt<=50000&&v.summaryAt>v.simpleAt)
  for(const field of ['preferNew','preferStars','backfill','keepOriginal'])need(typeof v[field]==='boolean')
  return v
}
const done=p=>p.aiStatus==='original'||p.summaryRevision===72||p.summaryRevision===5&&p.aiStatus==='ready'||p.summaryRevision===3&&p.aiStatus==='ready'
export function queueTranslation(db,p,now,first=false,owner,manual=''){
  if(!p.detail||p.withdrawn||!manual&&(done(p)||p.aiStatus==='failed'))return
  const r=owner||find(db.s,p.id)?.r
  if(!r?.active)return
  const opt=options(db.s,r)
  if(opt.mode==='original')return
  const q=db.translationQueue??=[]
  const i=q.findIndex(x=>x.id===p.id)
  if(i>=0){
    const row=q[i]
    if(row.detail===p.detail&&(!manual||row.lease>now||row.manual===manual&&row.due>now)){
      if(first&&!row.rounds)row.first=true
      return
    }
    if(!manual&&!row.detail&&row.tries){row.detail=p.detail;return}
    q.splice(i,1)
  }
  // 20 dépôts x 100 publications + références conservées. Pas d'éviction par le rattrapage.
  if(q.length>=2200&&!first&&!manual)return
  const task={id:p.id,detail:p.detail,due:now,first,manual,kind:kindForSize(p.aiLength||0,opt)}
  if(manual==='full'||manual==='summary')task.kind=manual
  q.push(task)
}
export function translationAction(db,b,now,configured){
  const {s}=db
  if(b.kind==='translationSettings'){
    const global=b.target==='global'
    const owner=global?s:s.repos.find(r=>r.active&&r.id===b.target)
    need(owner)
    const previous=new Map(s.repos.map(r=>[r,options(s,r)]))
    if(!global&&b.value===null)delete owner.translationPrefs
    else {
      validate(b.value,global?null:s.translationPrefs)
      if(global)for(const r of s.repos)if(r.translationPrefs)validate(r.translationPrefs,b.value)
      owner.translationPrefs={...b.value}
    }
    if(!global)owner.translate=true
    // Les réglages s'appliquent aux demandes en cours et à la prochaine ouverture.
    // Ne jamais créer de travail pour le catalogue entier.
    const changed=new Map()
    const pending=new Map((db.translationQueue||[]).map(t=>[t.id,t]))
    for(const r of s.repos){
      if(!r.active||(!global&&r!==owner))continue
      const opts=options(s,r),before=previous.get(r)
      if(!['mode','detail','simpleAt','summaryAt'].some(k=>opts[k]!==before[k]))continue
      for(const p of r.releases){
        if(!p.detail||p.withdrawn)continue
        if(opts.mode!=='original'&&opts.mode===before.mode&&opts.detail===before.detail&&
          kindForSize(p.aiLength,opts)===kindForSize(p.aiLength,before))continue
        const task=pending.get(p.id)
        if(task)changed.set(p.id,{p,r,task})
        if(opts.mode==='original'||p.aiStatus==='original')continue
        if(p.aiKind===kindForSize(p.aiLength,opts)&&
          (p.aiKind!=='summary'||p.aiDetail===opts.detail)&&done(p))continue
        delete p.summaryRevision
        delete p.aiRequested
        if(p.aiStatus==='failed')delete p.aiStatus
      }
    }
    db.translationQueue=(db.translationQueue||[]).filter(row=>!changed.has(row.id))
    if(configured)for(const {p,r,task} of changed.values())
      queueTranslation(db,p,now,!!task.first,r)
    return {message:'Réglages de traduction enregistrés'}
  }
  need(b.kind==='translationRequest'&&['summary','full','retry'].includes(b.value))
  need(configured,'Traduction indisponible sur ce relais',503)
  const {p,r}=find(s,b.target)||{}
  need(r?.active&&p?.detail&&!p.withdrawn&&options(s,r).mode!=='original','Active la traduction pour ce dépôt.',409)
  const current=db.translationQueue?.find(t=>t.id===p.id)
  if(current?.lease>now||current?.manual&&current.manual===b.value&&current.due<=now)return {message:'Demande déjà en cours'}
  need(!p.aiRequested||now-p.aiRequested>=30000,'Nouvelle demande déjà enregistrée.',429)
  if(current?.quota&&current.due>now)return {message:'Reprise au renouvellement du budget'}
  p.aiRequested=now
  queueTranslation(db,p,now,!!current?.first,r,b.value==='retry'?(p.aiFailedView||'retry'):b.value)
  return {message:'Demande de traduction enregistrée'}
}
function kindForSize(n,opt){
  return opt.mode==='auto'?(n>opt.summaryAt?'summary':n<opt.simpleAt?'full':'simple'):opt.mode
}
function ready(p,status,preview,key,kind,detail){
  Object.assign(p,{aiStatus:status,summaryRevision:72,translated:true,aiKey:key,aiDetail:detail,aiKind:kind,
    notes:[],preview71:preview||'',aiRevision:(p.aiRevision||0)+1})
  delete p.aiAfter
  delete p.aiFailedView
}
export function takeTranslation(sql,db,now,target){
  const q=db.translationQueue||[],m=meter(db,now)
  if(db.aiBusy>now)return
  // Une réponse tardive ne peut plus imputer un lot périmé, même si le
  // plafond empêche de réserver immédiatement le travail suivant.
  delete db.aiBusy
  const map=indexOf(db.s)
  const cached=new Map()
  function lookup(k){
    if(!cached.has(k))cached.set(k,get(sql,k))
    return cached.get(k)
  }
  // Une inférence interrompue est comptée prudemment jusqu'au changement de jour.
  if(m.held){m.neurons+=m.held;m.held=0}
  for(const row of sorted(db,now,map)){
    if(row.due>now||target&&target!==row.id)continue
    const {r,p}=map.get(row.id)||{}
    const remove=()=>q.splice(q.indexOf(row),1)
    if(!r?.active||p.withdrawn||!p.detail||done(p)&&!row.manual){remove();continue}
    const opts=options(db.s,r)
    if(opts.mode==='original'){remove();continue}
    if(row.manual==='summary'||row.manual==='full')opts.mode=row.manual
    if(row.lease){
      row.tries=(row.tries||0)+1
      delete row.lease
      m.failed++
      db.lastTranslationError=now
      db.lastTranslationReason='interruption'
      if(row.tries>=5){remove();p.aiStatus='failed';continue}
    }
    let original
    if(!p.aiLength){
      original=get(sql,p.detail)
      if(original===undefined){remove();p.aiStatus='failed';continue}
      p.aiLength=Array.from(original).length
    }
    const kind=kindForSize(p.aiLength,opts)
    const key=keyOf(p,kind,opts.detail)
    const result=lookup('done:'+key)
    if(result&&lookup(key)&&!(row.manual==='retry'&&JSON.parse(result).status!=='ready')){
      const {status,preview}=JSON.parse(result)
      ready(p,status,preview,key,kind,opts.detail)
      remove()
      continue
    }
    if(kind==='full'){
      const old=legacyKey(p),saved=lookup('done:'+old)
      const meta=saved&&JSON.parse(saved)
      if(meta?.status==='ready'&&lookup(old)){
        ready(p,'ready',meta.preview,old,kind,opts.detail)
        remove()
        continue
      }
    }
    original??=lookup(p.detail)
    if(original===undefined){remove();p.aiStatus='failed';continue}
    if(!row.manual&&isFrenchOriginal(original,p.tag)){
      remove()
      p.aiStatus='original'
      p.aiKind='original'
      p.aiRevision=(p.aiRevision||0)+1
      delete p.aiAfter
      continue
    }
    const urgent=row.first&&!row.tries
    const capped=m.reserved>=limit||m.neurons+maxBatch>neuronBudget||m.quota||
      !urgent&&(m.reserved>=archiveCalls||m.neurons+maxBatch>neuronBudget-reserve)
    if(capped||m.pause>now){
      row.quota=!!capped
      row.due=capped?tomorrow(m):m.pause
      continue
    }
    if(kindFor(original,opts)==='original'){remove();continue}
    m.batches++
    m.reserved++
    m.held=maxBatch
    if(row.tries)m.retries++
    row.due=row.lease=db.aiBusy=now+120000
    row.kind=kind
    row.quota=false
    return {id:p.id,detail:p.detail,tag:p.tag,original,opts,key,kind,started:now,
      day:m.day,lease:row.lease,attempt:row.tries||0}
  }
}
export async function runTranslation(relay,job){
  const {sql}=relay
  const cache=new Map(),pending=new Map()
  const partKey=part=>'part72:'+hash(part)
  const memory={
    get(part){
      if(!cache.has(part))cache.set(part,get(sql,partKey(part)))
      return cache.get(part)
    },
    set(part,value){cache.set(part,value);pending.set(partKey(part),value)}
  }
  const answer=await translateBatch(relay.env.AI,job.original,job.tag,memory,job.attempt,job.opts).catch(()=>null)
  relay.update((db,now)=>{
    if(db.aiBusy!==job.lease)return
    delete db.aiBusy
    const q=db.translationQueue||[]
    const index=q.findIndex(x=>x.id===job.id&&x.lease===job.lease)
    const m=meter(db,now)
    if(job.day===m.day){
      m.held=0
      const calls=answer?.calls??1
      m.calls+=calls
      if(!calls){m.reserved--;m.batches--}
      if(calls){
        m.neurons+=answer?.neurons??maxBatch
        m.elapsed+=Math.max(0,now-job.started)
        m.timed++
      }
      if(answer?.quota)m.quota=true
      if(answer?.inputTokens||answer?.outputTokens){
        m.inputTokens=(m.inputTokens||0)+answer.inputTokens
        m.outputTokens=(m.outputTokens||0)+answer.outputTokens
        if(answer.estimated)m.estimatedBatches=(m.estimatedBatches||0)+1
      }
      if(answer?.rejections){
        m.rejections??={}
        for(const reason of ['schema','missing','markers','instructions','language','content','length']){
          const n=answer.rejections[reason]
          if(Number.isSafeInteger(n)&&n>0)m.rejections[reason]=(m.rejections[reason]||0)+n
        }
      }
    }
    if(index<0)return
    const row=q.splice(index,1)[0]
    const entry=find(db.s,job.id)
    if(!entry||!entry.r.active||options(db.s,entry.r).mode==='original'||entry.p.withdrawn)return
    const p=entry.p
    if(p.detail!==job.detail||p.tag!==job.tag){queueTranslation(db,p,now,!!row.first,entry.r);return}
    for(const [k,v] of pending)sql.exec('INSERT OR IGNORE INTO notes71(k,content) VALUES(?,?)',k,v)
    if(answer?.notes.length&&answer.done){
      put(sql,job.key,answer.notes)
      Object.assign(p,{notes:[],translated:true,aiRevision:(p.aiRevision||0)+1,aiKey:job.key,
        aiDetail:job.opts.detail,aiKind:job.kind,preview71:answer.preview})
    }
    if(answer&&!answer.failed&&!answer.more){
      const status=answer.partial||!answer.done?'partial':'ready'
      put(sql,'done:'+job.key,{status,preview:answer.preview})
      ready(p,status,answer.preview,job.key,job.kind,job.opts.detail)
      if(status==='ready'){
        if(job.kind==='summary')m.summaries++
        else m.translated++
        db.lastTranslation=now
      }
      return
    }
    const failed=!answer||answer.failed>0
    const tries=failed&&!answer?.quota?(row.tries||0)+1:0
    if(failed){
      m.failed++
      db.lastTranslationError=now
      db.lastTranslationReason=answer?.error||'temporary'
    }
    const rounds=(row.rounds||0)+1
    delete p.summaryRevision
    if(tries>=(answer?.error==='invalid'?2:5)||rounds>=96){
      // Une réponse partiellement validée reste lisible sur les deux appareils.
      // Conserver l'original des passages refusés sans relancer à chaque ouverture.
      if(answer?.done&&p.aiKey===job.key){
        p.aiStatus='partial'
        p.summaryRevision=72
        put(sql,'done:'+job.key,{status:'partial',preview:p.preview71})
      }else p.aiStatus='failed'
      p.aiFailedView=row.manual
      delete p.aiAfter
      return
    }
    p.aiStatus=p.translated?'partial':'retry'
    const quota=!!answer?.quota&&job.day===m.day
    // Changer le découpage après un rejet local ne demande pas le délai
    // d'une panne réseau. Cette seconde tentative reste en dernière priorité.
    p.aiAfter=quota?tomorrow(m):now+(answer?.error==='invalid'?1000:failed?Math.min(900000,30000*2**tries):500)
    q.push({id:p.id,detail:p.detail,first:row.first,manual:row.manual,tries,rounds,kind:job.kind,quota,due:p.aiAfter})
  })
}
