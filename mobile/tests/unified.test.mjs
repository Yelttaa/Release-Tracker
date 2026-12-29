import test from 'node:test'
import assert from 'node:assert/strict'
import {randomUUID,randomBytes} from 'node:crypto'
import {initial,hash,route,advance,mergeFeed} from '../connected.mjs'
import {digest} from '../domain.mjs'
import {presentation} from '../notifications71.mjs'
import {counts,versions,compare} from '../public/versions.js'
import {enqueue,replay} from '../public/outbox.js'

function devices(){
  let now=Date.now()
  const key=randomBytes(32).toString('base64url'),env={PC_HASH:hash(key)},db=initial(now)
  let session
  const send=(path,input)=>route(db,{path:'/api/'+path,body:{...input,nonce:randomUUID(),stamp:now},session,
    auth:path==='pc'?'Bearer '+key:undefined},env,now)
  const pc=(op,fields={})=>send('pc',{op,...fields})
  session=send('join',pc('pair')).cookie
  const mobile=(kind,target,value)=>send('action',{kind,target,value})
  const win=(kind,target,value)=>pc('desktop-action',{kind,target,value})
  const repo={repo:'demo/atlas',bootstrap:[{id:7,tag_name:'v2.0.0',body:'Essai',published_at:new Date(now).toISOString(),
      assets:[{name:'release.zip',id:10,size:10}]}]}
  pc('poll',{sources:[repo]})
  return {pc,mobile,win,db,id:db.s.repos[0].id,state:()=>send('state',{}),advance(ms){advance(db,now+=ms)}}
}

