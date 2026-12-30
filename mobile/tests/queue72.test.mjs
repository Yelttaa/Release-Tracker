// Relais en mémoire, horloge contrôlée et faux Workers AI. Aucune connexion externe.
import test from 'node:test'
import assert from 'node:assert/strict'
import {DatabaseSync} from 'node:sqlite'
import {registerHooks} from 'node:module'
import {createECDH,randomUUID,randomBytes} from 'node:crypto'
import {generateVAPIDKeys} from 'web-push'
import {alert} from '../domain.mjs'
import {MAX_ACTIVE} from '../public/versions.js'
import {initial,recordRelease,collect} from '../connected.mjs'
import {migrateQueue,openNotes,meter,queueTranslation,readNotes,runTranslation,storeNotes,takeTranslation,
  translationAction,translationView} from '../notes71.mjs'

const start=Date.UTC(2026,1,7,18)
const midnight=Date.UTC(2026,1,8)
const usage={prompt_tokens:120,completion_tokens:40}
const normal=entries=>({response:Object.fromEntries(Object.entries(entries).map(([k,v])=>{
  if(v==='Do not delete the folder.')return [k,'Ne supprimez pas le dossier.']
  const values=(v.match(/QZX\d+XZQ/g)||[]).join(', ')
  return [k,'Ajout d’un menu'+(values?' pour les profils '+values:'')+'.']
})),usage})

function lab(t){
  const mem=new DatabaseSync(':memory:')
  t.after(()=>mem.close())
  mem.exec('CREATE TABLE notes71(k TEXT PRIMARY KEY, content TEXT NOT NULL)')
  const sql={exec(query,...args){
    const rows=mem.prepare(query).all(...args)
    return {toArray:()=>rows}
  }}
  const db=initial(start)
  let clock=start
  function repo(fields={}){
    const r={id:'r-'+db.s.repos.length,active:true,star:false,releases:[],...fields}
    db.s.repos.push(r)
    return r
  }
  let serial=0
  function publish(r,body='Added a menu.',opts={}){
    const id=opts.id??++serial
    const release={id,body,tag_name:opts.tag||'v'+id,assets:[],published_at:new Date(start-60000).toISOString()}
    recordRelease(db.s,r,release,clock,true)
    const p=r.releases.find(p=>p.id==='gh-'+id)
    if(opts.detected)p.detected=opts.detected
    storeNotes(sql,p)
    return p
  }
  const action=(kind,target,value,configured=true)=>translationAction(db,{kind,target,value},clock,configured)
  const enqueue=(p,first=false,r)=>queueTranslation(db,p,clock,first,r)
  const take=p=>takeTranslation(sql,db,clock,p?.id)
  const view=(configured=true)=>translationView(db,clock,configured)
  const calls=[]
  function run(job,fn=normal){
    assert.ok(job,'Un lot doit être disponible')
    const AI={async run(_,request){
      const entries=JSON.parse(request.messages[1].content)
      calls.push(entries)
      return fn(entries)
    }}
    return runTranslation({env:{AI},sql,update:commit=>commit(db,clock)},job)
  }
  return {db,sql,repo,publish,enqueue,take,run,view,calls,at:n=>{clock=n},
    get now(){return clock},stats:()=>view().translationStats,read:p=>readNotes(sql,p),
    state:(p,configured=true)=>view(configured).repos.flatMap(r=>r.releases).find(x=>x.id===p.id),
    settings:(value,target='global')=>action('translationSettings',target,value),
    request:(p,value='retry',configured=true)=>action('translationRequest',p.id,value,configured),
    queue:()=>db.translationQueue||[],meter:()=>meter(db,clock)}
}

test('Glossaire graphique sur le cache existant, sans réécriture du code ni nouvel appel',async t=>{
  const l=lab(t),raw='Improved frame pacing and cooldown with 0 mods. Fixed periodic frametime spikes.'
  const p=l.publish(l.repo(),raw)
  l.enqueue(p)
  await l.run(l.take(),()=>({response:{s0:'Pacing des trames plates avec des mods QZX1XZQ.'},usage}))
  const original=[['Performances','Pacing des trames plates avec des mods 0.','\x60Pacing des trames plates\x60',
    'éliminé les pointes de temps de trame périodiques 50 ms.']]
  l.sql.exec('UPDATE notes71 SET content=? WHERE k=?',JSON.stringify(original),p.aiKey)
  const view=l.read(p)
  assert.equal(view.original,raw)
  assert.equal(view.notes[0][1],'Régularité de l’affichage sans aucun mod.')
  assert.equal(view.notes[0][2],original[0][2])
  assert.equal(view.notes[0][3],'fin des pointes périodiques de temps de rendu de 50 ms.')
  assert.deepEqual(view.fullNotes,view.notes)
  assert.deepEqual(l.read(p),view)
  assert.equal(l.stats().calls,1)
  assert.equal(l.sql.exec('SELECT content FROM notes71 WHERE k=?',p.aiKey).toArray()[0].content,JSON.stringify(original))
})

