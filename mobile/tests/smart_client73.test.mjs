// Le canal standard relie le vrai client Windows au relais privé en mémoire.
import test from 'node:test'
import assert from 'node:assert/strict'
import {randomBytes,randomUUID} from 'node:crypto'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {createInterface} from 'node:readline'
import {hash,initial,mergeFeed,route} from '../connected.mjs'
import {presentation} from '../notifications71.mjs'

test('Mode intelligent • ajout iPhone hors ligne, agent Python épinglé, véritable ZIP et confirmation unique', {timeout:30000},async t=>{
  const key=randomBytes(32).toString('base64url'),env={PC_HASH:hash(key)},db=initial(Date.now())
  let session
  const call=(path,input,auth)=>route(db,{path:'/api/'+path,body:{stamp:Date.now(),nonce:randomUUID(),...input},auth,session},env,Date.now())
  session=call('join',call('pc',{op:'pair'},'Bearer '+key)).cookie
  call('action',{kind:'install-pref',target:'global',value:{field:'smartInstall',before:null,next:true}})
  call('action',{kind:'add',value:'https://github.com/demo/atelier'})
  const r=db.s.repos[0]
  const child=spawn('python',['-B','tests/smart_client73.py'],{windowsHide:true})
  const done=once(child,'exit')
  let error=''
  const stages=[]
  child.stderr.on('data',data=>error+=String(data))
  t.after(()=>{if(child.exitCode===null)child.kill()})
  for await(const line of createInterface({input:child.stdout})){
    const packet=JSON.parse(line)
    let reply
    if(packet.assets){
      mergeFeed(db.s,r,[{id:12,tag_name:'v2',body:'New module.',published_at:new Date().toISOString(),assets:packet.assets}],Date.now())
      assert.equal(db.s.commands.length,0)
      assert.equal(r.repoType,'unknown')
      reply={key,trusted:hash(db.devices[0].id)}
    }else{
      const {body,auth}=packet
      if(body.op==='install-state'){
        stages.push(body.value.state)
        assert.doesNotMatch(JSON.stringify(body.value),/Laboratoire|plugins[\\/]|\.asi/i)
      }
      reply=call('pc',body,auth)
    }
    child.stdin.write(JSON.stringify(reply)+'\n')
  }
  const [code]=await done
  assert.equal(code,0,error)
  const view=call('state',{})
  assert.deepEqual(stages,['installing','verified'])
  assert.equal(view.repos[0].verifiedTag,'v2')
  assert.ok(view.repos[0].lastInstalledAt)
  assert.equal(view.jobs.length,1)
  assert.equal(view.jobs[0].file,'atelier-v2.zip')
  assert.equal(view.notices.length,1)
  assert.match(presentation(db.s,view.notices[0]).body,/Installation vérifiée/)
})
