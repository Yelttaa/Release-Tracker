import test from 'node:test'
import assert from 'node:assert/strict'
import {randomUUID,randomBytes} from 'node:crypto'
import {hash,initial,mergeFeed,route,collect} from '../connected.mjs'
import {presentation} from '../notifications71.mjs'
import {installOptions} from '../public/install72.js'
import {sheet,transfers,settings} from '../public/pages.js'
import {relay} from '../demos/relay.mjs'
import {inferType} from '../install72.mjs'
import {declareExtraction,smartSelection} from '../public/install72.js'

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

const smart=(t,b={})=>t.poll({smart73:true,trust71:true,...b})
const enable=t=>t.pref('smartInstall',true,null,'global')
const cap=(t,mode)=>t.pref('modeLimit73',mode,t.s.prefs.install72?.modeLimit73??null,'global')

test('Limite d’installation • réglage global strict, niveau effectif et synchronisation',()=>{
  const t=make()
  assert.doesNotMatch(settings(t.call('state',{})),/data-option="modeLimit73"/)
  enable(t)
  assert.equal(smart(t).modeLimit73,'auto')
  assert.throws(()=>t.pref('modeLimit73','manual'))
  for(const other of ['automatic',false,1,{},null,'__proto__'])assert.throws(()=>cap(t,other))
  for(const mode of ['assisted','manual','auto']){
    cap(t,mode)
    const view=t.call('state',{})
    assert.match(settings(view),new RegExp('value="'+mode+'" selected'))
    assert.match(sheet(view,'installation','global',false)[1],/data-option="modeLimit73"/)
    assert.doesNotMatch(sheet(view,'installation',t.r.id,false)[1],/data-option="modeLimit73"/)
    assert.equal(t.pc('desktop').prefs.install72.modeLimit73,mode)
    assert.equal(smart(t).modeLimit73,mode)
  }
  t.pc('desktop-action',{kind:'install-pref',target:'global',value:{field:'modeLimit73',before:'auto',next:'manual'}})
  assert.equal(t.call('state',{}).prefs.install72.modeLimit73,'manual')
  assert.throws(()=>t.pref('modeLimit73','auto','assisted','global'),/synchronise/)
  assert.equal(installOptions(t.s,{...t.r,install72:{modeLimit73:'auto'}}).modeLimit73,'manual')
})

test('Limite d’installation • commande jamais promue même après déconnexion ou reprise',()=>{
  for(const mode of ['assisted','manual']){
    const t=make()
    enable(t)
    cap(t,mode)
    t.merge([packed('atelier.zip'),release(1)])
    cap(t,'auto')
    const {command:c}=smart(t)
    assert.equal(c.install72.modeLimit73,mode)
    assert.equal(c.install72.autoInstall,false)
    assert.equal(c.zipOnly,mode==='manual')
    if(c.zipOnly)assert.equal(c.keepZip,true)
    assert.equal(smart(t).restrictions73[c.id],mode)
    assert.equal(t.pc('desktop').restrictions73[c.id],mode)
    const extracted=mode==='assisted'
    const done={id:c.id,state:'done',seq:1,bytes:c.total,speed:0,verified:true,extracted,removed:extracted,count:extracted?2:0}
    const reply=smart(t,{ack:c.id,accepted:true,reports:[done]})
    assert.equal(reply.restrictions73[c.id],mode)
    assert.equal(t.pc('desktop').restrictions73[c.id],mode)
    assert.equal(t.r.local,null)
    assert.equal(t.r.extracted,extracted)
    assert.equal(t.s.jobs[0].autoInstall72,false)
    t.report({state:'ready',approvedMethod:'plugins',tag:t.r.downloaded,reason:'guide'})
    assert.throws(()=>t.request('install'),/préautorisée/)
  }
})

test('Limite d’installation • rétrogradation avant ou après accusé, fichiers individuels et archives',()=>{
  for(const before of [true,false])for(const file of ['atelier.zip','atelier.asi']){
    const t=make()
    enable(t)
    t.merge([packed(file),release(1)])
    const c=smart(t).command
    const ack={ack:c.id,accepted:true}
    if(!before)smart(t,ack)
    cap(t,'assisted')
    cap(t,'manual')
    cap(t,'auto')
    const again=smart(t)
    assert.equal(again.restrictions73[c.id],'manual')
    if(before){
      assert.equal(again.command.zipOnly,file.endsWith('.zip'))
      assert.equal(again.command.install72.autoInstall,false)
      smart(t,ack)
    }
    assert.equal(t.pc('desktop').restrictions73[c.id],'manual')
    smart(t,{reports:[{id:c.id,state:'done',seq:1,bytes:c.total,speed:0,verified:true,extracted:false,removed:false,count:0}]})
    assert.equal(t.s.jobs[0].zipOnly,file.endsWith('.zip'))
    assert.equal(t.r.local,null)
    assert.equal(t.s.notices.filter(n=>n.type==='zip').length,1)
  }
})

