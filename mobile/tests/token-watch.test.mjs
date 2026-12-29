import test from 'node:test'
import assert from 'node:assert/strict'
import {randomBytes} from 'node:crypto'
import {initial,route,scanSource,collect,hash} from '../connected.mjs'
import {updateAccess,expiryDate,recordCheck} from '../token-watch.mjs'
import {randomUUID} from 'node:crypto'

const key=()=>randomBytes(32).toString('hex')
const at=Date.UTC(2030,10,5,12)
const day=86400000
test('Échéance GitHub réelle, métadonnées de repli, changements d’heure et réponse 304',async()=>{
  assert.equal(expiryDate('2030-11-05 12:00:00 UTC'),at)
  assert.equal(expiryDate('2030-11-05T12:00:00Z'),at)
  for(const v of ['2030-02-31','indéfinie','',null])assert.equal(expiryDate(v),0)
  const cache={tag:'"public"'}
  await scanSource('demo/atlas',async()=>new Response(null,{status:304,
    headers:{'github-authentication-token-expiration':'2030-11-05 12:00:00 UTC'}}),cache,key())
  assert.equal(cache.expires,at)
  const db=initial(at-50*day)
  const env={V7_PUBLIC_GITHUB_READ:key(),V7_GITHUB_EXPIRES_AT:'2030-11-04'}
  updateAccess(db,env,at-50*day)
  assert.ok(!db.s.expiryConfirmed)
  updateAccess(db,env,at-50*day,at)
  updateAccess(db,env,at-49*day)
  assert.equal(db.s.expires,at)
  assert.ok(db.s.expiryConfirmed)
  assert.ok(!JSON.stringify(db).includes(env.V7_PUBLIC_GITHUB_READ))
  assert.ok(!JSON.stringify(db.s).includes(db.access.rotation))
})

test('Un seul rappel par seuil avec PC éteint, rotation sans notification obsolète',()=>{
  let db=initial(at-31*day)
  const env={V7_PUBLIC_GITHUB_READ:key()}
  db.devices.push({id:'i',until:at+day,subscription:{}})
  updateAccess(db,env,at-30*day-1,at)
  assert.equal(db.s.notices.length,0)
  for(const n of [30,7,1,0]){
    const now=at-n*day
    updateAccess(db,env,now,at)
    collect(db,now)
    db=JSON.parse(JSON.stringify(db))
    updateAccess(db,env,now+1)
    collect(db,now+1)
    assert.equal(db.out.length,1)
    assert.equal(db.out[0].type,'expiry-'+n)
    assert.equal(db.s.notices.filter(x=>x.type==='expiry-'+n).length,1)
  }
  updateAccess(db,{V7_PUBLIC_GITHUB_READ:key()},at+2,at+365*day)
  collect(db,at+2)
  assert.equal(db.out.length,0)
  assert.equal(db.s.notices.length,0)
})
test('Reprise tardive au seuil utile et chronologie de deux créneaux hors du PC',()=>{
  const db=initial(at)
  updateAccess(db,{V7_PUBLIC_GITHUB_READ:key()},at-6*day,at)
  assert.deepEqual(db.s.notices.map(n=>n.type),['expiry-7'])
  for(const t of [at,at,at+1800000])recordCheck(db,t,'ok',false)
  assert.equal(db.checks.length,2)
  assert.equal(db.checks[0].at-db.checks[1].at,1800000)
  assert.equal(db.checks.some(c=>c.online),false)
})
test('Le test distant ne publie que pour la source autorisée et ne modifie ni version ni file',()=>{
  const db=initial(at)
  const pc=key().slice(0,43)
  const env={PC_HASH:hash(pc)}
  const send=(release,credential=pc)=>route(db,{path:'/api/pc',auth:'Bearer '+credential,
    body:{op:'test-push',release,stamp:at,nonce:randomUUID()}},env,at)
  db.devices.push({id:'i',until:at+day,subscription:{}})
  db.s.repos=[{id:'a',active:true,approved:true,releases:[{id:'gh-9',file:'archive.zip',read:true}]}]
  assert.throws(()=>send('gh-9','invalid'))
  assert.throws(()=>send('gh-8'))
  assert.equal(send('gh-9').deferred,false)
  assert.throws(()=>send('gh-9'))
  assert.equal(db.s.notices.length,1)
  assert.equal(db.s.commands.length,0)
  assert.equal(db.s.repos[0].releases[0].read,true)
})
