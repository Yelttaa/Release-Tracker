import test from 'node:test'
import assert from 'node:assert/strict'
import {randomBytes,randomUUID,createECDH} from 'node:crypto'
import {spawn} from 'node:child_process'
import {createServer} from 'node:http'
import {once} from 'node:events'
import {setTimeout as delay} from 'node:timers/promises'
import * as webPush from 'web-push'
import {hash,initial,route,advance,decode,mergeFeed,scanSource,recordRelease,collect,dispatchPush} from '../connected.mjs'

const secret=()=>randomBytes(32).toString('base64url')
function lab(){
  let now=Date.now(),db=initial(now)
  const credential=secret(),env={PC_HASH:hash(credential)}
  function call(kind,body={},session='',agent=false){
    const working=structuredClone(db)
    const result=route(working,{path:'/api/'+kind,body:{stamp:now,nonce:randomUUID(),...body},
      session,auth:agent?'Bearer '+credential:null},env,now)
    db=working
    return result
  }
  const pc=fields=>call('pc',{op:'poll',...fields},'',true)
  const {cookie}=call('join',pc({op:'pair'}))
  const act=(kind,target,value)=>call('action',{kind,target,value},cookie)
  const state=()=>call('state',{},cookie)
  const release=(size=40,id=101)=>recordRelease(db.s,db.s.repos[0],{id,tag_name:'v'+id,
    published_at:new Date(now).toISOString(),body:'Contenu fictif',assets:[{id:1011,name:'data.zip',size}]},now)
  return {call,act,state,pc,release,credential,env,db:()=>db,advance(ms){now+=ms;advance(db,now)}}
}
test('PC absent, commande persistante après six heures, retrait et aucun avancement par le relais',()=>{
  const t=lab()
  t.pc({sources:[{repo:'demo/atlas'}]})
  t.release()
  t.advance(80000)
  assert.equal(t.state().pc,false)
  t.act('download','gh-101')
  assert.throws(()=>t.act('download','gh-101'),/attente/)
  const pending=t.state().commands[0]
  t.advance(21600000)
  assert.throws(()=>t.act('download','gh-101'),/attente/)
  const {command:c}=t.pc()
  assert.equal(c.id,pending.id)
  assert.equal(t.pc().command.id,c.id)
  t.pc({ack:c.id,accepted:true,reports:[{id:c.id,state:'running',seq:1,bytes:8,speed:2}]})
  t.advance(800000)
  assert.equal(t.state().jobs[0].percent,20)
  assert.throws(()=>t.pc({reports:[{id:c.id,state:'done',seq:2,bytes:40,speed:0}]}))
  t.act('pause',c.id)
  t.act('withdraw',t.state().commands[0].id)
  assert.equal(t.pc().command,null)
})
test('Notifications supprimées puis restaurées et envoi Web Push chiffré sans réseau',async()=>{
  const t=lab()
  t.pc({sources:[{repo:'demo/atlas'}]})
  t.release()
  const key=createECDH('prime256v1')
  key.generateKeys()
  const vapid=webPush.generateVAPIDKeys()
  Object.assign(t.env,{VAPID_PUBLIC:vapid.publicKey,VAPID_PRIVATE:vapid.privateKey,VAPID_SUBJECT:'https://example.invalid'})
  const sub={endpoint:'https://web.push.apple.com/'+secret(),keys:{auth:randomBytes(16).toString('base64url'),p256dh:key.getPublicKey().toString('base64url')}}
  assert.throws(()=>t.act('subscribe','',{...sub,endpoint:'https://example.invalid/'}))
  t.act('subscribe','',sub)
  t.release(50,102)
  t.act('dismiss','gh-102')
  assert.ok(t.state().repos[0].releases[0].dismissed)
  t.act('undo','gh-102')
  assert.ok(!t.state().repos[0].releases[0].dismissed)
  t.act('test','gh-102')
  const db=t.db()
  collect(db,Date.now())
  assert.equal(db.out.length,1)
  let count=0
  await dispatchPush(db,t.env,Date.now()+10,async(url,request)=>{
    assert.equal(url,sub.endpoint)
    assert.equal(request.method.toUpperCase(),'POST')
    assert.equal(request.redirect,'manual')
    assert.ok(!Buffer.from(request.body).includes('gh-102'))
    assert.equal(new Headers(request.headers).get('content-encoding'),'aes128gcm')
    count++
    return {status:410}
  })
  assert.equal(count,1)
  assert.equal(db.out.length,0)
  assert.ok(!db.devices[0].subscription)
})
test('Agent Python et relais HTTP • vrai ZIP, pause, reprise, extraction et redémarrage', {timeout:30000},async t=>{
  const labtest=lab()
  let origin
  const srv=createServer(async(req,res)=>{
    try{
      assert.equal(req.headers['user-agent'],'Release-Tracker-Mobile')
      const data=await decode(new Request(origin+req.url,{method:req.method,headers:req.headers,body:req,duplex:'half'}),origin)
      const db=labtest.db()
      const result=route(db,data,labtest.env,Date.now())
      res.setHeader('content-type','application/json')
      res.end(JSON.stringify(result))
    }catch{res.writeHead(400);res.end()}
  }).listen(0,'127.0.0.1')
  await once(srv,'listening')
  origin='http://127.0.0.1:'+srv.address().port
  const child=spawn('python',['-B','tests/client_fixture.py'],{windowsHide:true})
  const done=once(child,'exit')
  let error=''
  child.stderr.on('data',data=>error+=data.toString())
  t.after(()=>{srv.close();if(child.exitCode===null)child.kill()})
  child.stdin.end(JSON.stringify({origin,credential:labtest.credential})+'\n')
  const size=await Promise.race([once(child.stdout,'data').then(([data])=>Number(data)),done.then(()=>{throw Error(error)})])
  const until=async fn=>{
    for(let i=0;i<170;i++){
      if(fn())return
      if(child.exitCode!==null)break
      await delay(50)
    }
    assert.fail(error||'Étape non reçue')
  }
  await until(()=>labtest.state().repos.length)
  labtest.release(size)
  labtest.act('download','gh-101')
  const job=()=>labtest.state().jobs[0]
  await until(()=>job()?.bytes>0)
  const running=structuredClone(labtest.state())
  labtest.act('pause',job().id)
  await until(()=>job()?.state==='paused')
  labtest.act('resume',job().id)
  const [code]=await done
  assert.equal(code,0,error)
  assert.equal(job().bytes,size)
  assert.equal(job().state,'done')
  assert.ok(job().verified&&job().removed&&job().extracted)
  assert.equal(job().count,2)
  assert.equal(labtest.state().jobs.length,1)
  assert.equal(labtest.state().repos[0].local,'v101')
  assert.equal(labtest.state().repos[0].downloaded,'v101')
  assert.equal(labtest.state().notices.filter(n=>n.type==='transfer').length,1)
  if(process.env.RT_RENDER==='1')await renderReport(running,labtest.state())
})

