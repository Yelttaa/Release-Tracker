import {readFileSync,readdirSync} from 'node:fs'
import test from 'node:test'
import assert from 'node:assert/strict'
import {Miniflare} from 'miniflare'
import {randomBytes,randomUUID,createECDH} from 'node:crypto'
import {generateVAPIDKeys} from 'web-push'
import {chromium} from 'playwright'
import {hash} from '../connected.mjs'

test('Distribution • le site public et le Worker excluent les outils, tests et exemples',()=>{
  const config=JSON.parse(readFileSync('wrangler.jsonc','utf8'))
  assert.equal(config.main,'worker.mjs')
  assert.equal(config.assets.directory,'./public')
  const assets=readdirSync(config.assets.directory,{withFileTypes:true})
  assert.ok(assets.every(entry=>entry.isFile()))
  assert.deepEqual(assets.map(entry=>entry.name).sort(),[
    '_headers','192.png','512.png','app.js','app.webmanifest','apple.png','art.js','assets.js',
    'build.js','index.html','downloads73.js','downloads-view.js','logo.svg','outbox.js','pages.js','style.css','sw.js','translation-view.js','ui.js','versions.js'
  ].sort())

  // Inspecter les sources effectivement assemblées par Wrangler, dépendances transitives comprises.
  const map=JSON.parse(readFileSync('.local/build/worker.js.map','utf8'))
  const sources=map.sources.map(path=>path.replaceAll('\\','/'))
    .filter(path=>!path.split('/').includes('node_modules'))
    .map(path=>path.replace(/^([.][.]\/)+/,''))
  assert.deepEqual(sources.sort(),[
    'connected.mjs','desktop.mjs','domain.mjs','french71.mjs','history71.mjs','downloads73.mjs','public/downloads73.js','notes71.mjs',
    'notifications71.mjs','parallel.mjs','public/assets.js','public/versions.js','scan735.mjs','summary72.mjs','token-watch.mjs','worker.mjs'
  ].sort())
  const sample=JSON.parse(readFileSync('demos/sample.json','utf8'))
  assert.ok(!readFileSync('.local/build/worker.js','utf8').includes(sample.id))
})

async function isolatedWorker(t,network,bindings={},fixture=''){
  const origin='https://tracker.example.invalid'
  const token=randomBytes(32).toString('base64url')
  const keys=generateVAPIDKeys()
  const mf=new Miniflare({workers:[{config:{
    name:'relay',compatibilityDate:'2026-03-01',compatibilityFlags:['nodejs_compat'],
    manifest:{mainModule:'worker.js',modules:{'worker.js':{type:'esm',contents:network+readFileSync('.local/build/worker.js','utf8')+fixture}}},
    exports:{PrivateRelay:{type:'durable-object',storage:'sqlite'}},
    env:{...bindings,RELAY:{type:'durable-object',worker:'relay',exportName:'PrivateRelay'},
      VAPID_PUBLIC:{type:'text',value:keys.publicKey},VAPID_PRIVATE:{type:'text',value:keys.privateKey},
      VAPID_SUBJECT:{type:'text',value:origin},PUBLIC_ORIGIN:{type:'text',value:origin},PC_HASH:{type:'text',value:hash(token)}}
  }}]})
  t.after(()=>mf.dispose())
  const call=(path,data,cookie='',headers={})=>mf.dispatchFetch(origin+'/api/'+path,{
    method:data?'POST':'GET',headers:{'content-type':'application/json','x-rt-client':'mobile',origin,cookie,...headers},
    body:data?JSON.stringify(data):undefined})
  const sign=(fields)=>({...fields,stamp:Date.now(),nonce:randomUUID()})
  const pc=fields=>call('pc',sign(fields),'',{authorization:'Bearer '+token})
  return {mf,origin,call,sign,pc}
}

test('Ajout authentifié PC et iPhone, contrôle GitHub immédiat, aucune persistance sur erreur et avatar 304',async t=>{
  const network=`
    const fetch=async (url,options)=>{
      const h=new Headers(options.headers)
      if(options.redirect!=='manual')throw Error('Redirection')
      if(url.startsWith('https://avatars.githubusercontent.com/u/33?')){
        if(h.has('authorization'))throw Error('Identifiant hors API')
        if(h.get('if-none-match')==='"img"')return new Response(null,{status:304})
        return new Response(new Uint8Array([0x89,0x50]),{headers:{'content-type':'image/png; fixture=yes',etag:'"img"'}})
      }
      if(url==='https://api.github.com/users/demo')return Response.json({login:'demo',id:33})
      if(url.includes('/essai/tags?'))return Response.json([{name:'v0.9'}])
      if(url.includes('/essai/releases?'))return Response.json([])
      if(url.includes('/nuage/releases?'))return Response.json([{id:88,tag_name:'v2',body:'Note',
        prerelease:true,published_at:new Date(Date.now()-100000).toISOString(),assets:[]}])
      if(url.includes('/limite/'))return new Response(null,{status:429,headers:{'retry-after':'60'}})
      return new Response(null,{status:404})
    }
  `
  const {pc,call,sign}=await isolatedWorker(t,network)
  const {pin}=await (await pc({op:'pair'})).json()
  const cookie=(await call('join',{pin})).headers.get('set-cookie').split(';')[0]
  const mobile=name=>call('action',sign({kind:'add',value:'https://github.com/demo/'+name}),cookie)
  const desktop=name=>pc({op:'desktop-action',kind:'add',value:'https://github.com/demo/'+name})
  const state=async()=>await (await call('state',null,cookie)).json()
  assert.equal((await call('action',sign({kind:'add',value:'https://github.com/demo/limite'}))).status,401)
  const missing=await mobile('absent')
  assert.equal(missing.status,404)
  assert.match((await missing.json()).error,/introuvable ou privé/)
  assert.equal((await state()).repos.length,0)
  assert.equal((await desktop('essai')).status,200)
  assert.equal((await state()).repos[0].fetchStatus,'tags')
  assert.equal((await mobile('nuage')).status,200)
  const result=await state()
  assert.equal(result.repos.length,2)
  assert.equal(result.repos[0].tag,'v2')
  assert.equal(result.repos[0].releases[0].beta,true)
  assert.equal(result.notices.length,0)
  assert.equal(result.repos[0].avatar,33)
  assert.equal((await call('avatar/33')).status,401)
  assert.equal((await call('avatar/34',null,cookie)).status,404)
  const image=await call('avatar/33',null,cookie)
  assert.equal(image.status,200)
  assert.equal(image.headers.get('content-type'),'image/png')
  assert.equal(image.headers.get('etag'),'"img"')
  assert.equal((await call('avatar/33',null,cookie,{'if-none-match':'"img"'})).status,304)
  assert.equal((await mobile('essai')).status,409)
  assert.equal((await desktop('limite')).status,429)
  assert.equal((await mobile('autre')).status,429)
  assert.equal((await state()).repos.length,2)
})

