import test from 'node:test'
import assert from 'node:assert/strict'
import {initial} from '../connected.mjs'
import {queuePending,reserveScan,inspectBatch,commitBatch,inspectAddition} from '../scan735.mjs'

const interval=1800000
const env={},now=Date.now()-4000
const date=new Date(now-86400000).toISOString()
function profile(count){
  const db=initial(now)
  for(let i=1;i<=count;i++)db.s.repos.push({id:'s'+i,owner:'demo'+i,slug:'exemple',
    name:'Dépôt '+i,active:true,approved:true,releases:[],fetchStatus:'pending'})
  return db
}
function release(i,owner=true){
  return {id:i,tag_name:'v'+i,published_at:date,assets:[],...(owner?{author:{id:i,login:'demo'+i}}:{})}
}
const ok=body=>Response.json(body,{headers:{etag:'"a"'}})
async function scan(db,begin,send){
  let time=begin,first=true
  do{
    const batch=reserveScan(db,time,env,first?begin:0,!first)
    assert.ok(batch)
    const result=await inspectBatch(batch,env,send)
    db=JSON.parse(JSON.stringify(db))
    commitBatch(db,time+1,result,null,env)
    if(db.scan735)time=db.scan735.due
    first=false
  }while(db.scan735)
  return db
}

