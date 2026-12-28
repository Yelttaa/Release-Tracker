import {hash} from './connected.mjs'
import {find,need} from './domain.mjs'
import {translateBatch} from './french71.mjs'

const perDay=86400000
const limit=112
const keyOf=p=>'fr5:'+p.detail+':'+p.tag.toLowerCase()
const get=(sql,k)=>sql.exec('SELECT content FROM notes71 WHERE k=?',k).toArray()[0]?.content
const put=(sql,k,v)=>sql.exec('INSERT OR REPLACE INTO notes71(k,content) VALUES(?,?)',k,JSON.stringify(v))
export function storeNotes(sql,p){
  if(!p.original)return
  const key=hash(p.original)
  sql.exec('INSERT OR IGNORE INTO notes71(k,content) VALUES(?,?)',key,p.original)
  p.detail=key
  p.original=''
}
export function readNotes(sql,p){
  if(!p.detail)return p
  const raw=get(sql,p.detail)
  need(raw!==undefined,'Notes indisponibles',503)
  const detail=get(sql,keyOf(p))||get(sql,'fr:'+p.id+':'+p.detail)
  return {...p,original:raw,notes:detail?JSON.parse(detail):p.notes}
}
const finished=p=>p.summaryRevision===5||p.summaryRevision===3&&p.aiStatus==='ready'
export function queueTranslation(db,p,now,first=false){
  if(!p.detail||p.withdrawn||finished(p))return
  const q=db.translationQueue??=[]
  const idx=q.findIndex(x=>x.id===p.id)
  if(idx>=0){
    if(first&&idx>0&&q[idx].due<=now)q.unshift(...q.splice(idx,1))
    return
  }
  if(q.length>=128){
    if(!first)return
    q.pop()
  }
  const task={id:p.id,due:Math.max(now,p.aiAfter||0)}
  if(first)q.unshift(task)
  else q.push(task)
}
export function meter(db,now){
  const day=Math.floor(now/perDay)
  if(db.ai?.day!==day)db.ai={day,reserved:0,calls:0,translated:0,failed:0}
  return db.ai
}
function ready(p,status,preview){
  p.aiStatus=status
  p.summaryRevision=5
  p.translated=true
  p.notes=[]
  p.preview71=preview||''
  delete p.aiAfter
}
export function takeTranslation(sql,db,now,target){
  const q=db.translationQueue||[]
  const m=meter(db,now)
  if(db.aiBusy>now)return
  let i
  while((i=q.findIndex(v=>v.due<=now&&(!target||target===v.id)))!==-1){
    const row=q[i],entry=find(db.s,row.id)
    if(!entry||entry.r.translate===false||entry.p.withdrawn||!entry.p.detail||finished(entry.p)){
      q.splice(i,1);continue
    }
    const p=entry.p,key=keyOf(p)
    const result=get(sql,'done:'+key)
    if(result){
      const {status,preview}=JSON.parse(result)
      ready(p,status,preview)
      q.splice(i,1)
      continue
    }
    if(m.reserved>=limit||(m.batches||0)>=18||m.pause>now){
      const until=m.pause>now?m.pause:(m.day+1)*perDay
      for(const x of q)x.due=Math.max(x.due,until)
      return
    }
    const original=get(sql,p.detail)
    need(original!==undefined,'Notes indisponibles',503)
    const budget=1
    m.batches=(m.batches||0)+1
    m.reserved+=budget
    row.due=db.aiBusy=now+120000
    return {id:p.id,detail:p.detail,tag:p.tag,original,budget,day:m.day,lease:row.due,attempt:row.tries||0}
  }
}
export async function runTranslation(relay,job){
  const {sql}=relay
  // Une phrase réussie n’est plus facturée après une erreur, même dans une autre version.
  const cache=new Map()
  const partKey=part=>(/^[A-Z][A-Za-z0-9_-]+:\s/.test(part)?'label5:':'part5:')+hash(part)
  const pending=new Map()
  const memory={
    get(part){
      if(!cache.has(part))cache.set(part,get(sql,partKey(part)))
      return cache.get(part)
    },
    set(part,value){cache.set(part,value);pending.set(partKey(part),value)}
  }
  const answer=await translateBatch(relay.env.AI,job.original,job.tag,memory,job.attempt).catch(()=>null)
  relay.update((db,now)=>{
    if(db.aiBusy!==job.lease)return
    delete db.aiBusy
    const q=db.translationQueue||[]
    const index=q.findIndex(x=>x.id===job.id)
    const row=index<0?{}:q.splice(index,1)[0]
    const m=meter(db,now)
    if(job.day===m.day){
      m.calls+=answer?.calls||0
      if(answer){m.reserved-=job.budget-answer.calls;if(!answer.calls)m.batches--}
      if(answer?.quota)m.pause=Math.min((m.day+1)*perDay,now+30*60000)
    }
    for(const [k,v] of pending)sql.exec('INSERT OR IGNORE INTO notes71(k,content) VALUES(?,?)',k,v)
    const entry=find(db.s,job.id)
    if(!entry||entry.r.translate===false||entry.p.withdrawn)return
    const p=entry.p
    if(p.detail!==job.detail||p.tag!==job.tag){queueTranslation(db,p,now,true);return}
    const key=keyOf(p)
    if(answer?.notes.length&&answer.done){
      put(sql,key,answer.notes)
      p.notes=[]
      p.translated=true
      p.aiRevision=(p.aiRevision||0)+1
      p.preview71=answer.preview
    }
    if(answer&&!answer.failed&&!answer.more){
      const status=answer.partial?'partial':'ready'
      put(sql,'done:'+key,{status,preview:answer.preview})
      ready(p,status,answer.preview)
      m.translated++
      return
    }
    const failed=!answer||answer.failed>0
    const tries=failed?(row.tries||0)+1:0
    if(failed)m.failed++
    p.aiStatus=p.translated?'partial':'retry'
    p.aiAfter=now+(failed?Math.min(6*3600000,60000*2**Math.min(9,tries-1)):500)
    q.push({id:p.id,tries,due:Math.max(p.aiAfter,m.pause||0)})
  })
}