test('Publication simultanée de deux versions, amorçage silencieux et synchronisation sans doublon',async()=>{
  const t=lab()
  t.pc({sources:[{repo:'demo/atlas'}]})
  const {s}=t.db()
  const r=s.repos[0]
  const now=Date.now()
  const list=[1,2,3,4].map(id=>({id,tag_name:'v'+id,published_at:new Date(now-100000+id*1000).toISOString(),
    body:'Description '+id,assets:[]}))
  let n=2
  const send=async(url,request)=>{
    assert.equal(url,'https://api.github.com/repos/demo/atlas/releases?per_page=100')
    assert.equal(request.redirect,'manual')
    return Response.json(list.slice(0,n))
  }
  mergeFeed(s,r,await scanSource('demo/atlas',send),now)
  assert.equal(s.notices.length,0)
  assert.equal(r.tag,'v2')
  n=4
  for(let i=0;i<2;i++)mergeFeed(s,r,await scanSource('demo/atlas',send),now)
  assert.equal(s.notices.length,2)
  assert.deepEqual(r.releases.map(p=>p.tag),['v4','v3','v2','v1'])
  assert.deepEqual(r.releases.map(p=>p.read),[false,false,true,true])
  await assert.rejects(scanSource('https://example.invalid',send))
  assert.throws(()=>t.act('download','gh-4'),/indisponible/)
  t.pc({sources:[{repo:'demo/atlas',translations:[{id:'gh-4',notes:[['Installation','Préserver le dossier.']]}]}]})
  assert.equal(t.state().repos[0].releases[0].original,'Description 4')
  assert.equal(t.state().repos[0].releases[0].notes[0][1],'Préserver le dossier.')
})

