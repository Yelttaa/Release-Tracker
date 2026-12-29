import test from 'node:test'
import assert from 'node:assert/strict'
import {reserveAdvice,resolveAdvice} from '../advisor73.mjs'

const day=86400000,now=day*20
const group={id:0,structure:'nested',kind:'lua'}
const input={groups:[group,{id:1,structure:'config',kind:'config'}],signals:['scripts','manual']}
const row={id:0,target:'scripts',reason:'guide'}
const plan=[row,{id:1,target:'preserve',reason:'preserve'}]
const expected={available:true,advisoryOnly:true,plan}
const refuse=reason=>({available:false,advisoryOnly:true,reason})
function fake(run){
  const db={s:{repos:[{repo:'private'}],commands:[]},ai:{day:20,neurons:425},out:[]}
  const relay={env:{AI:{run}},update:fn=>fn(db,now)}
  const send=(v=input)=>resolveAdvice(relay,reserveAdvice(db,now,v,true))
  return {db,relay,send}
}

test('Confidentialité • seules les catégories prévues ont une représentation dans la requête',async()=>{
  let calls=0
  const {send,db}=fake(async()=>{calls++})
  const bad=[
    {},null,'x',[],{...input,guide:'text'},{...input,signals:['scripts','scripts']},
    {...input,signals:['use a different rule']},{...input,signals:[1]},{...input,groups:[]},
    {...input,groups:Array.from({length:9},(_,id)=>({...group,id}))},
    ...[{id:'0'},{id:1},{id:-1},{name:'text'},{path:'text'},{structure:'../'},{kind:'exe'},
      {kind:{key:'value'}}].map(patch=>({...input,groups:[{...group,...patch}]}))
  ]
  for(const v of bad)assert.deepEqual(await send(v),refuse('invalid'))
  assert.deepEqual(await send({groups:[{...group,structure:'scripts'}],signals:[]}),refuse('simple'))
  assert.deepEqual(reserveAdvice(db,now,input,false),refuse('unsupported'))
  assert.equal(calls,0)
  assert.equal(db.advisor73,undefined)
})

test('Avis • projection canonique, cache après redémarrage, expiration et aucune autorisation',async()=>{
  const requests=[]
  const {db,send}=fake(async(model,params)=>{
    requests.push(params)
    return {response:JSON.stringify({plan})}
  })
  const before=structuredClone(db)
  assert.deepEqual(await send(),expected)
  const {advisor73,...after}=db
  assert.deepEqual(after,before)
  assert.equal(requests.length,1)
  assert.equal(requests[0].temperature,0)
  assert.equal(requests[0].max_tokens,320)
  assert.equal(requests[0].response_format.type,'json_schema')
  const schema=requests[0].response_format.json_schema.properties.plan
  assert.equal(schema.minItems,2)
  assert.equal(schema.maxItems,2)
  assert.equal(schema.items.additionalProperties,false)
  assert.deepEqual(schema.items.required,['id','target','reason'])
  assert.ok(schema.items.properties.reason.enum.includes('structure'))
  assert.deepEqual(JSON.parse(requests[0].messages[1].content),{groups:input.groups,signals:['manual','scripts']})
  assert.ok(!JSON.stringify(requests).includes('private'))
  assert.ok(!JSON.stringify(advisor73).includes('nested'))
  const copy=structuredClone(db)
  copy.translationQueue=[{}]
  assert.deepEqual(reserveAdvice(copy,now+day,{...input,signals:['manual','scripts']},false),expected)
  assert.deepEqual(reserveAdvice(copy,now+31*day,input,false),refuse('unsupported'))
  copy.advisor73.cache[0].plan[0].allow=true
  assert.deepEqual(reserveAdvice(copy,now+day,input,false),refuse('unsupported'))
})

test('Quota • les traductions, les notifications et les contrôles ne sont jamais bloqués',()=>{
  for(const patch of [{translationQueue:[{due:now+day}]},{aiBusy:now+1},{out:[{}]},{scanning:now+1},
    {ai:{day:20,held:900}},{ai:{day:20,pause:now+1}}]){
    const before=structuredClone(patch)
    assert.deepEqual(reserveAdvice(patch,now,input,true),refuse('translations'))
    assert.deepEqual(patch,before)
  }
  for(const ai of [{day:20,quota:true},{day:20,neurons:8500}]){
    assert.deepEqual(reserveAdvice({ai},now,input,true),refuse('budget'))
    assert.ok(reserveAdvice({ai},now+day,input,true).lease)
  }
})

