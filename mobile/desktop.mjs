// Projection privée du même catalogue pour les deux interfaces.
// Une extraction vérifiée prouve le téléchargement, jamais l’installation.
import {find,need,hours} from './domain.mjs'
import {versions,counts,statistics,timeline,preview} from './public/versions.js'
import {requests,smartAsset,restrictions73} from './install72.mjs'
import {declareExtraction} from './public/install72.js'

export function downloaded(s,j,automatic=false){
  if(j.state!=='done'||!j.verified||(!j.zipOnly&&!j.fileOnly&&(!j.extracted||!j.count))||!j.total||j.bytes!==j.total)return
  const source=find(s,j.release,false)
  const at=j.completedAt||j.at
  if(!source||!Number.isSafeInteger(at)||at<(source.r.downloadedAt||0))return
  if(at===source.r.downloadedAt&&(!automatic||source.r.downloadedRelease!==j.release))return
  Object.assign(source.r,{downloaded:source.p.tag,downloadedAt:at,downloadedRelease:j.release,extracted:!!j.extracted,
    downloadedJob:j.id,downloadRecycled:!!j.recycled,
    dateSource:j.completedAt?'journal':'relay'})
  const r=source.r
  if(automatic&&j.extracted&&!j.zipOnly&&!j.smart73&&declareExtraction(s,r)){
    r.local=r.downloaded;r.localOrigin='policy'
  }
}

export function desktop(s){
  // Seules les commandes au plafond réduit sont identifiées sur le client Windows.
  return {last:s.last,next:s.next,pc:s.pc,seen:s.seen,synced:s.synced,prefs:s.prefs,counts:counts(s),
    restrictions73:restrictions73(s),
    translationPrefs:s.translationPrefs,translationStats:s.translationStats,
    activity:timeline(s),statistics:{7:statistics(s,7),30:statistics(s,30)},monitor:s.monitor,
    recent:s.repos.filter(r=>r.active).flatMap(r=>r.releases.filter(p=>!p.withdrawn).map(p=>({id:r.id,tag:p.tag,at:p.at}))).sort((a,b)=>b.at-a.at).slice(0,3),
    commands:s.commands.map(({target,kind,file})=>({target,kind,file})),installRequests:requests(s),
    repos:s.repos.map(r=>({id:r.id,repo:r.owner+'/'+r.slug,name:r.name,star:r.star,active:r.active,approved:r.approved,failed:r.failed,
      repoType:r.repoType||'unknown',repoTypeManual:!!r.repoTypeManual,assetPolicy:r.assetPolicy,translationPrefs:r.translationPrefs,
      repoTypeConflict:r.repoTypeConflict,lastInstalledAt:r.lastInstalledAt,smartAsset:smartAsset(s,r),smartIssue:r.smartIssue,
      browserExtension72:!!r.browserExtension72||r.repoType==='extension',
      install72:r.install72,installState:r.installState,downloadOnly:r.downloadOnly,extracted:r.extracted,downloadRecycled:r.downloadRecycled,
      summary:versions(r),silentHours:r.silentHours,mute:r.mute,transferAlert:r.transferAlert,translate:r.translate,days:r.days,category:r.category,followBeta:r.followBeta,zipOnly:r.zipOnly,installAfter:r.installAfter,ignore:r.ignore,
      local:r.local,localOrigin:r.localOrigin,verifiedTag:r.verifiedTag,verifiedAt:r.verifiedAt,tag:r.tag,downloaded:r.downloaded,downloadedAt:r.downloadedAt,dateSource:r.dateSource,checked:r.readAt,
      releases:r.releases.map(p=>({id:p.id,tag:p.tag,at:p.at,beta:p.beta,prerelease:preview(p),missing:!!p.missing,labOnly:!!p.labOnly,
        ambiguousAssets:p.ambiguousAssets,
        aiState:p.aiState,aiKind:p.aiKind,aiAfter:p.aiAfter,aiPosition:p.aiPosition,
        read:p.read,dismissed:p.dismissed,withdrawn:p.withdrawn,file:p.withdrawn?null:p.file,size:p.size,archives:p.withdrawn?null:p.archives,
        detail:p.detail,aiRevision:p.aiRevision,aiStatus:p.aiStatus,notes:p.withdrawn?'Publication retirée.':(r.translate!==false&&p.notes.length?p.notes.flat().join('\n'):p.original||'').slice(0,900)}))})),
    jobs:s.jobs.map(({id,release,file,at,state,percent,verified,zipOnly,fileOnly,extracted,count,speed,bytes,total,extraction,recycled,cleanupAt})=>
      ({id,release,file,at,state,percent,verified,zipOnly,fileOnly,extracted,count,speed,bytes,total,extraction,recycled,cleanupAt})),
    notices:s.notices.filter(n=>!n.deferred&&!n.recipient&&n.type!=='test')
      .map(({id,release,at,type,text})=>({id,release,at,type,text}))}
}

