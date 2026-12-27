// Projection privée du même catalogue pour les deux interfaces.
// Une extraction vérifiée prouve le téléchargement, jamais l’installation.
import {find,need} from './domain.mjs'
import {versions,counts} from './public/versions.js'

export function downloaded(s,j,automatic=false){
  if(j.state!=='done'||!j.verified||!j.extracted||!j.count||!j.total||j.bytes!==j.total)return
  const source=find(s,j.release,false)
  const at=j.completedAt||j.at
  if(!source||!Number.isSafeInteger(at)||at<=(source.r.downloadedAt||0))return
  Object.assign(source.r,{downloaded:source.p.tag,downloadedAt:at,downloadedRelease:j.release,extracted:true,
    dateSource:j.completedAt?'journal':'relay'})
  const r=source.r
  if(automatic&&(r.installAfter??s.prefs.installAfter)){
    r.local=r.downloaded;r.localOrigin='policy'
  }
}

export function desktop(s){
  // Pas d’identité mobile, de cookie, de clé Web Push, d’identité de commande ni d’URL de fichier.
  return {last:s.last,next:s.next,pc:s.pc,seen:s.seen,synced:s.synced,prefs:s.prefs,counts:counts(s),
    commands:s.commands.map(({target,kind})=>({target,kind})),
    repos:s.repos.map(r=>({id:r.id,repo:r.owner+'/'+r.slug,name:r.name,star:r.star,active:r.active,approved:r.approved,
      summary:versions(r),days:r.days,category:r.category,followBeta:r.followBeta,installAfter:r.installAfter,ignore:r.ignore,
      local:r.local,tag:r.tag,downloaded:r.downloaded,downloadedAt:r.downloadedAt,dateSource:r.dateSource,checked:r.readAt,
      releases:r.releases.map((p,i)=>({id:p.id,tag:p.tag,at:p.at,beta:p.beta,read:p.read,dismissed:p.dismissed,file:p.file,size:p.size,
        notes:i<4?(p.notes.length?p.notes.flat().join('\n'):p.original||'').slice(0,1700):''}))})),
    jobs:s.jobs.map(({id,release,at,state,percent,verified,extracted,count,speed,bytes,total,extraction})=>
      ({id,release,at,state,percent,verified,extracted,count,speed,bytes,total,extraction})),
    notices:s.notices.filter(n=>!n.deferred&&!n.recipient&&n.type!=='test')
      .map(({id,release,at,type,text})=>({id,release,at,type,text}))}
}

// Import ponctuel par le client Windows. Ne jamais écraser une saisie récente.
export function seed(db,items,now){
  need(!db.trial||db.trial.end<=now,'Comparaison en cours',409)
  need(Array.isArray(items)&&items.length<=20)
  const s=db.s
  for(const item of items){
    const r=s.repos.find(v=>v.id===item?.id&&v.active&&v.approved)
    need(r&&Object.keys(item).every(k=>['id','installed','category','downloaded','at','extracted','dateSource'].includes(k)))
    if(r.migrated71)continue
    if(item.installed&&!r.local&&!r.localOrigin){
      need(typeof item.installed==='string'&&/^[a-zA-Z0-9][a-zA-Z0-9_.+-]{0,89}$/.test(item.installed))
      r.local=item.installed;r.localOrigin='windows'
    }
    if(item.category&&r.category==null){
      need(typeof item.category==='string'&&/^[\p{L}\p{M}\d _+.-]{1,40}$/u.test(item.category))
      r.category=item.category
    }
    if(item.downloaded){
      need(typeof item.downloaded==='string'&&/^[\w.+-]{1,90}$/.test(item.downloaded)&&
        !['.','..'].includes(item.downloaded)&&(item.at==null||Number.isSafeInteger(item.at)&&item.at>0&&item.at<=now+300000))
      need(item.dateSource===undefined||item.dateSource==='extraction')
      if(!r.downloaded||item.at>(r.downloadedAt||0)){
        r.downloaded=item.downloaded;r.downloadedAt=item.at||null
        r.dateSource=item.dateSource||'journal'
        r.downloadedRelease=r.releases.find(p=>p.tag===item.downloaded)?.id
        r.extracted=item.extracted===true
      }
    }
    r.migrated71=true
  }
  return {ok:true}
}