test('Relais SQLite • cent sources GitHub, reprise par alarmes et 100 ETag au créneau suivant',async t=>{
  const network=`
    const fetch=async (url,options)=>{
      const m=/sample(\\d+)\\/releases/.exec(url)
      if(!m)return new Response(null,{status:404})
      if(new Headers(options.headers).get('if-none-match')==='"v1"')return new Response(null,{status:304})
      const n=Number(m[1])
      return Response.json([{id:n,tag_name:'v'+n,published_at:new Date(Date.now()-86400000).toISOString(),
        author:{id:123,login:'demo'},body:'Informations',assets:[]}],{headers:{etag:'"v1"'}})
    }
  `
  const {mf,pc,call}=await isolatedWorker(t,network)
  const sources=Array.from({length:100},(_,i)=>({repo:'demo/sample'+(i+1)}))
  assert.equal((await pc({op:'poll',sources})).status,200)
  const worker=await mf.getWorker('relay')
  const start=Math.floor(Date.now()/1800000)*1800000
  for(let i=0;i<2;i++){
    const at=start+i*1800000
    const run=await worker.scheduled({scheduledTime:new Date(at),cron:'*/30 * * * *'})
    assert.equal(run.outcome,'ok')
    let status
    for(let n=0;n<100;n++){
      status=await (await pc({op:'status'})).json()
      if(status.checks?.[0]?.at===at)break
      await new Promise(resolve=>setTimeout(resolve,100))
    }
    assert.equal(status.checks[0].at,at)
    assert.equal(status.checks[0].result,'ok')
    assert.equal(status.scanUsage.requests,100)
    assert.equal(status.scanUsage.peak,20)
    assert.equal(status.scanUsage.batches,5)
    assert.equal(status.scanUsage.unchanged,i*100)
  }
  const {pin}=await (await pc({op:'pair'})).json()
  const cookie=(await call('join',{pin})).headers.get('set-cookie').split(';')[0]
  const state=await (await call('state',null,cookie)).json()
  assert.equal(state.repos.length,100)
  assert.ok(state.repos.every(r=>r.fetchStatus==='ok'&&r.releases.length===1&&r.avatar===123))
  assert.equal(state.notices.length,0)
})

test('Worker SQLite local • retrait des ordres et synchronisation de la déclaration après téléchargement',async t=>{
  const {call,sign,pc}=await isolatedWorker(t,'const fetch=async()=>new Response(null,{status:404});')
  const pin=await (await pc({op:'pair'})).json()
  const cookie=(await call('join',pin)).headers.get('set-cookie').split(';')[0]
  const repo={repo:'demo/atelier',bootstrap:[{id:7,tag_name:'v2',body:'Essai de plugin LMB',published_at:new Date().toISOString(),
    assets:[{name:'module.asi',id:10,size:10}]}]}
  await pc({op:'poll',sources:[repo],downloads73:true})
  const state=async()=>await (await call('state',null,cookie)).json()
  const target=(await state()).repos[0].id
  const mobile=(kind,value,dest=target)=>call('action',sign({kind,target:dest,value}),cookie)
  for(const op of ['advice73','observe73','install-state','install-request','install-pref','desktop-files']){
    assert.ok((await pc({op,target,value:'install'})).status>=400)
    assert.ok((await mobile(op,'install')).status>=400)
  }
  assert.equal((await mobile('download-pref',{field:'cleanupHours',before:null,next:48})).status,200)
  assert.equal((await mobile('download',10,'gh-7')).status,200)
  const poll=async fields=>await (await pc({op:'poll',downloads73:true,...fields})).json()
  const discovery=await poll({sources:[repo],trust71:true,discovery73:true,reports:[]})
  assert.equal(discovery.command,null)
  assert.equal(discovery.paired.length,1)
  assert.equal((await state()).commands.length,1)
  const {command:c}=await poll()
  assert.equal(c.file,'module.asi')
  assert.equal(c.downloads73.cleanupHours,48)
  const completedAt=Date.now()
  const report={id:c.id,state:'done',bytes:c.total,speed:0,verified:true,extracted:false,removed:false,count:0,seq:1,
    completedAt,cleanupStatus:'scheduled',cleanupManaged:true,cleanupAt:completedAt+48*3600000}
  for(let i=0;i<2;++i)assert.equal((await poll({ack:c.id,accepted:true})).ackDownload73,c.id)
  assert.equal((await state()).jobs.length,1)
  assert.equal((await state()).repos[0].local,null)
  await poll({reports:[report]})
  await poll({reports:[report]})
  const s=await state()
  assert.equal(s.notices.filter(n=>n.type==='zip').length,1)
  assert.equal(s.repos[0].local,'v2')
  assert.equal(s.repos[0].downloaded,'v2')
  assert.equal(s.jobs[0].cleanupAt,report.cleanupAt)
  assert.equal((await call('action',sign({kind:'retention',target:c.id,value:'clean'}))).status,401)
  const beforeRequest=Date.now()
  assert.equal((await call('action',{...sign({kind:'retention',target:c.id,value:'clean'}),
    at:beforeRequest+60000},cookie)).status,400)
  assert.equal((await call('action',{...sign({kind:'retention',target:c.id,value:'clean'}),
    stamp:beforeRequest-60000},cookie)).status,200)
  assert.equal((await poll()).retention72,undefined)
  const [clean]=(await poll({cleanup736:true})).retention72
  assert.ok(Number.isSafeInteger(clean.at)&&clean.at>=beforeRequest&&clean.at<=Date.now())
  assert.deepEqual(clean,{id:clean.id,target:c.id,value:'clean',release:'gh-7',completion:completedAt,at:clean.at})
  const ack={cleanup736:true,retentionAck:[clean.id],reports:[{...report,seq:2,cleanupAt:0,
    cleanupStatus:'recycled',cleanupManaged:false,recycled:true}]}
  for(let i=0;i<2;++i)assert.equal((await poll(ack)).retention72,undefined)
  const after=await state()
  assert.equal(after.jobs[0].cleanupStatus,'recycled')
  assert.equal(after.repos[0].local,'v2')
  assert.equal(after.repos[0].downloaded,'v2')
  assert.deepEqual(after.notices,s.notices)
  assert.equal((await mobile('retention','clean',c.id)).status,409)
  assert.equal((await mobile('change',{field:'repoType',before:'mod',next:'extension'})).status,200)
  assert.equal((await mobile('change',{field:'local',before:'v2',next:'v1'})).status,200)
  const desktop=await (await pc({op:'desktop'})).json()
  assert.equal(desktop.repos[0].repoType,'extension')
  assert.equal(desktop.repos[0].repoTypeManual,true)
  assert.equal(desktop.repos[0].local,'v1')
  assert.equal(desktop.repos[0].downloaded,'v2')
})

