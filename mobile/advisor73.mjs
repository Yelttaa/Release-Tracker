// Avis facultatif. Les groupes et indices proviennent de la documentation et de
// l'archive publiques. Aucun texte, chemin, nom ou identifiant du profil ne passe.
import {createHash} from 'node:crypto'

const model='@cf/meta/llama-3.3-70b-instruct-fp8-fast'
const structures=['manual','plugins','scripts','mods','bin','lib','resources','assets','config','root','nested','unknown']
const kinds=['asi','luau','lua','dll','pak','config','data','resource','installer','mixed','unknown']
const warnings=['clean','remove','reset','breaking','dependency','intermediate','conflict','installer']
const targets=['plugins','scripts','mods']
const signals=[...warnings,...targets,'replace','merge','manual','preserve','unknown']
const reasons=['structure','guide','type','preserve','ambiguity','dependency','installer','conflict']
const dayMs=86400000
const unavailable=reason=>({available:false,advisoryOnly:true,reason})
const advice=plan=>({available:true,advisoryOnly:true,plan})
const shape=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&
  Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k))

function project(v){
  if(!shape(v,['groups','signals'])||!Array.isArray(v.groups)||!Array.isArray(v.signals)||
    !v.groups.length||v.groups.length>8||v.signals.length>12||
    new Set(v.signals).size!==v.signals.length||![...v.signals].every(s=>signals.includes(s)))return
  const groups=[]
  for(const g of v.groups){
    if(!shape(g,['id','structure','kind'])||g.id!==groups.length||
      !structures.includes(g.structure)||!kinds.includes(g.kind))return
    groups.push({id:groups.length,structure:g.structure,kind:g.kind})
  }
  return {groups,signals:[...v.signals].sort()}
}

function checked(input,output){
  if(!shape(output,['plan'])||!Array.isArray(output.plan)||output.plan.length!==input.groups.length)return
  const plan=[]
  const flags=input.signals
  const guide=flags.filter(f=>targets.includes(f))
  const prerequisite=flags.includes('dependency')
  const blocked=flags.some(f=>warnings.includes(f)&&f!=='dependency')
  for(const g of input.groups){
    const row=output.plan[g.id]
    if(!shape(row,['id','target','reason'])||row.id!==g.id||!reasons.includes(row.reason))return
    const {id,target,reason}=row
    const installer=g.kind==='installer'
    if(reason==='dependency'&&!flags.includes('dependency')||
      reason==='conflict'&&!flags.includes('conflict')||
      reason==='installer'&&!installer&&!flags.includes('installer'))return
    // Un dossier assorti d'un doute explicite ne constitue pas un conseil
    // exploitable. Ne jamais le renvoyer ni le conserver comme destination.
    if(reason==='ambiguity'&&targets.includes(target)){
      plan.push({id,target:'manual',reason})
      continue
    }
    if(target==='manual'){
      if(!['dependency','ambiguity','installer','conflict'].includes(reason))return
    }else if(target==='preserve'){
      if(installer||reason!=='preserve')return
    }else{
      if(!targets.includes(target)||blocked||
        ['config','data','installer','unknown','mixed'].includes(g.kind)||g.structure==='config')return
      // Une correspondance doit être explicable avec les seuls indices fournis.
      const type={asi:'plugins',luau:'scripts',lua:'scripts'}[g.kind]
      const folder=targets.includes(g.structure)?g.structure:null
      if(type&&type!==target||folder&&folder!==target||guide.length&&!guide.includes(target))return
      // Si le guide mentionne plusieurs destinations, exiger un indice propre au groupe.
      if(guide.length>1&&!folder&&!type)return
      // Une suggestion conditionnelle peut expliquer la destination sans jamais
      // valider le prérequis. Exiger le guide ET un autre indice indépendant.
      if(prerequisite){
        if(reason!=='dependency'||!guide.includes(target)||!(type||folder))return
      }else if(!(reason==='guide'&&flags.includes(target)||reason==='structure'&&g.structure===target||
                reason==='type'&&type===target))return
    }
    plan.push({id,target,reason})
  }
  // Ne pas expliquer une partie seulement d'un guide à plusieurs destinations.
  if(guide.length>1&&plan.some(r=>targets.includes(r.target))&&
    guide.some(target=>!plan.some(row=>row.target===target)))return
  return plan
}