test('Résumé bilingue, français conservé avant inférence et à la lecture des réponses antérieures',async t=>{
  const l=lab(t),fr='Prise en charge des profils de démonstration.',en='Fixed a crash when opening the profile menu.'
  const p=l.publish(l.repo(),fr+'\n'+en)
  l.request(p,'summary')
  const solution='Correction du plantage à l’ouverture du menu des profils.'
  await l.run(l.take(),()=>({response:{s0:solution},usage}))
  assert.deepEqual(l.calls,[{s0:en}])
  const rows=l.read(p).summaryNotes
  assert.equal(rows[0][1],fr)
  assert.equal(rows[1][1],solution)
  const prior=[[rows[0][0],'Reformulation erronée.'],rows[1]]
  l.sql.exec('UPDATE notes71 SET content=? WHERE k=?',JSON.stringify(prior),p.aiKey)
  assert.deepEqual(l.read(p).notes,rows)
  assert.deepEqual(l.read(p).summaryNotes,rows)
  assert.equal(l.read(p).original,fr+'\n'+en)
  assert.equal(l.stats().calls,1)
  assert.equal(l.sql.exec('SELECT content FROM notes71 WHERE k=?',p.aiKey).toArray()[0].content,JSON.stringify(prior))
})

test('Rang réel, priorité aux nouveautés, puis aux favoris et aux demandes explicites',async t=>{
  const l=lab(t),star=l.repo({star:true}),regular=l.repo()
  const archive=l.publish(star),old=l.publish(regular)
  const fresh=l.publish(regular,undefined,{detected:start}),pinned=l.publish(star,undefined,{detected:start})
  for(const p of [old,archive,fresh,pinned]){l.enqueue(p,p===fresh||p===pinned);l.enqueue(p)}
  assert.equal(l.stats().waiting,4)
  assert.deepEqual([pinned,fresh,archive,old].map(p=>l.state(p).aiPosition),[1,2,3,4])
  l.request(old,'full')
  assert.equal(l.state(old).aiPosition,4)
  assert.equal(l.stats().waiting,4)
  const job=l.take(old)
  assert.equal(job.id,old.id)
  assert.equal(l.state(old).aiState,'working')
  assert.equal(l.take(),undefined)
  assert.equal(l.state(pinned).aiPosition,1)
  assert.equal(l.state(pinned,false).aiState,'unavailable')
  l.at(start+450)
  await l.run(job)
  assert.equal(l.state(old).aiState,'ready')
  assert.equal(l.stats().lastSuccess,start+450)
  assert.equal(l.stats().averageMs,450)
  assert.equal(l.stats().calls,1)
  assert.equal(l.stats().translated,1)
  assert.equal(l.stats().neurons,Math.ceil((120*26668+40*204805)/1e6))
  assert.equal(l.meter().inputTokens,120)
  assert.equal(l.meter().outputTokens,40)
  assert.equal(l.db.s.notices.length,0)
  assert.equal(l.db.s.pc,null)
})

test('Deux nouveautés passent réellement devant 128 archives, le favori est traité en premier',async t=>{
  const l=lab(t),star=l.repo({star:true}),regular=l.repo(),archiveStar=l.repo({star:true})
  const older=[]
  for(const r of [regular,archiveStar]){
    for(let i=0;i<64;i++){
      const p=l.publish(r,'Added a menu for profile '+i+'.',{detected:start-2*86400000})
      older.push(p)
      l.enqueue(p,false,r)
    }
  }
  assert.equal(l.stats().waiting,128)
  const newRegular=l.publish(regular,'Added a menu for profile 200.',{detected:start})
  const newStar=l.publish(star,'Added a menu for profile 201.',{detected:start})
  for(const p of [newRegular,newStar]){l.enqueue(p,true);l.enqueue(p,true)}
  assert.equal(l.stats().waiting,130)
  assert.deepEqual([newStar,newRegular,older[64],older[0]].map(p=>l.state(p).aiPosition),[1,2,3,67])
  for(const p of [newStar,newRegular]){
    const job=l.take()
    assert.equal(job.id,p.id)
    await l.run(job)
    assert.equal(l.state(p).aiState,'ready')
  }
  assert.equal(l.stats().waiting,128)
  assert.equal(l.calls.length,2)
  assert.equal(l.take().id,older[64].id)
  assert.equal(l.db.s.notices.length,0)
})

test('La reprise d’une nouveauté reste prioritaire après 24 h même sans rattrapage',async t=>{
  const l=lab(t),r=l.repo()
  l.settings({backfill:false})
  const p=l.publish(r,undefined,{detected:start})
  l.enqueue(p,true)
  await l.run(l.take(),()=>{throw Object.assign(Error('Indisponible'),{status:503})})
  l.at(start+86400001)
  const retry=l.take()
  assert.equal(retry?.id,p.id)
  await l.run(retry)
  assert.equal(l.state(p).aiState,'ready')
  assert.equal(l.stats().waiting,0)
})

test('Le relais applique les nouveaux seuils uniquement en l’absence de consignes explicites',t=>{
  for(const [length,global,local,expected] of [
    [1499,{},null,'full'],[1500,{},null,'simple'],[3000,{},null,'simple'],[3001,{},null,'summary'],
    [3001,{summaryAt:5000},null,'simple'],[3001,{}, {summaryAt:5000},'simple'],
    [3001,{summaryAt:5000},{summaryAt:2500},'summary']
  ]){
    const l=lab(t),r=l.repo()
    assert.equal(l.view().translationPrefs.simpleAt,1500)
    assert.equal(l.view().translationPrefs.summaryAt,3000)
    l.settings(global)
    if(local)l.settings(local,r.id)
    const p=l.publish(r,'🪁'.repeat(length))
    l.enqueue(p)
    assert.equal(l.take()?.kind,expected)
  }
})

