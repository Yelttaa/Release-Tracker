// Base de démonstration en mémoire, aucun accès au profil de l’utilisateur.
import {webkit,chromium} from 'playwright'
import {once} from 'node:events'
import {mkdir} from 'node:fs/promises'
import {randomUUID} from 'node:crypto'
import assert from 'node:assert/strict'
import {local} from '../demos/dev.mjs'

const visible=process.env.RT_VISIBLE_73==='1'
const folder=visible?'.local/travail73':'.local'
await mkdir(folder,{recursive:true})
for(const engine of [webkit,chromium]){
const name=engine.name()
const options=engine===chromium?{channel:'chrome',args:['--window-size=480,1040']}:{}
const host=visible?await engine.launchServer({...options,headless:false,host:'127.0.0.1'}):null
const browser=host?await engine.connect(host.wsEndpoint(),{slowMo:130}):await engine.launch({...options,headless:true})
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
    const button=page.locator(root+'[data-action="'+action+'"]'+(id?'[data-id="'+id+'"]':'')).first()
    // tap() gère déjà le défilement et retrouve le bouton si l’ouverture
    // de la fiche vient de remplacer le nœud par sa version actualisée.
    await button.tap()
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
  const inspect=async step=>{
    const issues=await page.evaluate(()=>{
      const box=document.querySelector('dialog[open]')||document.getElementById('phone')
      return [...box.querySelectorAll('.panel,.preference,select,.handle,button.row,button.primary,.tags71')].filter(el=>{
        const rect=el.getBoundingClientRect()
        return rect.left<0||rect.right>innerWidth+1||el.scrollWidth>el.clientWidth+1||
          (el.matches('button,select')&&(rect.height<44||rect.width<44))
      }).map(el=>el.className||el.dataset.option)
    })
    assert.deepEqual(issues,[],step)
    if(visible)await page.waitForTimeout(800)
    await page.screenshot({path:folder+'/iphone73-'+name+'-'+step+'.png'})
  }
  await page.goto(origin+'/#settings')
  if(host)console.log(name+' local prêt',host.process().pid)
  await tap('downloadSettings','global')
  await inspect('reglages')
  await change('autoDownload','true')
  assert.equal((await desktop()).prefs.downloads73.autoDownload,true)
  await change('autoDownload','false')
  await change('cleanupHours','0.25')
  assert.equal((await desktop()).prefs.downloads73.cleanupHours,0.25)
  const quarter=page.locator('select[data-option="cleanupHours"] option[value="0.25"]')
  assert.equal(await quarter.count(),1)
  assert.equal(await quarter.textContent(),'Après 15 min')
  await tap('close')
  await tap('go','repo')
  await tap('repoInfo','r0')
  await inspect('versions')
  await tap('editVersion','r0')
  await tap('installed','h0')
  await tap('editVersion','r0')
  await page.locator('[data-form=editVersion] input').fill('v2.3.8 test+Été')
  await page.locator('[data-form=editVersion] button').tap()
  await page.locator('dialog strong').filter({hasText:'v2.3.8 test+Été'}).waitFor()
  assert.equal((await desktop()).repos[0].local,'v2.3.8 test+Été')
  await tap('editVersion','r0')
  await tap('installed','h0')
  await page.locator('[data-action=editVersion]').waitFor()
  assert.equal((await desktop()).repos[0].local,'v2.3.1')
  await tap('downloadSettings','r0')
  await inspect('fiche')
  assert.equal(await page.locator('select[data-option="cleanupHours"] option:checked').textContent(),'Global · après 15 min')
  await change('autoDownload','true')
  assert.equal((await desktop()).repos[0].downloads73.autoDownload,true)
  await change('autoDownload','')
  assert.equal((await desktop()).repos[0].downloads73?.autoDownload,undefined)
  await change('cleanupHours','48')
  assert.equal((await desktop()).repos[0].downloads73.cleanupHours,48)
  await change('cleanupHours','0.25')
  assert.equal((await desktop()).repos[0].downloads73.cleanupHours,0.25)
  assert.equal(await quarter.count(),1)
  await change('cleanupHours','0')
  assert.equal((await desktop()).repos[0].downloads73.cleanupHours,0)
  await change('cleanupHours','')
  await tap('close')
  await page.locator('#repo-filter').selectOption('extension')
  assert.equal(await page.locator('#results [data-action=repoInfo]').count(),1)
  await tap('repoInfo','r5')
  await inspect('type')
  await tap('downloadSettings','r5')
  await inspect('extension')
  assert.equal(await page.locator('select[data-option=cleanupHours]').count(),0)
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
  await page.locator('[data-action=downloadSettings][data-id=r5]').waitFor({state:'detached'})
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
  await pc(false)
  await page.goto(origin+'/?scenario=offline#p/p1')
  await page.getByText('Mettre en attente sur PC',{exact:true}).waitFor()
  await tap('download','p1')
  await page.locator('[data-action=withdraw]').waitFor()
  await inspect('attente')
  assert.equal((await desktop()).commands.filter(c=>c.kind==='download'&&c.target==='p1').length,1)
  await pc(true)
  await tap('pause')
  await tap('resume')
  await page.locator('[data-action=pause]').waitFor()
  await inspect('progression')
  await page.locator('.job').filter({hasText:'Prisme'}).filter({hasText:'Extraction terminée'}).waitFor({timeout:20000})
  const result=(await desktop()).repos[1]
  assert.equal(result.downloaded,'v1.8.0')
  assert.equal(result.local,result.downloaded)
  assert.equal(result.localOrigin,'download')
  await tap('go','repo')
  await tap('repoInfo','r1')
  await page.locator('dialog').filter({hasText:'Déclarée après téléchargement'}).waitFor()
  await inspect('declaration')
  await tap('detail','h1')
  await tap('installed','h1')
  await page.locator('[data-action=markDownloaded]').waitFor()
  assert.equal((await desktop()).repos[1].local,'v1.7.2')
  await tap('markDownloaded','r1')
  await page.locator('[data-action=markDownloaded]').waitFor({state:'detached'})
  assert.equal((await desktop()).repos[1].local,'v1.8.0')
  await tap('close')
  await tap('repoInfo','r8')
  await tap('sourceZip','r8')
  await page.locator('[data-action=sourceZip]').filter({hasText:'Archive seule · Oui'}).waitFor()
  await tap('detail','p8')
  await tap('download','p8')
  await page.locator('.job').filter({hasText:'Équinoxe'}).filter({hasText:'ZIP vérifié'}).waitFor({timeout:15000})
  const retained=(await desktop()).repos[8]
  assert.equal(retained.downloaded,'v0.9.4')
  assert.equal(retained.local,null)
  await tap('go','repo')
  await tap('repoInfo','r8')
  await inspect('archive-seule')
  await tap('downloadSettings','r8')
  await page.setViewportSize({width:320,height:568})
  await page.addStyleTag({content:'html {font-size: 122% !important}'})
  await inspect('compact')
  await page.setViewportSize({width:874,height:402})
  await inspect('paysage')
  assert.deepEqual(errors,[])
  console.log(name,'• versions, préférences, extension, fichiers, nettoyage, file hors ligne et déclaration après extraction')
}finally{server.close();await browser.close();await host?.close()}
}
