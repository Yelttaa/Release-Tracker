import {typeOf,repoTypes,assetRoles,resolvedRoles,downloadOptions,cleanupAllowed,quarterHour} from './downloads73.js'
import {filesFor} from './assets.js'
import {escape as e,group,panel,btn,empty} from './ui.js'
import {icon} from './art.js'

const list=(choices,current)=>choices.map(([value,name])=>'<option value="'+e(value)+'"'+
  (value===current?' selected':'')+'>'+e(name)+'</option>').join('')
export function typeField(r){
  const type=typeOf(r)
  const origin=r.repoTypeManual?'Choix manuel':type==='unknown'?'Choix facultatif':'Détection automatique'
  return '<label class="row lockMode preference full"><span class="grow">Type de dépôt</span>'+
    '<span class="sub">'+origin+'</span><select data-repo-type="'+e(r.id)+'" aria-label="Type de dépôt">'+
    list(Object.entries(repoTypes),type)+'</select></label>'
}
export function assetEditor(r,p){
  const roles=resolvedRoles(r.assetPolicy,p)
  const fields=filesFor(p).map((a,i)=>{
    const role=roles.find(v=>v.file===a.file)?.role||(i?'variant':'primary')
    return '<label class="row lockMode preference full"><span class="grow">'+e(a.file)+'</span>'+
      '<select aria-label="Rôle de '+e(a.file)+'" data-asset-name="'+e(a.file)+'">'+
      list(Object.entries(assetRoles),role)+'</select></label>'
  }).join('')
  return '<form data-form="roles" data-id="'+e(r.id)+'" data-release="'+e(p.id)+'" data-tag="'+e(p.tag)+'">'+
    '<p class="muted space">Seuls le fichier principal et ses compléments obligatoires sont téléchargés automatiquement. '+
    'Si la liste change, le PC attendra ta validation.</p>'+panel(fields)+
    '<button class="primary wide space">Enregistrer les rôles</button>'+
    (r.assetPolicy?btn('clearRoles',icon('cross')+'Oublier les rôles','row red','',r.id):'')+'</form>'
}

const delayLabel=n=>n===quarterHour?'Après 15 min':n?'Après '+n+' h':'Jamais'
const boolLabel=enabled=>enabled?'Oui':'Non'
const hint=text=>'<p class="muted hint">'+text+'</p>'

export function downloadSheet(s,key){
  const r=key==='global'?null:s.repos.find(row=>row.id===key&&row.active&&typeOf(row)!=='watch')
  if(key!=='global'&&!r)return ['Téléchargements',empty('Dépôt indisponible')]
  const global=downloadOptions(s)
  const setting=(field,label)=>{
    const value=r?r.downloads73?.[field]:global[field]
    const cleanup=field==='cleanupHours'
    const name=cleanup?delayLabel:boolLabel
    const values=cleanup?[0,quarterHour,48]:[false,true]
    // Une ancienne durée personnalisée reste lisible et modifiable.
    if(cleanup&&value!=null&&!values.includes(value))values.push(value)
    const choices=values.map(n=>[String(n),name(n)])
    if(r)choices.unshift(['','Global · '+name(global[field]).toLowerCase()])
    return '<label class="row lockMode preference'+(r?' full':'')+'"><span class="grow">'+label+'</span>'+
      '<select aria-label="'+label+'" data-option="'+field+'" data-target="'+e(key)+'">'+
      list(choices,String(value??''))+'</select></label>'
  }
  return ['Téléchargements',
    (r?btn('repoInfo',icon('repo')+'<span class="grow">'+e(r.name)+'</span>'+icon('right',17),'row','',r.id):
      hint('Ces réglages s’appliquent aux dépôts sans choix personnalisé.'))+
    group('Nouvelles publications',panel(setting('autoDownload','Téléchargement automatique')+
      setting('allowBeta','Inclure les préversions'))+
      hint('Si plusieurs fichiers sont proposés, définis leurs rôles sur la fiche de la publication.'))+
    group('Sur le PC',panel(setting('openFolder','Ouvrir le dossier après transfert')+
      setting('deleteZip','Supprimer le ZIP après extraction')+
      setting('keepOld','Garder les versions précédentes sans les archiver'))+
      hint('Release Tracker déclare la version installée après vérification d’un fichier direct ou extraction complète. Une archive seule reste indiquée comme téléchargée. Aucun fichier n’est copié dans le jeu.'))+
    group('Dossiers temporaires',cleanupAllowed(r)?
      panel(setting('cleanupHours','Envoyer à la Corbeille'))+
        hint('À 15 min, les dossiers temporaires vont à la Corbeille, même vides. Les fichiers ajoutés ou modifiés peuvent être inclus selon le réglage du PC. Les dossiers ouverts attendent leur fermeture. Les extensions et destinations personnalisées restent exclues.'):
      hint('Ce dépôt est exclu du nettoyage automatique.'))]
}
