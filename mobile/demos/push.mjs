// Transport injectable. Le serveur local n’utilise aucun service de livraison extérieur.
import {createECDH,randomBytes} from 'node:crypto'
import {generateRequestDetails,generateVAPIDKeys} from 'web-push'
import {need} from '../domain.mjs'

export function prepare(subscription,keys,{release,unread}){
  const u=new URL(subscription.endpoint)
  need(u.protocol==='https:'&&u.hostname==='web.push.apple.com'&&!u.username&&!u.password&&!u.port&&!u.hash,'Destination Web Push refusée')
  need(typeof release==='string'&&/^[\w-]{1,60}$/.test(release))
  need(Number.isSafeInteger(unread)&&unread>=0)
  const payload=JSON.stringify({release,unread})
  return generateRequestDetails(subscription,payload,{
    vapidDetails:keys,TTL:3600,urgency:'normal',contentEncoding:'aes128gcm'
  })
}

export function demoGateway(){
  // Identité éphémère et abonnement synthétique. Rien n'est écrit sur disque.
  const key=createECDH('prime256v1')
  key.generateKeys()
  const subscription={
    endpoint:'https://web.push.apple.com/'+randomBytes(20).toString('base64url'),
    keys:{p256dh:key.getPublicKey().toString('base64url'),auth:randomBytes(16).toString('base64url')}
  }
  const credentials={...generateVAPIDKeys(),subject:'mailto:demo@example.invalid'}
  return event=>{
    const packet=prepare(subscription,credentials,event)
    need(packet.method==='POST'&&packet.body?.length>0,'Échec du test Web Push')
    return {encrypted:true,size:packet.body.length}
  }
}
