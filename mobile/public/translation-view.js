// Les notes et l'état reflètent exclusivement la réponse du relais. Aucune
// inférence côté téléphone et aucune URL externe pour la traduction.
import {escape as e,group,panel,btn,clock,short,feedback} from './ui.js'
import {icon} from './art.js'

const modes={auto:'Automatique',summary:'Toujours résumer',full:'Traduction intégrale',original:'Texte original uniquement'}
const levels={short:'Court',balanced:'Équilibré',long:'Détaillé'}
const flags={preferStars:'Priorité aux favoris',keepOriginal:'Conserver le texte original sur cet appareil'}
export const translationDefaults={mode:'auto',detail:'balanced',simpleAt:1500,summaryAt:3000,
  preferNew:true,preferStars:true,backfill:false,keepOriginal:true}
export function translationOptions(s,r){
  const options={...translationDefaults,...s.translationPrefs,...r?.translationPrefs,preferNew:true,backfill:false}
  if(r?.translate===false)options.mode='original'
  return options
}
export function translationForm(s,target){
  const r=target==='global'?undefined:s.repos.find(row=>row.id===target)
  if(target!=='global'&&!r)return '<p class="muted">Dépôt indisponible.</p>'
  const p=translationOptions(s,r)
  const select=(key,label,choices)=>'<label class="row lockMode preference full">'+label+
    '<select name="'+key+'">'+Object.entries(choices).map(([v,name])=>
      '<option value="'+v+'"'+(v===p[key]?' selected':'')+'>'+name+'</option>').join('')+'</select></label>'
  const threshold=(key,label,min,max)=>'<label class="row translationNumber"><span class="grow">'+label+'</span>'+
    '<input type="number" inputmode="numeric" name="'+key+'" min="'+min+'" max="'+max+'" required step="1" value="'+e(p[key])+'"></label>'
  const toggle=([key,label])=>'<label class="row translationSwitch"><span class="grow">'+label+'</span>'+
    '<input type="checkbox" role="switch" name="'+key+'"'+(p[key]?' checked':'')+'></label>'
  return '<form data-form="translation" data-id="'+e(target)+'">'+
    '<p class="muted">'+(r?e(r.name)+' · '+(r.translationPrefs||r.translate===false?'Choix du dépôt':'Réglages globaux'):'Réglages par défaut pour les dépôts suivis')+'</p>'+
    panel(select('mode','Mode de lecture',modes)+select('detail','Détail du résumé',levels))+
    group('Mode automatique',panel(threshold('simpleAt','Simplifier à partir de',200,10000)+
      threshold('summaryAt','Résumer au-delà de',500,50000))+
      '<p class="muted hint">Seuils en caractères. Les textes courts sont traduits intégralement.</p>')+
    group('Traitement',panel(Object.entries(flags).map(toggle).join(''))+
      '<p class="muted hint">Les nouveautés sont prioritaires. Les anciennes publications sont traduites à l’ouverture de leur fiche. Le texte original reste consultable en ligne.</p>')+
    '<button class="primary wide space">Enregistrer</button>'+
    (r&&(r.translationPrefs||r.translate===false)?btn('inheritTranslation','Revenir aux réglages globaux','row','',target):'')+'</form>'
}
export function settingsFrom(form){
  const fields=new FormData(form)
  const prefs={preferNew:true,backfill:false,mode:fields.get('mode'),detail:fields.get('detail'),
    simpleAt:Number(fields.get('simpleAt')),summaryAt:Number(fields.get('summaryAt'))}
  for(const key of Object.keys(flags))prefs[key]=fields.has(key)
  return prefs
}

const positiveTime=n=>Number.isSafeInteger(n)&&n>0&&n<=8640000000000000
const when=t=>short(t)+' à '+clock(t)
const fmt=n=>n.toLocaleString('fr-FR',{maximumFractionDigits:2})
const causes={temporary:'Erreur temporaire',interruption:'Traitement interrompu',invalid:'Réponse non exploitable',
  timeout:'Délai dépassé',quota:'Budget atteint',network:'Erreur de connexion'}