test('Sans priorité aux favoris les publications du même âge suivent la file',t=>{
  const l=lab(t)
  l.settings({preferStars:false})
  const first=l.publish(l.repo()),other=l.publish(l.repo({star:true}))
  l.enqueue(first)
  l.enqueue(other)
  assert.equal(l.take().id,first.id)
})

test('Les anciens réglages ne peuvent plus déclasser les nouveautés',t=>{
  const l=lab(t)
  l.settings({preferNew:false})
  const favorite=l.publish(l.repo({star:true}))
  const fresh=l.publish(l.repo(),undefined,{detected:start})
  l.enqueue(favorite)
  l.enqueue(fresh,true)
  assert.equal(l.take().id,fresh.id)
})

test('La migration conserve les nouveautés et les demandes manuelles',t=>{
  const l=lab(t),r=l.repo()
  const old=l.publish(r),fresh=l.publish(r,undefined,{detected:start})
  l.enqueue(old)
  l.enqueue(fresh,true)
  assert.equal(l.queue().length,2)
  migrateQueue(l.db,l.now)
  assert.deepEqual(l.queue().map(x=>x.id),[fresh.id])
  l.settings({backfill:true})
  assert.equal(l.view().translationPrefs.backfill,false)
  assert.equal(l.queue().length,1)
  l.request(old,'summary')
  assert.equal(l.state(old).aiPosition,2)
  const job=l.take(old)
  assert.equal(job.id,old.id)
  assert.equal(job.kind,'summary')
})

test('Interruption du relais, nouvelle réservation après deux minutes et réponse périmée ignorée',async t=>{
  const l=lab(t),p=l.publish(l.repo())
  l.enqueue(p)
  const expired=l.take()
  assert.equal(expired.lease,start+120000)
  l.at(expired.lease-1)
  assert.equal(l.take(),undefined)
  l.at(expired.lease)
  const next=l.take()
  assert.equal(next.id,p.id)
  assert.equal(next.attempt,1)
  assert.equal(l.stats().lastReason,'interruption')
  assert.equal(l.stats().retries,1)
  assert.ok(l.stats().neurons>0)
  await l.run(expired)
  assert.equal(p.translated,undefined)
  assert.equal(l.state(p).aiState,'working')
  await l.run(next)
  assert.equal(l.state(p).aiState,'ready')
  assert.equal(l.queue().length,0)
  assert.equal(l.stats().calls,1)
})

test('Nouvelle publication traitée pendant le délai d’un refus temporaire sans quota fictif',async t=>{
  const l=lab(t),r=l.repo(),one=l.publish(r),two=l.publish(r)
  l.enqueue(one)
  l.enqueue(two,true)
  const job=l.take()
  assert.equal(job.id,two.id)
  await l.run(job,()=>{throw Object.assign(Error('Encombré'),{status:429,code:3040})})
  assert.equal(l.state(two).aiState,'retry')
  assert.equal(l.state(two).aiAfter,start+60000)
  assert.equal(l.stats().lastReason,'temporary')
  assert.equal(l.stats().neurons,0)
  assert.equal(l.stats().errors,1)
  assert.equal(l.take(two),undefined)
  await l.run(l.take())
  assert.equal(l.state(one).aiState,'ready')
  l.at(start+60000)
  // Les deux publications comportent ici une phrase strictement identique.
  await l.run(l.take())
  assert.equal(l.state(two).aiState,'ready')
  assert.equal(l.stats().errors,0)
  assert.equal(l.stats().calls,2)
  assert.equal(l.stats().retries,1)
  assert.equal(l.calls.length,2)
})

test('Quota journalier explicite, échéance UTC et récupération automatique',async t=>{
  const l=lab(t),r=l.repo(),a=l.publish(r),b=l.publish(r)
  l.enqueue(a)
  l.enqueue(b)
  await l.run(l.take(),()=>{throw Object.assign(Error('Quota'),{status:429,code:3036})})
  assert.equal(l.take(),undefined)
  for(const p of [a,b]){
    assert.equal(l.state(p).aiState,'quota')
    assert.equal(l.state(p).aiAfter,midnight)
  }
  assert.equal(l.stats().resetAt,midnight)
  l.request(a)
  assert.equal(l.take(),undefined)
  l.at(midnight-1)
  assert.equal(l.take(),undefined)
  l.at(midnight)
  assert.equal(l.stats().calls,0)
  assert.equal(l.stats().neurons,0)
  await l.run(l.take())
  assert.equal(l.stats().calls,1)
})

test('Réserve de nouveautés sur les appels et sur les neurones, plafond global distinct',t=>{
  for(const [field,value,urgent] of [['reserved',72,true],['neurons',5500,true],
                                      ['reserved',112,false],['neurons',7800,false]]){
    const l=lab(t),r=l.repo(),archive=l.publish(r),fresh=l.publish(r,undefined,{detected:start})
    l.meter()[field]=value
    l.enqueue(archive)
    assert.equal(l.take(),undefined)
    assert.equal(l.state(archive).aiState,'quota')
    assert.equal(l.state(archive).aiAfter,midnight)
    l.enqueue(fresh,true)
    assert.equal(l.take()?.id,urgent?fresh.id:undefined)
    if(!urgent)assert.equal(l.state(fresh).aiAfter,midnight)
  }
})