for(const count of [20,21,30,50,100])test('Contrôle durable de '+count+' dépôts, ETag et second passage',async()=>{
  let gets=0
  const send=async(url,{headers})=>{
    gets++
    const i=Number(/demo(\d+)/.exec(url)[1])
    if(headers['If-None-Match']==='"a"')return new Response(null,{status:304})
    return ok([release(i)])
  }
  let db=await scan(profile(count),now,send)
  assert.equal(gets,count)
  assert.equal(db.scanUsage.active,count)
  assert.equal(db.scanUsage.batches,Math.ceil(count/20))
  assert.equal(db.scanUsage.peak,20)
  assert.equal(db.s.notices.length,0)
  assert.ok(db.s.repos.every((r,i)=>r.fetchStatus==='ok'&&r.avatar===i+1&&r.tag==='v'+(i+1)))
  assert.equal(reserveScan(db,now,env,now,false),undefined)
  db=await scan(db,now+interval,send)
  assert.equal(gets,count*2)
  assert.equal(db.scanUsage.unchanged,count)
  assert.equal(db.checks.length,2)
  assert.equal(db.s.notices.length,0)
})
test('100 dépôts à tags, sans publications ou préversions, propriétaires et ETag indépendants',async()=>{
  const send=async(url,{headers})=>{
    const i=Number(/demo(\d+)/.exec(url)[1])
    if(url.includes('/users/'))return ok({id:900+i,login:'demo'+i})
    if(headers['If-None-Match'])return new Response(null,{status:304})
    if(url.includes('/tags?'))return ok(i%3===0?[]:[{name:'v0.1'}])
    return ok(i%3===2?[{...release(i,false),prerelease:true}]:[])
  }
  let db=await scan(profile(100),now,send)
  assert.ok(db.scanUsage.peak<=44)
  assert.equal(db.scanUsage.avatars,100)
  assert.equal(db.scanUsage.requests,167)
  db=await scan(db,now+interval,send)
  assert.equal(db.scanUsage.avatars,0)
  assert.equal(db.scanUsage.unchanged,100)
  assert.equal(db.scanUsage.requests,167)
  for(const [index,r] of db.s.repos.entries()){
    const i=index+1
    assert.equal(r.avatar,900+i)
    assert.equal(r.fetchStatus,['empty','tags','ok'][i%3])
    assert.equal(r.tag,i%3===2?'v'+i:null)
    if(r.tag)assert.equal(r.releases[0].beta,true)
    else assert.equal(r.releases.length,0)
  }
})
test('Réservation expirée, arrêt au quota, reprise de la source interrompue sans répéter les précédentes',async()=>{
  const db=profile(3)
  queuePending(db,now)
  const first=reserveScan(db,now+1000,env,0,true)
  const batch=reserveScan(db,now+121100,env,0,true)
  assert.notEqual(batch.lease,first.lease)
  commitBatch(db,now+121200,{lease:first.lease},null,env)
  const calls=[]
  let limited=true
  const send=async url=>{
    const i=Number(/demo(\d+)/.exec(url)[1])
    calls.push(i)
    if(i===2&&limited)return new Response(null,{status:429,headers:{'retry-after':'3600'}})
    return ok([release(i)])
  }
  commitBatch(db,now+121300,await inspectBatch(batch,env,send),null,env)
  assert.deepEqual(calls,[1,2])
  assert.equal(db.s.repos[0].fetchStatus,'ok')
  assert.equal(db.s.repos[1].fetchStatus,'quota')
  assert.equal(db.s.repos[2].fetchStatus,'quota')
  assert.equal(db.s.repos[1].failures,undefined)
  assert.equal(reserveScan(db,now+interval,env,now+interval,false),undefined)
  assert.equal(db.checks[0].result,'quota')
  limited=false
  const resume=db.scan735.due
  assert.ok(resume>=now+3600000)
  commitBatch(db,resume+1,await inspectBatch(reserveScan(db,resume,env,0,true),env,send),null,env)
  assert.deepEqual(calls,[1,2,2,3])
  assert.ok(db.s.repos.every(r=>r.fetchStatus==='ok'))
  assert.ok(!db.scan735)
})
test('Réponses GitHub dégradées, aucune donnée privée dans les erreurs, aucun tag présenté comme release',async()=>{
  const repo={owner:'demo1',slug:'exemple'}
  for(const [status,expected] of [[404,'introuvable'],[403,'inaccessible'],[401,'non autorisé'],
    [301,'déplacé'],[429,'Quota'],[500,'temporairement']]){
    const res=await inspectAddition(repo,env,async()=>Response.json({message:'détail confidentiel'},{status}))
    assert.ok(res.error.message.includes(expected))
    assert.ok(!res.error.message.includes('confidentiel'))
  }
  const limited=await inspectAddition(repo,env,async()=>Response.json({message:'secondary rate limit'},{status:403}))
  assert.equal(limited.status,'quota')
  const db=await scan(profile(1),now,async()=>ok([{...release(1),tag_name:'../x'}]))
  assert.equal(db.s.repos[0].fetchStatus,'error')
  assert.equal(db.s.repos[0].releases.length,0)
  assert.equal(db.checks[0].result,'error')
})
test('Un échec temporaire ne fait perdre ni la version ni son ETag et 304 rétablit le suivi',async()=>{
  let db=await scan(profile(1),now,async()=>ok([release(1)]))
  db=await scan(db,now+interval,async()=>{throw new Error('détail réseau')})
  assert.equal(db.s.repos[0].fetchStatus,'error')
  assert.equal(db.s.repos[0].tag,'v1')
  db=await scan(db,now+interval*2,async(_,init)=>{
    assert.equal(init.headers['If-None-Match'],'"a"')
    return new Response(null,{status:304})
  })
  assert.equal(db.s.repos[0].fetchStatus,'ok')
  assert.equal(db.s.notices.length,0)
})
test('Un accès GitHub refusé ne provoque pas cent échecs successifs',async()=>{
  let calls=0
  const db=await scan(profile(100),now,async()=>{calls++;return new Response(null,{status:401})})
  assert.equal(calls,1)
  assert.equal(db.checks[0].result,'error')
  assert.equal(db.s.monitor,'Accès GitHub non autorisé.')
  assert.ok(db.s.repos.every(r=>r.fetchStatus==='error'))
  assert.equal(db.s.notices.length,0)
})
test('Une réactivation rattrape une version passée, même après une panne, puis alerte sur les prochaines',async()=>{
  let db=await scan(profile(1),now,async()=>ok([release(1)]))
  db.s.repos[0].fetchStatus='pending'
  queuePending(db,now+1)
  db=await scan(db,now+interval,async()=>new Response(null,{status:500}))
  const rows=[{...release(2),published_at:new Date(now).toISOString()},release(1)]
  db=await scan(db,now+interval*2,async()=>ok(rows))
  assert.equal(db.s.repos[0].tag,'v2')
  assert.equal(db.s.notices.length,0)
  rows.unshift({...release(3),published_at:new Date(now+1000).toISOString()})
  db=await scan(db,now+interval*3,async()=>ok(rows))
  assert.equal(db.s.repos[0].tag,'v3')
  assert.equal(db.s.notices.length,1)
})
test('Les pages supplémentaires, les tags et les avatars sont comptés dans le même plafond',async()=>{
  const db=await scan(profile(100),now,async url=>{
    const parsed=new URL(url)
    if(parsed.origin!=='https://api.github.com')throw Error('Destination inattendue')
    if(parsed.pathname.startsWith('/users/'))return ok({login:parsed.pathname.slice(7),id:10})
    if(parsed.pathname.endsWith('/tags'))return ok([])
    const page=Number(parsed.searchParams.get('page')||1)
    return Response.json([{...release(page),draft:true}],{
      headers:page<4?{Link:'<https://externe.invalid/suivant>; rel="next"'}:{}})
  })
  assert.ok(db.s.repos.every(r=>r.fetchStatus==='empty'&&r.avatar===10))
  assert.equal(db.scanUsage.requests,500)
  assert.equal(db.scanUsage.avatars,100)
  assert.equal(db.scanUsage.peak,42)
})
