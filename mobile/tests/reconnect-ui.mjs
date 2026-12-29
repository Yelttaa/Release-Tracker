import assert from 'node:assert/strict'
import {randomBytes} from 'node:crypto'
import {once} from 'node:events'
import {chromium,webkit} from 'playwright'
import {hash} from '../connected.mjs'
import {local} from '../demos/dev.mjs'

// Aucune sollicitation d'Apple. Le test du relais et du service worker chiffré
// se trouve dans reconnect71.test.mjs. Ici on vérifie l'ouverture de l'interface.
for(const engine of [chromium,webkit]){
  const srv=local({hot:false}).listen(0,'127.0.0.1')
  await once(srv,'listening')
  const origin='http://127.0.0.1:'+srv.address().port
  const browser=await engine.launch(engine===chromium?{channel:'chrome'}:{})
  try{
    const subscription={endpoint:'https://web.push.apple.com/'+randomBytes(20).toString('base64url'),
      keys:{auth:randomBytes(16).toString('base64url')}}
    const page=await browser.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true,
      userAgent:'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148'})
    page.setDefaultTimeout(5500)
    const errors=[]
    page.on('pageerror',()=>errors.push('JavaScript'))
    await page.addInitScript(sub=>{
      const events=new EventTarget()
      const registration={
        active:{postMessage:({type},ports)=>ports[0].postMessage(type==='can-restore')},
        pushManager:{getSubscription:async()=>sessionStorage.noPush?null:{toJSON:()=>sub}},
      }
      events.register=async()=>registration
      Object.defineProperty(navigator,'serviceWorker',{value:events})
      Object.defineProperty(navigator,'standalone',{value:true})
      Object.defineProperty(window,'PushManager',{value:class {}})
      Object.defineProperty(window,'Notification',{value:{permission:'granted'}})
    },subscription)
    let auth=false,recoveries=0,commands=0
    await page.route('**/api/**',async r=>{
      const url=new URL(r.request().url())
      if(url.origin!==origin)return r.abort()
      if(url.pathname==='/api/reconnect'){
        const data=r.request().postDataJSON()
        assert.deepEqual(Object.keys(data),['hint'])
        assert.ok(data.hint===hash(subscription.endpoint+'\n'+subscription.keys.auth))
        recoveries++
        auth=true
        await r.fulfill({json:{}})
        await page.evaluate(()=>navigator.serviceWorker.dispatchEvent(new MessageEvent('message',{data:{restored:true}})))
        return
      }
      if(url.pathname==='/api/action'){
        commands++
        auth=false
      }
      if(!auth)return r.fulfill({status:401,json:{error:'Association nécessaire'}})
      await r.continue()
    })
    await page.goto(origin)
    await page.locator('nav [aria-current]').waitFor()
    assert.equal(recoveries,1)
    assert.equal(await page.locator('form[data-form=join]').count(),0)
    await page.reload()
    await page.locator('nav [aria-current]').waitFor()
    assert.equal(recoveries,1)
    await page.locator('[data-action=check]').first().tap()
    await page.getByText('Accès rétabli.',{exact:false}).waitFor()
    assert.equal(recoveries,2)
    assert.equal(commands,1)
    auth=false
    await page.evaluate(()=>{sessionStorage.noPush='1'})
    await page.reload()
    await page.locator('#new-phone').waitFor()
    assert.equal(await page.locator('nav').isVisible(),false)
    await page.locator('#new-phone').tap()
    await page.locator('form[data-form=join]').waitFor()
    assert.equal(recoveries,2)
    assert.deepEqual(errors,[])
    console.log(engine.name(),'• retour direct, session conservée, commande unique et nouvel appareil validés')
  }finally{
    await browser.close()
    srv.close()
    srv.closeAllConnections()
  }
}
