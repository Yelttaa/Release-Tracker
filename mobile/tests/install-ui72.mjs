// Base de démonstration en mémoire, PWA sans fenêtre, aucun accès au profil de l’utilisateur.
import {webkit} from 'playwright'
import {once} from 'node:events'
import {mkdir} from 'node:fs/promises'
import {randomUUID} from 'node:crypto'
import assert from 'node:assert/strict'
import {local} from '../demos/dev.mjs'

await mkdir('.local',{recursive:true})
const browser=await webkit.launch({headless:true})
const server=local({hot:false}).listen(0,'127.0.0.1')
await once(server,'listening')
const origin='http://127.0.0.1:'+server.address().port
const headers={origin,'x-rt-client':'mobile'}
try{
  const page=await browser.newPage({viewport:{width:402,height:874},hasTouch:true,isMobile:true,
    locale:'fr-FR',reducedMotion:'reduce',serviceWorkers:'block'})
  page.setDefaultTimeout(7500)
  const errors=[]
  page.on('pageerror',err=>errors.push(err.name))
  await page.addInitScript(()=>Object.defineProperty(navigator,'standalone',{value:true}))
  await page.route('**/*',route=>route.request().url().startsWith(origin+'/')?route.continue():route.abort())
  const tap=async(action,id)=>{
    const root=await page.locator('dialog[open]').count()?'dialog ':''
    await page.locator(root+'[data-action="'+action+'"]'+(id?'[data-id="'+id+'"]':'')).first().tap()
  }
  const change=async(field,value)=>{
    const settled=page.waitForResponse(r=>r.url()===origin+'/api/state'&&r.status()===200)
    await page.locator('select[data-option="'+field+'"]').selectOption(value)
    await settled
    await page.waitForFunction(([key,val])=>document.querySelector('[data-option="'+key+'"]')?.value===val&&
      !document.querySelector('[data-option="'+key+'"]').disabled,[field,value])
  }
  const desktop=async()=>await (await page.request.get(origin+'/api/desktop',{headers})).json()
  const pc=async value=>assert.ok((await page.request.post(origin+'/api/action',{headers,data:{
    kind:'pc',target:'',value,stamp:Date.now(),nonce:randomUUID()}})).ok())
  const inspect=async name=>{
    const issues=await page.evaluate(()=>{
      const box=document.querySelector('dialog[open]')||document.getElementById('phone')
      return [...box.querySelectorAll('.panel,.installOption,select[data-option],.installState,.installLink,.handle,button.row')].filter(el=>{
        const rect=el.getBoundingClientRect()
        return rect.left<0||rect.right>innerWidth+1||el.scrollWidth>el.clientWidth+1||
          (el.matches('button,select')&&(rect.height<44||rect.width<44))
      }).map(el=>el.className||el.dataset.option)
    })
    assert.deepEqual(issues,[],name)
    await page.screenshot({path:'.local/iphone72-'+name+'.png'})
  }
  await page.goto(origin+'/#settings')
  await tap('installation','global')
  await inspect('reglages')
  await change('autoDownload','true')
  assert.equal((await desktop()).prefs.install72.autoDownload,true)
  await tap('close')
  await tap('go','repo')
  await tap('repoInfo','r0')
  await tap('installation','r0')
  await inspect('fiche')
  await page.locator('.installGuide').filter({hasText:'Fermez la version précédente'}).waitFor()
  assert.equal(await page.locator('[data-action=policy]').count(),0)
  await change('method','plugins')
  await change('autoDownload','false')
  assert.equal((await desktop()).repos[0].install72.method,'plugins')
  assert.equal((await desktop()).repos[0].install72.autoDownload,false)
  await change('autoDownload','')
  assert.equal((await desktop()).repos[0].install72.autoDownload,undefined)
  await change('cleanupHours','0')
  assert.equal((await desktop()).repos[0].install72.cleanupHours,0)
  await page.locator('select[data-option=cleanupHours]').selectOption('custom')
  await page.locator('[data-form=delay] input').fill('37')
  await page.locator('[data-form=delay] button').tap()
  await page.locator('select[data-option=cleanupHours] option[value="37"]').waitFor({state:'attached'})
  assert.equal((await desktop()).repos[0].install72.cleanupHours,37)
  await change('cleanupHours','')
  await tap('close')
  await page.locator('#repo-filter').selectOption('extension')
  assert.equal(await page.locator('#results [data-action=repoInfo]').count(),1)
  await tap('repoInfo','r5')
  await inspect('type')
  await tap('installation','r5')
  await inspect('extension')
  assert.equal(await page.locator('select[data-option=method]').count(),0)
  await tap('repoInfo','r5')
  await tap('detail','p5')
  await tap('roles','p5')
  await inspect('roles')
  const roles=page.locator('[data-asset-name]')
  await roles.nth(0).selectOption('variant')
  await roles.nth(1).selectOption('primary')
  await roles.nth(2).selectOption('ignore')
  await page.locator('[data-form=roles] button.primary').tap()
  await page.locator('input[name=asset][value="506"]:checked').waitFor()
  assert.deepEqual((await desktop()).repos[5].assetPolicy.selected,['rivage-firefox.zip'])
  await tap('close')
  await tap('repoInfo','r5')
  await page.locator('select[data-repo-type]').selectOption('watch')
  await page.locator('[data-action=installation][data-id=r5]').waitFor({state:'detached'})
  assert.equal((await desktop()).repos[5].repoType,'watch')
  await tap('detail','p5')
  assert.equal(await page.locator('dialog [data-action=download]').count(),0)
  await tap('close')
  await tap('go','download')
  await inspect('transferts')
  const until=(await desktop()).jobs[0].cleanupAt
  await tap('delayFolder','t0')
  await page.locator('[data-cleanup="'+(until+86400000)+'"]').waitFor()
  await tap('keepFolder','t0')
  await page.getByText('Dossier conservé sur le PC').waitFor()
  assert.equal((await desktop()).jobs[0].cleanupAt,0)
  await tap('installation','r3')
  await inspect('conflit')
  assert.match(await page.locator('.installGuide').innerText(),/Conservez votre dossier de cartes/)
  assert.equal(await page.locator('[data-action=installRequest]').count(),0)
  assert.ok(await page.locator('[data-option=method] option[value=custom]').isDisabled())
  await tap('close')
  await pc(false)
  // Nouvelle navigation, sans course entre hashchange et le rechargement de la PWA.
  await page.goto(origin+'/?scenario=offline#i/r2')
  await page.locator('[data-action=installRequest]').waitFor()
  page.once('dialog',dialog=>dialog.accept())
  await tap('installRequest')
  await page.locator('.installState').filter({hasText:'PC hors ligne'}).waitFor()
  assert.equal((await desktop()).installRequests.length,1)
  await inspect('attente')
  await tap('cancelInstall','r2')
  await page.locator('[data-action=installRequest]').waitFor()
  assert.equal((await desktop()).installRequests.length,0)
  page.once('dialog',dialog=>dialog.accept())
  await tap('installRequest')
  await page.locator('.installState').filter({hasText:'PC hors ligne'}).waitFor()
  await pc(true)
  await page.locator('.installState progress').waitFor()
  await inspect('progression')
  await page.locator('.installState').filter({hasText:'Installé et vérifié'}).waitFor()
  assert.equal((await desktop()).repos[2].verifiedTag,'v3.2.0')
  assert.deepEqual((await desktop()).installRequests,[])
  await page.setViewportSize({width:320,height:568})
  await page.addStyleTag({content:'html {font-size: 122% !important}'})
  await inspect('compact')
  await page.setViewportSize({width:874,height:402})
  await inspect('paysage')
  assert.deepEqual(errors,[])
  console.log('WebKit • préférences héritées, conflits, demande hors ligne, installation simulée et synchronisation Qt')
}finally{server.close();await browser.close()}
