import {local} from '../demos/dev.mjs'
import {chromium} from 'playwright'
import {once} from 'node:events'
import {spawn} from 'node:child_process'
import {randomUUID} from 'node:crypto'
import {mkdirSync} from 'node:fs'
import assert from 'node:assert/strict'

mkdirSync('.local',{recursive:true})
const service=local({hot:false}).listen(0,'127.0.0.1')
await once(service,'listening')
const port=service.address().port
const origin='http://127.0.0.1:'+port
const browser=await chromium.launch({channel:'chrome'})
try{
  const page=await browser.newPage({viewport:{width:402,height:874},isMobile:true,hasTouch:true})
  const errors=[]
  page.on('pageerror',err=>errors.push(err.name))
  page.setDefaultTimeout(7500)
  await page.goto(origin)
  const tap=async(action,id)=>page.locator('[data-action="'+action+'"]'+(id?'[data-id="'+id+'"]':'')).first().click()
  await tap('go','repo')
  await tap('star','r0')
  await page.locator('[data-action="star"][data-id="r0"]:not(.gold)').waitFor()
  const headers={'x-rt-client':'mobile',origin}
  const pin=await page.request.post(origin+'/api/action',{headers,data:{kind:'pair',target:'',nonce:randomUUID(),stamp:Date.now()}})
  const joined=await fetch(origin+'/api/join',{method:'POST',headers:{...headers,'content-type':'application/json'},body:JSON.stringify({pin:(await pin.json()).pin})})
  assert.equal(joined.status,200)
  const child=spawn(process.env.PYTHON71||'python',['-B','tests/paired71.py',String(port)],{windowsHide:true,stdio:['pipe','inherit','inherit']})
  child.stdin.end(joined.headers.get('set-cookie').split(';')[0].split('=')[1]+'\n')
  assert.equal((await once(child,'close'))[0],0)
  await page.locator('[data-action="star"][data-id="r0"].gold').waitFor()
  await tap('repoInfo','r0')
  await tap('editVersion','r0')
  await page.locator('[data-form="editVersion"] input').fill('v2.4.0')
  await page.locator('[data-form="editVersion"] button').click()
  await page.getByText('À jour (stable)',{exact:true}).first().waitFor()
  await tap('editCategory','r0')
  await page.locator('[data-form="editCategory"] input').fill('Audio')
  await page.locator('[data-form="editCategory"] button').click()
  await page.getByText('Catégorie · Audio').waitFor()
  await tap('close')
  await page.context().setOffline(true)
  await page.waitForSelector('#offline',{state:'visible'})
  await tap('star','r0')
  assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem('rt71-pending')).length),1)
  // Simuler le lendemain sans changer l’horloge du système ou du serveur.
  await page.clock.setFixedTime(new Date(Date.now()+86500000))
  await page.waitForFunction(()=>!localStorage.getItem('rt-demo'))
  await page.getByText('Reconnexion en cours',{exact:false}).first().waitFor()
  assert.equal(await page.evaluate(()=>localStorage.getItem('rt-demo')),null)
  assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem('rt71-pending')).length),1)
  await page.clock.setFixedTime(new Date())
  await page.context().setOffline(false)
  await page.waitForFunction(()=>!localStorage.getItem('rt71-pending'))
  await page.reload()
  await tap('go','repo')
  await page.locator('[data-action="star"][data-id="r0"]:not(.gold)').waitFor()
  const s=await (await page.request.get(origin+'/api/state',{headers})).json()
  assert.equal(s.repos[0].local,'v2.4.0')
  assert.equal(s.repos[0].category,'Audio')
  assert.equal(s.repos[0].star,false)
  // Vérifie le sélecteur avec le PC hors ligne, sans contourner l'interface tactile.
  await page.route('**/api/state',async route=>{
    const res=await route.fetch({headers:{...route.request().headers(),'if-none-match':''}})
    const s=await res.json()
    const p=s.repos.flatMap(r=>r.releases).find(p=>p.id==='p0')
    p.archives=[{file:'atlas.asi',asset:11,size:1.5},{file:'atlas.ini',asset:12,size:.001}]
    Object.assign(p,p.archives[0])
    s.jobs=[]
    s.commands=[]
    s.pc=false
    await route.fulfill({json:s})
  })
  let batch
  await page.route('**/api/action',route=>{
    const input=route.request().postDataJSON()
    if(input.kind!=='download')return route.continue()
    batch=input
    return route.fulfill({json:{message:'Transfert en attente'}})
  })
  await page.goto(origin+'/?selection=1#p/p0')
  await page.locator('dialog input[name=asset][value="12"]').tap()
  assert.equal(await page.locator('dialog input[name=asset]:checked').count(),2)
  assert.ok(await page.locator('dialog .assets').evaluate(el=>el.scrollWidth<=el.clientWidth+1))
  const download=page.locator('dialog [data-action=download]')
  assert.match(await download.textContent(),/attente/)
  await download.scrollIntoViewIfNeeded()
  await page.screenshot({path:'.local/mobile712-files.png'})
  await download.tap()
  await page.locator('dialog[open]').waitFor({state:'hidden'})
  assert.equal(batch.target,'p0')
  assert.deepEqual(batch.value,[11,12])
  assert.deepEqual(errors,[])
  console.log('Version manuelle, catégorie et modification hors connexion conservées après expiration du cache et réouverture')
}finally{
  await browser.close()
  service.close()
}

// Vérification complémentaire avec le routeur réel et deux profils éphémères.
await import('./paired72.mjs')
