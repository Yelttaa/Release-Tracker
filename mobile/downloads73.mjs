import {activity,can,id,need,cancelAutomatic,sequence,requestedFile,unavailable,migratePending,locked} from './domain.mjs'
import {filesFor} from './public/assets.js'
import {preview,compare,canAdvance} from './public/versions.js'
import {assetRoles,defaults,downloadOptions,selectedAssets,typeOf,cleanupAllowed,quarterHour,canRequestCleanup} from './public/downloads73.js'

const week=7*86400000
const data=v=>v!==null&&typeof v==='object'&&!Array.isArray(v)
const member=(obj,v)=>typeof v==='string'&&Object.hasOwn(obj,v)
const trusted=(s,r)=>r?.active&&(s.live?r.approved===true:r.approved!==false)
const source=(s,target)=>s.repos.find(r=>r.id===target&&r.active)

const validOption=(field,value)=>member(defaults,field)&&(field==='cleanupHours'?
  value===quarterHour||(Number.isSafeInteger(value)&&value>=0&&value<=8760):typeof value==='boolean')

// Migration locale au profil du relais. Ne jamais convertir une autorisation
// de copie en consentement au téléchargement ou au nettoyage.
function migrateOptions(row){
  const values={}
  for(const field of Object.keys(defaults)){
    const value=row.downloads73?.[field]??row.install72?.[field]
    if(validOption(field,value))values[field]=value
  }
  if(Object.keys(values).length)row.downloads73=values
  else delete row.downloads73
  delete row.install72
  delete row.installAfter
}
export function migrateDownloads(db){
  const {s}=db
  if(s.transfersVersion===73)return
  migrateOptions(s.prefs)
  delete db.advisor73
  delete db.profile71Initialized
  delete s.installRequests
  delete s.pending73
  for(const r of s.repos){
    migrateOptions(r)
    if(r.smartTrusted73)r.downloadOnly=true
    for(const k of ['smartTrusted73','smartIssue','installState','lastInstalledAt','verifiedTag','verifiedAt'])delete r[k]
    // La valeur déclarée fait autorité, y compris si elle est vide. Une
    // ancienne observation ne doit jamais recréer une version effacée.
    if(r.localOrigin==='files')r.localOrigin='legacy'
    if(r.repoType==='extension')r.browserExtension72=true
    for(const p of r.releases){
      delete p.windows73
      delete p.citedAsset
    }
  }
  // Aucun ancien ordre implicite. Ne conserver que les opérations de transfert
  // légitimes et les commandes explicites, sans leurs autorisations passées.
  s.commands=s.commands.filter(c=>['open','download','folder','pause','resume','cancel','retry'].includes(c.kind)&&
    (!c.smart73||c.sent))
  for(const item of [...s.commands,...s.jobs]){
    for(const k of ['smart73','modeLimit73','autoInstall72','install72','order73'])delete item[k]
  }
  s.notices=s.notices.filter(n=>n.type!=='installation')
  if(db.out)db.out=db.out.filter(n=>n.type!=='installation')
  for(const d of db.devices||[])if(d.delivery?.type==='installation')delete d.delivery
  s.transfersVersion=73
}

// Typage descriptif et protection conservatrice des extensions uniquement.
function signals(release,rawAssets=[]){
  if(!release)return {}
  const text=(release.original||'').slice(0,250000)
  const names=[...filesFor(release).map(a=>a.file),...rawAssets.map(a=>String(a?.name||''))]
  const browserBuilds=['chrome','firefox','edge','chromium'].filter(k=>
    names.some(f=>f.toLowerCase().split(/[-_. ]/).includes(k)))
  const extension=browserBuilds.length>=2||names.some(f=>/\.(?:crx|xpi)$/i.test(f))||
    /\b(?:webextension|browser (?:extension|add-on)|(?:chrome|chromium|firefox|edge|safari) extension|extension (?:de navigateur|chrome|firefox|edge|safari)|chrome web store|addons\.mozilla\.org)\b/i.test(text)
  const mod=/\bLMB\b/i.test(text)&&
    (names.some(f=>/\.(asi|luau)$/i.test(f))||/\b(?:mods?|plug-?ins?|scripts?|\.asi|\.luau)\b/i.test(text))
  const windows=names.some(f=>/\.(?:msix|msi|appx)$/i.test(f))||
    names.some(f=>/\.exe$/i.test(f))&&/\bwindows\b/i.test(text)
  const tools=names.some(f=>/\.(?:ps1|py|sh)$/i.test(f))&&/\b(?:cli|command[- ]line|ligne de commande|powershell)\b/i.test(text)
  return {extension,mod,windows,tools}
}
export function inferType(release,rawAssets=[]){
  const known=Object.entries(signals(release,rawAssets)).filter(([,detected])=>detected)
  return known.length===1?known[0][0]:'unknown'
}