const instructions=[
  'Advise on public archive groups. Return one JSON row per group in order, same integer id. Signals come from public guides and updates.',
  'Priority: installer files => manual/installer. Config or data => preserve/preserve. Unknown or mixed => manual/ambiguity.',
  'Conflicting evidence or clean/remove/reset/breaking/intermediate/conflict/installer signals => manual/ambiguity.',
  'For remaining groups, evidence for a target is a matching structure, guide signal or type (asi=>plugins, lua/luau=>scripts).',
  'If dependency is signaled, suggest the target with reason dependency ONLY if both a matching guide signal and matching structure or type support it. Otherwise manual/dependency.',
  'Without a dependency, give the supported target and reason structure, guide or type. If uncertain use manual/ambiguity.'
].join(' ')

// Le schéma limite la génération. La validation indépendante reste obligatoire
// même si le fournisseur renvoie du JSON conforme au schéma demandé.
function outputFormat(input){
  const count=input.groups.length
  const allowed=input.signals.includes('dependency')?
    reasons.filter(v=>!['type','structure','guide'].includes(v)):reasons
  const items={type:'object',additionalProperties:false,required:['id','target','reason'],
    properties:{id:{type:'integer',minimum:0,maximum:count-1},
      target:{type:'string',enum:[...targets,'manual','preserve']},reason:{type:'string',enum:allowed}}}
  return {type:'json_schema',json_schema:{type:'object',additionalProperties:false,required:['plan'],
    properties:{plan:{type:'array',minItems:count,maxItems:count,items}}}}
}

// Réservation atomique avant tout appel. La traduction conserve ses 8 500 neurones.
// Quatre tentatives par jour UTC, échecs compris. Estimation majorée de 200 chacune
// pour 2 600 caractères ASCII maximum en entrée et 320 jetons en sortie.
export function reserveAdvice(db,now,value,configured){
  const input=project(value)
  if(!input)return unavailable('invalid')
  if(input.groups.length===1&&targets.includes(input.groups[0].structure)&&
    !['mixed','unknown','installer'].includes(input.groups[0].kind)&&
    input.signals.every(s=>s==='replace'||s===input.groups[0].structure))return unavailable('simple')
  const content=JSON.stringify(input)+JSON.stringify(outputFormat(input))
  if(content.length+instructions.length>2600)return unavailable('invalid')
  const key=createHash('sha256').update(model+instructions+content).digest('hex')
  const day=Math.floor(now/dayMs)
  const meter=db.advisor73??{calls:0,day,cache:[]}
  const hit=meter.cache.find(c=>c.key===key&&c.until>now)
  const prior=hit&&checked(input,{plan:hit.plan})
  if(prior)return advice(prior)
  if(!configured)return unavailable('unsupported')
  const ai=db.ai?.day===day?db.ai:null
  if(db.translationQueue?.length||db.aiBusy>now||ai?.held||ai?.pause>now||db.out?.length||db.scanning>now)
    return unavailable('translations')
  if(ai?.quota||(ai?.neurons||0)>=8500)return unavailable('budget')
  if(meter.busy?.until>now)return unavailable('unavailable')
  if(day!==meter.day){meter.day=day;meter.calls=0;delete meter.exhausted}
  if(meter.calls>=4||meter.exhausted)return unavailable('budget')
  const lease=day+'-'+(++meter.calls)
  meter.busy={lease,until:now+30000}
  db.advisor73=meter
  return {input,key,lease}
}

async function propose(ai,input){
  let timer
  try{
    const reply=await Promise.race([
      ai.run(model,{messages:[{role:'system',content:instructions},{role:'user',content:JSON.stringify(input)}],
        temperature:0,max_tokens:320,response_format:outputFormat(input)}),
      new Promise(resolve=>{timer=setTimeout(resolve,8000)})
    ])
    const raw=reply?.response
    if(typeof raw==='string'&&raw.length>4096)return
    return checked(input,typeof raw==='string'?JSON.parse(raw):raw)
  }catch(error){if(Number(error?.code)===3036)return 'budget'}
  finally{clearTimeout(timer)}
}

// Seul le cache interne est modifié. Aucun accès aux commandes, règles ou dossiers.
export async function resolveAdvice(relay,reservation){
  if(!reservation.lease)return reservation
  const {input,key,lease}=reservation
  const plan=await propose(relay.env.AI,input)
  return relay.update((db,now)=>{
    const meter=db.advisor73
    if(meter?.busy?.lease!==lease)return unavailable('unavailable')
    const expired=meter.busy.until<=now
    delete meter.busy
    if(plan==='budget'&&!expired){meter.exhausted=true;return unavailable('budget')}
    if(!plan||expired)return unavailable('unavailable')
    meter.cache=[{key,plan,until:now+30*dayMs},...meter.cache.filter(c=>c.key!==key&&c.until>now)].slice(0,16)
    return advice(plan)
  })
}
