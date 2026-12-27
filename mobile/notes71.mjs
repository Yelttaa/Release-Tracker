import {hash} from './connected.mjs'
import {find,need} from './domain.mjs'
import {translate} from './french71.mjs'

const perDay=86400000
// Les notes sont stockées hors de la ligne du profil. La clé de contenu interdit
// de rattacher une réponse tardive à une publication modifiée entre-temps.
export function storeNotes(sql,p){
  if(!p.original)return
  const key=hash(p.original)
  sql.exec('INSERT OR IGNORE INTO notes71(k,content) VALUES(?,?)',key,p.original)
  p.detail=key
  p.original=''
}
export function readNotes(sql,p){
  if(!p.detail)return p
  const raw=sql.exec('SELECT content FROM notes71 WHERE k=?',p.detail).toArray()[0]?.content
  need(raw!==undefined,'Notes indisponibles',503)
  const detail=sql.exec('SELECT content FROM notes71 WHERE k=?','fr:'+p.id+':'+p.detail).toArray()[0]
  return {...p,original:raw,notes:detail?JSON.parse(detail.content):p.notes}
}
export function queueTranslation(db,p,now){
  if(!p.detail||p.withdrawn||p.summaryRevision===3||p.aiAfter>now)return
  const q=db.translationQueue??=[]
  if(!q.some(x=>x.id===p.id)&&q.length<128)q.push({id:p.id,due:now})
}
export function meter(db,now){
  const day=Math.floor(now/perDay)
  if(db.ai?.day!==day)db.ai={day,reserved:0,calls:0,translated:0,failed:0}
  return db.ai
}
export function takeTranslation(sql,db,now){
  const q=db.translationQueue||[]
  const m=meter(db,now)
  while(q.length&&q[0].due<=now){
    const row=q[0],entry=find(db.s,row.id)
    if(!entry||entry.r.translate===false||entry.p.withdrawn||!entry.p.detail||entry.p.summaryRevision===3){
      q.shift();continue
    }
    // Limite conservatrice indépendante du plafond de l'offre gratuite.
    if(m.reserved+14>112){row.due=(m.day+1)*perDay;return}
    const {id,detail,tag,original}=readNotes(sql,entry.p)
    m.reserved+=14
    row.due=now+120000
    return {id,detail,tag,original}
  }
}
export async function runTranslation(relay,job){
  const answer=await translate(relay.env.AI,job.original,job.tag).catch(()=>null)
  relay.update((db,now)=>{
    db.translationQueue=(db.translationQueue||[]).filter(x=>x.id!==job.id)
    const m=meter(db,now)
    m.calls+=answer?.calls||0
    if(answer&&m.reserved>=14)m.reserved-=14-answer.calls
    const entry=find(db.s,job.id)
    if(!entry||entry.r.translate===false||entry.p.withdrawn||entry.p.detail!==job.detail)return
    const p=entry.p
    if(!answer?.done){
      p.aiStatus='original'
      p.aiAfter=now+6*3600000
      m.failed++
      return
    }
    const key='fr:'+p.id+':'+p.detail
    relay.sql.exec('INSERT OR REPLACE INTO notes71(k,content) VALUES(?,?)',key,JSON.stringify(answer.notes))
    p.notes=[]
    p.translated=true
    p.summaryRevision=3
    p.aiStatus=answer.partial?'partial':'ready'
    m.translated++
  })
}
