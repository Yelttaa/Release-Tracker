// PWA, données synthétiques et API interceptée. Aucun appel vers GitHub ou le relais réel.
import assert from 'node:assert/strict'
import {once} from 'node:events'
import {readFile} from 'node:fs/promises'
import {webkit,chromium} from 'playwright'
import {initial} from '../demos/fixtures.mjs'
import {local} from '../demos/dev.mjs'
import {MAX_ACTIVE,limitMessage} from '../public/versions.js'

const pic=await readFile(new URL('../public/apple.png',import.meta.url))
const changedPic=await readFile(new URL('../public/192.png',import.meta.url))
const server=local({hot:false}).listen(0,'127.0.0.1')
await once(server,'listening')
const origin='http://127.0.0.1:'+server.address().port

async function run(engine,width){
  const browser=await engine.launch(engine===chromium?{channel:'chrome'}:{})
  try{
    const page=await browser.newPage({viewport:{width,height:820},hasTouch:true,isMobile:true,serviceWorkers:'block',reducedMotion:'reduce'})
    page.setDefaultTimeout(7500)
    const errors=[],actions=[],photos=[]
    page.on('pageerror',e=>errors.push(e.name))
    const sample=initial(Date.now())
    sample.prefs.cache=true
    sample.demo=false
    const base=sample.repos[0]
    sample.repos=Array.from({length:MAX_ACTIVE+1},(_,i)=>({...base,avatar:i===3?2:1,owner:'exemple',
      name:'Source '+i,slug:'source-'+i,id:'r'+i,active:i<MAX_ACTIVE,star:false,
      releases:[{...base.releases[0],id:'p'+i,at:Date.now()-i*60000}]}))
    sample.jobs=[]
    const first=sample.repos[0]
    first.local='v2.5.0-test1'
    let offline=false,limit=false,conditional=0
    await page.route('**/*',async route=>{
      const req=route.request()
      const url=new URL(req.url())
      if(url.origin!==origin)return route.abort()
      if(!url.pathname.startsWith('/api/'))return route.continue()
      if(offline)return route.abort()
      if(url.pathname==='/api/start')return route.fulfill({json:{}})
      if(url.pathname==='/api/state')return route.fulfill({json:sample})
      if(url.pathname.startsWith('/api/avatar/')){
        photos.push([url.pathname,req.headers().referer])
        if(req.headers()['if-none-match']==='"1"'){
          conditional++
          return route.fulfill({body:changedPic,contentType:'image/png',headers:{ETag:'"2"'}})
        }
        return url.pathname==='/api/avatar/1'?route.fulfill({body:pic,contentType:'image/png',headers:{ETag:'"1"'}}):route.fulfill({status:404})
      }
      if(url.pathname==='/api/action'){
        const {kind,value}=req.postDataJSON()
        actions.push([kind,value])
        if(kind==='change'){
          if(value.field==='active'&&limit)return route.fulfill({status:422,json:{error:limitMessage}})
          if(value.field==='star')first.star=value.next
          return route.fulfill({json:{}})
        }
        if(value.endsWith('/absent'))return route.fulfill({status:403,json:{error:'Dépôt privé ou inaccessible.'}})
        return route.fulfill({status:503,json:{error:'trace-interne-invisible'}})
      }
      return route.fulfill({status:404})
    })
    await page.goto(origin+'/#repo')
    const tap=selector=>page.locator(selector).first().tap()
    const result=msg=>page.locator('#toast[data-level=error]').filter({hasText:msg}).waitFor()
    const submit=async value=>{
      await page.locator('dialog input').fill(value)
      await tap('dialog form button')
    }
    const firstPhoto='.source [data-avatar="1"] img'
    await page.locator(firstPhoto).first().waitFor()
    await page.locator('.source .repo-state[data-level=preview]').first().waitFor()
    assert.equal(await page.locator('.source').count(),MAX_ACTIVE)
    assert.equal(await page.locator('.source [data-avatar="2"] img').count(),0)
    assert.equal(await page.locator(firstPhoto).first().evaluate(img=>img.naturalWidth>0),true)
    assert.deepEqual(photos.filter(([url])=>url.endsWith('/1')),[['/api/avatar/1',undefined]])
    await tap('[data-action=add]')
    await submit('invalid')
    await result('Adresse GitHub invalide')
    await submit('https://github.com/exemple/source-0')
    await result('déjà surveillé')
    await submit('https://github.com/exemple/test')
    await result(limitMessage)
    const alertBox=await page.locator('#toast').boundingBox()
    const submitBox=await page.locator('dialog form button').boundingBox()
    assert.ok(alertBox.y+alertBox.height<=submitBox.y,'Le message doit rester au-dessus du bouton')
    assert.equal(actions.length,0)
    await tap('dialog [data-action=close]')
    await tap('nav [data-id=bell]')
    assert.equal(await page.locator('.publication').count(),60)
    await tap('[data-action=moreAlerts]')
    assert.equal(await page.locator('.publication').count(),MAX_ACTIVE)
    assert.ok(await page.evaluate(()=>[...document.querySelectorAll('.panel,.row,.repo-state,.choices')].every(e=>e.scrollWidth<=e.clientWidth+1)))
    await tap('nav [data-id=repo]')
    // Seule la route du relais est coupée, le shell reste disponible en local.
    offline=true
    await page.reload()
    await page.locator('#offline').waitFor()
    await page.locator(firstPhoto).first().waitFor()
    assert.equal(photos.filter(([url])=>url.endsWith('/1')).length,1)
    // Simuler le renouvellement quotidien sans toucher à l’horloge du système.
    await page.evaluate(()=>new Promise((resolve,reject)=>{
      const request=indexedDB.open('rt-avatars-v1')
      request.onerror=reject
      request.onsuccess=()=>{
        const db=request.result
        const txn=db.transaction('images','readwrite')
        const images=txn.objectStore('images')
        const image=images.get('1')
        image.onsuccess=()=>images.put({...image.result,saved:Date.now()-86400001},'1')
        txn.onabort=reject
        txn.oncomplete=()=>{db.close();resolve()}
      }
    }))
    offline=false
    sample.repos.at(-2).active=false
    const refreshed=page.waitForResponse(r=>r.url()===origin+'/api/avatar/1'&&r.status()===200)
    await page.reload()
    await refreshed
    await page.waitForFunction(sel=>document.querySelector(sel)?.naturalWidth===192,firstPhoto)
    assert.equal(conditional,1)
    await tap('[data-action=add]')
    await submit('https://github.com/exemple/absent')
    await result('Dépôt privé ou inaccessible.')
    assert.ok(await page.locator('form[data-form=add]').isVisible())
    await submit('https://github.com/exemple/indisponible')
    await result('Relais Cloudflare indisponible.')
    assert.doesNotMatch(await page.locator('body').innerText(),/trace-interne-invisible/)
    await tap('dialog [data-action=close]')
    // Le plafond est atteint par un second appareil pendant une coupure.
    limit=true
    sample.repos.at(-2).active=true
    await page.evaluate(id=>{
      const patch=(target,field)=>({kind:'change',target,value:{field,before:false,next:true}})
      localStorage.setItem('rt71-pending',JSON.stringify([patch(id,'active'),patch('r0','star')]))
      window.dispatchEvent(new Event('online'))
    },sample.repos.at(-1).id)
    await result('Suivi non réactivé')
    await page.waitForFunction(()=>!localStorage.getItem('rt71-pending'))
    assert.equal(first.star,true)
    assert.equal(actions.filter(([kind,x])=>kind==='change'&&x.field==='active').length,1)
    // Au-delà du quota de localStorage, le catalogue reste complet. Seul
    // le marqueur de la copie volontaire est conservé dans localStorage.
    for(const repo of sample.repos.filter(r=>r.active)){
      const recent=repo.releases[0]
      repo.releases=[recent,...Array.from({length:99},(_,i)=>({id:repo.id+'-archive-'+i,
        tag:'v1.0.'+(98-i),read:true,at:recent.at-(i+1)*86400000,notes:[['Détail','exemple '.repeat(64)]]}))]
    }
    await page.evaluate(()=>window.dispatchEvent(new Event('online')))
    await page.waitForFunction(()=>JSON.parse(localStorage.getItem('rt-demo'))?.bulk)
    offline=true
    await page.reload()
    await page.locator('#offline').waitFor()
    await tap('[data-action=repoInfo][data-id=r0]')
    assert.equal(await page.locator('dialog .publication').count(),100)
    await tap('dialog [data-action=close]')
    offline=false
    sample.prefs.cache=false
    await page.evaluate(()=>window.dispatchEvent(new Event('online')))
    await page.waitForFunction(async()=>!localStorage.getItem('rt-demo')&&
      !(await indexedDB.databases()).some(db=>['rt-avatars-v1','rt-catalogue-v1'].includes(db.name)))
    assert.deepEqual(errors,[])
    console.log(engine.name(),width,'px · 100 suivis × 100 publications, ajout refusé, erreurs sûres, réactivation 422, cache hors ligne et purge')
  }finally{await browser.close()}
}
try{
  await run(webkit,320)
  await run(chromium,430)
}finally{server.close()}
