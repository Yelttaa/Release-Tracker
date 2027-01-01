import test from 'node:test'
import assert from 'node:assert/strict'
import {randomUUID,randomBytes} from 'node:crypto'
import {hash,initial,mergeFeed,route} from '../connected.mjs'
import {downloadOptions} from '../public/downloads73.js'
import {downloadSheet} from '../public/downloads-view.js'
import {cleanupLabel,sheet,transfers} from '../public/pages.js'
import {inferType} from '../downloads73.mjs'

const now=Date.now()-40000
const release=(id,change={})=>({id,tag_name:'v'+id,body:'Exemple de plugin pour LMB',published_at:new Date(now+id*1000).toISOString(),
  assets:[{id:id+100,name:'module.asi',size:256}],...change})
function make(){
  const key=randomBytes(32).toString('base64url'),env={PC_HASH:hash(key)},db=initial(now)
  let time=now+10000,session
  const call=(path,input,auth)=>route(db,{path:'/api/'+path,body:{...input,nonce:randomUUID(),stamp:time},session,auth},env,time)
  const pc=(op,fields={})=>call('pc',{op,...fields},'Bearer '+key)
  session=call('join',pc('pair')).cookie
  const source={repo:'demo/atelier',bootstrap:[release(1)]}
  pc('poll',{sources:[source]})
  const s=db.s,r=s.repos[0],target=r.id
  const mobile=(kind,value,dest=target)=>call('action',{kind,target:dest,value})
  const pref=(field,next,before=null,dest)=>mobile('download-pref',{field,next,before},dest)
  const poll=(opts={})=>pc('poll',{downloads73:true,...opts})
  const merge=rows=>mergeFeed(s,r,rows,time)
  const renew=()=>{session=call('start').cookie;call('state')}
  return {r,s,db,pc,call,source,merge,mobile,pref,poll,renew,advance(ms){time+=ms}}
}
test('Le PC reçoit le changement de délai au prochain relevé',()=>{
  const t=make()
  const prev=t.poll().cleanupRevision
  t.pref('cleanupHours',0.25,null,'global')
  const updated=t.poll().cleanupRevision
  assert.ok(prev&&updated&&prev!==updated)
  assert.equal(t.poll().cleanupRevision,updated)
  t.pref('cleanupHours',0)
  assert.notEqual(t.poll().cleanupRevision,updated)
})
function ready(t){
  const r=t.r
  t.mobile('download',r.releases[0].asset,r.releases[0].id)
  const {command}=t.poll()
  const done={id:command.id,state:'done',seq:1,bytes:256,speed:0,verified:true,extracted:false,removed:false,count:0}
  t.poll({ack:command.id,accepted:true,reports:[done]})
}
test('Classification prudente • archives ambiguës, logiciels et extensions',()=>{
  const type=(original,...names)=>inferType({original},names.map(name=>({name})))
  assert.equal(type('Nouvelle publication','exemple.asi'),'unknown')
  assert.equal(type('Plug-in LMB','exemple.asi'),'mod')
  assert.equal(type('','exemple-chrome.zip','exemple-firefox.zip'),'extension')
  assert.equal(type('Plugin LMB, Chrome extension','exemple.asi'),'unknown')
  assert.equal(type('Application Windows','exemple.msi'),'windows')
  assert.equal(type('Ligne de commande','exemple.ps1'),'tools')
  const t=make()
  assert.equal(t.r.repoType,'mod')
  const mismatch=release(2,{body:'WebExtension'})
  t.merge([mismatch,release(1)])
  t.merge([mismatch,release(1)])
  assert.equal(t.r.repoType,'unknown')
  assert.equal(t.r.repoTypeManual,false)
  t.mobile('change',{field:'repoType',before:'unknown',next:'extension'})
  t.merge([release(3),mismatch,release(1)])
  for(const view of [t.call('state',{}),t.pc('desktop')]){
    assert.equal(view.repos[0].repoType,'extension')
    assert.equal(view.repos[0].repoTypeManual,true)
  }
  assert.equal(downloadOptions(t.s,t.r).cleanupHours,0)
  assert.throws(()=>t.pref('method','plugins'))
  assert.throws(()=>t.pref('cleanupHours',24))
})
test('Un dépôt non classé hérite du nettoyage global, sans autoriser les cas ambigus',()=>{
  const t=make()
  t.mobile('change',{field:'repoType',before:'mod',next:'unknown'})
  t.pref('cleanupHours',48,null,'global')
  const p=t.r.releases[0]
  t.mobile('download',p.asset,p.id)
  assert.equal(t.poll().command.downloads73.cleanupHours,48)
  for(const policy of [{repoType:'watch'},{repoTypeConflict:true},{downloadOnly:true,approved:undefined},
    {repoType:undefined},{repoType:'invalid'},{approved:false},{browserExtension72:true}]){
    assert.equal(downloadOptions(t.s,{...t.r,...policy}).cleanupHours,0)
  }
})
test('Une ancienne publication signalant une extension protège aussi la dernière',()=>{
  const t=make()
  t.pref('cleanupHours',48,null,'global')
  t.merge([release(2),release(1,{body:'WebExtension'})])
  assert.equal(t.r.browserExtension72,true)
  assert.equal(downloadOptions(t.s,t.r).cleanupHours,0)
})
test('Un aller-retour extension puis mod hors connexion du PC protège les transferts suivants',()=>{
  const t=make()
  t.pref('cleanupHours',48,null,'global')
  t.mobile('change',{field:'repoType',before:'mod',next:'extension'})
  t.mobile('change',{field:'repoType',before:'extension',next:'mod'})
  for(const view of [t.call('state',{}),t.pc('desktop')]){
    const r=view.repos[0]
    assert.equal(r.repoType,'mod')
    assert.equal(r.browserExtension72,true)
    assert.equal(downloadOptions(view,r).cleanupHours,0)
  }
  assert.throws(()=>t.pref('cleanupHours',24))
  assert.throws(()=>t.mobile('change',{field:'browserExtension72',before:true,next:false}))
  const p=t.r.releases[0]
  t.mobile('download',p.asset,p.id)
  const {command}=t.poll()
  assert.equal(command.browserExtension72,true)
  assert.equal(command.downloads73.cleanupHours,0)
})
test('Changement de type • annulation de la file et surveillance seule',()=>{
  const t=make()
  t.pref('autoDownload',true)
  t.merge([release(2),release(1)])
  assert.equal(t.s.commands.length,1)
  const change=(before,next)=>t.mobile('change',{field:'repoType',before,next})
  assert.throws(()=>change('mod','__proto__'))
  change('mod','watch')
  assert.equal(t.poll().command,null)
  assert.throws(()=>t.mobile('open',null,t.r.releases[0].id))
  assert.throws(()=>t.mobile('download',t.r.releases[0].asset,t.r.releases[0].id))
  assert.throws(()=>change('mod','tools'))
  change('watch','mod')
})
test('Nettoyage • durée globale, dérogation, retour au réglage global et validation',()=>{
  const t=make()
  assert.equal(downloadOptions(t.s,t.r).cleanupHours,0)
  t.pref('cleanupHours',168,null,'global')
  t.pref('cleanupHours',0)
  assert.equal(downloadOptions(t.s,t.r).cleanupHours,0)
  t.pref('cleanupHours',39,0)
  assert.equal(t.pc('desktop').repos[0].downloads73.cleanupHours,39)
  for(const n of [true,'5','0.25',0.249,0.251,0.5,1.25,8761,-1])assert.throws(()=>t.pref('cleanupHours',n,39))
  t.pref('cleanupHours',null,39)
  assert.equal(downloadOptions(t.s,t.r).cleanupHours,168)
  t.mobile('download',t.r.releases[0].asset,t.r.releases[0].id)
  assert.equal(t.poll().command.downloads73.cleanupHours,168)
})
test('Nettoyage à 15 min • choix unique, héritage, exception et transmission au PC',()=>{
  const t=make(),field='cleanupHours',id=t.r.id
  t.pref(field,48,null,'global')
  t.pc('desktop-action',{kind:'download-pref',target:'global',value:{field,before:48,next:0.25}})
  const html=target=>downloadSheet(t.call('state',{}),target)[1]
  const shortChoice=target=>{
    const markup=html(target)
    assert.equal(markup.match(/value="0\.25"/g)?.length,1)
    assert.match(markup,/value="0\.25" selected>Après 15 min</)
    assert.doesNotMatch(markup,/0\.25 h/)
  }
  shortChoice('global')
  assert.match(html(id),/value="" selected>Global · après 15 min</)
  assert.equal(t.pc('desktop').prefs.downloads73.cleanupHours,0.25)
  t.pref(field,0)
  assert.equal(downloadOptions(t.s,t.r).cleanupHours,0)
  t.pref(field,0.25,0)
  shortChoice(id)
  t.pref(field,null,0.25)
  t.mobile('download',t.r.releases[0].asset,t.r.releases[0].id)
  assert.equal(t.poll().command.downloads73.cleanupHours,0.25)
})
test('Les téléchargements temporaires de toutes les catégories héritent du quart d’heure',()=>{
  for(const next of ['unknown','windows','tools','other']){
    const t=make()
    t.pref('cleanupHours',0.25,null,'global')
    t.mobile('change',{field:'repoType',before:'mod',next})
    const p=t.r.releases[0]
    t.mobile('download',p.asset,p.id)
    assert.equal(t.poll().command.downloads73.cleanupHours,0.25)
    t.pref('cleanupHours',0)
    assert.equal(downloadOptions(t.s,t.r).cleanupHours,0)
  }
})
test('Nettoyage à 15 min • aucune dérogation pour une extension protégée',()=>{
  const t=make()
  t.pref('cleanupHours',0.25,null,'global')
  t.mobile('change',{field:'repoType',before:'mod',next:'extension'})
  assert.throws(()=>t.pref('cleanupHours',0.25))
  assert.equal(downloadOptions(t.s,t.r).cleanupHours,0)
  assert.doesNotMatch(downloadSheet(t.s,t.r.id)[1],/data-option="cleanupHours"/)
})
test('Rôles • complément, principal et variantes, changement de noms et ambiguïté',()=>{
  const t=make()
  const pack=i=>release(i,{assets:['exemple-v'+i+'.luau','options.ini','outil.lua','autre.pak','notes.txt']
    .map((name,k)=>({id:i*100+k,name,size:200}))})
  t.merge([pack(2),release(1)])
  const items=pack(2).assets.map(({name:file},index)=>({file,role:['primary','required','optional','variant','ignore'][index]}))
  const choose=(items,tag='v2')=>t.mobile('asset-policy',{tag,items})
  assert.throws(()=>choose(items.slice(1)))
  assert.throws(()=>choose(items.map(i=>({...i,role:'primary'}))))
  assert.throws(()=>choose([...items.slice(1),{file:'../autre.lua',role:'primary'}]))
  assert.throws(()=>choose(items,'v7'))
  choose(items)
  t.pref('autoDownload',true)
  t.merge([pack(3),pack(2),release(1)])
  for(const view of [t.call('state',{}),t.pc('desktop')]){
    assert.deepEqual(view.repos[0].assetPolicy.selected,['options.ini','exemple-v3.luau'])
  }
  assert.deepEqual(t.s.commands.map(c=>c.file),['options.ini','exemple-v3.luau'])
  const changed=pack(4)
  changed.assets[1].name='inconnu.ini'
  t.merge([changed,pack(3),pack(2),release(1)])
  assert.deepEqual(t.r.assetPolicy.selected,[])
  assert.deepEqual(t.s.commands.map(c=>[c.tag,c.file]),[['v3','options.ini'],['v3','exemple-v3.luau']])
})
test('Rôles • refuser les noms en collision sur Windows et les versions répétées',()=>{
  const t=make()
  t.pref('autoDownload',true)
  const pack=(i,names)=>release(i,{assets:names.map((name,k)=>({id:i*100+k,name,size:200}))})
  const unsafe=pack(2,['Base.dll','base.dll'])
  t.merge([unsafe,release(1)])
  const choose=(row)=>t.mobile('asset-policy',{tag:row.tag_name,items:row.assets.map(({name:file},index)=>({file,role:index?'variant':'primary'}))})
  assert.throws(()=>choose(unsafe))
  const second=pack(3,['Base-v3-v3.dll','alt.dll'])
  t.merge([second,unsafe,release(1)])
  choose(second)
  t.merge([pack(4,['Base-v3-v3.dll','alt.dll']),second,unsafe,release(1)])
  assert.deepEqual(t.r.assetPolicy.selected,[])
  assert.deepEqual(t.s.commands,[])
})
test('Dossier • confirmation PC, report unique et conservation sans réémettre le transfert',()=>{
  const t=make()
  ready(t)
  const j=t.s.jobs[0]
  const request=value=>t.mobile('retention',value,j.id)
  const date=now+86400000
  const confirm=(seq,cleanupAt,retentionAck)=>t.poll({reports:[{id:j.id,seq,verified:true,bytes:j.total,state:'done',cleanupAt}],retentionAck})
  const before=JSON.stringify([t.s.activity,t.s.notices,t.r.downloadedAt,t.r.downloaded,j.at])
  assert.throws(()=>request('keep'))
  confirm(2,date)
  assert.throws(()=>request('delete'))
  assert.throws(()=>confirm(3,-1))
  assert.equal(t.pc('desktop').jobs[0].cleanupAt,date)
  request('delay')
  request('delay')
  assert.throws(()=>request('keep'))
  assert.equal(t.pc('poll').retention72,undefined)
  assert.deepEqual(t.call('state',{}).retention72,[{target:j.id,value:'delay'}])
  const {retention72}=t.poll()
  assert.equal(retention72.length,1)
  assert.deepEqual(t.poll().retention72,retention72)
  confirm(3,date+86400000,[retention72[0].id])
  assert.equal(t.poll().retention72,undefined)
  request('keep')
  confirm(4,0,[t.poll().retention72[0].id])
  assert.throws(()=>request('delay'))
  assert.equal(j.cleanupAt,0)
  assert.equal(JSON.stringify([t.s.activity,t.s.notices,t.r.downloadedAt,t.r.downloaded,j.at]),before)
})
test('Toujours conserver • permanence hors ligne, accusé unique et révocation prioritaire',()=>{
  const day=86400000
  for(const reason of ['ack','expired','logout','delay','clean']){
    const t=make()
    ready(t)
    const j=t.s.jobs[0]
    t.poll({reports:[{id:j.id,seq:2,state:'done',verified:true,bytes:j.total,cleanupAt:now+900000,
      cleanupStatus:'scheduled',cleanupManaged:true,completedAt:now+1000}]})
    const value=['delay','clean'].includes(reason)?reason:'keep'
    t.mobile('retention',value,j.id)
    const {id}=t.s.retention72[0]
    if(reason==='expired')t.advance(28*day)
    else if(reason==='ack'){
      // L’iPhone renouvelle l’association pendant l’arrêt du PC.
      for(let i=0;i<6;i++){t.advance(15*day);t.renew()}
      const expected=[{id,target:j.id,value:'keep'}]
      assert.deepEqual(t.poll().retention72,expected)
      assert.deepEqual(t.poll().retention72,expected)
      t.poll({retentionAck:[id]})
    }else{
      t.advance(8*day)
      if(reason==='logout')t.mobile('logout',null,'')
    }
    assert.equal(t.poll({cleanup736:true}).retention72,undefined,reason)
    assert.deepEqual(t.s.retention72,[],reason)
  }
})
test('Corbeille • rapport authentifié, sans seconde alerte ni modification des historiques',()=>{
  const t=make()
  ready(t)
  const j=t.s.jobs[0]
  const event={id:j.id,seq:2,state:'done',verified:true,bytes:j.total,recycled:true}
  t.mobile('folder',null,j.id)
  const keep=()=>JSON.stringify([t.s.activity,t.s.notices,t.db.out,j.at,t.r.downloaded,t.r.downloadedAt,t.r.local])
  const before=keep()
  assert.throws(()=>t.mobile('recycle',event,j.id))
  assert.throws(()=>t.poll({reports:[{...event,verified:false}]}))
  assert.throws(()=>t.poll({reports:[{...event,bytes:0}]}))
  assert.equal(j.recycled,undefined)
  for(const seq of [2,2,1,3]){
    const reply=t.poll({reports:[{...event,seq}]})
    assert.equal(reply.command,null)
    assert.equal(keep(),before)
  }
  for(const view of [t.call('state',{}),t.pc('desktop')]){
    assert.equal(view.jobs[0].recycled,true)
    assert.equal(view.repos[0].downloadRecycled,true)
    assert.equal(view.repos[0].downloaded,'v1')
  }
  assert.throws(()=>t.mobile('folder',null,j.id))
  t.advance(1000)
  t.mobile('again',null,j.release)
  const {command}=t.poll()
  const done={id:command.id,state:'done',seq:1,bytes:256,speed:0,verified:true,extracted:false,removed:false,count:0}
  t.poll({ack:command.id,accepted:true,reports:[done,{...event,seq:4}]})
  assert.equal(t.r.downloadRecycled,false)
})
test('Corbeille • conserver la version déclarée même après archivage du transfert',()=>{
  for(const archived of [false,true]){
    const t=make()
    ready(t)
    const j=t.s.jobs[0]
    if(archived)t.s.jobs=[]
    const before=JSON.stringify([t.r.localOrigin,t.r.local,t.r.versionOrder73,t.s.notices])
    t.poll({reports:[{id:j.id,state:'done',seq:2,verified:true,bytes:j.total,recycled:true}]})
    assert.equal(t.r.downloadRecycled,true)
    assert.equal(JSON.stringify([t.r.localOrigin,t.r.local,t.r.versionOrder73,t.s.notices]),before)
  }
})
test('Téléchargement automatique • uniquement les nouveautés compatibles, jamais un client ancien',()=>{
  const t=make()
  t.pref('autoDownload',true)
  t.merge([release(1)])
  assert.equal(t.s.commands.length,0)
  t.merge([release(2),release(1)])
  assert.equal(t.s.commands.length,1)
  t.merge([release(4),release(3),release(2),release(1)])
  t.merge([release(4),release(3),release(2),release(1)])
  assert.deepEqual(t.s.commands.map(c=>c.tag),['v2','v4'])
  assert.equal(t.pc('poll').command,null)
  const {command}=t.poll()
  assert.equal(command.tag,'v2')
  assert.equal(command.auto72,true)
  assert.equal(t.poll().command.id,command.id)
  assert.equal(t.poll({ack:command.id,accepted:true}).command.tag,'v4')
  assert.equal(t.s.jobs.length,1)
})
test('Téléchargement automatique • 48 h hors ligne, dernière stable et indicateurs du PC',()=>{
  const t=make()
  t.pref('autoDownload',true)
  t.advance(2*86400000)
  assert.equal(t.call('state').pc,false)
  const batch=[release(4,{tag_name:'v4.0-rc.2'}),release(3),release(2)]
  t.merge(batch.slice(2))
  t.merge(batch)
  t.r.releases.find(p=>p.id==='gh-2').labOnly=true
  const desktop=t.pc('desktop')
  assert.equal(desktop.repos[0].releases.find(p=>p.id==='gh-2').labOnly,true)
  assert.equal(desktop.repos[0].releases.find(p=>p.id==='gh-4').prerelease,true)
  assert.equal(desktop.repos[0].releases.find(p=>p.id==='gh-1').missing,true)
  assert.equal(desktop.commands.length,1)
  assert.equal(t.poll().command.tag,'v3')
})
test('Téléchargement automatique • préversions, ambiguïté, retrait, préférence et autorisations',()=>{
  for(const cause of ['beta','multi','withdrawn','disabled','trust','ignored']){
    const t=make()
    t.pref('autoDownload',true)
    const row=release(2)
    if(cause==='beta')row.prerelease=true
    if(cause==='multi')row.assets.push({id:9,name:'choix.dll',size:100})
    t.merge([row,release(1)])
    if(cause==='disabled')t.pref('autoDownload',false,true)
    if(cause==='withdrawn')t.merge([release(1)])
    if(cause==='trust')t.poll({sources:[]})
    if(cause==='ignored')t.mobile('ignore',null,'gh-2')
    assert.equal(t.poll().command,null,cause)
  }
})
test('Téléchargement automatique • respect des préférences et confirmation unique après extraction',()=>{
  const t=make()
  t.pref('autoDownload',true)
  t.pref('openFolder',false)
  t.pref('deleteZip',false)
  t.merge([release(2,{assets:[{id:120,name:'exemple.zip',size:256}]}),release(1)])
  const {command}=t.poll()
  assert.equal(command.keepZip,true)
  assert.equal(command.openFolder,false)
  assert.equal(command.downloads73.autoDownload,true)
  assert.deepEqual(Object.keys(command.downloads73).sort(),['allowBeta','autoDownload','cleanupHours','deleteZip','keepOld','openFolder'])
  const done={id:command.id,state:'done',seq:1,bytes:256,speed:0,verified:true,extracted:true,removed:false,count:1}
  t.poll({ack:command.id,accepted:true,reports:[done]})
  t.poll({reports:[done]})
  for(const view of [t.call('state'),t.pc('desktop')]){
    assert.equal(view.repos[0].local,'v2')
    assert.equal(view.repos[0].downloaded,'v2')
    assert.equal(view.repos[0].localOrigin,'download')
    assert.equal(view.notices.filter(n=>n.type==='transfer').length,1)
  }
})
test('Synchronisation • les douze formats exigent des preuves adaptées avant la déclaration',()=>{
  for(const extension of ['asi','dll','ini','json','xml','lua','luau','pak','txt','zip','rar','7z']){
    const t=make()
    t.merge([release(3,{assets:[{id:12,name:'exemple.'+extension,size:200}]}),release(1)])
    const archive=['zip','rar','7z'].includes(extension)
    t.mobile('download',12,'gh-3')
    const {command}=t.poll()
    const done={id:command.id,state:'done',seq:2,bytes:200,speed:0,verified:true,extracted:archive,removed:false,count:archive?1:0}
    t.poll({ack:command.id,accepted:true,reports:[{...done,seq:1,state:archive?'extracting':'checking'}]})
    for(const bad of [{bytes:199},{verified:false},{extracted:!archive},{count:archive?0:1}])
      assert.throws(()=>t.poll({reports:[{...done,...bad}]}))
    assert.ok(!t.r.local&&!t.r.downloaded)
    t.poll({reports:[done]})
    assert.equal(t.r.local,'v3',extension)
    assert.equal(t.r.downloaded,'v3')
    assert.equal(t.r.localOrigin,'download')
    assert.equal(t.s.notices.filter(n=>n.type===(archive?'transfer':'zip')).length,1)
  }
})
test('Ancienne demande terminée plus tard • une seule déclaration par lot et respect des corrections manuelles',()=>{
  const t=make()
  t.merge([release(3),release(2),release(1)])
  const queue=id=>t.mobile('download',id+100,'gh-'+id)
  queue(1);queue(2)
  const first=t.poll().command
  const second=t.poll({ack:first.id,accepted:true}).command
  t.poll({ack:second.id,accepted:true})
  const done=c=>({id:c.id,state:'done',seq:1,bytes:256,speed:0,verified:true,extracted:false,removed:false,count:0})
  t.poll({reports:[done(second)]})
  t.advance(30000)
  t.poll({reports:[done(first)]})
  assert.equal(t.r.local,'v2')
  assert.equal(t.r.downloaded,'v2')
  queue(3)
  const third=t.poll().command
  t.mobile('change',{field:'local',before:'v2',next:'Édition 4.1'})
  t.poll({ack:third.id,accepted:true,reports:[done(third)]})
  assert.equal(t.r.downloaded,'v3')
  assert.equal(t.r.local,'Édition 4.1')
  t.mobile('change',{field:'local',before:'Édition 4.1',next:'v1'})
  t.poll({reports:[done(third),{...done(third),seq:2,cleanupAt:0}]})
  t.poll({reports:[{...done(third),seq:3,recycled:true}]})
  assert.equal(t.r.local,'v1')
  assert.equal(t.r.downloaded,'v3')
  assert.equal(t.s.notices.filter(n=>n.type==='zip').length,3)
})
test('Migration • commandes invalidées, versions, alertes utiles et préférences conservées sans rediffusion',()=>{
  const t=make(),{s,db,r}=t
  delete s.transfersVersion
  delete db.downloadHistoryV1
  db.advisor73={cache:[]}
  s.installRequests=[{target:r.id,kind:'install'}]
  s.pending73={[r.id]:{added:true}}
  s.commands=[{kind:'install',target:r.id,device:'pc',expires:now+100000},
    {kind:'download',target:'gh-1',device:'pc',smart73:true,expires:now+100000}]
  s.jobs.push({id:'j',release:'gh-1',at:now,total:256,bytes:256,state:'done',verified:true,fileOnly:true,autoInstall72:true})
  s.prefs.install72={cleanupHours:168,deleteZip:false,smartInstall:true}
  s.prefs.installAfter=true
  s.notices=[{id:'a',type:'installation'},{id:'b',type:'release'}]
  db.out=[{type:'installation',notice:'a'}]
  Object.assign(r,{star:true,category:'Exemple',installState:{state:'verified',tag:'v1'},local:'v0.9',localOrigin:'files',
    install72:{autoInstall:true,openFolder:false,cleanupHours:24},installAfter:true})
  const before=JSON.stringify(s.activity)
  for(let i=0;i<2;++i){
    const reply=t.poll()
    assert.equal(reply.command,null)
    assert.ok(!('installRequests' in reply))
    assert.equal(db.advisor73,undefined)
    assert.equal(r.installState,undefined)
    assert.equal(r.install72,undefined)
    assert.equal(r.installAfter,undefined)
    assert.equal(s.installRequests,undefined)
    assert.equal(s.pending73,undefined)
    assert.equal(s.jobs[0].autoInstall72,undefined)
    assert.equal(r.local,'v0.9')
    assert.equal(r.downloaded,'v1')
    assert.equal(r.star,true)
    assert.equal(r.category,'Exemple')
    assert.deepEqual(r.downloads73,{cleanupHours:24,openFolder:false})
    assert.deepEqual(s.prefs.downloads73,{cleanupHours:168,deleteZip:false})
    assert.deepEqual(db.out,[])
    assert.deepEqual(s.notices,[{id:'b',type:'release'}])
    assert.equal(JSON.stringify(s.activity),before)
  }
  for(const kind of ['install-pref','install-request','install-state','observe73','advice73','classify73','desktop-files']){
    assert.throws(()=>t.pc(kind,{target:r.id,value:{}}))
    assert.throws(()=>t.mobile(kind,'install'))
    assert.throws(()=>t.pc('desktop-action',{kind,target:r.id,value:'install'}))
  }
  assert.throws(()=>t.pref('autoInstall',true))
  assert.throws(()=>t.mobile('change',{field:'installAfter',before:null,next:true}))
  assert.equal(t.poll().command,null)
})

