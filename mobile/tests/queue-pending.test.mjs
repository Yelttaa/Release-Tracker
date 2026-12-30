import test from 'node:test'
import assert from 'node:assert/strict'
import {randomBytes,randomUUID} from 'node:crypto'
import {advance,hash,initial,mergeFeed,route} from '../connected.mjs'
import {migratePending} from '../domain.mjs'

const hour=3600000,day=24*hour,epoch=Date.UTC(2026,1,1,12)
const asset=(id,name='exemple.zip',size=256)=>({id,name,size})
const release=(id,assets=[asset(id+100)])=>({id,tag_name:'v'+id,body:'Exemple de plugin LMB',
  published_at:new Date(epoch+id*1000).toISOString(),assets})
function setup(first=release(1)){
  const key=randomBytes(32).toString('base64url'),env={PC_HASH:hash(key)}
  let now=epoch+10000,db=initial(now),session
  function call(path,fields={},agent=false){
    const work=structuredClone(db)
    const result=route(work,{path:'/api/'+path,body:{stamp:now,nonce:randomUUID(),...fields},
      session:agent?'':session,auth:agent?'Bearer '+key:null},env,now)
    db=work
    return result
  }
  const pc=fields=>call('pc',{op:'poll',downloads73:true,...fields},true)
  session=call('join',pc({op:'pair'})).cookie
  pc({sources:[{repo:'demo/atelier',bootstrap:[first]}]})
  const wait=ms=>{now+=ms;advance(db,now)}
  wait(80000)
  return {pc,wait,call,state:()=>call('state'),now:()=>now,db:()=>db,
    restart(){db=JSON.parse(JSON.stringify(db))},
    change:rows=>mergeFeed(db.s,db.s.repos[0],rows,now),
    act:(kind,target,value)=>call('action',{kind,target,value}),
    offline(duration){
      // Le téléphone reste utilisé et renouvelle sa session. Aucun appel Windows.
      while(duration>0){
        const step=Math.min(duration,14*day)
        wait(step)
        session=call('start').cookie
        assert.equal(call('state').pc,false)
        duration-=step
      }
    }}
}
for(const hours of [6,24,48,7*24,30*24,90*24]){
  test('PC éteint pendant '+hours+' h • reprise unique, version figée et nettoyage après succès',()=>{
    const t=setup(),at=t.now(),action={kind:'download',target:'gh-1',value:101,nonce:randomUUID(),stamp:at}
    t.call('action',action)
    assert.throws(()=>t.call('action',action))
    const [queued]=t.state().commands
    assert.equal(queued.requestedAt,at)
    assert.ok(!('expires' in queued))
    t.restart()
    t.offline(hours*hour)
    t.change([release(2),release(1)])
    t.restart()
    assert.deepEqual(t.state().commands,[queued])
    assert.ok(!('expires' in t.db().s.commands[0]))
    assert.throws(()=>t.act('download','gh-1',101),/attente/)
    assert.equal(t.pc({holdDownloads73:true}).command,null)
    const {command:c}=t.pc()
    assert.deepEqual([c.id,c.asset,c.tag,c.file,c.requestedAt],[queued.id,101,'v1','exemple.zip',at])
    t.wait(6*60000)
    t.restart()
    const redelivery=t.pc().command
    assert.ok(c.expires<t.now()&&redelivery.expires>t.now())
    assert.equal(redelivery.id,c.id)
    const ack={ack:c.id,accepted:true}
    assert.equal(t.pc(ack).ackDownload73,c.id)
    t.restart()
    assert.equal(t.pc(ack).ackDownload73,c.id)
    assert.equal(t.state().jobs[0].cleanupAt,undefined)
    t.wait(10000)
    const done={id:c.id,state:'done',seq:1,bytes:256,speed:0,verified:true,extracted:true,
      count:2,removed:true,completedAt:t.now(),cleanupAt:t.now()+48*hour}
    t.pc({reports:[done]})
    t.restart()
    assert.equal(t.pc({...ack,reports:[done]}).ackDownload73,undefined)
    assert.throws(()=>t.call('action',action))
    assert.throws(()=>t.act('download','gh-1',101))
    const s=t.state()
    assert.equal(s.jobs.length,1)
    assert.equal(s.jobs[0].cleanupAt,t.now()+48*hour)
    assert.equal(s.repos[0].local,'v1')
    assert.equal(s.notices.filter(n=>n.type==='transfer').length,1)
    assert.equal(t.pc().command,null)
  })
}

