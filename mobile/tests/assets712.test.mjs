import test from 'node:test'
import assert from 'node:assert/strict'
import {randomUUID,randomBytes} from 'node:crypto'
import {initial,hash,route,advance} from '../connected.mjs'
import {mergeFeed} from '../connected.mjs'
import {presentation} from '../notifications71.mjs'
import {sheet} from '../public/pages.js'
import {filesFor} from '../public/assets.js'

function devices(){
  let now=Date.now()
  const key=randomBytes(32).toString('base64url'),env={PC_HASH:hash(key)},db=initial(now)
  let session
  const send=(path,input)=>route(db,{path:'/api/'+path,body:{...input,nonce:randomUUID(),stamp:now},session,
    auth:path==='pc'?'Bearer '+key:undefined},env,now)
  const pc=(op,fields={})=>send('pc',{op,...fields})
  session=send('join',pc('pair')).cookie
  const mobile=(kind,target,value)=>send('action',{kind,target,value})
  const win=(kind,target,value)=>pc('desktop-action',{kind,target,value})
  const repo={repo:'demo/atlas',bootstrap:[{id:7,tag_name:'v2.0.0',body:'Essai',published_at:new Date(now).toISOString(),
      assets:[{name:'release.zip',id:10,size:10}]}]}
  pc('poll',{sources:[repo]})
  return {pc,mobile,win,db,id:db.s.repos[0].id,state:()=>send('state',{}),advance(ms){advance(db,now+=ms)}}
}


function assets(t){
  const list=['asi','DLL','zip','rar','7z','ini','json','xml','exe','cmd','exe.zip.exe']
  const releases=[{id:21,tag_name:'v3',published_at:new Date().toISOString(),
    zipball_url:'https://example.org/source.zip',tarball_url:'https://example.org/source.tar.gz',
    assets:[...list.map((ext,i)=>({name:'Atlas.'+ext,id:31+i,size:1024+i,state:'uploaded'})),
      ...['desktop.ini','aux.dll','../x.zip','C:x.ini','dir\\x.json','A.exe\n'].map((name,i)=>({name,id:61+i,size:10})),
      {name:'file.ini',id:69,size:20,state:'starter'},{name:'empty.ini',id:70,size:0}]}]
  const r=t.db.s.repos[0]
  r.scanned=false
  r.releases=[]
  mergeFeed(t.db.s,r,releases,Date.now())
  return releases
}

test('Réindexation sans alerte, liste blanche, pas de sources automatiques ni de doublons',()=>{
  const t=devices(),[p]=assets(t),r=t.db.s.repos[0]
  assert.equal(filesFor(r.releases[0]).length,8)
  const before=t.state().notices.length
  delete r.releases[0].archives
  mergeFeed(t.db.s,r,[p],Date.now())
  assert.equal(t.state().notices.length,before)
  assert.equal(t.pc('desktop').repos[0].releases[0].archives.length,8)
  const html=sheet(t.state(),'detail','gh-21',false)[1]
  assert.match(html,/Choisir les fichiers/)
  assert.match(html,/Atlas.asi/)
  assert.doesNotMatch(html,/source.zip|Atlas.exe|desktop.ini/)
  mergeFeed(t.db.s,r,[{...p,assets:[]}],Date.now())
  assert.doesNotMatch(sheet(t.state(),'detail','gh-21',false)[1],/data-action="download"/)
})

test('Sélection en lot atomique, doublons par fichier, PC hors ligne, reprise, preuves et synchronisation',()=>{
  const t=devices()
  assets(t)
  t.advance(100000)
  assert.throws(()=>t.mobile('download','gh-21',[31,1001]))
  assert.throws(()=>t.mobile('download','gh-21',[31,31]))
  assert.equal(t.state().commands.length,0)
  t.mobile('download','gh-21',[31,32])
  assert.throws(()=>t.win('download','gh-21',31))
  t.win('download','gh-21',36)
  assert.equal(t.state().commands.length,3)
  let c=t.pc('poll').command
  for(const id of [31,32,36]){
    assert.equal(c.asset,id)
    const a=t.pc('poll',{ack:c.id,accepted:true})
    const report={id:c.id,state:'done',bytes:c.total,speed:0,verified:true,extracted:false,removed:false,count:0,seq:1}
    t.pc('poll',{reports:[report]})
    t.pc('poll',{reports:[report]})
    if(id===31){
      const alert=t.db.s.notices.find(n=>n.type==='zip')
      assert.match(presentation(t.db.s,alert).body,/Fichier ASI disponible sur ton PC/)
      assert.doesNotMatch(presentation(t.db.s,alert).body,/extraction/i)
      assert.throws(()=>t.win('download','gh-21',31))
    }
    c=a.command
  }
  assert.equal(t.state().notices.filter(n=>n.type==='zip').length,3)
  for(const data of [t.state(),t.pc('desktop')]){
    assert.equal(data.repos[0].downloaded,'v3')
    assert.equal(data.repos[0].local,'v3')
    assert.equal(data.repos[0].localOrigin,'download')
    assert.equal(data.jobs.filter(j=>j.fileOnly&&j.verified&&!j.extracted).length,3)
  }
  t.mobile('again','gh-21',31)
  assert.equal(t.pc('poll').command.repeat,true)
})

test('Corbeille • remontée tardive et nouvelle copie sans réactiver les anciens dossiers',()=>{
  const t=devices()
  assets(t)
  const release='gh-21'
  t.mobile('download',release,[31,33])
  const first=t.pc('poll').command
  const second=t.pc('poll',{ack:first.id,accepted:true}).command
  const before=JSON.stringify(t.state().notices)
  const old={id:first.id,state:'done',bytes:first.total,speed:0,verified:true,extracted:false,removed:false,count:0,seq:4,recycled:true}
  t.pc('poll',{ack:second.id,accepted:true,reports:[old]})
  assert.equal(JSON.stringify(t.state().notices),before)
  assert.equal(t.state().repos[0].downloadRecycled,true)
  const fresh={id:second.id,state:'done',bytes:second.total,speed:0,verified:true,extracted:true,removed:true,count:2,seq:1}
  t.pc('poll',{reports:[fresh,{...old,seq:5}]})
  assert.equal(t.state().repos[0].downloadRecycled,false)
  assert.match(sheet(t.state(),'detail',release,false)[1],/Dossier mis à la Corbeille.*data-action="again" data-id="31"/)
  assert.throws(()=>t.win('folder',first.id))
  t.win('folder',second.id)
  assert.equal(t.pc('poll').command.target,second.id)
})

test('Une commande hors ligne ne peut pas être redirigée vers un autre fichier',()=>{
  const t=devices(),[entry]=assets(t)
  t.mobile('download','gh-21',31)
  mergeFeed(t.db.s,t.db.s.repos[0],[{...entry,assets:entry.assets.slice(1)}],Date.now())
  assert.equal(t.pc('poll').command,null)
})

test('Archive conservée quand le lecteur manque, sans installation ni fausse extraction',()=>{
  const t=devices()
  assets(t)
  t.mobile('download','gh-21',34)
  const c=t.pc('poll').command
  t.pc('poll',{ack:c.id,accepted:true})
  const done={id:c.id,state:'done',bytes:c.total,speed:0,verified:true,extracted:false,removed:false,count:0,seq:1}
  assert.throws(()=>t.pc('poll',{reports:[done]}))
  t.pc('poll',{reports:[{...done,retained:true}]})
  const data=t.state()
  assert.equal(data.jobs[0].zipOnly,true)
  assert.equal(data.repos[0].downloaded,'v3')
  assert.ok(!data.repos[0].local)
})