test('Worker SQLite • migration sans résurrection puis annulation durable depuis Windows',async t=>{
  // Injecter dans le stockage local deux anciennes demandes identiques,
  // dont une seule était encore en cours de validité lors de la mise à jour.
  const fixture=String.raw`
    const base=PrivateRelay.prototype.update
    PrivateRelay.prototype.update=function(fn){
      if(!this.seededPending){
        this.seededPending=true
        base.call(this,db=>{})
        const row=JSON.parse(this.sql.exec('SELECT body FROM profile WHERE id=1').toArray()[0].body)
        const s=row.s
        s.repos.push({id:'r',owner:'demo',slug:'atlas',name:'Atlas',active:true,approved:true,repoType:'mod',
          releases:[{id:'gh-9',at:1000,tag:'v9',read:true,original:'',notes:[],asset:33,file:'test.zip',size:1}]})
        const old={device:'pc',kind:'download',target:'gh-9',file:'test.zip',asset:33}
        s.commands.push({...old,id:crypto.randomUUID(),expires:Date.now()-1},
          {...old,id:crypto.randomUUID(),expires:Date.now()+3600000})
        this.sql.exec('UPDATE profile SET body=? WHERE id=1',JSON.stringify(row))
      }
      const result=base.call(this,fn)
      const {s}=JSON.parse(this.sql.exec('SELECT body FROM profile WHERE id=1').toArray()[0].body)
      if(s.commands.some(c=>'expires' in c||!c.requestedAt||c.tag!=='v9')||s.commands.length>1)
        throw Error('Conversion SQLite incorrecte')
      return result
    }
  `
  const {pc,call}=await isolatedWorker(t,'const fetch=async()=>new Response(null,{status:404});',{},fixture)
  const pin=await (await pc({op:'pair'})).json()
  const cookie=(await call('join',pin)).headers.get('set-cookie').split(';')[0]
  const state=async()=>await (await call('state',null,cookie)).json()
  const commands=(await state()).commands
  assert.equal(commands.length,1)
  assert.ok(Math.abs(Date.now()-commands[0].requestedAt-5*3600000)<60000)
  assert.deepEqual((await (await pc({op:'desktop'})).json()).commands,commands)
  const result=await pc({op:'desktop-action',kind:'withdrawAll',target:'downloads',value:[commands[0].id]})
  assert.equal(result.status,200)
  assert.deepEqual((await state()).commands,[])
  assert.equal((await (await pc({op:'poll',downloads73:true})).json()).command,null)
})

test('Migration SQLite • 18 dépôts fictifs, aucune reprise des ordres et conservation du profil',async t=>{
  const fixture=String.raw`
    const update73=PrivateRelay.prototype.update
    PrivateRelay.prototype.update=function(fn){
      if(!this.seeded73){
        this.seeded73=true
        update73.call(this,db=>{})
        const row=JSON.parse(this.sql.exec('SELECT body FROM profile WHERE id=1').toArray()[0].body)
        const s=row.s
        delete s.transfersVersion
        row.advisor73={calls:1}
        s.prefs.install72={cleanupHours:48,deleteZip:false,autoInstall:true}
        s.prefs.installAfter=true
        s.installRequests=[]
        s.pending73={}
        for(let i=0;i<18;i++){
          const id='r'+i,tag='v'+i
          s.repos.push({id,owner:'demo',slug:id,name:id,active:true,approved:true,star:true,tag,
            repoType:i===0?'extension':'mod',install72:{autoDownload:i%2===0,openFolder:false,autoInstall:true},
            downloaded:tag,local:i===0?null:'v1',localOrigin:'manual',category:'Exemple',
            installState:{state:'verified',tag},verifiedTag:tag,
            releases:[{id:'gh-'+(i+1),at:1000,tag,read:true,original:'',notes:[]}]})
          s.installRequests.push({kind:'install',target:id,tag})
          s.pending73[id]={added:true}
        }
        s.commands.push({id:'stale',target:'r1',kind:'install',device:'pc',expires:Date.now()+10000})
        s.notices=[{id:'retired',type:'installation',at:10}]
        row.out=[{type:'installation',notice:'retired',due:0,expires:Date.now()+10000}]
        this.sql.exec('UPDATE profile SET body=? WHERE id=1',JSON.stringify(row))
      }
      const value=update73.call(this,fn)
      const saved=JSON.parse(this.sql.exec('SELECT body FROM profile WHERE id=1').toArray()[0].body)
      if(saved.advisor73||saved.s.installRequests||saved.s.pending73||saved.s.prefs.install72||
         saved.s.commands.length||saved.out.length||saved.s.repos.some(r=>r.install72||r.installState))
        throw Error('Ancien état actif après migration')
      return value
    }`
  const {call,pc}=await isolatedWorker(t,'const fetch=async()=>{throw Error("Sortie interdite")};',{},fixture)
  const pin=await (await pc({op:'pair'})).json()
  const cookie=(await call('join',pin)).headers.get('set-cookie').split(';')[0]
  for(const view of [await (await pc({op:'desktop'})).json(),await (await call('state',null,cookie)).json()]){
    assert.equal(view.repos.length,18)
    assert.equal(view.notices.length,0)
    assert.deepEqual(view.prefs.downloads73,{cleanupHours:48,deleteZip:false})
    for(const [i,r] of view.repos.entries()){
      assert.equal(r.star,true)
      assert.equal(r.category,'Exemple')
      assert.equal(r.downloaded,'v'+i)
      assert.equal(r.local,i===0?null:'v1')
      assert.deepEqual(r.downloads73,{autoDownload:i%2===0,openFolder:false})
    }
    assert.ok(view.repos[0].browserExtension72)
  }
  const reply=await (await pc({op:'poll',downloads73:true})).json()
  assert.equal(reply.command,null)
  assert.equal(reply.installRequests,undefined)
})

