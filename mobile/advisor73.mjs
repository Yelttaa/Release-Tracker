// Avis facultatif. Groupes de l'archive, consignes publiques et états agrégés
// de vérification. Aucun texte, chemin, nom ou identifiant du profil ne passe.
import {createHash} from 'node:crypto'

const model='@cf/meta/llama-3.3-70b-instruct-fp8-fast'
const structures=['manual','plugins','scripts','mods','bin','lib','resources','assets','config','root','nested','unknown']
const kinds=['asi','luau','lua','dll','pak','config','data','resource','installer','mixed','unknown']
const warnings=['clean','remove','reset','breaking','intermediate','conflict','installer','layout_changed','prereqs_missing']
const targets=['plugins','scripts','mods']
const signals=[...warnings,...targets,'dependency','replace','merge','manual','preserve','unknown','prereqs_verified','layout_stable']
const blockedBy=flags=>flags.some(f=>warnings.includes(f))
const conditional=flags=>flags.includes('dependency')&&!flags.includes('prereqs_verified')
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
  const flags=new Set(v.signals)
  if((flags.has('prereqs_verified')||flags.has('prereqs_missing'))&&!flags.has('dependency')||
    flags.has('prereqs_verified')&&flags.has('prereqs_missing')||
    flags.has('layout_stable')&&flags.has('layout_changed'))return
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
  const blocked=blockedBy(flags)
  for(const g of input.groups){
    const row=output.plan[g.id]
    if(!shape(row,['id','target','reason'])||row.id!==g.id||!reasons.includes(row.reason))return
    const {id,target,reason}=row
    const installer=g.kind==='installer'
    if(reason==='dependency'&&!conditional(flags)||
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
      // Une consigne générique ne doit pas masquer un prérequis que le PC
      // a déjà identifié comme manquant pour les composants de l'archive.
      if(reason==='ambiguity'&&flags.includes('prereqs_missing')&&
        ['asi','dll','luau','lua','pak'].includes(g.kind)){
        plan.push({id,target,reason:'dependency'})
        continue
      }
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
      if(flags.includes('dependency')&&(!guide.includes(target)||!(type||folder)))return
      if(conditional(flags)){
        if(reason!=='dependency')return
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
  'Advice only. Return one JSON row per archive group in order, same integer id. Apply first matching rule.',
  'Priority: installer files => manual/installer. Config or data => preserve/preserve. Unknown or mixed => manual/ambiguity.',
  'prereqs_missing => manual/dependency. layout_changed, conflicting evidence or clean/remove/reset/breaking/intermediate/conflict/installer signals => manual/ambiguity.',
  'layout_stable only describes structure. prereqs_verified only confirms prerequisites. Neither overrides warnings.',
  'For remaining groups, evidence for a target is a matching structure, guide signal or type (asi=>plugins, lua/luau=>scripts).',
  'With dependency require both a matching guide signal and matching structure or type. Else manual/ambiguity. Use reason dependency unless prereqs_verified.',
  'Otherwise give the supported target and reason structure, guide or type. If uncertain use manual/ambiguity.'
].join(' ')

// Le schéma limite la génération. La validation indépendante reste obligatoire
// même si le fournisseur renvoie du JSON conforme au schéma demandé.
function outputFormat(input){
  const count=input.groups.length
  const blocked=blockedBy(input.signals)
  const allowed=reasons.filter(v=>v==='dependency'?conditional(input.signals):
    !['type','structure','guide'].includes(v)||!blocked&&!conditional(input.signals))
  const items={type:'object',additionalProperties:false,required:['id','target','reason'],
    properties:{id:{type:'integer',minimum:0,maximum:count-1},
      target:{type:'string',enum:[...(blocked?[]:targets),'manual','preserve']},reason:{type:'string',enum:allowed}}}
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
