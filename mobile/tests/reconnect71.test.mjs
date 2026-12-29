import test from 'node:test'
import assert from 'node:assert/strict'
import {randomBytes,randomUUID,createECDH} from 'node:crypto'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'
import ece from 'http_ece'
import {generateVAPIDKeys} from 'web-push'
import {route,initial,hash,answer,transmit,decode} from '../connected.mjs'

const now=Date.UTC(2031,0,1)
const origin='https://tracker.example.invalid'
function profile(){
  const device=createECDH('prime256v1'),auth=randomBytes(16),vapid=generateVAPIDKeys()
  const subscription={endpoint:'https://web.push.apple.com/'+randomBytes(24).toString('base64url'),
    keys:{p256dh:device.generateKeys().toString('base64url'),auth:auth.toString('base64url')}}
  const pc=randomBytes(32).toString('base64url')
  const env={PC_HASH:hash(pc),VAPID_PUBLIC:vapid.publicKey,VAPID_PRIVATE:vapid.privateKey,VAPID_SUBJECT:origin}
  let db=initial(now)
  function call(path,body={},session,at=now){
    const copy=structuredClone(db)
    const result=route(copy,{path:'/api/'+path,body,session,auth:path==='pc'?'Bearer '+pc:null},env,at)
    db=copy
    return result
  }
  const action=(session,kind,value)=>call('action',{kind,value,stamp:now,nonce:randomUUID()},session)
  const join=()=>call('join',call('pc',{op:'pair',nonce:randomUUID(),stamp:now})).cookie
  const old=join()
  action(old,'subscribe',subscription)
  const hint=hash(subscription.endpoint+'\n'+subscription.keys.auth)
  const challenge=()=>call('reconnect',{hint})
  return {call,env,device,auth,challenge,old,hint,db:()=>db,action,join,subscription}
}
const denied=fn=>assert.throws(fn,e=>e.status===401)

test('Session perdue • Web Push chiffré, traitement du service worker et même appareil sans PC',async()=>{
  const {call,challenge,env,device,auth,db,old}=profile()
  const before=call('state',{},old)
  denied(()=>call('state'))
  const result=challenge(),{proof,subscription}=result.recovery
  const response=answer(result,{method:'POST'})
  assert.equal(await response.text(),'{}')
  assert.equal(response.headers.has('set-cookie'),false)
  assert.ok(!JSON.stringify(db()).includes(proof))
  assert.deepEqual(challenge(),{})
  const listeners={},messages=[],banners=[]
  const self={location:{origin},addEventListener:(name,fn)=>listeners[name]=fn,
    registration:{showNotification:(title,opt)=>banners.push({title,...opt})},
    clients:{matchAll:async()=>[{url:origin+'/',postMessage:value=>messages.push(value)},
      {url:'https://other.invalid/',postMessage:()=>messages.push('autre')}]}}
  let cookie
  const fetch=async(path,options)=>{
    const req=new Request(origin+path,options)
    req.headers.set('origin',origin)
    const data=await decode(req,origin)
    assert.equal(data.path,'/api/reconnect/finish')
    assert.equal(options.credentials,'same-origin')
    assert.equal(options.redirect,'error')
    const reply=answer(call('reconnect/finish',data.body),req)
    const header=reply.headers.get('set-cookie')
    assert.match(header,/Secure; HttpOnly; SameSite=Strict; Path=\/; Max-Age=2419200/)
    cookie=header.split(';')[0].split('=')[1]
    return reply
  }
  runInNewContext(readFileSync('public/sw.js','utf8'),{self,URL,fetch,AbortSignal})
  let capable=false
  listeners.message({data:{type:'can-restore'},ports:[{postMessage:value=>capable=value}]})
  assert.equal(capable,true)
  const status=await transmit(subscription,env,{recovery:proof,high:true},async(url,req)=>{
    assert.equal(url,subscription.endpoint)
    assert.equal(req.headers.get('ttl'),'120')
    assert.equal(req.headers.get('urgency'),'high')
    const data=Buffer.from(req.body)
    assert.ok(!data.includes(proof))
    const json=()=>JSON.parse(ece.decrypt(data,{version:'aes128gcm',privateKey:device,authSecret:auth}))
    let wait
    listeners.push({data:{json},waitUntil:p=>wait=p})
    await wait
    return {status:201}
  })
  assert.equal(status,201)
  assert.ok(cookie&&cookie!==old)
  assert.equal(banners[0].title,'iPhone reconnu')
  assert.equal(JSON.stringify(messages),'[{"restored":true}]')
  assert.ok(!JSON.stringify(banners).includes(proof))
  assert.deepEqual(call('state',{},cookie).devices,before.devices)
  assert.equal(call('state',{},cookie).subscribed,true)
  denied(()=>call('state',{},old))
  denied(()=>call('reconnect/finish',{proof}))
})
test('Une adresse, une empreinte et un autre appareil ne donnent aucun accès',async()=>{
  const {call,hint,old,join,challenge,subscription}=profile()
  const other=join()
  for(const key of ['',hash(subscription.endpoint),'a'.repeat(64),null]){
    assert.deepEqual(call('reconnect',{hint:key}),{})
  }
  assert.deepEqual(call('reconnect',{hint},old),{})
  const {proof}=challenge().recovery
  denied(()=>call('reconnect/finish',{proof:hint}))
  denied(()=>call('reconnect/finish',{proof},other))
  denied(()=>call('reconnect/finish',{proof:randomBytes(32).toString('base64url')}))
  denied(()=>call('action',{kind:'check'}))
  denied(()=>call('state'))
  assert.ok(call('reconnect/finish',{proof}).cookie)
  await assert.rejects(decode(new Request(origin+'/api/reconnect',{method:'POST',
    headers:{origin:'https://other.invalid','X-RT-Client':'mobile','Content-Type':'application/json'},
    body:JSON.stringify({hint})}),origin),e=>e.status===403)
})
test('Révocation, désabonnement ou réattribution retirent le droit de reconnexion',()=>{
  for(const mode of ['logout','unsubscribe','transfer']){
    const {call,challenge,old,action,join,subscription}=profile()
    const {proof}=challenge().recovery
    if(mode==='transfer')action(join(),'subscribe',subscription)
    else action(old,mode)
    denied(()=>call('reconnect/finish',{proof}))
    if(mode!=='transfer')assert.deepEqual(challenge(),{})
  }
})
test('Défi et réponse perdue expirent, sans prolonger les 28 jours ni multiplier les appareils',()=>{
  const {call,challenge,old,hint,db}=profile()
  const {proof}=challenge().recovery
  denied(()=>call('reconnect/finish',{proof},null,now+120000))
  const retry=call('reconnect',{hint},null,now+120001).recovery
  assert.ok(retry.proof!==proof)
  const lost=call('reconnect/finish',{proof:retry.proof},null,now+120002)
  denied(()=>call('state',{},lost.cookie,now+240003))
  assert.ok(call('state',{},old,now+240004).subscribed)
  assert.equal(db().devices.length,1)
  const expiry=now+28*86400000
  const last=call('reconnect',{hint},null,expiry-1).recovery
  denied(()=>call('reconnect/finish',{proof:last.proof},null,expiry))
  assert.deepEqual(call('reconnect',{hint},null,expiry),{})
  assert.equal(db().devices.length,0)
})
