import {allowedName,filesFor,isArchive,matchAsset,format} from './public/assets.js'
import {repoTypes,typeOf} from './public/downloads73.js'
import {preview,MAX_ACTIVE,MAX_TOTAL,limitMessage,historyLimit,invalidAddress,duplicateMessage} from './public/versions.js'
// États partagés entre le relais et la démonstration. Les cibles sont des identifiants, jamais des chemins.
import {randomUUID} from 'node:crypto'
export const id=()=>randomUUID()
const day=86400000
export class Problem extends Error {
  constructor(msg,status=400){super(msg);this.status=status}
}
export function need(ok,msg='Action invalide',status=400){if(!ok)throw new Problem(msg,status)}
export function activity(s,text,icon,at){
  s.activity.unshift({text,icon,at})
  s.activity.length=Math.min(1000,s.activity.length)
}
export const hours=v=>Array.isArray(v)&&v.length===2&&v.every(h=>Number.isSafeInteger(h)&&h>=0&&h<=23)
function postponed(s,r,now){
  if(quiet(s.prefs,now))return true
  const v=r?.silentHours
  return hours(v)&&v[0]!==v[1]&&quiet({quiet:true,start:String(v[0]).padStart(2,'0')+':00',end:String(v[1]).padStart(2,'0')+':00'},now)
}
export function quiet(p,now){
  if(!p.quiet)return false
  const t=new Date(now).toLocaleTimeString('fr-FR',{timeZone:'Europe/Paris',hour:'2-digit',minute:'2-digit'})
  return p.quiet && (p.start<p.end ? t>=p.start&&t<p.end : t>=p.start||t<p.end)
}
export function find(s,key,active=true){
  const r=s.repos.find(repo=>(!active||repo.active)&&repo.releases.some(v=>v.id===key))
  return r && {r,p:r.releases.find(v=>v.id===key)}
}
export function alert(s,release,text,now,type="release",recipient,info={}){
  if(!s.prefs.alerts)return
  const source=find(s,release,false)?.r||s.repos.find(r=>r.id===info.source)
  if(['release','withdrawn'].includes(type)&&source?.mute||['transfer','zip'].includes(type)&&(source?.transferAlert??s.prefs.confirmTransfer)===false)return
  const deferred=postponed(s,source,now)
  const high=!!(source?.star&&s.prefs.priority!==false&&['release','withdrawn','reminder','test'].includes(type))
  s.notices.unshift({id:id(),release,text,at:now,deferred,type,recipient,high,...info})
  s.notices=s.notices.slice(0,256)
}
function check(s,now){
  s.last=now
  activity(s,'Vérification terminée','check',now)
}
const actions=['open','download','pause','resume','cancel','folder','retry']
const finished=j=>['done','cancelled','error'].includes(j.state)
export function can(s,kind,target,repeat=false,asset) {
  if(['open','download'].includes(kind)){
    const item=find(s,target)
    if(!item||item.p.labOnly||item.p.withdrawn||typeOf(item.r)==='watch'||kind==='open'&&item.r.downloadOnly||item.r.approved===false||item.r.ignore===item.p.tag)return false
    if(kind==='open')return true
    const a=filesFor(item.p).find(x=>x.asset===(asset??item.p.asset))
    return !!a&&allowedName(a.file)&&a.size>0&&a.size<=1024&&
      !s.jobs.some(j=>j.release===target&&matchAsset(j,a)&&j.state!=='cancelled'&&!(repeat&&j.state==='done'))
  }
  const j=s.jobs.find(job=>job.id===target)
  if(kind==='folder')return j?.state==='done'&&!j.recycled&&(!!j.extracted||(!!j.zipOnly||!!j.fileOnly)&&!!j.verified)
  if(kind==='retry'||kind==='resume'){
    const source=j&&find(s,j.release)
    if(!source||source.r.approved===false||source.r.ignore===source.p.tag||source.p.withdrawn||typeOf(source.r)==='watch')return false
    return kind==='retry'?j.state==='error'&&!j.undispatched:j.state==='paused'
  }
  if(!j||finished(j))return false
  if(kind==='pause')return ['queued','running'].includes(j.state)
  return kind==='cancel' && j.state!=='extracting'
}
// Les demandes durables n'ont pas d'échéance. Lors de la première lecture,
// convertir uniquement celles qui étaient toujours valides sous l'ancien format.
export function migratePending(s,now){
  if(!s.commands.some(c=>c.kind==='download'&&c.expires!=null))return
  s.commands=s.commands.filter(c=>{
    if(c.kind!=='download'||c.expires==null)return true
    if(!Number.isSafeInteger(c.expires)||c.expires<=now||s.jobs.some(j=>j.id===c.id))return false
    const p=find(s,c.target,false)?.p
    const a=c.dispatchedFile||filesFor(p).find(f=>c.asset!=null?f.asset===c.asset:f.file===c.file)
    c.requestedAt=c.expires-(c.auto72?7*day:6*3600000)
    c.tag??=c.autoTag??p?.tag
    if(a){
      c.asset??=a.asset
      c.file??=a.file
      c.total=Math.round(a.size*1048576)
    }
    delete c.expires
    return true
  })
}
export function requestedFile(p,c){
  if(!p||p.withdrawn||p.tag!==c.tag)return
  return filesFor(p).find(a=>a.asset===c.asset&&a.file===c.file&&Math.round(a.size*1048576)===c.total)
}
export const unavailableMessage='Fichier ou version indisponible sur GitHub. Choisis une autre version.'
export function unavailable(s,c,now){
  if(s.jobs.some(j=>j.id===c.id))return
  s.jobs.unshift({id:c.id,release:c.target,file:c.file,asset:c.asset,tag:c.tag,requestedAt:c.requestedAt,
    at:now,state:'error',issue:'unavailable',error:unavailableMessage,undispatched:true,
    total:c.total||0,bytes:0,speed:0,percent:0,seq:0})
  activity(s,unavailableMessage,'warning',now)
}
// Un client récent ne commence qu'après l'accusé du relais. Une réponse
// perdue ne doit pas rendre sa demande impossible à annuler hors ligne.
export const locked=c=>!!c.sent&&!(c.kind==='download'&&c.requiresAck)
export const pendingView=c=>({id:c.id,kind:c.kind,target:c.target,file:c.file,asset:c.asset,
  tag:c.tag,requestedAt:c.requestedAt,sent:locked(c),...(c.kind==='download'?{}:{expires:c.expires})})

