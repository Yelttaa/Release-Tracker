import {webkit} from 'playwright'
import {local} from '../demos/dev.mjs'
import {mkdir} from 'node:fs/promises'
import {once} from 'node:events'
import assert from 'node:assert/strict'
import {appVersion} from '../public/build.js'
import manifest from '../release73.json' with {type:'json'}

assert.match(appVersion,/^\d+\.\d+\.\d+$/)
assert.equal(appVersion.split('.').reduce((value,n)=>value*100+Number(n),0),manifest.build)

// Reproduire les deux hauteurs fournies par WebKit en mode installé avec zone de sécurité.
await mkdir('.local',{recursive:true})
let srv
const browser=await webkit.launch()
try{
  for(const [width,height,missing,top,bottom] of [[402,874,0,62,34],[402,874,62,62,34],[390,844,0,47,34],[375,667,0,20,0]]){
    srv=local({hot:false}).listen(0,'127.0.0.1')
    await once(srv,'listening')
    const page=await browser.newPage({viewport:{width,height:height-missing},screen:{width,height},
      hasTouch:true,isMobile:true,serviceWorkers:'block',reducedMotion:'reduce',
      userAgent:'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148'})
    page.setDefaultTimeout(4500)
    await page.addInitScript(()=>Object.defineProperty(navigator,'standalone',{value:true}))
    await page.route('**/style.css',async route=>{
      const response=await route.fetch()
      const body=(await response.text()).replace(/env\(safe-area-inset-bottom(?:,0px)?\)/g,bottom+'px')
        .replaceAll('env(safe-area-inset-top)',top+'px')
      await route.fulfill({response,body})
    })
    await page.goto('http://127.0.0.1:'+srv.address().port)
    await page.locator('header').waitFor()
    for(const id of ['home','repo','bell','download','settings']){
      const tab=page.locator('nav [data-id="'+id+'"]')
      // Le morceau masqué artificiellement n’est pas cliquable dans une fenêtre raccourcie.
      if(missing)await tab.evaluate(el=>el.click())
      else await tab.tap()
      await page.waitForSelector('nav [aria-current][data-id="'+id+'"]')
      if(id==='settings'){
        const version=page.locator('header .version')
        assert.equal(await version.innerText(),'Version '+appVersion)
        assert.ok(await version.evaluate(el=>{
          const rect=el.getBoundingClientRect()
          return rect.left>document.querySelector('h1').getBoundingClientRect().right&&
            rect.right<=innerWidth&&rect.top>=0&&rect.bottom<=innerHeight&&el.scrollWidth<=el.clientWidth+1
        }))
        assert.equal(await page.title(),'Release Tracker · V'+appVersion+' Unified')
      }
      if(id==='home')assert.ok((await page.locator('.foot').innerText()).startsWith('V'+appVersion+' Unified'))
      const metrics=await page.evaluate(()=>{
        const pane=document.querySelector('#phone')
        const nav=document.querySelector('nav')
        const rect=nav.getBoundingClientRect()
        const previous=pane.scrollTop
        pane.scrollTop=pane.scrollHeight
        const fixed=nav.getBoundingClientRect().top===rect.top
        pane.scrollTop=previous
        return {gap:screen.height-rect.bottom,space:rect.top-pane.getBoundingClientRect().bottom,fixed,
          taps:[...nav.querySelectorAll('button')].filter(el=>el.clientHeight>=44&&el.clientWidth>=44).length}
      })
      assert.deepEqual(metrics,{gap:Math.max(10,bottom-14),space:12,fixed:true,taps:5})
      if(!missing&&width===402)await page.screenshot({path:'.local/iphone-'+id+'.png'})
    }
    if(!missing){
      await page.route('**/api/state',async route=>{
        const response=await route.fetch()
        const data=await response.json()
        const repo={...data.repos[0],local:null}
        await route.fulfill({json:{...data,repos:[repo],monitor:'Quota GitHub temporairement atteint',last:0,activity:[]}})
      })
      await page.goto('http://127.0.0.1:'+srv.address().port+'/#home')
      await page.reload()
      await page.locator('.monitor').waitFor()
      assert.match(await page.locator('.tracked').innerText(),/1 dépôt suivi$/)
      assert.doesNotMatch(await page.locator('.updates').innerText(),/Tout est à jour/)
      assert.equal(await page.locator('.updates').getAttribute('data-action'),'tracked')
      // La vague décorative dépasse volontairement de 2 %. Vérifier les contrôles et les horaires.
      assert.ok(await page.locator('.hero').evaluate(el=>{
        const box=el.getBoundingClientRect()
        return [...el.querySelectorAll('button,.timing,.timing>span')].every(control=>{
          const rect=control.getBoundingClientRect()
          return rect.left>=box.left&&rect.right<=box.right&&control.scrollWidth<=control.clientWidth+1
        })
      }))
      if(width===402)await page.screenshot({path:'.local/iphone-quota.png'})
    }
    await page.close()
    srv.close()
    console.log('WebKit installé',width,height,'écart de viewport',missing,'✓ cinq onglets')
  }
}finally{await browser.close();if(srv?.listening)srv.close()}

// Scénarios autonomes, chacun avec son propre relais de démonstration local.
await import('./mobile-layout.mjs')
await import('./mobile-scenarios.mjs')
await import('./downloads-ui73.mjs')
await import('./translation-ui72.mjs')