test('Migration • aucune preuve historique ne remplace une version favorite, différente ou effacée',()=>{
  for(const [local,origin] of [['v1','files'],['v1','policy'],['v0.9','manual'],[null,'manual'],[null,'cleared']]){
    const t=make(),{s,r}=t
    delete s.transfersVersion
    Object.assign(r,{local,localOrigin:origin,verifiedTag:'v1',installState:{state:'verified',tag:'v1'}})
    const pc=t.pc('desktop')
    assert.equal(pc.repos[0].local,local)
    assert.equal(pc.repos[0].verifiedTag,undefined)
    assert.equal(pc.repos[0].installState,undefined)
    t.poll({sources:[{repo:'demo/atelier',local:'v1'}]})
    assert.equal(t.call('state').repos[0].local,local)
    assert.deepEqual(t.s.notices,[])
  }
})

test('Migration • ancien transfert en cours, nouveaux rapports et historique sans réécriture de la saisie',()=>{
  const t=make()
  t.mobile('download',101,'gh-1')
  const {command}=t.poll()
  t.poll({ack:command.id,accepted:true})
  const done={id:command.id,state:'done',seq:1,bytes:256,speed:0,verified:true,extracted:false,removed:false,count:0}
  delete t.s.transfersVersion
  Object.assign(t.r,{local:'v0.8',localOrigin:'manual'})
  t.poll({reports:[done]})
  t.poll({reports:[{...done,seq:2}]})
  delete t.db.downloadHistoryV1
  t.poll()
  assert.equal(t.r.local,'v0.8')
  assert.equal(t.r.downloaded,'v1')
  assert.equal(t.s.notices.filter(n=>n.type==='zip').length,1)
})

