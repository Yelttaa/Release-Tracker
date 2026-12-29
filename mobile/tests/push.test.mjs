import test from 'node:test'
import assert from 'node:assert/strict'
import {randomUUID} from 'node:crypto'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'
import {demoGateway,prepare} from '../demos/push.mjs'
import {relay} from '../demos/relay.mjs'

test('Le moniteur crée une seule alerte chiffrée hors ligne, même PC arrêté',t=>{
  const messages=[]
  const encrypt=demoGateway()
  const svc=relay(':memory:',Date.now,event=>{
    messages.push(event)
    return encrypt(event)
  })
  t.after(()=>svc.close())
  const {session}=svc.request('/api/start','',{})
  const action=(kind,value)=>svc.request('/api/action',session,{kind,value,stamp:Date.now(),nonce:randomUUID()})
  action('pc',false)
  action('publish')
  assert.throws(()=>action('publish'),/déjà reçue/)
  const state=svc.request('/api/state',session,{})
  assert.equal(state.pc,false)
  assert.deepEqual(messages,[{release:'sample250',unread:4}])
  assert.equal(state.notices[0].prepared,true)
  const [fresh,prior]=state.repos[0].releases
  assert.equal(fresh.tag,'v2.5.0')
  assert.equal(prior.tag,'v2.4.0')
  assert.ok(fresh.notes.flat().some(v=>v.includes('settings.json')))
  assert.ok(!JSON.stringify(fresh).includes('Ancienne note'))
  assert.ok(!JSON.stringify(messages).includes('Orbite'))
})
test('Les destinations Web Push arbitraires sont refusées avant préparation',()=>{
  for(const endpoint of ['https://example.invalid','http://web.push.apple.com','https://web.push.apple.com:8888/a'])
    assert.throws(()=>prepare({endpoint},{},{release:'n',unread:2}),/refusée/)
})
test('La bannière ouvre la bonne fiche, y compris si l’application est fermée',async()=>{
  const listeners={}
  const shown=[],urls=[],received=[],badges=[]
  let opened=false
  const self={
    location:{origin:'https://app.example.invalid'},
    addEventListener:(type,fn)=>{listeners[type]=fn},
    registration:{showNotification:async(name,options)=>shown.push(options)},
    navigator:{setAppBadge:async n=>badges.push(n)},
    clients:{
      matchAll:async()=>opened?[{url:self.location.origin+'/',postMessage:d=>received.push(d),focus:()=>{}}]:[],
      openWindow:url=>urls.push(url)
    }
  }
  runInNewContext(readFileSync(new URL('../public/sw.js',import.meta.url),'utf8'),{self,URL})
  function emit(type,ev){
    let result
    listeners[type]({...ev,waitUntil:p=>{result=p}})
    return result
  }
  await emit('push',{data:{json:()=>({release:'p0',unread:3})}})
  assert.deepEqual(badges,[3])
  const notification={...shown[0],close(){}}
  await emit('notificationclick',{notification})
  assert.deepEqual(urls,[self.location.origin+'/#p/p0'])
  opened=true
  await emit('notificationclick',{notification})
  assert.equal(received[0].release,'p0')
  opened=false
  await emit('notificationclick',{notification:{close(){},data:{release:'https://example.invalid'}}})
  assert.equal(urls[1],self.location.origin+'/#bell')
})