test('Migration V7 déjà initialisée • copie privée unique et écriture atomique',async t=>{
  // Dans le Worker local seulement, reproduire la ligne SQLite de V7 Mobile
  // et interrompre la première écriture du nouveau format.
  const fixture=String.raw`
    const originalUpdate=PrivateRelay.prototype.update
    PrivateRelay.prototype.update=function(fn){
      const read=id=>this.sql.exec('SELECT body FROM profile WHERE id=?',id).toArray()[0]?.body
      if(!this.seeded){
        this.seeded=true
        originalUpdate.call(this,db=>{db.s.activity=[]})
        const old=JSON.parse(read(1))
        delete old.history71
        old.downloadHistoryV1=true
        old.s.activity=[{at:12345,text:'Test de reprise',icon:'box'}]
        old.s.prefs.color='menthe'
        const raw=JSON.stringify(old)
        this.sql.exec('UPDATE profile SET body=? WHERE id=1',raw)
        this.sql.exec('DELETE FROM history71')
        const {repos,jobs,activity,prefs,notices,last,next}=old.s
        this.expected=JSON.stringify({repos,jobs,activity,prefs,notices,last,next})
        this.sql.exec("CREATE TRIGGER stop71 BEFORE INSERT ON profile WHEN NEW.id=1 BEGIN SELECT RAISE(ABORT,'arrêt simulé'); END")
        let failed=false
        try{originalUpdate.call(this,db=>{db.s.prefs.color='bleu'})}catch{failed=true}
        this.sql.exec('DROP TRIGGER stop71')
        if(!failed||read(1)!==raw||read(2)||this.sql.exec('SELECT k FROM history71').toArray().length)
          throw new Error('Conversion interrompue non atomique')
        originalUpdate.call(this,db=>{db.s.prefs.color='bleu'})
      }
      const result=originalUpdate.call(this,fn)
      if(read(2)!==this.expected||!JSON.parse(read(1)).history71)
        throw new Error('Copie absente ou remplacée')
      return result
    }
  `
  const {pc}=await isolatedWorker(t,'',{},fixture)
  assert.equal((await pc({op:'status'})).status,200)
  const history=await pc({op:'desktop-history'})
  assert.equal(history.status,200)
  assert.equal((await history.json()).events.filter(e=>e.at===12345).length,1)
})

test('Worker SQLite local • fermeture par défaut et appairage concurrent à usage unique',async t=>{
  // Le module de test intercepte toutes les sorties. Aucun accès au réseau réel.
  const network=`
    const fetch=async (url,options)=>{
      // Faire valider les options par workerd avant de simuler la réponse du service distant.
      const outgoing=new Request(url,options)
      if(outgoing.redirect!=='manual')throw new Error('Redirection interdite')
      const address=new URL(outgoing.url)
      if(address.host==='api.github.com'&&address.pathname==='/repos/sample/project/releases'){
        return Response.json([{id:701,tag_name:'v1.0',body:'Test',published_at:new Date().toISOString(),assets:[]}])
      }
      if(address.host==='web.push.apple.com'){
        const h=new Headers(options.headers)
        const bytes=new Uint8Array(options.body)
        if(options.method.toUpperCase()==='POST'&&h.get('content-encoding')==='aes128gcm'&&
           h.has('authorization')&&bytes.length>100&&bytes.length<=4096&&!new TextDecoder().decode(bytes).includes('gh-701')){
          return new Response(null,{status:201})
        }
      }
      return new Response(null,{status:404})
    }
  `
  const {mf,origin,call,sign,pc}=await isolatedWorker(t,network)
  assert.equal((await call('start',{})).status,401)
  assert.equal((await call('pc',sign({op:'pair'}))).status,403)
  const {pin}=await (await pc({op:'pair'})).json()
  assert.ok(pin)
  const attempts=await Promise.all([call('join',{pin}),call('join',{pin})])
  assert.deepEqual(attempts.map(r=>r.status).sort(),[200,403])
  const session=attempts.find(r=>r.ok).headers.get('set-cookie')
  assert.ok(['Secure','HttpOnly','SameSite=Strict','__Host-rt7='].every(v=>session.includes(v)))
  const cookie=session.split(';')[0]
  await pc({op:'poll',sources:[{repo:'sample/project',star:true}]})
  const resp=await call('state',null,cookie)
  const s=await resp.json()
  assert.equal(s.repos[0].star,true)
  assert.equal(s.live,true)
  assert.equal((await call('state',null,cookie,{'if-none-match':resp.headers.get('etag')})).status,304)
  await pc({op:'poll'})
  assert.equal((await call('state',null,cookie,{'if-none-match':resp.headers.get('etag')})).status,304)
  const until=async predicate=>{
    for(let i=0;i<55;i++){
      const state=await (await call('state',null,cookie)).json()
      if(predicate(state))return state
      await new Promise(resolve=>setTimeout(resolve,100))
    }
    assert.fail('Le relais n’a pas confirmé le résultat attendu')
  }
  assert.equal((await call('action',sign({kind:'check'}),cookie)).status,200)
  const monitored=await until(s=>s.monitor==='Active')
  assert.equal(monitored.repos[0].releases[0].id,'gh-701')
  assert.equal(monitored.notices.length,0)
  assert.equal((await call('action',sign({kind:'check'}),cookie)).status,429)
  const device=createECDH('prime256v1')
  device.generateKeys()
  const subscription={endpoint:'https://web.push.apple.com/'+randomBytes(20).toString('base64url'),
    keys:{auth:randomBytes(16).toString('base64url'),p256dh:device.getPublicKey().toString('base64url')}}
  assert.equal((await call('action',sign({kind:'subscribe',value:subscription}),cookie)).status,200)
  const hint=hash(subscription.endpoint+'\n'+subscription.keys.auth)
  // Les réponses ne confirment ni l’existence du téléphone ni celle de sa session.
  for(const key of [hash(subscription.endpoint),hint,hint]){
    const response=await call('reconnect',{hint:key})
    assert.equal(response.status,200)
    assert.equal(await response.text(),'{}')
    assert.equal(response.headers.has('set-cookie'),false)
  }
  assert.equal((await call('reconnect/finish',{proof:randomBytes(32).toString('base64url')})).status,401)
  assert.equal((await call('state')).status,401)
  assert.equal((await call('action',sign({kind:'test',target:'gh-701'}),cookie)).status,200)
  const delivered=await until(s=>s.delivery)
  assert.equal(delivered.delivery.status,'accepted')
  assert.equal((await (await pc({op:'status'})).json()).push,0)
  for(const kind of ['pc','pair','publish','exec']){
    assert.equal((await call('action',sign({kind}),cookie)).status,403)
  }
  const action=sign({kind:'star',target:s.repos[0].id,value:false})
  assert.equal((await call('action',action,cookie,{origin:'https://other.invalid'})).status,403)
  assert.equal((await call('action',action,cookie)).status,200)
  assert.equal((await call('action',action,cookie)).status,409)
  const reply=await (await pc({op:'poll',sources:[{repo:'sample/project',star:true}]})).json()
  assert.equal(reply.sources[0].star,false)
  await call('action',sign({kind:'logout'}),cookie)
  assert.equal((await call('state',null,cookie)).status,401)
  const fresh=await (await pc({op:'pair'})).json()
  const browser=await chromium.launch({channel:'chrome'})
  try{
    const page=await browser.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true,serviceWorkers:'block'})
    page.setDefaultTimeout(5000)
    const errors=[]
    let disconnected=false
    page.on('pageerror',()=>errors.push('JavaScript'))
    await page.route('**/*',async r=>{
      const req=r.request()
      const url=new URL(req.url())
      if(url.origin!==origin)return r.abort()
      if(url.pathname.startsWith('/api/')){
        if(disconnected)return r.abort('internetdisconnected')
        const response=await mf.dispatchFetch(url.href,{method:req.method(),headers:await req.allHeaders(),body:req.postData()||undefined})
        const status=response.status
        return r.fulfill({status,headers:Object.fromEntries(response.headers),body:status===304?undefined:Buffer.from(await response.arrayBuffer())})
      }
      const file=url.pathname==='/'?'/index.html':url.pathname
      if(!/^\/[a-z0-9.-]+$/.test(file))return r.abort()
      return r.fulfill({path:'public'+file})
    })
    await page.goto(origin+'/#pair='+fresh.pin)
    await page.locator('nav [aria-current]').waitFor()
    assert.ok(!page.url().includes('pair='))
    await page.locator('nav [data-id=repo]').tap()
    await page.locator('.source').waitFor()
    await page.locator('[data-action=star]').tap()
    await page.locator('button.gold').waitFor()
    const result=await (await pc({op:'poll',sources:[]})).json()
    assert.equal(result.sources[0].star,true)
    disconnected=true
    await page.goto('about:blank')
    await page.goto(origin+'/#p/gh-701')
    assert.equal(new URL(page.url()).hash,'#p/gh-701')
    // Seul le relais est interrompu. Le navigateur indique encore être en ligne.
    await page.getByText('Connexion au relais interrompue.',{exact:false}).waitFor()
    disconnected=false
    await page.evaluate(()=>window.dispatchEvent(new Event('online')))
    await page.locator('dialog[open] .sheet-head').waitFor()
    assert.match(await page.locator('dialog .transition').innerText(),/v1\.0/)
    await page.locator('dialog [data-action=close]').tap()
    await page.locator('nav [data-id=settings]').tap()
    assert.equal(await page.locator('[data-action=publish],[data-action=pc]').count(),0)
    await page.locator('[data-action=subscribe]').waitFor()
    await page.locator('[data-id=cache]').tap()
    await page.locator('[data-id=cache][aria-checked=true]').waitFor()
    await page.reload()
    await page.locator('[data-action=logout]').tap()
    await page.locator('[data-action=confirm]').tap()
    await page.locator('form[data-form=join]').waitFor()
    assert.equal(await page.evaluate(()=>localStorage.getItem('rt-demo')),null)
    assert.deepEqual(errors,[])
  }finally{await browser.close()}
})