test('Limite d’installation • rétrogradation révoque une copie en attente',()=>{
  const t=make()
  ready(t)
  enable(t)
  t.request('install')
  cap(t,'assisted')
  assert.deepEqual(smart(t).installRequests,[])
  assert.throws(()=>t.request('install'))
})

test('Preuves de version • champs fermés, sans autorisation ni réutilisation pour un autre tag',()=>{
  const t=make()
  enable(t)
  const value={state:'ready',tag:'v1',mode73:'assisted',asset73:'verified',destination73:'unknown',
    replacement73:'none',deps73:'conflict',compat73:'documented',play73:'loaded',preparation73:'saved'}
  for(const key of Object.keys(value).filter(k=>k.endsWith('73'))){
    for(const text of ['chemin/personnel',null,true,['verified'],'toString'])assert.throws(()=>t.report({...value,[key]:text}))
  }
  assert.throws(()=>t.report({...value,tag:null}))
  assert.throws(()=>t.report({...value,details:[]}))
  t.report(value)
  for(const view of [t.call('state',{}),t.pc('desktop')])assert.equal(view.repos[0].installState.preparation73,'saved')
  const html=()=>sheet(t.call('state',{}),'installation',t.r.id,false)[1]
  for(const text of ['Vérifications Windows · v1','Cibles inventoriées','Chargement constaté','Assisté'])assert.ok(html().includes(text),text)
  assert.doesNotMatch(html(),/Sauvegarde vérifiée|Test confirmé/)
  assert.throws(()=>t.request('install'))
  t.merge([packed('atelier.zip'),release(1)])
  assert.doesNotMatch(html(),/Vérifications Windows · v1|Cibles inventoriées|Chargement constaté/)
  t.report({state:'ready',tag:'v2'})
  assert.equal(t.pc('desktop').repos[0].installState.mode73,undefined)
})
const packed=(...names)=>release(2,{assets:names.map((name,i)=>({name,id:200+i,size:256}))})
test('Mode intelligent • activation globale explicite, révision, aucune reprise historique',()=>{
  const t=make()
  const baseline=smart(t)
  assert.equal(baseline.smartInstall,false)
  assert.equal(installOptions(t.s,t.r).smartInstall,false)
  assert.throws(()=>t.pref('smartInstall',true))
  assert.throws(()=>t.pref('smartInstall',1,null,'global'))
  assert.throws(()=>t.pref('smartInstall',null,null,'global'))
  enable(t)
  assert.equal(t.pc('desktop').prefs.install72.smartInstall,true)
  assert.notEqual(smart(t).reconcile,baseline.reconcile)
  assert.equal(smart(t).command,null)
  t.merge([release(1)])
  assert.equal(smart(t).command,null)
  assert.throws(()=>t.pref('smartInstall',false,null,'global'),/synchronise/)
  t.pc('desktop-action',{kind:'install-pref',target:'global',value:{field:'smartInstall',before:true,next:false}})
  assert.equal(t.call('state',{}).prefs.install72.smartInstall,false)
  assert.match(settings(t.call('state',{})),/Installation intelligente des mods/)
  t.merge([release(2),release(1)])
  assert.equal(smart(t).command,null)
})
test('Mode intelligent • reprise PC hors ligne, dernière version seule, garde-fous et preuve de copie',()=>{
  const t=make()
  enable(t)
  t.s.prefs.installAfter=true
  for(const field of ['backup','preserveConfig','deferGame'])t.pref(field,false)
  t.advance(100000)
  const p=packed('atelier.zip')
  t.merge([p,release(1)])
  t.merge([p,release(1)])
  assert.equal(t.s.commands.length,1)
  assert.equal(t.poll().command,null)
  const newRelease=release(3,{assets:[{name:'atelier.zip',id:301,size:256}]})
  t.merge([newRelease,p,release(1)])
  t.advance(9*86400000)
  const {command:c}=smart(t)
  assert.equal(c.tag,'v3')
  assert.equal(c.auto72,true)
  assert.equal(smart(t).command.id,c.id)
  for(const field of ['smartInstall','autoInstall','autoDownload','backup','preserveConfig','deferGame'])
    assert.equal(c.install72[field],true,field)
  const done={id:c.id,state:'done',seq:1,bytes:256,speed:0,verified:true,extracted:true,removed:true,count:1}
  smart(t,{ack:c.id,accepted:true,reports:[done]})
  assert.equal(t.r.downloaded,'v3')
  assert.equal(t.r.local,null)
  assert.equal(t.s.jobs.length,1)
  t.report({state:'ready',method:'plugins',smartEligible:true,tag:'v3',added:3})
  assert.ok(!t.s.notices.some(n=>n.type==='installation'||n.type==='transfer'))
  t.report({state:'installing',method:'plugins',tag:'v3',smartEligible:true})
  const final={state:'verified',method:'plugins',tag:'v3',smartEligible:true,backups:1,backupBytes:2097152,bytes:4194304}
  t.report(final)
  const at=t.r.lastInstalledAt
  assert.ok(at)
  t.advance(100000)
  t.report(final)
  assert.equal(t.s.notices.filter(n=>n.type==='installation').length,1)
  for(const view of [t.call('state',{}),t.pc('desktop')]){
    const r=view.repos[0]
    assert.equal(r.installState.smartEligible,true)
    assert.equal(r.local,'v3')
    assert.equal(r.lastInstalledAt,at)
    assert.equal(r.installState.backupBytes,2097152)
  }
  const body=sheet(t.call('state',{}),'installation',t.r.id,false)[1]
  for(const label of ['Voir le plan d’installation','Destination détectée','Disponible','Activé','2 Mo','v3 · vérifiée'])
    assert.ok(body.includes(label),label)
  assert.doesNotMatch(body,/4 Mo/)
})
test('Mode intelligent • annulation en cas de changement avant transmission',()=>{
  for(const reason of ['off','legacy','beta','asset','newer','stop','manual','script','zipOnly','source','trust','missing','ignore']){
    const t=make()
    enable(t)
    const p=packed('atelier.zip')
    if(reason==='beta')p.prerelease=true
    t.merge([p,release(1)])
    if(reason==='off')t.pref('smartInstall',false,true,'global')
    if(reason==='legacy'){assert.equal(t.poll().command,null);continue}
    if(reason==='asset')t.merge([packed('nouveau.zip'),release(1)])
    if(reason==='newer')t.merge([release(3,{assets:[]}),p,release(1)])
    if(reason==='stop')t.mobile('follow',false)
    if(['manual','script'].includes(reason))t.pref('method',reason)
    if(reason==='zipOnly')t.mobile('change',{field:'zipOnly',before:null,next:true})
    if(reason==='source')t.mobile('change',{field:'repoType',before:'mod',next:'tools'})
    if(reason==='trust')smart(t,{sources:[]})
    if(reason==='missing')t.merge([release(1)])
    if(reason==='ignore')t.mobile('ignore',null,'gh-2')
    assert.equal(smart(t).command,null,reason)
  }
})
test('Mode intelligent • pas de variante implicite ni de fichiers de configuration isolés',()=>{
  for(const names of [['atelier-win.zip','atelier-x64.zip'],['atelier.zip','atelier-addon.zip'],
    ['atelier.zip','addon.7z'],['atelier.7z','atelier.rar'],['atelier.zip','ATELIER.zip'],
    ['atelier.dll','atelier.json'],['atelier.txt'],['atelier.xml'],['atelier.ini'],['setup.exe']]){
    const t=make()
    enable(t)
    t.merge([packed(...names),release(1)])
    t.merge([packed(...names),release(1)])
    assert.equal(smart(t).command,null)
    assert.equal(t.pc('desktop').repos[0].smartAsset,undefined)
    assert.equal(t.s.notices.filter(n=>n.type==='installation').length,1)
    assert.match(presentation(t.s,t.s.notices.find(n=>n.type==='installation')).body,/manuelle/)
  }
  for(const ext of ['zip','7z','rar','asi','lua','luau','dll','pak']){
    const t=make()
    enable(t)
    t.merge([packed('atelier.'+ext),release(1)])
    assert.equal(smart(t).command.file,'atelier.'+ext)
  }
})
test('Mode intelligent • projets distincts, même publication et nom exact, jamais le premier par défaut',()=>{
  const t=make()
  enable(t)
  t.merge([packed('nuage.zip','Atelier-v2.zip'),release(1)])
  const chosen={file:'Atelier-v2.zip',tag:'v2',asset:201}
  assert.deepEqual(t.pc('desktop').repos[0].smartAsset,chosen)
  assert.equal(smart(t).command.asset,201)
  const p=t.r.releases[0]
  t.mobile('asset-policy',{tag:p.tag,items:[{file:'nuage.zip',role:'primary'},{file:'Atelier-v2.zip',role:'variant'}]})
  assert.deepEqual(smartSelection(t.r,p).map(a=>a.file),['nuage.zip'])
  assert.equal(t.pc('desktop').repos[0].smartAsset,undefined)
})

