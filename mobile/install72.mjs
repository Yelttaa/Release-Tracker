import {activity,alert,can,id,need,revokePlan} from './domain.mjs'
import {filesFor} from './public/assets.js'
import {preview} from './public/versions.js'
import {approvedCopy,assetRoles,defaults,installCandidate,installLabels,installOptions,methods,reasons,selectedAssets,simpleMethods,typeOf} from './public/install72.js'

const week=7*86400000
const data=v=>v!==null&&typeof v==='object'&&!Array.isArray(v)
const member=(obj,v)=>typeof v==='string'&&Object.hasOwn(obj,v)
const trusted=(s,r)=>r?.active&&!r.downloadOnly&&(s.live?r.approved===true:r.approved!==false)
const source=(s,target)=>s.repos.find(r=>r.id===target&&r.active)
const ongoing=['pending','game','installing']
const notifiable=['ready','manual','conflict','changed','error','game','verified','restored','reinstall','partial']
const counts=['progress','backups','bytes','conflicts','added','replaced','unchanged','preserved']
const fields=['state','tag','method','approvedMethod','confidence','reason',...counts]

// Ces indices sont des suggestions. Un texte GitHub ne crée ni autorisation
// Windows, ni destination, ni règle de copie. Ne jamais analyser des chemins PC.
export function inferType(release,rawAssets=[]){
  if(!release)return 'unknown'
  const text=(release.original||'').slice(0,12000)
  const names=[...filesFor(release).map(a=>a.file),...rawAssets.map(a=>String(a?.name||''))]
  const browserBuilds=['chrome','firefox','edge','chromium'].filter(k=>
    names.some(f=>f.toLowerCase().split(/[-_. ]/).includes(k)))
  const extension=browserBuilds.length>=2||/\b(?:webextension|browser (?:extension|add-on)|(?:chrome|firefox|edge) extension|extension (?:de navigateur|chrome|firefox|edge))\b/i.test(text)
  const mod=/\bLMB\b/i.test(text)&&
    (names.some(f=>/\.(asi|luau)$/i.test(f))||/\b(?:mods?|plugins?|scripts?|\.asi|\.luau)\b/i.test(text))
  const windows=names.some(f=>/\.(?:msix|msi|appx)$/i.test(f))||
    names.some(f=>/\.exe$/i.test(f))&&/\bwindows\b/i.test(text)
  const tools=names.some(f=>/\.(?:ps1|py|sh)$/i.test(f))&&/\b(?:cli|command[- ]line|ligne de commande|powershell)\b/i.test(text)
  const known=Object.entries({extension,mod,windows,tools}).filter(([,detected])=>detected)
  return known.length===1?known[0][0]:'unknown'
}

export function refreshProject(s,r,items=[]){
  const p=r.releases.find(p=>!p.withdrawn&&!p.labOnly)
  if(!r.repoTypeManual&&!r.repoTypeConflict){
    const raw=items.find(a=>'gh-'+a?.id===p?.id)
    // Pour une publication déjà connue, le corps est conservé dans SQLite.
    // Consulter la réponse fraîche sans réinsérer le texte dans le profil.
    const type=inferType(p&&typeof raw?.body==='string'?{...p,original:raw.body}:p,raw?.assets||[])
    if(type==='extension'||r.repoType==='extension')r.browserExtension72=true
    if(!r.repoType||r.repoType==='unknown')r.repoType=type
    else if(type!=='unknown'&&type!==r.repoType){
      revokePlan(s,r)
      r.repoType='unknown'
      r.repoTypeConflict=true // Ne pas alterner entre deux types contradictoires.
    }
    r.repoTypeManual??=false
  }
  if(r.assetPolicy)r.assetPolicy.selected=p?selectedAssets(r,p).map(a=>a.file):[]
}

