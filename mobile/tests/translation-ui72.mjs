// Relais SQLite en mémoire, WebKit isolé et réponses de file contrôlées sans service externe.
import {webkit} from 'playwright'
import {once} from 'node:events'
import {mkdir} from 'node:fs/promises'
import assert from 'node:assert/strict'
import {local} from '../demos/dev.mjs'

await mkdir('.local',{recursive:true})
const browser=await webkit.launch({headless:true})
const server=local({hot:false}).listen(0,'127.0.0.1')
await once(server,'listening')
const origin='http://127.0.0.1:'+server.address().port
try{
  const page=await browser.newPage({viewport:{width:402,height:874},hasTouch:true,isMobile:true,
    locale:'fr-FR',reducedMotion:'reduce',serviceWorkers:'block'})
  page.setDefaultTimeout(7500)
  const errors=[],actions=[]
  page.on('pageerror',err=>errors.push(err.name))
  await page.addInitScript(()=>Object.defineProperty(navigator,'standalone',{value:true}))
  // Le presse-papiers de la session Windows doit rester intact.
  await page.addInitScript(()=>Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>{window.copied=text}}}))
  await page.route('**/*',route=>route.request().url().startsWith(origin+'/')?route.continue():route.abort())
  let status=''
  await page.route('**/api/state',async route=>{
    if(!status)return route.continue()
    const headers=route.request().headers()
    delete headers['if-none-match']
    const response=await route.fetch({headers})
    const data=await response.json()
    const p=data.repos[0].releases[0]
    Object.assign(p,{aiState:status,aiKind:'summary',aiPosition:3,aiRevision:status==='ready'?8:7,
      original:'Keep demo.ini. '.repeat(1800),notes:[],summaryNotes:null,fullNotes:null})
    if(status==='ready')p.notes=[['Avertissements','Conservez demo.ini.']]
    data.pc=false
    await route.fulfill({response,json:data,headers:{'content-type':'application/json','etag':'"demo-'+status+'"'}})
  })
  await page.route('**/api/notes',async route=>{
    if(!status)return route.continue()
    const response=await route.fetch()
    const p=await response.json()
    Object.assign(p,{aiState:status,aiKind:'summary',aiRevision:status==='ready'?8:7,
      original:'Keep demo.ini. '.repeat(1800),notes:[],summaryNotes:null,fullNotes:null})
    if(status==='ready')p.notes=[['Avertissements','Conservez demo.ini.']]
    await route.fulfill({response,json:p})
  })
  page.on('request',req=>{
    if(req.url()===origin+'/api/action'&&req.postDataJSON().kind==='translationRequest')actions.push(req.postDataJSON().value)
  })
  const tap=async(action,id)=>{
    const root=await page.locator('dialog[open]').count()?'dialog ':''
    await page.locator(root+'[data-action="'+action+'"]'+(id?'[data-id="'+id+'"]':'')).first().tap()
  }
  const inspect=async name=>{
    const issues=await page.evaluate(()=>[...document.querySelectorAll('dialog[open],dialog button,dialog select,dialog .panel,dialog .notes,dialog .row')].filter(el=>{
      const rect=el.getBoundingClientRect()
      return rect.width>0&&(rect.left<0||rect.right>innerWidth+1||el.scrollWidth>el.clientWidth+1||
        el.matches('button,select')&&(rect.height<44||rect.width<44))
    }).map(el=>el.className||el.tagName))
    await page.screenshot({path:'.local/iphone72-traduction-'+name+'.png'})
    assert.deepEqual(issues,[],name)
  }
  const state=async()=>await (await page.request.get(origin+'/api/state',{headers:{origin,'x-rt-client':'mobile'}})).json()
  await page.goto(origin+'/#settings')
  await tap('translationSettings','global')
  await inspect('reglages')
  await page.locator('select[name=detail]').selectOption('long')
  await page.locator('input[name=summaryAt]').fill('900')
  await page.locator('form[data-form=translation] button.primary').tap()
  await page.locator('#toast').filter({hasText:'doit dépasser'}).waitFor()
  await page.locator('input[name=summaryAt]').fill('6500')
  await page.locator('input[name=keepOriginal]').uncheck()
  await page.locator('form[data-form=translation] button.primary').tap()
  await page.locator('dialog[open]').waitFor({state:'detached'})
  assert.equal((await state()).translationPrefs.summaryAt,6500)
  assert.equal(await page.evaluate(()=>JSON.parse(localStorage['rt-demo']).repos[0].releases[0].original),undefined)
  await tap('go','repo')
  await tap('repoInfo','r0')
  await tap('translationSettings','r0')
  await page.locator('select[name=mode]').selectOption('summary')
  await page.locator('form[data-form=translation] button.primary').tap()
  await page.locator('select[data-repo-type]').waitFor()
  assert.equal((await state()).repos[0].translationPrefs.mode,'summary')
  await tap('translationSettings','r0')
  await tap('inheritTranslation')
  await page.locator('select[data-repo-type]').waitFor()
  assert.equal((await state()).repos[0].translationPrefs,undefined)
  await tap('detail','p0')
  await page.locator('dialog [data-view=summary]').evaluate(el=>{el.click();el.click()})
  await page.getByText('Résumé intelligent IA',{exact:true}).waitFor()
  assert.deepEqual(actions,['summary'])
  await inspect('resume')
  await page.locator('dialog [data-view=full]').tap()
  await page.locator('.translationHead strong').filter({hasText:'Traduction intégrale'}).waitFor()
  assert.deepEqual(actions,['summary'])
  await tap('copyTranslation')
  const copied=await page.evaluate(()=>window.copied)
  assert.match(copied,/Installation[\s\S]*Fermez la version précédente/)
  assert.doesNotMatch(copied,/Multiple profiles/)
  await page.locator('details summary').tap()
  assert.match(await page.locator('dialog .original').innerText(),/Multiple profiles/)
  await tap('close')
  await tap('go','settings')
  await tap('diag')
  await page.getByText('Moteur de traduction',{exact:true}).scrollIntoViewIfNeeded()
  await inspect('diagnostic')
  await page.goto(origin+'/?scenario=retry#p/p1')
  await page.locator('[data-action=retryTranslation]').evaluate(el=>{el.click();el.click()})
  await page.locator('[data-action=retryTranslation]:disabled').waitFor()
  assert.deepEqual(actions,['summary','retry'])
  status='queued'
  await page.goto(origin+'/?scenario=notes#p/p0')
  await page.locator('dialog [data-ai-status]').filter({hasText:'position 3'}).waitFor()
  await inspect('attente')
  await page.locator('dialog details summary').tap()
  await page.locator('dialog .original').waitFor()
  status='ready'
  await page.locator('dialog .notes').filter({hasText:'Conservez demo.ini.'}).waitFor()
  assert.equal(await page.locator('dialog .original').textContent(),'Keep demo.ini. '.repeat(1800))
  assert.deepEqual(actions,['summary','retry'])
  await page.setViewportSize({width:320,height:568})
  await page.addStyleTag({content:'html {font-size: 130% !important}'})
  await inspect('compact')
  assert.deepEqual(errors,[])
  console.log('WebKit • préférences, cache, demandes uniques, détail actualisé sans PC et notes longues')
}finally{server.close();await browser.close()}
