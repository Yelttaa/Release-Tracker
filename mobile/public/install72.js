// Vocabulaire fermé partagé par la PWA et le relais. Une méthode n’est jamais
// un chemin. Seul Windows connaît la racine, les règles et les fichiers.
import {preview} from './versions.js'

export const methods={
  auto:'Automatique · Guide GitHub',mods:'mods',plugins:'bin\\plugins',scripts:'bin\\scripts',
  custom:'Dossier personnalisé',multi:'Plusieurs destinations',script:'Installation assistée par script',
  download:'Téléchargement uniquement',manual:'Installation manuelle'
}
export const defaults={
  method:'auto',autoDownload:false,autoInstall:false,allowBeta:false,preserveConfig:true,
  backup:true,openFolder:true,deleteZip:true,keepOld:true,notify:true,deferGame:true
}
export const installLabels={
  none:'Non installé',downloaded:'Téléchargé',extracted:'Extrait',ready:'Prêt à installer',
  pending:'Installation en attente',game:'En attente de fermeture du jeu',manual:'Installation manuelle nécessaire',
  verified:'Installé et vérifié',declared:'Installé manuellement',update:'Mise à jour disponible',
  conflict:'Conflit détecté',error:'Installation échouée',changed:'Méthode d’installation modifiée',
  restored:'Version précédente restaurée',installing:'Installation en cours'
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
  path:'Vérifie les chemins autorisés sur ton PC.',rules:'Les règles de copie sont à vérifier sur ton PC.',none:''
}
export const simpleMethods=['mods','plugins','scripts','custom','multi']
export function installOptions(s,r){
  return {...defaults,deleteZip:!s.prefs.keepZip,...s.prefs.install72,...r?.install72}
}
export const managed=r=>!!(r.installState||r.install72?.method||r.install72?.autoInstall)
export function declareExtraction(s,r){
  // Les options de transfert seules n’annulent pas les déclarations de la V7.1.
  return !managed(r)&&(r.installAfter??s.prefs.installAfter)
}
export const guideRelease=r=>r?.releases.find(p=>p.tag===(r.installState?.tag||r.downloaded||r.tag)&&!p.withdrawn)
export function approvedCopy(s,r){
  const {method}=installOptions(s,r)
  const approved=r.installState?.approvedMethod
  return r.active&&r.approved!==false&&!r.downloadOnly&&simpleMethods.includes(approved)&&
    !r.installState.conflicts&&
    (method==='auto'||method===approved)&&!['manual','changed','error','conflict'].includes(r.installState.state)
}
export function installCandidate(s,r){
  if(!approvedCopy(s,r)||!r.downloaded||r.downloadRecycled||r.downloaded===r.verifiedTag)return
  const p=r.releases.find(p=>p.tag===r.downloaded&&(!r.downloadedRelease||p.id===r.downloadedRelease))
  if(!p||p.withdrawn||p.labOnly||p.missing||r.ignore===p.tag||preview(p)&&!installOptions(s,r).allowBeta)return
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
