import test from 'node:test'
import assert from 'node:assert/strict'
import {randomBytes,randomUUID,createECDH} from 'node:crypto'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'
import ece from 'http_ece'
import {generateVAPIDKeys} from 'web-push'
import {act,alert} from '../domain.mjs'
import {initial,dispatchPush,collect,health,mergeFeed} from '../connected.mjs'
import {presentation} from '../notifications71.mjs'
import {settings} from '../public/pages.js'

const now=Date.parse('2026-03-29T01:14:00Z')
const publish=(id,beta=false)=>({tag_name:'v'+id+(beta?'-rc1':''),id,published_at:new Date(now-3000+id*1000).toISOString(),
  prerelease:beta,body:'Fixed a crash',assets:[{name:'example.zip',id:10,size:1048576}]})
function profile(){
  const db=initial(now),s=db.s
  const r={id:'a',active:true,slug:'exemple',owner:'sample',name:'exemple',star:true,releases:[]}
  s.repos.push(r)
  mergeFeed(s,r,[publish(1)],now)
  mergeFeed(s,r,[publish(3,true),publish(2),publish(1)],now)
  return {r,db,s}
}

test('Alertes distinctes, date de Paris, aperçu français et confidentialité à l’envoi',()=>{
  const {s,r}=profile()
  mergeFeed(s,r,[publish(3,true),publish(2),publish(1)],now)
  assert.equal(s.notices.length,2)
  r.releases[1].preview71='Correction du menu.'
  const [beta,stable]=s.notices
  assert.deepEqual(presentation(s,stable),{title:'🔔 exemple',body:'🟢 Version stable\nv1 → v2\nPublié le 29/03/2026 à 03:13\nCorrection du menu.'})
  s.translationPrefs={mode:'original'}
  assert.doesNotMatch(presentation(s,stable).body,/Correction du menu/)
  r.translationPrefs={mode:'full'}
  assert.match(presentation(s,stable).body,/Correction du menu/)
  s.translationPrefs={mode:'auto'}
  r.translationPrefs={mode:'original'}
  assert.doesNotMatch(presentation(s,stable).body,/Correction du menu/)
  assert.match(presentation(s,beta).body,/🟣 Préversion\nv2 → v3-rc1/)
  assert.match(settings({...s,demo:true}),/value="detailed" selected/)
  act(s,{kind:'change',target:'global',value:{field:'pushMode',before:null,next:'compact'}},'d',now)
  assert.equal(presentation(s,beta).body,'🟣 Préversion · v3-rc1')
  act(s,{kind:'pref',target:'pushMode',value:'private'},'d',now)
  assert.doesNotMatch(JSON.stringify(presentation(s,beta)),/exemple|rc1|v2|Préversion/)
  assert.throws(()=>act(s,{kind:'pref',target:'pushMode',value:'other'},'d',now))
})
test('Titre et contenu des alertes de transfert, retrait, disponibilité, file et expiration',()=>{
  const {s,r}=profile()
  const msg=type=>presentation(s,{type,release:'gh-2',bytes:6553600})
  assert.match(msg('transfer').body,/extraction terminés\nv2 · 6,3 Mo\nDisponible sur ton PC/)
  assert.doesNotMatch(msg('zip').body,/extraction/i)
  for(const format of ['LUA','LUAU','TXT','PAK']){
    const body=presentation(s,{type:'zip',release:'gh-2',format}).body
    assert.ok(body.includes('Fichier '+format+' disponible sur ton PC.'))
    assert.doesNotMatch(body,/extraction/i)
  }
  for(const [type,emoji] of Object.entries({zip:'✅',extracted:'📦',failure:'❌',withdrawn:'🗑️',pending:'⏳'}))
    assert.equal(msg(type).title,emoji+' exemple')
  for(let i=0;i<4;i++)health(s,r,false,now)
  assert.equal(s.notices.filter(n=>n.type==='health'&&n.availability==='down').length,1)
  assert.equal(presentation(s,s.notices[0]).title,'⚠️ exemple')
  health(s,r,true,now)
  assert.equal(presentation(s,s.notices[0]).title,'🟢 exemple')
  assert.match(presentation(s,{type:'expiry-7'}).body,/J−7/)
  act(s,{kind:'download',target:'gh-2'},'d',now)
  assert.equal(s.notices[0].type,'pending')
  s.commands=[]
  collect({s,devices:[],out:[]},now)
  assert.ok(!s.notices.some(n=>n.type==='pending'))
})
test('Transport chiffré, réception locale, ouverture, nouvelle tentative et réglage confidentiel',async()=>{
  const {s,db}=profile()
  const keys=generateVAPIDKeys()
  const env={VAPID_PUBLIC:keys.publicKey,VAPID_PRIVATE:keys.privateKey,VAPID_SUBJECT:'https://example.invalid'}
  const device=createECDH('prime256v1');device.generateKeys()
  const auth=randomBytes(16)
  const subscription={endpoint:'https://web.push.apple.com/'+randomUUID(),
    keys:{p256dh:device.getPublicKey().toString('base64url'),auth:auth.toString('base64url')}}
  db.devices.push({id:'m',until:now+86400000,subscription})
  const events={},shown=[],opened=[]
  const self={location:{origin:'https://example.invalid'},addEventListener:(name,fn)=>events[name]=fn,
    registration:{showNotification:(title,opt)=>shown.push({title,...opt})},
    clients:{matchAll:async()=>[],openWindow:url=>opened.push(url)}}
  runInNewContext(readFileSync('public/sw.js','utf8'),{self,URL})
  const fire=async(type,body)=>{
    let task
    events[type]({...body,waitUntil:p=>task=p})
    await task
  }
  collect(db,now);collect(db,now)
  assert.equal(db.out.length,2)
  let firstTopic
  await dispatchPush(db,env,now,async(_,req)=>{firstTopic=new Headers(req.headers).get('Topic');return {status:503}})
  assert.match(firstTopic,/^[0-9a-f]{32}$/)
  const topics=[]
  let failure
  const send=async(url,req)=>{
    try{
    const data=Buffer.from(req.body)
    assert.ok(data.length<=4096,'Taille '+data.length)
    assert.ok(!data.includes('exemple')&&!data.includes('gh-710001'))
    const headers=new Headers(req.headers)
    topics.push(headers.get('Topic'))
    const message=JSON.parse(ece.decrypt(data,{version:'aes128gcm',privateKey:device,authSecret:auth}))
    await fire('push',{data:{json:()=>message}})
    await fire('notificationclick',{notification:{...shown.at(-1),close(){}}})
    return {status:201}
    }catch(error){failure=error;return {status:500}}
  }
  await dispatchPush(db,env,now+1,send)
  if(failure)throw failure
  s.prefs.pushMode='private'
  await dispatchPush(db,env,now+61000,send)
  if(failure)throw failure
  collect(db,now+61000)
  assert.equal(db.out.length,0)
  assert.equal(topics[1],firstTopic)
  assert.notEqual(topics[0],topics[1])
  assert.equal(shown[0].title,'🔔 exemple')
  assert.doesNotMatch(shown[1].title+shown[1].body,/exemple|rc1|v2/)
  assert.notEqual(shown[0].tag,shown[1].tag)
  assert.equal(shown[0].icon,'/192.png')
  assert.deepEqual(opened.sort(),['https://example.invalid/#p/gh-2','https://example.invalid/#p/gh-3'])
})