async function renderReport(running,done){
  const {chromium}=await import('playwright')
  const {local}=await import('../demos/dev.mjs')
  const srv=local({hot:false}).listen(0,'127.0.0.1')
  await once(srv,'listening')
  const browser=await chromium.launch({channel:'chrome'})
  try{
    const origin='http://127.0.0.1:'+srv.address().port
    const page=await browser.newPage({viewport:{width:402,height:889},hasTouch:true,isMobile:true,serviceWorkers:'block'})
    let current=running
    await page.route(origin+'/api/**',r=>r.fulfill({json:r.request().method()==='GET'?current:{}}))
    const capture=async (state,label)=>{
      current=state
      await page.goto(origin+'/#download')
      await page.reload()
      await page.locator('.job').waitFor({timeout:4500})
      await page.waitForTimeout(380)
      await page.screenshot({path:'.local/v7-'+label+'.png'})
    }
    await capture(running,'transfert-reel')
    assert.ok(running.jobs[0].percent>0&&running.jobs[0].percent<100)
    assert.equal(await page.locator('progress').evaluate(el=>el.value),Math.floor(running.jobs[0].percent))
    await capture(done,'termine')
    await page.getByText('2 fichiers · Archive ZIP supprimée').waitFor({timeout:2500})
    const failed=structuredClone(running)
    Object.assign(failed.jobs[0],{state:'error',error:'Échec du contrôle de l’archive'})
    await capture(failed,'erreur')
    await page.locator('[data-action=retry]').waitFor({timeout:2500})
  }finally{await browser.close();srv.close()}
}

test('QR en mémoire avec code à usage unique et sans identifiant permanent',async()=>{
  const {renderPair}=await import('../pair.mjs')
  const t=lab()
  const {pin}=t.pc({op:'pair'})
  const svg=await renderPair('https://tracker.example.invalid/#pair='+pin)
  assert.ok(svg.includes('<svg')&&!svg.includes(t.credential))
  await assert.rejects(renderPair('http://tracker.example.invalid/#pair='+pin))
  t.advance(120000)
  assert.throws(()=>t.act('pc','',true),/réservée/)
  assert.throws(()=>route(t.db(),{path:'/api/join',body:{pin}},t.env,Date.now()+121000),/expiré/)
})

test('Import initial réservé au PC, silencieux et sans écrasement ultérieur',()=>{
  const t=lab()
  const row={id:325,tag_name:'v3.2.5',body:'Essai',published_at:new Date(Date.now()-60000).toISOString(),
    assets:[{id:324,name:'test.zip',size:1200}]}
  assert.throws(()=>t.act('bootstrap','',row))
  const first=t.pc({sources:[{repo:'demo/atlas',bootstrap:[row]}]})
  assert.equal(first.sources[0].pending[0].id,'gh-325')
  assert.equal(t.state().repos[0].tag,'v3.2.5')
  assert.equal(t.state().notices.length,0)
  t.pc({sources:[{repo:'demo/atlas',bootstrap:[{...row,id:456,tag_name:'v4.5.6'}]}]})
  assert.equal(t.state().repos[0].tag,'v3.2.5')
})

