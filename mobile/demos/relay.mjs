import {DatabaseSync} from 'node:sqlite'
import {randomBytes,createHash} from 'node:crypto'
import {initial} from './fixtures.mjs'
import {desktop} from '../desktop.mjs'
import {installAction,installationReport,mobileRequests,reconcile,retention} from '../install72.mjs'
import {allowedName} from '../public/assets.js'
import sample from './sample.json' with {type:'json'}
import {act,activity,alert,find,id,tick,need,Problem} from '../domain.mjs'

const hash=s=>createHash('sha256').update(s).digest('hex')
const token=()=>randomBytes(32).toString('base64url')
const week=604800000
const validKey=/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/

function ingest(s,record,now){
  const r=s.repos.find(repo=>repo.id===record.source&&repo.active)
  need(r,'Dépôt de démonstration non suivi')
  if(find(s,record.id,false)||r.releases.some(v=>v.tag===record.tag))return false
  need(/^[a-zA-Z0-9_-]{1,60}$/.test(record.id)&&/^v?[0-9]+(?:[.][0-9]+){1,3}$/.test(record.tag))
  need(Array.isArray(record.notes)&&record.notes.every(g=>Array.isArray(g)&&g.every(line=>typeof line==='string'&&line.length<=1200)))
  need(!record.file||(allowedName(record.file)&&record.size>0&&record.size<=1024))
  const {id,tag,notes,file,size,beta,original}=record
  r.releases.unshift({id,tag,notes,file,size,beta,original,at:now,read:false})
  r.tag=tag
  activity(s,r.name+' '+tag+' disponible','box',now)
  alert(s,id,'Nouvelle publication · '+r.name+' '+tag,now)
  return true
}