function assets(s,target,value){
  const r=source(s,target)
  need(r&&typeOf(r)!=='watch','Dépôt indisponible',409)
  need(r.installState?.state!=='installing','Une installation est en cours.',409)
  if(value===null){
    if(r.assetPolicy){revokePlan(s,r);delete r.assetPolicy}
    return
  }
  need(data(value)&&Object.keys(value).length===2&&typeof value.tag==='string'&&Array.isArray(value.items))
  const {tag,items}=value
  const releases=r.releases.filter(p=>p.tag===tag&&!p.withdrawn&&!p.labOnly&&!p.missing)
  need(releases.length===1&&!releases[0].ambiguousAssets,'Version absente ou fichiers ambigus.',409)
  const files=filesFor(releases[0])
  need(items.length&&items.length<=100&&items.length===files.length)
  const names=new Set(files.map(a=>a.file))
  need(new Set(files.map(a=>a.file.toLowerCase())).size===items.length&&new Set(files.map(a=>a.asset)).size===items.length)
  for(const item of items)need(data(item)&&Object.keys(item).length===2&&member(assetRoles,item.role)&&names.delete(item.file))
  need(items.filter(i=>i.role==='primary').length===1,'Désigne un seul fichier principal.')
  need(items.filter(i=>i.role==='required').length<50,'Sélectionne 50 fichiers obligatoires au maximum.')
  const normalized=files.map(a=>({file:a.file,role:items.find(i=>i.file===a.file).role}))
  if(r.assetPolicy?.tag===tag&&JSON.stringify(r.assetPolicy.items)===JSON.stringify(normalized))return
  revokePlan(s,r)
  r.assetPolicy={tag,items:normalized}
  refreshProject(s,r)
}

function settings(s,target,value){
  const global=target==='global'
  const r=global?s.prefs:source(s,target)
  need(r,'Dépôt introuvable',404)
  need(data(value)&&Object.keys(value).length===3)
  const {field,before,next}=value
  need(member(defaults,field)&&Object.hasOwn(value,'before')&&Object.hasOwn(value,'next'))
  need(next===null||(field==='method'?member(methods,next):field==='cleanupHours'?
    Number.isSafeInteger(next)&&next>=0&&next<=8760:typeof next==='boolean'))
  if(!global&&next!==null){
    need(typeOf(r)!=='watch','Ce dépôt est en surveillance uniquement.',403)
    if(r.browserExtension72&&field==='cleanupHours')need(next===0,'Les téléchargements de cette extension sont protégés.',403)
    if(typeOf(r)!=='mod')need(['autoDownload','allowBeta','openFolder','deleteZip','keepOld','notify','finalOnly'].includes(field),
      'Ce réglage est réservé aux mods.',403)
  }
  const old=r.install72?.[field]??null
  if(old===next)return
  need(old===before,'Réglage déjà modifié, synchronise la fiche.',409)
  if(field==='method'&&['custom','multi'].includes(next))
    need(!global&&trusted(s,r)&&r.installState?.approvedMethod===next,'Autorise cette destination sur Windows.',403)
  if(field==='autoInstall'&&next===true&&!global)
    need(trusted(s,r)&&approvedCopy(s,r),'Valide d’abord la méthode sur Windows.',403)
  if(!r.install72)r.install72={}
  if(next===null)delete r.install72[field]
  else r.install72[field]=next
  if(!Object.keys(r.install72).length)delete r.install72
  if(global&&field==='deleteZip'&&next!==null)s.prefs.keepZip=!next
}

// L’identifiant d’appareil et l’empreinte de la publication restent dans le relais.
export const requests=s=>(s.installRequests||[]).map(({id,target,kind,tag,method,at})=>
  ({id,target,kind,tag,...(method?{method}:{}),at}))
export const mobileRequests=s=>(s.installRequests||[]).map(({id,target,kind,tag,at,started})=>
  ({target,kind,tag,at,...(!started?{cancelId:id}:{})}))

