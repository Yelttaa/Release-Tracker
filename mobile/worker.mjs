import {DurableObject} from 'cloudflare:workers'
import {initial,route,advance,decode,collect,answer,failure,health,mergeFeed,scanSource,avatarId,dispatchPush,agentAuth} from './connected.mjs'
import {need} from './domain.mjs'
import {delivered} from './parallel.mjs'
import {recordCheck,updateAccess} from './token-watch.mjs'

const intervals=1800000
const headers={'User-Agent':'Release-Tracker-Mobile'}
const request=async(url)=>fetch(url,{headers,redirect:'manual',signal:AbortSignal.timeout(6000)})
async function photo(uid){
  const res=await request('https://avatars.githubusercontent.com/u/'+uid+'?s=96')
  const type=res.headers.get('content-type')
  if(!res.ok||!['image/png','image/jpeg','image/webp','image/gif'].includes(type))return new Response(null,{status:404})
  return new Response(res.body,{headers:{'Content-Type':type,'Cache-Control':'private, max-age=3600','X-Content-Type-Options':'nosniff'}})
}
async function ownerId(owner){
  const response=await request('https://github.com/'+encodeURIComponent(owner)+'.png?size=96')
  const url=response.headers.get('location')||''
  const m=url.match(/^https:\/\/avatars\.githubusercontent\.com\/u\/(\d+)(?:[?]|$)/)
  return m?Number(m[1]):null
}
export class PrivateRelay extends DurableObject{
  constructor(ctx,env){
    super(ctx,env)
    this.sql=ctx.storage.sql
    this.sql.exec('CREATE TABLE IF NOT EXISTS profile(id INTEGER PRIMARY KEY, body TEXT NOT NULL)')
  }
  // Aucun await dans une mutation. Une requête invalide ne modifie pas le profil.
  update(fn){
    const now=Date.now()
    const prior=this.sql.exec('SELECT body FROM profile WHERE id=1').toArray()[0]?.body
    const db=prior?JSON.parse(prior):initial(now)
    const migrate=prior&&!db.downloadHistoryV1
    const result=fn(db,now)
    if(migrate&&db.downloadHistoryV1){
      // Conserver les données antérieures sans copier les accès ou les commandes rejouables.
      const {repos,jobs,activity,prefs,notices,last,next}=JSON.parse(prior).s
      this.sql.exec('INSERT OR IGNORE INTO profile(id,body) VALUES(2,?)',
        JSON.stringify({repos,jobs,activity,prefs,notices,last,next}))
    }
    collect(db,now)
    const body=JSON.stringify(db)
    need(new TextEncoder().encode(body).length<1650000,'Profil plein',507)
    if(body!==prior)this.sql.exec('INSERT OR REPLACE INTO profile(id,body) VALUES(1,?)',body)
    if(db.out.length||db.s.reminders.length)this.schedule(db)
    return result
  }
  schedule(db){
    const next=Math.max(Date.now()+250,Math.min(...db.out.map(x=>x.due),...db.s.reminders.map(x=>x.due)))
    // Un lecteur fréquent ne doit jamais repousser l’alarme qui livre une notification.
    if(!Number.isFinite(next)||this.alarmAt&&this.alarmAt<=next)return
    this.alarmAt=next
    this.ctx.waitUntil(this.ctx.storage.setAlarm(next).catch(()=>{this.alarmAt=0}))
  }
  async alarm(){
    this.alarmAt=0
    // Le réseau reste en dehors de la mutation. Une réservation bornée évite deux envois concurrents.
    const batch=this.update((db,now)=>{
      advance(db,now)
      collect(db,now)
      const entry=db.out.find(x=>x.due<=now)
      if(!entry)return
      const copy=structuredClone(db)
      entry.due=now+60000
      copy.out=[copy.out.find(x=>x.id===entry.id)]
      return copy
    })
    if(!batch)return
    const {id,device,notice}=batch.out[0]
    const endpoint=batch.devices.find(d=>d.id===device)?.subscription?.endpoint
    await dispatchPush(batch,this.env,Date.now())
    const respondedAt=Date.now()
    this.update(db=>{
      const dev=db.devices.find(d=>d.id===device)
      const next=batch.devices.find(d=>d.id===device)
      if(dev&&dev.subscription?.endpoint===endpoint){
        if(!next?.subscription)delete dev.subscription
        if(next?.delivery){dev.delivery=next.delivery;delivered(db,notice,next.delivery.status,respondedAt)}
      }
      const i=db.out.findIndex(x=>x.id===id)
      if(i>=0)db.out.splice(i,1,...batch.out)
      if(next?.delivery&&['failed','expired'].includes(next.delivery.status)&&batch.s.activity[0]?.icon==='warning')db.s.activity=[batch.s.activity[0],...db.s.activity].slice(0,60)
    })
  }
  async scan(scheduled=0){
    if(this.env.LAB71==='isolated')return
    const repos=this.update((db,now)=>{
      advance(db,now)
      updateAccess(db,this.env,now)
      if(scheduled&&db.checks?.some(c=>c.at===scheduled))return
      if(db.scanning>now){
        if(scheduled)recordCheck(db,scheduled,'busy',db.s.pc)
        return
      }
      if(db.throttled>now){
        if(scheduled)recordCheck(db,scheduled,'quota',db.s.pc)
        db.s.monitor='Quota GitHub temporairement atteint'
        db.s.next=Math.ceil(db.throttled/intervals)*intervals
        return
      }
      db.scanning=now+120000
      db.s.monitor='Contrôle en cours'
      return db.s.repos.filter(r=>r.active).map(r=>({id:r.id,owner:r.owner,slug:r.slug,avatar:r.avatar,tag:db.etags?.[r.id]}))
    })
    if(!repos)return
    let failures=0,reason='',throttled=0,retryAfter=0,expires=0
    const results=[]
    for(let i=0;i<repos.length&&!throttled;i+=4){
      await Promise.all(repos.slice(i,i+4).map(async r=>{
        const cache={tag:r.tag}
        try{
          const data=await scanSource(r.owner+'/'+r.slug,fetch,cache,this.env.V7_PUBLIC_GITHUB_READ)
          if(cache.expires)expires=cache.expires
          const avatar=r.avatar||await ownerId(r.owner).catch(()=>null)
          results.push({id:r.id,avatar,data,tag:cache.tag})
        }catch(e){failures++;retryAfter=Math.max(retryAfter,cache.retryAfter||0);throttled=Math.max(throttled,cache.wait||0);reason=e.status?' · HTTP '+e.status:' · réseau'}
      }))
    }
    this.update((db,now)=>{
      const s=db.s
      db.throttled=throttled
      db.retryAfter=retryAfter
      updateAccess(db,this.env,now,expires)
      if(scheduled)recordCheck(db,scheduled,throttled?'quota':failures?'error':repos.length?'ok':'empty',s.pc)
      db.etags??={}
      for(const repo of repos){
        const r=s.repos.find(r=>r.id===repo.id)
        if(!r)continue
        const day=new Date(now).toISOString().slice(0,10)
        r.days??={}
        for(const d of Object.keys(r.days))if(d<new Date(now-29*86400000).toISOString().slice(0,10))delete r.days[d]
        const sample=r.days[day]??=[0,0,0]
        sample[0]++
        const ok=results.some(row=>row.id===r.id)
        if(ok||!throttled)health(s,r,ok,now)
        if(!ok)sample[1]++
      }
      for(const row of results){
        const r=s.repos.find(r=>r.active&&r.id===row.id)
        if(!r)continue
        r.readAt=now
        if(row.avatar)r.avatar=row.avatar
        if(!row.data){mergeFeed(s,r,null,now,db);continue}
        db.etags[r.id]=row.tag
        if(!r.avatar)avatarId(s,r,row.data[0])
        mergeFeed(s,r,row.data,now,db)
      }
      s.next=(Math.floor(now/intervals)+1)*intervals
      if(!failures&&repos.length)s.last=now
      s.monitor=failures?'Sources indisponibles · '+failures+reason:repos.length?'Active':'Aucun dépôt'
      if(throttled){
        s.monitor='Quota GitHub temporairement atteint'
        s.next=Math.max(s.next,Math.ceil(throttled/intervals)*intervals)
      }
      db.scanning=0
    })
  }
  async fetch(req){
    try{
      const data=await decode(req,this.env.PUBLIC_ORIGIN)
      const result=this.update((db,now)=>{
        updateAccess(db,this.env,now)
        if(this.env.LAB71==='isolated'){
          need(!['adopt','restore','finish'].includes(data.body?.op)&&!['add','check'].includes(data.body?.kind),
            'Recette isolée · catalogue fictif uniquement',403)
        }
        return route(db,data,this.env,now)
      })
      if(result.scan)this.ctx.waitUntil(this.scan())
      if(this.env.LAB71==='isolated'&&result.avatar)return new Response(null,{status:404})
      return result.avatar?await photo(result.avatar):answer(result,req)
    }catch(error){return failure(error)}
  }
}
function relay(env){
  return env.RELAY.get(env.RELAY.idFromName('private-v7'))
}
export default {
  async fetch(req,env){
    try{
      const u=new URL(req.url)
      need(u.protocol==='https:'&&u.origin===env.PUBLIC_ORIGIN&&env.PC_HASH,'Relais non configuré',503)
      if(!u.pathname.startsWith('/api/'))return env.ASSETS.fetch(req)
      if(u.pathname==='/api/pc')agentAuth(req.headers.get('authorization'),env)
      return await relay(env).fetch(req)
    }catch(error){return failure(error)}
  },
  async scheduled(_event,env,ctx){
    if(env.PC_HASH&&env.PUBLIC_ORIGIN)ctx.waitUntil(relay(env).scan(_event.scheduledTime||Date.now()))
  }
}
