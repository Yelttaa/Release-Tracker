// Véritables routes du relais et clients Qt / WebKit, uniquement en boucle locale.
// État volatil, deux profils isolés et identifiants générés à chaque exécution.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {randomBytes,randomUUID} from 'node:crypto'
import {once} from 'node:events'
import {mkdirSync,readFileSync} from 'node:fs'
import {createServer} from 'node:http'
import {createInterface} from 'node:readline'
import {webkit} from 'playwright'
import {initial,route,decode,hash} from '../connected.mjs'

mkdirSync('.local',{recursive:true})
const credential=randomBytes(32).toString('base64url')
const env={PC_HASH:hash(credential)}
let db=initial(Date.now()),origin
const pc=fields=>route(db,{path:'/api/pc',auth:'Bearer '+credential,
  body:{stamp:Date.now(),nonce:randomUUID(),...fields}},env,Date.now())
pc({op:'poll',downloads73:true,sources:[{repo:'demo/atelier',bootstrap:[{
  id:9,tag_name:'v2',body:'Plugin LMB de démonstration',published_at:new Date(Date.now()-60000).toISOString(),
  assets:[{id:117,name:'exemple.asi',size:200}]}]}]})
const {pin}=pc({op:'pair'})
const repo=db.s.repos[0].id
const types={html:'text/html',css:'text/css',js:'text/javascript',svg:'image/svg+xml',webmanifest:'application/manifest+json',png:'image/png'}
const service=createServer(async(req,res)=>{
  try{
    if(req.headers.host!==new URL(origin).host){res.writeHead(400);return res.end()}
    if(!req.url.startsWith('/api/')){
      const path=req.url==='/'?'/index.html':req.url
      const type=types[path.split('.').at(-1)]
      if(!type||!/^\/[a-z0-9.-]+$/.test(path)){res.writeHead(404);return res.end()}
      res.writeHead(200,{'content-type':type+'; charset=utf-8'})
      return res.end(readFileSync('public'+path))
    }
    const headers={...req.headers}
    // Le préfixe __Host- est réservé au HTTPS. Seul le transport de ce test
    // emploie un nom de cookie distinct sur le port HTTP éphémère de loopback.
    if(headers.cookie)headers.cookie=headers.cookie.replace(/^rt72Test=/,'__Host-rt7=')
    const data=await decode(new Request(origin+req.url,{method:req.method,headers,
      body:req.method==='POST'?req:undefined,duplex:'half'}),origin)
    const working=structuredClone(db)
    const {cookie,...answer}=route(working,data,env,Date.now())
    db=working
    if(cookie)res.setHeader('Set-Cookie','rt72Test='+cookie+'; Path=/api; SameSite=Strict; HttpOnly')
    res.writeHead(200,{'content-type':'application/json','cache-control':'no-store'})
    res.end(JSON.stringify(answer))
  }catch(err){
    if(!res.headersSent)res.writeHead(err.status||500,{'content-type':'application/json'})
    res.end('{"error":"Requête de test refusée"}')
  }
})
service.listen(0,'127.0.0.1')
await once(service,'listening')
const port=service.address().port
origin='http://127.0.0.1:'+port
let browser,child,done
try{
  browser=await webkit.launch({headless:true})
  const page=await browser.newPage({viewport:{width:402,height:874},hasTouch:true,isMobile:true,
    locale:'fr-FR',reducedMotion:'reduce',serviceWorkers:'block'})
  page.setDefaultTimeout(12500)
  const errors=[]
  page.on('pageerror',err=>errors.push(err.name))
  await page.addInitScript(()=>Object.defineProperty(navigator,'standalone',{value:true}))
  await page.route('**/*',r=>r.request().url().startsWith(origin+'/')?r.continue():r.abort())
  const joined=await page.request.post(origin+'/api/join',{headers:{origin,'x-rt-client':'mobile'},data:{pin}})
  assert.equal(joined.status(),200)
  child=spawn(process.env.PYTHON71||'python',['-B','tests/paired72.py',String(port)],
    {windowsHide:true,stdio:['pipe','pipe','inherit']})
  done=once(child,'close')
  const lines=createInterface({input:child.stdout})[Symbol.asyncIterator]()
  child.stdin.write(credential+'\n')
  async function windows(step){
    child.stdin.write(step+'\n')
    let timer
    try{
      const answer=await Promise.race([lines.next(),new Promise((_,reject)=>{
        timer=setTimeout(()=>reject(new Error('Délai du contrôle Qt dépassé')),25000)
      })])
      assert.ok(answer.value==='ok-'+step,'Étape Qt non validée · '+step)
    }finally{clearTimeout(timer)}
  }
  const tap=async(action,id)=>{
    const root=await page.locator('dialog[open]').count()?'dialog ':''
    await page.locator(root+'[data-action="'+action+'"]'+(id?'[data-id="'+id+'"]':'')).first().tap()
  }
  const form=page.locator('form[data-form=translation]')
  const field=k=>form.locator('[name='+k+']')
  const check=async(simple,summary,detail)=>{
    await page.waitForFunction(([num1,num2,level])=>{
      const f=document.querySelector('[data-form=translation]')
      return f&&f.elements.simpleAt.value===String(num1)&&f.elements.summaryAt.value===String(num2)&&f.elements.detail.value===level
    },[simple,summary,detail])
  }
  const save=async(simple,summary)=>{
    await field('simpleAt').fill(String(simple))
    await field('summaryAt').fill(String(summary))
    await field('detail').selectOption('long')
    await form.locator('button.primary').tap()
    await form.waitFor({state:'detached'})
  }
  const cleanup=page.locator('[data-option=cleanupHours]')
  const changeDownload=async(field,value)=>{
    const option=page.locator('[data-option="'+field+'"]')
    const saved=page.waitForResponse(r=>r.url()===origin+'/api/action'&&r.status()===200)
    await option.selectOption(value)
    await saved
    await page.waitForFunction(([key,val])=>{
      const el=document.querySelector('[data-option="'+key+'"]')
      return el&&!el.disabled&&el.value===val
    },[field,value])
  }
  const cleanupValue=async (value,choice)=>page.waitForFunction(([delay,override])=>
    document.querySelector('[data-option=cleanupHours]')?.value===delay&&
    document.querySelector('[data-option=openFolder]')?.value===override,[value,choice])
  await page.goto(origin+'/#settings')
  await tap('translationSettings','global')
  await check(1500,3000,'balanced')
  await windows('initial')
  await save(1200,3400)
  await tap('go','repo')
  await tap('repoInfo',repo)
  await tap('translationSettings',repo)
  await check(1200,3400,'long')
  await save(1400,4300)
  await tap('downloadSettings',repo)
  await changeDownload('openFolder','false')
  await changeDownload('cleanupHours','48')
  assert.deepEqual(db.s.repos[0].downloads73,{openFolder:false,cleanupHours:48})
  await tap('repoInfo',repo)
  await tap('translationSettings',repo)
  await check(1400,4300,'long')
  await windows('edit')
  await check(1700,5300,'short')
  await page.screenshot({path:'.local/iphone72-paired-translation.png'})
  await tap('close')
  await tap('repoInfo',repo)
  await tap('downloadSettings',repo)
  await cleanupValue('0','true')
  await cleanup.scrollIntoViewIfNeeded()
  await page.screenshot({path:'.local/iphone72-paired-downloads.png'})
  await tap('repoInfo',repo)
  await tap('translationSettings',repo)
  await field('summaryAt').fill('6200')
  await page.context().setOffline(true)
  await page.locator('#offline').waitFor({state:'visible'})
  await windows('reset')
  assert.equal(await field('summaryAt').inputValue(),'6200')
  assert.ok(await form.locator('button.primary').isDisabled())
  await page.context().setOffline(false)
  await page.locator('#offline').waitFor({state:'hidden'})
  await form.locator('[data-action=reloadTranslation]').waitFor()
  assert.equal(await field('summaryAt').inputValue(),'6200')
  assert.ok(await form.locator('button.primary').isDisabled())
  await page.screenshot({path:'.local/iphone72-paired-conflict.png'})
  await tap('reloadTranslation')
  await check(1500,3000,'balanced')
  await page.reload()
  await tap('go','repo')
  await tap('repoInfo',repo)
  await tap('downloadSettings',repo)
  await cleanupValue('','')
  assert.deepEqual(db.s.repos[0].downloads73??{},{})
  await windows('verify')
  // Le client de transfert est arrêté. Les deux vues utilisent le vrai relais local.
  db.s.seen=Date.now()-90000
  await page.goto('about:blank')
  await page.goto(origin+'/#p/gh-9')
  const pending=page.locator('.request [data-action=withdraw]')
  await page.getByText('Mettre en attente sur PC',{exact:true}).waitFor()
  const [submitted]=await Promise.all([
    page.waitForRequest(r=>r.url()===origin+'/api/action'&&r.postDataJSON().kind==='download'),
    tap('download','gh-9')
  ])
  assert.equal(submitted.postDataJSON().value,117)
  await pending.waitFor()
  await page.getByText('En attente de connexion du PC',{exact:true}).waitFor()
  const first=db.s.commands[0].id
  await windows('withdraw')
  await pending.waitFor({state:'detached'})
  assert.deepEqual(db.s.commands,[])
  await windows('request')
  await pending.waitFor()
  assert.notEqual(db.s.commands[0].id,first)
  await tap('withdrawAll')
  await page.getByRole('button',{name:'Confirmer l’annulation'}).tap()
  await pending.waitFor({state:'detached'})
  await windows('empty')
  assert.equal(pc({op:'poll',downloads73:true}).command,null)
  console.log('Demandes entre WebKit et Qt • annulations synchronisées dans les deux sens et aucune remise au réveil')
  child.stdin.end()
  assert.equal((await done)[0],0)
  assert.equal(db.devices.length,1)
  assert.deepEqual(errors,[])
  console.log('V7.3 • Qt et WebKit associés au relais local, seuils 1 500 / 3 000, dérogations, nettoyage, conflit et reconnexion validés')
}finally{
  if(child&&child.exitCode===null){child.stdin.end();await done}
  await browser?.close()
  service.close()
}