// Import ponctuel par le client Windows. Ne jamais écraser une saisie récente.
export function seed(db,items,now,declare,legacy){
  if(legacy){
    need(!db.trial||db.trial.finished||!db.trial.closed&&db.trial.end<=now,'Campagne en cours',409)
    const s=db.s
    need(!s.commands.length&&s.jobs.every(j=>['done','error','cancelled'].includes(j.state)),'Transferts en cours',409)
    need(Array.isArray(items)&&items.length===s.repos.filter(r=>r.active).length&&items.length<=20)
    need(new Set(items.map(i=>i.id)).size===items.length)
    need(items.every(i=>s.repos.some(r=>r.active&&r.id===i.id)))
    if(db.legacyImported)return {ok:true,imported71:true}
    const {prefs,rules,transfers}=legacy
    need(Array.isArray(rules)&&Array.isArray(transfers)&&rules.length===items.length&&transfers.length<=200)
    for(const [k,v] of Object.entries(prefs)){
      need(['zipOnly','keepZip','confirmTransfer','notifyFailure'].includes(k)&&typeof v==='boolean')
      s.prefs[k]??=v
    }
    for(const rule of rules){
      const r=s.repos.find(r=>r.id===rule.id&&r.active)
      need(r)
      for(const [k,v] of Object.entries(rule)){
        if(k==='id')continue
        if(k==='days'){
          r.days??={}
          need(v&&typeof v==='object'&&Object.keys(v).length<=30)
          for(const [d,row] of Object.entries(v)){
            need(/^\d{4}-\d{2}-\d{2}$/.test(d)&&Array.isArray(row)&&row.length===3&&
              row.every(n=>Number.isSafeInteger(n)&&n>=0&&n<=10000)&&row[1]<=row[0])
            r.days[d]??=row
          }
          continue
        }
        if(k==='ignore')need(typeof v==='string'&&/^[a-zA-Z0-9][a-zA-Z0-9_.+-]{0,89}$/.test(v))
        else if(k==='silentHours')need(hours(v))
        else need(['translate','mute','transferAlert','zipOnly'].includes(k)&&typeof v==='boolean')
        if(!Object.hasOwn(r,k))r[k]=v
      }
    }
    const records=transfers.map(({source,tag,at,total})=>{
      need(s.repos.some(r=>r.active&&r.id===source)&&typeof tag==='string'&&/^[a-zA-Z0-9][a-zA-Z0-9_.+-]{0,89}$/.test(tag))
      need(Number.isSafeInteger(at)&&at>0&&at<=now+300000&&Number.isSafeInteger(total)&&total>0&&total<=1073741824)
      return {source,tag,at,total}
    })
    s.transfers71=[...records,...(s.transfers71||[])]
    db.legacyImported=true
  }
  need(!db.trial||db.trial.end<=now,'Comparaison en cours',409)
  need(Array.isArray(items)&&items.length<=20)
  const s=db.s
  for(const item of items){
    const r=s.repos.find(v=>v.id===item?.id&&v.active&&(v.approved||legacy))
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
        delete r.downloadedJob;delete r.downloadRecycled
        r.dateSource=item.dateSource||'journal'
        r.downloadedRelease=r.releases.find(p=>p.tag===item.downloaded)?.id
        r.extracted=item.extracted===true
      }
    }
    r.migrated71=true
  }
  if(declare===true&&items.length&&!db.profile71Initialized&&s.prefs.installAfter==null)s.prefs.installAfter=true
  if(items.length)db.profile71Initialized=true
  return legacy?{ok:true,imported71:true}:{ok:true}
}

// Seul le client PC authentifié peut produire une vérification par fichiers.
// Une déclaration concurrente est conservée, même en cas de divergence.
export function files(s,b,now){
  const r=s.repos.find(v=>v.id===b.target&&v.active&&v.approved)
  need(r,'Dépôt non autorisé',403)
  const tag=b.tag
  need(tag===null||typeof tag==='string'&&/^[a-zA-Z0-9][a-zA-Z0-9_.+-]{0,89}$/.test(tag))
  need((r.local??null)===b.before&&(r.verifiedAt??null)===b.previous,'État modifié',409)
  if(tag&&(!r.local||r.localOrigin==='files')){
    r.local=tag;r.localOrigin='files'
  }else if(!tag&&r.localOrigin==='files'){
    r.local=null;r.localOrigin='cleared'
  }
  r.verifiedTag=tag
  r.verifiedAt=now
  return {ok:true}
}