test('Comparaison numérique, versions stables, préversions et tags non comparables',()=>{
  assert.equal(compare('v1.10.0','1.9'),1)
  assert.equal(compare('2.3.4-beta10','v2.3.4-beta2'),1)
  assert.equal(compare('2.3.4-rc.2','2.3.4'),-1)
  assert.equal(compare('2.3.4+abc','v2.3.4'),0)
  assert.equal(compare('build42','nightly'),null)
  const r={local:'v1.0',active:true,releases:[{tag:'v2.0-beta.1',beta:true},{tag:'v1.0.0'}]}
  assert.equal(versions(r).update,false)
  r.followBeta=true
  assert.equal(versions(r).update,true)
  r.ignore='v2.0-beta.1'
  assert.equal(versions(r).update,false)
})
test('Préversion signalée par le tag seul, cohérente sur les deux appareils, dans le push et le récapitulatif',()=>{
  const t=devices(),s=t.db.s,r=s.repos[0],now=Date.now()+1000
  const item={id:8,tag_name:'v3.0.0-beta.1',prerelease:false,body:'Essai',published_at:new Date(now).toISOString(),
    assets:[{id:11,name:'demo.zip',size:128}]}
  r.followBeta=true
  const refresh=()=>mergeFeed(s,r,Object.assign([item],{complete:false}),now)
  refresh()
  for(const view of [t.state(),t.pc('desktop')]){
    const release=view.repos[0].releases.find(p=>p.id==='gh-8')
    assert.equal(release.beta,true)
  }
  assert.equal(r.releases[0].beta,false)
  assert.match(presentation(s,s.notices[0]).body,/Préversion/)
  t.db.devices[0].subscription={}
  assert.throws(()=>t.pc('test-push',{release:'gh-8'}),/Publication stable indisponible/)
  Object.assign(s.prefs,{digest:true,digestAt:'00:00',digestEmpty:true})
  r.followBeta=false
  digest(s,now)
  assert.match(s.notices[0].summary,/^0 publication/)
  r.followBeta=true
  const count=s.notices.length
  item.prerelease=true
  refresh()
  item.prerelease=false
  refresh()
  assert.equal(s.notices.length,count)
  item.tag_name='v3.0.0'
  refresh()
  assert.match(s.notices[0].text,/Version devenue stable/)
  assert.match(presentation(s,s.notices[0]).body,/Version stable/)
})
test('Ajout mobile, retrait Windows, favoris, préférences, lecture et compteurs communs',()=>{
  const t=devices()
  t.mobile('add','','https://github.com/demo/Boreal')
  const added=t.pc('desktop').repos[0]
  assert.equal(added.approved,false)
  t.win('change',added.id,{field:'active',before:true,next:false})
  assert.equal(t.state().repos[0].active,false)
  t.mobile('change',t.id,{field:'star',before:false,next:true})
  assert.equal(t.pc('desktop').repos[1].star,true)
  t.win('change',t.id,{field:'star',before:true,next:false})
  t.win('change','gh-7',{field:'read',before:true,next:false})
  t.win('change','global',{field:'installAfter',before:null,next:true})
  assert.equal(t.state().repos[1].releases[0].read,false)
  assert.equal(t.state().prefs.installAfter,true)
  assert.deepEqual(t.pc('desktop').counts,counts(t.state()))
})
test('Un conflit préserve la modification distante. Une répétition identique reste sans effet',()=>{
  const t=devices(),edit={field:'category',before:null,next:'Audio'}
  t.win('change',t.id,edit)
  t.win('change',t.id,edit)
  assert.throws(()=>t.mobile('change',t.id,{...edit,next:'Outils'}),/Conflit/)
  assert.equal(t.state().repos[0].category,'Audio')
  assert.throws(()=>t.win('change',t.id,{field:'local',before:null,next:'../abc'}))
  assert.throws(()=>t.win('change',t.id,{field:'__proto__',before:null,next:'x'}))
})
test('File hors ligne, réouverture et modification du même champ',()=>{
  const t=devices(),edit={target:t.id,value:{field:'category',before:null,next:'A'}}
  let q=enqueue([],edit)
  q=enqueue(q,{...edit,value:{field:'category',before:'A',next:'B'}})
  const s=structuredClone(t.state())
  replay(s,JSON.parse(JSON.stringify(q)))
  assert.equal(s.repos[0].category,'B')
  assert.equal(q.length,1)
  assert.equal(q[0].value.before,null)
  t.mobile('change',t.id,q[0].value)
  assert.equal(t.pc('desktop').repos[0].category,'B')
})
test('Téléchargement depuis Windows et nouvelle copie depuis le téléphone, sans double commande',()=>{
  const t=devices()
  t.win('download','gh-7')
  assert.throws(()=>t.mobile('download','gh-7'))
  t.advance(100000)
  const c=t.pc('poll').command
  assert.equal(c.kind,'download')
  t.pc('poll',{ack:c.id,accepted:true,reports:[{id:c.id,state:'done',seq:1,count:2,verified:true,extracted:true,bytes:10,speed:0}]})
  assert.equal(t.state().repos[0].local,null)
  assert.equal(t.pc('desktop').repos[0].downloaded,'v2.0.0')
  t.mobile('change',t.id,{field:'installAfter',before:null,next:true})
  t.mobile('again','gh-7')
  assert.throws(()=>t.mobile('again','gh-7'))
  t.advance(1000)
  const again=t.pc('poll').command
  assert.equal(again.repeat,true)
  t.pc('poll',{ack:again.id,accepted:true,reports:[{id:again.id,state:'done',seq:1,count:2,verified:true,extracted:true,bytes:10,speed:0}]})
  assert.equal(t.state().repos[0].local,'v2.0.0')
  t.mobile('change',t.id,{field:'local',before:'v2.0.0',next:'v1.0.1'})
  t.pc('poll',{sources:[{repo:'demo/atlas',local:null}]})
  assert.equal(t.pc('desktop').repos[0].local,'v1.0.1')
  assert.equal(t.state().jobs.length,2)
})

