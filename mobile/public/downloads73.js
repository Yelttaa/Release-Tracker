import {filesFor} from './assets.js'

export const repoTypes={
  unknown:'Non classé',mod:'Mod',extension:'Extension de navigateur',windows:'Logiciel Windows',
  tools:'Scripts et outils',other:'Autre',watch:'Surveillance uniquement'
}
export const typeOf=r=>Object.hasOwn(repoTypes,r?.repoType)?r.repoType:'unknown'
export const assetRoles={
  primary:'Fichier principal',required:'Complément obligatoire',optional:'Facultatif',
  variant:'Autre variante',ignore:'Ignorer'
}

// Une version doit constituer un segment entier. Pas de correspondance par
// position, extension ou préfixe commun. Les noms GitHub restent inchangés.
function updatedNames(file,from,to){
  if(!from||!to||from===to)return [file]
  for(const [a,b] of [[from,to],[from.replace(/^v/i,''),to.replace(/^v/i,'')]]){
    if(!a||!b)continue
    let updated
    for(let i=file.indexOf(a);i>=0;i=file.indexOf(a,i+a.length)){
      const end=i+a.length
      if(i&&!/[-_.+ (]/.test(file[i-1])||end<file.length&&!/[-_.+ )]/.test(file[end]))continue
      if(/\d\.$/.test(file.slice(0,i))||/^\.\d/.test(file.slice(end)))continue
      if(updated)return [] // Deux numéros identiques ne désignent pas forcément le même composant.
      updated=file.slice(0,i)+b+file.slice(end)
    }
    if(updated)return [updated]
  }
  return [file]
}
export function resolvedRoles(policy,p){
  if(!p||p.withdrawn||p.missing||p.labOnly||p.ambiguousAssets)return []
  // Un ancien cache incomplet ne suffit pas pour choisir une variante.
  if(!Array.isArray(policy?.items)||typeof policy.tag!=='string'||!policy.tag||
     !policy.items.every(item=>typeof item?.file==='string'&&Object.hasOwn(assetRoles,item.role))||
     policy.items.filter(item=>item.role==='primary').length!==1)return []
  const files=filesFor(p)
  if(!files.length||files.length!==policy.items.length||new Set(files.map(a=>a.file.toLowerCase())).size!==files.length)return []
  const matched=new Set(),result=[]
  for(const {file,role} of policy.items){
    const names=updatedNames(file,policy.tag,p.tag)
    const matches=files.filter(a=>names.includes(a.file))
    if(matches.length!==1||matched.has(matches[0].file))return []
    matched.add(matches[0].file)
    result.push({...matches[0],role})
  }
  return result
}
export function selectedAssets(r,p){
  if(!p||p.ambiguousAssets||p.missing||p.withdrawn||p.labOnly)return []
  const files=filesFor(p)
  if(!r.assetPolicy)return files.length===1?files:[]
  const roles=resolvedRoles(r.assetPolicy,p)
  // Le principal est demandé après ses compléments. Jamais de variante implicite.
  return ['required','primary'].flatMap(role=>roles.filter(a=>a.role===role))
}

// Le protocole exprime les délais en heures. Seul le quart d’heure est fractionnaire.
export const quarterHour=15/60
export const defaults={
  autoDownload:false,allowBeta:false,openFolder:true,deleteZip:true,keepOld:true,cleanupHours:0
}

export const cleanupAllowed=r=>!r||(['unknown','mod','windows','tools','other'].includes(r.repoType)&&
  !r.browserExtension72&&!r.repoTypeConflict&&r.approved!==false&&
  (!r.downloadOnly||r.downloadOnly===true&&r.approved===true&&r.active===true))

// Le PC atteste la sortie temporaire. Une échéance seule, notamment celle
// d'un ancien client, ne permet jamais d'ordonner une mise à la Corbeille.
export const cleanupStates=['scheduled','locked','recycled','pinned','disabled','extension',
  'personal','modified','location','unverified','associated','source','pending','manual',
  'failed','unavailable','missing','uncertain']
export function canRequestCleanup(j,value){
  if(j?.state!=='done'||!j.verified||j.recycled||j.cleanupManaged!==true||
     !cleanupStates.includes(j.cleanupStatus))return false
  if(value==='keep')return !['pinned','recycled','missing','pending','uncertain'].includes(j.cleanupStatus)
  if(value==='clean'&&['manual','locked','failed','unavailable'].includes(j.cleanupStatus))return true
  return (value==='clean'||value==='delay')&&['scheduled','locked','failed','unavailable'].includes(j.cleanupStatus)&&
    Number.isSafeInteger(j.cleanupAt)&&j.cleanupAt>0
}

export function downloadOptions(s,r){
  const value={...defaults,deleteZip:!s.prefs.keepZip,...s.prefs.downloads73,...r?.downloads73}
  if(!cleanupAllowed(r))value.cleanupHours=0
  if(typeOf(r)==='watch')value.autoDownload=false
  return value
}
