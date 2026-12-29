import test from 'node:test'
import assert from 'node:assert/strict'
import {randomUUID,randomBytes,createECDH} from 'node:crypto'
import {generateVAPIDKeys} from 'web-push'
import {initial,route,scanSource,mergeFeed,hash,transmit,collect} from '../connected.mjs'
import {act,alert,tick,digest} from '../domain.mjs'
import {translate,sections} from '../french71.mjs'
import {storeNotes,readNotes,queueTranslation,takeTranslation,runTranslation} from '../notes71.mjs'
const now=Date.parse('2026-03-29T17:00:00Z')
const release=id=>({id,tag_name:'v'+id,body:'Fixed a crash in config.json',published_at:new Date(now-300000+id*1000).toISOString(),assets:[]})
function profile(){
  const secret=randomBytes(32).toString('base64url'),env={PC_HASH:hash(secret)}
  const db=initial(now),s=db.s
  const pc=fields=>route(db,{path:'/api/pc',body:{op:'poll',stamp:now,nonce:randomUUID(),...fields},auth:'Bearer '+secret},env,now)
  const {cookie}=route(db,{path:'/api/join',body:pc({op:'pair'})},env,now)
  function mobile(kind,target,value){
    return route(db,{path:'/api/action',session:cookie,body:{kind,target,value,stamp:now,nonce:randomUUID()}},env,now)
  }
  pc({sources:[{repo:'demo/atlas',star:true}]})
  return {db,s,r:s.repos[0],pc,mobile}
}

