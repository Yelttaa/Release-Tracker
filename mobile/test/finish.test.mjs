import test from 'node:test'
import assert from 'node:assert/strict'
import {randomUUID,randomBytes} from 'node:crypto'
import {initial,hash,route} from '../connected.mjs'
import {recordCheck} from '../token-watch.mjs'
import {observe} from '../parallel.mjs'

test('Clôturer sans retour arrière, sans toucher aux transferts ou au suivi',()=>{
  let now=Date.now()
  const plan=randomUUID(),key=randomBytes(32).toString('base64url'),env={PC_HASH:hash(key)},db=initial(now)
  const run=(op,args={},auth=true)=>route(db,{path:'/api/pc',auth:auth?'Bearer '+key:null,
    body:{op,plan,nonce:randomUUID(),stamp:now,...args}},env,now)
  run('adopt',{sources:[{repo:'demo/atlas',star:true}]})
  recordCheck(db,now,'ok',true)
  const device=randomUUID()
  db.devices.push({id:device,until:now+3600000})
  db.s.commands.push({id:randomUUID(),device,kind:'download',expires:now+60000})
  const before=JSON.stringify(db.s)
  assert.throws(()=>run('finish',{},false))
  assert.throws(()=>run('finish',{plan:randomUUID()}))
  now+=2000
  const ack=run('finish')
  assert.equal(ack.finished,now)
  assert.equal(JSON.stringify(db.s),before)
  assert.deepEqual(run('finish'),ack)
  assert.throws(()=>run('restore'))
  now+=1800000
  recordCheck(db,now,'ok',true)
  observe(db,db.s.repos[0],{at:now,id:5},now)
  assert.equal(db.checks.length,2)
  assert.equal(run('evidence').checks.length,1)
  assert.equal(db.trial.events.length,0)
  assert.equal(db.s.repos[0].active,true)
})