test('Import différé, authentifié, sans réémission ni écrasement de la saisie manuelle',()=>{
  const t=devices()
  const items=[{id:t.id,downloaded:'v1.0',installed:'v0.9',at:10,extracted:true,category:'Audio'}]
  t.db.trial={end:Date.now()+900000}
  assert.throws(()=>t.pc('desktop-seed',{items}),/Comparaison/)
  t.db.trial.end=1
  assert.throws(()=>t.pc('desktop-seed',{items:[{...items[0],folder:'personnel'}]}))
  const before=t.state().notices.length
  t.pc('desktop-seed',{items})
  const first=t.pc('desktop')
  assert.equal(first.repos[0].downloaded,'v1.0')
  assert.equal(first.repos[0].local,'v0.9')
  assert.equal(t.pc('desktop',{revision:first.revision}).unchanged,true)
  t.mobile('change',t.id,{field:'local',before:'v0.9',next:'v0.8'})
  t.pc('desktop-seed',{items})
  assert.equal(t.state().repos[0].local,'v0.8')
  assert.equal(t.state().notices.length,before)
})

test('Le jour de la reconnexion ne remplace pas celui du transfert terminé hors connexion',()=>{
  const t=devices(),completedAt=Date.now()
  t.win('download','gh-7')
  const c=t.pc('poll').command
  t.pc('poll',{ack:c.id,accepted:true})
  t.advance(86400000)
  const report={id:c.id,state:'done',seq:4,verified:true,extracted:true,count:1,bytes:10,speed:0,completedAt}
  t.pc('poll',{reports:[report]})
  t.pc('poll',{reports:[report]})
  assert.equal(t.pc('desktop').repos[0].downloadedAt,completedAt)
  assert.equal(t.state().repos[0].downloadedAt,completedAt)
  assert.equal(t.state().notices.filter(n=>n.type==='transfer').length,1)
})

test('Un tag certain sans date reste disponible sans heure inventée',()=>{
  for(const stamp of [{at:null},{at:5000,dateSource:'extraction'}]){
    const t=devices()
    t.pc('desktop-seed',{items:[{id:t.id,downloaded:'v1.0',extracted:true,...stamp}]})
    assert.equal(t.state().repos[0].downloaded,'v1.0')
    assert.equal(t.pc('desktop').repos[0].downloadedAt,stamp.at)
    assert.equal(t.state().repos[0].dateSource,stamp.dateSource||'journal')
  }
})

test('Le PC peut prouver une version et retirer sa preuve sans effacer une déclaration concurrente',()=>{
  const t=devices()
  const call=(tag,before,previous)=>t.pc('desktop-files',{target:t.id,tag,before,previous})
  assert.throws(()=>t.mobile('desktop-files',t.id,'v2.0.0'))
  assert.throws(()=>t.mobile('change',t.id,{field:'verifiedTag',before:null,next:'v2.0.0'}))
  assert.throws(()=>call('../data',null,null))
  call('v2.0.0',null,null)
  const r=t.pc('desktop').repos[0]
  assert.equal(r.local,'v2.0.0')
  assert.equal(r.summary.installation,'Vérifiée par fichiers')
  t.mobile('change',t.id,{field:'local',before:'v2.0.0',next:'v1.0'})
  assert.throws(()=>call(null,'v2.0.0',r.verifiedAt),/modifié/)
  call(null,'v1.0',r.verifiedAt)
  assert.equal(t.state().repos[0].local,'v1.0')
  assert.equal(t.pc('desktop').repos[0].summary.installation,'Déclarée')
})

test('Un écart de fichiers retire une version issue uniquement d’une comparaison',()=>{
  const t=devices()
  t.pc('desktop-files',{target:t.id,tag:'v2.0.0',before:null,previous:null})
  const r=t.pc('desktop').repos[0]
  t.pc('desktop-files',{target:t.id,tag:null,before:r.local,previous:r.verifiedAt})
  assert.equal(t.state().repos[0].local,null)
  assert.equal(t.pc('desktop').counts.installed,0)
})

test('La préférence du profil ne déclare que les prochaines extractions et reste modifiable',()=>{
  const t=devices(),items=[{id:t.id,downloaded:'v1.0',at:10,extracted:true}]
  t.pc('desktop-seed',{items,declare:true})
  assert.equal(t.state().prefs.installAfter,true)
  assert.equal(t.state().repos[0].local,null)
  t.win('download','gh-7')
  const c=t.pc('poll').command
  t.pc('poll',{ack:c.id,accepted:true,reports:[{id:c.id,state:'done',seq:1,count:2,verified:true,extracted:true,bytes:10,speed:0}]})
  const r=t.pc('desktop').repos[0]
  assert.equal(r.summary.installation,'Déclarée après extraction')
  assert.equal(r.verifiedTag,undefined)
  t.mobile('change','global',{field:'installAfter',before:true,next:false})
  t.pc('desktop-seed',{items,declare:true})
  assert.equal(t.state().prefs.installAfter,false)
})

