import test from 'node:test'
import assert from 'node:assert/strict'
import {randomUUID} from 'node:crypto'
import {once} from 'node:events'
import {mkdtempSync,rmSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {relay} from '../demos/relay.mjs'
import {local} from '../demos/dev.mjs'
import {quiet} from '../domain.mjs'

const start=Date.UTC(2026,1,1,11,45)
function setup(t,persistent=false){
  let now=start
  const root=persistent?mkdtempSync(join(tmpdir(),'rt7-sql-')):null
  const connect=()=>relay(root?join(root,'state.sqlite'):':memory:',()=>now)
  let svc=connect()
  t.after(()=>{svc.close();if(root)rmSync(root,{recursive:true})})
  const request=(route,key='',args={})=>svc.request('/api/'+route,key,args)
  const session=request('start').session
  const sign=(kind,target='',value)=>({nonce:randomUUID(),stamp:now,kind,target,value})
  return {request,session,sign,advance:ms=>{now+=ms;svc.advance()},
    restart(){svc.close();svc=connect()},
    state:(key=session)=>request('state',key),
    act:(kind,target,value,key=session)=>request('action',key,sign(kind,target,value))}
}

test('Association à usage unique, révocation, code périmé et session expirée',t=>{
  const {request,session,state,act,advance}=setup(t)
  assert.throws(()=>request('state'),/Association/)
  assert.throws(()=>request('start'),/Association/)
  const pin=act('pair').pin
  const other=request('join','',{pin}).session
  assert.throws(()=>request('join','',{pin}),/utilisé/)
  assert.equal(state(other).devices.length,2)
  assert.ok(!JSON.stringify(state()).includes(session))
  const pending=act('pair','',null,other).pin
  act('pc','',false)
  act('download','p0',undefined,other)
  act('revoke',state().devices.find(d=>!d.self).id)
  assert.equal(state().commands.length,0)
  assert.throws(()=>state(other),/Association/)
  assert.throws(()=>request('join','',{pin:pending}),/expiré/)
  const expired=act('pair').pin
  advance(120000)
  assert.throws(()=>request('join','',{pin:expired}),/expiré/)
  advance(28*86400000)
  assert.throws(()=>state(),/Association/)
})

test('Un identifiant ne provoque qu’une opération, même après redémarrage',t=>{
  const {session,request,sign,restart,act,state,advance}=setup(t,true)
  const body=sign('open','p0')
  request('action',session,body)
  restart()
  assert.throws(()=>request('action',session,body),/déjà traitée/)
  act('open','p0')
  assert.equal(state().activity.filter(v=>v.icon==='pc').length,2)
  const late=sign('open','p1')
  advance(92000)
  assert.throws(()=>request('action',session,late),/expirée/)
  assert.throws(()=>request('action',session,{...late,stamp:start+500000}),/expirée/)
})

test('Identifiants de publication obligatoires, aucune commande système ou cible libre',t=>{
  const {act,request,session,sign}=setup(t)
  assert.throws(()=>act('run','p1'),/non autorisée/)
  assert.throws(()=>act('open','https://example.invalid'),/indisponible/)
  assert.throws(()=>act('download','p4'),/indisponible/)
  assert.throws(()=>request('action',session,{...sign('open','p0'),url:'https://example.invalid'}))
  assert.throws(()=>act('pref','__proto__',true))
  assert.throws(()=>act('pref','end','25:03'))
})

test('Reconnexion avec file persistante, ordre des transferts et détection des doublons',t=>{
  const {state,act,restart,advance}=setup(t,true)
  act('pc','',false)
  act('download','p0')
  advance(1000)
  act('download','p1')
  assert.throws(()=>act('download','p0'),/attente/)
  advance(48*3600000)
  restart()
  assert.equal(state().commands.length,2)
  act('pc','',true)
  assert.equal(state().commands.length,0)
  assert.equal(state().jobs.find(j=>j.state==='running').release,'p0')
  assert.throws(()=>act('download','p0'),/déjà/)
  advance(4000)
  const first=state().jobs.find(j=>j.release==='p0')
  assert.ok(first.percent>0&&first.percent<100)
  act('pause',first.id)
  advance(8000)
  assert.equal(state().jobs.find(j=>j.release==='p0').percent,first.percent)
  restart()
  assert.equal(state().jobs.find(j=>j.release==='p0').state,'paused')
  act('resume',first.id)
  advance(2000)
  act('cancel',first.id)
  assert.equal(state().jobs.find(j=>j.release==='p0').state,'cancelled')
})

test('Contrôle, extraction, confirmation unique et déclaration de version',t=>{
  const {act,state,advance}=setup(t)
  act('download','p0')
  advance(21000)
  assert.equal(state().jobs[0].state,'checking')
  advance(2000)
  assert.equal(state().jobs[0].state,'extracting')
  assert.throws(()=>act('cancel',state().jobs[0].id))
  advance(3500)
  advance(60000)
  assert.equal(state().jobs[0].state,'done')
  assert.equal(state().notices.length,1)
  assert.equal(state().repos[0].local,'v2.4.0')
  assert.equal(state().repos[0].localOrigin,'download')
  assert.throws(()=>act('download','p0'))
})

test('Le PC éteint conserve le téléchargement et les rappels. Seule l’ouverture expire',t=>{
  const {state,act,advance}=setup(t)
  const scheduled=state().next
  act('pc','',false)
  act('open','p0')
  act('download','p1')
  act('readAll')
  act('remind','p0')
  act('check')
  assert.equal(state().next,scheduled)
  assert.throws(()=>act('check'),/déjà effectué/)
  advance(6*3600000)
  assert.deepEqual(state().commands.map(c=>c.kind),['download'])
  assert.equal(state().notices.length,0)
  advance(18*3600000)
  assert.equal(state().next,scheduled+86400000)
  assert.equal(state().notices.length,1)
  assert.equal(state().repos[0].releases[0].read,false)
  act('pc','',true)
  assert.equal(state().jobs.length,2)
  assert.equal(state().jobs[0].release,'p1')
})

test('Préférences, favoris, suivi, retrait, réactivation et rappel ignoré',t=>{
  const {act,state,advance}=setup(t)
  assert.equal(state().repos.length,15)
  assert.equal(state().repos.filter(r=>r.star).length,14)
  act('star','r0',false)
  assert.equal(state().repos[0].star,false)
  act('remind','p0')
  act('ignore','p0')
  assert.equal(state().reminders.length,0)
  assert.throws(()=>act('download','p0'))
  act('follow','r0',false)
  assert.throws(()=>act('open','p0'))
  act('follow','r0',true)
  act('ignore','p0')
  act('open','p0')
  assert.throws(()=>act('add','','https://example.invalid/a/b'))
  act('add','','https://github.com/demo/projet')
  assert.throws(()=>act('add','','https://github.com/Demo/PROJET'))
  assert.equal(state().repos.length,16)
  act('pref','alerts',false)
  advance(86400000)
  assert.equal(state().notices.length,0)
})

test('Plage silencieuse de Paris et publication à la sortie du silence',t=>{
  const {act,state,advance}=setup(t)
  act('pref','quiet',true)
  assert.equal(quiet(state().prefs,start),false)
  advance(10*3600000)
  act('test','p0')
  assert.equal(state().notices.length,0)
  advance(9*3600000)
  assert.equal(state().notices.length,1)
  advance(3600000)
  assert.equal(state().notices.length,1)
})

test('API strictement locale, session HttpOnly, redirections et requêtes intersites refusées',async t=>{
  const server=local({hot:false}).listen(0,'127.0.0.1')
  await once(server,'listening')
  t.after(()=>server.close())
  const url='http://127.0.0.1:'+server.address().port
  const headers={'X-RT-Client':'mobile','Content-Type':'application/json',Origin:url}
  const login=(extra={},body='{}')=>fetch(url+'/api/start',{method:'POST',headers:{...headers,...extra},body})
  assert.equal((await login({Origin:'https://example.invalid'})).status,403)
  assert.equal((await login({},'x'.repeat(5000))).status,413)
  assert.equal((await fetch(url+'/api/state',{headers})).status,401)
  const response=await login()
  const cookie=response.headers.get('set-cookie')
  assert.match(cookie,/HttpOnly/)
  assert.match(cookie,/SameSite=Strict/)
  assert.deepEqual(await response.json(),{})
  const data=await fetch(url+'/api/state',{headers:{...headers,cookie:cookie.split(';')[0]}})
  assert.equal(data.headers.get('cache-control'),'no-store')
  assert.equal((await data.json()).repos.length,15)
  const tag=data.headers.get('etag')
  assert.ok(tag)
  const again=await fetch(url+'/api/state',{headers:{...headers,cookie:cookie.split(';')[0],'If-None-Match':tag}})
  assert.equal(again.status,304)
  assert.equal(await again.text(),'')
  const unknown=await fetch(url+'/api/state',{headers:{...headers,'If-None-Match':tag}})
  assert.equal(unknown.status,401)
  for(const path of ['/demos/relay.mjs','/.local/demo.sqlite','/package.json','/demos/dev.mjs',
    '/demos/sample.json','/tests/visual.mjs','/tools/build-version.mjs','/tools/lab/lab71.py'])assert.equal((await fetch(url+path)).status,404)
})

test('Retrait ciblé avant reconnexion et aucune commande périmée après révocation',t=>{
  const {act,state}=setup(t)
  act('pc','',false)
  act('open','p1')
  act('download','p0')
  const [first,second]=state().commands
  act('withdraw',first.id)
  assert.throws(()=>act('withdraw',first.id))
  assert.equal(state().commands[0].id,second.id)
  act('ignore','p0')
  assert.equal(state().commands.length,0)
  act('pc','',true)
  assert.equal(state().jobs.length,1)
})