test('Les 18 lots historiques ne constituent plus le plafond quotidien',t=>{
  const l=lab(t),p=l.publish(l.repo())
  l.db.ai={day:Math.floor(start/86400000),batches:18,reserved:18,calls:18,translated:0,failed:0}
  l.enqueue(p,true)
  assert.equal(l.take().id,p.id)
  assert.ok(l.stats().neurons>0)
})

test('Cinq échecs consécutifs terminent les reprises sans boucle, relance manuelle possible',async t=>{
  const l=lab(t),p=l.publish(l.repo())
  l.enqueue(p)
  for(let i=0;i<5;i++){
    const now=l.now,job=l.take()
    assert.equal(job.attempt,i)
    await l.run(job,()=>{throw Object.assign(Error('Indisponible'),{status:503})})
    if(i===4)break
    assert.equal(l.state(p).aiState,'retry')
    assert.equal(l.state(p).aiAfter,now+60000*2**i)
    l.at(l.state(p).aiAfter)
  }
  assert.equal(l.queue().length,0)
  assert.equal(l.state(p).aiState,'failed')
  assert.equal(l.stats().lastReason,'temporary')
  l.enqueue(p,true)
  assert.equal(l.queue().length,0)
  l.request(p)
  l.request(p)
  assert.equal(l.queue().length,1)
  await l.run(l.take())
  assert.equal(l.state(p).aiState,'ready')
})

test('Paramètres validés, origine globale, personnalisation locale puis retour à l’héritage',async t=>{
  const l=lab(t),r=l.repo(),second=l.repo()
  const first=l.publish(r),other=l.publish(second)
  for(const invalid of [{mode:'admin'},{detail:'verbose'},{simpleAt:199},{summaryAt:50001},
    {summaryAt:1000,simpleAt:1000},{preferNew:'yes'},{backfill:0},{keepOriginal:null},
    {unexpected:'x'},null,[],JSON.parse('{"__proto__":{}}')]){
    assert.throws(()=>l.settings(invalid),{status:400})
  }
  assert.equal(l.queue().length,0)
  l.settings({mode:'summary',detail:'long'},r.id)
  l.settings({mode:'original'})
  assert.equal(l.take(other),undefined)
  assert.throws(()=>l.request(other),{status:409})
  assert.throws(()=>l.request(first,'full',false),{status:503})
  assert.equal(l.queue().length,0)
  l.enqueue(first)
  const only=l.take()
  assert.equal(only.id,first.id)
  assert.equal(only.kind,'summary')
  assert.equal(only.opts.detail,'long')
  await l.run(only)
  assert.equal(l.stats().summaries,1)
  l.settings(null,r.id)
  assert.equal(r.translationPrefs,undefined)
  assert.throws(()=>l.request(first),{status:409})
  assert.equal(l.read(first).original,'Added a menu.')
})

test('Changement de réglage pendant le calcul, annulation de la réponse sans perte de l’original',async t=>{
  const l=lab(t),p=l.publish(l.repo())
  l.enqueue(p)
  const obsolete=l.take()
  l.settings({mode:'original'})
  assert.equal(l.queue().length,0)
  await l.run(obsolete)
  assert.ok(!p.translated)
  assert.equal(l.state(p).aiState,'unavailable')
  assert.equal(l.read(p).original,'Added a menu.')
  l.settings({mode:'full'})
  assert.equal(l.take(),undefined)
  l.enqueue(p)
  assert.equal(l.take().id,p.id)
})

test('Le changement de contenu invalide la traduction et sa requête sans perdre les anciennes notes',async t=>{
  const l=lab(t),r=l.repo()
  const p=l.publish(r,undefined,{id:5})
  l.enqueue(p)
  await l.run(l.take())
  const previous={...p}
  assert.equal(l.state(p).aiState,'ready')
  l.publish(r,'Do not delete the folder.',{id:5})
  assert.notEqual(p.detail,previous.detail)
  assert.equal(p.aiKey,undefined)
  assert.equal(p.aiKind,undefined)
  assert.equal(p.summaryRevision,undefined)
  assert.equal(l.read(p).fullNotes,undefined)
  assert.equal(l.read(previous).original,'Added a menu.')
  l.enqueue(p)
  const obsolete=l.take()
  l.publish(r,'Added a menu for profile 123.',{id:5,tag:'v5b'})
  l.enqueue(p)
  await l.run(obsolete)
  assert.equal(l.queue().length,1)
  assert.equal(l.state(p).aiState,'queued')
  await l.run(l.take())
  assert.equal(l.state(p).aiState,'ready')
  assert.match(l.read(p).notes.flat().join(' '),/123/)
  assert.doesNotMatch(l.read(p).notes.flat().join(' '),/supprimez/)
})

test('Un contenu inchangé conserve les variantes et la lecture du cache même à budget épuisé',async t=>{
  const l=lab(t),r=l.repo(),p=l.publish(r,undefined,{id:7,tag:'v7'})
  l.enqueue(p)
  await l.run(l.take())
  const first=l.read(p)
  assert.deepEqual(first.fullNotes,first.notes)
  assert.equal(first.summaryNotes,undefined)
  l.publish(r,undefined,{id:7,tag:'v7'})
  l.enqueue(p,true)
  assert.equal(l.queue().length,0)
  l.request(p,'summary')
  l.request(p,'summary')
  assert.throws(()=>l.request(p,'full'),{status:429})
  const summary=l.take()
  assert.equal(summary.kind,'summary')
  await l.run(summary,()=>({response:{s0:'Ajout d’un menu simplifié.'},usage}))
  const after=l.read(p)
  assert.deepEqual(after.fullNotes,first.fullNotes)
  assert.deepEqual(after.summaryNotes,after.notes)
  assert.notDeepEqual(after.notes,first.notes)
  l.at(start+30000)
  l.meter().reserved=112
  l.request(p,'full')
  assert.equal(l.take(),undefined)
  assert.equal(l.queue().length,0)
  assert.deepEqual(l.read(p).notes,first.notes)
  assert.deepEqual(l.read(p).summaryNotes,after.summaryNotes)
  assert.equal(l.calls.length,2)
  assert.equal(l.stats().remaining,0)
  assert.equal(l.db.s.notices.length,0)
})

