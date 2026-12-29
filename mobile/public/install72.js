// Vocabulaire fermé partagé par la PWA et le relais. Une méthode n’est jamais
// un chemin. Seul Windows connaît la racine, les règles et les fichiers.
import {preview} from './versions.js'
import {filesFor} from './assets.js'

export const repoTypes={
  unknown:'À confirmer',mod:'Mod LMB',extension:'Extension de navigateur',windows:'Logiciel Windows',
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
  if(!policy||!p||p.withdrawn||p.missing||p.labOnly||p.ambiguousAssets)return []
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

export const methods={
  auto:'Automatique · Analyse intelligente',mods:'mods',plugins:'bin\\plugins',scripts:'bin\\scripts',
  custom:'Dossier personnalisé',multi:'Plusieurs destinations',script:'Installation assistée par script',
  download:'Téléchargement uniquement',manual:'Installation manuelle'
}
export const defaults={
  method:'auto',autoDownload:false,autoInstall:false,allowBeta:false,preserveConfig:true,
  backup:true,openFolder:true,deleteZip:true,keepOld:true,notify:true,deferGame:true,
  cleanupHours:48,finalOnly:true
}
export const installLabels={
  none:'Non installé',downloaded:'Téléchargé',extracted:'Extrait',ready:'Prêt à installer',
  pending:'Installation en attente',game:'En attente de fermeture du jeu',manual:'Installation manuelle nécessaire',
  verified:'Installé et vérifié',declared:'Installé manuellement',update:'Mise à jour disponible',
  conflict:'Conflit détecté',error:'Installation échouée',changed:'Méthode d’installation modifiée',
  restored:'Version précédente restaurée',installing:'Installation en cours',
  probable:'Correspondance probable à confirmer',partial:'Installation partielle',
  ambiguous:'Plusieurs versions possibles',reinstall:'Réinstallation complète nécessaire'
}
export const reasons={
  guide:'Méthode proposée d’après le guide de la publication.',
  archive:'Proposition fondée sur la structure de l’archive.',files:'Comparaison des fichiers sur le PC.',
  missing:'Certains fichiers sont absents.',unavailable:'Cette version n’est plus disponible.',
  unapproved:'Valide la méthode sur le PC avant de poursuivre.',root:'Vérifie le dossier principal sur le PC.',
  script:'Un script nécessite ton intervention sur le PC.',manual:'Suis les étapes du guide sur le PC.',
  conflict:'Plusieurs installations utilisent les mêmes fichiers.',modified:'Des fichiers ont été modifiés localement.',
  dependency:'Vérifie les dépendances indiquées dans le guide.',instructions:'Les instructions ont changé.',
  structure:'L’organisation des fichiers a changé.',destination:'Vérifie les destinations sur le PC.',
  config:'Une configuration personnelle nécessite ton attention.',space:'Espace disque insuffisant.',
  game:'L’opération attend la fermeture du jeu.',backup:'Vérifie la sauvegarde sur le PC.',
  integrity:'Le contrôle d’intégrité a échoué.',interrupted:'Installation interrompue. Vérifie la récupération sur le PC.',
  error:'Consulte le journal sur le PC.',restored:'La restauration a été confirmée par Windows.',
  unsupported:'Cette méthode nécessite une intervention manuelle.',ambiguous:'Plusieurs méthodes sont possibles.',
  changed:'Vérifie les changements sur le PC.',network:'Connexion interrompue.',
  verified:'Fichiers contrôlés par Windows.',pending:'Une opération est déjà en cours.',
  path:'Vérifie les chemins autorisés sur ton PC.',rules:'Les règles de copie sont à vérifier sur ton PC.',
  permissions:'Vérifie les nouvelles permissions et les domaines demandés sur le PC.',
  shared:'Ce fichier est partagé par plusieurs projets.',
  reload:'Recharge l’extension dans ton navigateur pour appliquer la mise à jour.',
  reinstall:'Examine le plan de réinstallation sur le PC avant de poursuivre.',none:''
}
export const simpleMethods=['mods','plugins','scripts','custom','multi']
export function installOptions(s,r){
  const value={...defaults,deleteZip:!s.prefs.keepZip,...s.prefs.install72,...r?.install72}
  if(r?.browserExtension72){
    value.autoInstall=false
    value.cleanupHours=0
  }
  if(r&&typeOf(r)!=='mod'){
    value.autoInstall=false
    value.method='download'
    value.cleanupHours=0
    if(typeOf(r)==='watch')value.autoDownload=false
  }
  return value
}
export const managed=r=>!!(r.installState||r.install72?.method||r.install72?.autoInstall)
export function declareExtraction(s,r){
  // Les options de transfert seules n’annulent pas les déclarations de la V7.1.
  return !['watch','extension'].includes(typeOf(r))&&!managed(r)&&(r.installAfter??s.prefs.installAfter)
}
export const guideRelease=r=>r?.releases.find(p=>p.tag===(r.installState?.tag||r.downloaded||r.tag)&&!p.withdrawn)
export function approvedCopy(s,r){
  const {method}=installOptions(s,r)
  const approved=r.installState?.approvedMethod
  return typeOf(r)==='mod'&&!r.browserExtension72&&r.active&&r.approved!==false&&!r.downloadOnly&&simpleMethods.includes(approved)&&
    !r.installState.conflicts&&
    (method==='auto'||method===approved)&&!['manual','changed','error','conflict','reinstall','ambiguous','partial','probable'].includes(r.installState.state)
}
export function installCandidate(s,r){
  if(!approvedCopy(s,r)||!r.downloaded||r.downloadRecycled||r.downloaded===r.verifiedTag)return
  const p=r.releases.find(p=>p.tag===r.downloaded&&(!r.downloadedRelease||p.id===r.downloadedRelease))
  if(!p||p.withdrawn||p.labOnly||p.missing||r.ignore===p.tag||preview(p)&&!installOptions(s,r).allowBeta)return
  if(p.ambiguousAssets||!r.assetPolicy&&filesFor(p).length>1)return
  if(r.assetPolicy){
    const chosen=selectedAssets(r,p)
    if(!chosen.length||chosen.some(a=>!s.jobs.some(j=>j.release===p.id&&j.file===a.file&&(j.asset==null||j.asset===a.asset)&&
      j.verified&&j.state==='done'&&!j.recycled&&!j.zipOnly)))return
  }
  if(!['ready','downloaded','extracted','update'].includes(r.installState.state)||r.installState.tag!==p.tag)return
  return p
}
export function status72(r){
  if(r.localOrigin==='manual'&&r.local&&r.local!==r.verifiedTag&&
      ['verified','restored','none'].includes(r.installState?.state))return 'declared'
  if(!r.local&&r.installState?.state==='declared')return r.downloaded?'downloaded':'none'
  return r.installState?.state||(r.verifiedTag&&r.verifiedTag===r.local?'verified':
    r.local?'declared':r.downloaded?r.extracted?'extracted':'downloaded':'none')
}