export function diagnostics(s){
  const t=s.translationStats
  const head='Moteur de traduction'
  if(!t)return group(head,'<p class="muted space">Mesures indisponibles pour le moment.</p>')
  const field=(k,v)=>'<div class="row"><span class="grow">'+k+'</span><strong>'+e(v)+'</strong></div>'
  const measured=(key,label,unit='')=>Number.isFinite(t[key])&&t[key]>=0?field(label,fmt(t[key])+unit):''
  const dated=(key,label)=>positiveTime(t[key])?field(label,when(t[key])):''
  const rows=measured('translated','Traductions du jour')+measured('summaries','Résumés du jour')+
    measured('waiting','En attente')+measured('errors','En erreur')+measured('retries','Nouvelles tentatives')+
    measured('calls','Appels Workers AI')+measured('averageMs','Durée moyenne',' ms')+
    dated('lastSuccess','Dernier succès')+dated('lastError','Dernière erreur')+
    (Object.hasOwn(causes,t.lastReason)?field('Motif',causes[t.lastReason]):'')+
    measured('neurons','Consommation estimée',' neurones')+measured('neuronBudget','Enveloppe interne',' neurones')+
    measured('remaining','Budget interne restant',' appels')+
    measured('limit','Plafond interne',' appels')+dated('resetAt','Réinitialisation')
  return group(head,(rows?panel(rows):'')+'<p class="muted hint">'+
    (s.demo?'Démonstration locale sans appel à Workers AI.':
      'Mesures du relais et estimations de Release Tracker. Les quotas officiels sont consultables dans Cloudflare. Heures de Paris.')+'</p>')
}
const treatment={summary:'Résumé intelligent IA',full:'Traduction intégrale',simple:'Traduction simplifiée',original:'Texte original'}
const known=['working','queued','retry','quota','ready','failed','unavailable','partial','original']
const validNotes=notes=>Array.isArray(notes)&&notes.some(g=>Array.isArray(g)&&g.length)
export function stateOf(p){
  if(known.includes(p.aiState))return p.aiState
  if(known.includes(p.aiStatus))return p.aiStatus
  return p.translated&&validNotes(p.notes)?'ready':'unavailable'
}
function statusLevel(p){
  const state=stateOf(p)
  if(['original','ready'].includes(state))return 'success'
  if(['retry','quota','partial'].includes(state))return 'warning'
  if(state==='failed')return 'error'
  if(state==='working')return 'info'
  return 'neutral'
}
export function statusText(p,now=Date.now()){
  const state=stateOf(p)
  const after=positiveTime(p.aiAfter)&&p.aiAfter>now
  const rank=Number.isInteger(p.aiPosition)&&p.aiPosition>0?' · position '+p.aiPosition:''
  switch(state){
    case 'working':return p.aiKind==='summary'?'Génération du résumé intelligent…':'Traduction en cours…'
    case 'queued':return 'Traduction en attente'+rank+(after?' · reprise le '+when(p.aiAfter):'')
    case 'retry':return !after?'Nouvelle tentative en attente':
      p.aiAfter-now<3600000?'Nouvelle tentative dans '+Math.ceil((p.aiAfter-now)/60000)+' min':
        'Nouvelle tentative le '+when(p.aiAfter)
    case 'quota':return 'Quota atteint'+(after?' · reprise estimée le '+when(p.aiAfter):'')
    case 'failed':return 'Traduction temporairement indisponible.'
    case 'original':return 'Texte déjà en français.'
    case 'ready':return p.aiKind==='summary'?'Résumé généré automatiquement.':'Traduction terminée'
    case 'partial':return 'Traduction partielle'+(after?' · prochain essai le '+when(p.aiAfter):'')
    default:return 'Traduction temporairement indisponible.'
  }
}
export function available(p,kind){
  const variant=kind==='summary'?p.summaryNotes:p.fullNotes
  if(validNotes(variant))return variant
  if(p.aiKind===kind&&stateOf(p)==='ready'&&validNotes(p.notes))return p.notes
}
// Texte brut uniquement. Ne pas traiter les instructions de code comme du
// balisage et ne jamais injecter de HTML fourni par un dépôt.
function plain(value){
  let fence=''
  const lines=[]
  for(let line of value.split('\n')){
    const marker=line.trimStart().slice(0,3)
    if(['```','~~~'].includes(marker)&&(!fence||marker===fence)){
      fence=fence?'':marker
      continue
    }
    if(!fence&&!/^(    |\t)/.test(line)){
      line=line.replace(/^ {0,3}#{1,6}\s+/,'').replace(/^(\s*)[-*+]\s+/,'$1• ')
        .replace(/`([^`]+)`|\*\*([^*]+)\*\*/g,(_,code,bold)=>code||bold)
    }
    lines.push(line)
  }
  return lines.join('\n')
}
const bullet=line=>plain(line).replace(/^• /,'')
export function translationCopy(p,view){
  const notes=view&&available(p,view)||p.notes
  if(!validNotes(notes))return ''
  return notes.map(([category,...lines])=>[plain(category),...lines.map(line=>'• '+bullet(line))].join('\n')).join('\n\n')
}
export function translationBlock(s,r,p,offline,choice=''){
  if(p.withdrawn)return '<p class="muted">Publication retirée.</p>'
  const mode=translationOptions(s,r).mode
  const state=stateOf(p)
  const selected=choice&&available(p,choice)
  const enabled=mode!=='original'||!!selected
  const notes=enabled?(selected||p.notes):[]
  const translated=validNotes(notes)
  const source=!!(p.original||p.detail||p.onlineOriginal)
  if(!source&&!translated)return '<p class="muted">L’auteur n’a pas fourni de notes pour cette version.</p>'
  const partial=(state==='partial'||p.aiStatus==='partial')&&!selected
  const pending=['working','queued','retry','quota'].includes(state)
  const kind=selected?choice:pending?'':p.aiKind
  const label=!translated?'Texte original':partial?'Traduction partielle':
    kind!=='original'&&treatment[kind]||'Notes en français'
  const sections=translated?notes.map(([category,...lines])=>
    '<h3>'+icon(/install/i.test(category)?'box':/perform/i.test(category)?'activity':/correct/i.test(category)?'check':/avert|incomp|import/i.test(category)?'warning':'plus',17)+
    e(plain(category))+'</h3><ul>'+lines.map(l=>'<li>'+e(bullet(l))+'</li>').join('')+'</ul>').join(''):''
  const pick=(key,title)=>{
    const active=translated&&kind===key&&!partial
    const ready=!!available(p,key)
    const disabled=!ready&&(mode==='original'||state==='original'||pending||offline||!source)
    return '<button type="button" class="chip'+(active?' chosen':'')+'" data-action="chooseTranslation" data-id="'+e(p.id)+
      '" data-view="'+key+'" aria-pressed="'+active+'"'+(disabled?' disabled':'')+'>'+title+'</button>'
  }
  const action=(key,mark,title)=>btn(key,icon(mark,18)+title,'row','',p.id)
  const status=mode!=='original'&&source?'<p role="status" class="sub" data-ai-status="'+e(p.id)+'">'+feedback(statusText(p),statusLevel(p))+'</p>':''
  const original=p.original?'<details'+(translated?'':' open')+'><summary>Texte original</summary>'+
    '<p class="original">'+e(plain(p.original))+'</p></details>':source?
    '<p class="muted">'+(offline?'Texte original consultable en ligne.':p.notesError?'Texte original indisponible.':'Chargement du texte original…')+'</p>'+
    (p.notesError&&!offline?action('refreshNotes','refresh','Recharger les notes'):''):''
  return '<div class="notes"><div class="translationHead"><strong>'+e(label)+'</strong>'+(s.demo?' · Démo':'')+status+'</div>'+
    (source?'<div class="translationViews">'+pick('summary','Résumé français')+pick('full','Traduction intégrale')+'</div>':'')+
    sections+(translated?action('copyTranslation','copy','Copier le texte traduit'):'')+
    (pending&&!selected&&translated?'<p class="muted">Dernière traduction disponible en attendant la nouvelle version.</p>':'')+
    original+(source&&mode!=='original'&&!['ready','original'].includes(state)&&!pending&&!offline?action('retryTranslation','refresh','Relancer la traduction'):'')+
    (mode==='original'&&r.active?btn('translationSettings',icon('settings',18)+'Réglages de traduction','row','',r.id):'')+'</div>'
}