test('Le test Web Push reste sur son appareil, réessaie sans doublon et distingue une acceptation',async()=>{
  const t=lab()
  t.pc({sources:[{repo:'demo/atlas'}]})
  t.release()
  const key=createECDH('prime256v1')
  key.generateKeys()
  const vapid=webPush.generateVAPIDKeys()
  Object.assign(t.env,{VAPID_PUBLIC:vapid.publicKey,VAPID_PRIVATE:vapid.privateKey,VAPID_SUBJECT:'https://example.invalid'})
  const sub=()=>({endpoint:'https://web.push.apple.com/'+secret(),keys:{auth:randomBytes(16).toString('base64url'),p256dh:key.getPublicKey().toString('base64url')}})
  const first=sub()
  t.act('subscribe','',first)
  const {cookie}=t.call('join',t.pc({op:'pair'}))
  t.call('action',{kind:'subscribe',value:sub()},cookie)
  t.act('test','gh-101')
  assert.throws(()=>t.act('test','gh-101'),/30 secondes/)
  assert.equal(t.call('state',{},cookie).notices.length,0)
  const db=t.db(),now=Date.now()
  collect(db,now)
  collect(db,now)
  assert.equal(db.out.length,1)
  assert.equal(db.out[0].type,'test')
  await dispatchPush(db,t.env,now,async()=>{throw Error('interruption')})
  assert.equal(db.devices[0].delivery.status,'retry')
  let calls=0
  const ok=async(url)=>{assert.equal(url,first.endpoint);calls++;return {status:201}}
  await dispatchPush(db,t.env,now+1000,ok)
  assert.equal(calls,0)
  await dispatchPush(db,t.env,now+60000,ok)
  assert.equal(calls,1)
  assert.equal(db.out.length,0)
  assert.equal(t.state().delivery.status,'accepted')
  assert.equal(t.pc({op:'status'}).subscriptions,2)
  t.call('action',{kind:'subscribe',value:first},cookie)
  assert.equal(t.pc({op:'status'}).subscriptions,1)
  assert.equal(t.state().subscribed,false)
})

test('Un dépôt mobile doit être autorisé sur Windows et une commande transmise ne peut plus être retirée',()=>{
  const t=lab()
  t.act('add','','https://github.com/demo/atlas')
  t.release()
  assert.throws(()=>t.act('download','gh-101'),/indisponible/)
  t.pc({sources:[{repo:'demo/atlas'}]})
  t.act('download','gh-101')
  const {command}=t.pc()
  assert.equal(t.state().commands[0].sent,true)
  assert.throws(()=>t.act('withdraw',command.id),/transmise/)
  t.pc({ack:command.id,accepted:true})
  t.pc({ack:command.id,accepted:true})
  assert.equal(t.state().jobs.length,1)
  t.pc({sources:[]})
  assert.throws(()=>t.act('open','gh-101'),/indisponible/)
})

test('Les notes vides ou non interprétables ne bloquent pas les autres traductions',()=>{
  const t=lab()
  const profile={repo:'demo/atlas'}
  t.pc({sources:[profile]})
  t.release()
  t.release(50,102)
  const poll=translations=>t.pc({sources:[{...profile,translations}],summaryRevision:2}).sources[0].pending
  assert.equal(poll([])[0].id,'gh-102')
  assert.equal(poll([{id:'gh-102',notes:[],revision:2}])[0].id,'gh-101')
  assert.equal(poll([{id:'gh-101',notes:[['Installation','Préserver le dossier.']],revision:2}]).length,0)
  assert.ok(t.state().repos[0].releases[0].original)
  assert.equal(t.state().repos[0].releases[0].translated,undefined)
})