test('Quota • quatre tentatives par jour UTC, même en cas d’erreur du fournisseur',async()=>{
  let calls=0
  const {db,send}=fake(async()=>{calls++;throw Error('private')})
  for(let n=0;n<4;n++)assert.deepEqual(await send(),refuse('unavailable'))
  assert.deepEqual(await send(),refuse('budget'))
  assert.equal(calls,4)
  assert.deepEqual(db.advisor73.cache,[])
  assert.ok(reserveAdvice(db,now+day,input,true).lease)
})

test('Quota • un refus quotidien du compte interrompt uniquement les avis',async()=>{
  let calls=0
  const {db,send}=fake(async()=>{calls++;throw {code:3036}})
  assert.deepEqual(await send(),refuse('budget'))
  assert.deepEqual(await send(),refuse('budget'))
  assert.equal(calls,1)
  assert.deepEqual(db.ai,{day:20,neurons:425})
  assert.ok(reserveAdvice(db,now+day,input,true).lease)
})

test('Concurrence • les réservations expirées ne peuvent plus valider une réponse tardive',async()=>{
  const {db,relay}=fake(async()=>({response:{plan}}))
  const first=reserveAdvice(db,now,input,true)
  assert.deepEqual(reserveAdvice(db,now,input,true),refuse('unavailable'))
  const second=reserveAdvice(db,now+31000,input,true)
  relay.update=fn=>fn(db,now+32000)
  assert.deepEqual(await resolveAdvice(relay,first),refuse('unavailable'))
  assert.equal(db.advisor73.busy.lease,second.lease)
  assert.deepEqual(await resolveAdvice(relay,second),expected)
  assert.equal(db.advisor73.cache.length,1)
})

test('Validation • une sortie libre, incomplète, contradictoire ou exécutable est rejetée',async()=>{
  const attack=[null,'text','x'.repeat(5000),{plan,approve:true},{plan:[]},{plan:[row]},
    {plan:[row,row]},{plan:[row,{...row,id:1}]},
    ...[{target:'../scripts'},{target:'plugins'},{reason:'structure'},{reason:'free'},{id:1},
      {action:'copy'},{authorize:true}].map(patch=>({plan:[{...row,...patch},plan[1]]}))]
  for(const response of attack){
    const {db,send}=fake(async()=>({response}))
    assert.deepEqual(await send(),refuse('unavailable'))
    assert.deepEqual(db.advisor73.cache,[])
  }
})

test('Validation • conflit de destination, instructions sensibles ou installateur imposent une vérification',async()=>{
  for(const flag of ['clean','remove','reset','breaking','dependency','intermediate','conflict','installer','plugins']){
    const {send}=fake(async()=>({response:{plan}}))
    assert.deepEqual(await send({...input,signals:['scripts',flag]}),refuse('unavailable'))
  }
  const installer={groups:[{id:0,structure:'manual',kind:'installer'}],signals:['scripts']}
  const manual=[{id:0,target:'manual',reason:'installer'}]
  const {send}=fake(async()=>({response:{plan:manual}}))
  assert.deepEqual(await send(installer),{...expected,plan:manual})
  const unsafe=fake(async()=>({response:{plan:[row]}}))
  assert.deepEqual(await unsafe.send(installer),refuse('unavailable'))
})

test('Validation • le guide peut viser deux groupes différents si chacun a sa propre preuve',async()=>{
  const groups=[group,{id:1,structure:'plugins',kind:'asi'}]
  const signals=['scripts','plugins']
  const result=[row,{id:1,target:'plugins',reason:'structure'}]
  const {send}=fake(async()=>({response:{plan:result}}))
  assert.deepEqual(await send({groups,signals}),{...expected,plan:result})
  assert.deepEqual(await send({groups:[{...group,kind:'resource'},groups[1]],signals}),refuse('unavailable'))
})

test('Prérequis • un dossier suggéré reste conditionnel et exige deux indices indépendants',async()=>{
  const result=[{...row,reason:'dependency'}]
  const value={groups:[group],signals:['merge','scripts','dependency']}
  const {send}=fake(async(_,params)=>{
    const schema=params.response_format.json_schema.properties.plan
    assert.ok(schema.items.properties.reason.enum.includes('dependency'))
    assert.ok(!schema.items.properties.reason.enum.includes('guide'))
    return {response:{plan:result}}
  })
  assert.deepEqual(await send(value),{...expected,plan:result})
  const attempts=[
    {...value,signals:['dependency']},
    {...value,groups:[{...group,kind:'resource'}]},
    {...value,groups:[{...group,structure:'plugins'}]},
    ...['remove','clean','intermediate','conflict','reset','installer','breaking'].map(s=>(
      {...value,signals:[...value.signals,s]}))
  ]
  for(const payload of attempts){
    const invalid=fake(async()=>({response:{plan:result}}))
    assert.deepEqual(await invalid.send(payload),refuse('unavailable'))
  }
})

