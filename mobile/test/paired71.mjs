import {local} from '../dev.mjs'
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
  const child=spawn(process.env.PYTHON71||'python',['-B','test/paired71.py',String(port)],{windowsHide:true,stdio:['pipe','inherit','inherit']})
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
  assert.deepEqual(errors,[])
  console.log('Version manuelle, catégorie et modification hors connexion conservées après expiration du cache et réouverture')
}finally{
  await browser.close()
  service.close()
}
