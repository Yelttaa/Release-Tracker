// Parcours du téléphone sur le relais local en mémoire, sans notification réelle.
import {webkit,chromium} from 'playwright'
import {once} from 'node:events'
import {randomUUID} from 'node:crypto'
import assert from 'node:assert/strict'
import {local} from '../demos/dev.mjs'

for(const engine of [webkit,chromium]){
  const browser=await engine.launch(engine===chromium?{channel:'chrome'}:{})
  const server=local({hot:false}).listen(0,'127.0.0.1')
  try{
    await once(server,'listening')
    const origin='http://127.0.0.1:'+server.address().port
    const page=await browser.newPage({viewport:{width:375,height:667},hasTouch:true,isMobile:true,
      locale:'fr-FR',reducedMotion:'reduce',serviceWorkers:'block'})
    page.setDefaultTimeout(7500)
    const errors=[]
    page.on('pageerror',err=>errors.push(err.name))
    await page.route('**/*',r=>r.request().url().startsWith(origin+'/')?r.continue():r.abort())
    const headers={origin,'x-rt-client':'mobile'}
    const send=async(kind,target,value)=>assert.ok((await page.request.post(origin+'/api/action',{
      headers,data:{kind,target,value,nonce:randomUUID(),stamp:Date.now()}
    })).ok())
    const queue=async()=> (await (await page.request.get(origin+'/api/state',{headers})).json()).commands
    const capture=async step=>{
      if(process.env.RT_CAPTURE_QUEUE==='1')await page.screenshot({path:'.local/queue-'+engine.name()+'-'+step+'.png'})
    }
    await page.goto(origin+'/#download')
    await page.locator('header').waitFor()
    await send('pc','',false)
    await send('download','p0')
    await send('download','p1')
    await page.reload()
    const withdraw=page.locator('.request [data-action=withdraw]')
    await withdraw.nth(1).waitFor()
    await page.getByText('En attente de connexion du PC',{exact:true}).waitFor()
    assert.match(await page.locator('.request').first().textContent(),/Demandé le \d\d\/\d\d\/\d{4} à \d\d:\d\d/)
    assert.equal(await page.locator('.request').evaluateAll(rows=>rows.every(r=>r.scrollWidth<=r.clientWidth+1&&r.querySelector('button').offsetWidth>=44)),true)
    const all=page.getByRole('button',{name:'Annuler toutes les demandes'})
    await capture('attente')
    await all.tap()
    await capture('confirmation')
    await page.getByRole('button',{name:'Conserver les demandes'}).tap()
    assert.equal((await queue()).length,2)
    await withdraw.first().tap()
    await withdraw.nth(1).waitFor({state:'detached'})
    assert.deepEqual((await queue()).map(c=>c.target),['p1'])
    await all.tap()
    await send('download','p3')
    // Changement synchronisé pendant que la boîte de confirmation reste ouverte.
    await withdraw.nth(1).waitFor()
    await page.getByRole('button',{name:'Confirmer l’annulation'}).tap()
    await withdraw.nth(1).waitFor({state:'detached'})
    assert.deepEqual((await queue()).map(c=>c.target),['p3'])
    await send('pc','',true)
    await all.waitFor({state:'detached'})
    await page.locator('.job').filter({hasText:'Atlas'}).waitFor()
    // Reproduire une publication retirée sans déclencher de nouveau téléchargement.
    const example=await (await page.request.get(origin+'/api/state',{headers})).json()
    const [missing,previous]=example.repos[0].releases
    missing.withdrawn=true
    Object.assign(previous,{file:'ancienne.zip',size:3})
    example.jobs=[{id:'offline',state:'error',issue:'unavailable',release:missing.id,tag:missing.tag,
      file:missing.file,error:'Fichier indisponible',at:Date.now(),requestedAt:Date.now()-86400000}]
    await page.route(origin+'/api/state',route=>route.fulfill({json:example}))
    await page.reload()
    await page.getByRole('button',{name:'Choisir une autre version'}).tap()
    await page.locator('dialog [data-action=detail][data-id=h0]').tap()
    await page.getByText('ancienne.zip',{exact:true}).waitFor()
    await page.locator('dialog [data-action=download]').waitFor()
    assert.deepEqual(await queue(),[])
    assert.deepEqual(errors,[])
    console.log(engine.name(),'· retrait individuel, confirmation limitée, retour du PC et choix de remplacement validés')
  }finally{
    await browser.close()
    server.close()
  }
}