// Notes fictives déjà rédigées en français. Aucune inférence ni aucun quota
// Cloudflare ne sont utilisés par le serveur de développement.
const demoTexts=new Map(initial(0).repos.flatMap(r=>r.releases.map(p=>[p.id,p.original])))
const demoSummaries={
  p0:[['Nouveautés','Raccourcis partagés, recherche étendue aux archives et chargement des aperçus à la demande.'],
    ['Corrections','Le menu reste ouvert lors du choix d’un profil.'],
    ['Installation','Fermez la version précédente avant de remplacer les fichiers.']],
  p1:[['Nouveautés','Comparaison de deux palettes et conservation des couleurs au redémarrage.']]
}
function demoOptions(value){
  need(value&&typeof value==='object'&&Object.keys(value).length===8)
  need(['auto','full','summary','original'].includes(value.mode)&&['short','balanced','long'].includes(value.detail))
  need(Number.isSafeInteger(value.simpleAt)&&value.simpleAt>=200&&value.simpleAt<=10000)
  need(Number.isSafeInteger(value.summaryAt)&&value.summaryAt>=500&&value.summaryAt<=50000&&value.summaryAt>value.simpleAt)
  for(const key of ['preferNew','preferStars','backfill','keepOriginal'])need(typeof value[key]==='boolean')
  return value
}
function demoTranslation(s,{kind,target,value}){
  if(kind==='translationSettings'){
    const r=target==='global'?s:s.repos.find(row=>row.id===target)
    need(r,'Dépôt introuvable',404)
    if(value===null&&r!==s)delete r.translationPrefs
    else r.translationPrefs=demoOptions(value)
    if(r!==s)delete r.translate
    return {message:'Préférences synchronisées en démonstration'}
  }
  const {p}=find(s,target)||{}
  need(p?.fullNotes&&['retry','full','summary'].includes(value),'Aucune traduction de démonstration pour cette version.',409)
  p.aiKind=value==='summary'?'summary':'full'
  if(p.aiKind==='summary')p.summaryNotes=demoSummaries[p.id]
  p.notes=p.aiKind==='summary'?p.summaryNotes:p.fullNotes
  p.aiState='ready'
  p.aiRevision++
  return {message:'Notes de démonstration disponibles'}
}
export function relay(path=':memory:',clock=Date.now,notify=null){
  const db=new DatabaseSync(path)
  db.exec(`PRAGMA journal_mode=WAL;
    PRAGMA busy_timeout=1000;
    CREATE TABLE IF NOT EXISTS snapshot(id INTEGER PRIMARY KEY, body TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS devices(id TEXT PRIMARY KEY, session TEXT UNIQUE, expires INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS used(nonce TEXT PRIMARY KEY, expiry INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS pairing(pin TEXT PRIMARY KEY, expiry INTEGER NOT NULL, issuer TEXT);
  `)
  const run=(q,...args)=>db.prepare(q).run(...args)
  const get=(q,...args)=>db.prepare(q).get(...args)
  const all=(q,...args)=>db.prepare(q).all(...args)
  run('INSERT OR IGNORE INTO snapshot VALUES (1,?)',JSON.stringify(initial(clock())))
  let wakeup=0
  function change(fn){
    db.exec('BEGIN IMMEDIATE')
    try{
      const prev=get('SELECT body FROM snapshot WHERE id=1').body
      const s=JSON.parse(prev)
      const now=clock()
      for(const row of s.repos)for(const p of row.releases){
        if(!Object.hasOwn(demoSummaries,p.id)||p.original!==demoTexts.get(p.id)||!p.notes?.length||p.detail)continue
        Object.assign(p,{detail:hash(p.original),aiState:'ready',aiKind:'full',aiRevision:1,fullNotes:p.notes})
      }
      s.translationStats??={calls:0}
      const seen=new Set(s.notices.filter(n=>!n.deferred).map(n=>n.id))
      tick(s,now)
      // Le catalogue de démonstration inclut un transfert déjà terminé.
      for(const j of s.jobs){
        if(!j.verified||!j.extracted||j.state!=='done')continue
        const r=s.repos.find(r=>r.releases.some(p=>p.id===j.release))
        if(!r||j.at<=(r.downloadedAt||0))continue
        Object.assign(r,{downloadedAt:j.at,downloadedRelease:j.release,
          downloaded:r.releases.find(p=>p.id===j.release).tag,extracted:true})
      }
      if(s.retention72?.length){
        reconcile(s,now,all('SELECT id FROM devices WHERE expires>?',now))
        if(s.pc){
          for(const c of s.retention72){
            const j=s.jobs.find(job=>job.id===c.target)
            j.cleanupAt=c.value==='keep'?0:Math.max(now,j.cleanupAt)+86400000
          }
          s.retention72=[]
        }
      }
      if(s.installRequests?.length){
        reconcile(s,now,all('SELECT id FROM devices WHERE expires>?',now))
        if(s.pc)for(const c of s.installRequests){
          const r=s.repos.find(r=>r.id===c.target)
          const elapsed=now-c.at
          const install=c.kind==='install'
          if(elapsed<1200)continue
          const value=install?elapsed<6500?{state:'installing',tag:c.tag,progress:Math.min(99,Math.floor(elapsed/65))}:
            {state:'verified',tag:c.tag,progress:100,backups:(r.installState?.backups||0)+1,reason:'verified'}:
            c.kind==='verify'?r.local?{state:'verified',tag:r.local,reason:'files'}:{state:'none',reason:'missing'}:
            {state:r.downloaded?'ready':'update',tag:r.downloaded||r.tag,method:r.installState?.method||'auto',confidence:'medium',reason:'guide'}
          installationReport({s},{target:r.id,value,request:c.id},now)
        }
      }
      const value=fn(s,now)
      if(notify){
        for(const n of s.notices){
          if(n.deferred||seen.has(n.id))continue
          const unread=s.repos.filter(r=>r.active).reduce((sum,r)=>sum+r.releases.filter(p=>!p.read&&!p.dismissed).length,0)
          // Synchronous local encryption test only. External I/O never runs in this transaction.
          const report=notify({release:n.release,unread})
          n.prepared=report?.encrypted===true
        }
      }
      const next=JSON.stringify(s)
      if(prev!==next)run('UPDATE snapshot SET body=? WHERE id=1',next)
      const moving=s.pc&&(s.installRequests?.length||s.jobs.some(j=>['running','checking','extracting','queued'].includes(j.state)))
      const earliest=Math.min(s.next,...s.commands.map(c=>c.expires),...s.reminders.map(r=>r.due))
      const checkQuiet=s.notices.some(n=>n.deferred)?now+30000:Infinity
      db.exec('COMMIT')
      wakeup=Math.min(earliest,checkQuiet,moving?now+750:Infinity)
      return value
    }catch(e){db.exec('ROLLBACK');throw e}
  }
  function issue(issuer,now){
    const pin=randomBytes(16).toString('base64url')
    run('DELETE FROM pairing')
    run('INSERT INTO pairing VALUES (?,?,?)',hash(pin),now+120000,issuer)
    return pin
  }
  function login(s,now){
    need(get('SELECT count(*) n FROM devices WHERE expires>?',now).n<8,'Trop d’appareils associés')
    const session=token()
    run('INSERT INTO devices VALUES(?,?,?)',id(),hash(session),now+4*week)
    return {session}
  }
  function request(route,session,input){
    return change((s,now)=>{
      const dev=get('SELECT id FROM devices WHERE session=? AND expires>?',hash(session),now)
      // Enrollment is restricted to this loopback demo. No implicit renewal after revocation.
      if(route==='/api/start'){
        if(dev)return {}
        need(!get('SELECT 1 FROM devices'),'Association nécessaire',401)
        return login(s,now)
      }
      if(route==='/api/join'){
        need(!dev&&typeof input.pin==='string'&&/^[\w-]{22}$/.test(input.pin),'Code invalide',403)
        const ok=run('DELETE FROM pairing WHERE pin=? AND expiry>?',hash(input.pin),now)
        need(ok.changes===1,'Code expiré ou déjà utilisé',403)
        return login(s,now)
      }
      need(dev,'Association nécessaire',401)
      if(route==='/api/notes'){
        const {p}=find(s,input.target)||{}
        need(p&&!p.withdrawn,'Publication introuvable',404)
        const {id,detail,original,notes,fullNotes,summaryNotes,aiState,aiKind,aiRevision}=p
        return {id,detail,original,notes,fullNotes,summaryNotes,aiState,aiKind,aiRevision}
      }
      if(route==='/api/desktop'){
        const snapshot=desktop(s)
        // Sept journées simulées, avec les publications réellement présentes dans la démo.
        for(const r of snapshot.repos){
          r.days={}
          for(let offset=0;offset<7;offset++){
            const day=new Date(now-offset*86400000).toISOString().slice(0,10)
            r.days[day]=[1,0,r.releases.filter(p=>new Date(p.at).toISOString().startsWith(day)).length]
          }
        }
        return snapshot
      }
      if(route==='/api/state'){
        const devices=all('SELECT id FROM devices WHERE expires>?',now).map(d=>({id:d.id,self:d.id===dev.id}))
        return {...s,retention72:s.retention72?.map(({target,value})=>({target,value})),installRequests:mobileRequests(s),devices,notices:s.notices.filter(n=>!n.deferred),demo:true}
      }
      need(route==='/api/action','Route inconnue',404)
      need(Object.keys(input).every(k=>['kind','target','value','nonce','stamp'].includes(k)))
      const {kind,target,nonce,stamp}=input
      need(typeof kind==='string' && (!target || typeof target==='string'))
      need(typeof nonce==='string'&&validKey.test(nonce)&&Number.isSafeInteger(stamp)&&Math.abs(now-stamp)<=90000,'Requête expirée',409)
      run('DELETE FROM used WHERE expiry<?',now)
      need(run('INSERT OR IGNORE INTO used VALUES(?,?)',nonce,now+180000).changes,'Requête déjà traitée',409)
      if(kind==='pair')return {pin:issue(dev.id,now)}
      if(['translationSettings','translationRequest'].includes(kind))return demoTranslation(s,input)
      if(kind==='retention')return {message:retention(s,target,input.value,dev.id,now)}
      if(['install-pref','install-request','asset-policy'].includes(kind))return {message:installAction(s,input,dev.id,now)}
      if(kind==='install-state'){
        // L’adaptateur Qt de démonstration emploie la session locale. Le vrai
        // Worker refuse cette action mobile et exige l’identité distincte du PC.
        need(!s.live)
        return installationReport({s},input,now)
      }
      if(kind==='logout'||kind==='revoke'){
        const key=kind==='logout'?dev.id:target
        need(typeof key==='string'&&run('UPDATE devices SET session=NULL, expires=0 WHERE id=? AND expires>?',key,now).changes)
        run('DELETE FROM pairing WHERE issuer=?',key)
        s.commands=s.commands.filter(v=>v.device!==key)
        return {exit:key===dev.id,message:'Accès révoqué'}
      }
      if(kind==='publish'){
        need(!s.live)
        need(ingest(s,sample,now),'Publication déjà reçue',409)
        return {message:'Publication fictive synchronisée'}
      }
      return {message:act(s,input,dev.id,now)}
    })
  }
  return {request,advance:()=>{if(clock()>=wakeup)change(()=>{})},pairLocal:()=>change((s,now)=>issue(null,now)),close:()=>db.close()}
}

