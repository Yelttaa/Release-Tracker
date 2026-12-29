import {createServer} from 'node:http'
import {readFileSync, readdirSync, watch, mkdirSync} from 'node:fs'
import {extname,join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {execFileSync} from 'node:child_process'
import {randomUUID} from 'node:crypto'
import {demoGateway} from './push.mjs'
import {api,relay} from './relay.mjs'

const defaultRoot=fileURLToPath(new URL('../public/',import.meta.url))
const types={'.html':'text/html','.js':'text/javascript','.css':'text/css','.svg':'image/svg+xml','.png':'image/png','.webmanifest':'application/manifest+json'}
function build(root) {
  const bundle=new Map()
  for (const name of readdirSync(root)) {
    const type=types[extname(name)]
    if(!type || !/^[a-z0-9.-]+$/.test(name)) continue
    const bytes=readFileSync(join(root,name))
    if(name.endsWith('.js')) execFileSync(process.execPath,['--check',join(root,name)],{stdio:'pipe',windowsHide:true})
    if(name.endsWith('.webmanifest')) JSON.parse(bytes.toString())
    bundle.set('/'+name,{type,bytes})
  }
  for(const name of ['index.html','app.js','ui.js','pages.js','art.js','style.css','app.webmanifest','sw.js','downloads73.js','downloads-view.js','translation-view.js','logo.svg','apple.png','192.png','512.png']){
    if(!bundle.get('/'+name)?.bytes.length)throw Error('Fichier manquant ou vide')
  }
  return bundle
}
export function local({hot=true,path,root=defaultRoot}={}) {
  let bundle=build(root), revision=randomUUID(),timer
  const service=relay(path,Date.now,demoGateway())
  const heartbeat=setInterval(service.advance,1000)
  let screen=null,seen=0
  const watcher=hot && watch(root,()=>{
    clearTimeout(timer)
    timer=setTimeout(()=>{
      try {bundle=build(root);revision=randomUUID()}
      catch {console.warn('Modification invalide. Dernière version conservée.')}
    },270)
  })
  const server=createServer(async(req,res)=>{
    const origin='http://127.0.0.1:'+server.address().port
    res.setHeader('Cache-Control','no-store')
    res.setHeader('Content-Security-Policy',"default-src 'self'; base-uri 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'; form-action 'self'; connect-src 'self'; img-src 'self' data:")
    res.setHeader('Referrer-Policy','no-referrer')
    res.setHeader('X-Content-Type-Options','nosniff')
    res.setHeader('Cross-Origin-Resource-Policy','same-origin')
    res.setHeader('Permissions-Policy','camera=(), microphone=(), geolocation=()')
    const reply=(status,data)=>{res.writeHead(status,{'Content-Type':'application/json'});res.end(JSON.stringify(data))}
    if('http://'+req.headers.host!==origin || (req.headers.origin && req.headers.origin!==origin) ||
      ['cross-site','same-site'].includes(req.headers['sec-fetch-site']))return reply(403,{})
    const path=req.url.split('?')[0]
    if(path==='/live'){
      if(!hot)return reply(200,{hot:false})
      const metrics=req.headers['x-preview']
      if(metrics && /^\d{2,4}x\d{2,4}-(left|primary)$/.test(metrics)){screen=metrics;seen=req.headers['x-visible']==='no'?0:Date.now()}
      return reply(200,{revision,hot,screen,visible:Date.now()-seen<15000})
    }
    if(path.startsWith('/api/'))return api(service,req,res,path,origin,reply)
    const file=bundle.get(path==='/'?'/index.html':path)
    if(!file || req.method!=='GET')return reply(404,{})
    res.writeHead(200,{'Content-Type':file.type+'; charset=utf-8'})
    res.end(file.bytes)
  })
  server.on('close',()=>{clearTimeout(timer);clearInterval(heartbeat);service.close();if(watcher)watcher.close()})
  return server
}
if(process.argv[1]===fileURLToPath(import.meta.url)) {
  mkdirSync(new URL('../.local/',import.meta.url),{recursive:true})
  const unified=process.argv.includes('--unified')
  const path=fileURLToPath(new URL(unified?'../.local/demo71.sqlite':'../.local/demo.sqlite',import.meta.url))
  if(process.argv.includes('--pair')){
    const {writeFileSync,unlinkSync}=await import('node:fs')
    const svc=relay(path)
    const pin=svc.pairLocal()
    svc.close()
    const file=new URL('../.local/association.txt',import.meta.url)
    writeFileSync(file,pin,{mode:0o600})
    console.log('Code temporaire dans .local/association.txt pour deux minutes.')
    setTimeout(()=>{try{if(readFileSync(file,'utf8')===pin)unlinkSync(file)}catch{}},120000)
  }else local({path}).listen(unified?4778:4777,'127.0.0.1')
}
