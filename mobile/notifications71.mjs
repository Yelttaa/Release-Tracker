// Libellés de l’écran verrouillé. Aucun chemin, URL, jeton ou corps brut.
import {find} from './domain.mjs'
import {preview} from './public/versions.js'
import {installLabels,methods,reasons} from './public/install72.js'

const safe=(v,n)=>typeof v==='string'&&v.length<=n&&!/[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]|https?:|github_pat_|gh[pousr]_|Bearer |ntfy\.|[\w.+-]+@[\w.-]+/i.test(v)?v.trim():''
const version=v=>typeof v==='string'&&/^[\w.+-]{1,90}$/.test(v)?safe(v,90):''
const date=new Intl.DateTimeFormat('fr-FR',{timeZone:'Europe/Paris',day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit'})
const size=new Intl.NumberFormat('fr-FR',{maximumFractionDigits:1})
const symbols={transfer:'✅',zip:'✅',extracted:'📦',failure:'❌',down:'⚠️',up:'🟢',withdrawn:'🗑️',pending:'⏳'}
export function presentation(s,n){
  const found=find(s,n.release,false)
  const r=found?.r||s.repos.find(r=>r.id===n.source)
  const p=found?.p
  const tag=version(p?.tag)
  const before=p&&(version(p.labPrevious)||version(r.releases.slice(r.releases.indexOf(p)+1).find(x=>!x.withdrawn&&x.tag!==p.tag)?.tag))
  const type=n.type==='health'&&n.availability?n.availability:n.type
  const mode=s.prefs.pushMode||'detailed'
  const test=n.trial||type==='test'
  const prefix=test?'[TEST V7] ':''
  if(mode==='private')return {title:prefix+'Release Tracker',body:'Une nouvelle alerte est disponible.'}
  const name=safe(r?.slug||r?.name,100)
  const compact=mode==='compact'
  let title=(symbols[type]||'🔔')+' '+(name||'Nouvelle alerte')
  const lines=[]
  const expiry=/^expiry-(30|7|1|0)$/.exec(type)
  if(type==='installation'){
    const mark={verified:'✅',ready:'📦',manual:'🛠️',changed:'⚠️',conflict:'⚠️',game:'🎮',error:'❌',restored:'↩️',reinstall:'⚠️',partial:'⚠️',ambiguous:'⚠️'}
    const next=version(n.tag),old=version(n.before)
    title=(mark[n.stage]||'📦')+' '+(name||'Installation')
    lines.push(n.stage==='verified'?'Installation vérifiée sur ton PC':
      n.stage==='ready'&&r?.repoType==='mod'?'Mod prêt à installer':
      n.stage==='game'?'Installation différée, jeu ouvert':installLabels[n.stage]||'Installation')
    lines.push(n.stage==='verified'&&old&&next&&old!==next?old+' → '+next:next)
    if(!compact){
      if(n.stage==='verified'&&n.backup)lines.push('Sauvegarde créée.')
      if(n.stage==='verified'&&n.reason==='reload')lines.push(reasons.reload)
      if(n.stage==='changed'&&methods[n.previousMethod]&&methods[n.method]&&n.previousMethod!==n.method)
        lines.push(methods[n.previousMethod]+' → '+methods[n.method])
      else if(['manual','conflict','changed','error','reinstall','partial','ambiguous'].includes(n.stage))
        lines.push(reasons[n.reason]||'Une intervention sur ton PC est nécessaire.')
    }
  }else if(expiry){
    title='🔐 Accès GitHub'
    lines.push(expiry[1]==='0'?'Jeton expiré':'Expiration du jeton · J−'+expiry[1])
    if(!compact)lines.push('Renouvelle le jeton dans Cloudflare.')
  }else if(type==='digest'){
    title='🔔 Bilan quotidien'
    lines.push(safe(n.summary,120)||'Ton récapitulatif est disponible.')
  }else if(type==='down'||type==='up'||type==='health'){
    lines.push(type==='up'?'Dépôt de nouveau accessible':type==='down'?'Dépôt inaccessible':'Changement de disponibilité du suivi.')
  }else if(type==='pending'){
    lines.push('Commande en attente du PC',tag)
  }else if(type==='withdrawn'){
    lines.push('Publication retirée',tag)
  }else if(type==='failure'){
    lines.push('Échec du téléchargement ou de la vérification',tag)
    if(!compact)lines.push('Consulte les transferts pour réessayer.')
  }else if(['transfer','zip','extracted'].includes(type)){
    const bytes=n.bytes
    lines.push(type==='transfer'?'Téléchargement et extraction terminés':type==='zip'?'Téléchargement terminé':'Extraction terminée')
    lines.push([tag,Number.isSafeInteger(bytes)&&bytes>0?(bytes<1024?bytes+' o':bytes<104858?size.format(bytes/1024)+' ko':size.format(bytes/1048576)+' Mo'):''].filter(Boolean).join(' · '))
    if(!compact){
      const ext=/^(ASI|DLL|INI|JSON|XML|LUA|LUAU|PAK|TXT|RAR|7Z|ZIP)$/.test(n.format)?n.format:''
      lines.push(type==='zip'&&ext?'Fichier '+ext+' disponible sur ton PC.':'Disponible sur ton PC.')
    }
  }else if(p){
    const status=preview(p)?'🟣 Préversion':'🟢 Version stable'
    const tags=before?before+' → '+tag:tag
    if(type==='reminder')title='⏰ '+(name||'Rappel')
    if(compact)lines.push(status+' · '+tag)
    else{
      lines.push(status,tags)
      if(Number.isFinite(p.at)&&p.at>0)lines.push('Publié le '+date.format(p.at).replace(/,?\s+(\d{2}:\d{2})$/,' à $1'))
      const translate=r.translate!==false&&(r.translationPrefs?.mode??s.translationPrefs?.mode)!=='original'
      if(translate&&p.preview71&&lines.join('\n').length+p.preview71.length<=158)
        lines.push(safe(p.preview71,116))
    }
  }else lines.push('Une nouvelle alerte est disponible.')
  return {title:prefix+title,body:lines.filter(Boolean).join('\n')}
}