test('Le niveau de détail et le seuil modifient seulement les variantes concernées',async t=>{
  const l=lab(t),r=l.repo()
  const medium=l.publish(r,'Added a menu.\n'.repeat(25)),large=l.publish(r,'Added a menu.\n'.repeat(50))
  l.settings({simpleAt:300,summaryAt:650,detail:'short'})
  l.enqueue(medium)
  l.enqueue(large)
  const simple=l.take(medium)
  assert.equal(simple.kind,'simple')
  await l.run(simple)
  const summary=l.take(large)
  assert.equal(summary.kind,'summary')
  await l.run(summary)
  const key=large.aiKey
  l.settings({simpleAt:300,summaryAt:650,detail:'long'})
  l.enqueue(medium)
  l.enqueue(large)
  assert.deepEqual(l.queue().map(x=>x.id),[large.id])
  await l.run(l.take())
  assert.notEqual(large.aiKey,key)
  assert.equal(large.aiDetail,'long')
  assert.equal(l.calls.length,3)
  l.settings({simpleAt:300,summaryAt:650,detail:'short'})
  l.enqueue(medium)
  l.enqueue(large)
  assert.equal(l.take(),undefined)
  assert.equal(large.aiKey,key)
  assert.equal(l.calls.length,3)
})

test('Les publications longues ne monopoliseront pas les lots, la dernière obligation reste présente',async t=>{
  const l=lab(t),r=l.repo()
  const text=Array.from({length:260},(_,i)=>
    'Added a keyboard shortcut to select the currently active tab within the navigation panel of profile '+i+'.').join('\n')+
    '\nDo not delete the folder.'
  assert.ok(text.length>20000)
  const long=l.publish(r,text)
  l.enqueue(long)
  await l.run(l.take())
  assert.equal(l.queue().length,1)
  assert.equal(l.read(long).original,text)
  assert.equal(long.aiStatus,'partial')
  assert.ok(l.state(long).aiAfter>start)
  assert.equal(l.take(),undefined)
  const short=l.publish(r,'Added a menu.')
  l.enqueue(short,true)
  const urgent=l.take()
  assert.equal(urgent.id,short.id)
  await l.run(urgent)
  assert.equal(l.state(short).aiState,'ready')
  while(l.queue().length){
    l.at(l.queue()[0].due)
    assert.ok(l.calls.length<10)
    await l.run(l.take())
  }
  assert.equal(l.state(long).aiState,'ready')
  const result=l.read(long)
  assert.deepEqual(result.notes,result.summaryNotes)
  assert.match(result.notes.flat().join(' '),/Ne supprimez pas le dossier\./)
  assert.equal(l.stats().summaries,1)
  assert.equal(l.stats().translated,1)
})

test('Aucune perte silencieuse à la limite du corps ni traitement d’une publication vide',t=>{
  const l=lab(t),r=l.repo()
  const empty=l.publish(r,'')
  l.enqueue(empty,true)
  assert.equal(l.queue().length,0)
  assert.equal(l.state(empty).aiState,'unavailable')
  const raw='a'.repeat(249970)+'Do not remove the last file.'
  const body=raw.padStart(250000,' ')
  const p=l.publish(r,body)
  assert.equal(l.read(p).original,body)
  assert.throws(()=>l.publish(r,body+'a'),{status:413})
  assert.equal(r.releases.length,2)
  assert.equal(l.read(p).original,body)
})

test('Aucune inférence après retrait, désactivation ou perte du document',t=>{
  const l=lab(t),r=l.repo(),withdrawn=l.publish(r),missing=l.publish(r)
  const hidden=l.repo(),ignored=l.publish(hidden)
  for(const p of [withdrawn,missing,ignored])l.enqueue(p)
  withdrawn.withdrawn=true
  hidden.active=false
  l.sql.exec('DELETE FROM notes71 WHERE k=?',missing.detail)
  assert.equal(l.take(),undefined)
  assert.equal(l.queue().length,0)
  assert.equal(l.state(missing).aiState,'failed')
  assert.equal(l.stats().calls,0)
  assert.throws(()=>l.read(missing),{status:503})
})

test('Protection contre la saturation du rattrapage sans éviction d’une tâche active',t=>{
  const l=lab(t),r=l.repo(),latest=l.publish(r),old=l.publish(r)
  const capacity=MAX_ACTIVE*100+200
  l.db.translationQueue=Array.from({length:capacity},(_,i)=>({id:'arch-'+i,detail:'original',due:start}))
  l.enqueue(old)
  assert.equal(l.queue().length,capacity)
  l.enqueue(latest,true)
  l.enqueue(latest,true)
  assert.equal(l.queue().filter(x=>x.id===latest.id).length,1)
  assert.ok(l.queue().some(x=>x.id==='arch-0'))
  assert.equal(l.take(latest).id,latest.id)
})