test('Préférences par dépôt pour les alertes et la traduction partagées par les deux écrans',()=>{
  const t=devices()
  for(const [field,next] of [['transferAlert',false],['mute',true],['translate',false]]){
    t.mobile('change',t.id,{field,before:null,next})
    assert.equal(t.pc('desktop').repos[0][field],next)
  }
  t.win('download','gh-7')
  const c=t.pc('poll').command
  t.pc('poll',{ack:c.id,accepted:true,reports:[{id:c.id,state:'done',seq:1,count:2,verified:true,extracted:true,bytes:10,speed:0}]})
  assert.equal(t.state().notices.filter(n=>n.type==='transfer').length,0)
  assert.equal(t.state().repos[0].downloaded,'v2.0.0')
})

test('ZIP seul vérifié, réglage figé à la prise en charge et aucun marquage automatique',()=>{
  const t=devices()
  t.win('change','global',{field:'installAfter',before:null,next:true})
  t.mobile('change',t.id,{field:'zipOnly',before:null,next:true})
  t.mobile('download','gh-7')
  const c=t.pc('poll').command
  assert.equal(c.zipOnly,true)
  t.win('change',t.id,{field:'zipOnly',before:true,next:null})
  assert.equal(t.pc('poll').command.zipOnly,true)
  t.pc('poll',{ack:c.id,accepted:true})
  const report={id:c.id,state:'done',seq:4,verified:true,extracted:false,removed:false,count:0,bytes:10,speed:0}
  assert.throws(()=>t.pc('poll',{reports:[{...report,removed:true}]}))
  t.pc('poll',{reports:[report]})
  t.pc('poll',{reports:[report]})
  const r=t.pc('desktop').repos[0]
  assert.equal(r.downloaded,'v2.0.0')
  assert.ok(!r.local)
  assert.equal(t.state().repos[0].extracted,false)
  assert.equal(t.state().notices.filter(n=>n.type==='zip').length,1)
  t.mobile('folder',c.id)
  assert.equal(t.pc('poll').command.target,c.id)
})

test('Tableaux de bord, chronologie, vérification manuelle et statistiques UTC identiques',async()=>{
  const {statistics,timeline}=await import('../public/versions.js')
  const t=devices()
  const day=new Date().toISOString().slice(0,10)
  t.db.s.repos[0].days={[day]:[4,1,2]}
  t.db.s.repos[0].failed=true
  t.db.s.transfers71=[{source:t.id,at:Date.now(),tag:'v1',total:400}]
  const pc=t.pc('desktop'),phone=t.state()
  assert.deepEqual(pc.counts,counts(phone))
  assert.equal(pc.counts.failed,1)
  assert.deepEqual(pc.activity,timeline(phone))
  for(const days of [7,30])assert.deepEqual(pc.statistics[days],statistics(phone,days))
  assert.equal(pc.statistics[7].success,'75,00 %')
  assert.equal(pc.statistics[7].bytes,400)
  assert.equal(pc.recent[0].tag,phone.repos[0].releases[0].tag)
  assert.equal(t.win('check').scan,true)
  assert.throws(()=>t.mobile('check'),{status:429})
})