test('Lot • un fichier direct ne valide pas une archive manquante ou en échec, y compris au retour hors ligne',()=>{
  const t=make()
  t.merge([release(2,{assets:[{name:'base.dll',id:10,size:10},{name:'suite.zip',id:11,size:20}]}),release(1)])
  t.mobile('change',{field:'local',before:null,next:'v1'})
  t.mobile('download',[10,11],'gh-2')
  const first=t.poll().command
  const done={id:first.id,state:'done',seq:1,bytes:first.total,speed:0,verified:true,extracted:false,removed:false,count:0,completedAt:now+9000}
  const second=t.poll({ack:first.id,accepted:true,reports:[done]}).command
  assert.equal(t.r.local,'v1')
  assert.equal(t.r.downloaded,'v2')
  t.poll({ack:second.id,accepted:true,reports:[{...done,seq:2},{id:second.id,state:'error',seq:1,bytes:0,speed:0}]})
  assert.equal(t.r.local,'v1')
  t.poll({reports:[{...done,id:second.id,seq:2,bytes:second.total,extracted:true,removed:true,count:1,completedAt:now+8000}]})
  assert.equal(t.r.local,'v2')
  assert.equal(t.r.downloadedAt,now+9000)
  assert.equal(t.r.completedAssets73,undefined)
})
test('Lot • la version saisie entre deux fichiers reste prioritaire, seule la nouvelle demande la remplace',()=>{
  const t=make()
  t.merge([release(2,{assets:[{name:'base.dll',id:10,size:10},{name:'base.ini',id:11,size:20}]}),release(1)])
  t.mobile('download',[10,11],'gh-2')
  const first=t.poll().command
  const finish=c=>t.poll({ack:c.id,accepted:true,reports:[{id:c.id,state:'done',seq:1,bytes:c.total,speed:0,
    verified:true,extracted:false,removed:false,count:0}]})
  const second=finish(first).command
  assert.ok(!t.r.local)
  t.mobile('change',{field:'local',before:null,next:'Personnelle'})
  finish(second)
  assert.equal(t.r.local,'Personnelle')
  assert.equal(t.r.downloaded,'v2')
  assert.equal(t.s.notices.filter(n=>n.type==='zip').length,2)
  t.mobile('download',101,'gh-1')
  finish(t.poll().command)
  assert.equal(t.r.local,'v1')
  assert.equal(t.r.downloaded,'v1')
})

