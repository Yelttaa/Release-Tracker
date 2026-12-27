// Métadonnées de durée uniquement. L'identifiant de rotation n'est jamais envoyé à un appareil.
import {createHash} from 'node:crypto'
import {activity,alert} from './domain.mjs'

const day=86400000
export function expiryDate(raw){
  if(typeof raw!=='string')return 0
  const m=raw.trim().match(/^(\d{4}-\d\d-\d\d)(?:[T ](\d\d:\d\d:\d\d)(?:\.\d+)?(?:Z| UTC|\+00:00))?$/)
  if(!m)return 0
  const iso=m[1]+'T'+(m[2]||'00:00:00')+'Z'
  const value=Date.parse(iso)
  return value>0&&new Date(value).toISOString().slice(0,19)===iso.slice(0,19)?value:0
}

export function updateAccess(db,env,now,reported=0){
  const key=env.V7_PUBLIC_GITHUB_READ
  const rotation=key?createHash('sha256').update(key).digest('hex'):null
  const s=db.s
  if(db.access?.rotation!==rotation){
    const wasPublic=!db.access?.rotation
    db.access={rotation,expires:0,stage:null}
    s.notices=s.notices.filter(n=>!n.type?.startsWith('expiry-'))
    // Le quota anonyme de l’IP et le quota authentifié ne sont pas partagés.
    // Un délai explicite Retry-After reste applicable, même en cas de changement.
    if(wasPublic&&rotation)db.throttled=db.retryAfter||0
    db.etags={}
  }
  const access=db.access
  if(key&&reported>0&&Number.isSafeInteger(reported)){
    access.expires=reported
    access.confirmed=true
  }else if(key&&!access.confirmed){
    access.expires=expiryDate(env.V7_GITHUB_EXPIRES_AT)
  }
  s.githubConfigured=!!rotation
  s.expires=access.expires
  s.expiryConfirmed=!!access.confirmed
  if(!s.expires)return
  const left=Math.ceil((s.expires-now)/day)
  const stage=[0,1,7,30].find(n=>left<=n)
  if(stage===undefined||access.stage!==null&&stage>=access.stage)return
  access.stage=stage
  const text=stage===0?'L’accès GitHub V7 a expiré.':"Renouveler l’accès GitHub V7 avant le "+
    new Date(s.expires).toLocaleDateString('fr-FR',{timeZone:'Europe/Paris'})+' · J−'+stage
  activity(s,text,'warning',now)
  s.notices=s.notices.filter(n=>!n.type?.startsWith('expiry-')||!n.deferred)
  alert(s,null,text,now,'expiry-'+stage)
}

export function recordCheck(db,at,result,online){
  db.checks??=[]
  if(db.checks.some(c=>c.at===at))return
  db.checks=[{at,result,online:!!online},...db.checks].slice(0,48)
  const w=db.trial
  if(w&&!w.closed&&at>=w.start&&at<w.end&&!w.checks.some(c=>c.at===at)){
    w.checks.push({...db.checks[0],sources:db.s.repos.filter(r=>r.active).length})
  }
  db.s.lastCron=at
}