function classify(r,type,extension){
  // La découverte d’une extension reste une protection même si l’utilisateur
  // a classé le dépôt avant l’analyse du manifeste sur le PC.
  if(extension||r.repoType==='extension'){
    r.browserExtension72=true
  }
  if(r.repoTypeManual&&['mod','unknown'].includes(r.repoType)&&['windows','tools','other'].includes(type)&&!r.repoTypeConflict){
    r.repoTypeConflict=true
  }
  if(r.repoTypeManual||r.repoTypeConflict)return
  if(!r.repoType||r.repoType==='unknown')r.repoType=type
  else if(type!=='unknown'&&type!==r.repoType){
    r.repoType='unknown'
    r.repoTypeConflict=true
  }
  r.repoTypeManual??=false
}
export function refreshProject(s,r,items=[]){
  const p=r.releases.find(p=>!p.withdrawn&&!p.labOnly)
  const raw=items.find(a=>'gh-'+a?.id===p?.id)
  // Le corps historique est conservé dans SQLite. Observer la réponse fraîche.
  const found=signals(p&&typeof raw?.body==='string'?{...p,original:raw.body}:p,raw?.assets||[])
  const known=Object.keys(found).filter(k=>found[k])
  // Une ancienne publication peut être la seule à signaler une extension.
  const extension=r.browserExtension72||found.extension||items.some(item=>item&&item!==raw&&
    signals({original:typeof item.body==='string'?item.body:''},Array.isArray(item.assets)?item.assets:[]).extension)
  classify(r,known.length===1?known[0]:'unknown',extension)
  if(known.length>1&&['unknown','mod'].includes(typeOf(r))&&!r.repoTypeConflict){
    cancelAutomatic(s,r)
    if(!r.repoTypeManual)r.repoType='unknown'
    r.repoTypeConflict=true
  }
  if(r.assetPolicy)r.assetPolicy.selected=p?selectedAssets(r,p).map(a=>a.file):[]
}