test('Le moniteur respecte le cache conditionnel et les limitations de GitHub',async()=>{
  const cache={}
  await scanSource('demo/atlas',async()=>Response.json([],{headers:{ETag:'"essai"'}}),cache)
  const data=await scanSource('demo/atlas',async(_,init)=>{
    assert.equal(init.headers['If-None-Match'],'"essai"')
    return new Response(null,{status:304})
  },cache)
  assert.equal(data,null)
  const now=Date.now()
  await assert.rejects(scanSource('demo/atlas',async()=>new Response(null,{status:429,headers:{'Retry-After':'3600'}}),cache))
  assert.ok(cache.wait>=now+3600000)
})

test('Le relais refuse une redirection GitHub sans interroger la nouvelle destination',async()=>{
  let calls=0
  await assert.rejects(scanSource('demo/atlas',async(url,init)=>{
    assert.equal(init.redirect,'manual')
    calls++
    return Response.redirect('https://example.invalid/',302)
  }),e=>e.status===302)
  assert.equal(calls,1)
})

test('Le secret facultatif reste réservé aux lectures GitHub et ne modifie pas le délai de reprise',async()=>{
  const credential=secret().replace(/[-]/g,'a')
  let calls=0
  const send=async(url,init)=>{
    assert.equal(new URL(url).origin,'https://api.github.com')
    assert.equal(init.redirect,'manual')
    assert.ok(init.headers.Authorization==='Bearer '+credential)
    calls++
    return Response.json([])
  }
  await scanSource('demo/atlas',send,{},credential)
  await assert.rejects(scanSource('https://example.invalid',send,{},credential))
  assert.equal(calls,1)
  const t=lab()
  t.db().throttled=Date.now()+3600000
  assert.throws(()=>t.act('check'),/Quota GitHub/)
  assert.equal(t.db().s.checked,0)
})

test('Expiration ou révocation de la session connectée • aucun ordre ni envoi tardif',()=>{
  for(const revoke of [true,false]){
    const t=lab()
    t.pc({sources:[{repo:'demo/atlas'}]})
    t.release()
    t.advance(28*86400000-30000)
    const key=createECDH('prime256v1')
    key.generateKeys()
    const vapid=webPush.generateVAPIDKeys()
    Object.assign(t.env,{VAPID_PUBLIC:vapid.publicKey,VAPID_PRIVATE:vapid.privateKey,VAPID_SUBJECT:'https://example.invalid'})
    t.act('subscribe','',{endpoint:'https://web.push.apple.com/'+secret(),keys:{
      auth:randomBytes(16).toString('base64url'),p256dh:key.getPublicKey().toString('base64url')}})
    t.act('download','gh-101')
    t.act('test','gh-101')
    const now=t.db().devices[0].until-30000
    collect(t.db(),now)
    assert.deepEqual(t.db().out.map(n=>n.type).sort(),['pending','test'])
    assert.equal(t.db().s.commands.length,1)
    if(revoke)t.act('revoke',t.state().devices[0].id)
    else t.advance(30000)
    collect(t.db(),now+30000)
    assert.equal(t.db().out.length,0)
    assert.equal(t.pc().command,null)
    assert.throws(()=>t.state(),e=>e.status===401)
  }
})

test('Un accusé réémis après une coupure ne répète ni le transfert ni sa confirmation',()=>{
  const t=lab()
  t.pc({sources:[{repo:'demo/atlas'}]})
  t.release()
  t.act('download','gh-101')
  const {command:c}=t.pc()
  const report={id:c.id,state:'done',seq:7,bytes:c.total,speed:0,verified:true,extracted:true,removed:true,count:1}
  const packet={ack:c.id,accepted:true,reports:[report]}
  t.pc(packet)
  t.advance(80000)
  t.pc(packet)
  assert.equal(t.state().jobs.length,1)
  assert.equal(t.state().jobs[0].state,'done')
  assert.equal(t.state().notices.filter(n=>n.type==='transfer').length,1)
  assert.throws(()=>t.act('download',c.release),e=>e.status===409)
})