function matches(s,r,c){
  if(!trusted(s,r)||typeOf(r)!=='mod')return false
  if(c.kind!=='install')return true
  const p=r.releases.find(p=>p.id===c.release)
  return !r.downloadRecycled&&approvedCopy(s,r)&&r.installState.approvedMethod===c.method&&r.downloaded===c.tag&&
    p&&p.tag===c.tag&&!p.missing&&!p.withdrawn&&!p.labOnly&&p.fingerprint===c.fingerprint&&
    p.tag!==r.ignore&&(!preview(p)||installOptions(s,r).allowBeta)
}
function eligibleJob(s,target){
  const j=s.jobs.find(job=>job.id===target)
  if(j?.state!=='done'||!j.verified||j.recycled||!Number.isSafeInteger(j.cleanupAt)||j.cleanupAt<=0)return false
  const r=s.repos.find(row=>row.releases.some(p=>p.id===j.release))
  return trusted(s,r)&&typeOf(r)==='mod'&&!r.browserExtension72
}
export function retention(s,target,value,device,now){
  need(['keep','delay'].includes(value)&&eligibleJob(s,target),'Dossier non éligible ou déjà nettoyé.',409)
  const queue=s.retention72??=[]
  const pending=queue.find(c=>c.target===target)
  if(pending?.value===value)return 'Demande déjà en attente'
  need(!pending&&queue.length<40,'Une demande est déjà en attente.',409)
  queue.push({id:id(),target,value,device,at:now})
  return 'Demande en attente de confirmation sur le PC'
}
export function retentionPoll(s,b){
  if(b.retentionAck!==undefined){
    need(Array.isArray(b.retentionAck)&&b.retentionAck.length<=40&&b.retentionAck.every(k=>typeof k==='string'))
    if(s.retention72)s.retention72=s.retention72.filter(c=>!b.retentionAck.includes(c.id))
  }
  return (s.retention72||[]).filter(c=>eligibleJob(s,c.target)).map(({id,target,value})=>({id,target,value}))
}
export function reconcile(s,now,devices){
  if(s.retention72?.length)s.retention72=s.retention72.filter(c=>c.at+week>now&&eligibleJob(s,c.target)&&
    (!devices||c.device==='pc'||devices.some(d=>d.id===c.device)))
  if(s.installRequests?.length)s.installRequests=s.installRequests.filter(c=>{
    const r=source(s,c.target)
    const valid=c.at+week>now&&(!devices||c.device==='pc'||devices.some(d=>d.id===c.device))&&matches(s,r,c)
    if(!valid)activity(s,'Demande d’installation ou de contrôle annulée · '+(r?.name||'Dépôt inactif'),'warning',now)
    return valid
  })
  if(s.commands.some(c=>c.auto72))s.commands=s.commands.filter(c=>{
    if(!c.auto72||c.sent)return true
    const r=source(s,c.auto72)
    const p=r?.releases.find(p=>p.id===c.target)
    return trusted(s,r)&&p&&p.fingerprint===c.fingerprint&&p.tag===c.autoTag&&autoAllowed(s,r,p)
  })
}