test('Déclencheur autonome • première lecture, nouveauté, livraison unique et réponse inchangée sans agent Windows',async t=>{
  const access=randomBytes(32).toString('hex')
  const expiry=Date.now()+365*86400000
  const network=`
    const fetch=async (url,options)=>{
      const req=new Request(url,options)
      const h=req.headers
      if(req.redirect!=='manual')throw new Error('Redirection refusée')
      if(url==='https://api.github.com/repos/sample/project/releases?per_page=100'){
        if(h.get('authorization')!=='Bearer ${access}')return new Response(null,{status:401})
        const prev=h.get('if-none-match')
        const headers={'github-authentication-token-expiration':'${new Date(expiry).toISOString()}'}
        if(prev==='"v2"')return new Response(null,{status:304,headers})
        if(prev&&prev!=='"v1"')return new Response(null,{status:400})
        const entry=id=>({id,tag_name:'v'+id,body:'Exemple',assets:[],
          published_at:new Date(Date.now()-(3-id)*60000).toISOString()})
        headers.etag=prev?'"v2"':'"v1"'
        return Response.json(prev?[entry(2),entry(1)]:[entry(1)],{headers})
      }
      if(h.get('authorization')==='Bearer ${access}')throw new Error('Identifiant hors de GitHub')
      if(url.startsWith('https://web.push.apple.com/')&&req.method==='POST'&&h.get('content-encoding')==='aes128gcm')
        return new Response(null,{status:201})
      return new Response(null,{status:404})
    }
  `
  const {mf,pc,call,sign}=await isolatedWorker(t,network,{V7_PUBLIC_GITHUB_READ:{type:'text',value:access}})
  const {pin}=await (await pc({op:'pair'})).json()
  const cookie=(await call('join',{pin})).headers.get('set-cookie').split(';')[0]
  const mobile=(kind,value)=>call('action',sign({kind,value}),cookie)
  assert.equal((await mobile('add','https://github.com/sample/project')).status,200)
  const device=createECDH('prime256v1')
  device.generateKeys()
  assert.equal((await mobile('subscribe',{endpoint:'https://web.push.apple.com/'+randomUUID(),
    keys:{auth:randomBytes(16).toString('base64url'),p256dh:device.getPublicKey().toString('base64url')}})).status,200)
  const worker=await mf.getWorker('relay')
  const start=Math.floor(Date.now()/1800000)*1800000
  const cron=async i=>{
    const run=await worker.scheduled({scheduledTime:new Date(start+i*1800000),cron:'*/30 * * * *'})
    assert.equal(run.outcome,'ok')
    return (await call('state',null,cookie)).json()
  }
  const first=await cron(0)
  assert.equal(first.repos[0].releases.length,1)
  assert.equal(first.notices.length,0)
  assert.equal(first.expiryConfirmed,true)
  assert.equal(first.expires,Math.floor(expiry/1000)*1000)
  assert.equal((await cron(0)).repos[0].releases.length,1)
  const second=await cron(1)
  assert.deepEqual(second.repos[0].releases.map(p=>p.tag),['v2','v1'])
  assert.equal(second.notices.length,1)
  assert.equal(second.notices[0].release,'gh-2')
  const third=await cron(2)
  assert.equal(third.notices.length,1)
  assert.ok(!JSON.stringify(third).includes(access))
  let status
  for(let i=0;i<50;i++){
    status=await (await pc({op:'status'})).json()
    if(status.pushStatus[0]?.status==='accepted')break
    await new Promise(resolve=>setTimeout(resolve,100))
  }
  assert.equal(status.pushStatus[0]?.status,'accepted')
  assert.equal(status.pushStatus[0]?.type,'release')
  assert.equal(status.push,0)
  assert.equal(status.seen,0)
  assert.deepEqual(status.checks,[2,1,0].map(i=>({at:start+i*1800000,result:'ok',online:false})))
})

