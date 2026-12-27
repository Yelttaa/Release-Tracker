import test from 'node:test'
import assert from 'node:assert/strict'
import {randomBytes,randomUUID} from 'node:crypto'
import {route,initial,hash,mergeFeed,collect,answer} from '../connected.mjs'
import {delivered} from '../parallel.mjs'
import {recordCheck} from '../token-watch.mjs'

const day=86400000
function fixture(){
  const start=Date.UTC(2031,0,1)
  let db=initial(start)
  const pc=randomBytes(32).toString('base64url')
  const env={PC_HASH:hash(pc)}
  const send=(path,body,session,now=start,agent=false)=>{
    const work=structuredClone(db)
    const result=route(work,{path:'/api/'+path,body:{stamp:now,nonce:randomUUID(),...body},
      session,auth:agent?'Bearer '+pc:null},env,now)
    db=work
    return result
  }
  const op=(op,fields={},now)=>send('pc',{op,...fields},null,now,true)
  const join=()=>send('join',op('pair')).cookie
  return {start,send,op,join,db:()=>db}
}
test('Rotation automatique des anciennes associations, conservation du Push et révocation',async()=>{
  const t=fixture(),old=t.join(),now=t.start+27*day
  const d=t.db().devices[0]
  delete d.rotated
  d.subscription={test:true}
  const renew=t.send('start',{},old,now)
  assert.ok(renew.cookie&&renew.cookie!==old)
  const result=answer(renew,{method:'POST'})
  assert.equal(await result.text(),'{}')
  assert.match(result.headers.get('set-cookie'),/Secure; HttpOnly; SameSite=Strict; Path=\/; Max-Age=2419200/)
  const state=t.send('state',{},renew.cookie,now+1)
  assert.equal(state.associationUntil,now+28*day)
  assert.equal(state.subscribed,true)
  assert.equal(state.devices[0].id,d.id)
  assert.throws(()=>t.send('state',{},old,now+2),e=>e.status===401)
  const later=now+3*day
  const next=t.send('start',{},renew.cookie,later)
  t.send('action',{kind:'revoke',target:d.id},renew.cookie,later)
  for(const key of [renew.cookie,next.cookie])assert.throws(()=>t.send('state',{},key,later),e=>e.status===401)
})
test('Réponse de rotation perdue et expiration malgré les lectures automatiques',()=>{
  const t=fixture(),old=t.join(),now=t.start+day
  const lost=t.send('start',{},old,now)
  assert.ok(lost.cookie)
  assert.deepEqual(t.send('start',{},old,now+1),{})
  const {cookie}=t.send('start',{},old,now+120001)
  assert.notEqual(cookie,lost.cookie)
  assert.throws(()=>t.send('state',{},lost.cookie,now+120002),e=>e.status===401)
  t.send('state',{},cookie,now+120002)
  t.send('state',{},cookie,now+27*day)
  assert.throws(()=>t.send('start',{},cookie,now+28*day+120001),e=>e.status===401)
})
const sources=Array.from({length:15},(_,i)=>({repo:'demo/app'+i,star:i!==14}))
const row=(id,at)=>({id,published_at:new Date(at).toISOString(),tag_name:'v'+id,assets:[]})
test('Import silencieux idempotent et révocable, suivi des 96 contrôles et livraisons',()=>{
  const t=fixture(),plan=randomUUID()
  t.op('poll',{sources:[{repo:sources[0].repo,star:false}]})
  const cookie=t.join()
  assert.throws(()=>t.send('action',{kind:'adopt'},cookie))
  assert.throws(()=>t.op('adopt',{plan,sources:[sources[0],sources[0]]}))
  const result=t.op('adopt',{plan,sources})
  assert.equal(result.end-result.start,2*day)
  assert.ok(!t.op('adopt',{plan,sources}).scan)
  const db=t.db()
  for(const [i,r] of db.s.repos.entries())mergeFeed(db.s,r,[row(i+1,t.start-1000)],t.start+1000,db)
  assert.equal(db.s.repos.filter(r=>r.star).length,14)
  assert.equal(db.s.notices.length,0)
  assert.equal(db.trial.events.length,0)
  const fresh=row(100,t.start+1000)
  for(let i=0;i<2;i++)mergeFeed(db.s,db.s.repos[0],[fresh],t.start+10000,db)
  assert.equal(db.s.notices.length,1)
  collect(db,t.start+10000)
  delivered(db,db.s.notices[0].id,'retry',t.start+10500)
  assert.equal(db.trial.events[0].acceptedAt,undefined)
  delivered(db,db.s.notices[0].id,'accepted',t.start+12000)
  db.s.repos[0].releases[0].notes=[['Corrections','Correction de la sauvegarde.']]
  db.s.repos[0].releases[0].translated=true
  for(let i=0;i<99;i++)recordCheck(db,t.start+i*1800000,'ok',false)
  const proof=t.op('evidence')
  assert.equal(proof.checks.length,96)
  assert.equal(proof.events.length,1)
  assert.equal(proof.events[0].accepted,1)
  assert.equal(proof.events[0].acceptedAt,t.start+12000)
  assert.equal(proof.sources[0].summaries,undefined)
  assert.equal(t.op('evidence',{summaries:true}).sources[0].summaries[0].text,'Corrections Correction de la sauvegarde.')
  assert.ok(!JSON.stringify(t.send('state',{},cookie)).includes(plan))
  assert.throws(()=>t.op('restore',{plan:randomUUID()}))
  t.op('restore',{plan})
  const previous=t.op('evidence')
  assert.equal(previous.sources.filter(r=>r.active).length,1)
  assert.equal(previous.sources[0].star,false)
  assert.ok(previous.closed)
})
