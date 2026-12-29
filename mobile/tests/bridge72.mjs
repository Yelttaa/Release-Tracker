// Relais en mémoire sur l’entrée standard. Aucune écoute ni communication externe.
import {createInterface} from 'node:readline'
import {randomBytes,randomUUID} from 'node:crypto'
import {hash,initial,route} from '../connected.mjs'

const now=Date.now(),key=randomBytes(32).toString('base64url'),env={PC_HASH:hash(key)},db=initial(now)
let session
function call(path,body,auth){
  const time=Date.now()
  return route(db,{path:'/api/'+path,body:{...body,nonce:randomUUID(),stamp:time},session,auth},env,time)
}
const pc=body=>call('pc',body,'Bearer '+key)
session=call('join',pc({op:'pair'})).cookie
pc({op:'poll',sources:[{repo:'exemple/orbite',bootstrap:[{
  id:1,tag_name:'v1',body:'Plugin LMB de démonstration',published_at:new Date(now-30000).toISOString(),
  assets:[{id:1,name:'module.asi',size:2}]}]}]})
const r=db.s.repos[0]
call('action',{kind:'download',target:r.releases[0].id,value:1})
const {command}=pc({op:'poll',install72:true})
pc({op:'poll',install72:true,ack:command.id,accepted:true,reports:[
  {id:command.id,state:'done',seq:1,bytes:2,speed:0,verified:true,extracted:false,removed:false,count:0}
]})
for await (const line of createInterface({input:process.stdin})){
  const body=JSON.parse(line)
  const result=body.op==='phone'?call('action',{kind:'install-request',target:r.id,value:body.value}):
    body.op==='screen'?call('state',{}):pc(body)
  process.stdout.write(JSON.stringify(result)+'\n')
}
