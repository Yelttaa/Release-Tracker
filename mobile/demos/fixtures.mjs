// Catalogue de démonstration autonome. Aucune lecture des paramètres Windows.
const catalogue = [
  ['Orbite', 'v2.3.1', 'v2.4.0', 8, 65.3, 'orbit'],
  ['Prisme', 'v1.7.2', 'v1.8.0', 42, 18.6, 'prism'],
  ['Onde', 'v3.2.0', 'v3.2.0', 125, 9.2, 'wave'],
  ['Atlas', 'v4.0.1', 'v4.1.0', 270, 42.8, 'mountain'],
  ['Lumen', null, 'v1.0.0-beta.2', 530, 0, 'sun'],
  ['Rivage', 'v2.0.6', 'v2.0.6', 800, 22.8, 'wave'],
  ['Quartz', 'v1.7.4', 'v1.7.4', 1270, 3.4, 'prism'],
  ['Mistral', 'v2.2.0', 'v2.2.0', 1500, 71.2, 'mountain'],
  ['Équinoxe', null, 'v0.9.4', 2250, 14.6, 'sun'],
  ['Cobalt', 'v1.6.1', 'v1.6.1', 2900, 30, 'orbit'],
  ['Aube', 'v3.0.0', 'v3.0.0', 3200, 8.6, 'sun'],
  ['Delta', null, 'v4.6.2', 4320, 0, 'mountain'],
  ['Iris', 'v2.1.4', 'v2.1.4', 4560, 7.3, 'prism'],
  ['Boreal', 'v1.3.0', 'v1.3.0', 5500, 5.2, 'orbit'],
  ['Halo', 'v2.0.4', 'v2.0.4', 7100, 36, 'wave']
]
const original = [
  'Multiple profiles can now share shortcuts. Search also finds archived items.\nFixed the settings menu closing when selecting a profile.\nPreviews only load when visible.\nClose the previous version before replacing files.',
  'Compare two palettes side by side. Custom colors persist after restart.'
]
const changes = [
  [['Nouveautés', 'Plusieurs profils peuvent désormais partager les mêmes raccourcis.', 'La recherche retrouve aussi les éléments archivés.'],
   ['Corrections', 'Le menu des réglages ne se ferme plus lors du choix d’un profil.'],
   ['Performances', 'Les aperçus sont chargés uniquement lorsqu’ils deviennent visibles.'],
   ['Installation', 'Fermez la version précédente avant de remplacer les fichiers.']],
  [['Nouveautés', 'Un sélecteur permet de comparer deux palettes côte à côte.'],
   ['Corrections', 'Les couleurs personnalisées sont conservées après un redémarrage.']],
  [['Performances', 'Le rendu de la forme d’onde utilise moins de mémoire sur les longues pistes.'],
   ['Corrections', 'Les repères retrouvent leur position après la réouverture d’une session.']],
  [['Nouveautés', 'Les cartes enregistrées sont consultables hors connexion.'],
   ['Installation', 'Conservez votre dossier de cartes lors de la mise à jour.']]
]
export function initial(now) {
  const repos = catalogue.map(([name, local, tag, age, size, art],i) => {
    const id = 'r'+i
    const slug = name.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase()
    const before = local && local!==tag ? local : ['v2.3.1','v1.7.2','v3.1.8','v4.0.1','v1.0.0-beta.1'][i]
    return {id,name,local,tag,art,owner:'studio-demo',slug,active:true,star:i!==14,
      repoType:['mod','mod','mod','mod','unknown','extension','windows','tools','other','watch'][i]||'unknown',repoTypeManual:false,
      releases:[{id:'p'+i,tag,at:now-age*60000,beta:tag.includes('beta'),size,
        original:original[i],file:size ? slug+'-'+tag+'.zip' : null,notes:changes[i]||[],read:i>2},
        ...(before?[{id:'h'+i,tag:before,at:now-(age+9200)*60000,read:true,notes:[],beta:before.includes('beta')}]:[])]}
  })
  repos[0].installState={state:'update',tag:repos[0].tag,method:'plugins',approvedMethod:'plugins',confidence:'high',reason:'guide',backups:1,bytes:4718592}
  repos[1].installState={state:'manual',tag:repos[1].tag,method:'script',reason:'script',confidence:'high'}
  repos[2].installState={state:'ready',tag:repos[2].tag,method:'mods',approvedMethod:'mods',reason:'archive',confidence:'medium'}
  repos[3].installState={state:'conflict',tag:repos[3].tag,method:'mods',reason:'modified',conflicts:2}
  const variants=['chrome','firefox','edge'].map((browser,i)=>({asset:i+505,file:'rivage-'+browser+'.zip',size:22.8}))
  Object.assign(repos[5].releases[0],variants[0],{archives:variants})
  return {repos, pc:true, last:now-5*60000, next:now+25*60000,
    activity:[{text:'Vérification terminée',at:now-5*60000,icon:'check'},
      {text:'Orbite v2.4.0 disponible',at:now-8*60000,icon:'box'},
      {text:'Onde v3.2.0 extrait sur le PC',at:now-55*60000,icon:'download'}],
    prefs:{alerts:true,quiet:false,start:'22:00',end:'07:00',sync:true,color:'menthe'},
    jobs:[{id:'t0',release:'p2',extracted:true,removed:true,verified:true,state:'done',percent:100,at:now-55*60000,cleanupAt:now+47*3600000}],
    commands:[],reminders:[],checked:0,notices:[]}
}
