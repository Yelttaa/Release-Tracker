import {activity,alert,can,id,need} from './domain.mjs'
import {filesFor} from './public/assets.js'
import {preview} from './public/versions.js'
import {approvedCopy,defaults,installCandidate,installLabels,installOptions,methods,reasons,simpleMethods} from './public/install72.js'

const week=7*86400000
const data=v=>v!==null&&typeof v==='object'&&!Array.isArray(v)
const member=(obj,v)=>typeof v==='string'&&Object.hasOwn(obj,v)
const trusted=(s,r)=>r?.active&&!r.downloadOnly&&(s.live?r.approved===true:r.approved!==false)
const source=(s,target)=>s.repos.find(r=>r.id===target&&r.active)
const ongoing=['pending','game','installing']
const notifiable=['ready','manual','conflict','changed','error','game','verified','restored']
const counts=['progress','backups','bytes','conflicts']
const fields=['state','tag','method','approvedMethod','confidence','reason',...counts]

function settings(s,target,value){
  const global=target==='global'
  const r=global?s.prefs:source(s,target)
  need(r,'Dépôt introuvable',404)
  need(data(value)&&Object.keys(value).length===3)
  const {field,before,next}=value
  need(member(defaults,field)&&Object.hasOwn(value,'before')&&Object.hasOwn(value,'next'))
  need(next===null||(field==='method'?member(methods,next):typeof next==='boolean'))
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
export const mobileRequests=s=>requests(s).map(({target,kind,tag,at})=>({target,kind,tag,at}))

function matches(s,r,c){
  if(!trusted(s,r))return false
  if(c.kind!=='install')return true
  const p=r.releases.find(p=>p.id===c.release)
  return !r.downloadRecycled&&approvedCopy(s,r)&&r.installState.approvedMethod===c.method&&r.downloaded===c.tag&&
    p&&p.tag===c.tag&&!p.missing&&!p.withdrawn&&!p.labOnly&&p.fingerprint===c.fingerprint&&
    p.tag!==r.ignore&&(!preview(p)||installOptions(s,r).allowBeta)
}
export function reconcile(s,now,devices){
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
  if(kind==='install-pref'){
    settings(s,target,value)
    reconcile(s,now)
    return 'Préférences synchronisées'
  }
  const choice=data(value)?value.kind:value
  need(kind==='install-request'&&['install','verify','analyze'].includes(choice))
  const r=source(s,target)
  need(trusted(s,r),'Autorisation Windows nécessaire.',403)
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
    if(!ongoing.includes(v.state)){
      s.installRequests=s.installRequests.filter(item=>item.id!==request)
      db.installDone=[request,...(db.installDone||[])].slice(0,128)
    }
  }
  const next={...v}
  for(const k of ['approvedMethod','method','confidence','backups','bytes'])if(!Object.hasOwn(next,k)&&current[k]!=null)next[k]=current[k]
  if(v.state==='changed'||v.state==='manual'||v.reason==='root'||['script','manual','download'].includes(next.method))
    next.approvedMethod=null
  const previous=r.local
  if(['verified','restored','declared'].includes(v.state)&&v.tag){
    r.local=v.tag
    if(v.state==='declared')r.localOrigin='manual'
    else {r.localOrigin='files';r.verifiedTag=v.tag;r.verifiedAt=now}
  }else if(v.state==='none'||v.state==='restored'&&!v.tag||v.reason==='root'||
           v.state==='conflict'&&v.reason==='modified'&&v.tag===r.verifiedTag){
    if(r.localOrigin==='files'){r.local=null;r.localOrigin='cleared'}
    r.verifiedTag=null;r.verifiedAt=now
  }
  if(fields.every(k=>current[k]===next[k]))return {ok:true}
  r.installState={...next,at:now}
  const same=current.state===next.state&&current.tag===next.tag&&current.reason===next.reason
  if(!same){
    const text=installLabels[next.state]+' · '+r.name+(v.tag?' '+v.tag:'')
    activity(s,text,['conflict','error','changed'].includes(v.state)?'warning':'box',now)
    if(notifiable.includes(v.state)&&!r.mute&&installOptions(s,r).notify){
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
    !p.labOnly&&!p.missing&&!p.withdrawn&&p.tag!==r.ignore&&filesFor(p).length===1
}
// Uniquement lors de la détection. Jamais à l’import, au changement de préférence
// ou à la relecture d’une publication. Le PC revalide l’asset avant transfert.
export function scheduleDownload(s,r,fresh,now){
  if(!trusted(s,r)||!fresh.length||!installOptions(s,r).autoDownload)return
  const p=r.releases.find(p=>autoAllowed(s,r,p))
  if(!p||!fresh.includes(p))return
  s.commands=s.commands.filter(c=>c.auto72!==r.id||c.sent)
  if(s.commands.length>=50||!can(s,'download',p.id,false,p.asset)||s.commands.some(c=>c.target===p.id&&c.kind==='download'))return
  s.commands.push({id:id(),kind:'download',target:p.id,asset:p.asset,file:p.file,device:'pc',
    auto72:r.id,autoTag:p.tag,fingerprint:p.fingerprint,expires:now+week})
  activity(s,'Téléchargement automatique demandé · '+r.name+' '+p.tag,'download',now)
}