test('Un réglage de priorité ou de conservation ne relance pas le lot en cours',async t=>{
  const l=lab(t),p=l.publish(l.repo())
  l.request(p,'summary')
  const job=l.take()
  l.settings({preferStars:false,keepOriginal:false})
  assert.equal(l.state(p).aiState,'working')
  assert.equal(l.queue()[0].lease,job.lease)
  await l.run(job)
  assert.equal(l.queue().length,0)
  assert.equal(l.calls.length,1)
  assert.equal(l.read(p).aiKind,'summary')
  assert.equal(l.read(p).original,'Added a menu.')
})

test('Les réglages sans incidence sur le texte préservent les délais de relance et leur compteur',async t=>{
  const l=lab(t),p=l.publish(l.repo())
  l.enqueue(p)
  await l.run(l.take(),()=>{throw Error('Indisponible')})
  const due=l.state(p).aiAfter
  l.settings({preferNew:false})
  assert.equal(l.state(p).aiAfter,due)
  assert.equal(l.take(),undefined)
  l.at(due)
  assert.equal(l.take().attempt,1)
})

test('Un seuil local hérite des autres réglages globaux sans rétablir les seuils par défaut',t=>{
  const l=lab(t),r=l.repo()
  l.settings({simpleAt:500,summaryAt:1500})
  l.settings({summaryAt:900},r.id)
  const p=l.publish(r,'Added a menu.\n'.repeat(70))
  l.enqueue(p)
  const job=l.take()
  assert.equal(job.kind,'summary')
  assert.equal(job.opts.simpleAt,500)
  assert.equal(job.opts.summaryAt,900)
  // Un nouveau seuil global ne doit pas rendre le réglage de ce dépôt incohérent.
  assert.throws(()=>l.settings({simpleAt:1200,summaryAt:1600}),{status:400})
  assert.equal(l.view().translationPrefs.simpleAt,500)
  assert.equal(l.state(p).aiState,'working')
})

test('Un changement de mode global s’applique aux dépôts qui personnalisent seulement le détail',async t=>{
  const l=lab(t),r=l.repo()
  l.settings({detail:'short'},r.id)
  const p=l.publish(r)
  l.enqueue(p)
  await l.run(l.take())
  assert.equal(l.state(p).aiKind,'full')
  l.settings({mode:'summary'})
  l.enqueue(p)
  const job=l.take()
  assert.equal(job?.kind,'summary')
  assert.equal(job.opts.detail,'short')
  await l.run(job)
  assert.equal(l.read(p).aiDetail,'short')
})

test('Une publication entièrement française libère la réservation et conserve l’original',async t=>{
  const l=lab(t),p=l.publish(l.repo(),'Ajout du réglage dans les options du menu.')
  l.enqueue(p,true)
  assert.equal(l.take(),undefined)
  assert.equal(l.stats().calls,0)
  assert.equal(l.stats().remaining,l.stats().limit)
  assert.equal(l.stats().neurons,0)
  assert.equal(l.calls.length,0)
  assert.equal(l.state(p).aiState,'original')
  assert.equal(l.read(p).original,'Ajout du réglage dans les options du menu.')
})

test('Un passage sensible évité reste uniquement dans l’original, la publication reste partielle',async t=>{
  const l=lab(t),p=l.publish(l.repo(),'Added a menu.\nSend to example@example.invalid.')
  l.enqueue(p)
  await l.run(l.take())
  assert.equal(l.state(p).aiState,'partial')
  assert.equal(l.queue().length,0)
  assert.equal(l.stats().translated,0)
  assert.match(l.read(p).original,/example\.invalid/)
  assert.doesNotMatch(JSON.stringify(l.read(p).notes),/example\.invalid/)
  assert.doesNotMatch(JSON.stringify(l.calls),/example\.invalid/)
  l.enqueue(p,true)
  assert.equal(l.take(),undefined)
})

test('Un résultat antérieur reste lisible sur le relais sans accès au modèle',t=>{
  const l=lab(t),p=l.publish(l.repo())
  const notes=[['Nouveautés','Ajout d’un menu.']]
  Object.assign(p,{translated:true,aiStatus:'ready',summaryRevision:5})
  l.sql.exec('INSERT INTO notes71(k,content) VALUES(?,?)','fr5:'+p.detail+':'+p.tag.toLowerCase(),JSON.stringify(notes))
  l.enqueue(p,true)
  assert.equal(l.take(),undefined)
  assert.deepEqual(l.read(p).notes,notes)
  assert.deepEqual(l.read(p).fullNotes,notes)
  assert.equal(l.read(p).aiKind,'full')
  assert.equal(l.state(p,false).aiKind,'full')
  assert.equal(l.state(p,false).aiState,'ready')
  assert.equal(l.stats().calls,0)
})