test('Historique SQLite privé paginé sur deux appareils, ordre stable et double import',async t=>{
  const {call,pc,sign}=await isolatedWorker(t,'')
  const {pin}=await (await pc({op:'pair'})).json()
  const cookie=(await call('join',{pin})).headers.get('set-cookie').split(';')[0]
  assert.equal((await call('history',{})).status,401)
  const sources=[{repo:'demo/atlas',star:true}]
  await pc({op:'poll',sources})
  const snap=await (await pc({op:'desktop'})).json()
  const id=snap.repos[0].id
  assert.equal((await pc({op:'desktop-seed',revision:snap.revision,items:[{id}],
    legacy:{rules:[{id}],prefs:{},transfers:[]}})).status,200)
  const at=Date.now()-100
  const upload=events=>pc({op:'desktop-import-history',events})
  const events=Array.from({length:100},(_,ordinal)=>({ordinal,at,source:id,tag:'v2',kind:'release'}))
  for(let i=0;i<2;i++)assert.equal((await upload(events)).status,200)
  await upload([{...events[0],at:at-1,kind:'down'}])
  assert.equal((await upload([{...events[0],tag:'private/path'}])).status,400)
  const first=await (await call('history',{},cookie)).json()
  assert.equal(first.events.length,100)
  assert.deepEqual(first,await (await pc({op:'desktop-history'})).json())
  const last=await (await call('history',{cursor:first.next},cookie)).json()
  assert.equal(last.events.length,1)
  assert.equal(last.next,null)
  assert.equal((await call('history',{cursor:[1,'bad']},cookie)).status,400)
  assert.equal((await call('action',sign({kind:'desktop-import-history'}),cookie)).status,403)
})

test('Migration 7.1.5 avec ETag, réindexation unique et conservation des notes et favoris',async t=>{
  const network=`
    const fetch=async (url,options)=>{
      if(!url.startsWith('https://api.github.com/'))return new Response(null,{status:404})
      if(new Headers(options.headers).has('If-None-Match'))return new Response(null,{status:304})
      const assets=['lua','luau','pak','txt'].map((ext,i)=>({name:'exemple.'+ext,id:800+i,size:512}))
      return Response.json([{id:731,tag_name:'v2',published_at:'2025-03-01T10:00:00Z',
        body:'New browser extension.',author:{id:123,login:'demo'},assets}],{headers:{etag:'"v2"'}})
    }
  `
  // Restaurer la forme de la ligne 7.1.5, dont le corps est déjà hors profil
  // et dont l’empreinte porte sur l’ensemble des fichiers de la publication.
  const fixture=`
    const originalUpdate=PrivateRelay.prototype.update
    PrivateRelay.prototype.update=function(fn){
      return originalUpdate.call(this,(db,now)=>{
        const r=db.s.repos[0],p=r?.releases[0]
        if(!this.seeded&&p?.detail&&db.assets712&&db.etags[r.id]){
          this.seeded=true
          delete db.assets72
          delete r.repoType
          delete r.browserExtension72
          delete p.archives
          Object.assign(p,{asset:null,file:null,size:0,translated:true,aiStatus:'ready',summaryRevision:5})
          const k='fr5:'+p.detail+':v2'
          this.sql.exec('INSERT INTO notes71(k,content) VALUES(?,?)',k,JSON.stringify([['Nouveautés','Nouvelle extension.']]))
          this.sql.exec('INSERT INTO notes71(k,content) VALUES(?,?)','done:'+k,JSON.stringify({status:'ready'}))
        }
        return fn(db,now)
      })
    }
  `
  const {mf,pc,call}=await isolatedWorker(t,network,{},fixture)
  await pc({op:'poll',sources:[{repo:'demo/atelier',star:true}]})
  const {pin}=await (await pc({op:'pair'})).json()
  const cookie=(await call('join',{pin})).headers.get('set-cookie').split(';')[0]
  const worker=await mf.getWorker('relay')
  const time=Math.floor(Date.now()/1800000)*1800000
  for(let i=0;i<3;i++){
    const run=await worker.scheduled({scheduledTime:new Date(time+i*1800000),cron:'*/30 * * * *'})
    assert.equal(run.outcome,'ok')
    const status=await (await pc({op:'status'})).json()
    assert.equal(status.scanUsage.unchanged,i===2?1:0)
    assert.equal(status.push,0)
    for(const s of [await (await call('state',null,cookie)).json(),await (await pc({op:'desktop'})).json()]){
      const r=s.repos[0],p=r.releases[0]
      assert.equal(r.star,true)
      assert.equal(p.aiKind,'full')
      assert.equal(p.read,true)
      assert.equal(s.notices.length,0)
      assert.equal(s.commands.length,0)
      if(!i){assert.equal(p.file,null);continue}
      assert.equal(r.repoType,'extension')
      assert.equal(r.browserExtension72,true)
      assert.equal(p.archives.length,4)
    }
    const target='gh-731'
    const note=await (await call('notes',{target},cookie)).json()
    assert.deepEqual(note,await (await pc({op:'desktop-notes',target})).json())
    assert.equal(note.original,'New browser extension.')
    assert.equal(note.fullNotes[0][1],'Nouvelle extension.')
  }
})