// Remplace le PC Windows uniquement pour l’essai. Aucun appel au système.
function nextOrder(s){
  s.order=(s.order||0)+1
  return s.order
}
function consume(s,now){
  for(const cmd of s.commands){
    if(cmd.kind!=='download'&&cmd.expires<=now){activity(s,'Commande expirée','clock',now);continue}
    if(!s.pc)continue
    const {kind,target}=cmd
    if(kind==='download'&&!requestedFile(find(s,target)?.p,cmd)){unavailable(s,cmd,now);continue}
    if(!can(s,kind,target,cmd.repeat,cmd.asset)){activity(s,'Commande devenue sans objet','mute',now);continue}
    if(kind==='open')activity(s,'Ouverture simulée sur le PC','pc',now)
    else if(kind==='folder')activity(s,'Ouverture simulée du dossier','pc',now)
    else if(kind==='download'){
      const {r,p}=find(s,target)
      const a=filesFor(p).find(x=>x.asset===(cmd.asset??p.asset))
      const fileOnly=!isArchive(a.file)
      s.jobs.unshift({id:cmd.id,release:target,tag:cmd.tag,requestedAt:cmd.requestedAt,order73:cmd.order73,batchSize73:cmd.batchSize73,asset:a.asset,file:a.file,total:Math.round(a.size*1048576),fileOnly,
        zipOnly:!fileOnly&&!!(r.zipOnly??s.prefs.zipOnly),state:'queued',percent:0,at:now,order:nextOrder(s)})
      activity(s,'Fichier ajouté à la file','download',now)
    }else{
      const j=s.jobs.find(v=>v.id===target)
      if(kind==='retry'){j.percent=0;delete j.error}
      if(['resume','retry'].includes(kind))j.order=nextOrder(s)
      j.state={pause:'paused',resume:'queued',retry:'queued',cancel:'cancelled'}[kind]
      j.at=now
    }
  }
  s.commands=s.commands.filter(v=>!s.pc&&(v.kind==='download'||v.expires>now))
}
function progress(s,now) {
  if(!s.pc)return
  let j=s.jobs.find(v=>['running','checking','extracting'].includes(v.state))
  if(!j){
    j=s.jobs.filter(v=>v.state==='queued').sort((a,b)=>(a.order||0)-(b.order||0))[0]
    if(!j)return
    j.state='running'
    j.at=now
  }
  const {p,r}=find(s,j.release,false)
  const elapsed=Math.max(0,now-j.at)
  if(j.state==='running'&&elapsed>=250){
    j.percent=Math.min(100,j.percent+elapsed/1000*3.2/(j.total/1048576||p.size)*100)
    j.at=now
    if(j.percent===100)j.state='checking'
  }else if(j.state==='checking'&&elapsed>=1600){
    j.verified=true
    j.at=now
    if(j.zipOnly||j.fileOnly){
      Object.assign(j,{state:'done',extracted:false,removed:false,count:0})
      recordDownload(r,p,j,now)
      const label=format(j.file||p.file)+' vérifié'
      activity(s,r.name+' '+p.tag+' · '+label,'check',now)
      alert(s,p.id,label,now,'zip',undefined,{format:format(j.file||p.file),bytes:j.total})
    }else j.state='extracting'
  }else if(j.state==='extracting'&&elapsed<3000){
    j.extraction=elapsed/30
  }else if(j.state==='extracting'&&elapsed>=3000){
    Object.assign(j,{state:'done',extracted:true,removed:true,verified:true,extraction:100})
    j.at=now
    recordDownload(r,p,j,now)
    activity(s,r.name+' '+p.tag+' extrait sur le PC','check',now)
    alert(s,p.id,'Extraction simulée terminée',now,'transfer',undefined,{bytes:j.total,format:format(j.file||p.file)})
  }
}
// Date locale unique, y compris au retour à l'heure d'hiver. Un changement de jour
// n'envoie pas le récapitulatif d'une journée manquée.
const paris=new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/Paris',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'})
export function digest(s,now){
  if(!s.prefs.digest||!s.prefs.alerts){delete s.digestDue;return}
  if(s.digestDue>now)return
  const [day,hm]=paris.format(now).replace(',','').split(' ')
  const at=s.prefs.digestAt||'19:00'
  const minutes=t=>Number(t.slice(0,2))*60+Number(t.slice(3))
  const delta=minutes(at)-minutes(hm)
  if(delta<=0&&s.digestDay!==day){
    s.digestDay=day
    const active=s.repos.filter(r=>r.active&&!r.mute&&(!s.prefs.digestStars||r.star))
    const recent=active.flatMap(r=>r.releases.filter(p=>!p.withdrawn&&!p.dismissed&&p.tag!==r.ignore&&
      (r.followBeta!==false||!preview(p))&&p.detected>now-dayMs))
    if(recent.length||s.prefs.digestEmpty){
      const summary=recent.length+' publication(s) en 24 h · '+recent.filter(p=>!p.read).length+' non lue(s)'
      alert(s,null,summary,now,'digest')
      s.notices[0].summary=summary
      activity(s,'Récapitulatif · '+summary,'bell',now)
    }
  }
  // Limite à 30 minutes pour recalculer le décalage après un changement d'heure.
  s.digestDue=Math.floor(now/60000)*60000+Math.min(30,delta>0?delta:30)*60000
}
const dayMs=86400000
export function tick(s,now){
  migratePending(s,now)
  digest(s,now)
  if(!s.live&&now>=s.next){
    check(s,now)
    s.next+=1800000*(1+Math.floor((now-s.next)/1800000))
  }
  for(const reminder of s.reminders){
    if(reminder.due>now)continue
    const item=find(s,reminder.release)
    if(!item||item.r.ignore===item.p.tag)continue
    item.p.read=false
    activity(s,'Rappel · '+item.r.name,'bell',now)
    alert(s,item.p.id,'Rappel de publication',now,'reminder')
  }
  s.reminders=s.reminders.filter(v=>v.due>now)
  if(!quiet(s.prefs,now))for(const item of s.notices)if(item.deferred&&!postponed(s,find(s,item.release,false)?.r,now)){item.deferred=false;item.at=now}
  if(s.live){
    const waiting=s.commands.filter(c=>c.kind==='download'||c.expires>now)
    if(waiting.length<s.commands.length)activity(s,'Commande expirée sans confirmation du PC','clock',now)
    s.commands=waiting
    return
  }
  consume(s,now)
  progress(s,now)
}
function enqueueDownloads(s,target,value,device,now,repeat){
  const found=find(s,target)
  need(found,'Publication indisponible',409)
  const p=found.p, choices=filesFor(p)
  const ids=value==null?[p.asset]:Array.isArray(value)?value:[value]
  need(ids.length>0&&ids.length<=50&&new Set(ids).size===ids.length&&s.commands.length+ids.length<=50,
    'Sélection vide, dupliquée ou file pleine',409)
  // Valider tout le lot avant la première mutation. Figer les identifiants même pour un fichier unique.
  const commands=ids.map(asset=>{
    need(Number.isSafeInteger(asset)||(!s.live&&asset==null&&value==null),'Fichier indisponible',409)
    const a=choices.find(x=>x.asset===asset)
    need(a&&can(s,'download',target,repeat,asset)&&
      !s.commands.some(c=>c.kind==='download'&&c.target===target&&matchAsset(c,a)),
      'Fichier indisponible, déjà demandé ou en attente',409)
    if(repeat)need(s.jobs.some(j=>j.release===target&&matchAsset(j,a)&&j.state==='done'),'Copie indisponible',409)
    return {id:id(),device,kind:'download',target,tag:p.tag,asset,file:a.file,total:Math.round(a.size*1048576),repeat,requestedAt:now}
  })
  const order73=sequence(found.r)
  for(const c of commands)Object.assign(c,{order73,batchSize73:commands.length})
  s.commands.push(...commands)
  if(!s.live){consume(s,now);progress(s,now)}
  else if(!s.pc&&device!=='pc')alert(s,target,'Commande en attente du PC',now,'pending',device,{command:commands[0].id})
  return repeat?'Nouvelle copie demandée':s.pc?'Téléchargement demandé':'Commande en attente du PC'
}
// Une séquence par demande, commune à tous ses fichiers. Le dernier choix
// manuel doit survivre aux résultats tardifs, même dans la même milliseconde.
export function sequence(r){
  return r.transferOrder73=(r.transferOrder73||0)+1
}
export function recordDownload(r,p,j,at,live=true){
  const rank=j.order73||0
  if(rank<(r.lastTransfer73||0))return
  // Les comptes rendus d'un lot peuvent arriver dans le désordre. Conserver
  // la date la plus récente mais compter chaque fichier vérifié une seule fois.
  const same=live&&rank&&rank===r.lastTransfer73&&r.downloadedRelease===j.release
  if(at<(r.downloadedAt||0)&&!same)return
  if(at===r.downloadedAt&&(!live||r.downloadedRelease!==j.release&&rank<=(r.lastTransfer73||0)))return
  const tag=j.tag||p.tag
  if(!same||at>=r.downloadedAt)Object.assign(r,{downloaded:tag,downloadedAt:at,downloadedRelease:j.release,extracted:!!j.extracted,
    downloadedJob:j.id,downloadRecycled:!!j.recycled,dateSource:j.completedAt?'journal':'relay'})
  if(!live||!rank)return
  if(!same)delete r.completedAssets73
  r.lastTransfer73=rank
  if(!j.recycled&&!j.zipOnly&&(j.fileOnly||j.extracted)&&rank>(r.versionOrder73||0)){
    // Un lot peut dépasser la fenêtre des 40 tâches récentes. Ne garder que
    // les identifiants du lot courant, jusqu'à la dernière réussite.
    if(j.batchSize73>1){
      const assets=r.completedAssets73??=[]
      if(!assets.includes(j.asset))assets.push(j.asset)
      if(assets.length!==j.batchSize73)return
      delete r.completedAssets73
    }
    r.local=tag
    r.localOrigin='download'
    r.versionOrder73=rank
  }
}
export function cancelAutomatic(s,r){
  s.commands=s.commands.filter(c=>locked(c)||c.auto72!==r.id)
}
export function checkCapacity(s,adding=true){
  need(s.repos.filter(r=>r.active).length<MAX_ACTIVE,limitMessage,422)
  if(adding)need(s.repos.length<MAX_TOTAL,historyLimit,422)
}
export function act(s,{kind,target,value},device,now){
  if(kind==='change'){
    const {field,before,next}=value||{}
    const allowed=['star','active','category','repoType','followBeta','zipOnly','silentHours','local','read','ignore','mute','transferAlert','translate']
    const preference=['pushMode','alerts','quiet','sync','keepZip','zipOnly','confirmTransfer','notifyFailure','priority','digest','digestStars','digestEmpty','digestAt','color','start','end'].includes(field)&&target==='global'
    need(allowed.includes(field)||preference)
    const r=preference?s.prefs:field==='read'?find(s,target,false)?.p:s.repos.find(r=>r.id===target)
    need(r,'Élément introuvable',404)
    const equal=v=>field==='silentHours'?JSON.stringify(r[field]??null)===JSON.stringify(v):(r[field]??null)===v
    if(field==='repoType'){
      need(typeof next==='string'&&Object.hasOwn(repoTypes,next))
      if(typeOf(r)===next&&r.repoTypeManual)return
      need((r.repoType??null)===before||!r.repoType&&before==='unknown','Type déjà modifié, synchronise la fiche.',409)
      if(typeOf(r)!==next){
        cancelAutomatic(s,r)
        if(next==='watch')s.commands=s.commands.filter(c=>locked(c)||!['download','open'].includes(c.kind)||
          !r.releases.some(p=>p.id===c.target))
      }
      // La protection survit à un reclassement effectué hors ligne sur le PC.
      if(typeOf(r)==='extension'||next==='extension')r.browserExtension72=true
      r.repoType=next
      r.repoTypeManual=true
      delete r.repoTypeConflict
      return 'Type synchronisé'
    }
    if(equal(next))return
    need(equal(before),'Conflit de synchronisation. Choisis la version à conserver.',409)
    if(preference)return act(s,{kind:'pref',target:field,value:next},device,now)
    if(field==='active')return act(s,{kind:'follow',target,value:next},device,now)
    if(field==='silentHours')need(next===null||hours(next))
    else if(field==='local'){
      need(next===null||typeof next==='string'&&next===next.trim()&&
        (/^[\p{L}\d][\p{L}\p{M}\d ._+-]{0,89}$/u.test(next)||r.releases.some(p=>p.tag===next))&&
        !/github_pat_|gh[pousr]_/i.test(next),'Version incorrecte.')
      r.localOrigin='manual'
      r.versionOrder73=r.transferOrder73||0
      delete r.completedAssets73
    }else if(field==='category')need(typeof next==='string'&&/^[\p{L}\p{M}\d _+.-]{0,40}$/u.test(next))
    else if(field==='ignore'){
      need(next===null||r.releases.some(p=>p.tag===next))
      const p=r.releases.find(p=>p.tag===(next||r.ignore))
      if(p)return act(s,{kind:'ignore',target:p.id},device,now)
    }else need(typeof next==='boolean'||(field==='zipOnly'&&next===null))
    r[field]=next
    return
  }
  if(kind==='again'||kind==='download')return enqueueDownloads(s,target,value,device,now,kind==='again')
  if(actions.includes(kind)){
    need(can(s,kind,target),'Action indisponible',409)
    need(!s.commands.some(c=>c.kind===kind&&c.target===target),'Commande déjà en attente',409)
    need(s.commands.length<50,'File de commandes pleine',409)
    s.commands.push({id:id(),device,kind,target,requestedAt:now,expires:now+21600000})
    if(s.live&&!s.pc&&device!=='pc'&&kind==='open')
      alert(s,target,'Commande en attente du PC',now,'pending',device,{command:s.commands.at(-1).id})
    if(s.live)return s.pc?'Commande transmise au relais':'Commande en attente du PC'
    consume(s,now)
    progress(s,now)
    return s.pc?(kind==='open'?'Ouverture simulée sur le PC':'File mise à jour'):'Commande en attente du PC'
  }
  if(kind==='withdrawAll'){
    // Utiliser les identifiants affichés avant confirmation. Une autre demande
    // arrivée entre-temps doit rester en file.
    need(target==='downloads'&&Array.isArray(value)&&value.length>0&&value.length<=50&&
      value.every(k=>typeof k==='string'&&k.length===36)&&new Set(value).size===value.length)
    const ids=new Set(value)
    const remaining=s.commands.filter(c=>c.kind!=='download'||locked(c)||!ids.has(c.id))
    const removed=s.commands.length-remaining.length
    need(removed,'Demandes déjà traitées',409)
    s.commands=remaining
    const message=removed===1?'Une demande annulée':removed+' demandes annulées'
    activity(s,message,'cross',now)
    return message
  }
  if(kind==='withdraw'){
    const index=s.commands.findIndex(c=>c.id===target)
    need(index>=0,'Commande déjà traitée',409)
    need(!locked(s.commands[index]),'Commande déjà transmise au PC',409)
    s.commands.splice(index,1)
    activity(s,'Commande retirée de la file','cross',now)
    return 'Commande annulée'
  }
  if(kind==='check'){
    need(now-s.checked>=10000,'Contrôle déjà effectué',429)
    need(!s.live)
    check(s,now);s.checked=now
    return 'Vérification simulée terminée'
  }
  if(kind==='pc'){
    need(!s.live)
    need(typeof value==='boolean')
    if(s.pc!==value) {
      s.pc=value;s.seen=now
      activity(s,value?'PC reconnecté':'PC hors ligne','pc',now)
      for(const j of s.jobs)if(!finished(j))j.at=now
      tick(s,now)
    }
    return value?'PC simulé en ligne':'PC simulé hors ligne'
  }
  if(kind==='add'){
    const match=typeof value==='string' && /^https:\/\/github\.com\/([a-z0-9][a-z0-9-]{0,38})\/([a-z0-9_][a-z0-9_.-]{0,99})\/?$/i.exec(value)
    need(match,invalidAddress,422)
    const [,owner,slug]=match
    const existing=s.repos.find(r=>r.owner.toLowerCase()===owner.toLowerCase()&&r.slug.toLowerCase()===slug.toLowerCase())
    need(!existing,existing?.active?duplicateMessage:'Ce dépôt est hors suivi. Rétablis-le depuis la liste des dépôts.',409)
    checkCapacity(s)
    s.repos.unshift({id:id(),name:slug,slug,owner,local:null,tag:null,art:'mountain',active:true,star:false,releases:[],fetchStatus:s.live?'pending':'empty',repoType:'unknown',repoTypeManual:false})
    activity(s,s.live?'Dépôt ajouté au suivi':'Dépôt ajouté à la démonstration','repo',now)
    return s.live?'Dépôt ajouté · Synchronisation en cours':'Dépôt ajouté localement'
  }
  if(['star','follow'].includes(kind)){
    const r=s.repos.find(v=>v.id===target)
    need(r&&typeof value==='boolean')
    if(kind==='star')r.star=value
    else {
      if(value&&!r.active){
        checkCapacity(s,false)
        if(s.live)r.fetchStatus='pending'
      }
      r.active=value
      if(!value){
        const ids=r.releases.map(p=>p.id)
        s.commands=s.commands.filter(c=>!ids.includes(c.target))
        s.reminders=s.reminders.filter(v=>!ids.includes(v.release))
        s.notices=s.notices.filter(v=>!ids.includes(v.release))
      }
    }
    return
  }
  if(kind==='readAll'){
    for(const r of s.repos)if(r.active)for(const p of r.releases)p.read=true
    return 'Toutes les alertes sont lues'
  }
  if(['dismiss','undo'].includes(kind)){
    const item=find(s,target)
    need(item,'Publication indisponible')
    if(kind==='dismiss'){
      item.p.dismissed=now
      s.reminders=s.reminders.filter(v=>v.release!==target)
      s.notices=s.notices.filter(v=>v.release!==target)
    }else{
      need(item.p.dismissed&&now-item.p.dismissed<30000,'Délai dépassé')
      delete item.p.dismissed
    }
    return
  }
  if(['read','ignore','remind','test'].includes(kind)){
    const item=find(s,target)
    need(item,'Publication indisponible')
    const {r,p}=item
    if(kind==='read'){need(typeof value==='boolean');p.read=value;return}
    if(kind==='test'){
      need(s.prefs.alerts,'Notifications désactivées')
      alert(s,p.id,'Test de notification · '+r.name,now,'test',s.live?device:undefined)
      return quiet(s.prefs,now)?'Test différé par le mode silencieux':'Notification locale de test'
    }
    s.reminders=s.reminders.filter(v=>v.release!==target)
    if(kind==='ignore'){
      s.commands=s.commands.filter(v=>v.target!==target)
      s.notices=s.notices.filter(v=>v.release!==target||!v.deferred)
      r.ignore=r.ignore===p.tag?null:p.tag;p.read=true
      return r.ignore?'Version ignorée':'Version réactivée'
    }
    need(r.ignore!==p.tag)
    s.reminders.push({release:target,due:now+day})
    return 'Rappel programmé dans 24 heures'
  }
  if(kind==='pref'){
    const valid=['alerts','quiet','sync','cache','keepZip','zipOnly','confirmTransfer','notifyFailure','priority','digest','digestStars','digestEmpty'].includes(target)?typeof value==='boolean':
      target==='pushMode'?['detailed','compact','private'].includes(value):
      target==='color'?['menthe','bleu','lilas'].includes(value):
      ['start','end','digestAt'].includes(target)&&typeof value==='string'&&/^([01]\d|2[0-3]):[0-5]\d$/.test(value)
    need(valid)
    need(!['start','end'].includes(target)||value!==s.prefs[target==='start'?'end':'start'],'Choisis deux heures différentes')
    s.prefs[target]=value
    if(target==='keepZip'&&s.prefs.downloads73)delete s.prefs.downloads73.deleteZip
    if(['digest','digestAt','alerts'].includes(target))delete s.digestDue
    if(target==='digest'&&!value)s.notices=s.notices.filter(n=>n.type!=='digest'||!n.deferred)
    if(target==='alerts'&&!value)s.notices=[]
    return
  }
  throw new Problem('Commande non autorisée',403)
}