test('Source ajoutée par un appareil autorisé • téléchargement seul, puis révocation',()=>{
  const t=make()
  t.mobile('add','https://github.com/demo/orbite','')
  const r=t.s.repos[0]
  const sources=[t.source,{repo:'demo/orbite',downloadOnly:true,bootstrap:[release(2)]}]
  t.poll({sources,trust71:true})
  assert.equal(r.approved,true)
  assert.throws(()=>t.mobile('open',null,'gh-2'))
  t.pref('autoDownload',true,null,r.id)
  mergeFeed(t.s,r,[release(3),release(2)],now+12000)
  assert.equal(t.poll().command.tag,'v3')
  t.mobile('logout',null,'')
  assert.equal(t.poll({sources}).command,null)
  assert.equal(r.approved,false)
})

test('Nettoyage • un dépôt public ajouté sur iPhone conserve son délai après autorisation stricte',()=>{
  const t=make()
  t.pref('cleanupHours',0.25,null,'global')
  t.mobile('add','https://github.com/demo/orbite','')
  const r=t.s.repos[0]
  assert.equal(downloadOptions(t.s,r).cleanupHours,0)
  const sources=[t.source,{repo:'demo/orbite',downloadOnly:true,bootstrap:[release(2)]}]
  t.poll({sources,trust71:true})
  assert.equal(r.approved,true)
  assert.equal(r.downloadOnly,true)
  assert.throws(()=>t.mobile('open',null,'gh-2'))
  for(const repoType of ['mod','unknown','windows','tools','other']){
    const active={...r,repoType}
    assert.equal(downloadOptions(t.s,active).cleanupHours,0.25)
    for(const policy of [{active:false},{approved:false},{approved:1},{approved:undefined},{browserExtension72:true},
      {repoTypeConflict:true},{repoType:'watch'},{repoType:'extension'},{repoType:'invalid'}])
      assert.equal(downloadOptions(t.s,{...active,...policy}).cleanupHours,0)
  }
  t.pref('cleanupHours',0,null,r.id)
  assert.equal(downloadOptions(t.s,r).cleanupHours,0)
  t.pref('cleanupHours',null,0,r.id)
  t.mobile('download',102,'gh-2')
  const {command}=t.poll()
  assert.equal(command.downloads73.cleanupHours,0.25)
  t.poll({ack:command.id,accepted:true,reports:[{id:command.id,state:'done',seq:1,
    bytes:256,speed:0,verified:true,extracted:false,removed:false,count:0,completedAt:now+8000,
    cleanupStatus:'scheduled',cleanupManaged:true,cleanupAt:now+908000}]})
  assert.equal(r.local,'v2')
  assert.equal(r.downloaded,'v2')
  assert.equal(r.downloadedAt,now+8000)
  assert.equal(t.s.jobs[0].cleanupAt,now+908000)
  assert.equal(t.s.jobs[0].completedAt,now+8000)
  t.mobile('retention','clean',command.id)
  const poll=opts=>t.poll({trust71:true,cleanup736:true,...opts})
  assert.equal(poll({sources:[t.source],reports:[],discovery73:true}).retention72,undefined)
  assert.equal(poll({pendingTrust73:['demo/orbite']}).retention72,undefined)
  const [clean]=poll({sources}).retention72
  assert.deepEqual(clean,{id:clean.id,target:command.id,value:'clean',release:'gh-2',completion:now+8000,at:now+10000})
  t.mobile('logout',null,'')
  assert.equal(poll({sources}).retention72,undefined)
  assert.equal(r.approved,false)
  assert.equal(downloadOptions(t.s,r).cleanupHours,0)
})

