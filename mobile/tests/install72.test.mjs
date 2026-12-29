import test from 'node:test'
import assert from 'node:assert/strict'
import {randomUUID,randomBytes} from 'node:crypto'
import {hash,initial,mergeFeed,route,collect} from '../connected.mjs'
import {presentation} from '../notifications71.mjs'
import {installOptions} from '../public/install72.js'
import {sheet,transfers,settings} from '../public/pages.js'
import {relay} from '../demos/relay.mjs'
import {inferType} from '../install72.mjs'
import {declareExtraction} from '../public/install72.js'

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
  const report=(value,request)=>pc('install-state',{target,value,request})
  const pref=(field,next,before=null,dest)=>mobile('install-pref',{field,next,before},dest)
  const request=kind=>mobile('install-request',kind)
  const poll=(opts={})=>pc('poll',{install72:true,...opts})
  const merge=rows=>mergeFeed(s,r,rows,time)
  return {r,s,db,pc,call,source,merge,mobile,report,request,pref,poll,advance(ms){time+=ms}}
}
function ready(t){
  const r=t.r
  t.mobile('download',r.releases[0].asset,r.releases[0].id)
  const {command}=t.poll()
  const done={id:command.id,state:'done',seq:1,bytes:256,speed:0,verified:true,extracted:false,removed:false,count:0}
  t.poll({ack:command.id,accepted:true,reports:[done]})
  t.report({state:'ready',approvedMethod:'plugins',method:'plugins',confidence:'high',tag:r.downloaded,reason:'guide'})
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
  const body=sheet(t.call('state',{}),'installation',t.r.id,false)[1]
  assert.doesNotMatch(body,/plugins|mods|LMB|data-option="method"/)
  assert.equal(declareExtraction(t.s,t.r),false)
  assert.equal(installOptions(t.s,t.r).cleanupHours,0)
  assert.throws(()=>t.pref('method','plugins'))
  assert.throws(()=>t.pref('cleanupHours',24))
  assert.throws(()=>t.report({state:'ready',approvedMethod:'mods'}))
  assert.throws(()=>t.request('analyze'))
})
test('Un aller-retour extension puis mod hors connexion du PC protège les transferts suivants',()=>{
  const t=make()
  t.mobile('change',{field:'repoType',before:'mod',next:'extension'})
  t.mobile('change',{field:'repoType',before:'extension',next:'mod'})
  t.pref('autoInstall',true,null,'global')
  for(const view of [t.call('state',{}),t.pc('desktop')]){
    const r=view.repos[0]
    assert.equal(r.repoType,'mod')
    assert.equal(r.browserExtension72,true)
    assert.equal(installOptions(view,r).cleanupHours,0)
    assert.equal(installOptions(view,r).autoInstall,false)
  }
  assert.throws(()=>t.pref('cleanupHours',24))
  assert.throws(()=>t.mobile('change',{field:'browserExtension72',before:true,next:false}))
  const p=t.r.releases[0]
  t.mobile('download',p.asset,p.id)
  const {command}=t.poll()
  assert.equal(command.browserExtension72,true)
  assert.equal(command.install72.cleanupHours,0)
  assert.equal(command.install72.autoInstall,false)
})
test('Changement de type • révocation du plan et surveillance seule',()=>{
  const t=make()
  ready(t)
  t.pref('autoInstall',true)
  t.request('install')
  const change=(before,next)=>t.mobile('change',{field:'repoType',before,next})
  assert.throws(()=>change('mod','__proto__'))
  change('mod','watch')
  assert.equal(t.poll().installRequests.length,0)
  assert.throws(()=>t.mobile('open',null,t.r.releases[0].id))
  assert.throws(()=>t.mobile('download',t.r.releases[0].asset,t.r.releases[0].id))
  assert.throws(()=>change('mod','tools'))
  change('watch','mod')
  assert.throws(()=>t.request('install'))
  assert.equal(t.r.installState.approvedMethod,null)
})
test('Nettoyage • durée globale, dérogation, retour au réglage global et validation',()=>{
  const t=make()
  assert.equal(installOptions(t.s,t.r).cleanupHours,48)
  t.pref('cleanupHours',168,null,'global')
  t.pref('cleanupHours',0)
  assert.equal(installOptions(t.s,t.r).cleanupHours,0)
  t.pref('cleanupHours',39,0)
  assert.equal(t.pc('desktop').repos[0].install72.cleanupHours,39)
  for(const n of [true,'5',1.25,8761,-1])assert.throws(()=>t.pref('cleanupHours',n,39))
  t.pref('cleanupHours',null,39)
  assert.equal(installOptions(t.s,t.r).cleanupHours,168)
  t.mobile('download',t.r.releases[0].asset,t.r.releases[0].id)
  assert.equal(t.poll().command.install72.cleanupHours,168)
})
test('Annulation • uniquement une demande encore en attente, identifiant exact',()=>{
  const t=make()
  ready(t)
  t.request('install')
  const {cancelId}=t.call('state',{}).installRequests[0]
  assert.ok(cancelId)
  const cancel=id=>t.request({kind:'cancel',id})
  assert.throws(()=>cancel('ancien'))
  cancel(cancelId)
  assert.equal(t.poll().installRequests.length,0)
  t.request('install')
  const {id}=t.poll().installRequests[0]
  t.report({state:'installing',tag:'v1'},id)
  assert.throws(()=>cancel(id))
  assert.equal(t.call('state',{}).installRequests[0].cancelId,undefined)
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
  assert.deepEqual(t.s.commands,[])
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
test('Corbeille • rapport authentifié, sans seconde alerte ni modification des historiques',()=>{
  const t=make()
  ready(t)
  const j=t.s.jobs[0]
  const event={id:j.id,seq:2,state:'done',verified:true,bytes:j.total,recycled:true}
  t.mobile('folder',null,j.id)
  t.request('install')
  const keep=()=>JSON.stringify([t.s.activity,t.s.notices,t.db.out,j.at,t.r.downloaded,t.r.downloadedAt,t.r.installState])
  const before=keep()
  assert.throws(()=>t.mobile('recycle',event,j.id))
  assert.throws(()=>t.poll({reports:[{...event,verified:false}]}))
  assert.throws(()=>t.poll({reports:[{...event,bytes:0}]}))
  assert.equal(j.recycled,undefined)
  for(const seq of [2,2,1,3]){
    const reply=t.poll({reports:[{...event,seq}]})
    assert.equal(reply.command,null)
    assert.deepEqual(reply.installRequests,[])
    assert.equal(keep(),before)
  }
  for(const view of [t.call('state',{}),t.pc('desktop')]){
    assert.equal(view.jobs[0].recycled,true)
    assert.equal(view.repos[0].downloadRecycled,true)
    assert.equal(view.repos[0].downloaded,'v1')
  }
  const mobile=t.call('state',{})
  assert.match(settings(mobile),/48 h/)
  const detail=sheet(mobile,'detail',j.release,false)[1]
  assert.match(detail,/data-action="again"/)
  assert.doesNotMatch(detail+transfers(mobile,false),/data-action="folder"/)
  assert.doesNotMatch(sheet(mobile,'installation',t.r.id,false)[1],/data-action="installRequest"|Prêt à installer/)
  assert.throws(()=>t.mobile('folder',null,j.id))
  assert.throws(()=>t.request('install'))
  t.advance(1000)
  t.mobile('again',null,j.release)
  const {command}=t.poll()
  const done={id:command.id,state:'done',seq:1,bytes:256,speed:0,verified:true,extracted:false,removed:false,count:0}
  t.poll({ack:command.id,accepted:true,reports:[done,{...event,seq:4}]})
  assert.equal(t.r.downloadRecycled,false)
  assert.match(sheet(t.s,'detail',j.release,false)[1],/data-action="folder"/)
  t.request('install')
  assert.equal(t.poll().installRequests.length,1)
})
test('Corbeille • conserver la version vérifiée même après archivage du transfert',()=>{
  for(const archived of [false,true]){
    const t=make()
    ready(t)
    t.report({state:'verified',tag:'v1'})
    const j=t.s.jobs[0]
    if(archived)t.s.jobs=[]
    const before=JSON.stringify([t.r.installState,t.r.local,t.r.verifiedTag,t.s.notices])
    t.poll({reports:[{id:j.id,state:'done',seq:2,verified:true,bytes:j.total,recycled:true}]})
    assert.equal(t.r.downloadRecycled,true)
    assert.equal(JSON.stringify([t.r.installState,t.r.local,t.r.verifiedTag,t.s.notices]),before)
  }
})
test('Installation • seules les informations structurées du PC authentifié sont conservées',()=>{
  const t=make(),target=t.r.id
  assert.throws(()=>t.call('pc',{op:'install-state',target,value:{state:'verified',tag:'v1'}}),/non autorisé/)
  assert.throws(()=>t.mobile('install-state',{state:'verified'}))
  for(const field of ['approvedMethod','constructor','__proto__','rule'])assert.throws(()=>t.pref(field,true))
  for(const method of ['custom','multi','C:/test','../mods','__proto__'])assert.throws(()=>t.pref('method',method))
  for(const value of [{state:'other'},{reason:'chemin privé'},{method:'../'},{path:'X:'},{progress:101},
    {tag:'C:/exemple'},{approvedMethod:'script'},{bytes:-1},{conflicts:.4}]){
    assert.throws(()=>t.report({state:'ready',...value}))
  }
  assert.equal(t.r.installState,undefined)
  assert.equal(t.r.local,null)
  assert.throws(()=>t.request('install'))
  assert.throws(()=>t.request({kind:'verify',path:'x'}))
  assert.throws(()=>t.request('cmd'))
})
test('Démo • seul le relais fictif accepte un état transmis par la session Qt via action',()=>{
  const service=relay()
  try{
    const {session}=service.request('/api/start','',{})
    const value={state:'conflict',conflicts:3,reason:'modified',tag:'v2.4.0'}
    const request={kind:'install-state',target:'r0',value,stamp:Date.now(),nonce:randomUUID()}
    assert.ok(service.request('/api/action',session,request).ok)
    const desktop=service.request('/api/desktop',session,{})
    assert.equal(desktop.repos[0].installState.conflicts,3)
    assert.deepEqual(desktop.repos[0].installState,service.request('/api/state',session,{}).repos[0].installState)
    const t=make()
    assert.throws(()=>t.mobile('install-state',value))
  }finally{service.close()}
})
test('Installation • préférences héritées, conflits et verrouillage des autorisations Windows',()=>{
  const t=make()
  assert.equal(installOptions(t.s,t.r).autoInstall,false)
  t.pc('desktop-action',{kind:'install-pref',target:'global',value:{field:'allowBeta',before:null,next:true}})
  assert.equal(t.call('state').prefs.install72.allowBeta,true)
  t.pref('allowBeta',false)
  assert.equal(t.pc('desktop').repos[0].install72.allowBeta,false)
  assert.throws(()=>t.pref('allowBeta',true),/déjà modifié/)
  t.pref('allowBeta',null,false)
  assert.equal(installOptions(t.s,t.r).allowBeta,true)
  assert.throws(()=>t.pref('autoInstall',true))
  t.report({state:'ready',approvedMethod:'custom',tag:'v1'})
  t.pref('method','custom')
  t.pref('autoInstall',true)
  t.report({state:'changed',reason:'instructions',tag:'v1'})
  assert.equal(t.r.installState.approvedMethod,null)
  assert.throws(()=>t.request('install'))
  t.pref('method','script','custom')
  assert.throws(()=>t.request('install'))
  t.pc('poll',{sources:[{...t.source,downloadOnly:true}]})
  assert.throws(()=>t.request('verify'))
})
test('Installation • PC hors ligne, répétition, report, acquittement perdu puis synchronisation unique',()=>{
  const t=make()
  ready(t)
  assert.equal(t.r.local,null)
  t.advance(80000)
  t.request('install')
  t.request('install')
  assert.equal(t.call('state').pc,false)
  assert.equal(t.call('state').installRequests.length,1)
  assert.equal(t.call('state').installRequests[0].device,undefined)
  assert.throws(()=>t.request('analyze'),/attente/)
  assert.equal(t.pc('poll').installRequests,undefined)
  const [cmd]=t.poll().installRequests
  assert.deepEqual(t.pc('desktop').installRequests,[cmd])
  assert.equal(cmd.method,'plugins')
  assert.equal(cmd.tag,'v1')
  t.report({state:'installing',tag:'v1',progress:10},cmd.id)
  assert.equal(t.call('state').repos[0].installState.progress,10)
  t.report({state:'game',tag:'v1',reason:'game'},cmd.id)
  assert.equal(t.poll().installRequests[0].id,cmd.id)
  assert.equal(t.call('state').repos[0].installState.state,'game')
  assert.equal(t.call('state').repos[0].installState.progress,undefined)
  t.report({state:'installing',tag:'v1',progress:72},cmd.id)
  assert.equal(t.call('state').repos[0].installState.progress,72)
  assert.throws(()=>t.report({state:'verified',tag:'v2'},cmd.id))
  const end={state:'verified',tag:'v1',backups:1,bytes:1500}
  t.report(end,cmd.id)
  t.report(end,cmd.id)
  assert.equal(t.s.notices.filter(n=>n.stage==='verified').length,1)
  assert.equal(t.pc('desktop').repos[0].local,'v1')
  assert.equal(t.call('state').repos[0].verifiedTag,'v1')
  assert.deepEqual(t.poll().installRequests,[])
  assert.throws(()=>t.request('install'))
  const display=presentation(t.s,t.s.notices[0])
  assert.match(display.title,/✅ atelier/)
  assert.match(display.body,/Sauvegarde créée/)
})
test('Installation • annulation en cas de révocation, changement de règle, expiration ou retrait',()=>{
  for(const action of ['revoke','rule','missing','asset','expired','remove','trust']){
    const t=make()
    ready(t)
    t.request('install')
    const [order]=t.poll().installRequests
    if(action==='revoke')t.mobile('logout')
    if(action==='rule')t.pref('method','scripts')
    if(action==='missing')t.merge([])
    if(action==='asset')t.merge([release(1,{assets:[{id:555,name:'autre.dll',size:10}]})])
    if(action==='expired')t.advance(8*86400000)
    if(action==='remove')t.mobile('follow',false)
    if(action==='trust')t.poll({sources:[]})
    assert.deepEqual(t.poll().installRequests,[],action)
    assert.throws(()=>t.report({state:'verified',tag:'v1'},order.id))
  }
})
test('Installation • fenêtre de confirmation périmée et détail du changement',()=>{
  const t=make()
  ready(t)
  const count=t.s.notices.length
  t.pc('install-state',{target:t.r.id,value:{state:'ready',approvedMethod:'mods',method:'mods',tag:'v1',reason:'guide'}})
  assert.equal(t.s.notices.length,count)
  assert.throws(()=>t.request({kind:'install',tag:'v2',method:'mods'}),/changé/)
  assert.throws(()=>t.request({kind:'install',tag:'v1',method:'scripts'}),/changé/)
  assert.throws(()=>t.request({kind:'install',tag:'v1',method:'mods',args:[]}))
  t.request({kind:'install',tag:'v1',method:'mods'})
  t.report({state:'changed',tag:'v1',method:'plugins',reason:'instructions'})
  assert.deepEqual(t.poll().installRequests,[])
  assert.match(presentation(t.s,t.s.notices[0]).body,/mods → bin\\plugins/)
})
test('Installation • notifications ciblées, confidentialité, dédoublonnage et désactivation',()=>{
  const t=make()
  for(const state of ['manual','game','error','conflict','ready','changed','reinstall','partial','restored']){
    const count=t.s.notices.length
    t.report({state,tag:'v1'})
    t.report({state,tag:'v1'})
    assert.equal(t.s.notices.length,count+1)
    const n=t.s.notices[0]
    assert.equal(n.source,t.r.id)
    assert.equal(n.type,'installation')
    assert.match(presentation(t.s,n).title,/atelier/)
    if(state==='ready')assert.match(presentation(t.s,n).body,/Mod prêt à installer/)
    if(state==='reinstall')assert.match(presentation(t.s,n).body,/Réinstallation complète/)
    if(state==='game')assert.match(presentation(t.s,n).body,/jeu ouvert/)
    t.s.prefs.pushMode='private'
    assert.doesNotMatch(JSON.stringify(presentation(t.s,n)),/atelier|v1/)
    t.s.prefs.pushMode='detailed'
  }
  t.pref('notify',false)
  t.report({state:'verified',tag:'v1'})
  assert.equal(t.s.notices[0].stage,'restored')
  collect(t.db,now+10000)
  assert.equal(t.db.out.length,0)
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
  assert.equal(t.s.commands.length,1)
  assert.equal(t.pc('poll').command,null)
  const {command}=t.poll()
  assert.equal(command.tag,'v4')
  assert.equal(command.auto72,true)
  assert.equal(command.install72.autoInstall,false)
  assert.equal(t.poll().command.id,command.id)
  t.poll({ack:command.id,accepted:true})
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
  for(const cause of ['beta','multi','withdrawn','disabled','expired','trust','ignored']){
    const t=make()
    t.pref('autoDownload',true)
    const row=release(2)
    if(cause==='beta')row.prerelease=true
    if(cause==='multi')row.assets.push({id:9,name:'choix.dll',size:100})
    t.merge([row,release(1)])
    if(cause==='disabled')t.pref('autoDownload',false,true)
    if(cause==='withdrawn')t.merge([release(1)])
    if(cause==='expired')t.advance(8*86400000)
    if(cause==='trust')t.poll({sources:[]})
    if(cause==='ignored')t.mobile('ignore',null,'gh-2')
    assert.equal(t.poll().command,null,cause)
  }
})
test('Téléchargement automatique • confirmation finale uniquement, extraction seule distincte',()=>{
  const t=make()
  t.pref('autoDownload',true)
  t.report({state:'ready',tag:'v1',approvedMethod:'mods'})
  t.pref('autoInstall',true)
  t.pref('openFolder',false)
  t.pref('deleteZip',false)
  t.s.prefs.installAfter=true
  t.merge([release(2,{assets:[{id:120,name:'exemple.zip',size:256}]}),release(1)])
  const {command}=t.poll()
  assert.equal(command.keepZip,true)
  assert.equal(command.openFolder,false)
  assert.equal(command.install72.autoInstall,true)
  const done={id:command.id,state:'done',seq:1,bytes:256,speed:0,verified:true,extracted:true,removed:false,count:1}
  t.poll({ack:command.id,accepted:true,reports:[done]})
  assert.equal(t.r.local,null)
  assert.equal(t.r.downloaded,'v2')
  assert.ok(!t.s.notices.some(n=>n.type==='transfer'))
  t.report({state:'verified',tag:'v2'})
  assert.equal(t.s.notices[0].type,'installation')
})

test('Perte de la preuve locale après changement de racine ou de fichiers',()=>{
  for(const event of [{state:'manual',reason:'root'},{state:'conflict',reason:'modified',tag:'v1'}]){
    const t=make()
    t.report({state:'verified',tag:'v1'})
    t.report(event)
    assert.equal(t.r.verifiedTag,null)
    assert.equal(t.r.local,null)
  }
})