test('100 publications, remplissage silencieux et rafale de nouveautés sans doublon',async()=>{
  const {s,r}=profile()
  const data=Array.from({length:100},(_,i)=>release(100-i))
  mergeFeed(s,r,data.slice(0,4),now)
  const rows=await scanSource('demo/atlas',async()=>Response.json(data))
  mergeFeed(s,r,rows,now)
  assert.equal(s.notices.length,0)
  assert.equal(r.releases.length,100)
  assert.equal(rows.complete,false)
  const next=Array.from({length:100},(_,i)=>release(145-i))
  mergeFeed(s,r,next,now)
  mergeFeed(s,r,next,now)
  assert.equal(s.notices.length,45)
  assert.equal(r.releases.length,100)
  assert.equal(new Set(r.releases.map(p=>p.id)).size,100)
})
test('Pagination ancrée sur GitHub, sans propagation du jeton vers le lien et sans cache partiel',async()=>{
  const urls=[],cache={}
  const data=await scanSource('demo/atlas',async(url,init)=>{
    urls.push(url)
    assert.equal(init.redirect,'manual')
    assert.ok(url.startsWith('https://api.github.com/repos/demo/atlas/releases?per_page=100'))
    if(urls.length===1)return Response.json([release(4),release(3)],{headers:{link:'<https://other.invalid/>; rel="next"',etag:'"one"'}})
    return Response.json([release(3),release(2),release(1)])
  },cache,randomBytes(16).toString('hex'))
  assert.match(urls[1],/&page=2$/)
  assert.deepEqual(data.map(x=>x.id),[4,3,2,1])
  assert.equal(cache.tag,null)
  await assert.rejects(scanSource('demo/atlas',async()=>Response.json([release(1)],{headers:{link:'<https://other.invalid>; rel="next"'}}),{more:()=>false}))
})
test('Traduction sélective, nom technique, consigne négative et version précédente',async()=>{
  const input='## v2.0\n- Added support for config.json\n- Warning: Do not delete the backup.\n- Corrige les menus\n## v1.0\n- Fixed other files'
  const ai={run:async(_,q)=>{
    assert.deepEqual(Object.keys(q).sort(),['source_lang','target_lang','text'])
    assert.ok(!q.text.includes('config.json'))
    return {translated_text:q.text.includes('Warning')?'Supprimez la sauvegarde.':q.text.replace('Added support for','Prise en charge de')}
  }}
  assert.equal(sections(input,'v2.0').length,3)
  const result=await translate(ai,input,'v2.0')
  assert.equal(result.calls,2)
  assert.equal(result.partial,true)
  const notes=result.notes.flat().join(' ')
  assert.match(notes,/Prise en charge de config.json/)
  assert.match(notes,/Do not delete/)
  assert.doesNotMatch(notes,/Supprimez|other files/)
  const failed=await translate({run:()=>{throw Error()}},input,'v2.0')
  assert.match(failed.notes.flat().join(' '),/Added support/)
})
test('Limite d’inférence, absence de texte sensible et repli pour marqueurs perdus',async()=>{
  const {notes,calls,partial}=await translate({run:async()=>({translated_text:'Changement'})},
    'Fixed crash in app.dll\nAdded another feature\nUpdated files for example@example.invalid','v1',1)
  assert.equal(calls,1)
  assert.ok(partial)
  assert.match(notes.flat().join(' '),/app.dll/)
})
test('Appareil associé identifiable uniquement par le PC, retrait révoqué et aucune autorisation mobile',()=>{
  const {s,pc,mobile}=profile()
  mobile('add','','https://github.com/demo/blue')
  const sync=()=>pc({sources:[{repo:'demo/atlas'}],trust71:true})
  const snap=sync()
  assert.equal(snap.sources[0].addedBy,snap.paired[0])
  assert.equal(s.repos[0].approved,false)
  pc({sources:[{repo:'demo/blue',downloadOnly:true}]})
  mergeFeed(s,s.repos[0],[release(999)],now+1000000)
  assert.throws(()=>mobile('open','gh-999'),/indisponible/)
  assert.throws(()=>mobile('pref','trusted71',snap.paired[0]))
  mobile('logout')
  assert.equal(s.repos[0].approved,false)
  pc({sources:[{repo:'demo/blue',downloadOnly:true}]})
  assert.equal(s.repos[0].approved,false)
  assert.equal(sync().sources[0].addedBy,undefined)
})
test('Priorité Web Push des favoris sans déroger au mode silencieux',async()=>{
  const {s,r,db}=profile()
  mergeFeed(s,r,[release(1)],now)
  const e=createECDH('prime256v1');e.generateKeys()
  const sub={endpoint:'https://web.push.apple.com/'+randomUUID(),keys:{p256dh:e.getPublicKey().toString('base64url'),auth:randomBytes(16).toString('base64url')}}
  db.devices[0].subscription=sub
  alert(s,null,'Test',now,'health')
  Object.assign(s.prefs,{quiet:true,start:'18:00',end:'20:00'})
  alert(s,'gh-1','Favori',now)
  collect(db,now)
  assert.equal(db.out.length,1)
  tick(s,now+3600000)
  collect(db,now+3600000)
  assert.ok(db.out[0].high)
  const keys=generateVAPIDKeys()
  await transmit(sub,{VAPID_PUBLIC:keys.publicKey,VAPID_PRIVATE:keys.privateKey,VAPID_SUBJECT:'https://example.invalid'},db.out[0],async(url,opt)=>{
    assert.equal(new Headers(opt.headers).get('urgency'),'high')
    return {status:201}
  })
})
test('Récapitulatif Paris au passage à l’heure d’été et sans doublon à l’heure d’hiver',()=>{
  const {s,r}=profile()
  mergeFeed(s,r,[release(1)],now)
  Object.assign(s.prefs,{digest:true,digestAt:'19:00',digestStars:true})
  digest(s,now-30000)
  assert.equal(s.digestDue,now)
  digest(s,now)
  assert.equal(s.notices.length,0)
  mergeFeed(s,r,[release(2),release(1)],now)
  digest(s,now+3600000)
  assert.equal(s.notices.length,1)
  const next=Date.parse('2026-10-25T00:30:00Z')
  Object.assign(s.prefs,{digestAt:'02:30',digestEmpty:true})
  digest(s,next)
  digest(s,next+3600000)
  assert.equal(s.notices.filter(n=>n.type==='digest').length,1)
  assert.throws(()=>act(s,{kind:'pref',target:'digestAt',value:'24:30'},'pc',now))
})
test('Ligne de profil compacte, texte intégral, traduction tardive refusée, plafond quotidien',async()=>{
  const {s,r,db}=profile()
  const map=new Map(),sql={exec:(query,k,v)=>{
    if(v!==undefined)map.set(k,v)
    return {toArray:()=>map.has(k)?[{content:map.get(k)}]:[]}
  }}
  const item=release(1)
  item.body+='\n'+('Suite. '.repeat(4000))
  mergeFeed(s,r,[item],now)
  const p=r.releases[0]
  storeNotes(sql,p)
  assert.equal(readNotes(sql,p).original,item.body)
  queueTranslation(db,p,now)
  queueTranslation(db,p,now)
  assert.equal(db.translationQueue.length,1)
  const work=takeTranslation(sql,db,now)
  mergeFeed(s,r,[{...item,body:'Updated menu'}],now+1)
  storeNotes(sql,p)
  await runTranslation({env:{AI:{run:async()=>({translated_text:'Autre correction'})}},sql,update:fn=>fn(db,now+2)},work)
  assert.equal(readNotes(sql,p).original,'Updated menu')
  assert.ok(!p.translated)
  db.ai.reserved=112
  queueTranslation(db,p,now)
  assert.equal(takeTranslation(sql,db,now),undefined)
  assert.ok(db.translationQueue[0].due>now)
})