test('Nettoyer maintenant • reçu confirmé, client compatible et cible unique',()=>{
  const t=make()
  ready(t)
  const j=t.s.jobs[0]
  const request=()=>t.mobile('retention','clean',j.id)
  const state=()=>JSON.stringify([t.r.local,t.r.downloadedAt,t.s.activity,t.s.notices,j.at])
  const before=state()
  const status={id:j.id,seq:2,state:'done',bytes:j.total,verified:true,cleanupAt:now+900000}
  const poll=(opts={})=>t.poll({cleanup736:true,...opts})
  t.poll({reports:[status]})
  assert.throws(request)
  assert.throws(()=>poll({reports:[{...status,seq:3,cleanupStatus:'chemin privé'}]}))
  assert.throws(()=>poll({reports:[{...status,seq:3,cleanupManaged:'oui'}]}))
  assert.throws(()=>poll({reports:[{...status,seq:3,cleanupStatus:'recycled'}]}))
  assert.throws(()=>poll({reports:[{...status,seq:3,cleanupStatus:'scheduled',cleanupAt:0}]}))
  poll({reports:[{...status,seq:3,cleanupStatus:'scheduled',cleanupManaged:true,completedAt:now+7000}]})
  request()
  request()
  assert.equal(t.s.retention72.length,1)
  assert.equal(t.poll().retention72,undefined)
  const posted=poll().retention72
  assert.equal(posted.length,1)
  assert.equal(posted[0].target,j.id)
  assert.equal(posted[0].completion,now+7000)
  assert.equal(posted[0].release,j.release)
  assert.equal(posted[0].at,now+10000)
  t.poll({retentionAck:[posted[0].id]})
  assert.deepEqual(poll().retention72,posted)
  for(const view of [t.call('state',{}),t.pc('desktop')]){
    assert.deepEqual(view.retention72,[{target:j.id,value:'clean'}])
    assert.equal(view.jobs[0].cleanupStatus,'scheduled')
    assert.equal(view.jobs[0].cleanupManaged,true)
  }
  poll({reports:[{...status,seq:4,cleanupStatus:'locked',cleanupManaged:true}],retentionAck:[posted[0].id]})
  assert.equal(poll().retention72,undefined)
  request()
  const record=structuredClone(t.s.retention72[0])
  poll({reports:[{...status,seq:5,recycled:true}]})
  assert.throws(request)
  assert.equal(t.call('state',{}).jobs[0].cleanupStatus,'recycled')
  assert.equal(t.pc('desktop').jobs[0].cleanupManaged,false)
  assert.equal(state(),before)
  t.s.retention72=[record]
  assert.equal(poll().retention72,undefined)
})