test('Le ZIP et la déclaration sont renseignés ensemble après validation de l’extraction', async()=>{
  const t=lab()
  t.pc({sources:[{repo:'demo/atlas'}]})
  t.release()
  t.act('download','gh-101')
  const {command:c}=t.pc()
  const x={id:c.id,state:'extracting',seq:1,bytes:40,speed:0,verified:true}
  t.pc({ack:c.id,accepted:true,reports:[x]})
  assert.equal(t.state().repos[0].downloaded,undefined)
  const done={...x,state:'done',seq:2,count:1,extracted:true}
  t.pc({reports:[done]})
  const r=t.state().repos[0]
  assert.equal(r.local,'v101')
  assert.equal(r.localOrigin,'download')
  assert.equal(r.downloaded,'v101')
  const {repoList,sheet}=await import('../public/pages.js')
  const {hasUpdate}=await import('../public/ui.js')
  const view=repoList(t.state(),'all','')
  assert.match(view,/v101/)
  assert.doesNotMatch(view,/Non détectée/)
  assert.match(sheet(t.state(),'repoInfo',r.id,false)[1],/Téléchargée sur PC/)
  assert.equal(hasUpdate(r),false)
  t.release(64,102)
  assert.equal(hasUpdate(t.state().repos[0]),true)
  t.pc({sources:[{repo:'demo/atlas',local:'101'}]})
  const current=t.state().repos[0]
  assert.equal(current.local,'v101')
  assert.equal(current.downloaded,'v101')
  assert.match(sheet(t.state(),'repoInfo',r.id,false)[1],/Installée/)
  assert.equal(hasUpdate({...current,tag:'v101',releases:current.releases.slice(1)}),false)
})

test('Reprise de l’historique par date, sans notification ni perte à la purge des anciens transferts',()=>{
  const t=lab()
  t.pc({sources:[{repo:'demo/atlas'}]})
  t.release()
  t.release(40,102)
  const db=t.db(),s=db.s
  delete db.downloadHistoryV1
  const job={state:'done',at:10,verified:true,extracted:true,count:1,total:40,bytes:40,release:'gh-101'}
  s.jobs=[{...job,release:'gh-102',at:13,verified:false},{...job,release:'gh-102',at:12,extracted:false},
    {...job,at:11},{...job,release:'gh-102',at:9}]
  const n=s.notices.length
  assert.equal(t.state().repos[0].downloaded,'v101')
  t.db().s.jobs=[]
  assert.equal(t.state().repos[0].downloaded,'v101')
  assert.equal(t.state().notices.length,n)
})

test('La vue Windows est réservée au client, les favoris sont partagés et les sessions restent privées',()=>{
  const t=lab()
  t.pc({sources:[{repo:'demo/atlas'}]})
  t.release()
  assert.throws(()=>t.call('pc',{op:'desktop'}))
  assert.throws(()=>t.act('desktop-star','x',true))
  const snap=t.pc({op:'desktop'})
  const target=snap.repos[0].id
  // « original » est aussi un mode de lecture. Interdire la clé à toute profondeur.
  // Le sélecteur Windows transmet aussi l'identifiant GitHub public d'un fichier unique.
  assert.equal(snap.repos[0].releases[0].asset,1011)
  const privateFields=new Set(['subscription','cookie','digest','endpoint','devices','device','original',
    'dispatchedFile','requiresAck','downloadOwners'])
  JSON.stringify(snap,(key,value)=>{
    assert.ok(!privateFields.has(key),key)
    if(key==='asset')assert.equal(value,1011)
    return value
  })
  const change={op:'desktop-action',kind:'change',target,value:{field:'star',before:false,next:true}}
  assert.throws(()=>t.call('pc',change))
  t.pc(change)
  t.pc(change)
  assert.equal(t.state().repos[0].star,true)
  t.act('star',target,false)
  assert.equal(t.pc({op:'desktop'}).repos[0].star,false)
  assert.throws(()=>t.pc({...change,value:{field:'star',before:true,next:true}}))
})
