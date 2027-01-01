// Un seul calcul pour la PWA et la projection lue par Qt.
export const MAX_ACTIVE=100
export const MAX_TOTAL=MAX_ACTIVE*4
export const limitMessage='Limite de '+MAX_ACTIVE+' dépôts actifs atteinte.'
export const historyLimit='Limite de '+MAX_TOTAL+' dépôts actifs et inactifs atteinte.'
export const duplicateMessage='Ce dépôt est déjà surveillé.'
export const invalidAddress='Adresse GitHub invalide. Utilise https://github.com/auteur/dépôt.'
const safeErrors=new Set([limitMessage,historyLimit,duplicateMessage,invalidAddress,
  'Ce dépôt est hors suivi. Rétablis-le depuis la liste des dépôts.',
  'Dépôt privé ou inaccessible.','Dépôt introuvable.','Dépôt introuvable ou privé.',
  'Quota GitHub atteint.','GitHub temporairement indisponible.','Relais Cloudflare indisponible.',
  'Erreur de synchronisation.','Connexion Internet indisponible.','Relais indisponible',
  'Conflit de synchronisation. Choisis la version à conserver.','Publication indisponible',
  'Contrôle déjà demandé dans les 30 dernières minutes','Association nécessaire',
  'Code invalide, expiré ou déjà utilisé','Version incorrecte.','Profil plein','Requête trop grande',
  'Réglage déjà modifié, synchronise la fiche.','Type déjà modifié, synchronise la fiche.',
  'Dossier protégé.','Dossier non éligible ou déjà nettoyé.','Une demande est déjà en attente.',
  'Dépôt introuvable','Fichier indisponible','Web Push non configuré'])
for(const message of ['Accès GitHub non autorisé.', 'Dépôt déplacé, vérifie son adresse GitHub.',
  'Réponse GitHub invalide.', 'Catalogue modifié', 'Élément introuvable'])safeErrors.add(message)
export const publicError=text=>typeof text==='string'&&(safeErrors.has(text)||safeErrors.has(text+'.'))?text:''

const channel='alpha|beta|rc|test|dev|nightly|preview|pre[ -]?release'
const marker=new RegExp('(?:^|[. _-]|\\d)('+channel+')(?=\\d|[._+ -]|$)','i')
const suffix=new RegExp('^(v?\\d+(?:\\.\\d+){0,2})[ ._-]*('+channel+')[ ._-]*(\\d+(?:\\.\\d+)*)?(?=\\+|$)','i')
function parse(v){
  if(typeof v!=='string'||v.length>128)return null
  v=v.trim().replace(suffix,(_,base,stage,n)=>base+'-'+stage.toLowerCase().replace(/[ -]/g,'')+(n?'.'+n:''))
  const m=/^v?(0|[1-9]\d*)(?:\.(0|[1-9]\d*))?(?:\.(0|[1-9]\d*))?(?:-([\da-z-]+(?:\.[\da-z-]+)*))?(?:\+[\da-z-]+(?:\.[\da-z-]+)*)?$/i.exec(v||'')
  if(!m)return null
  return [m.slice(1,4).map(n=>BigInt(n||0)),m[4]?.replace(/^(alpha|beta|rc)(\d+)$/i,'$1.$2').split('.')||[]]
}
export function compare(a,b){
  if(!a||!b)return null
  if(a===b)return 0
  const x=parse(a),y=parse(b)
  if(!x||!y)return null
  for(let i=0;i<3;i++)if(x[0][i]!==y[0][i])return x[0][i]>y[0][i]?1:-1
  const p=x[1],q=y[1]
  if(!p.length||!q.length)return Math.sign(q.length-p.length)
  for(let i=0;i<Math.min(p.length,q.length);i++){
    if(p[i]===q[i])continue
    const a=/^\d+$/.test(p[i]),b=/^\d+$/.test(q[i])
    if(a!==b)return a?-1:1
    if(a&&BigInt(p[i])===BigInt(q[i]))continue
    return (a?BigInt(p[i])>BigInt(q[i]):p[i]>q[i])?1:-1
  }
  return Math.sign(p.length-q.length)
}
export const preview=p=>!!p.beta||!!p.prerelease||!!parse(p.tag)?.[1].length||
  (typeof p.tag==='string'&&marker.test(p.tag.split('+',1)[0]))