test('Nettoyage • abandon de la demande si le transfert ou l’autorisation a changé',()=>{
  for(const change of [j=>j.at++,j=>j.release='autre',j=>j.cleanupManaged=false,j=>j.cleanupStatus='personal',
    (_,t)=>t.r.repoTypeConflict=true,(_,t)=>t.r.browserExtension72=true,(_,t)=>t.r.approved=false,
    (_,t)=>t.r.active=false,(_,t)=>t.advance(8*86400000),(_,t)=>t.mobile('logout',null,'')]){
    const t=make()
    ready(t)
    const j=t.s.jobs[0]
    Object.assign(j,{cleanupAt:0,cleanupStatus:'manual',cleanupManaged:true})
    t.mobile('retention','clean',j.id)
    change(j,t)
    assert.equal(t.poll({cleanup736:true}).retention72,undefined)
  }
})

test('Historique mobile • états du PC, secondes, protections et commandes',()=>{
  assert.equal(cleanupLabel(now+872000,now),'Nettoyage dans 14 min 32 s')
  assert.equal(cleanupLabel(now+1,now),'Nettoyage dans 0 min 01 s')
  assert.equal(cleanupLabel(now,now),'Nettoyage en attente du PC')
  assert.equal(cleanupLabel(now+3600000,now),'Nettoyage dans 1 h 0 min 00 s')
  const t=make()
  ready(t)
  const j=t.s.jobs[0]
  const view=()=>transfers(t.s,false)
  const clean=()=>t.mobile('retention','clean',j.id)
  const due=Date.now()+900000
  for(const [status,label] of Object.entries({
    locked:'en attente de fermeture du fichier',pending:'en cours de vérification',unavailable:'Corbeille Windows indisponible',
    failed:'déplacement à la Corbeille impossible',personal:'fichier ajouté',modified:'fichier modifié',location:'emplacement non temporaire',
    associated:'dossier associé',extension:'extension de navigateur',unverified:'non vérifié',pinned:'toujours conserver',
    source:'non admissible',uncertain:'interrompue',missing:'introuvable',disabled:'désactivé sur le PC',manual:'désactivé pour ce dossier'
  })){
    Object.assign(j,{cleanupStatus:status,cleanupManaged:true,cleanupAt:0})
    const visible=['manual','locked','failed','unavailable'].includes(status)
    assert.equal(view().includes('Nettoyer maintenant'),visible)
    assert.ok(view().includes(label),status)
    assert.ok(sheet(t.s,'jobInfo',j.id,false)[1].includes(label),status)
    if(!visible)assert.throws(clean)
  }
  Object.assign(j,{cleanupStatus:'scheduled',cleanupManaged:true,cleanupAt:due})
  assert.match(view(),/Nettoyage dans/)
  assert.match(view(),/Toujours conserver/)
  assert.match(view(),/Nettoyer maintenant/)
  j.cleanupManaged=false
  assert.doesNotMatch(view(),/Nettoyer maintenant|Toujours conserver/)
  j.cleanupManaged=true
  t.r.browserExtension72=true
  assert.doesNotMatch(view(),/Nettoyer maintenant/)
  assert.match(view(),/extension de navigateur/)
  assert.throws(clean)
  t.r.browserExtension72=false
  clean()
  assert.match(view(),/Nettoyage en attente de confirmation sur le PC/)
  assert.doesNotMatch(view(),/Nettoyer maintenant/)
})

