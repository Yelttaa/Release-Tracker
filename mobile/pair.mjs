import QRCode from 'qrcode'
import http from 'node:http'
import {randomBytes} from 'node:crypto'
import {spawn} from 'node:child_process'
import {join} from 'node:path'
import {existsSync} from 'node:fs'
import {fileURLToPath} from 'node:url'

export async function renderPair(url){
  if(!/^https:\/\/[a-z\d.-]+\/#pair=[\w-]{43}$/.test(url))throw Error('Adresse refusée')
  const svg=await QRCode.toString(url,{type:'svg',margin:3,width:300,errorCorrectionLevel:'M'})
  return svg
}
if(process.argv[1]===fileURLToPath(import.meta.url)){

let url=''
for await(const data of process.stdin)url+=data
const svg=await renderPair(url)
const path='/'+randomBytes(24).toString('hex')
const html=`<!doctype html><html lang="fr"><meta charset="utf-8"><title>Release Tracker · Association</title>
<style>body{background:#080b0f;color:#f5f7fa;text-align:center;font:17px system-ui;padding:5vh 8vw}svg{max-width:100%;border-radius:18px}h1{color:#64e4c1}code{display:block;user-select:all;overflow-wrap:anywhere}</style>
<h1>Associer l’iPhone</h1><p>Scanne ce code avec l’appareil photo. Il expire dans deux minutes.</p>
${svg}<p>Dans la PWA installée, tu peux aussi saisir ce code unique.</p><code>${url.split('=')[1]}</code>
<script>setTimeout(()=>document.body.textContent='Code expiré',115000)</script></html>`
const server=http.createServer((req,res)=>{
  if(req.headers.host!=='127.0.0.1:'+server.address().port||req.url!==path||req.method!=='GET'){
    res.writeHead(404);res.end();return
  }
  res.writeHead(200,{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store','Referrer-Policy':'no-referrer',
    'Content-Security-Policy':"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'"})
  res.end(html)
})
server.listen(0,'127.0.0.1',()=>{
  const edge=[process.env['ProgramFiles(x86)'],process.env.ProgramFiles].filter(Boolean).map(d=>join(d,'Microsoft','Edge','Application','msedge.exe')).find(existsSync)
  if(!edge){server.close();throw Error('Navigateur Edge introuvable')}
  spawn(edge,['--inprivate','--new-window','http://127.0.0.1:'+server.address().port+path],{windowsHide:true,stdio:'ignore',detached:true}).unref()
  setTimeout(()=>server.close(),119000)
})

}
