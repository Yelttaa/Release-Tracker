// Observation temporaire. Jamais de données de la V6 ni de clé de l'appareil dans l'état mobile.
import {need} from './domain.mjs'
import {MAX_ACTIVE} from './public/versions.js'

const hour=3600000
const name=r=>(r.owner+'/'+r.slug).toLowerCase()
const running=(db,now)=>db.scanning>now||db.s.commands.length||db.out.length||
  db.s.jobs.some(j=>!['done','cancelled','error'].includes(j.state))

export function comparison(db,b,now,add){
  const s=db.s
  const w=db.trial
  if(b.op==='evidence'){
    const selected=b.summaries===true&&w&&(!w.closed||w.finished)
    return {start:w?.start,end:w?.end,closed:!!w?.closed,finished:w?.finished,plan:w?.plan,
      counts:{notices:s.notices.length,commands:s.commands.length,transfers:s.jobs.length,push:db.out.length},
      events:w?.events||[],checks:w?.checks||[],overflow:!!w?.overflow,
      sources:s.repos.map(r=>({repo:name(r),active:r.active,star:r.star,approved:r.approved,
        last:r.readAt||0,amount:r.releases.length,latest:r.releases[0]?.tag||null,
        summaries:selected?r.releases.slice(0,4)
          .map(p=>({id:p.id,tag:p.tag,ready:!!p.translated,
            text:p.notes.flat().join(' ').slice(0,1800)})):undefined,
        translated:r.releases.filter(p=>p.translated).length}))}
  }
  need(typeof b.plan==='string'&&/^[a-f0-9-]{36}$/.test(b.plan))
  if(b.op==='finish'){
    need(w?.plan===b.plan&&(!w.closed||w.finished),'Comparaison inconnue',409)
    if(!w.finished){
      w.plannedEnd=w.end
      w.end=Math.min(now,w.end)
      w.finished=w.closed=now
    }
    return {closed:true,finished:w.finished,end:w.end}
  }
  if(b.op==='adopt'&&w?.plan===b.plan&&!w.closed)return {start:w.start,end:w.end}
  if(b.op==='restore'&&w?.plan===b.plan&&w.closed&&!w.finished)return {closed:true}
  need(!running(db,now),'Opération en cours',409)
  if(b.op==='restore'){
    need(w?.plan===b.plan&&!w.closed,'Comparaison inconnue',409)
    for(const r of s.repos){
      const old=w.before.find(x=>x.id===r.id)
      if(old)Object.assign(r,old)
      else if(w.added.includes(r.id)){r.active=false;r.approved=false}
    }
    const ids=new Set(s.repos.filter(r=>!r.active).flatMap(r=>r.releases.map(p=>p.id)))
    s.notices=s.notices.filter(n=>!ids.has(n.release)||!n.deferred)
    s.reminders=s.reminders.filter(m=>!ids.has(m.release))
    w.closed=now
    return {closed:true}
  }
  need(b.op==='adopt'&&(!w||w.closed),'Comparaison déjà enregistrée',409)
  need(Array.isArray(b.sources)&&b.sources.length>0&&b.sources.length<=MAX_ACTIVE)
  const unique=new Set()
  for(const x of b.sources){
    need(typeof x?.repo==='string'&&x.repo===x.repo.toLowerCase()&&typeof x.star==='boolean')
    need(!unique.has(x.repo))
    unique.add(x.repo)
  }
  const trial={start:now,end:now+48*hour,plan:b.plan,events:[],checks:[],added:[],
    before:s.repos.map(({id,active,star,approved,since})=>({id,active,star,approved:!!approved,since:since||0}))}
  for(const r of s.repos)if(!unique.has(name(r))){r.active=false;r.approved=false}
  for(const x of b.sources){
    let r=s.repos.find(r=>name(r)===x.repo)
    if(!r){
      r=add(s,x.repo)
      trial.added.push(r.id)
    }
    Object.assign(r,{active:true,approved:true,star:x.star,since:now,readAt:0})
  }
  db.trial=trial
  db.etags={}
  return {scan:true,start:trial.start,end:trial.end}
}

export function observe(db,r,p,now){
  const w=db.trial
  if(!w||w.closed||p.at<w.start||p.at>=w.end||now>w.end+2*hour)return
  if(w.events.length>=500){w.overflow=true;return}
  const n=db.s.notices.find(n=>n.type==='release'&&n.release===p.id)
  w.events.push({repo:name(r),tag:p.tag,id:p.id,published:p.at,seen:now,
    notice:n?.id||null,accepted:0,failed:0})
}
export function delivered(db,notice,status,at=Date.now()){
  if(!notice||!db.trial||db.trial.closed)return
  const e=db.trial.events.find(row=>row.notice===notice)
  if(!e)return
  if(status==='accepted'){
    e.accepted++
    e.acceptedAt??=at
  }
  if(['expired','failed'].includes(status))e.failed++
}
