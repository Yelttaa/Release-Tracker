import {approvedCopy,installOptions,installCandidate,status72,methods,reasons,installLabels,guideRelease} from './install72.js'
import {escape as e,group,panel,btn,empty,short,clock} from './ui.js'
import {icon,avatar} from './art.js'

const flags={
  autoDownload:'Téléchargement automatique',autoInstall:'Installation automatique',allowBeta:'Autoriser les préversions',
  deferGame:'Attendre la fermeture du jeu',preserveConfig:'Préserver mes configurations',backup:'Sauvegarder avant installation',
  keepOld:'Conserver les anciennes versions',openFolder:'Ouvrir le dossier après transfert',
  deleteZip:'Supprimer le ZIP après extraction',notify:'Notifications d’installation'
}
const warnings=['error','conflict','changed','manual']
const waiting=(s,r)=>s.installRequests?.find(c=>c.target===r.id)
const summary=(s,r)=>{
  const c=waiting(s,r),stage=status72(r)
  if(c&&!['installing','game'].includes(stage)){
    const name={verify:'Vérification',analyze:'Analyse du guide',install:'Installation'}[c.kind]
    return name+(s.pc?' en attente':' · PC hors ligne')
  }
  if(r.downloadRecycled&&['ready','downloaded','extracted'].includes(stage))return 'Dossier mis à la corbeille'
  return installLabels[stage]+(stage==='installing'&&r.installState.progress!=null?' · '+r.installState.progress+' %':'')
}
export function installLink(s,r,compact=false){
  const warning=warnings.includes(status72(r))
  const head=compact?'Installation':r.name
  const badge=compact?icon(warning?'warning':'box'):avatar(r)
  return btn('installation',badge+'<span class="grow"><strong>'+e(head)+'</strong><span class="sub">'+
    e(summary(s,r))+'</span></span>'+icon('right',17),'row installLink'+(warning?' attention':''),'',r.id)
}
export function installationQueue(s){
  const rows=s.repos.filter(r=>r.active&&(waiting(s,r)||r.installState&&!['none','verified','restored','declared'].includes(status72(r))))
  const rank=r=>waiting(s,r)?0:warnings.includes(status72(r))?1:2
  return rows.length?group('Installations',panel(rows.sort((a,b)=>rank(a)-rank(b)).map(r=>installLink(s,r)).join(''))):''
}
const field=(label,value)=>'<div class="row"><span class="grow">'+label+'</span><strong>'+e(value)+'</strong></div>'
const action=(kind,id,mark,name,cls='row')=>btn(kind,icon(mark,19)+e(name),cls,'',id)
function options(s,r){
  const policy=installOptions(s,r)
  const inherited=installOptions(s)
  const raw=(r||s.prefs).install72||{}
  const canInstall=!r||approvedCopy(s,r)
  const select=(key,label)=>{
    const method=key==='method'
    const choices=method?Object.entries(methods):[['true','Oui'],['false','Non']]
    const current=r?String(raw[key]??''):String(policy[key])
    if(r)choices.unshift(['','Global · '+(method?methods[inherited.method]:inherited[key]?'oui':'non')])
    const options=choices.map(([value,name])=>{
      const inaccessible=method&&['custom','multi'].includes(value)&&value!==r?.installState?.approvedMethod
      const locked=key==='autoInstall'&&value==='true'&&!canInstall
      return '<option value="'+value+'"'+(inaccessible||locked?' disabled':'')+(current===value?' selected':'')+'>'+e(name)+'</option>'
    }).join('')
    return '<label class="row lockMode installOption'+(method?' method':'')+'"><span class="grow">'+label+
      '</span><select data-option="'+key+'" data-target="'+e(r?.id||'global')+'" aria-label="'+label+'">'+options+'</select></label>'
  }
  const rows=(...keys)=>keys.map(k=>select(k,flags[k])).join('')
  const guard=r&&!canInstall?'Valide la méthode sur Windows avant toute installation automatique.':
    'Seules les copies validées sur Windows peuvent être automatisées. Les scripts restent manuels.'
  return group('Méthode',panel(select('method','Destination')+rows('autoDownload','autoInstall','allowBeta'))+
    '<p class="muted installHelp">'+guard+' Les chemins personnalisés restent sur ton PC.</p>')+
    group('Protection des fichiers',panel(rows('deferGame','preserveConfig','backup','keepOld'))+
      '<p class="muted installHelp">Un conflit ou un changement du guide suspend l’installation. Le dernier point de secours est obligatoire. Sans préservation des réglages, un changement de configuration exige une comparaison sur le PC.</p>')+
    group('Après le transfert',panel(rows('openFolder','deleteZip','notify')))
}
export function installSheet(s,id,offline){
  if(id==='global')return ['Gestion des installations',
    '<p class="muted space">Ces réglages s’appliquent aux dépôts qui utilisent les valeurs globales.</p>'+options(s)]
  const r=s.repos.find(r=>r.id===id&&r.active)
  if(!r)return ['Installation',empty('Dépôt hors suivi')]
  const data=r.installState||{}
  const candidate=installCandidate(s,r)
  const p=guideRelease(r)
  const pending=waiting(s,r)
  const stage=status72(r)
  const color=warnings.includes(stage)?' attention':''
  const confidence={low:'Faible',medium:'Moyenne',high:'Élevée'}[data.confidence]
  const canRequest=r.approved!==false&&!r.downloadOnly
  const help=!canRequest?'Autorise ce dépôt dans Windows pour y vérifier les fichiers.':
    pending?'Demande du '+short(pending.at)+' à '+clock(pending.at)+(s.pc?'':' · reprise à la reconnexion du PC'):''
  const version=stage==='declared'?r.local:data.tag||r.downloaded||r.tag
  const header='<div class="row sheet-head">'+avatar(r)+'<span class="grow"><strong>'+e(r.name)+'</strong>'+
    '<span class="sub">'+(version?e(version)+' · ':'')+(offline?'Dernier état connu':s.pc?'PC connecté':'PC hors ligne')+'</span></span></div>'
  const status='<div class="installState'+color+'" role="status"><strong>'+icon(warnings.includes(stage)?'warning':'box')+
    e(summary(s,r))+'</strong>'+(stage==='installing'?'<progress aria-label="Installation" max="100" value="'+(data.progress??0)+'"></progress>':'')+
    (data.reason&&reasons[data.reason]?'<p>'+e(reasons[data.reason])+'</p>':'')+
    (data.conflicts?'<p>'+data.conflicts+' conflit'+(data.conflicts>1?'s':'')+' à examiner sur ton PC.</p>':'')+
    (help?'<p>'+e(help)+'</p>':'')+'</div>'
  const run=canRequest&&!pending
  const copy=r.downloadRecycled&&r.releases.find(v=>v.id===r.downloadedRelease&&!v.withdrawn&&v.file)
  const install=run&&candidate?action('installRequest',id,'download','Installer '+candidate.tag+' sur le PC','primary wide space installNow'):
    run&&copy?action('detail',copy.id,'download','Télécharger à nouveau'):''
  const instructions=r.translate!==false?p?.notes?.filter(([category])=>/install|avert|incomp|important|dépend/i.test(category)):[]
  const guide=instructions?.length?'<div class="notes installGuide">'+instructions.map(([category,...lines])=>
    '<h3>'+icon(/install/i.test(category)?'box':'warning',17)+e(category)+'</h3><ul>'+
    lines.map(line=>'<li>'+e(line)+'</li>').join('')+'</ul>').join('')+'</div>':''
  const detail=panel(
    (data.method?field('Méthode suggérée',methods[data.method]):'')+
    (confidence?field('Confiance',confidence):'')+
    field('Autorisation Windows',methods[data.approvedMethod]||'À valider')+
    (p?action('detail',p.id,'repo',guide?'Notes complètes et texte original':'Consulter les notes et instructions'):'')+
    (run?action('installAnalyze',id,'refresh','Analyser le guide')+action('installVerify',id,'shield','Vérifier les fichiers'):''))
  const saved=data.backups!=null||data.bytes!=null?group('Sauvegardes sur le PC',panel(
    (data.backups!=null?field('Copies disponibles',String(data.backups)):'')+
    (data.bytes!=null?field('Espace occupé',(data.bytes/1048576).toLocaleString('fr-FR',{maximumFractionDigits:2})+' Mo'):'')
  )):''
  return ['Installation',header+status+install+group('Guide et vérification',detail+guide)+saved+options(s,r)+
    action('repoInfo',id,'repo','Fiche du dépôt')]
}