export function installAction(s,{kind,target,value},device,now){
  if(kind==='asset-policy'){
    assets(s,target,value)
    reconcile(s,now)
    return value?'Choix des fichiers synchronisé':'Choix des fichiers effacé'
  }
  if(kind==='install-pref'){
    settings(s,target,value)
    reconcile(s,now)
    return 'Préférences synchronisées'
  }
  const choice=data(value)?value.kind:value
  need(kind==='install-request'&&['install','verify','analyze','cancel'].includes(choice))
  const r=source(s,target)
  need(trusted(s,r)&&typeOf(r)==='mod','Autorisation Windows nécessaire.',403)
  if(choice==='cancel'){
    const task=s.installRequests?.find(item=>item.target===target)
    need(data(value)&&Object.keys(value).length===2&&task&&task.id===value.id&&!task.started&&
      r.installState?.state!=='installing','Demande déjà transmise ou terminée.',409)
    s.installRequests=s.installRequests.filter(item=>item!==task)
    activity(s,'Demande annulée · '+r.name,'box',now)
    return 'Demande annulée'
  }
  const candidate=choice==='install'?installCandidate(s,r):null
  need(choice!=='install'||candidate,'Aucune installation préautorisée pour cette version.',403)
  // L’iPhone précise la version affichée. Une synchronisation concurrente ne
  // doit jamais substituer une autre version après la confirmation.
  if(data(value)){
    need(choice==='install'&&Object.keys(value).length===3&&
      Object.hasOwn(value,'tag')&&Object.hasOwn(value,'method'))
    need(candidate.tag===value.tag&&r.installState.approvedMethod===value.method,
      'La version ou la méthode a changé. Vérifie la fiche.',409)
  }
  const queue=s.installRequests??=[]
  const existing=queue.find(c=>c.target===target)
  if(existing?.kind===choice)return 'Demande déjà en attente'
  need(!existing,'Une autre opération est en attente pour ce dépôt.',409)
  const tag=candidate?.tag||(choice==='verify'?r.local||r.downloaded:r.downloaded||r.tag)||null
  queue.push({id:id(),target,device,kind:choice,tag,at:now,...(candidate?{
    method:r.installState.approvedMethod,release:candidate.id,fingerprint:candidate.fingerprint
  }:{})})
  const label={verify:'Vérification des fichiers',analyze:'Analyse du guide',install:'Installation'}[choice]
  activity(s,label+' demandée · '+r.name,'box',now)
  return s.pc?'Demande transmise au relais':'Demande en attente du PC'
}

// API du PC authentifié. Aucun chemin, texte libre, argument de commande ou
// contenu de fichier ne peut être persisté ou transmis au téléphone.
export function installationReport(db,{target,value:v,request},now){
  const s=db.s,r=source(s,target)
  need(trusted(s,r),'Dépôt non autorisé',403)
  need(data(v)&&Object.keys(v).every(k=>fields.includes(k))&&member(installLabels,v.state))
  need(v.tag==null||typeof v.tag==='string'&&/^[\w.+-]{1,90}$/.test(v.tag)&&!['.','..'].includes(v.tag)&&!/github_pat_|gh[pousr]_/i.test(v.tag))
  if(v.state==='verified'||v.state==='declared')need(v.tag,'Version requise pour confirmer l’installation.')
  need(v.method==null||member(methods,v.method))
  need(v.approvedMethod==null||simpleMethods.includes(v.approvedMethod))
  if(typeOf(r)!=='mod')need(v.approvedMethod==null&&!['plugins','scripts','mods','multi'].includes(v.method),
    'Cette destination est réservée aux mods.',403)
  need(v.confidence==null||['low','medium','high'].includes(v.confidence))
  need(v.reason==null||member(reasons,v.reason))
  for(const field of counts)if(v[field]!=null)need(Number.isSafeInteger(v[field])&&v[field]>=0&&
    v[field]<=(field==='progress'?100:field==='bytes'?Number.MAX_SAFE_INTEGER:1000000))
  const current=r.installState||{}
  if(request!=null){
    if(db.installDone?.includes(request))return {ok:true}
    const c=s.installRequests?.find(item=>item.id===request&&item.target===target)
    need(c&&matches(s,r,c),'Cette demande a expiré ou a été annulée.',409)
    if(c.kind==='install'&&v.state==='verified')need(c.tag===v.tag,'Version différente de la demande.',409)
    if(ongoing.includes(v.state))c.started=true
    else {
      s.installRequests=s.installRequests.filter(item=>item.id!==request)
      db.installDone=[request,...(db.installDone||[])].slice(0,128)
    }
  }
  const next={...v}
  for(const k of ['approvedMethod','method','confidence','backups','bytes'])if(!Object.hasOwn(next,k)&&current[k]!=null)next[k]=current[k]
  if(typeOf(r)!=='mod'||['changed','manual','reinstall','partial','probable','ambiguous'].includes(v.state)||v.reason==='root'||['script','manual','download'].includes(next.method))
    next.approvedMethod=null
  const previous=r.local
  if(['verified','restored','declared'].includes(v.state)&&v.tag){
    r.local=v.tag
    if(v.state==='declared')r.localOrigin='manual'
    else {r.localOrigin='files';r.verifiedTag=v.tag;r.verifiedAt=now}
  }else if(v.state==='none'||v.state==='restored'&&!v.tag||v.reason==='root'||
           (v.state==='conflict'&&v.reason==='modified'||['partial','probable','ambiguous'].includes(v.state))&&v.tag===r.verifiedTag){
    if(r.localOrigin==='files'){r.local=null;r.localOrigin='cleared'}
    r.verifiedTag=null;r.verifiedAt=now
  }
  if(fields.every(k=>current[k]===next[k]))return {ok:true}
  r.installState={...next,at:now}
  const same=current.state===next.state&&current.tag===next.tag&&current.reason===next.reason
  if(!same){
    const text=installLabels[next.state]+' · '+r.name+(v.tag?' '+v.tag:'')
    activity(s,text,['conflict','error','changed'].includes(v.state)?'warning':'box',now)
    const policy=installOptions(s,r)
    const grouped=policy.finalOnly&&v.state==='ready'&&policy.autoInstall&&approvedCopy(s,r)&&
      s.jobs.some(j=>j.id===r.downloadedJob&&j.autoInstall72)
    if(notifiable.includes(v.state)&&!grouped&&!r.mute&&policy.notify){
      const release=r.releases.find(p=>p.tag===v.tag&&!p.withdrawn)?.id||null
      alert(s,release,text,now,'installation',undefined,{source:r.id,stage:v.state,reason:v.reason,
        method:v.method,previousMethod:current.approvedMethod||current.method,
        tag:v.tag,before:typeof previous==='string'&&/^[\w.+-]{1,90}$/.test(previous)&&!/github_pat_|gh[pousr]_/i.test(previous)?previous:undefined,
        backup:v.backups>(current.backups||0)})
    }
  }
  return {ok:true}
}