const trio=()=>packed('Ate-v2-alternative.zip','Ate.dll','Atelier-2.zip')
const verifiedBundle=()=>({release:'gh-2',primary:202,other:200,duplicate:201,sizes:[256,256,256]})
test('Plateforme • un trio ne vaut pas preuve, seule l’étude du PC authentifié débloque la commande',()=>{
  const t=make()
  enable(t)
  t.merge([trio(),release(1)])
  const reply={target:t.r.id,repoType:'mod',tag:'v2',windows73:verifiedBundle()}
  assert.deepEqual(smartSelection(t.r,t.r.releases[0]),[])
  assert.equal(t.pc('desktop').repos[0].smartAsset,undefined)
  assert.throws(()=>t.mobile('classify73',reply))
  assert.throws(()=>t.call('pc',{op:'classify73',...reply}))
  assert.equal(smart(t).command,null)
  t.pc('classify73',{target:t.r.id,repoType:'mod',tag:'v2'})
  assert.equal(smart(t).command,null)
  t.pc('classify73',reply)
  assert.deepEqual(t.pc('desktop').repos[0].smartAsset,{file:'Atelier-2.zip',tag:'v2',asset:202})
  const command=smart(t).command
  assert.equal(command.asset,202)
  assert.equal(command.install72.smartInstall,true)
  t.pc('classify73',reply)
  assert.equal(smart(t).command.id,command.id)
  assert.equal(t.s.commands.length,1)
  assert.equal(t.s.notices.filter(n=>n.type==='installation').length,0)
  const updated=trio()
  updated.assets[0].digest='sha256:'+'1'.repeat(64)
  t.merge([updated,release(1)])
  assert.equal(t.pc('desktop').repos[0].smartAsset,undefined)
  assert.equal(smart(t).command,null)
})
test('Plateforme • aucun choix par défaut si la variante, le tag ou la DLL sont incertains',()=>{
  const t=make()
  enable(t)
  t.merge([trio(),release(1)])
  const send=windows73=>t.pc('classify73',{target:t.r.id,repoType:'mod',tag:'v2',windows73})
  for(const field of [{primary:201},{other:202},{duplicate:200},{release:'gh-1'},{sizes:[256,257,256]},
    {sizes:['256',256,256]},{sizes:[256,256]},{extra:'no'},{primary:'202'}]){
    assert.throws(()=>send({...verifiedBundle(),...field}))
    assert.equal(smart(t).command,null)
  }
  send(null)
  assert.equal(smart(t).command,null)
  assert.equal(t.r.smartIssue.reason,'assets')
  assert.equal(t.s.notices.filter(n=>n.type==='installation').length,1)
  for(const names of [['Ate-v3-alternative.zip','Ate.dll','Atelier-2.zip'],
      ['Ate-v2-alternative.zip','Other.dll','Atelier-2.zip'],
      ['Ate-v2-alternative.zip','Ate.dll','Autre-2.zip'],
      ['Ate-v2-alternative.zip','Ate.dll','Atelier-2.zip','Autre.zip']]){
    t.merge([packed(...names),release(1)])
    assert.throws(()=>send(verifiedBundle()))
    assert.equal(t.pc('desktop').repos[0].smartAsset,undefined)
    assert.equal(smart(t).command,null)
  }
})
test('Plateforme • pas de réactivation historique ni de perte d’un choix explicite',()=>{
  const t=make()
  t.merge([trio(),release(1)])
  const send=()=>t.pc('classify73',{target:t.r.id,repoType:'mod',tag:'v2',windows73:verifiedBundle()})
  assert.throws(send)
  enable(t)
  send()
  assert.equal(t.pc('desktop').repos[0].smartAsset.asset,202)
  assert.equal(smart(t).command,null)
  t.mobile('asset-policy',{tag:'v2',items:trio().assets.map(a=>({file:a.name,role:a.id===201?'primary':'variant'}))})
  assert.throws(send)
  assert.deepEqual(smartSelection(t.r,t.r.releases[0]).map(a=>a.file),['Ate.dll'])
  assert.equal(smart(t).command,null)
})
test('Mode intelligent • les archives de développement ne sont ni installées ni confondues avec un complément',()=>{
  for(const [main,extra] of [['A-1.0.zip','A-1.0-source.zip'],['A-v8.zip','A-v8-build-assets.zip'],
                            ['A-1.0.zip','A-1.0-sources.7z'],['A-1.0.zip','A-1.0-src.zip']]){
    const t=make()
    enable(t)
    const entry=packed(extra,main)
    entry.tag_name=main.includes('1.0')?'v1.0':'v8'
    t.merge([entry,release(1)])
    assert.equal(t.pc('desktop').repos[0].smartAsset.file,main)
    assert.equal(smart(t).command.file,main)
    assert.equal(t.r.releases[0].archives.length,2)
    assert.deepEqual(smartSelection(t.r,{...t.r.releases[0],archives:null,file:extra}),[])
  }
})
test('Mode intelligent • projets frères, citation et version uniques obligatoires, preuve stable sans les notes SQLite',()=>{
  const first='Autre-Projet-1.3.zip',second='Mon-Projet-2.3.zip'
  for(const [tag,note,file] of [
    ['v2.3','Download '+second+'.',second],['v1.3','Installer '+first+' puis '+first,first],
    ['v2.3',first],['v1.3',second],['v1.3',''],['v1.3',first+' et '+second],['v1.3','alt-'+first],
    ['v1.3',first+'.exe'],['v1.3.1',first]
  ]){
    const t=make()
    enable(t)
    const entry={...packed(first,second),body:note,tag_name:tag}
    t.merge([entry,release(1)])
    const p=t.r.releases[0]
    p.original=''
    p.notes=[['Installation',first]]
    assert.equal(smart(t).command?.file,file,note)
    assert.equal(t.pc('desktop').repos[0].smartAsset?.file,file)
    t.merge([{...entry,body:'Sans citation.'},release(1)])
    assert.equal(p.citedAsset,undefined)
    assert.equal(t.pc('desktop').repos[0].smartAsset,undefined)
  }
  for(const sibling of ['Autre-Projet-2.3.zip','Mon-Projet-1.3.zip','Mon-Projet-Lite-1.3.zip']){
    const t=make()
    enable(t)
    t.merge([{...packed(sibling,second),body:second,tag_name:'v2.3'},release(1)])
    assert.equal(smart(t).command,null)
  }
})
test('Classification PC • choix manuel conservé, protection permanente du navigateur et schéma fermé',()=>{
  const t=make()
  const body={target:t.r.id,repoType:'extension',tag:'v1'}
  assert.throws(()=>t.mobile('classify73',body))
  assert.throws(()=>t.pc('classify73',{...body,tag:'v0'}))
  assert.throws(()=>t.pc('classify73',{...body,repoType:'__proto__'}))
  t.mobile('change',{field:'repoType',before:'mod',next:'mod'})
  enable(t)
  t.pc('classify73',body)
  assert.equal(t.r.repoType,'mod')
  assert.equal(t.r.browserExtension72,true)
  assert.equal(installOptions(t.s,t.r).smartInstall,false)
  assert.throws(()=>t.request('verify'))
  t.merge([release(2),release(1)])
  assert.equal(smart(t).command,null)
  assert.equal(installOptions(t.s,t.r).cleanupHours,0)
  for(const value of [{smartEligible:true},{smartEligible:'oui'},{backupBytes:-1},{files:['privé']},{path:'local'}])
    assert.throws(()=>t.report({state:'ready',...value}))
  const v=make()
  enable(v)
  v.merge([release(2,{body:'Plugin LMB, Chrome extension'}),release(1)])
  assert.equal(v.r.browserExtension72,true)
  assert.equal(smart(v).command,null)
})
test('Mode intelligent • origine authentifiée et révocation avant un envoi du PC',()=>{
  const t=make()
  enable(t)
  t.pc('desktop-action',{kind:'add',value:'https://github.com/demo/nebuleuse'})
  t.mobile('add','https://github.com/demo/nuage')
  const first=smart(t,{sources:[t.source]})
  assert.equal(first.sources.find(r=>r.repo==='demo/nebuleuse').addedOnPC,true)
  const mobile=first.sources.find(r=>r.repo==='demo/nuage')
  assert.equal(mobile.addedBy,first.paired[0])
  assert.equal(mobile.addedOnPC,undefined)
  const sources=[t.source,{repo:mobile.repo,smartTrusted73:true,bootstrap:[release(3)]}]
  smart(t,{sources})
  const r=t.s.repos.find(r=>r.slug==='nuage')
  mergeFeed(t.s,r,[release(4),release(3)],now+15000)
  assert.equal(t.s.commands.length,1)
  t.mobile('logout')
  assert.equal(smart(t,{sources}).command,null)
  assert.equal(r.approved,false)
  assert.equal(t.s.commands.length,0)
})
test('Mode intelligent • premier ajout après activation, source épinglée et type confirmé avant transfert',()=>{
  for(const origin of ['mobile','pc']){
    const t=make()
    enable(t)
    const repo='demo/nuage'
    if(origin==='mobile')t.mobile('add','https://github.com/'+repo)
    else t.pc('desktop-action',{kind:'add',value:'https://github.com/'+repo})
    const target=t.s.repos[0].id
    const sources=[t.source,{repo,smartTrusted73:origin==='mobile',bootstrap:[release(4,{body:'Nouveautés.'})]}]
    assert.equal(smart(t).command,null)
    assert.equal(smart(t,{sources}).command,null)
    assert.equal(t.call('state',{}).pending73,undefined)
    assert.equal(t.pc('desktop').pending73,undefined)
    t.pc('classify73',{target,repoType:'mod',tag:'v4'})
    const transfer=smart(t,{sources}).command
    assert.equal(transfer.tag,'v4')
    assert.equal(transfer.repo,repo)
    assert.equal(transfer.install72.smartInstall,true)
    t.pc('classify73',{target,repoType:'mod',tag:'v4'})
    assert.equal(smart(t).command.id,transfer.id)
    assert.equal(t.s.commands.length,1)
    assert.equal(t.s.notices.length,0)
  }
})
test('Mode intelligent • activation différée, révocation, retrait et absence de transfert rétroactif',()=>{
  for(const cause of ['before','off','ignore','type','revoke','mutated']){
    const t=make()
    if(cause!=='before')enable(t)
    t.mobile('add','https://github.com/demo/nuage')
    const r=t.s.repos[0]
    const sources=[t.source,{repo:'demo/nuage',smartTrusted73:true,bootstrap:[release(4,{body:''})]}]
    assert.equal(smart(t,{sources}).command,null)
    if(cause==='before')enable(t)
    if(cause==='off'){t.pref('smartInstall',false,true,'global');t.pref('smartInstall',true,false,'global')}
    if(cause==='ignore')t.mobile('ignore',null,'gh-4')
    if(cause==='type')t.pc('classify73',{target:r.id,repoType:'extension',tag:'v4'})
    if(cause==='mutated')mergeFeed(t.s,r,[release(4,{body:'',assets:[{name:'variante.zip',size:200,id:7}]})],now+10000)
    if(cause==='revoke')t.mobile('logout')
    else t.pc('classify73',{target:r.id,repoType:'mod',tag:'v4'})
    assert.equal(smart(t,{sources}).command,null,cause)
  }
})
test('Mode intelligent • aucune régression de version, aucun tag doublé, logiciel incompatible',()=>{
  for(const cause of ['older','duplicate','software','beforeSend']){
    const t=make()
    enable(t)
    if(cause==='older')t.report({state:'verified',tag:'v3'})
    if(cause==='software')t.mobile('change',{field:'repoType',before:'mod',next:'mod'})
    t.merge([release(2,{tag_name:cause==='duplicate'?'v1':'v2'}),release(1)])
    if(cause==='software')t.pc('classify73',{target:t.r.id,repoType:'windows',tag:'v2'})
    if(cause==='beforeSend')t.report({state:'verified',tag:'v3'})
    assert.equal(smart(t).command,null,cause)
    if(['older','duplicate'].includes(cause))assert.equal(t.r.smartIssue.reason,cause)
    assert.equal(t.r.lastInstalledAt,undefined)
  }
})