export function canAdvance(r,p){
  const local=r.local||r.downloaded
  if(!local)return true
  const difference=compare(p.tag,local)
  // Les étiquettes non ordonnables ne prouvent jamais une progression.
  return difference===1
}
export function installation(r){
  if(r.localOrigin==='download'&&r.local)return 'Déclarée après téléchargement'
  if(r.local)return 'Déclarée'
  return 'Non renseignée'
}
export function versions(r){
  const releases=(r.releases||[]).filter(p=>!p.withdrawn)
  const stable=releases.find(p=>!preview(p)),beta=releases.find(preview)
  const preferBeta=beta&&r.followBeta&&(compare(beta.tag,stable?.tag)===1||
    (compare(beta.tag,stable?.tag)===null&&releases[0]===beta))
  const candidate=preferBeta?beta:stable||beta
  const tag=candidate?.tag??null
  const installedPreview=!!r.local&&preview(releases.find(p=>p.tag===r.local)||{tag:r.local})
  const difference=compare(tag,r.local||r.downloaded)
  const sourceStatus=({pending:'Synchronisation en cours',inaccessible:'Dépôt inaccessible',
    error:'Erreur de récupération',quota:'Quota GitHub atteint',tags:'Tags uniquement',
    full:'Profil plein',empty:'Aucune publication'})[r.fetchStatus]||(r.failed?'Dépôt inaccessible':!tag?'Aucune publication':'')
  const update=!!(r.active&&!sourceStatus&&tag&&tag!==r.ignore&&difference===1&&
    (candidate!==beta||r.followBeta))
  const status=!r.active?'Hors suivi':sourceStatus||
    (update?(candidate===beta?'Nouvelle préversion disponible':'Mise à jour stable disponible'):
    r.local&&difference===0?(installedPreview?'À jour (préversion)':'À jour (stable)'):
    installedPreview?'Préversion installée':r.local&&difference===-1?'Version locale plus récente':
    r.local&&difference===null?'Version inconnue':r.local?'Installée':
    r.downloaded?(r.extracted!==false&&r.downloadedAt?'Extraite':'Téléchargée'):
    candidate===beta?'Préversion disponible':'Version inconnue')
  return {stable:stable?.tag,beta:beta?.tag,tag,publishedAt:candidate?.at??null,
    installedPreview,sourceStatus,update,status,installation:installation(r)}
}
export function counts(s){
  const a=s.repos.filter(r=>r.active)
  return {tracked:a.length,stars:a.filter(r=>r.star).length,installed:a.filter(r=>r.local).length,
    updates:a.filter(r=>versions(r).update).length,downloads:s.jobs.filter(j=>j.state==='done').length+(s.transfers71||[]).length,
    failed:a.filter(r=>r.failed).length,active:s.jobs.filter(j=>!['error','done','cancelled'].includes(j.state)).length,
    pending:s.commands.filter(c=>c.kind==='download').length+s.jobs.filter(j=>j.state==='queued').length,
    releases:a.reduce((n,r)=>n+r.releases.length,0)}
}

// Les jours de contrôle sont bornés en UTC. Une absence de mesures reste inconnue.
export function statistics(s,days,now=Date.now()){
  const start=new Date(now-(days-1)*86400000).toISOString().slice(0,10)
  let attempts=0,errors=0
  const top=[]
  for(const r of s.repos.filter(r=>r.active)){
    let n=0,measured=false
    for(const [date,v] of Object.entries(r.days||{})){
      if(date<start)continue
      attempts+=v[0];errors+=v[1];n+=v[2];measured=true
    }
    if(measured)top.push([n,r.name])
  }
  top.sort((a,b)=>b[0]-a[0]||a[1].localeCompare(b[1],'fr'))
  const from=Date.parse(start+'T00:00:00Z')
  const done=[...(s.transfers71||[]),...s.jobs.filter(j=>j.state==='done')]
    .filter(j=>(j.completedAt||j.at)>=from)
  const size=j=>j.total||Math.round((s.repos.flatMap(r=>r.releases).find(p=>p.id===j.release)?.size||0)*1048576)
  return {success:attempts?(100*(attempts-errors)/attempts).toFixed(2).replace('.',',')+' %':'—',
    top:top.slice(0,5),downloads:done.length,bytes:done.reduce((sum,j)=>sum+size(j),0)}
}
export function timeline(s){
  const imported=(s.transfers71||[]).map(j=>({at:j.at,icon:'download',source:j.source,
    text:'Téléchargement Windows · '+(s.repos.find(r=>r.id===j.source)?.name||'Archive')+' '+j.tag}))
  return [...s.activity,...imported].sort((a,b)=>b.at-a.at)
}
