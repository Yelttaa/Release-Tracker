// WebKit mobile. Les encoches, le clavier et l'agrandissement du texte sont simulés.
// Aucune requête au relais réel, aucun dépôt personnel, aucun abonnement Web Push.
import {webkit} from 'playwright'
import {local} from '../demos/dev.mjs'
import {once} from 'node:events'
import {mkdir} from 'node:fs/promises'
import assert from 'node:assert/strict'

const capture=['avant','apres'].includes(process.env.RT_LAYOUT_CAPTURE)?process.env.RT_LAYOUT_CAPTURE:null
if(capture)await mkdir('.local/spectateur',{recursive:true})
const failures=new Set()
const browser=await webkit.launch()
async function inspect(width,height,scale,top,bottom){
  const srv=local({hot:false}).listen(0,'127.0.0.1')
  await once(srv,'listening')
  const origin='http://127.0.0.1:'+srv.address().port
  const side=width>height?59:0
  const page=await browser.newPage({viewport:{width,height},screen:{width,height},isMobile:true,hasTouch:true,
    serviceWorkers:'block',reducedMotion:'reduce',userAgent:'Mozilla/5.0 (iPhone) AppleWebKit/605.1.15 Mobile/15E148'})
  page.setDefaultTimeout(4500)
  const check=(ok,what)=>{if(!ok)failures.add(width+'×'+height+' '+scale+' '+what)}
  const shot=async label=>{
    if(capture)await page.screenshot({path:'.local/spectateur/mobile-'+capture+'-'+width+'-'+label+'.png'})
  }
  page.on('pageerror',()=>check(false,'exception JavaScript'))
  try{
    await page.addInitScript(()=>Object.defineProperty(navigator,'standalone',{value:true}))
    await page.route('**/style.css',async route=>{
      const response=await route.fetch()
      const body=(await response.text())
        .replace(/env\(safe-area-inset-(top|bottom|left|right)(?:,0px)?\)/g,(_,edge)=>({top,bottom,left:side,right:side}[edge]+'px'))
        .replace(/(font(?:-size)?:)(\d+)px/g,(_,key,size)=>key+(size*scale)+'px')
      await route.fulfill({response,body})
    })
    await page.goto(origin)
    await page.locator('header').waitFor()
    const tap=async(sel)=>page.locator(sel).first().tap()
    const tab=id=>tap('nav [data-id="'+id+'"]')
    const bounds=async name=>{
      const issues=await page.evaluate(()=>{
        const root=document.querySelector('dialog[open]')||document.querySelector('#phone')
        const issues=[]
        for(const el of [root,...root.querySelectorAll('header,.panel,.row,.choices,.stack,.summary71>div,.job,.file,.find,.timing,.release-meta,.sheet-head,.handle,.split,.notes,.asset-state,.hero button')]){
          if(el.clientWidth>0&&el.scrollWidth>el.clientWidth+1)issues.push(el.className||el.tagName)
        }
        for(const el of root.querySelectorAll('.sync71,#source,#pushMode,.round.control,.chip')){
          if(el.offsetHeight<44||el.offsetWidth<44)issues.push('touche '+(el.id||el.className))
        }
        if(root.id==='phone'){
          const filter=root.querySelector('#source')
          if(filter&&!filter.value){
            const ctx=document.createElement('canvas').getContext('2d')
            const style=getComputedStyle(filter)
            ctx.font=style.fontSize+' '+style.fontFamily
            const width=filter.clientWidth-parseFloat(style.paddingLeft)-parseFloat(style.paddingRight)
            if(ctx.measureText(filter.selectedOptions[0].textContent).width>width+1)issues.push('libellé filtre')
          }
          const nav=document.querySelector('nav')
          const old=root.scrollTop
          root.scrollTop=root.scrollHeight
          if(document.querySelector('#view').getBoundingClientRect().bottom>nav.getBoundingClientRect().top+1)issues.push('contenu sous la barre')
          root.scrollTop=old
          for(const el of nav.querySelectorAll('button')){
            if(el.clientWidth<44||el.clientHeight<44||el.scrollWidth>el.clientWidth+1)issues.push('onglet '+el.dataset.id)
          }
        }
        return issues
      })
      for(const issue of issues)check(false,name+' · '+issue)
    }
    for(const id of ['home','repo','bell','download','settings']){
      await tab(id)
      await bounds(id)
      if(scale>1&&[320,402].includes(width))await shot(id)
    }
    await tab('repo')
    await tap('[data-action=repoInfo][data-id=r0]')
    await bounds('fiche')
    await tap('dialog [data-action=editVersion]')
    await bounds('version')
    await page.locator('dialog input').focus()
    const visible=width>height?158:height-300
    const offset=width>height?84:0
    await page.evaluate(({visible,offset})=>{
      Object.defineProperties(visualViewport,{height:{value:visible,configurable:true},offsetTop:{value:offset,configurable:true}})
      visualViewport.dispatchEvent(new Event('resize'))
    },{visible,offset})
    await page.waitForTimeout(100)
    const form=await page.evaluate(()=>{
      const pos=sel=>document.querySelector(sel).getBoundingClientRect()
      const field=pos('dialog input')
      return {close:pos('.handle button').top,y:field.top,end:field.bottom,limit:pos('dialog').bottom,head:pos('.handle').bottom}
    })
    check(form.close>=offset-1&&form.y>=offset-1&&form.y>=form.head-1&&form.end<=visible+offset+1&&form.limit<=visible+offset+1,'clavier '+JSON.stringify(form))
    if(width===844||width===320&&scale>1)await shot('clavier')
    await page.evaluate(()=>{
      delete visualViewport.height
      delete visualViewport.offsetTop
      visualViewport.dispatchEvent(new Event('resize'))
    })
    await tap('dialog [data-action=close]')
    await tab('bell')
    await tap('[data-action=detail][data-id=p0]')
    await page.locator('dialog .release-meta').waitFor()
    await bounds('publication')
    await tap('dialog [data-action=close]')
    check(!await page.locator('dialog').isVisible(),'fermeture de fiche')
    if(width===844){
      await tab('repo')
      await tap('[data-action=add]')
      await page.locator('dialog input').fill('https://example.invalid/invalide')
      await tap('dialog form button')
      await page.waitForFunction(()=>document.querySelector('#toast').textContent.length>0)
      check(await page.locator('#toast').isVisible(),'erreur invisible en paysage')
      await shot('erreur')
      await page.touchscreen.tap(22,Math.round(height/2))
      check(!await page.locator('dialog').isVisible(),'fermeture latérale en paysage')
    }
    console.log('WebKit',width,height,'×',scale,'cinq onglets, fiches et clavier parcourus')
  }finally{await page.close();srv.close()}
}
try{
  for(const size of [[320,568,1,20,0],[320,568,1.4,20,0],[375,667,1,20,0],[402,874,1.4,62,34],[430,932,1,59,34],[844,390,1,0,21],[874,402,1.4,0,21]])await inspect(...size)
}finally{await browser.close()}
assert.deepEqual([...failures],[])
