// Parcours du relais local couplé à WebKit. Les transferts et les fichiers sont fictifs.
import {webkit} from 'playwright'
import {DatabaseSync} from 'node:sqlite'
import {randomUUID} from 'node:crypto'
import {once} from 'node:events'
import {mkdtemp,rm} from 'node:fs/promises'
import {join} from 'node:path'
import {tmpdir} from 'node:os'
import assert from 'node:assert/strict'
import {local} from '../demos/dev.mjs'
import {initial} from '../demos/fixtures.mjs'

const tmp=await mkdtemp(join(tmpdir(),'rt-mobile-'))
const path=join(tmp,'test.sqlite')
const srv=local({hot:false,path})
const extensions=['asi','dll','zip','rar','7z','ini','json','xml','lua','luau','pak','txt']
const browser=await webkit.launch()
const config={viewport:{width:375,height:667},isMobile:true,hasTouch:true,serviceWorkers:'block',reducedMotion:'reduce'}
const errors=[]
async function open(origin){
  const page=await browser.newPage(config)
  page.setDefaultTimeout(5000)
  page.on('pageerror',e=>errors.push(e.name))
  await page.route('**/*',route=>route.request().url().startsWith(origin+'/')?route.continue():route.abort())
  await page.route('**/api/avatar/**',route=>route.abort())
  await page.goto(origin)
  return page
}
try{
  const data=initial(Date.now())
  const repo=data.repos[0]
  Object.assign(repo,{name:'Projet'+'Exemple'.repeat(12),avatar:123,tag:'v2.4.0-'+'test'.repeat(18)})
  const p=repo.releases[0]
  const archives=extensions.map((extension,i)=>({asset:i+1,file:'pack'+i.toString(16).repeat(100)+'.'+extension,size:2.5}))
  Object.assign(p,{...archives[0],archives,tag:repo.tag,read:true,original:'Tests de description. '.repeat(400)})
  for(let i=15;i<100;i++)data.repos.push({...repo,id:'r'+i,name:'Source'+i,slug:'source'+i,avatar:null,releases:[]})
  const db=new DatabaseSync(path)
  db.prepare('UPDATE snapshot SET body=? WHERE id=1').run(JSON.stringify(data))
  db.close()
  srv.listen(0,'127.0.0.1')
  await once(srv,'listening')
  const origin='http://127.0.0.1:'+srv.address().port
  const headers={'x-rt-client':'mobile',origin}
  const page=await open(origin)
  const tap=sel=>page.locator(sel).first().tap()
  const tab=id=>tap('nav [data-id="'+id+'"]')
  const close=()=>tap('dialog [data-action=close]')
  const fits=async()=>assert.ok(await page.evaluate(()=>{
    const root=document.querySelector('dialog[open]')||document.getElementById('phone')
    return [root,...root.querySelectorAll('.panel,.row,.file,.asset-state,.choices,.stack,.release-meta,.summary71>div')]
      .every(el=>el.clientWidth+1>=el.scrollWidth)
  }),'Aucun débordement horizontal')
  await tab('repo')
  assert.equal(await page.locator('.source').count(),100)
  await fits()
  await page.locator('#query').fill('Exemple')
  assert.equal(await page.locator('.source').count(),1)
  await page.locator('.source .avatar svg').waitFor()
  await page.waitForFunction(()=>!document.querySelector('.source .avatar img'))
  await tap('.source .profile')
  await fits()
  await close()
  await tab('bell')
  await tap('[data-action=detail][data-id=p0]')
  await tap('dialog summary')
  assert.equal(await page.locator('dialog .original').textContent(),p.original)
  await tap('dialog summary')
  assert.equal(await page.locator('dialog .assets input').count(),extensions.length)
  await fits()
  const first=page.locator('dialog .assets input').first()
  await first.uncheck()
  await tap('dialog [data-action=download]')
  await page.locator('#toast').filter({hasText:'Sélectionne'}).waitFor()
  for(const checkbox of await page.locator('dialog .assets input').all())await checkbox.check()
  const requests=[]
  page.on('request',req=>{
    if(req.url()===origin+'/api/action'&&req.postDataJSON().kind==='download')requests.push(req.postDataJSON().value)
  })
  await page.route('**/api/action',async route=>{
    await page.waitForTimeout(150)
    await route.continue()
  })
  await page.locator('dialog [data-action=download]').evaluate(el=>{el.click();el.click()})
  await page.locator('nav [data-id=download][aria-current]').waitFor()
  assert.deepEqual(requests,[archives.map(a=>a.asset)])
  await fits()
  const state=await (await page.request.get(origin+'/api/state',{headers})).json()
  const jobs=state.jobs.filter(j=>j.release===p.id)
  assert.equal(jobs.length,extensions.length)
  for(const j of jobs)assert.equal(j.fileOnly,!/\.(zip|7z|rar)$/.test(j.file))
  const asi=jobs.find(j=>j.file.endsWith('.asi'))
  await tap('[data-action=jobInfo][data-id="'+asi.id+'"]')
  assert.match(await page.locator('dialog').innerText(),/ASI/)
  assert.doesNotMatch(await page.locator('dialog').innerText(),/Extraction|Suppression de l.archive/)
  await close()
  await page.locator('.job').filter({hasText:'ASI vérifié'}).first().waitFor({timeout:15000})
  const snapshot=await (await page.request.get(origin+'/api/desktop',{headers})).json()
  const direct=snapshot.jobs.find(j=>j.id===asi.id)
  assert.ok(direct.fileOnly&&direct.verified&&!direct.extracted)
  const updated=snapshot.repos.find(r=>r.id===repo.id)
  assert.equal(updated.downloaded,p.tag)
  // Le premier fichier direct vérifié ne suffit pas pour déclarer le lot.
  assert.equal(updated.local,repo.local)
  let final=snapshot
  const until=Date.now()+95000
  while(Date.now()<until){
    const transfers=final.jobs.filter(j=>j.release===p.id)
    if(transfers.length===extensions.length&&transfers.every(j=>j.state==='done'&&j.verified&&(j.fileOnly||j.extracted)))break
    assert.equal(final.repos.find(r=>r.id===repo.id).local,repo.local)
    await page.waitForTimeout(1000)
    final=await (await page.request.get(origin+'/api/desktop',{headers})).json()
  }
  assert.equal(final.jobs.filter(j=>j.release===p.id&&j.state==='done'&&j.verified&&(j.fileOnly||j.extracted)).length,extensions.length)
  const complete=final.repos.find(r=>r.id===repo.id)
  assert.equal(complete.local,p.tag)
  assert.equal(complete.localOrigin,'download')
  await page.reload()
  await page.locator('.job').first().waitFor()
  assert.equal(await page.locator('.job').count(),extensions.length+1)
  console.log('WebKit · 100 dépôts, avatar absent, textes longs, '+extensions.length+' formats, double clic unique, réouverture')
  const second=await open(origin)
  const joinForm=second.locator('form[data-form=join]')
  await joinForm.waitFor()
  const issue=await page.request.post(origin+'/api/action',{headers,data:{kind:'pair',target:'',nonce:randomUUID(),stamp:Date.now()}})
  assert.equal(issue.status(),200)
  await joinForm.locator('input').fill((await issue.json()).pin)
  await joinForm.locator('button').tap()
  await second.locator('nav [data-id=repo]').tap()
  assert.equal(await second.locator('.source').count(),100)
  await second.close()
  console.log('WebKit · deuxième profil associé au relais local')
  await tab('bell')
  await page.locator('#source').selectOption('r3')
  await tab('repo')
  await tap('[data-action=repoInfo][data-id=r3]')
  await tap('dialog [data-action=follow]')
  await page.locator('dialog').waitFor({state:'hidden'})
  await tab('bell')
  assert.equal(await page.locator('#source').inputValue(),'')
  await page.locator('.publication').first().waitFor()
  console.log('WebKit · retrait pendant un filtre actif')
  await tab('repo')
  await tap('[data-action=repoInfo][data-id=r0]')
  await tap('dialog [data-action=editVersion]')
  await page.route('**/api/state',route=>route.fulfill({json:{...state,repos:[],jobs:[],commands:[],activity:[]}}))
  await page.evaluate(()=>window.dispatchEvent(new Event('online')))
  await page.getByText('Aucun dépôt à afficher').waitFor({state:'attached'})
  await tap('dialog [data-action=installed]')
  await page.locator('#toast').filter({hasText:'disponible'}).waitFor()
  await close()
  await fits()
  await tab('home')
  await fits()
  assert.deepEqual(errors,[])
  console.log('WebKit · catalogue vide')
}finally{
  await browser.close()
  await new Promise(resolve=>srv.close(resolve))
  await rm(tmp,{recursive:true,force:true})
}
