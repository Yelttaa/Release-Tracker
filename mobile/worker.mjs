import {initHistory,append,historyPage,normalized} from './history71.mjs'
import {DurableObject} from 'cloudflare:workers'
import {initial,route,advance,decode,collect,answer,failure,health,mergeFeed,scanSource,avatarId,dispatchPush,agentAuth,transmit,publishLabReference} from './connected.mjs'
import {need,find,digest,alert} from './domain.mjs'
import {storeNotes,readNotes,queueTranslation,takeTranslation,runTranslation} from './notes71.mjs'
import {delivered} from './parallel.mjs'
import {recordCheck,updateAccess} from './token-watch.mjs'
import {reserveAdvice,resolveAdvice} from './advisor73.mjs'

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
    initHistory(this.sql)
    this.sql.exec('CREATE TABLE IF NOT EXISTS notes71(k TEXT PRIMARY KEY,content TEXT NOT NULL)')
    this.sql.exec('CREATE TABLE IF NOT EXISTS profile(id INTEGER PRIMARY KEY, body TEXT NOT NULL)')
  }
  // Aucun await dans une mutation. Une requête invalide ne modifie pas le profil.
  update(fn){
    const now=Date.now()
    const rows=this.sql.exec('SELECT body FROM profile WHERE id=1 OR id>=3 ORDER BY id').toArray()
    const prior=rows.map(row=>row.body).join('')
    const db=prior?JSON.parse(prior):initial(now)
    const previous=db.history71?db.s.activity[0]:null
    // V7 Mobile peut déjà avoir repris les téléchargements. Seul history71
    // indique que le format Unified est en place.
    const migrate=prior&&!db.history71
    const result=fn(db,now)
    digest(db.s,now)
    const count=previous?db.s.activity.indexOf(previous):-1
    const fresh=db.s.activity.slice(0,count<0?undefined:count)
    db.history71=true
    db.s.activity=db.s.activity.slice(0,120)
    collect(db,now)
    const body=JSON.stringify(db)
    need(new TextEncoder().encode(body).length<8000000,'Profil plein',507)
    if(body!==prior||fresh.length){
      // La copie, la reprise des événements et le nouveau profil sont indivisibles.
      this.ctx.storage.transactionSync(()=>{
        if(migrate){
          // Exclure les accès, les appareils et la file de commandes de la copie.
          const {repos,jobs,activity,prefs,notices,last,next}=JSON.parse(prior).s
          this.sql.exec('INSERT OR IGNORE INTO profile(id,body) VALUES(2,?)',
            JSON.stringify({repos,jobs,activity,prefs,notices,last,next}))
        }
        append(this.sql,fresh)
        if(body===prior)return
        // La ligne 2 reste intacte. Aucune ligne ne dépasse 1,5 Mo.
        let i=0,part=0
        while(i<body.length){
          let stop=Math.min(i+480000,body.length)
          if(stop<body.length&&/[\uD800-\uDBFF]/.test(body[stop-1]))stop--
          const chunk=body.slice(i,stop)
          if(rows[part]?.body!==chunk)this.sql.exec('INSERT OR REPLACE INTO profile(id,body) VALUES(?,?)',part===0?1:part+2,chunk)
          i=stop
          part++
        }
        if(part<rows.length)this.sql.exec('DELETE FROM profile WHERE id>=?',part+2)
      })
    }
    this.schedule(db)
    return result
  }
  schedule(db){
    // Sans liaison Workers AI, garder la file intacte jusqu'à la prochaine
    // requête ou vérification équipée. Les autres alarmes restent indépendantes.
    const translationDue=typeof this.env.AI?.run==='function'?
      Math.max(db.aiBusy||0,Math.min(...(db.translationQueue||[]).map(x=>x.due))):Infinity
    const next=Math.max(Date.now()+250,Math.min(...db.out.map(x=>x.due),...db.s.reminders.map(x=>x.due),
      db.s.digestDue||Infinity,translationDue,db.labTrial?.due||Infinity,db.labSeries?.due||Infinity,
      this.env.LAB71==='isolated'&&db.labPublish?.due||Infinity,
      db.s.notices.some(n=>n.deferred)?Math.floor(Date.now()/60000)*60000+60000:Infinity))
    // Un lecteur fréquent ne doit jamais repousser l’alarme qui livre une notification.
    if(!Number.isFinite(next)||this.alarmAt&&this.alarmAt<=next)return
    this.alarmAt=next
    this.ctx.waitUntil(this.ctx.storage.setAlarm(next).catch(()=>{this.alarmAt=0}))
  }
  queueLabReference(db,now){
    const {p}=find(db.s,'gh-710001')
    if(![5,72].includes(p.summaryRevision)||p.original){
      db.translationQueue=(db.translationQueue||[]).filter(x=>x.id!==p.id)
      delete p.aiAfter
    }
    storeNotes(this.sql,p)
    queueTranslation(db,p,now,true)
    return {queued:true,offline:!db.s.pc}
  }
  async alarm(){
    this.alarmAt=0
    // Le réseau reste en dehors de la mutation. Une réservation bornée évite deux envois concurrents.
    const batch=this.update((db,now)=>{
      advance(db,now)
      if(this.env.LAB71==='isolated'&&db.labPublish?.due<=now){
        const reference=db.labPublish
        delete db.labPublish
        // Si un client s'est reconnecté, ne pas annoncer un essai hors ligne.
        if(db.s.pc===false&&this.env.AI&&db.s.repos.some(r=>r.active&&r.approved&&
           (r.owner+'/'+r.slug).toLowerCase()==='demo/azur')){
          publishLabReference(db,reference,this.env,now)
          this.queueLabReference(db,now)
        }
      }
      if(this.env.LAB71==='isolated'&&db.labSeries?.due<=now){
        const {index,device}=db.labSeries
        const type=['release','release','transfer','failure'][index]
        const id=index===1?'gh-710002':'gh-710001'
        if(db.s.prefs.alerts&&find(db.s,id)?.p.labOnly&&db.devices.some(d=>d.id===device&&d.subscription)){
          alert(db.s,id,'[TEST V7] Simulation sur écran verrouillé',now,type,device,{trial:true,bytes:db.labBytes})
          if(index<3)db.labSeries={due:now+15000,index:index+1,device}
          else delete db.labSeries
        }else delete db.labSeries
      }
      if(this.env.LAB71==='isolated'&&db.labTrial?.due<=now){
        const {id,device}=db.labTrial
        delete db.labTrial
        const src=find(db.s,id)
        if(src&&db.devices.some(d=>d.id===device&&d.subscription)){
          alert(db.s,id,'[TEST V7] Essai différé',now,'test',device)
          db.labResult={at:now,offline:!db.s.pc}
          // Une seule fois, à l'échéance hors ligne, enrichir exclusivement la
          // fiche de démonstration d'origine. L'alerte n'attend pas l'inférence.
          const {r,p}=src
          if(!db.s.pc&&this.env.AI&&r.active&&r.approved&&!p.withdrawn&&id==='gh-803'&&
             r.owner+'/'+r.slug==='demo/azur'&&p.tag==='v1.2.0'&&r.translate!==false&&
             (r.translationPrefs?.mode??db.s.translationPrefs?.mode)!=='original'){
            const original=readNotes(this.sql,p).original
            if(original==='Prise en charge des profils de démonstration.'){
              p.original=original+'\nFixed a crash when opening the profile menu.'
              for(const field of ['summaryRevision','translated','aiKey','aiStatus','aiAfter','preview71'])delete p[field]
              p.aiRevision=(p.aiRevision||0)+1
              storeNotes(this.sql,p)
              queueTranslation(db,p,now,true,r)
              db.labResult.translationScheduled=true
            }
          }
        }
      }
      collect(db,now)
      const entry=db.out.find(x=>x.due<=now)
      if(!entry){
        if(typeof this.env.AI?.run!=='function')return null
        const job=takeTranslation(this.sql,db,now)
        return job?{translation:job}:null
      }
      const item=find(db.s,entry.release)
      let translation
      if(typeof this.env.AI?.run==='function'&&entry.type==='release'&&item?.p.detail&&!item.p.translated&&item.r.translate!==false&&
        (!db.s.prefs.pushMode||db.s.prefs.pushMode==='detailed')){
        queueTranslation(db,item.p,now,true)
        translation=takeTranslation(this.sql,db,now,item.p.id)
      }
      const copy=structuredClone(db)
      if(translation)copy.previewJob=translation
      entry.due=now+60000
      copy.out=[copy.out.find(x=>x.id===entry.id)]
      return copy
    })
    if(!batch)return
    if(batch.translation)return runTranslation(this,batch.translation)
    const {id,device,notice}=batch.out[0]
    if(batch.previewJob){
      // L’alerte n’attend jamais plus de 1,5 s pour son aperçu. L’alarme
      // reprend le travail réservé si le processus s'interrompt.
      const work=runTranslation(this,batch.previewJob).catch(()=>{})
      this.ctx.waitUntil(work)
      await Promise.race([work,new Promise(resolve=>setTimeout(resolve,1500))])
      const current=this.update((db,now)=>{
        // Pendant l'attente le téléphone a pu renouveler son abonnement, le
        // révoquer ou modifier ses réglages d'affichage.
        collect(db,now)
        const recipient=db.devices.find(d=>d.id===device)
        if(!recipient?.subscription||!db.out.some(x=>x.id===id&&x.device===device))return
        return {s:db.s,recipient}
      })
      if(!current)return
      batch.s=current.s
      batch.devices=[current.recipient]
    }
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
      if(next?.delivery&&['failed','expired'].includes(next.delivery.status)&&batch.s.activity[0]?.icon==='warning')db.s.activity=[batch.s.activity[0],...db.s.activity].slice(0,1000)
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
      // Nouvelle liste de formats et premiers indices de type. Un ETag de la
      // 7.1.5 ne doit pas masquer les fichiers ajoutés à la liste en 7.2.
      // En cas d'échec, la source reste sans ETag jusqu'à sa première réussite.
      if(!db.assets72){db.etags={};db.assets712=true;db.assets72=true}
      db.scanning=now+120000
      db.s.monitor='Contrôle en cours'
      return db.s.repos.filter(r=>r.active).map(r=>({id:r.id,owner:r.owner,slug:r.slug,avatar:r.avatar,tag:db.etags?.[r.id]}))
    })
    if(!repos)return
    let failures=0,reason='',throttled=0,retryAfter=0,expires=0
    let requests=0,avatars=0
    let spare=46-repos.length*2
    const counted=(...args)=>{requests++;return fetch(...args)}
    const results=[]
    for(let i=0;i<repos.length&&!throttled;i+=4){
      await Promise.all(repos.slice(i,i+4).map(async r=>{
        const cache={tag:r.tag,more:()=>spare-- > 0}
        try{
          const data=await scanSource(r.owner+'/'+r.slug,counted,cache,this.env.V7_PUBLIC_GITHUB_READ)
          if(cache.expires)expires=cache.expires
          const direct=data?.[0]?.author
          const avatar=r.avatar||(direct?.login?.toLowerCase()===r.owner.toLowerCase()&&direct?.id)||
            (++avatars,await ownerId(r.owner).catch(()=>null))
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
      db.scanUsage={at:now,requests,avatars,unchanged:results.filter(x=>!x.data).length,active:repos.length}
      for(const r of s.repos.filter(r=>r.active)){
        for(const p of r.releases){
          if(p.original)storeNotes(this.sql,p)
          if(this.env.AI&&r.translate!==false&&(!p.translated||p.aiStatus==='partial'||p.aiStatus==='retry'))
            queueTranslation(db,p,now,p.detected===now,r)
        }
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
        const answer=route(db,data,this.env,now)
        if(data.path==='/api/pc'&&data.body.op==='advice73'&&answer.advice73===true)
          return reserveAdvice(db,now,data.body.value,typeof this.env.AI?.run==='function')
        if(data.path==='/api/pc'&&data.body.op==='status')answer.sqliteBytes=this.sql.databaseSize
        if(answer.historyPage)return historyPage(this.sql,data.body.cursor)
        if(answer.importEvents){
          const events=normalized(db.s,data.body.events,now)
          append(this.sql,events)
          return {received:events.length}
        }
        if(this.env.LAB71==='isolated'&&answer.labReference)return this.queueLabReference(db,now)
        if(data.path==='/api/pc'&&data.body.op==='lab-translation'&&answer.demoText){
          const {p}=find(db.s,'gh-803')||{}
          need(p&&this.env.LAB71==='isolated'&&this.env.AI,'Essai indisponible',409)
          const text='Fixed a crash when opening the settings menu.\nWarning: Do not delete the backup.\nCopy config.json before installation.\nAdded new keyboard shortcuts.'
          if(!p.detail||readNotes(this.sql,p).original!==text){
            delete p.summaryRevision
            delete p.translated
            delete p.aiStatus
            delete p.aiAfter
          }
          p.original=text
          storeNotes(this.sql,p)
          queueTranslation(db,p,now)
          return {queued:true}
        }
        if(data.path==='/api/notes'||data.body?.op==='desktop-notes'&&data.path==='/api/pc'){
          const {r,p}=find(db.s,answer.id)
          if(this.env.AI&&r.translate!==false)queueTranslation(db,p,now,false,r)
          return readNotes(this.sql,answer)
        }
        if(data.path==='/api/pc'&&data.body.op==='poll'&&answer.sources){
          // La traduction est autonome. Aucun transfert des notes vers Windows pour inférence.
          for(const row of answer.sources)row.pending=[]
        }
        return answer
      })
      if(data.path==='/api/pc'&&data.body.op==='advice73')return answer(await resolveAdvice(this,result),req)
      if(data.path==='/api/reconnect'){
        // Toujours la même réponse, même sans abonnement correspondant.
        // Ne pas sérialiser le défi, les clés ou l'adresse de l'abonnement.
        const delivery=result.recovery
        if(delivery)this.ctx.waitUntil(transmit(delivery.subscription,this.env,
          {recovery:delivery.proof,high:true}).catch(()=>{}))
        return answer({},req)
      }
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