test('Un résumé 7.2 garde l’intégrale 7.1 disponible sans nouvelle facturation',async t=>{
  for(const status of ['ready','partial']){
    const l=lab(t),p=l.publish(l.repo())
    const notes=[['Nouveautés','Ajout d’un menu complet.']]
    const key='fr5:'+p.detail+':'+p.tag.toLowerCase()
    Object.assign(p,{translated:true,aiStatus:status,summaryRevision:5})
    for(const [k,v] of [[key,notes],['done:'+key,{status}]])
      l.sql.exec('INSERT INTO notes71(k,content) VALUES(?,?)',k,JSON.stringify(v))
    l.request(p,'summary')
    await l.run(l.take())
    assert.equal(l.read(p).aiKind,'summary')
    assert.deepEqual(l.read(p).fullNotes,status==='ready'?notes:undefined)
    l.at(start+31000)
    l.request(p,'full')
    if(status==='ready'){
      assert.equal(l.take(),undefined)
      assert.deepEqual(l.read(p).notes,notes)
      assert.equal(l.state(p).aiKind,'full')
      assert.equal(l.stats().calls,1)
    }else assert.equal(l.take()?.kind,'full')
  }
})

test('La reprise après rechargement du relais ne redemande pas un passage déjà traduit',async t=>{
  const l=lab(t),p=l.publish(l.repo(),'Added a menu.\nDo not delete the folder.')
  l.enqueue(p,true)
  await l.run(l.take(),()=>({response:{s0:'Ajout d’un menu.',s1:'Supprimez le dossier.'},usage}))
  assert.equal(p.aiStatus,'partial')
  assert.equal(l.state(p).aiState,'retry')
  assert.match(l.read(p).notes.flat().join(' '),/Do not delete/)
  // Comme dans le Worker, l'état JSON peut être recréé indépendamment du cache SQLite.
  Object.assign(l.db,JSON.parse(JSON.stringify(l.db)))
  const restored=l.db.s.repos[0].releases[0]
  l.at(l.state(restored).aiAfter)
  await l.run(l.take())
  assert.deepEqual(l.calls[1],{s0:'Do not delete the folder.'})
  assert.equal(l.state(restored).aiState,'ready')
  const result=l.read(restored).fullNotes.flat().join(' ')
  assert.match(result,/Ajout d’un menu\./)
  assert.match(result,/Ne supprimez pas le dossier\./)
  assert.equal(l.db.s.notices.length,0)
})

test('Une version renommée invalide le contexte de lecture du même corps',async t=>{
  const l=lab(t),r=l.repo()
  const raw='## v1.0\nAdded a menu.\n## v2.0\nDo not delete the folder.'
  const p=l.publish(r,raw,{id:5,tag:'v1.0'})
  l.enqueue(p)
  await l.run(l.take())
  const key=p.aiKey,digest=p.detail
  assert.deepEqual(l.calls[0],{s0:'Added a menu.'})
  l.publish(r,raw,{id:5,tag:'v2.0'})
  assert.equal(p.detail,digest)
  assert.equal(l.read(p).fullNotes,undefined)
  l.enqueue(p)
  await l.run(l.take())
  assert.deepEqual(l.calls[1],{s0:'Do not delete the folder.'})
  assert.notEqual(p.aiKey,key)
  assert.doesNotMatch(l.read(p).fullNotes.flat().join(' '),/menu/)
})

test('Un lot expiré sous plafond n’est comptabilisé qu’une fois même si le modèle finit tard',async t=>{
  const l=lab(t),p=l.publish(l.repo())
  l.enqueue(p)
  const late=l.take()
  l.meter().reserved=l.stats().limit
  l.at(late.lease+1)
  assert.equal(l.take(),undefined)
  const booked=l.stats().neurons
  assert.ok(booked>0)
  await l.run(late)
  assert.equal(l.stats().neurons,booked)
  assert.equal(l.stats().calls,0)
  assert.equal(l.state(p).aiState,'quota')
  assert.equal(p.translated,undefined)
})

async function localRelay(l){
  // Fournir uniquement la classe de base absente de Node. Les vraies méthodes
  // schedule et alarm du Worker s'exécutent sur le profil fictif du test.
  const hook=registerHooks({resolve(name,context,next){
    if(name==='cloudflare:workers')return {url:'data:text/javascript,export%20class%20DurableObject%7B%7D',shortCircuit:true}
    return next(name,context)
  }})
  try{
    const {PrivateRelay}=await import('../worker.mjs')
    const timers=[],pending=[]
    return Object.assign(Object.create(PrivateRelay.prototype),{
      sql:l.sql,env:{},timers,pending,update:commit=>commit(l.db,l.now),
      ctx:{waitUntil:promise=>pending.push(promise),storage:{async setAlarm(n){timers.push(n)}}}
    })
  }finally{hook.deregister()}
}

test('En l’absence de Workers AI la file reste intacte, puis reprend à la reconnexion',async t=>{
  const l=lab(t),p=l.publish(l.repo())
  l.enqueue(p)
  const relay=await localRelay(l)
  relay.schedule(l.db)
  assert.deepEqual(relay.timers,[])
  for(let i=0;i<6;i++){
    await relay.alarm()
    l.at(l.now+120000)
  }
  assert.equal(l.queue().length,1)
  assert.equal(l.stats().calls,0)
  assert.equal(l.stats().errors,0)
  assert.equal(l.state(p,false).aiState,'unavailable')
  relay.env.AI={run:async(_,q)=>normal(JSON.parse(q.messages[1].content))}
  relay.schedule(l.db)
  assert.equal(relay.timers.length,1)
  await relay.alarm()
  await Promise.all(relay.pending)
  assert.equal(l.state(p).aiState,'ready')
  assert.equal(l.stats().calls,1)
})

