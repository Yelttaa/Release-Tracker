import {icon,avatar} from './art.js'
import {escape as e,btn,clock,short,hasUpdate,releases,unread,group,panel,empty,title,activity,releaseRow} from './ui.js'

const field=(label,value)=>`<div class="row"><span class="grow">${label}</span><strong>${e(value||'—')}</strong></div>`
const action=(kind,id,mark,name,cls='secondary')=>btn(kind,icon(mark,19)+name,cls,'',id)
const choice=(name,selected,values)=>'<div class="choices">'+values.map(([k,label])=>btn(name,label,k===selected?'chip chosen':'chip','',k)).join('')+'</div>'
const toggle=(label,kind,checked,id,mark)=>`<button role="switch" aria-checked="${checked}" data-action="${kind}" data-id="${e(id)}" class="row switch">${icon(mark)}<span class="grow">${label}</span><i></i></button>`
const linkRow=(name,kind,mark)=>btn(kind,icon(mark)+'<span class="grow">'+name+'</span>'+icon('right',17),'row')
const amount=n=>n.toLocaleString('fr-FR',{maximumFractionDigits:1})+' Mo'
const date=t=>short(t)+' à '+clock(t)
const active=j=>!['done','cancelled'].includes(j.state)
const states={queued:'En attente',running:'Téléchargement',checking:'Vérification',extracting:'Extraction en cours',paused:'En pause',done:'Extraction terminée',cancelled:'Annulé'}
export function repoList(s,filter,query){
  const list=s.repos.filter(r=>(filter==='off'?!r.active:filter==='updates'?hasUpdate(r):
    filter==='fav'?r.star&&r.active:r.active)&&
    (r.name+' '+r.owner+'/'+r.slug).toLowerCase().includes(query.trim().toLowerCase()))
  return list.length?panel(list.map(r=>`<div class="row source">${btn('repoInfo',avatar(r)+'<span class="grow"><strong>'+e(r.name)+'</strong><span class="sub">'+
    (r.active?e(r.local||'—')+(hasUpdate(r)?' → <b>'+e(r.tag)+'</b>':!r.local&&r.tag?' · '+e(r.tag):''):'Suivi suspendu')+'</span></span>','profile','',r.id)}
    ${btn('star',icon('star',21,r.star),'round '+(r.star?'gold':''),r.star?'Retirer des favoris':'Ajouter aux favoris',r.id)}</div>`).join('')):empty('Aucun dépôt à afficher','repo')
}
export function repos(s,f,q){
  return title('Dépôts',btn('add',icon('plus',23),'fab','Ajouter un dépôt'))+
    '<label class="search">'+icon('search')+'<input id="query" autocomplete="off" type="search" placeholder="Rechercher un dépôt" aria-label="Rechercher" value="'+e(q)+'"></label>'+
    choice('filter',f,[['all','Suivis'],['fav','Favoris'],['updates','Mises à jour'],['off','Retirés']])+
    '<div id="results">'+repoList(s,f,q)+'</div>'
}
export function alerts(s,f){
  const list=releases(s).filter(({p})=>f==='all'||(f==='new'?!p.read:p.beta))
  return title('Notifications',btn('readAll',icon('check',22),'fab','Tout marquer comme lu'))+
    choice('alerts',f,[['all','Toutes'],['new','Non lues · '+unread(s)],['beta','Préversions']])+
    (list.length?panel(list.map(v=>releaseRow(v,true)).join('')):empty('Aucune alerte ici','bell'))
}
function jobCard(s,j,offline){
  const r=s.repos.find(v=>v.releases.some(p=>p.id===j.release))
  const p=r.releases.find(v=>v.id===j.release)
  const running=j.state==='running'&&s.pc&&!offline
  const pause=['queued','running','paused'].includes(j.state)
  const control=(name,mark,label)=>btn(name,icon(mark,18),'round control',label,j.id)
  const remaining=Math.ceil((1-j.percent/100)*p.size/3.2)
  return `<article class="job"><div class="row">${avatar(r)}<div class="grow"><strong>${e(r.name)}</strong><span class="sub">${e(p.tag)} · ${amount(p.size)}</span></div>
    ${pause?j.state==='paused'?control('resume','play','Reprendre'):control('pause','pause','Mettre en pause'):''}
    ${active(j)&&j.state!=='extracting'?control('cancel','cross','Annuler le transfert'):''}</div>
    ${active(j)?'<progress aria-label="Progression" value="'+j.percent+'" max="100"></progress>':''}
    <div class="split"><span>${offline&&active(j)?'Dernier état connu':!s.pc&&active(j)?'En attente du PC':states[j.state]}</span><span>${active(j)?Math.floor(j.percent)+' %':date(j.at)}</span></div>
    ${running?'<div class="sub">3,2 Mo/s · '+remaining+' s restantes</div>':''}</article>`
}
export function transfers(s,offline){
  const ongoing=s.jobs.filter(active).sort((a,b)=>Number(b.state==='running')-Number(a.state==='running')||(a.order||0)-(b.order||0))
  const done=s.jobs.filter(j=>!active(j))
  const pending=s.commands.map(c=>{
    const name={open:'Ouvrir',download:'Télécharger',pause:'Mettre en pause',resume:'Reprendre',cancel:'Annuler'}[c.kind]
    const release=s.jobs.find(j=>j.id===c.target)?.release||c.target
    const source=s.repos.find(r=>r.releases.some(v=>v.id===release))
    return '<div class="row"><div class="grow"><strong>'+name+' · '+e(source?.name)+'</strong><span class="sub">Expire à '+clock(c.expires)+'</span></div>'+
      btn('withdraw',icon('cross',18),'round control','Retirer la commande',c.id)+'</div>'
  }).join('')
  return title('Téléchargements',btn('devices',icon('pc'),'fab','État du PC'))+
    '<p class="muted">'+(offline?'Hors ligne · Progression non actualisée':s.pc?'PC simulé en ligne':'PC hors ligne · Commandes conservées 6 h')+'</p>'+
    (pending?group('Commandes',panel(pending)):'')+
    group('File d’attente',ongoing.length?ongoing.map(j=>jobCard(s,j,offline)).join(''):empty('Aucun transfert en cours','download')+btn('go','Explorer les publications','primary wide','','bell'))+
    (done.length?group('Historique',done.map(j=>jobCard(s,j,offline)).join('')):'')
}
export function settings(s){
  const p=s.prefs
  const on=(key,label,mark)=>toggle(label,'pref',p[key],key,mark)
  const time=(key,label)=>'<label class="row">'+label+'<input type="time" data-hour="'+key+'" value="'+p[key]+'"></label>'
  return title('Réglages')+
    group('Notifications',panel(on('alerts','Alertes de publication','bell')+on('quiet','Mode silencieux','moon')+
      (p.quiet?time('start','Début · Paris')+time('end','Fin · Paris'):'')+linkRow('Tester une notification','test','activity')))+
    group('Couleur principale',choice('color',p.color,[['menthe','Menthe'],['bleu','Bleu'],['lilas','Lilas']]))+
    group('Synchronisation',panel(on('sync','Actualisation automatique','refresh')+linkRow('Appareils associés','devices','pc')+linkRow('Diagnostic','diag','shield')))+
    group('Démonstration locale',panel(s.repos.some(r=>r.releases.some(v=>v.id==='sample250'))?
      linkRow('Voir la publication simulée','sample','box'):linkRow('Simuler une publication','publish','box')))+
    btn('logout',icon('power',19)+'Se déconnecter','danger wide')+
    '<p class="foot">V7 Mobile · Démonstration locale</p>'
}
function publication(s,key){
  const found=releases(s).find(v=>v.p.id===key)
  if(!found)return empty('Publication indisponible')
  const {p,r}=found
  const prior=r.releases[r.releases.indexOf(p)+1]
  const ignored=r.ignore===p.tag
  const reminder=s.reminders.find(v=>v.release===p.id)
  const archive=s.jobs.find(j=>j.release===p.id&&j.state!=='cancelled')
  const waiting=s.commands.some(c=>c.kind==='download'&&c.target===p.id)
  const notes=p.notes.map(([category,...lines])=>'<h3>'+e(category)+'</h3><ul>'+lines.map(l=>'<li>'+e(l)+'</li>').join('')+'</ul>').join('')
  return `<div class="row sheet-head">${avatar(r)}<div class="grow"><strong>${e(r.name)}</strong><span class="sub">${p.beta?'Préversion':'Version stable'} · ${date(p.at)}</span></div></div>
    <div class="transition">${prior?e(prior.tag)+' → ':''}<b>${e(p.tag)}</b></div>
    <div class="notes">${notes||'<p class="muted">L’auteur n’a pas fourni de notes pour cette version.</p>'}</div>
    ${p.file?'<div class="file">'+icon('box')+'<span class="grow">'+e(p.file)+'</span>'+amount(p.size)+'</div>':''}
    ${!ignored?'<div class="stack">'+(p.file?((archive||waiting)?action('go','download','download',waiting?'En attente du PC':states[archive.state],'primary'):action('download',p.id,'download','Télécharger sur PC','primary')):'')+action('open',p.id,'pc','Ouvrir sur PC')+'</div>':''}
    <a class="row" href="https://github.com/${encodeURIComponent(r.owner)}/${encodeURIComponent(r.slug)}/releases/tag/${encodeURIComponent(p.tag)}" rel="noopener noreferrer" target="_blank">${icon('link',18)} Publication GitHub</a>
    ${panel((ignored?'':action('remind',p.id,'clock',reminder?'Rappel le '+date(reminder.due):'Rappel dans 24 h','row'))+action('ignore',p.id,'mute',ignored?'Réactiver la version':'Ignorer cette version','row')+action('read',p.id,'bell',p.read?'Marquer comme non lue':'Marquer comme lue','row'))}`
}
export function sheet(s,type,key,offline){
  switch(type){
    case 'detail':return ['Publication',publication(s,key)]
    case 'repoInfo':{
      const r=s.repos.find(r=>r.id===key)
      if(!r)return ['Dépôt',empty('Dépôt indisponible')]
      return ['Dépôt','<div class="row sheet-head">'+avatar(r)+'<span class="grow"><strong>'+e(r.name)+'</strong><span class="sub">'+e(r.owner)+'</span></span></div>'+
        panel(field('Installée',r.local)+field('Disponible',r.tag)+toggle('Favori','star',r.star,r.id,'star'))+
        (r.active&&r.releases.length?group('Versions',panel(r.releases.map(p=>releaseRow({r,p})).join(''))):'')+
        btn('follow',r.active?'Retirer du suivi':'Réactiver le suivi',(r.active?'danger':'primary')+' wide space','',r.id)]
    }
    case 'add':return ['Ajouter un dépôt','<form data-form="add"><label>URL GitHub<input name="value" type="url" required autocomplete="off" placeholder="https://github.com/auteur/projet"></label><p class="muted">Essai local uniquement. Utilise une adresse fictive, sans identifiant privé.</p><button class="primary wide space">Ajouter au suivi</button></form>']
    case 'history':return ['Activité récente',activity(s,40)]
    case 'devices':return ['Appareils',panel(toggle('PC Windows simulé','pc',s.pc,'','pc')+(s.devices||[]).map((d,i)=>'<div class="row">'+icon('phone')+'<span class="grow">'+(d.self?'Cet appareil':'Appareil '+(i+1))+'</span>'+btn('revoke','Révoquer','red','',d.id)+'</div>').join(''))+'<p class="muted space">Désactive le PC pour tester la file hors ligne. Les commandes sont simulées.</p>'+btn('pair','Associer un navigateur local','primary wide space')]
    case 'diag':return ['Diagnostic',panel(field('Serveur local',offline?'Hors ligne':'Connecté')+field('PC simulé',offline?'État inconnu':s.pc?'En ligne':'Hors ligne')+field('Dernier contrôle',date(s.last))+field('Commandes',offline?'—':String(s.commands.length))+field('Cache',localStorage.getItem('rt-demo')?'Disponible':'Indisponible')+field('Web Push',s.notices.some(n=>n.prepared)?'Chiffrement validé':'Essai local'))+'<p class="muted space">La démonstration n’accède ni au PC réel, ni à GitHub, ni à ntfy.</p>']
    case 'logout':case 'revoke':return ['Révoquer cet accès ?', '<p class="muted">La session et ses commandes en attente seront annulées. Un nouveau code sera nécessaire.</p>'+btn('confirm',type==='logout'?'Se déconnecter':'Révoquer','danger wide space','',key)]
    case 'cancel':return ['Annuler le transfert ?',btn('confirm','Confirmer l’annulation','danger wide space','',key)]
  }
}
