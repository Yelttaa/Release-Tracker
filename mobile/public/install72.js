// Vocabulaire fermé partagé par la PWA et le relais. Une méthode n’est jamais
// un chemin. Seul Windows connaît la racine, les règles et les fichiers.
import {compare,preview} from './versions.js'
import {filesFor,isArchive} from './assets.js'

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

// Les notes ne peuvent pas ajouter de fichier. Elles servent seulement
// d'indice entre les noms fournis par GitHub et déjà contrôlés par le relais.
export function citedAsset(files,original){
  if(files.length<2||!original)return
  const text=original.toLowerCase()
  let cited
  for(const a of files){
    const name=a.file.toLowerCase()
    for(let i=text.indexOf(name);i>=0;i=text.indexOf(name,i+name.length)){
      const end=i+name.length
      if(i&&/[\w.+-]/.test(text[i-1])||/[\w+-]/.test(text[end]||'')||/^\.\w/.test(text.slice(end,end+2)))continue
      if(cited)return // Plusieurs noms distincts dans les notes.
      cited=a.asset
      break
    }
  }
  return cited
}
const development=file=>/(^|[-_. ])(sources?|source[-_. ]?code|src|build[-_. ]?assets|sdk|symbols|debug|installer|setup|linux|macos)(?:[-_. ]|$)/i.test(file)
// Un trio de noms peut justifier une étude sur le PC, jamais un choix de
// plateforme. Seule la preuve du client authentifié permet de choisir le ZIP.
export function windowsBundle(r,p){
  if(!p||r.assetPolicy||p.ambiguousAssets||p.missing||p.withdrawn||p.labOnly||
    !/^v?\d+(?:\.\d+){0,3}$/i.test(p.tag))return
  const files=filesFor(p)
  if(files.length!==3||!files.every(a=>Number.isSafeInteger(a.asset)&&a.asset>0)||
     new Set(files.map(a=>a.asset)).size!==3)return
  const libraries=files.filter(a=>/\.dll$/i.test(a.file))
  const zipped=files.filter(a=>/\.zip$/i.test(a.file))
  if(libraries.length!==1||zipped.length!==2)return
  const [duplicate]=libraries
  const normalize=name=>name.toLowerCase().replace(/[-_. ]+/g,'')
  const project=normalize(r.slug||'')
  const library=normalize(duplicate.file.slice(0,-4))
  if(library.length<3||!project.startsWith(library)||development(duplicate.file))return
  const tag=p.tag.toLowerCase().replace(/^v/,'')
  const main=zipped.filter(a=>{
    const m=/^(.+?)[-_. ]v?(\d+(?:\.\d+){0,3})\.zip$/i.exec(a.file)
    return m&&!development(a.file)&&normalize(m[1])===project&&m[2]===tag
  })
  if(main.length!==1)return
  const [primary]=main
  const other=zipped.find(a=>a!==primary)
  const variant=/^(.+?)[-_. ]v?(\d+(?:\.\d+){0,3})[-_. ]([a-z][a-z0-9]{1,31})\.zip$/i.exec(other.file)
  if(!variant||normalize(variant[1])!==library||variant[2]!==tag)return
  return [primary,other,duplicate]
}

// Un lot explicitement choisi reste indivisible. Les suffixes de compilations
// et les sources sont exclus, sans hiérarchiser des variantes d'usage.
export function smartSelection(r,p){
  if(!p||p.ambiguousAssets||p.missing||p.withdrawn||p.labOnly)return []
  const files=filesFor(p).filter(a=>!development(a.file))
  const payload=a=>!development(a.file)&&(isArchive(a.file)||/\.(asi|dll|lua|luau|pak)$/i.test(a.file))
  if(r.assetPolicy){
    const chosen=selectedAssets(r,p)
    return chosen.length&&payload(chosen.at(-1))&&chosen.every(a=>!development(a.file))?chosen:[]
  }
  const bundle=windowsBundle(r,p)
  if(bundle){
    const [main,other,dll]=bundle,proof=p.windows73
    return proof&&proof.release===p.id&&proof.tag===p.tag&&/^[a-f0-9]{64}$/.test(p.fingerprint)&&
      proof.fingerprint===p.fingerprint&&proof.primary===main.asset&&proof.other===other.asset&&
      proof.duplicate===dll.asset?[main]:[]
  }
  if(files.length<2)return files.filter(payload)
  if(!files.every(a=>isArchive(a.file)))return []
  const canonical=name=>name.toLowerCase().replace(/[-_. ]+/g,'')
  const repo=canonical(r.slug||'')
  const version=/[-_. ]v?(\d+(?:\.\d+)*(?:[-_.]?(?:alpha|beta|rc)\d*)?)$/
  const stems=files.map(a=>a.file.slice(0,a.file.lastIndexOf('.')).toLowerCase())
  const names=stems.map(stem=>canonical(stem.replace(version,'')))
  if(new Set(names).size!==names.length||names.some(n=>!n||names.some(other=>other!==n&&other.includes(n))))return []
  // Les compléments et variantes partagent souvent une publication sans
  // reprendre le nom du projet. Dans ce cas, demander un choix explicite.
  if(files.some(a=>/(^|[-_. ])(addon|patch|fix|optional|required|dependencies|dependency|config|data|assets|resources|textures|plus|dlc|lite|full|legacy|manual|setup|installer|portable|debug|x64|x86|arm64|win(?:dows)?|linux|mac)(?:[-_. ]|$)/i.test(a.file)))return []
  const tags=stems.map(stem=>version.exec(stem)?.[1])
  const tag=p.tag.toLowerCase().replace(/^v(?=\d)/,'')
  const idx=repo.length>=3?names.indexOf(repo):-1
  if(tags.every(Boolean)){
    // Deux projets peuvent partager la même liste de fichiers. Ne jamais se
    // baser sur la version seule ni sur des notes traduites ou régénérées.
    const hit=tags.indexOf(tag)
    if(hit<0||new Set(tags).size!==tags.length||idx>=0&&idx!==hit)return []
    const cited=p.citedAsset??citedAsset(filesFor(p),p.original)
    return cited===files[hit].asset?[files[hit]]:[]
  }
  if(idx>=0&&tags[idx]&&tags[idx]!==tag)return []
  return idx<0?[]:[files[idx]]
}
export function versionBlock(r,p){
  if(!p)return
  if(r.releases.some(v=>v.id!==p.id&&!v.labOnly&&!v.withdrawn&&!v.missing&&v.tag===p.tag))return 'duplicate'
  if(compare(r.local,p.tag)>0)return 'older'
}

