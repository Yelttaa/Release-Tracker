// Projection privée du même catalogue pour les deux interfaces.
// Une extraction vérifiée prouve le téléchargement, jamais l’installation.
import {find,need} from './domain.mjs'
import {versions,counts} from './public/versions.js'

export function downloaded(s,j,automatic=false){
  if(j.state!=='done'||!j.verified||!j.extracted||!j.count||!j.total||j.bytes!==j.total)return
  const source=find(s,j.release,false)
  if(!source||!Number.isSafeInteger(j.at)||j.at<=(source.r.downloadedAt||0))return
  Object.assign(source.r,{downloaded:source.p.tag,downloadedAt:j.at,downloadedRelease:j.release})
  const r=source.r
  if(automatic&&(r.installAfter??s.prefs.installAfter)){
    r.local=r.downloaded;r.localOrigin='policy'
  }
}

export function desktop(s){
  // Pas d’identité mobile, de cookie, de clé Web Push, de commande ni d’URL de fichier.
  return {last:s.last,next:s.next,pc:s.pc,seen:s.seen,synced:s.synced,prefs:s.prefs,counts:counts(s),
    commands:s.commands.map(({target,kind})=>({target,kind})),
    repos:s.repos.map(r=>({id:r.id,repo:r.owner+'/'+r.slug,name:r.name,star:r.star,active:r.active,approved:r.approved,
      summary:versions(r),category:r.category,followBeta:r.followBeta,installAfter:r.installAfter,ignore:r.ignore,
      local:r.local,tag:r.tag,downloaded:r.downloaded,downloadedAt:r.downloadedAt,checked:r.readAt,
      releases:r.releases.map((p,i)=>({id:p.id,tag:p.tag,at:p.at,beta:p.beta,read:p.read,dismissed:p.dismissed,file:p.file,size:p.size,
        notes:i<4?(p.notes.length?p.notes.flat().join('\n'):p.original||'').slice(0,1700):''}))})),
    jobs:s.jobs.map(({id,release,at,state,percent,verified,extracted,count,speed,bytes,total,extraction})=>
      ({id,release,at,state,percent,verified,extracted,count,speed,bytes,total,extraction})),
    notices:s.notices.filter(n=>!n.deferred&&!n.recipient&&n.type!=='test')
      .map(({id,release,at,type,text})=>({id,release,at,type,text}))}
}

export function desktopStar(s,b){
  const r=s.repos.find(r=>r.id===b.target)
  need(r&&r.approved===true&&r.active&&typeof b.value==='boolean'&&typeof b.expected==='boolean')
  need(r.star===b.expected||r.star===b.value,'Favori modifié entre-temps',409)
  r.star=b.value
  return {star:r.star}
}
