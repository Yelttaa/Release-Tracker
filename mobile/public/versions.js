// Un seul calcul pour la PWA et la projection lue par Qt.
function parse(v){
  const m=/^v?(0|[1-9]\d*)(?:\.(0|[1-9]\d*))?(?:\.(0|[1-9]\d*))?(?:-([\da-z-]+(?:\.[\da-z-]+)*))?(?:\+[\da-z-]+(?:\.[\da-z-]+)*)?$/i.exec(v||'')
  if(!m)return null
  return [m.slice(1,4).map(n=>BigInt(n||0)),m[4]?.replace(/^(alpha|beta|rc)(\d+)$/i,'$1.$2').split('.')||[]]
}
export function compare(a,b){
  if(!a||!b)return null
  if(a===b)return 0
  const x=parse(a),y=parse(b)
  if(!x||!y)return null
  for(let i=0;i<3;i++)if(x[0][i]!==y[0][i])return x[0][i]>y[0][i]?1:-1
  const p=x[1],q=y[1]
  if(!p.length||!q.length)return Math.sign(q.length-p.length)
  for(let i=0;i<Math.min(p.length,q.length);i++){
    if(p[i]===q[i])continue
    const a=/^\d+$/.test(p[i]),b=/^\d+$/.test(q[i])
    if(a!==b)return a?-1:1
    if(a&&BigInt(p[i])===BigInt(q[i]))continue
    return (a?BigInt(p[i])>BigInt(q[i]):p[i]>q[i])?1:-1
  }
  return Math.sign(p.length-q.length)
}
export const preview=p=>!!p.beta||!!parse(p.tag)?.[1].length
export function installation(r){
  if(r.local&&r.verifiedTag===r.local)return 'Vérifiée par fichiers'
  if(r.localOrigin==='policy'&&r.local)return 'Déclarée après extraction'
  if(r.local)return 'Déclarée'
  return 'Non renseignée'
}
export function versions(r){
  const releases=(r.releases||[]).filter(p=>!p.withdrawn)
  const stable=releases.find(p=>!preview(p)),beta=releases.find(preview)
  const candidate=releases.find(p=>r.followBeta||!preview(p))
  const tag=candidate?.tag||(!releases.length?r.tag:null)
  const baseline=r.local||r.downloaded
  const difference=compare(tag,baseline)
  const update=!!(r.active&&tag&&tag!==r.ignore&&difference===1)
  const status=!r.active?'Hors suivi':update?'Mise à jour disponible':
    r.local&&difference===0?(candidate&&preview(candidate)?'À jour (préversion)':'À jour (stable)'):
    r.local?'Installée':r.downloaded?(r.extracted!==false&&r.downloadedAt?'Extraite':'Téléchargée'):
    !tag&&beta?'Préversion disponible':tag?'Disponible':'Version inconnue'
  return {stable:stable?.tag,beta:beta?.tag,tag,update,status,installation:installation(r)}
}
export function counts(s){
  const a=s.repos.filter(r=>r.active)
  return {tracked:a.length,stars:a.filter(r=>r.star).length,installed:a.filter(r=>r.local).length,
    updates:a.filter(r=>versions(r).update).length,downloads:s.jobs.filter(j=>j.state==='done').length+(s.transfers71||[]).length,
    failed:a.filter(r=>r.failed).length,active:s.jobs.filter(j=>!['error','done','cancelled'].includes(j.state)).length,
    pending:s.commands.filter(c=>c.kind==='download').length+s.jobs.filter(j=>j.state==='queued').length,
    releases:a.reduce((n,r)=>n+r.releases.length,0)}
}

// Les jours de contrôle sont bornés en UTC. Une absence de mesures reste inconnue.
export function statistics(s,days,now=Date.now()){
  const start=new Date(now-(days-1)*86400000).toISOString().slice(0,10)
  let attempts=0,errors=0
  const top=[]
  for(const r of s.repos.filter(r=>r.active)){
    let n=0,measured=false
    for(const [date,v] of Object.entries(r.days||{})){
      if(date<start)continue
      attempts+=v[0];errors+=v[1];n+=v[2];measured=true
    }
    if(measured)top.push([n,r.name])
  }
  top.sort((a,b)=>b[0]-a[0]||a[1].localeCompare(b[1],'fr'))
  const from=Date.parse(start+'T00:00:00Z')
  const done=[...(s.transfers71||[]),...s.jobs.filter(j=>j.state==='done')]
    .filter(j=>(j.completedAt||j.at)>=from)
  const size=j=>j.total||Math.round((s.repos.flatMap(r=>r.releases).find(p=>p.id===j.release)?.size||0)*1048576)
  return {success:attempts?(100*(attempts-errors)/attempts).toFixed(2).replace('.',',')+' %':'—',
    top:top.slice(0,5),downloads:done.length,bytes:done.reduce((sum,j)=>sum+size(j),0)}
}
export function timeline(s){
  const imported=(s.transfers71||[]).map(j=>({at:j.at,icon:'download',source:j.source,
    text:'Téléchargement Windows · '+(s.repos.find(r=>r.id===j.source)?.name||'Archive')+' '+j.tag}))
  return [...s.activity,...imported].sort((a,b)=>b.at-a.at)
}
