import {initHistory,append,historyPage,normalized} from './history71.mjs'
import {DurableObject} from 'cloudflare:workers'
import {initial,route,advance,decode,collect,answer,failure,dispatchPush,agentAuth,transmit,publishLabReference} from './connected.mjs'
import {need,find,digest,alert,migratePending} from './domain.mjs'
import {storeNotes,readNotes,queueTranslation,takeTranslation,runTranslation,migrateQueue,openNotes} from './notes71.mjs'
import {delivered} from './parallel.mjs'
import {updateAccess} from './token-watch.mjs'
import {previewAddition,inspectAddition,acceptAddition,queuePending,reserveScan,inspectBatch,commitBatch} from './scan735.mjs'
import {migrateDownloads} from './downloads73.mjs'

async function photo(uid,req){
  const headers={'User-Agent':'Release-Tracker-Mobile'}
  const tag=req.headers.get('if-none-match')
  if(tag&&tag.length<=200)headers['If-None-Match']=tag
  const res=await fetch('https://avatars.githubusercontent.com/u/'+uid+'?s=96',
    {headers,redirect:'manual',signal:AbortSignal.timeout(6000)})
  const type=res.headers.get('content-type')?.split(';')[0].trim().toLowerCase()
  const output={'Cache-Control':'private, max-age=86400','X-Content-Type-Options':'nosniff'}
  if(res.headers.has('etag'))output.ETag=res.headers.get('etag')
  if(res.status===304&&tag)return new Response(null,{status:304,headers:output})
  if(!res.ok||!['image/png','image/jpeg','image/webp','image/gif'].includes(type))return new Response(null,{status:404})
  return new Response(res.body,{headers:{...output,'Content-Type':type}})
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
  update(fn,persist=true){
    const now=Date.now()
    const rows=this.sql.exec('SELECT body FROM profile WHERE id=1 OR id>=3 ORDER BY id').toArray()
    const prior=rows.map(row=>row.body).join('')
    const db=prior?JSON.parse(prior):initial(now)
    migrateDownloads(db)
    migratePending(db.s,now)
    migrateQueue(db,now)
    const previous=db.history71?db.s.activity[0]:null
    // V7 Mobile peut déjà avoir repris les téléchargements. Seul history71
    // indique que le format Unified est en place.
    const migrate=prior&&!db.history71
    const result=fn(db,now)
    if(!persist)return result
    digest(db.s,now)
    const count=previous?db.s.activity.indexOf(previous):-1
    const fresh=db.s.activity.slice(0,count<0?undefined:count)
    db.history71=true
    db.s.activity=db.s.activity.slice(0,120)
    collect(db,now)
    // Une variation de longueur des nonces ou des baux ne doit pas décaler tous
    // les fragments du catalogue à chaque pulsation. Le format reste du JSON.
    const {s, ...metadata}=db
    const body=JSON.stringify({s,...metadata})
    need(Buffer.byteLength(body)<=12*1024*1024,'Profil plein',507)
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
    const next=Math.max(Date.now()+80,Math.min(...db.out.map(x=>x.due),...db.s.reminders.map(x=>x.due),
      db.s.digestDue||Infinity,translationDue,db.labTrial?.due||Infinity,db.labSeries?.due||Infinity,
      this.env.LAB71==='isolated'&&db.labPublish?.due||Infinity,
      this.env.LAB71!=='isolated'&&db.scan735?.due||Infinity,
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
        if(this.env.LAB71!=='isolated'&&db.scan735?.due<=now){
          const scan=reserveScan(db,now,this.env,0,true)
          if(scan)return {scan}
        }
        if(typeof this.env.AI?.run!=='function')return null
        const job=takeTranslation(this.sql,db,now)
        return job?{translation:job}:null
      }
      // Un envoi ne doit jamais attendre le modèle. L'alarme suivante traite
      // le travail en file, même si le service de notification ne répond pas.
      const copy=structuredClone(db)
      entry.due=now+60000
      copy.out=[copy.out.find(x=>x.id===entry.id)]
      return copy
    })
    if(!batch)return
    if(batch.scan){
      // Une page lente de GitHub ne doit pas retarder une autre alarme Push.
      this.ctx.waitUntil(this.runBatch(batch.scan))
      return
    }
    if(batch.translation){
      // Laisser les autres alarmes livrer les notifications pendant l'inférence.
      this.ctx.waitUntil(runTranslation(this,batch.translation))
      return
    }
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
      if(next?.delivery&&['failed','expired'].includes(next.delivery.status)&&batch.s.activity[0]?.icon==='warning')db.s.activity=[batch.s.activity[0],...db.s.activity].slice(0,1000)
    })
  }
  async scan(scheduled=0){
    if(this.env.LAB71==='isolated')return
    const batch=this.update((db,now)=>{
      advance(db,now)
      return reserveScan(db,now,this.env,scheduled,false)
    })
    if(batch)await this.runBatch(batch)
  }
  async runBatch(batch){
    const result=await inspectBatch(batch,this.env)
    try{
      this.update((db,now)=>commitBatch(db,now,result,this.sql,this.env))
    }catch(error){
      if(error.status!==507)throw error
      // Ne pas bloquer toute la surveillance ni remplacer une publication
      // par une liste incomplète si le plafond de stockage est atteint.
      const refused={...result,rows:result.rows.map(({id,cache})=>({id,cache,status:'full',error:true}))}
      this.update((db,now)=>commitBatch(db,now,refused,this.sql,this.env))
    }
  }
  async checkAddition(data){
    // Contrôler association, authentification, nonce, format, doublons et capacité
    // avant tout appel GitHub. Refaire les contrôles si le réseau a pris du temps.
    const repo=this.update((db,now)=>{
      route(db,data,this.env,now)
      return previewAddition(db,db.s.repos[0],this.env,now)
    },false)
    const key=(repo.owner+'/'+repo.slug).toLowerCase()
    this.lookups??=new Map()
    if(!this.lookups.has(key)){
      need(this.lookups.size<4,'GitHub temporairement indisponible.',503)
      const pending=inspectAddition(repo,this.env).finally(()=>this.lookups.delete(key))
      this.lookups.set(key,pending)
    }
    const row=await this.lookups.get(key)
    if(row.error){
      if(row.cache.wait||row.cache.retryAfter)this.update((db,now)=>acceptAddition(db,null,row,this.sql,this.env,now))
      throw row.error
    }
    return row
  }
  async fetch(req){
    try{
      const data=await decode(req,this.env.PUBLIC_ORIGIN)
      const adding=data.body?.kind==='add'&&(data.path==='/api/action'||
        data.path==='/api/pc'&&data.body.op==='desktop-action')
      const checked=adding&&this.env.LAB71!=='isolated'?await this.checkAddition(data):null
      const result=this.update((db,now)=>{
        updateAccess(db,this.env,now)
        if(this.env.LAB71==='isolated'){
          need(!['adopt','restore','finish'].includes(data.body?.op)&&!['add','check'].includes(data.body?.kind),
            'Recette isolée · catalogue fictif uniquement',403)
        }
        const answer=route(db,data,this.env,now)
        if(checked)acceptAddition(db,db.s.repos[0],checked,this.sql,this.env,now)
        else if(this.env.LAB71!=='isolated'&&(data.body?.sources||data.body?.kind==='follow'||
          data.body?.kind==='change'))queuePending(db,now)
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
          const text='Fixed a crash when opening the Settings menu.\nWarning: Do not delete the backup.\nCopy config.json before installation.\nAdded new keyboard shortcuts.'
          if(!p.detail||readNotes(this.sql,p).original!==text){
            delete p.summaryRevision
            delete p.translated
            delete p.aiStatus
            delete p.aiAfter
            delete p.aiKey
            delete p.preview71
          }
          p.original=text
          storeNotes(this.sql,p)
          queueTranslation(db,p,now)
          return {queued:true}
        }
        if(data.path==='/api/notes'||data.body?.op==='desktop-notes'&&data.path==='/api/pc'){
          return openNotes(this.sql,db,now,!!this.env.AI,answer,data.body)
        }
        if(data.path==='/api/pc'&&data.body.op==='poll'&&answer.sources){
          // La traduction est autonome. Aucun transfert des notes vers Windows pour inférence.
          for(const row of answer.sources)row.pending=[]
        }
        return answer
      })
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
      return result.avatar?await photo(result.avatar,req):answer(result,req)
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