test('Redémarrage • les demandes iPhone restent en file pendant la revalidation GitHub',()=>{
  for(const automatic of [false,true]){
    const t=make()
    const name='demo/orbite'
    t.mobile('add','https://github.com/'+name,'')
    const r=t.s.repos[0]
    const known={repo:name,downloadOnly:true,bootstrap:[release(2)]}
    const sources=[t.source,known]
    const poll=opts=>t.poll({trust71:true,...opts})
    poll({sources})
    t.advance(100000)
    if(automatic){
      t.pref('autoDownload',true,null,r.id)
      mergeFeed(t.s,r,[release(3),release(2)],now+110000)
    }else t.mobile('download',102,'gh-2')
    t.mobile('download',101,'gh-1')
    const [remote,other]=t.s.commands.map(c=>c.id)
    const probe=poll({sources:[t.source],discovery73:true,reports:[]})
    assert.equal(probe.command,null)
    assert.equal(probe.sources.find(source=>source.repo===name).addedBy,probe.paired[0])
    assert.equal(t.s.commands.length,2)
    assert.equal(poll({sources:[t.source],pendingTrust73:[name]}).command,null)
    assert.equal(poll({pendingTrust73:[name]}).command,null)
    assert.equal(t.s.commands.length,2)
    assert.equal(poll({sources}).command.id,remote)
    assert.equal(poll({ack:remote,accepted:true}).command.id,other)
    assert.equal(poll({ack:other,accepted:true}).command,null)
    assert.equal(t.s.jobs.length,2)
    assert.equal(t.s.commands.length,0)
  }
})