function autoAllowed(s,r,p){
  const prefs=installOptions(s,r)
  return prefs.autoDownload&&(!preview(p)||prefs.allowBeta&&r.followBeta!==false)&&
    !p.labOnly&&!p.missing&&!p.withdrawn&&p.tag!==r.ignore&&selectedAssets(r,p).length>0
}
// Uniquement lors de la détection. Jamais à l’import, au changement de préférence
// ou à la relecture d’une publication. Le PC revalide l’asset avant transfert.
export function scheduleDownload(s,r,fresh,now){
  if(!trusted(s,r)||!fresh.length||!installOptions(s,r).autoDownload)return
  const prefs=installOptions(s,r)
  const p=r.releases.find(p=>!p.labOnly&&!p.missing&&!p.withdrawn&&p.tag!==r.ignore&&
    (!preview(p)||prefs.allowBeta&&r.followBeta!==false))
  if(!p||!fresh.includes(p))return
  s.commands=s.commands.filter(c=>c.auto72!==r.id||c.sent)
  if(!autoAllowed(s,r,p)){
    if(r.assetPolicy)activity(s,'Fichiers requis à vérifier · '+r.name+' '+p.tag,'warning',now)
    return
  }
  const chosen=selectedAssets(r,p)
  if(s.commands.length+chosen.length>50||chosen.some(a=>!can(s,'download',p.id,false,a.asset))||
    s.commands.some(c=>c.target===p.id&&c.kind==='download'))return
  for(const a of chosen)s.commands.push({id:id(),kind:'download',target:p.id,asset:a.asset,file:a.file,device:'pc',
    auto72:r.id,autoTag:p.tag,fingerprint:p.fingerprint,expires:now+week})
  activity(s,'Téléchargement automatique demandé · '+r.name+' '+p.tag,'download',now)
}