test('Reprise contrôlée des règles et des historiques sans notification rétroactive',()=>{
  const t=devices(),before=t.pc('desktop')
  const legacy={prefs:{zipOnly:true,keepZip:true},rules:[{id:t.id,zipOnly:false,silentHours:[22,6]}],
    transfers:[{source:t.id,tag:'v1',total:22,at:Date.now(),path:'ne jamais copier'}]}
  const seed=revision=>t.pc('desktop-seed',{revision,legacy,items:[{id:t.id}]})
  assert.throws(()=>seed('old'),{status:409})
  assert.ok(seed(before.revision).imported71)
  assert.ok(seed(t.pc('desktop').revision).imported71)
  assert.equal(t.state().notices.length,0)
  assert.equal(t.state().transfers71.length,1)
  assert.ok(!JSON.stringify(t.state()).includes('ne jamais copier'))
  assert.equal(t.state().prefs.zipOnly,true)
  assert.equal(t.pc('desktop').repos[0].zipOnly,false)
  assert.deepEqual(t.pc('desktop').repos[0].silentHours,[22,6])
  t.mobile('change',t.id,{field:'silentHours',before:[22,6],next:null})
  assert.equal(t.pc('desktop').repos[0].silentHours,null)
})
test('Retirer du suivi libère la place et conserve les données',()=>{
  const t=devices()
  for(let i=1;i<20;i++)t.mobile('add','','https://github.com/demo/r'+i)
  const r=t.state().repos[0]
  assert.throws(()=>t.mobile('add','','https://github.com/demo/bis'))
  t.mobile('follow',r.id,false)
  t.mobile('add','','https://github.com/demo/bis')
  assert.equal(t.pc('desktop').counts.tracked,20)
  assert.equal(t.state().repos.find(v=>v.id===r.id).active,false)
  assert.throws(()=>t.mobile('follow',r.id,true))
})

test('Choix d’une archive parmi plusieurs fichiers publiés et refus d’un fichier étranger',async()=>{
  const t=devices()
  const {recordRelease}=await import('../connected.mjs')
  const p=recordRelease(t.db.s,t.db.s.repos[0],{id:21,tag_name:'v3',published_at:new Date(Date.now()+3000).toISOString(),
    assets:[{id:31,name:'a.zip',size:10},{id:32,name:'b.zip',size:12},{id:33,name:'a.exe',size:12}]},Date.now())
  assert.equal(p.archives.length,2)
  assert.throws(()=>t.mobile('download',p.id,33))
  t.mobile('download',p.id,32)
  const c=t.pc('poll').command
  assert.deepEqual([c.asset,c.file,c.total],[32,'b.zip',12])
  t.pc('poll',{ack:c.id,accepted:true})
  const j=t.pc('desktop').jobs[0]
  assert.deepEqual([j.file,j.total],['b.zip',12])
})

test('Promotion, remplacement de fichier, retrait confirmé et retour sans doublon',async()=>{
  const {mergeFeed,health}=await import('../connected.mjs')
  const t=devices(),s=t.db.s,r=s.repos[0]
  let now=Date.now()+1000
  const p={id:7,tag_name:'v2.0.0',body:'Essai',published_at:new Date(now).toISOString(),
    assets:[{id:10,size:10,name:'release.zip'}]}
  r.releases[0].beta=true
  mergeFeed(s,r,[p],now)
  assert.equal(s.notices.length,1)
  p.assets[0].digest='changed'
  mergeFeed(s,r,[p],++now)
  mergeFeed(s,r,[p],++now)
  assert.equal(s.notices.length,2)
  mergeFeed(s,r,[],++now)
  mergeFeed(s,r,null,++now)
  assert.ok(!r.releases[0].withdrawn)
  mergeFeed(s,r,null,++now)
  assert.equal(s.notices.length,3)
  assert.equal(versions(r).tag,null)
  assert.throws(()=>t.win('download','gh-7'))
  mergeFeed(s,r,[p],++now)
  assert.equal(s.notices.length,4)
  for(const ok of [false,false,false,false,true,true])health(s,r,ok,++now)
  assert.equal(s.notices.filter(n=>n.type==='health').length,2)
  assert.equal(r.failed,false)
})
test('Une page incomplète ne signale jamais un retrait',async()=>{
  const {mergeFeed}=await import('../connected.mjs')
  const {db}=devices(),s=db.s,r=s.repos[0]
  const entries=[{draft:true},{draft:true},{draft:true},{draft:true}]
  for(let i=0;i<5;i++)mergeFeed(s,r,entries,Date.now())
  assert.ok(!r.releases[0].withdrawn)
})