for(const count of [20,100])test(count+' dépôts à cent publications et plusieurs ZIP, textes hors profil et second contrôle 304',async t=>{
  const network=`
    const fetch=async (url,options)=>{
      const m=/sample(\\d+)\\/releases/.exec(url)
      if(!m)return new Response(null,{status:404})
      if(new Headers(options.headers).has('If-None-Match'))return new Response(null,{status:304})
      const start=Number(m[1])*100
      const rows=Array.from({length:100},(_,i)=>({
        id:start+i,tag_name:'v'+(start+i),published_at:new Date(Date.now()-(i+1)*60000).toISOString(),
        author:{id:123,login:'demo'},body:'Version '+(start+i)+'\\n'+'Éléments publics. '.repeat(${count===20?350:60}),
        assets:Array.from({length:8},(_,j)=>({name:'exemple-public-'+j+'-v1234567890.zip',id:10*(start+i)+j,size:2048}))
      }))
      return Response.json(rows,{headers:{etag:'"v1"'}})
    }
  `
  const {mf,pc,call}=await isolatedWorker(t,network)
  const sources=Array.from({length:count},(_,i)=>({repo:'demo/sample'+(i+1)}))
  await pc({op:'poll',sources})
  const {pin}=await (await pc({op:'pair'})).json()
  const cookie=(await call('join',{pin})).headers.get('set-cookie').split(';')[0]
  const worker=await mf.getWorker('relay')
  for(let i=0;i<2;i++){
    const at=Math.floor(Date.now()/1800000)*1800000+i*1800000
    const run=await worker.scheduled({scheduledTime:new Date(at),cron:'*/30 * * * *'})
    assert.equal(run.outcome,'ok')
    let status
    for(let n=0;n<40;n++){
      status=await (await pc({op:'status'})).json()
      if(status.checks?.[0]?.at===at)break
      await new Promise(resolve=>setTimeout(resolve,300))
    }
    assert.equal(status.checks[0].at,at)
    assert.equal(status.checks[0].result,'ok')
    assert.equal(status.scanUsage.requests,count)
    assert.equal(status.scanUsage.unchanged,i*count)
    const s=await (await call('state',null,cookie)).json()
    assert.equal(s.notices.length,0)
    assert.equal(s.repos.length,count)
    if(i===1){
      const windows=await (await pc({op:'desktop'})).json()
      assert.equal(windows.counts.tracked,count)
      assert.equal(windows.repos.at(-1).releases.at(-1).archives.length,8)
      assert.deepEqual(await (await pc({op:'desktop',revision:windows.revision})).json(),{unchanged:true})
    }
    assert.ok(s.repos.every(r=>r.releases.length===100))
    const p=s.repos[0].releases[0]
    assert.equal(p.archives.length,8)
    assert.equal(p.original,'')
    const note=await (await call('notes',{target:p.id},cookie)).json()
    assert.ok(note.original.length>(count===20?5000:1000))
    assert.deepEqual(note,await (await pc({op:'desktop-notes',target:p.id})).json())
    assert.equal((await call('notes',{target:p.id})).status,401)
  }
})

if(process.env.RT71_FULL_CLOCK==='1')test('Essai différé de deux minutes sans pulsation du PC, puis remise unique au réveil',{timeout:165000},async t=>{
  const network=`
    const fetch=async (url,options)=>{
      const req=new Request(url,options)
      if(!url.startsWith('https://web.push.apple.com/')||req.method!=='POST'||
        req.headers.get('content-encoding')!=='aes128gcm')throw Error('Envoi non prévu')
      return new Response(null,{status:201})
    }
  `
  const ai=`
    const old=PrivateRelay.prototype.update
    PrivateRelay.prototype.update=function(fn){
      this.env.AI={run:async(_,q)=>({response:{s0:'Correction du plantage à l’ouverture du menu des profils.'}})}
      return old.call(this,fn)
    }
  `
  const {call,pc,sign}=await isolatedWorker(t,network,{LAB71:{type:'text',value:'isolated'}},ai)
  const {pin}=await (await pc({op:'pair'})).json()
  const cookie=(await call('join',{pin})).headers.get('set-cookie').split(';')[0]
  const mobile=(kind,target,value)=>call('action',sign({kind,target,value}),cookie)
  const src={repo:'demo/azur',bootstrap:[{id:803,tag_name:'v1.2.0',body:'Prise en charge des profils de démonstration.',
    published_at:new Date().toISOString(),assets:[{name:'exemple.zip',id:503,size:291}]}]}
  await pc({op:'poll',sources:[src]})
  const device=createECDH('prime256v1')
  device.generateKeys()
  const sub={endpoint:'https://web.push.apple.com/'+randomUUID(),
    keys:{auth:randomBytes(16).toString('base64url'),p256dh:device.getPublicKey().toString('base64url')}}
  assert.equal((await mobile('subscribe','',sub)).status,200)
  const start=Date.now()
  assert.equal((await mobile('lab-delay')).status,200)
  assert.equal((await mobile('lab-delay')).status,409)
  await new Promise(resolve=>setTimeout(resolve,121000))
  let status
  for(let i=0;i<30;i++){
    status=await (await pc({op:'status'})).json()
    if(status.pushStatus[0]?.status==='accepted'&&status.ai?.calls===1&&!status.translations)break
    await new Promise(resolve=>setTimeout(resolve,500))
  }
  assert.equal(status.labResult.offline,true)
  assert.equal(status.labResult.translationScheduled,true)
  assert.equal(status.ai.calls,1)
  assert.equal(status.translations,0)
  const target='gh-803'
  const doc=await (await call('notes',{target},cookie)).json()
  assert.match(doc.original,/Fixed a crash when opening the profile menu/)
  assert.match(doc.notes.flat().join(' '),/ouverture du menu des profils/)
  assert.equal(doc.aiStatus,'ready')
  assert.deepEqual(doc,await (await pc({op:'desktop-notes',target})).json())
  assert.ok(status.labResult.at>=start+119500)
  assert.equal(status.pushStatus[0].status,'accepted')
  assert.equal(status.push,0)
  assert.equal((await mobile('download','gh-803')).status,200)
  assert.equal((await mobile('download','gh-803')).status,409)
  const c=(await (await pc({op:'poll'})).json()).command
  assert.equal(c.kind,'download')
  assert.equal(c.release,'gh-803')
  assert.equal((await (await pc({op:'poll',ack:c.id,accepted:true})).json()).command,null)
  assert.equal((await (await pc({op:'status'})).json()).transfers,1)
})