export const methods={
  auto:'Automatique · Analyse intelligente',mods:'mods',plugins:'bin\\plugins',scripts:'bin\\scripts',
  custom:'Dossier personnalisé',multi:'Plusieurs destinations',script:'Installation assistée par script',
  download:'Téléchargement uniquement',manual:'Installation manuelle'
}
export const modeLabels73={auto:'Automatique',assisted:'Assisté',manual:'Manuel'}
// Un transfert ne peut jamais gagner de permissions au cours de son exécution.
// Les clients précédents n'indiquaient pas de limite. Toute valeur invalide bloque la copie.
export function limit73(...values){
  return values.some(v=>v!==undefined&&v!=='auto'&&v!=='assisted')?'manual':
    values.includes('assisted')?'assisted':'auto'
}
export const modeLimit73=s=>s.prefs.install72?.smartInstall===true?limit73(s.prefs.install72.modeLimit73):'auto'
export const defaults={
  method:'auto',autoDownload:false,autoInstall:false,allowBeta:false,preserveConfig:true,
  backup:true,openFolder:true,deleteZip:true,keepOld:true,notify:true,deferGame:true,
  cleanupHours:48,finalOnly:true,smartInstall:false,modeLimit73:'auto'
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
  assets:'Vérifie le choix des fichiers de cette publication.',queue:'La file de téléchargement est pleine.',
  duplicate:'Plusieurs publications portent cette version. Vérifie la fiche sur le PC.',
  older:'La version installée est plus récente que celle de cette publication.',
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
  value.modeLimit73=modeLimit73(s)
  if(value.modeLimit73!=='auto')value.autoInstall=false
  value.smartInstall=s.prefs.install72?.smartInstall===true&&(!r||
    r.active&&!r.downloadOnly&&!r.browserExtension72&&!r.repoTypeConflict&&typeOf(r)==='mod'&&
    (s.live?r.approved===true:r.approved!==false)&&!['manual','script','download'].includes(value.method))
  if(r?.browserExtension72||r?.repoTypeConflict){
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
  return !s.prefs.install72?.smartInstall&&!r.browserExtension72&&!['watch','extension'].includes(typeOf(r))&&
    !managed(r)&&(r.installAfter??s.prefs.installAfter)
}
export const guideRelease=r=>r?.releases.find(p=>p.tag===(r.installState?.tag||r.downloaded||r.tag)&&!p.withdrawn)
export function approvedCopy(s,r){
  const {method,modeLimit73}=installOptions(s,r)
  const approved=r.installState?.approvedMethod
  return modeLimit73==='auto'&&typeOf(r)==='mod'&&!r.browserExtension72&&!r.repoTypeConflict&&r.active&&r.approved!==false&&!r.downloadOnly&&simpleMethods.includes(approved)&&
    !r.installState.conflicts&&
    (method==='auto'||method===approved)&&!['manual','changed','error','conflict','reinstall','ambiguous','partial','probable'].includes(r.installState.state)
}
export function installCandidate(s,r){
  if(!approvedCopy(s,r)||!r.downloaded||r.downloadRecycled||r.downloaded===r.verifiedTag)return
  const p=r.releases.find(p=>p.tag===r.downloaded&&(!r.downloadedRelease||p.id===r.downloadedRelease))
  if((s.jobs||[]).some(j=>j.id===r.downloadedJob&&limit73(j.modeLimit73)!=='auto'))return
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
