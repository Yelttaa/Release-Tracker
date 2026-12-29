import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'

function service(open=false){
  const events={},notifications=[],targets=[],messages=[],badges=[]
  const origin='https://tracker.example.invalid'
  const self={
    location:{origin},addEventListener:(name,fn)=>events[name]=fn,
    navigator:{setAppBadge:async n=>badges.push(n)},
    registration:{showNotification:async(title,options)=>notifications.push({title,...options})},
    clients:{matchAll:async()=>open?[{
      url:origin+'/#settings',focus:async()=>targets.push('focus'),postMessage:m=>messages.push(m),
      navigate:async url=>targets.push(url)}]:[],openWindow:async url=>targets.push(url)}
  }
  runInNewContext(readFileSync('public/sw.js','utf8'),{self,URL})
  const run=(type,body)=>{
    let result
    events[type]({...body,waitUntil:p=>result=p})
    return result
  }
  return {notifications,targets,messages,badges,events,
    push:data=>run('push',{data:{json:()=>data}}),
    click:()=>run('notificationclick',{notification:{...notifications.at(-1),close(){}}})}
}

test('Web Push à froid et à chaud, badge et lien limité à la fiche demandée',async()=>{
  for(const foreground of [true,false]){
    const sw=service(foreground)
    await sw.push({release:'gh-123',type:'test',unread:2,title:'Contenu à ne pas afficher',repo:'demo/atlas'})
    assert.deepEqual(sw.badges,[2])
    assert.match(sw.notifications[0].title,/TEST V7/)
    assert.doesNotMatch(JSON.stringify(sw.notifications),/Contenu à ne pas afficher|demo/)
    await sw.click()
    assert.deepEqual(sw.targets,[foreground?'focus':'https://tracker.example.invalid/#p/gh-123'])
    if(foreground)assert.equal(sw.messages[0].release,'gh-123')
    await sw.push({release:'gh-123',type:'transfer',unread:0})
    assert.match(sw.notifications[1].body,/extraction terminés/)
    assert.notEqual(sw.notifications[0].tag,sw.notifications[1].tag)
    assert.deepEqual(sw.badges,[2,0])
  }
})

test('Une installation ouvre sa propre fiche et conserve des alertes distinctes',async()=>{
  for(const foreground of [true,false]){
    const sw=service(foreground)
    for(const event of ['first','second'])await sw.push({v:71,type:'installation',event,release:'gh-123',installation:'repo-1',
      display:{title:'📦 Exemple',body:'Prêt à installer'}})
    assert.notEqual(sw.notifications[0].tag,sw.notifications[1].tag)
    await sw.click()
    assert.deepEqual(sw.targets,[foreground?'focus':'https://tracker.example.invalid/#i/repo-1'])
    if(foreground)assert.equal(sw.messages[0].installation,'repo-1')
  }
})

test('Un identifiant mal formé ouvre seulement la boîte interne. Les données privées restent hors du cache technique',async()=>{
  const sw=service()
  await sw.push({release:'https://example.invalid/',unread:-1})
  await sw.click()
  assert.deepEqual(sw.targets,['https://tracker.example.invalid/#bell'])
  assert.deepEqual(sw.badges,[])
  for(const path of ['/api/state','/api/avatar/1','/api/action','/api/pc']){
    sw.events.fetch({request:{url:'https://tracker.example.invalid'+path,method:'GET'},respondWith(){assert.fail('Mise en cache de la réponse privée')}})
  }
})

test('Les alertes de renouvellement affichent le seuil et ouvrent les réglages',async()=>{
  for(const days of [30,7,1]){
    const sw=service()
    await sw.push({release:null,type:'expiry-'+days,unread:0})
    assert.ok(sw.notifications[0].body.includes('J−'+days))
    await sw.click()
    assert.deepEqual(sw.targets,['https://tracker.example.invalid/#settings'])
  }
})