function assets(s,target,value){
  const r=source(s,target)
  need(r&&typeOf(r)!=='watch','Dépôt indisponible',409)
  if(value===null){
    if(r.assetPolicy){cancelAutomatic(s,r);delete r.assetPolicy}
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
  cancelAutomatic(s,r)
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
  need(next===null||validOption(field,next))
  if(!global&&next!==null){
    need(typeOf(r)!=='watch','Ce dépôt est en surveillance uniquement.',403)
    if(field==='cleanupHours'&&next!==0)need(cleanupAllowed(r),'Dossier protégé.',403)
  }
  const old=r.downloads73?.[field]??null
  if(old===next)return
  need(old===before,'Réglage déjà modifié, synchronise la fiche.',409)
  const values=r.downloads73??={}
  if(next===null)delete values[field]
  else values[field]=next
  if(!Object.keys(values).length)delete r.downloads73
  if(global&&field==='deleteZip'&&next!==null)s.prefs.keepZip=!next
}

function eligibleJob(s,target,value){
  const j=s.jobs.find(job=>job.id===target)
  // Les anciens clients peuvent allonger une échéance déjà attestée.
  const legacy=j?.cleanupManaged===undefined&&j?.cleanupStatus===undefined&&
    ['keep','delay'].includes(value)&&j?.state==='done'&&j.verified&&!j.recycled&&
    Number.isSafeInteger(j.cleanupAt)&&j.cleanupAt>0
  if(!legacy&&!canRequestCleanup(j,value))return false
  const r=s.repos.find(row=>row.releases.some(p=>p.id===j.release))
  return trusted(s,r)&&cleanupAllowed(r)?j:null
}
export function retention(s,target,value,device,now){
  const job=eligibleJob(s,target,value)
  need(job,'Dossier non éligible ou déjà nettoyé.',409)
  const queue=s.retention72??=[]
  const pending=queue.find(c=>c.target===target)
  if(pending?.value===value)return 'Demande déjà en attente'
  need(!pending&&queue.length<40,'Une demande est déjà en attente.',409)
  const request={id:id(),target,value,device,at:now}
  if(value==='clean')Object.assign(request,{release:job.release,completion:job.completedAt||job.at})
  queue.push(request)
  return 'Demande en attente de confirmation sur le PC'
}
function currentRequest(s,c){
  const j=eligibleJob(s,c.target,c.value)
  return j&&(c.value!=='clean'||c.release===j.release&&c.completion===(j.completedAt||j.at))
}
export function retentionPoll(s,b,suspended=[]){
  if(b.retentionAck!==undefined){
    need(Array.isArray(b.retentionAck)&&b.retentionAck.length<=40&&b.retentionAck.every(k=>typeof k==='string'))
    if(s.retention72)s.retention72=s.retention72.filter(c=>!b.retentionAck.includes(c.id)||c.value==='clean'&&b.cleanup736!==true)
  }
  if(!s.retention72?.length)return []
  const blocked=new Set(s.repos.filter(r=>suspended.includes(r.id)).flatMap(r=>r.releases.map(p=>p.id)))
  return s.retention72.filter(c=>(c.value!=='clean'||b.cleanup736===true&&!blocked.has(c.release))&&currentRequest(s,c))
    // at vient de l'horloge du relais en millisecondes Unix, jamais du téléphone.
    .map(({id,target,value,release,completion,at})=>value==='clean'?
      {id,target,value,release,completion,at}:{id,target,value})
}

export function reconcile(s,now,devices){
  migratePending(s,now)
  if(s.retention72?.length)s.retention72=s.retention72.filter(c=>
    (c.value==='keep'||c.at+week>now)&&currentRequest(s,c)&&
    (!devices||c.device==='pc'||devices.some(d=>d.id===c.device)))
  if(!s.commands.some(c=>c.auto72))return
  s.commands=s.commands.filter(c=>{
    if(!c.auto72||locked(c))return true
    const r=source(s,c.auto72)
    if(!trusted(s,r))return false
    const prefs=downloadOptions(s,r)
    const p=r.releases.find(p=>p.id===c.target)
    if(!prefs.autoDownload||r.ignore===c.tag||p&&preview(p)&&(!prefs.allowBeta||r.followBeta===false))return false
    // En cours de lot, la première pièce peut avoir déjà déclaré la même version.
    if(compare(c.tag,r.local||r.downloaded)===-1)return false
    // L'autorisation porte sur les fichiers sélectionnés de cette publication,
    // jamais sur la première publication du catalogue au réveil du PC.
    if(!requestedFile(p,c)||p.fingerprint!==c.fingerprint){
      unavailable(s,c,now)
      return false
    }
    return p.missing||selectedAssets(r,p).some(a=>a.file===c.file&&a.asset===c.asset)
  })
}

export function downloadAction(s,{kind,target,value},now){
  if(kind==='asset-policy'){
    assets(s,target,value)
    reconcile(s,now)
    return value?'Choix des fichiers synchronisé':'Choix des fichiers effacé'
  }
  need(kind==='download-pref')
  settings(s,target,value)
  reconcile(s,now)
  return 'Préférences synchronisées'
}

// Uniquement une nouveauté approuvée. En présence de plusieurs fichiers,
// l'utilisateur doit avoir sélectionné un ensemble encore valide.
const currentRelease=(r,prefs)=>prefs.autoDownload&&r.releases.find(p=>!p.labOnly&&!p.missing&&!p.withdrawn&&p.tag!==r.ignore&&
  (!preview(p)||prefs.allowBeta&&r.followBeta!==false))
export function scheduleDownload(s,r,fresh,now){
  if(!fresh.length||!trusted(s,r))return
  const p=currentRelease(r,downloadOptions(s,r))
  if(!p||!fresh.includes(p)||!canAdvance(r,p))return
  const chosen=selectedAssets(r,p)
  if(!chosen.length){
    if(r.assetPolicy)activity(s,'Fichiers requis à vérifier · '+r.name+' '+p.tag,'warning',now)
    return
  }
  if(s.commands.length+chosen.length>50||chosen.some(a=>!can(s,'download',p.id,false,a.asset))||
    s.commands.some(c=>c.target===p.id&&c.kind==='download'))return
  const order73=sequence(r)
  for(const a of chosen)s.commands.push({id:id(),kind:'download',target:p.id,asset:a.asset,file:a.file,device:'pc',
    auto72:r.id,tag:p.tag,total:Math.round(a.size*1048576),order73,batchSize73:chosen.length,fingerprint:p.fingerprint,requestedAt:now})
  activity(s,'Téléchargement automatique demandé · '+r.name+' '+p.tag,'download',now)
}