test('Annulations croisées, demandes concurrentes et ordre des fichiers après reconnexion',()=>{
  const t=setup(release(1,[asset(101),asset(102,'module.asi'),asset(103,'extra.dll')]))
  t.act('download','gh-1',[102,101])
  const [a,b]=t.state().commands
  assert.deepEqual([a.asset,b.asset],[102,101])
  t.act('open','gh-1')
  t.act('download','gh-1',103)
  const desktop=fields=>t.pc({op:'desktop-action',...fields})
  assert.throws(()=>desktop({kind:'withdrawAll',target:'downloads',value:[a.id,a.id]}))
  desktop({kind:'withdrawAll',target:'downloads',value:[a.id,b.id]})
  t.restart()
  assert.deepEqual(t.state().commands.map(c=>c.kind),['open','download'])
  t.wait(7*hour)
  t.act('download','gh-1',[102,101])
  const first=t.pc().command
  assert.equal(first.asset,103)
  t.act('withdraw',first.id)
  t.restart()
  const second=t.pc({ack:first.id,accepted:true})
  assert.equal(second.ackDownload73,undefined)
  assert.equal(second.command.asset,102)
  const third=t.pc({ack:second.command.id,accepted:true})
  assert.equal(third.command.asset,101)
  desktop({kind:'withdraw',target:third.command.id})
  assert.equal(t.pc({ack:third.command.id,accepted:true}).ackDownload73,undefined)
  assert.deepEqual(t.state().jobs.map(j=>j.asset),[102])
  assert.equal(t.pc().command,null)
})

test('Conversion des seules demandes valides, une seule fois, sans notification historique',()=>{
  const t=setup()
  t.act('download','gh-1',101)
  const db=t.db(),s=db.s,notifications=s.notices.length
  const {id,device,kind,target,asset,file}=s.commands[0]
  const legacy={id,device,kind,target,asset,file,expires:t.now()+hour}
  const auto={...legacy,auto72:s.repos[0].id,autoTag:'v1',id:randomUUID(),expires:t.now()+day}
  s.commands=[legacy,{...legacy,id:randomUUID(),expires:t.now()},auto,
    {...auto,id:randomUUID(),expires:t.now()-1},{...legacy,id:randomUUID(),device:'absent'}]
  migratePending(s,t.now())
  assert.deepEqual(s.commands.map(c=>c.requestedAt),[t.now()-5*hour,t.now()-6*day,t.now()-5*hour])
  migratePending(s,t.now()+90*day)
  assert.equal(s.commands.length,3)
  t.restart()
  t.offline(7*day)
  assert.deepEqual(t.state().commands.map(c=>c.id),[id])
  assert.equal(t.state().notices.length,notifications)
  assert.equal(t.pc().command.asset,101)
})

test('Une demande automatique reste liée à la publication initiale au-delà de sept jours',()=>{
  const t=setup()
  t.act('download-pref',t.state().repos[0].id,{field:'autoDownload',before:null,next:true})
  t.change([release(2),release(1)])
  t.offline(90*day)
  t.change([release(3),release(2),release(1)])
  t.restart()
  assert.deepEqual(t.state().commands.map(c=>c.tag),['v2','v3'])
  assert.equal(t.pc().command.tag,'v2')
})

test('La désactivation automatique avant confirmation invalide une remise en cours',()=>{
  const t=setup(),id=t.state().repos[0].id
  t.act('download-pref',id,{field:'autoDownload',before:null,next:true})
  t.change([release(2),release(1)])
  const {command}=t.pc()
  t.act('download-pref',id,{field:'autoDownload',before:true,next:false})
  assert.equal(t.pc({ack:command.id,accepted:true}).ackDownload73,undefined)
  assert.deepEqual(t.state().jobs,[])
  assert.deepEqual(t.state().commands,[])
})

test('Révocation, inactivité et perte de la réponse à un accusé',()=>{
  for(const phase of ['avant','remise','accusé','inactivité']){
    const t=setup()
    t.act('download','gh-1',101)
    const id=t.state().commands[0].id
    const ack={ack:id,accepted:true}
    if(phase==='remise'||phase==='accusé')t.pc()
    if(phase==='accusé')assert.equal(t.pc(ack).ackDownload73,id)
    if(phase==='inactivité')t.wait(30*day)
    else t.act('logout')
    t.restart()
    assert.throws(()=>t.state(),/Association/)
    assert.equal(t.pc(ack).ackDownload73,undefined)
    assert.equal(t.pc().command,null)
  }
})

test('Remplacement, renommage, changement de taille ou retrait sans substitution silencieuse',()=>{
  for(const change of [{assets:[asset(400)]},{tag_name:'v9'},{assets:[asset(101,'autre.zip')]},
    {assets:[asset(101,'exemple.zip',512)]},{assets:[]},null]){
    const t=setup()
    t.act('download','gh-1',101)
    const c=t.state().commands[0]
    for(let i=0;i<3;i++)t.change(change?[release(2),{...release(1),...change}]:[release(2)])
    assert.equal(t.pc().command,null)
    const [j]=t.state().jobs
    assert.deepEqual([j.id,j.state,j.issue,j.tag,j.file],[c.id,'error','unavailable','v1','exemple.zip'])
    assert.match(j.error,/autre version/)
    assert.throws(()=>t.act('retry',j.id))
    t.act('download','gh-2',102)
    assert.equal(t.pc().command.tag,'v2')
  }
})