async function body(req){
  let bytes=0,parts=[]
  for await (const part of req){
    bytes+=part.length
    need(bytes<=4096,'Taille de la requête refusée',413)
    parts.push(part)
  }
  let data
  try{data=JSON.parse(Buffer.concat(parts).toString('utf8'))}catch{throw new Problem('Format invalide')}
  need(data&&typeof data==='object'&&!Array.isArray(data))
  return data
}
export async function api(service,req,res,path,origin,reply){
  try{
    need(req.headers['x-rt-client']==='mobile','Origine non reconnue',403)
    const cookie=req.headers.cookie?.match(/(?:^|; *)rt7=([\w-]{43})(?:;|$)/)?.[1]||''
    const read=path==='/api/state'||path==='/api/desktop'
    need(read?req.method==='GET':req.method==='POST','Méthode refusée',405)
    if(!read)need(req.headers.origin===origin&&req.headers['content-type']==='application/json','Origine ou format refusé',403)
    const data=service.request(path,cookie,read?{}:await body(req))
    if(read){
      const etag='"'+hash(JSON.stringify(data))+'"'
      res.setHeader('ETag',etag)
      if(req.headers['if-none-match']===etag){
        res.writeHead(304)
        res.end()
        return
      }
    }
    const {session,...result}=data
    if(session||data.exit)res.setHeader('Set-Cookie','rt7='+(session||'')+'; Path=/api; SameSite=Strict; HttpOnly; Max-Age='+(data.exit?0:2419200))
    reply(200,result)
  }catch(e){
    reply(e instanceof Problem?e.status:500,{error:e instanceof Problem?e.message:'Service local indisponible'})
  }
}
