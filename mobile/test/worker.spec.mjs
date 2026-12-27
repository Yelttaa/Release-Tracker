import {readFileSync} from 'node:fs'
import test from 'node:test'
import assert from 'node:assert/strict'
import {Miniflare} from 'miniflare'
import {randomBytes,randomUUID} from 'node:crypto'
import {chromium} from 'playwright'
import {hash} from '../connected.mjs'

test('Worker SQLite local • fermeture par défaut et appairage concurrent à usage unique',async t=>{
  const origin='https://tracker.example.invalid'
  const token=randomBytes(32).toString('base64url')
  const mf=new Miniflare({workers:[{config:{
    name:'relay',compatibilityDate:'2026-03-01',compatibilityFlags:['nodejs_compat'],
    manifest:{mainModule:'worker.js',modules:{'worker.js':{type:'esm',contents:readFileSync('.local/build/worker.js','utf8')}}},
    exports:{PrivateRelay:{type:'durable-object',storage:'sqlite'}},
    env:{RELAY:{type:'durable-object',worker:'relay',exportName:'PrivateRelay'},
      PUBLIC_ORIGIN:{type:'text',value:origin},PC_HASH:{type:'text',value:hash(token)}}
  }}]})
  t.after(()=>mf.dispose())
  const call=(path,data,cookie='',headers={})=>mf.dispatchFetch(origin+'/api/'+path,{
    method:data?'POST':'GET',headers:{'content-type':'application/json','x-rt-client':'mobile',origin,cookie,...headers},
    body:data?JSON.stringify(data):undefined})
  const sign=(fields)=>({...fields,stamp:Date.now(),nonce:randomUUID()})
  const pc=fields=>call('pc',sign(fields),'',{authorization:'Bearer '+token})
  assert.equal((await call('start',{})).status,401)
  assert.equal((await call('pc',sign({op:'pair'}))).status,403)
  const {pin}=await (await pc({op:'pair'})).json()
  assert.ok(pin)
  const attempts=await Promise.all([call('join',{pin}),call('join',{pin})])
  assert.deepEqual(attempts.map(r=>r.status).sort(),[200,403])
  const session=attempts.find(r=>r.ok).headers.get('set-cookie')
  assert.ok(['Secure','HttpOnly','SameSite=Strict','__Host-rt7='].every(v=>session.includes(v)))
  const cookie=session.split(';')[0]
  await pc({op:'poll',sources:[{repo:'sample/project',star:true}]})
  const resp=await call('state',null,cookie)
  const s=await resp.json()
  assert.equal(s.repos[0].star,true)
  assert.equal(s.live,true)
  assert.equal((await call('state',null,cookie,{'if-none-match':resp.headers.get('etag')})).status,304)
  for(const kind of ['pc','pair','publish','exec']){
    assert.equal((await call('action',sign({kind}),cookie)).status,403)
  }
  const action=sign({kind:'star',target:s.repos[0].id,value:false})
  assert.equal((await call('action',action,cookie,{origin:'https://other.invalid'})).status,403)
  assert.equal((await call('action',action,cookie)).status,200)
  assert.equal((await call('action',action,cookie)).status,409)
  const reply=await (await pc({op:'poll',sources:[{repo:'sample/project',star:true}]})).json()
  assert.equal(reply.sources[0].star,false)
  await call('action',sign({kind:'logout'}),cookie)
  assert.equal((await call('state',null,cookie)).status,401)
  const fresh=await (await pc({op:'pair'})).json()
  const browser=await chromium.launch({channel:'chrome'})
  try{
    const page=await browser.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true,serviceWorkers:'block'})
    page.setDefaultTimeout(5000)
    const errors=[]
    page.on('pageerror',()=>errors.push('JavaScript'))
    await page.route('**/*',async r=>{
      const req=r.request()
      const url=new URL(req.url())
      if(url.origin!==origin)return r.abort()
      if(url.pathname.startsWith('/api/')){
        const response=await mf.dispatchFetch(url.href,{method:req.method(),headers:await req.allHeaders(),body:req.postData()||undefined})
        const status=response.status
        return r.fulfill({status,headers:Object.fromEntries(response.headers),body:status===304?undefined:Buffer.from(await response.arrayBuffer())})
      }
      const file=url.pathname==='/'?'/index.html':url.pathname
      if(!/^\/[a-z0-9.-]+$/.test(file))return r.abort()
      return r.fulfill({path:'public'+file})
    })
    await page.goto(origin+'/#pair='+fresh.pin)
    await page.locator('nav [aria-current]').waitFor()
    assert.ok(!page.url().includes('pair='))
    await page.locator('nav [data-id=repo]').tap()
    await page.locator('.source').waitFor()
    await page.locator('[data-action=star]').tap()
    await page.locator('button.gold').waitFor()
    const result=await (await pc({op:'poll',sources:[]})).json()
    assert.equal(result.sources[0].star,true)
    await page.locator('nav [data-id=settings]').tap()
    assert.equal(await page.locator('[data-action=publish],[data-action=pc]').count(),0)
    await page.locator('[data-action=subscribe]').waitFor()
    await page.locator('[data-id=cache]').tap()
    await page.locator('[data-id=cache][aria-checked=true]').waitFor()
    await page.reload()
    await page.locator('[data-action=logout]').tap()
    await page.locator('[data-action=confirm]').tap()
    await page.locator('form[data-form=join]').waitFor()
    assert.equal(await page.evaluate(()=>localStorage.getItem('rt-demo')),null)
    assert.deepEqual(errors,[])
  }finally{await browser.close()}
})
