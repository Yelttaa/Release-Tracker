import {appVersion} from './build.js'
import {icon,avatar,silk} from './art.js'
export const escape=v=>String(v??'').replace(/[<>&"']/g,s=>'&#'+s.charCodeAt(0)+';')
export const btn=(action,body,cls='',label='',id='')=>`<button type="button" class="${cls}" data-action="${action}" data-id="${escape(id)}"${label?' aria-label="'+escape(label)+'"':''}>${body}</button>`
// Évite de reconstruire les mêmes formateurs pour chaque publication.
const paris=options=>{
  const format=new Intl.DateTimeFormat('fr-FR',{timeZone:'Europe/Paris',...options})
  return at=>{
    const date=new Date(at)
    return Number.isFinite(date.getTime())?format.format(date):'—'
  }
}
export const clock=paris({hour:'2-digit',minute:'2-digit'})
export const requestDay=paris({day:'2-digit',month:'2-digit',year:'numeric'})
export const short=paris({day:'numeric',month:'short'})
export const dayLabel=paris({weekday:'long',day:'numeric',month:'long',year:'numeric'})
export function ago(at) {
  const m=Math.floor((Date.now()-at)/60000)
  return m<1?'À l’instant':m<60?'Il y a '+m+' min':m<1440?'Il y a '+Math.floor(m/60)+' h':short(at)
}
export const duration=secs=>[Math.floor(secs/60),Math.floor(secs%60)].map(n=>String(n).padStart(2,'0')).join(':')
import {versions,counts,timeline,preview,publicError} from './versions.js'
const messages={
  400:'Demande incorrecte. Vérifie les informations saisies.',
  401:'Association nécessaire.',403:'Accès refusé.',404:'Élément introuvable.',
  409:'Conflit de synchronisation. Actualise les données avant de réessayer.',
  413:'Demande trop volumineuse.',429:'Trop de demandes. Réessaie dans quelques instants.'
}
export function failureMessage(status,text){
  if(text==='Relais indisponible')return 'Relais Cloudflare indisponible.'
  return publicError(text)||messages[status]||
    (status>=500?'Relais Cloudflare indisponible.':'Erreur de synchronisation.')
}
export const levelIcon=level=>icon(({success:'check',warning:'warning',error:'error',info:'info'})[level]||'clock',18)
export const feedback=(text,level='info')=>'<span class="feedback" data-level="'+level+'">'+levelIcon(level)+'<span>'+escape(text)+'</span></span>'
export function noticeLevel(n){
  if(n.type==='health')return n.availability==='up'?'success':'error'
  if(n.type==='failure')return 'error'
  if(n.type==='withdrawn'||n.type?.startsWith('expiry-'))return 'warning'
  if(['transfer','zip'].includes(n.type))return 'success'
  return n.type==='pending'?'neutral':'info'
}
export const reference=r=>r.local||r.downloaded
export const hasUpdate=r=>versions(r).update
export const releases=s=>s.repos.filter(r=>r.active).flatMap(r=>r.releases.map(p=>({p,r}))).sort((a,b)=>b.p.at-a.p.at)
// Ouvrir une fiche, la partager ou la marquer comme lue ne nécessite jamais
// de reconstruire puis trier l'ensemble du catalogue.
export function findRelease(s,id){
  for(const r of s.repos)if(r.active){
    const p=r.releases.find(v=>v.id===id)
    if(p)return {p,r}
  }
}
function recent(s){
  const rows=[]
  for(const r of s.repos)if(r.active)for(const p of r.releases){
    if(p.withdrawn||rows.length===3&&rows[2].p.at>=p.at)continue
    const index=rows.findIndex(item=>item.p.at<p.at)
    rows.splice(index<0?rows.length:index,0,{p,r})
    if(rows.length>3)rows.pop()
  }
  return rows
}
export function unread(s){
  let count=0
  for(const r of s.repos)if(r.active)for(const p of r.releases)if(!p.read&&!p.dismissed)count++
  return count
}
export const group=(title,body,more='')=>`<section><div class="section-title"><h2>${title}</h2>${more}</div>${body}</section>`
export const panel=body=>'<div class="panel">'+body+'</div>'
export const small=(action,text,id='')=>btn(action,text+icon('right',14),'text','',id)
export const empty=(text,mark='box')=>`<div class="empty">${icon(mark,32)}${text}</div>`
export const title=(name,right='')=>`<header><h1>${name}</h1>${right}</header>`
export function navigation(s,page){
  const count=unread(s)
  return [['home','Accueil'],['repo','Dépôts'],['bell','Alertes','Notifications'],['download','Transferts','Téléchargements'],['settings','Réglages']].map(([key,name,label])=>{
    const active=page===key
    return `<button type="button" data-action="go" data-id="${key}" aria-label="${label||name}" ${active?'aria-current="page"':''}><span>${icon(key,23,active&&key==='home')}${key==='bell'&&count?'<b>'+(count>99?'99+':count)+'</b>':''}</span>${name}</button>`
  }).join('')
}
export function activity(s,limit=12) {
  const events=timeline(s)
  return !events.length?empty('Aucune activité pour le moment','activity'):panel(events.slice(0,limit).map(a=>{
    const level=a.icon==='check'?'success':a.icon==='warning'?(/^Échec/.test(a.text)?'error':'warning'):a.icon==='clock'?'neutral':'info'
    return `<div class="row history"><span class="symbol" data-level="${level}">${icon(a.icon,18)}</span><div class="grow">${escape(a.text)}</div><time>${limit>3?short(a.at)+' · ':''}${clock(a.at)}</time></div>`
  }).join(''))
}
export function releaseRow({p,r},withRead=false){
  const beta=preview(p)
  const type=p.withdrawn?'Retirée':beta?'Préversion':withRead?'Stable':''
  return btn('detail',`${avatar(r)}<span class="grow"><strong>${escape(r.name)} ${withRead&&!p.read?'<i class="unread"></i>':''}</strong><span class="sub">${ago(p.at)}${type?' · '+type:''}</span></span><span class="version ${beta?'beta':''}">${escape(p.tag)}</span>${icon('right',17)}`,'row publication','',p.id)
}
export const pcLabel=(s,offline)=>offline||s.pc==null?'État inconnu':s.pc?'PC connecté':'PC déconnecté'
export const pcButton=(s,offline)=>btn('connection','<i></i>'+pcLabel(s,offline),'status'+(!s.pc||offline?' away':''))
export const urlFor=(r,p)=>'https://github.com/'+encodeURIComponent(r.owner)+'/'+encodeURIComponent(r.slug)+(p?'/releases/tag/'+encodeURIComponent(p.tag):'')
export function home(s,offline){
  const totals=counts(s)
  const n=totals.updates
  const tracked=totals.tracked
  const active=s.repos.filter(r=>r.active)
  const summaries=n?[]:active.map(versions)
  const status=n?'':!tracked?'Aucun dépôt':tracked===1?summaries[0].status:
    summaries.every(v=>v.status.startsWith('À jour'))?'Tout est à jour':
    summaries.every(v=>v.status===summaries[0].status)?summaries[0].status:
    summaries.some(v=>!v.tag||v.sourceStatus)||active.some(r=>!reference(r))?'Suivi partiel':'Versions suivies'
  const delayed=/^(Quota GitHub|Sources indisponibles)/.test(s.monitor||'')
  const last=s.last?new Date(s.last).toDateString()===new Date().toDateString()?'Vérifié à '+clock(s.last):'Vérifié le '+short(s.last):'Aucun contrôle réussi'
  const head=title('<img width="35" height="35" src="/logo.svg" alt="">Release Tracker',pcButton(s,offline))
  const hero=`<article class="hero">${silk()}
  <button data-action="tracked" class="tracked">${icon('repo',17)}${tracked} ${tracked===1?'dépôt suivi':'dépôts suivis'}</button>
  ${btn(n?'updates':'tracked',n?'<em>'+n+'</em> mise'+(n>1?'s':'')+' à jour':escape(status),'updates'+(!n&&/préversion/i.test(status)?' preview':''))}
  ${btn('check',icon('refresh',19)+'Vérifier maintenant','primary wide')}
  <div class="timing"><span>${icon(s.last?'check':'clock',14)} ${last}</span><span>${icon('clock',14)} <span id="next"></span></span></div>
  </article>${delayed&&!offline?'<p class="monitor" role="status">'+icon('clock',16)+'<span>'+escape(s.monitor)+'. Nouvelle tentative automatique.</span></p>':''}${!s.pc&&s.seen?'<p class="muted last-seen">Dernière connexion le '+short(s.seen)+' à '+clock(s.seen)+'</p>':''}`
  const stats='<div class="summary71">'+[['Installées',totals.installed],['En attente',totals.pending],['Téléchargées',totals.downloads],['Favoris',totals.stars],['Transferts',totals.active],['En erreur',totals.failed]].map(([label,count])=>'<div><b>'+count+'</b>'+label+'</div>').join('')+'</div>'+
    btn('resync',icon('refresh',15)+'<span id="sync-label">'+(offline?'Hors ligne · Réessayer':'Synchroniser')+'</span>','text sync71')
  const latest=recent(s)
  return head+hero+stats+group('Dernières publications',latest.length?panel(latest.map(v=>releaseRow(v)).join('')):empty('Aucune publication reçue'),small('go','Voir tout','bell'))+
    group('Activité récente',activity(s,3),small('history','Voir tout'))+
    '<p class="foot">V'+appVersion+' Unified · '+(s.demo?'Données de démonstration':'Relais privé')+'</p>'
}