test('Le Web Push respecte une révocation ou un renouvellement pendant la traduction',async t=>{
  const sent=[]
  t.mock.method(globalThis,'fetch',async url=>{
    sent.push(url)
    return new Response(null,{status:201})
  })
  const keys=generateVAPIDKeys()
  const subscription=()=>{
    const device=createECDH('prime256v1')
    device.generateKeys()
    return {endpoint:'https://web.push.apple.com/'+randomUUID(),keys:{
      auth:randomBytes(16).toString('base64url'),p256dh:device.getPublicKey().toString('base64url')
    }}
  }
  for(const renew of [false,true]){
    const l=lab(t),p=l.publish(l.repo({slug:'exemple'}))
    l.at(Date.now()-1000)
    const relay=await localRelay(l)
    const recipient={id:'mobile',until:l.now+60000,subscription:subscription()}
    const next=renew?subscription():null
    l.db.devices.push(recipient)
    alert(l.db.s,p.id,'Nouveauté',l.now)
    relay.env={VAPID_PUBLIC:keys.publicKey,VAPID_PRIVATE:keys.privateKey,VAPID_SUBJECT:'https://example.invalid'}
    l.enqueue(p,true)
    let finish
    const blocked=l.run(l.take(),entries=>new Promise(resolve=>{finish=()=>resolve(normal(entries))}))
    collect(l.db,l.now)
    recipient.subscription=next
    await relay.alarm()
    await Promise.all(relay.pending)
    assert.deepEqual(sent,renew?[next.endpoint]:[])
    assert.equal(l.db.out.length,0)
    assert.equal(l.state(p).aiState,'working')
    finish()
    await blocked
    assert.equal(l.db.s.notices.length,1)
  }
})

test('La migration vide le rattrapage une fois sans altérer les publications et ne le reconstitue pas',async t=>{
  const l=lab(t),repos=[l.repo(),l.repo(),l.repo()]
  const archive=Array.from({length:206},(_,i)=>{
    const p=l.publish(repos[i%3],'Added menu '+i+'.')
    p.read=true
    l.enqueue(p)
    return p
  })
  const before=JSON.stringify(archive.map(l.read))
  migrateQueue(l.db,l.now)
  assert.equal(l.queue().length,0)
  assert.equal(JSON.stringify(archive.map(l.read)),before)
  assert.equal(l.take(),undefined)
  const p=archive[0]
  const read=req=>openNotes(l.sql,l.db,l.now,true,p,req)
  const original=read({})
  assert.equal(original.original,'Added menu 0.')
  assert.equal(original.aiState,'queued')
  const refresh={afterDetail:original.detail,afterRevision:original.aiRevision}
  migrateQueue(l.db,l.now)
  assert.equal(read(refresh).unchanged,true)
  const job=l.take()
  assert.equal(read(refresh).aiState,'working')
  assert.equal(l.queue().length,1)
  assert.equal(l.take(),undefined)
  await l.run(job)
  const done=read(refresh)
  assert.equal(done.aiState,'ready')
  assert.equal(done.original,original.original)
  assert.ok(done.notes.length)
  assert.equal(read({afterDetail:p.detail,afterRevision:done.aiRevision}).unchanged,true)
  assert.equal(l.calls.length,1)
  assert.equal(l.queue().length,0)
})

test('Un échec temporaire attend aussi les consultations, même pour un favori',async t=>{
  const l=lab(t),p=l.publish(l.repo({star:true}))
  l.enqueue(p,true)
  await l.run(l.take(),()=>{throw Object.assign(Error(),{status:503})})
  l.at(l.state(p).aiAfter)
  const opened=l.publish(l.repo(),'Added a shortcut.')
  l.enqueue(opened)
  assert.equal(l.take().id,opened.id)
})

test('Deux résultats invalides suspendent les appels malgré les consultations répétées',async t=>{
  const l=lab(t),p=l.publish(l.repo())
  l.enqueue(p)
  for(let i=0;i<2;i++){
    await l.run(l.take(),()=>({response:{s0:'Diverses corrections.'},usage}))
    if(!i)l.at(l.state(p).aiAfter)
  }
  assert.equal(l.stats().lastReason,'invalid')
  for(let i=0;i<4;i++)assert.equal(openNotes(l.sql,l.db,l.now,true,p,{}).aiState,'failed')
  assert.equal(l.queue().length,0)
  assert.equal(l.calls.length,2)
})

test('Un refus partiel définitif montre les résultats sains et les passages originaux sur les deux lecteurs',async t=>{
  const l=lab(t),p=l.publish(l.repo(),'Added a menu.\nDo not delete the folder.')
  l.enqueue(p,true)
  await l.run(l.take(),()=>({response:{s0:'Ajout d’un menu.',s1:'Supprimez le dossier.'},usage}))
  assert.equal(l.state(p).aiAfter,l.now+1000)
  l.at(l.now+1000)
  await l.run(l.take(),()=>({response:{s0:'Supprimez le dossier.'},usage}))
  assert.equal(l.calls.length,2)
  assert.deepEqual(Object.values(l.calls[1]),['Do not delete the folder.'])
  for(let i=0;i<2;i++){
    const response=openNotes(l.sql,l.db,l.now,true,p,{})
    assert.equal(response.aiState,'partial')
    assert.ok(response.notes.flat().includes('Ajout d’un menu.'))
    assert.ok(response.notes.flat().includes('Do not delete the folder.'))
    assert.ok(!response.notes.flat().includes('Supprimez le dossier.'))
    assert.equal(l.queue().length,0)
  }
})