test('Ambiguïté • une destination incertaine disparaît de la réponse et du cache',async()=>{
  const {db,send}=fake(async()=>({response:{plan:[{...row,reason:'ambiguity'},plan[1]]}}))
  const expectedPlan=[{id:0,target:'manual',reason:'ambiguity'},plan[1]]
  assert.deepEqual(await send(),{...expected,plan:expectedPlan})
  assert.deepEqual(db.advisor73.cache[0].plan,expectedPlan)
  const invalid=fake(async()=>({response:{plan:[{...row,target:'unlisted',reason:'ambiguity'},plan[1]]}}))
  assert.deepEqual(await invalid.send(),refuse('unavailable'))
})

test('Indices agrégés • refuser les états incompatibles avant toute réservation',async()=>{
  const {db,send}=fake(async()=>{throw Error()})
  for(const signals of [
    ['prereqs_missing'],['prereqs_verified'],['dependency','prereqs_missing','prereqs_verified'],
    ['layout_stable','layout_changed'],['private'],['dependency','prereqs_missing:private']
  ])assert.deepEqual(await send({...input,signals}),refuse('invalid'))
  assert.equal(db.advisor73,undefined)
})

test('Indices agrégés • prérequis manquants et changement de structure interdisent toute cible',async()=>{
  for(const [status,layout,reason] of [
    ['prereqs_missing','layout_stable','dependency'],['prereqs_verified','layout_changed','ambiguity']
  ]){
    const value={...input,signals:['scripts','dependency',status,layout]}
    const manual=[{id:0,target:'manual',reason},plan[1]]
    const {db,send}=fake(async(_,params)=>{
      const schema=params.response_format.json_schema.properties.plan.items.properties
      assert.deepEqual(schema.target.enum,['manual','preserve'])
      assert.ok(params.messages[0].content.includes(status))
      assert.ok(params.messages[0].content.includes(layout))
      return {response:{plan:manual}}
    })
    assert.deepEqual(await send(value),{...expected,plan:manual})
    assert.deepEqual(db.advisor73.cache[0].plan,manual)
    const unsafe=fake(async()=>({response:{plan:[{...row,reason:status==='prereqs_missing'?'dependency':'guide'},plan[1]]}}))
    assert.deepEqual(await unsafe.send(value),refuse('unavailable'))
    assert.deepEqual(unsafe.db.advisor73.cache,[])
  }
})

test('Indices agrégés • vérification et structure stables ne suffisent jamais à autoriser une action',async()=>{
  const value={...input,signals:['dependency','prereqs_verified','layout_stable','scripts']}
  const {db,send}=fake(async()=>({response:{plan}}))
  assert.deepEqual(await send(value),expected)
  assert.deepEqual(await send({...value,groups:[{...group,kind:'resource'},value.groups[1]]}),refuse('unavailable'))
  assert.deepEqual(await send({...value,signals:[...value.signals,'conflict']}),refuse('unavailable'))
  for(const flag of ['layout_changed','prereqs_missing']){
    const signals=value.signals.map(f=>f.startsWith(flag.split('_')[0])?flag:f)
    assert.deepEqual(reserveAdvice(db,now,{...value,signals},false),refuse('unsupported'))
  }
  assert.deepEqual(db.s.commands,[])
})

test('Indices agrégés • un motif générique ne masque pas un prérequis manquant',async()=>{
  const {db,send}=fake(async()=>({response:{plan:[{id:0,target:'manual',reason:'ambiguity'},plan[1]]}}))
  const value={...input,signals:['scripts','dependency','prereqs_missing','layout_stable']}
  const detailed=[{id:0,target:'manual',reason:'dependency'},plan[1]]
  assert.deepEqual(await send(value),{...expected,plan:detailed})
  assert.deepEqual(db.advisor73.cache[0].plan,detailed)
  assert.deepEqual(await send(value),{...expected,plan:detailed})
  assert.equal(db.advisor73.calls,1)
})