test('Anciennes publications sur le relais, partage PC et mobile sans pulsation Windows',async t=>{
  const network=`
    const fetch=async url=>{
      if(!url.startsWith('https://api.github.com/'))return new Response(null,{status:404})
      const rows=Array.from({length:5},(_,i)=>({id:40-i,tag_name:'v'+(40-i),body:'Fixed a crash in config.ini.',
        published_at:new Date(Date.now()-(i+3)*86400000).toISOString(),assets:[]}))
      return Response.json(rows)
    }
  `
  const ai=`
    const old=PrivateRelay.prototype.update
    PrivateRelay.prototype.update=function(fn,...options){
      this.env.AI={run:async(_,q)=>({response:{s0:'Correction du plantage dans QZX1XZQ.'}})}
      return old.call(this,fn,...options)
    }
  `
  const {mf,pc,call,sign}=await isolatedWorker(t,network,{},ai)
  const {pin}=await (await pc({op:'pair'})).json()
  const cookie=(await call('join',{pin})).headers.get('set-cookie').split(';')[0]
  assert.equal((await call('action',sign({kind:'add',value:'https://github.com/demo/atlas'}),cookie)).status,200)
  const worker=await mf.getWorker('relay')
  const run=await worker.scheduled({scheduledTime:new Date(),cron:'*/30 * * * *'})
  assert.equal(run.outcome,'ok')
  let status=await (await pc({op:'status'})).json()
  assert.equal(status.translations,0)
  assert.equal(status.ai?.calls||0,0)
  // Une ouverture de chaque côté, aucune traduction des trois autres archives.
  const first=await (await call('notes',{target:'gh-36'},cookie)).json()
  assert.equal(first.original,'Fixed a crash in config.ini.')
  assert.equal(first.aiState,'queued')
  const other=await (await pc({op:'desktop-notes',target:'gh-40'})).json()
  assert.equal(other.original,first.original)
  for(let n=0;n<40;n++){
    status=await (await pc({op:'status'})).json()
    if(status.ai?.translated&&status.translations===0)break
    await new Promise(resolve=>setTimeout(resolve,250))
  }
  assert.equal(status.seen,0)
  assert.equal(status.translations,0)
  assert.equal(status.ai?.calls,1)
  assert.equal(status.push,0)
  for(const id of [36,40]){
    const target='gh-'+id
    const a=await (await call('notes',{target},cookie)).json()
    assert.equal(a.aiStatus,'ready')
    assert.match(a.notes[0][1],/Correction.*config.ini/)
    assert.equal(a.original,'Fixed a crash in config.ini.')
    assert.deepEqual(a,await (await pc({op:'desktop-notes',target})).json())
  }
  assert.equal((await call('action',sign({kind:'lab-series'}),cookie)).status,403)
  assert.equal((await pc({op:'lab-reference'})).status,403)
})

test('Laboratoire • la détection différée passe par l’alarme sans agent Windows et choisit le résumé automatique',async t=>{
  const fixture=`
    const old=PrivateRelay.prototype.update
    PrivateRelay.prototype.update=function(fn){
      this.env.AI={run:async(_,q)=>({response:Object.fromEntries(
        Object.keys(JSON.parse(q.messages[1].content)).map(k=>[k,'Ajout de commandes pour le clavier.']))})}
      return old.call(this,(db,now)=>{
        const result=fn(db,now)
        if(db.labPublish){db.s.seen=now-80000;db.labPublish.due=now+100}
        return result
      })
    }
  `
  const {call,pc}=await isolatedWorker(t,'',{LAB71:{type:'text',value:'isolated'}},fixture)
  const {pin}=await (await pc({op:'pair'})).json()
  const cookie=(await call('join',{pin})).headers.get('set-cookie').split(';')[0]
  await pc({op:'poll',sources:[{repo:'demo/azur'}]})
  const ref={op:'lab-reference',tag:'v1',at:new Date(Date.now()-1000).toISOString(),
    body:'Added keyboard shortcuts in the toolbar.\n'.repeat(90),whenOffline:true}
  const response=await pc(ref)
  assert.equal(response.status,200)
  assert.ok((await response.json()).due>Date.now())
  let state,p
  for(let n=0;n<40;n++){
    state=await (await call('state',null,cookie)).json()
    p=state.repos[0].releases.find(p=>p.id==='gh-710001')
    if(p?.aiState==='ready')break
    await new Promise(r=>setTimeout(r,200))
  }
  assert.equal(p?.aiState,'ready')
  assert.equal(p.aiKind,'summary')
  assert.ok(p.labOffline&&state.labClock>=p.detected)
  assert.equal(state.pc,false)
  assert.equal(state.notices.length,0)
  assert.equal(state.commands.length,0)
})

test('Laboratoire uniquement • les quatre essais ciblent le demandeur sans aucune commande',async t=>{
  const fixture=`
    const old=PrivateRelay.prototype.update
    PrivateRelay.prototype.update=function(fn){
      this.env.AI={run:async()=>({response:{s0:'Nouvelle option de menu.'}})}
      return old.call(this,(db,now)=>{
        const result=fn(db,now)
        if(db.labSeries)db.labSeries.due=now+100
        return result
      })
    }
  `
  const network="const fetch=async url=>new Response(null,{status:url.startsWith('https://web.push.apple.com/')?201:403});\n"
  const {call,pc,sign}=await isolatedWorker(t,network,{LAB71:{type:'text',value:'isolated'}},fixture)
  const {pin}=await (await pc({op:'pair'})).json()
  const cookie=(await call('join',{pin})).headers.get('set-cookie').split(';')[0]
  const mobile=(kind,target,value)=>call('action',sign({kind,target,value}),cookie)
  await pc({op:'poll',sources:[{repo:'demo/azur'}]})
  const device=createECDH('prime256v1')
  device.generateKeys()
  const sub={endpoint:'https://web.push.apple.com/'+randomUUID(),
    keys:{auth:randomBytes(16).toString('base64url'),p256dh:device.getPublicKey().toString('base64url')}}
  assert.equal((await mobile('subscribe','',sub)).status,200)
  assert.equal((await pc({op:'lab-reference',tag:'v2',at:new Date(Date.now()-10000).toISOString(),body:'New menu option.'})).status,200)
  const state=async()=>await (await call('state',null,cookie)).json()
  for(let n=0;n<40;n++){
    if((await state()).repos[0].releases.some(p=>p.aiStatus==='ready'))break
    await new Promise(resolve=>setTimeout(resolve,200))
  }
  assert.equal((await mobile('lab-series')).status,200)
  assert.equal((await mobile('lab-series')).status,409)
  for(let n=0;n<40;n++){
    if((await state()).notices.length===4)break
    await new Promise(resolve=>setTimeout(resolve,200))
  }
  const s=await state()
  assert.deepEqual(s.notices.map(n=>n.type),['failure','transfer','release','release'])
  assert.ok(s.notices.every(n=>n.trial))
  assert.equal(s.commands.length,0)
  assert.equal(s.jobs.length,0)
  assert.equal((await mobile('download','gh-710001')).status,409)
})
