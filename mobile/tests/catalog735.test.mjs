import test from 'node:test'
import assert from 'node:assert/strict'
import {randomUUID,randomBytes} from 'node:crypto'
import {act} from '../domain.mjs'
import {initial,hash,route} from '../connected.mjs'
import {presentation} from '../notifications71.mjs'
import {versions,preview,compare,canAdvance,publicError,limitMessage,historyLimit,MAX_ACTIVE,MAX_TOTAL} from '../public/versions.js'

for(const n of [20,21,30,50,100])test(n+' dépôts, démarrage PC, ajout mobile, favoris, dernier fichier et reconnexion',()=>{
  const now=Date.now(),key=randomBytes(32).toString('base64url'),env={PC_HASH:hash(key)}
  let db=initial(now),session
  function send(path,b){
    const working=structuredClone(db)
    const result=route(working,{path:'/api/'+path,body:{...b,stamp:now,nonce:randomUUID()},session,
      auth:path==='pc'?'Bearer '+key:undefined},env,now)
    db=working
    return result
  }
  const pc=(op,b={})=>send('pc',{op,...b})
  session=send('join',pc('pair')).cookie
  const sources=Array.from({length:n},(_,i)=>({repo:'demo/repo'+i,star:true}))
  pc('poll',{sources:sources.slice(0,-1)})
  send('action',{kind:'add',value:'https://github.com/'+sources.at(-1).repo})
  const added=send('state',{}).repos[0]
  assert.equal(versions(added).status,'Synchronisation en cours')
  assert.throws(()=>send('action',{kind:'add',value:'https://github.com/DEMO/Repo0'}),/déjà surveillé/)
  assert.throws(()=>pc('desktop-action',{kind:'add',value:'https://example.com/a/b'}),/invalide/)
  sources.at(-1).bootstrap=[{id:98,tag_name:'v1',body:'',published_at:new Date(now-1).toISOString(),
    assets:[{id:456,name:'module.asi',size:64}]}]
  pc('poll',{sources,downloads73:true,discovery73:true,trust71:true})
  const view=pc('desktop'),last=view.repos.find(r=>r.id===added.id)
  assert.equal(view.counts.tracked,n)
  assert.ok(last.approved)
  assert.equal(last.summary.tag,'v1')
  pc('desktop-action',{kind:'change',target:last.id,value:{field:'star',before:false,next:true}})
  assert.equal(send('state',{}).repos.filter(r=>r.star).length,n)
  send('action',{kind:'download',target:'gh-98',value:456})
  db=JSON.parse(JSON.stringify(db))
  const {command}=pc('poll',{sources,trust71:true,downloads73:true})
  assert.equal(command.repo,sources.at(-1).repo)
  assert.equal(command.file,'module.asi')
  if(n===100){
    for(const run of [b=>send('action',b),b=>pc('desktop-action',b)])
      assert.throws(()=>run({kind:'add',value:'https://github.com/demo/extra'}),{status:422,message:limitMessage})
    assert.equal(pc('desktop').counts.tracked,n)
  }
})

test('Le plafond global bloque uniquement les nouveaux ajouts, sans écrasement',()=>{
  assert.equal(MAX_ACTIVE,100)
  assert.equal(MAX_TOTAL,400)
  const s=initial(Date.now()).s
  for(let i=0;i<MAX_TOTAL;i++)s.repos.push({id:i,owner:'demo',slug:'a'+i,active:false,releases:[]})
  assert.throws(()=>act(s,{kind:'add',value:'https://github.com/demo/suite'}),{message:historyLimit})
  act(s,{kind:'follow',value:true,target:1})
  assert.equal(s.repos.length,MAX_TOTAL)
  assert.ok(s.repos[1].active)
  assert.equal(publicError('Détails internes non autorisés'),'')
  assert.equal(publicError(limitMessage),limitMessage)
})

test('Canaux GitHub, variantes de préversion, ordre et protection contre le retour en arrière',()=>{
  for(const label of ['alpha','Beta','RC','test','DEV','nightly','Preview','Pre-release']){
    for(const sep of ['-','.','_',' ',''])assert.ok(preview({tag:'v3.2.0'+sep+label+'1'}),label+sep)
    assert.equal(compare('v3.2.0-'+label+'12','v3.2.0-'+label+'2'),1)
  }
  assert.ok(preview({tag:'v3',prerelease:true}))
  assert.equal(preview({tag:'v3.1+test'}),false)
  const stable={tag:'v3.0',id:'s',at:10},beta={tag:'v3.1-test1',id:'b',at:20}
  const r={local:beta.tag,active:true,name:'Démo',releases:[beta,stable]}
  const v=versions(r)
  assert.equal(v.tag,stable.tag)
  assert.equal(v.publishedAt,10)
  assert.equal(v.status,'Préversion installée')
  assert.equal(v.update,false)
  assert.equal(canAdvance(r,stable),false)
  const push=presentation({repos:[r],prefs:{}},{release:'s',type:'release'})
  assert.match(push.body,/locale plus récente/)
  assert.doesNotMatch(push.body,/→/)
  assert.match(presentation({repos:[r],prefs:{}},{release:'b',type:'release'}).body,/🟣 Préversion/)
  const state=options=>versions({...r,...options}).status
  assert.equal(state({followBeta:true}),'À jour (préversion)')
  assert.equal(state({local:'v3.0',followBeta:true}),'Nouvelle préversion disponible')
  assert.equal(state({local:'v3.0'}),'À jour (stable)')
  assert.equal(state({local:'v3.2'}),'Version locale plus récente')
  assert.equal(state({local:'v2.9'}),'Mise à jour stable disponible')
  assert.equal(state({local:null}),'Version inconnue')
  const only=versions({releases:[beta],active:true,followBeta:false,local:'v2'})
  assert.equal(only.tag,beta.tag)
  assert.equal(only.update,false)
  assert.equal(only.publishedAt,beta.at)
  for(const [key,value] of Object.entries({empty:'Aucune publication',tags:'Tags uniquement',
    pending:'Synchronisation en cours',error:'Erreur de récupération',inaccessible:'Dépôt inaccessible',quota:'Quota GitHub atteint'})){
    const v=versions({active:true,tag:'v2',releases:[],fetchStatus:key})
    assert.equal(v.tag,null)
    assert.equal(v.status,value)
  }
})
