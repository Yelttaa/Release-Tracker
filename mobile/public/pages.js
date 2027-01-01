import {appVersion} from './build.js'
import {translationBlock,translationForm,diagnostics} from './translation-view.js'
import {downloadSheet,typeField,assetEditor} from './downloads-view.js'
import {repoTypes,typeOf,selectedAssets,downloadOptions,cleanupAllowed,canRequestCleanup} from './downloads73.js'
import {availableFiles,format,isArchive} from './assets.js'
import {versions,compare,counts,installation,statistics,preview,MAX_ACTIVE} from './versions.js'
import {icon,avatar} from './art.js'
import {escape as e,btn,clock,short,requestDay,dayLabel,hasUpdate,releases,findRelease,unread,group,panel,empty,title,activity,releaseRow,pcLabel,pcButton,urlFor,feedback} from './ui.js'

const field=(label,value)=>`<div class="row"><span class="grow">${label}</span><strong>${e(value||'—')}</strong></div>`
const action=(kind,id,mark,name,cls='secondary')=>btn(kind,icon(mark,19)+name,cls,'',id)
const choice=(name,selected,values)=>'<div class="choices">'+values.map(([k,label])=>btn(name,label,k===selected?'chip chosen':'chip','',k)).join('')+'</div>'
const toggle=(label,kind,checked,id,mark)=>`<button role="switch" aria-checked="${checked}" data-action="${kind}" data-id="${e(id)}" class="row switch">${icon(mark)}<span class="grow">${label}</span><i></i></button>`
const linkRow=(name,kind,mark)=>btn(kind,icon(mark)+'<span class="grow">'+name+'</span>'+icon('right',17),'row')
const amount=n=>n>0&&n<1/1024?Math.max(1,Math.round(n*1048576))+' o':
  n>0&&n<.1?(1024*n).toLocaleString('fr-FR',{maximumFractionDigits:1})+' ko':
  n.toLocaleString('fr-FR',{maximumFractionDigits:1})+' Mo'