test('Revalidation • expiration, révocation et refus définitif restent prioritaires',()=>{
  for(const reason of ['expired','revoked','refused']){
    const t=make()
    t.mobile('add','https://github.com/demo/orbite','')
    const known={repo:'demo/orbite',downloadOnly:true,bootstrap:[release(2)]}
    const sources=[t.source,known]
    const poll=opts=>t.poll({trust71:true,...opts})
    poll({sources})
    t.mobile('download',102,'gh-2')
    assert.equal(poll({sources:[t.source],discovery73:true}).command,null)
    assert.throws(()=>poll({sources:[t.source],discovery73:true,ack:t.s.commands[0].id,accepted:true}))
    assert.throws(()=>poll({pendingTrust73:['../secret']}))
    if(reason==='expired')t.advance(28*86400000)
    if(reason==='revoked')t.mobile('logout',null,'')
    if(reason==='refused')assert.equal(poll({sources:[t.source]}).command,null)
    assert.equal(poll({sources}).command,null)
    assert.equal(t.s.commands.length,0)
    assert.equal(t.s.jobs.length,0)
  }
})

test('Revalidation • les préférences iPhone s’appliquent aux commandes en attente',()=>{
  const t=make()
  t.merge([release(2,{assets:[{id:12,name:'exemple.zip',size:256}]}),release(1)])
  t.advance(100000)
  t.mobile('download',12,'gh-2')
  t.pref('openFolder',false)
  t.pref('keepOld',true)
  t.pref('deleteZip',false)
  t.pref('cleanupHours',48)
  t.mobile('change',{field:'zipOnly',before:null,next:true})
  const sources=[t.source],trust71=true
  assert.equal(t.poll({trust71,sources,discovery73:true}).command,null)
  const {command:c}=t.poll({trust71,sources})
  assert.equal(c.keepZip,true)
  assert.equal(c.openFolder,false)
  assert.equal(c.keepOld,true)
  assert.equal(c.keepOldExplicit,true)
  assert.equal(c.zipOnly,true)
  assert.equal(c.downloads73.cleanupHours,48)
})

test('Conservation • seuls les choix explicites applicables au dépôt remplacent un ancien réglage local',()=>{
  for(const [global,local,expected] of [[null,null,undefined],[true,null,true],[true,false,undefined],[false,true,true]]){
    const t=make()
    if(global!==null)t.pref('keepOld',global,null,'global')
    if(local!==null)t.pref('keepOld',local)
    t.mobile('download',101,'gh-1')
    const {command}=t.poll()
    assert.equal(command.keepOldExplicit,expected)
    assert.equal(command.keepOld,local??global??true)
  }
})

test('Ajout Windows • la redécouverte restitue uniquement la provenance authentifiée',()=>{
  const t=make()
  t.pc('desktop-action',{kind:'add',value:'https://github.com/demo/orbite'})
  const sources=[t.source,{repo:'demo/orbite',downloadOnly:true,bootstrap:[release(2)]}]
  t.poll({sources,trust71:true})
  t.mobile('download',102,'gh-2')
  const probe=t.poll({trust71:true,discovery73:true,sources:[t.source]})
  const row=probe.sources.find(r=>r.repo==='demo/orbite')
  assert.equal(row.addedOnPC,true)
  assert.equal(row.addedBy,undefined)
  assert.equal(probe.paired.length,1)
  assert.equal(probe.command,null)
  assert.equal(t.poll({trust71:true,sources}).command.tag,'v2')
})

test('Acquittement • le client démarre uniquement après création de la tâche, même si la réponse est perdue',()=>{
  for(const mode of ['accepted','delayed','expired','refused','unknown']){
    const t=make()
    t.mobile('download',101,'gh-1')
    const {command:c}=t.poll()
    if(mode==='delayed')t.advance(7*3600000)
    if(mode==='expired')t.advance(28*86400000)
    const ack=mode==='unknown'?randomUUID():c.id,accepted=mode!=='refused'
    for(let i=0;i<2;++i){
      const reply=t.poll({ack,accepted})
      const confirmed=mode==='accepted'||mode==='delayed'
      assert.equal(reply.ackDownload73,confirmed?c.id:undefined)
      assert.equal(t.s.jobs.length,confirmed?1:0)
      assert.equal(t.r.local,null)
      assert.equal(t.r.downloaded,undefined)
    }
    if(mode==='accepted')assert.equal(t.pc('poll',{ack,accepted}).ackDownload73,undefined)
  }
})