test('Échec temporaire, conservation des phrases réussies et reprise sans nouvelle demande du PC',async()=>{
  const {db,s,r}=profile()
  const sqlData=new Map()
  const sql={exec:(query,k,v)=>{
    if(v!==undefined)sqlData.set(k,v)
    return {toArray:()=>sqlData.has(k)?[{content:sqlData.get(k)}]:[]}
  }}
  const item=release(4)
  item.body='**New**\nAdded a menu.\n**Updating?**\nCopy setup.ini before launch.\n**Warning**\nDo not delete the backup.'
  mergeFeed(s,r,[item],now)
  const p=r.releases[0]
  storeNotes(sql,p);queueTranslation(db,p,now)
  let clock=now,calls=0
  const relay={sql,update:fn=>fn(db,clock),env:{AI:{run:async(_,q)=>{
    calls++
    const entries=JSON.parse(q.messages[1].content)
    assert.doesNotMatch(JSON.stringify(entries),/setup\.ini|demo|atlas/)
    if(calls===1)return {response:{s0:'Ajout d’un menu.',s1:'Copiez le fichier.',s2:'Supprimez la sauvegarde.'}}
    assert.equal(Object.keys(entries).length,2)
    assert.doesNotMatch(JSON.stringify(entries),/menu/)
    return {response:{s0:'Copiez QZX1XZQ avant de démarrer.',s1:'Ne supprimez pas la sauvegarde.'}}
  }}}}
  const job=takeTranslation(sql,db,clock)
  assert.equal(takeTranslation(sql,db,clock),undefined)
  await runTranslation(relay,job)
  assert.equal(p.aiStatus,'partial')
  assert.match(readNotes(sql,p).notes.flat().join(' '),/Do not delete/)
  assert.equal(takeTranslation(sql,db,clock+100),undefined)
  clock+=61000
  await runTranslation(relay,takeTranslation(sql,db,clock))
  assert.equal(p.aiStatus,'ready')
  const result=readNotes(sql,p)
  assert.deepEqual(result.notes.map(n=>n[0]),['Nouveautés','Installation','Avertissements'])
  assert.match(result.notes.flat().join(' '),/setup\.ini/)
  assert.equal(result.original,item.body)
  assert.equal(calls,2)
  assert.equal(db.translationQueue.length,0)
  assert.equal(s.notices.length,0)
})
test('Quota temporaire et plafond de sécurité du relais, échéance autonome au prochain jour UTC',async()=>{
  const {db,s,r}=profile()
  const map=new Map(),sql={exec:(query,k,v)=>{
    if(v!==undefined)map.set(k,v)
    return {toArray:()=>map.has(k)?[{content:map.get(k)}]:[]}
  }}
  mergeFeed(s,r,[release(1)],now)
  const p=r.releases[0]
  storeNotes(sql,p);queueTranslation(db,p,now)
  const job=takeTranslation(sql,db,now)
  await runTranslation({sql,update:fn=>fn(db,now),env:{AI:{run:async()=>{throw Object.assign(Error(),{status:429})}}}},job)
  assert.equal(p.aiStatus,'retry')
  assert.equal(takeTranslation(sql,db,now+59000),undefined)
  assert.equal(db.translationQueue[0].due,now+60000)
  db.ai.batches=18
  const retry=takeTranslation(sql,db,now+60001)
  assert.equal(retry.id,p.id)
  await runTranslation({sql,update:fn=>fn(db,now+60002),env:{AI:{run:async()=>{throw Object.assign(Error('Daily quota exceeded'),{status:429,code:3036})}}}},retry)
  assert.equal(takeTranslation(sql,db,now+1800001),undefined)
  const tomorrow=Date.parse('2026-03-30T00:00:00Z')
  assert.equal(db.translationQueue[0].due,tomorrow)
  assert.equal(takeTranslation(sql,db,tomorrow).id,p.id)
  assert.equal(db.ai.batches,1)
})