const date=t=>short(t)+' à '+clock(t)
const requested=t=>requestDay(t)+' à '+clock(t)
const waitingForPC='En attente de connexion du PC'
export const withdrawable=s=>s.commands.filter(c=>c.kind==='download'&&!c.sent).map(c=>c.id)
const unavailable=j=>j.state==='error'&&j.issue==='unavailable'
const jobLabel=j=>unavailable(j)?'Fichier indisponible':j.recycled?'Dossier mis à la Corbeille':j.state==='done'&&(j.fileOnly||j.zipOnly)?format(j.file)+' vérifié':states[j.state]
const fileLabel=a=>'<span class="asset-kind">'+e(format(a.file))+'</span><span class="grow">'+e(a.file)+'</span><span class="asset-size">'+amount(a.size)+'</span>'
function filePicker(options,r,p,queue){
  if(!options.length)return ''
  if(options.length===1)return '<div class="file">'+fileLabel(options[0])+'</div>'
  let first=true
  const chosen=r.assetPolicy?selectedAssets(r,p):null
  return '<fieldset class="assets"><legend>Choisir les fichiers</legend>'+options.map(a=>{
    const state=a.pending?(queue?waitingForPC:'Demande en attente'):a.job?jobLabel(a.job):''
    const select=!state&&(chosen?chosen.some(v=>v.asset===a.asset):first)
    if(select)first=false
    const input=state?'':'<input type="checkbox" name="asset" value="'+a.asset+'"'+(select?' checked':'')+'>'
    return '<label class="file">'+input+fileLabel(a)+'</label>'+
      (state?'<div class="asset-state">'+e(state)+(a.job?.state==='done'&&!a.pending?
        action('again',String(a.asset),'download','Télécharger à nouveau','row'):'')+'</div>':'')
  }).join('')+'</fieldset>'
}
const active=j=>!['done','cancelled','error'].includes(j.state)
const states={error:'Échec',queued:'En attente',running:'Téléchargement',checking:'Vérification',extracting:'Extraction en cours',paused:'En pause',done:'Extraction terminée',cancelled:'Annulé'}
function statusBadge(r,v){
  const level=!r.active?'neutral':r.fetchStatus==='quota'?'warning':
    r.failed||['error','inaccessible','full'].includes(r.fetchStatus)?'error':
    /préversion/i.test(v.status)?'preview':v.update||r.fetchStatus==='pending'?'info':
    /^(À jour|Installée|Téléchargée|Extraite)/.test(v.status)?'success':'neutral'
  return '<span class="repo-state" data-level="'+level+'">'+
    (level==='error'?icon('error',15):level==='warning'?icon('warning',15):level==='info'?icon('info',15):level==='success'?icon('check',15):'')+
    '<span>'+e(v.status)+'</span></span>'
}
function versionLine(r,v){
  if(!r.active)return statusBadge(r,v)
  const current=r.local||r.downloaded
  const date=v.publishedAt?' · '+short(v.publishedAt):''
  const local=current?(r.local?'Installée':'Téléchargée')+' · '+e(current)+(v.tag===current?date:''):''
  const label=v.tag===v.beta?'Préversion':v.tag===v.stable?'Dernière stable':'Disponible'
  const remote=v.tag&&v.tag!==current?label+' · '+e(v.tag)+date:''
  return (local?'<span class="sub">'+local+'</span>':'')+(remote?'<span class="sub">'+remote+'</span>':'')+statusBadge(r,v)
}
export function repoList(s,filter,query,type=''){
  const search=query.trim().toLowerCase()
  const list=s.repos.filter(r=>(!type||type===typeOf(r))&&(filter==='off'?!r.active:filter==='fav'?r.star&&r.active:r.active)&&
    (!search||(r.name+' '+r.owner+'/'+r.slug+' '+(r.category||'')).toLowerCase().includes(search)))
  const body=list.map(r=>{
    const v=versions(r)
    if(filter==='updates'&&!v.update)return ''
    return `<div class="row source">${btn('repoInfo',avatar(r)+'<span class="grow"><strong>'+e(r.name)+'</strong>'+
      versionLine(r,v)+'</span>','profile','',r.id)}
      ${btn('star',icon('star',21,r.star),'round '+(r.star?'gold':''),r.star?'Retirer des favoris':'Ajouter aux favoris',r.id)}</div>`
  }).join('')
  return body?panel(body):empty('Aucun dépôt à afficher','repo')
}
export function repos(s,f,q,type=''){
  const scope=s.repos.filter(r=>!type||type===typeOf(r))
  const counts=[r=>r.active,r=>r.active&&r.star,hasUpdate,r=>!r.active].map(fn=>scope.filter(fn).length)
  const options=Object.entries(repoTypes).map(([v,name])=>'<option value="'+v+'"'+(type===v?' selected':'')+'>'+e(name)+'</option>').join('')
  return title('Dépôts',btn('add',icon('plus',23),'fab','Ajouter un dépôt'))+
    '<div class="find"><label class="search">'+icon('search')+'<input id="query" autocomplete="off" type="search" placeholder="Rechercher" aria-label="Rechercher" value="'+e(q)+'"></label>'+
    '<select aria-label="Filtrer par type de dépôt" id="repo-filter"><option value="">Tous les types</option>'+options+'</select></div>'+
    choice('filter',f,[['all','Suivis'],['fav','Favoris'],['updates','Mises à jour'],['off','Retirés']].map(([key,label],i)=>[key,label+'<span class="total">'+counts[i]+'</span>']))+
    '<div id="results">'+repoList(s,f,q,type)+'</div>'
}
export function alerts(s,f,q='',source='',limit=60){
  const search=q.trim().toLowerCase()
  const list=releases(s).filter(({p,r})=>!p.dismissed&&(!source||source===r.id)&&
    (f==='all'||(f==='new'?!p.read:preview(p)))&&
    (!search||[r.name,p.tag,p.original||'',...(p.notes||[]).flat()].join(' ').toLowerCase().includes(search)))
  const days=new Map()
  for(const entry of list.slice(0,limit)){
    const day=dayLabel(entry.p.at)
    if(!days.has(day))days.set(day,[])
    days.get(day).push(entry)
  }
  const opts=s.repos.filter(r=>r.active).map(r=>'<option value="'+e(r.id)+'" '+(r.id===source?'selected':'')+'>'+e(r.name)+'</option>').join('')
  return title('Notifications',btn('readAll',icon('check',22),'fab','Tout marquer comme lu'))+
    '<div class="find"><label class="search">'+icon('search')+'<input type="search" id="alerts-query" placeholder="Rechercher" aria-label="Rechercher une notification" value="'+e(q)+'"></label>'+
    '<select aria-label="Filtrer par dépôt" id="source"><option value="">Tous les dépôts</option>'+opts+'</select></div>'+
    choice('alerts',f,[['all','Toutes'],['new','Non lues · '+unread(s)],['beta','Préversions']])+
    ([...days].map(([day,entries])=>'<section class="day"><h2>'+day+'</h2>'+panel(entries.map(v=>
      '<div class="swipe"><div class="tools">'+action('toggleRead',v.p.id,'bell',v.p.read?'Non lue':'Lue','')+
      action('dismiss',v.p.id,'trash','Supprimer','erase')+'</div>'+releaseRow(v,true)+'</div>').join(''))+'</section>').join('')||empty('Aucune alerte ici','bell'))+
    (list.length>limit?btn('moreAlerts','Afficher la suite · '+(list.length-limit)+' restantes','secondary wide space'):'')
}
export function cleanupLabel(at,now=Date.now()){
  const seconds=Math.ceil((at-now)/1000)
  if(seconds<=0)return 'Nettoyage en attente du PC'
  const hours=Math.floor(seconds/3600),mins=Math.floor(seconds/60)%60
  return 'Nettoyage dans '+(hours?hours+' h ':'')+mins+' min '+String(seconds%60).padStart(2,'0')+' s'
}
const cleanupLabels={
  locked:'Nettoyage en attente de fermeture du fichier',
  pinned:'Dossier protégé · toujours conserver',
  disabled:'Nettoyage désactivé sur le PC',
  extension:'Dossier protégé · extension de navigateur',
  personal:'Dossier protégé · fichier ajouté',
  modified:'Dossier protégé · fichier modifié',
  location:'Dossier protégé · emplacement non temporaire',
  unverified:'Dossier protégé · origine ou contenu non vérifié',
  associated:'Dossier protégé · dossier associé à une installation',
  source:'Dossier protégé · dépôt non admissible',
  pending:'Nettoyage en cours de vérification',
  manual:'Nettoyage automatique désactivé pour ce dossier',
  failed:'Échec du nettoyage · déplacement à la Corbeille impossible',
  unavailable:'Échec du nettoyage · Corbeille Windows indisponible',
  missing:'Dossier introuvable sur le PC',
  uncertain:'Dossier protégé · mise à la Corbeille interrompue'
}
function retention(s,r,j){
  if(j.state!=='done'||!j.verified||j.recycled)return ''
  const eligible=r.active&&cleanupAllowed(r)
  const status=eligible?j.cleanupStatus:r.browserExtension72||r.repoType==='extension'?'extension':'source'
  const pending=s.retention72?.find(c=>c.target===j.id)
  const due=(!status||status==='scheduled')&&Number.isSafeInteger(j.cleanupAt)&&j.cleanupAt>0
  const level=['failed','unavailable'].includes(status)?'error':
    ['locked','personal','modified','unverified','uncertain','missing'].includes(status)?'warning':'neutral'
  const label=Object.hasOwn(cleanupLabels,status)?cleanupLabels[status]:
    j.cleanupAt===0?'Dossier conservé sur le PC':'État du nettoyage en attente du PC'
  const note=due?icon('clock',18)+'<span data-cleanup="'+j.cleanupAt+'">'+cleanupLabel(j.cleanupAt)+'</span>':feedback(label,level)
  const control=(value,kind,mark,text)=>eligible&&canRequestCleanup(j,value)?action(kind,j.id,mark,text,'retention-action'):''
  const actions=control('clean','cleanFolder','trash','Nettoyer maintenant')+
    control('keep','keepFolder','folder','Toujours conserver')+
    control('delay','delayFolder','clock','Reporter de 24 h')
  const requested=pending&&(pending.value==='clean'?'Nettoyage':pending.value==='keep'?'Conservation':'Report')
  return '<div class="retention"><div class="cleanup-state">'+note+'</div>'+
    (pending?'<p class="sub">'+requested+' en attente de confirmation sur le PC</p>':
      actions?'<div class="retention-actions">'+actions+'</div>':'')+'</div>'
}
function alternatives(s,r,j){
  if(!r.active||r.approved===false||typeOf(r)==='watch')return []
  return r.releases.filter(p=>p.id!==j.release&&p.tag!==r.ignore&&!p.withdrawn&&!p.missing&&!p.labOnly&&
    availableFiles(s,p).some(a=>!a.pending&&(!a.job||a.job.state==='done')))
}
function unavailableMessage(s,r,j){
  return '<p class="missing-file">'+feedback('Le fichier demandé n’est plus disponible sur GitHub.','error')+'</p>'+
    (alternatives(s,r,j).length?action('alternatives',j.id,'box','Choisir une autre version','secondary wide'):
      '<p class="sub">Aucune autre version à télécharger pour le moment.</p>')
}
function jobCard(s,j,offline,position){
  const r=s.repos.find(v=>v.releases.some(p=>p.id===j.release))
  const p=r?.releases.find(v=>v.id===j.release)
  if(!p)return ''
  const running=j.state==='running'&&s.pc&&!offline
  const pause=['queued','running','paused'].includes(j.state)
  const control=(name,mark,label)=>btn(name,icon(mark,18),'round control',label,j.id)
  const size=j.total?j.total/1048576:p.size||0
  const mb=s.demo?j.percent/100*size:(j.bytes||0)/1048576
  const speed=s.demo?3.2:(j.speed||0)/1048576
  const remaining=speed?Math.max(0,Math.ceil((size-mb)/speed)):null
  const stale=(offline||!s.pc)&&active(j)
  const pct=j.state==='extracting'?Math.floor(j.extraction||0):Math.floor(j.percent)
  const status=stale?'Dernier état connu':jobLabel(j)+(j.state==='queued'?' · nº '+position:'')
  return `<article class="job"><div class="row">${btn('jobInfo',avatar(r)+'<span class="grow"><strong>'+e(r.name)+'</strong><span class="sub">'+e(j.tag||p.tag)+' · '+e(j.file||p.file)+(size?' · '+amount(size):'')+'</span></span>'+icon('right',14),'profile','Détails du transfert · '+r.name,j.id)}
    ${pause?j.state==='paused'?control('resume','play','Reprendre'):control('pause','pause','Mettre en pause'):''}
    ${active(j)&&j.state!=='extracting'?control('cancel','cross','Annuler le transfert'):''}</div>
    <div class="split">${feedback(status,stale?'warning':j.state==='error'?'error':j.recycled||['queued','paused','cancelled'].includes(j.state)?'neutral':j.state==='done'?'success':'info')}<b>${active(j)?pct+' %':date(j.at)}</b></div>
    ${active(j)?'<progress aria-label="Progression" value="'+pct+'" max="100"></progress><div class="split"><span>'+amount(mb)+' sur '+amount(size)+'</span>'+(running&&speed?'<span>'+amount(speed)+'/s · '+(remaining>=60?Math.ceil(remaining/60)+' min':remaining+' s')+'</span>':'')+'</div>':''}
    ${stale?'<p class="sub">'+states[j.state]+' · '+date(j.at)+'</p>':''}
    ${unavailable(j)?unavailableMessage(s,r,j):j.error?'<p class="red">'+feedback('Échec du transfert ou de la vérification.','error')+'</p>'+action('retry',j.id,'refresh','Réessayer','secondary wide'):''}
    ${j.verified?'<p class="proof">'+icon('check',16)+'Intégrité vérifiée</p>':''}
    ${j.recycled?(r.active&&!p.withdrawn&&p.file?action('detail',p.id,'download','Voir la publication','row'):''):
      j.fileOnly&&j.state==='done'?action('folder',j.id,'folder','Ouvrir le dossier sur PC','row'):j.extracted||j.zipOnly&&j.state==='done'?'<p class="sub">'+(j.count?j.count+' fichier'+(j.count>1?'s':'')+' · ':'')+(j.removed?'Archive supprimée':'Archive conservée')+'</p>'+action('folder',j.id,'folder','Ouvrir le dossier sur PC','row'):''}
    ${retention(s,r,j)}
    </article>`
}
export function transfers(s,offline){
  const ongoing=s.jobs.filter(active).sort((a,b)=>Number(b.state==='running')-Number(a.state==='running')||(a.order||0)-(b.order||0))
  const done=s.jobs.filter(j=>!active(j)).sort((a,b)=>b.at-a.at)
  const downloads=s.commands.filter(c=>c.kind==='download')
  const pending=downloads.map(c=>{
    const source=s.repos.find(r=>r.releases.some(v=>v.id===c.target))
    const release=source?.releases.find(p=>p.id===c.target)
    const file=c.file||release?.file
    const label='Annuler la demande · '+(file||source?.name||'Téléchargement')
    return '<div class="row request">'+(source?avatar(source):'')+'<div class="grow"><strong>'+e(source?.name)+' · '+e(c.tag||release?.tag)+'</strong>'+
      '<span class="sub">'+e(file)+'</span>'+
      (c.requestedAt?'<span class="sub">Demandé le '+requested(c.requestedAt)+'</span>':'')+
      (c.sent?'<span class="sub">Transmise au PC</span>':'')+'</div>'+
      (c.sent?'':btn('withdraw',icon('cross',18),'round control',label,c.id))+'</div>'
  }).join('')
  const other=s.commands.filter(c=>c.kind!=='download').map(c=>{
    const name={folder:'Ouvrir le dossier',retry:'Réessayer',open:'Ouvrir',pause:'Mettre en pause',resume:'Reprendre',cancel:'Annuler'}[c.kind]
    const release=s.jobs.find(j=>j.id===c.target)?.release||c.target
    const source=s.repos.find(r=>r.releases.some(v=>v.id===release))
    return '<div class="row"><div class="grow"><strong>'+name+' · '+e(source?.name)+'</strong><span class="sub">'+(c.file?e(c.file)+' · ':'')+'Expire à '+clock(c.expires)+'</span></div>'+
      (c.sent?'<span class="sub">Transmise</span>':btn('withdraw',icon('cross',18),'round control','Retirer la commande',c.id))+'</div>'
  }).join('')
  return title('Téléchargements',btn(s.demo?'devices':'connection',icon('pc'),'fab','État du PC'))+
    '<p class="muted">'+feedback(offline?'Hors ligne · Progression non actualisée':s.pc?(s.demo?'PC simulé en ligne':'PC connecté'):pending?waitingForPC:'PC hors ligne',offline?'warning':s.pc?'success':'neutral')+'</p>'+
    (pending?group((downloads.length===1?'Demande':'Demandes')+' en attente · '+downloads.length,panel(pending)+
      (withdrawable(s).length?btn('withdrawAll','Annuler toutes les demandes','danger wide space'):'')):'')+
    (other?group('Commandes',panel(other)):'')+
    (ongoing.length?group('File d’attente',ongoing.map((j,i)=>jobCard(s,j,offline,i+1)).join('')):
      pending?'':group('File d’attente',empty('Aucun transfert en cours','download')+btn('go','Explorer les publications','primary wide','','bell')))+
    (done.length?group('Historique',done.map(j=>jobCard(s,j,offline)).join('')):'')
}
export function settings(s){
  const p=s.prefs
  const on=(key,label,mark)=>toggle(label,'pref',p[key]??(['priority','confirmTransfer','notifyFailure'].includes(key)),key,mark)
  const time=(key,label)=>'<label class="row">'+label+'<input type="time" data-hour="'+key+'" value="'+(p[key]||'19:00')+'"></label>'
  const modes=[['detailed','Détaillées'],['compact','Compactes'],['private','Confidentielles']]
  const lock='<label class="row lockMode">'+icon('phone')+'<span class="grow">Écran verrouillé</span><select id="pushMode" aria-label="Contenu des notifications">'+
    modes.map(([key,label])=>'<option value="'+key+'"'+((p.pushMode||'detailed')===key?' selected':'')+'>'+label+'</option>').join('')+'</select></label>'
  return title('Réglages','<span class="version">Version '+appVersion+'</span>')+
    group('Notifications',panel((s.demo?'':linkRow(s.subscribed?'Désactiver Web Push':'Activer Web Push','subscribe','phone'))+on('alerts','Alertes de publication','bell')+lock+on('priority','Priorité aux favoris','star')+on('quiet','Mode silencieux','moon')+
      (p.quiet?time('start','Début · Paris')+time('end','Fin · Paris'):'')+linkRow('Tester une notification','test','activity')+
      (s.lab71&&s.subscribed?linkRow('Tester 4 alertes dans 25 s','lab-series','bell')+linkRow('Essai PC éteint dans 2 min','lab-delay','clock'):'')))+
    group('Récapitulatif quotidien',panel(on('digest','Recevoir le bilan','bell')+
      (p.digest?time('digestAt','Heure · Paris')+on('digestStars','Favoris uniquement','star')+on('digestEmpty','Même sans nouveauté','clock'):'')))+
    group('Téléchargements',panel(on('zipOnly','Conserver les archives sans extraction','download')+on('confirmTransfer','Confirmer les téléchargements','check')+on('notifyFailure','Prévenir en cas d’échec','bell')+
      action('downloadSettings','global','settings','Options et nettoyage','row')))+
    group('Lecture',panel(action('translationSettings','global','repo','Traduction et résumés','row')))+
    group('Couleur principale',choice('color',p.color,[['menthe','Menthe'],['bleu','Bleu'],['lilas','Lilas']]))+
    group('Synchronisation',panel(on('sync','Actualisation automatique','refresh')+(s.demo?'':on('cache','Cache local sur cet appareil · 24 h','box'))+linkRow('Appareils associés','devices','pc')+linkRow('Diagnostic','diag','shield')))+
    (s.demo?group('Démonstration locale',panel(s.repos.some(r=>r.releases.some(v=>v.id==='sample250'))?
      linkRow('Voir la publication simulée','sample','box'):linkRow('Simuler une publication','publish','box'))):'')+
    btn('logout',icon('power',19)+'Se déconnecter','danger wide')+
    '<p class="foot">Release Tracker Unified · '+(s.demo?'Démonstration locale':'Relais privé')+'</p>'
}
function publication(s,key,offline,translationView){
  const found=findRelease(s,key)
  if(!found)return empty('Publication indisponible')
  const {p,r}=found
  const watch=typeOf(r)==='watch'
  const prior=p.labPrevious?{tag:p.labPrevious}:r.releases.slice(r.releases.indexOf(p)+1).find(x=>!x.withdrawn&&x.tag!==p.tag)
  const ignored=r.ignore===p.tag
  const reminder=s.reminders.find(v=>v.release===p.id)
  const options=availableFiles(s,p)
  const archive=options.find(a=>a.job)?.job
  const waiting=options.some(a=>a.pending)
  const selectable=options.some(a=>!a.pending&&!a.job)
  const opening=s.commands.some(c=>c.kind==='open'&&c.target===p.id)
  const when=new Date(p.at).toLocaleString('fr-FR',{timeZone:'Europe/Paris',day:'numeric',month:'long',year:'numeric',hour:'2-digit',minute:'2-digit'})
  const queue=!s.pc
  const dl=options.length===1&&!waiting&&archive?.recycled?action('again',p.id,'download','Télécharger à nouveau','primary'):
    !selectable&&(archive||waiting)?action('go','download','download',waiting?(queue?waitingForPC:'Demande en attente'):jobLabel(archive),'primary'):
    action('download',p.id,'download',queue?'Mettre en attente sur PC':'Télécharger sur PC','primary')
  return `<div class="row sheet-head">${avatar(r)}<div class="grow"><strong>${e(r.name)}</strong><span class="sub">${when} · Paris</span></div></div>
    <div class="release-meta"><div class="transition">${prior?e(prior.tag)+' → ':''}<b>${e(p.tag)}</b></div><span class="version ${preview(p)?'beta':''}">${preview(p)?'Préversion':'Stable'}</span></div>
    ${options.length===1&&archive?.recycled?'<p class="muted space">Dossier mis à la Corbeille sur le PC.</p>':
      r.downloadedRelease===p.id&&!r.downloadRecycled?'<p class="muted space">'+
        (r.extracted&&isArchive(archive?.file||p.file)?'Version téléchargée et extraite sur le PC':'Version téléchargée sur le PC')+'</p>':''}
    ${translationBlock(s,r,p,offline,translationView)}
    ${!p.withdrawn&&!watch?filePicker(options,r,p,queue):''}
    ${!p.withdrawn&&!p.missing&&!p.labOnly&&!p.ambiguousAssets&&!watch&&(options.length>1||options.length&&r.assetPolicy)?action('roles',p.id,'settings','Rôle des fichiers','row'):''}
    ${!p.withdrawn&&!watch&&(p.ambiguousAssets||r.assetPolicy&&!selectedAssets(r,p).length||options.length>1&&downloadOptions(s,r).autoDownload&&!r.assetPolicy)?'<p class="muted space">'+feedback('Sélection à vérifier. Le téléchargement automatique est suspendu pour cette version.','warning')+'</p>':''}
    <div class="pc-line">${pcButton(s,offline)}</div>
    ${p.withdrawn?'<p class="muted space">'+feedback('Publication retirée ou devenue privée.','warning')+'</p>':watch?'<p class="muted space">Surveillance uniquement</p>':r.approved===false?'<p class="muted space">'+feedback('Autorise ce dépôt dans le profil Windows V7 pour envoyer des commandes.','warning')+'</p>':!ignored?'<div class="stack">'+(options.length?dl:'')+(s.lab71||r.downloadOnly?'':opening?action('go','download','clock','Ouverture en attente'):action('open',p.id,'pc',queue?'Mettre l’ouverture en attente':'Ouvrir sur PC'))+'</div>':''}
    ${!p.withdrawn&&!watch&&options.length===1&&!waiting&&archive?.state==='done'&&!archive.recycled?action('folder',archive.id,'pc','Ouvrir le dossier sur PC','row')+action('again',p.id,'download','Télécharger à nouveau','row'):''}
    ${!watch&&p.tag!==r.local?action('installed',p.id,'check','Marquer comme installée','row'):''}
    <a class="row" href="${urlFor(r,p)}" rel="noopener noreferrer" target="_blank">${icon('link',18)} Publication GitHub</a>
    ${panel(action('copy',p.id,'copy','Copier le lien','row')+action('share',p.id,'share','Partager la publication','row')+
      (ignored?'':action('remind',p.id,'clock',reminder?'Rappel le '+date(reminder.due):'Rappel dans 24 h','row'))+action('ignore',p.id,'mute',ignored?'Réactiver la version':'Ignorer cette version','row')+action('read',p.id,'bell',p.read?'Marquer comme non lue':'Marquer comme lue','row')+(!p.dismissed?action('dismiss',p.id,'trash','Supprimer la notification','row red') : ''))}`
}
export function sheet(s,type,key,offline,translationView){
  switch(type){
    case 'roles':{
      const {r,p}=findRelease(s,key)||{}
      return ['Rôle des fichiers',p&&typeOf(r)!=='watch'?assetEditor(r,p):empty('Publication indisponible')]
    }
    case 'downloadSettings':return downloadSheet(s,key)
    case 'translationSettings':return ['Traduction et résumés',translationForm(s,key)]
    case 'detail':return ['Publication',publication(s,key,offline,translationView)]
    case 'alternatives':{
      const j=s.jobs.find(job=>job.id===key)
      const r=s.repos.find(repo=>repo.releases.some(v=>v.id===j?.release))
      const list=r?alternatives(s,r,j):[]
      return ['Autres versions',list.length?panel(list.map(p=>releaseRow({r,p})).join('')):empty('Aucune autre version disponible')]
    }
    case 'jobInfo':{
      const j=s.jobs.find(job=>job.id===key)
      const r=s.repos.find(repo=>repo.releases.some(v=>v.id===j?.release))
      const p=r?.releases.find(v=>v.id===j.release)
      if(!p)return ['Transfert',empty('Transfert indisponible')]
      return ['Détails du transfert',panel(field('Dépôt',r.name)+field('Version',j.tag||p.tag)+field('Fichier',j.file||p.file)+field('Format',format(j.file||p.file))+
        (j.requestedAt?field('Demandé le',requested(j.requestedAt)):'')+
        field('Taille',j.total||p.size?amount(j.total?j.total/1048576:p.size):'—')+field('Dernier état',jobLabel(j))+field('Actualisé le',date(j.at))+
        field('Intégrité',j.verified?'Vérifiée':'Non confirmée')+
        (j.fileOnly?'':field('Extraction',j.zipOnly?'Archive seule':j.extracted?'Terminée':j.extraction?Math.floor(j.extraction)+' %':'—')+
        field('Suppression de l’archive',j.removed?'Confirmée':'Non confirmée')))+
          retention(s,r,j)+(unavailable(j)?unavailableMessage(s,r,j):r.active?action('detail',p.id,'box','Voir la publication','row'):'')]
    }
    case 'connection':return ['Connexion du PC',panel(
      field('Appareil',s.demo?'PC Windows simulé':s.machine)+field('État',pcLabel(s,offline))+
      field('Dernière connexion',s.pc&&!offline?'Maintenant':s.seen?date(s.seen):'—')+
      field('Version Windows',s.demo?'Simulation':s.version)+
      field('Synchronisation',s.synced?date(s.synced):s.demo?date(s.last):'—')+
      field('Transferts actifs',String(s.jobs.filter(active).length))+
      (s.labResult?field('Dernier essai différé',(s.labResult.offline?'PC hors ligne':'PC connecté')+' · '+date(s.labResult.at)):'')+field('Commandes',offline?'—':String(s.commands.length))+
      field('Surveillance',s.demo?'Simulation':s.monitor||'Inconnue'))+linkRow('Appareils associés','devices','pc')]
    case 'context':{
      const r=s.repos.find(r=>r.id===key)
      if(!r)return
      return [r.name,panel(action('repoInfo',key,'repo','Voir la fiche','row')+action('repoCopy',key,'copy','Copier le lien GitHub','row')+action('star',key,'star',r.star?'Retirer des favoris':'Ajouter aux favoris','row'))]
    }
    case 'editVersion':
    case 'editCategory':{
      const r=s.repos.find(r=>r.id===key)
      if(!r)return
      const version=type==='editVersion'
      return [version?'Version installée':'Catégorie','<form data-form="'+type+'" data-id="'+e(key)+'">'+
        '<label>'+(version?'Version personnalisée · vide pour effacer':'Catégorie commune')+'<input autocomplete="off" autocapitalize="off" spellcheck="false" name="value" maxlength="'+(version?90:40)+'" value="'+e(version?r.local:r.category)+'"></label>'+
        '<button class="primary wide space">Enregistrer</button></form>'+
        (version?group('Choisir une publication',panel(r.releases.map(p=>action('installed',p.id,'check',e(p.tag),'row')).join(''))):'')]
    }
    case 'repoInfo':{
      const r=s.repos.find(r=>r.id===key)
      if(!r)return ['Dépôt',empty('Dépôt indisponible')]
      const v=versions(r)
      const watch=typeOf(r)==='watch'
      const badges=p=>[[compare(r.local,p.tag)===0,'Installée'],[r.downloaded===p.tag,'Téléchargée'],[v.stable===p.tag,'Dernière stable'],[preview(p),'Préversion']]
        .filter(([yes])=>yes).map(([,label])=>'<span'+(label==='Préversion'?' class="beta"':'')+'>'+label+'</span>').join('')
      return ['Dépôt','<div class="row sheet-head">'+avatar(r)+'<span class="grow"><strong>'+e(r.name)+'</strong><span class="sub">'+e(r.owner)+'</span></span></div>'+
        panel('<div class="row"><span class="grow">État</span>'+statusBadge(r,v)+'</div>'+
          field('Installée',r.local||'Version inconnue')+field('Téléchargée sur PC',r.downloaded)+
          (v.sourceStatus&&v.sourceStatus!==v.status?field('GitHub',v.sourceStatus):'')+
          (v.stable?field('Dernière stable',v.stable):'')+(v.beta?field('Dernière préversion',v.beta):'')+
          (v.tag&&v.tag!==v.stable&&v.tag!==v.beta?field('Disponible sur GitHub',v.tag):'')+
          (v.publishedAt?field(v.beta&&v.stable?(v.tag===v.beta?'Préversion publiée le':'Stable publiée le'):'Publiée le',requested(v.publishedAt)):'')+
          (r.downloadedAt?field('Dernier téléchargement',date(r.downloadedAt)):''))+
        (r.local?'<p class="muted hint">'+installation(r)+' · Suivi dans Release Tracker uniquement.</p>':'')+
        (r.downloaded&&r.local!==r.downloaded?action('markDownloaded',r.id,'check','Marquer comme installée','primary wide space'):'')+
        action('editVersion',r.id,'box',r.local?'Modifier la version installée':r.downloaded?'Choisir une autre version':'Marquer comme installée','row')+
        (r.active&&r.releases.length?group('Versions',panel(r.releases.map(p=>releaseRow({r,p})+'<div class="tags71">'+badges(p)+'</div>').join(''))):'')+
        group('Suivi',panel(typeField(r)+toggle('Favori','star',r.star,r.id,'star')+
          action('editCategory',r.id,'repo','Catégorie · '+e(r.category||'Aucune'),'row')+
          toggle('Suivre les préversions','followBeta',!!r.followBeta,r.id,'activity')+
          toggle('Alertes de publication','sourceMute',!r.mute,r.id,'bell')+
          (watch?'':toggle('Confirmer les transferts','sourceAlert',(r.transferAlert??s.prefs.confirmTransfer)!==false,r.id,'check'))+
          (r.active?action('translationSettings',r.id,'repo','Traduction et résumés','row'):'')+
          (watch?'':action('sourceZip',r.id,'download','Archive seule · '+(r.zipOnly==null?'Global · '+(s.prefs.zipOnly?'oui':'non'):r.zipOnly?'Oui':'Non'),'row')+
          (r.active?action('downloadSettings',r.id,'settings','Options et nettoyage','row'):''))))+
        action('repoCopy',r.id,'copy','Copier le lien GitHub','row')+btn('follow',r.active?'Retirer du suivi':'Réactiver le suivi',(r.active?'danger':'primary')+' wide space','',r.id)]
    }
    case 'add':return ['Ajouter un dépôt','<form data-form="add" novalidate><label>URL GitHub<input name="value" type="url" required autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="https://github.com/auteur/projet"></label><p class="muted">'+(s.demo?'Essai local uniquement. Utilise une adresse fictive, sans identifiant privé.':'Dépôt public uniquement. Le PC n’accepte que les sources autorisées localement.')+'</p><p class="space">'+feedback(s.repos.filter(r=>r.active).length+' / '+MAX_ACTIVE+' dépôts actifs','info')+'</p><button class="primary wide space">Ajouter au suivi</button></form>']
    case 'history':return ['Historique et statistiques',[7,30].map(days=>{
      const v=statistics(s,days)
      return group(days+' jours · UTC',panel(field('Contrôles réussis',v.success)+field('Téléchargements',String(v.downloads))+
        field('Volume transféré',amount(v.bytes/1048576))+v.top.map(([n,name])=>field(e(name),String(n)+' publ.')).join('')))
    }).join('')+(s.demo||offline?'':linkRow('Historique complet','journal','clock'))+group('Activité',activity(s,5000))]
    case 'devices':return ['Appareils',panel((s.demo?toggle('PC Windows simulé','pc',s.pc,'','pc'):'')+(s.devices||[]).map((d,i)=>'<div class="row">'+icon('phone')+'<span class="grow">'+(d.self?'Cet appareil':'Appareil '+(i+1))+(d.mark?'<span class="sub">'+e(d.mark)+'</span>':'')+'</span>'+btn('revoke','Révoquer','red','',d.id)+'</div>').join(''))+(s.demo?'<p class="muted space">Désactive le PC pour tester la file hors ligne. Les commandes sont simulées.</p>'+btn('pair','Associer un navigateur local','primary wide space'):'<p class="muted space">Utilise le QR temporaire du client Windows pour associer un autre appareil.</p>')]
    case 'diag':return ['Diagnostic',panel(field(s.demo?'Serveur local':'Relais privé',offline?'Hors ligne':'Connecté')+field(s.demo?'PC simulé':'PC Windows',offline?'État inconnu':s.pc?'En ligne':'Hors ligne')+field('Dernier contrôle',s.last?date(s.last):'—')+field('Prochain contrôle',s.next?date(s.next):'—')+
      field('Publications',String(counts(s).releases))+field('Téléchargements',String(counts(s).downloads))+
      field('Versions installées',String(counts(s).installed))+field('Mises à jour',String(counts(s).updates))+
      (s.demo?'':field('Planification',s.lastCron?date(s.lastCron):'En attente')+
        (s.associationUntil?field('Sans réouverture, accès jusqu’au',date(s.associationUntil)):'')+
        field('Lecture GitHub',s.githubConfigured?'Jeton dédié':'Accès public')+
        (s.githubConfigured?field(s.expiryConfirmed?'Expiration GitHub':'Échéance indicative',s.expires?new Date(s.expires).toLocaleDateString('fr-FR',{timeZone:'Europe/Paris'}):'En attente'):''))+
      field('Commandes',offline?'—':String(s.commands.length))+field('Cache',localStorage.getItem('rt-demo')?'Disponible':'Indisponible')+field('Web Push',!s.demo?(s.subscribed?'Activé':'Inactif'):s.notices.some(n=>n.prepared)?'Chiffrement validé':'Essai local')+(s.delivery?field('Dernier envoi',({accepted:'Accepté par Apple',expired:'Abonnement expiré',failed:'Échec',retry:'Nouvelle tentative prévue'})[s.delivery.status]+' · '+clock(s.delivery.at)) :''))+diagnostics(s)+(s.demo?'<p class="muted space">La démonstration n’accède ni au PC réel, ni à GitHub, ni à ntfy.</p>':'')]
    case 'logout':case 'revoke':return ['Révoquer cet accès ?', '<p class="muted">La session et ses commandes en attente seront annulées. Un nouveau code sera nécessaire.</p>'+btn('confirm',type==='logout'?'Se déconnecter':'Révoquer','danger wide space','',key)]
    case 'cancel':return ['Annuler le transfert ?',btn('confirm','Confirmer l’annulation','danger wide space','',key)]
    case 'withdrawAll':return ['Annuler les demandes ?',
      '<p class="muted">'+(key.length===1?'Une demande sera annulée.':key.length+' demandes seront annulées.')+
      ' Les transferts déjà transmis au PC continueront.</p>'+
      btn('confirm','Confirmer l’annulation','danger wide space','','downloads')+
      btn('close','Conserver les demandes','secondary wide space')]
  }
}
