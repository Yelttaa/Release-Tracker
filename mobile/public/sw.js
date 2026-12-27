const cache='tracker-shell-v71b'
const assets=['/','/style.css','/app.js','/art.js','/ui.js','/versions.js','/outbox.js','/pages.js','/logo.svg','/apple.png','/192.png','/512.png','/app.webmanifest']
self.addEventListener('install',event=>event.waitUntil((async()=>{
  const shell=await caches.open(cache)
  await shell.addAll(assets)
  await self.skipWaiting()
})()))
self.addEventListener('activate',event=>event.waitUntil((async()=>{
  for(const key of await caches.keys())if(key.startsWith('tracker-shell-')&&key!==cache)await caches.delete(key)
  await self.clients.claim()
})()))
self.addEventListener('fetch',event=>{
  const url=new URL(event.request.url)
  if(event.request.method!=='GET'||url.origin!==self.location.origin||!assets.includes(url.pathname))return
  event.respondWith((async()=>{
    const shell=await caches.open(cache)
    try{
      const response=await fetch(event.request)
      if(response.ok)await shell.put(url.pathname,response.clone())
      return response
    }catch{
      return (await shell.match(url.pathname))||Response.error()
    }
  })())
})
const valid=value=>typeof value==='string'&&/^[\w-]{1,60}$/.test(value)
self.addEventListener('push',event=>event.waitUntil((async()=>{
  let data
  try{data=event.data.json()}catch{data={}}
  const release=valid(data?.release)?data.release:null
  const badge=Number.isSafeInteger(data?.unread)&&data.unread>=0?data.unread:null
  const expiry=/^expiry-(30|7|1|0)$/.exec(data?.type||'')
  const type=expiry?'expiry':['digest','test','health','withdrawn','failure','zip','transfer','reminder'].includes(data?.type)?data.type:'release'
  const summary=/^\d+ publication\(s\) en 24 h · \d+ non lue\(s\)$/.test(data?.summary)?data.summary:'Ton récapitulatif est disponible.'
  const body={digest:summary,expiry:expiry?.[1]==='0'?'Accès GitHub expiré. Consulte les réglages.':'Renouvellement GitHub · J−'+expiry?.[1]+'. Consulte les réglages.',
    test:'Touche pour ouvrir la fiche de la publication.',health:'Changement de disponibilité du suivi.',withdrawn:'Une publication a été retirée.',failure:'Transfert interrompu. Consulte les transferts pour réessayer.',zip:'ZIP téléchargé et vérifié sur le PC.',transfer:'Téléchargement et extraction terminés sur le PC.',
    reminder:'Rappel de publication disponible.',release:'Une nouvelle alerte est disponible.'}[type]
  await self.registration.showNotification(type==='test'?'[TEST V7] Release Tracker':'Release Tracker',{
    body,icon:'/192.png',tag:type+'-'+(release||'inbox'),data:{release,expiry:!!expiry}
  })
  if(badge!==null)try{await self.navigator.setAppBadge?.(badge)}catch{}
})()))
self.addEventListener('notificationclick',event=>{
  event.notification.close()
  event.waitUntil((async()=>{
    const id=event.notification.data?.release
    const target=new URL(event.notification.data?.expiry?'/#settings':valid(id)?'/#p/'+id:'/#bell',self.location.origin)
    const windows=await self.clients.matchAll({type:'window',includeUncontrolled:true})
    const app=windows.find(c=>new URL(c.url).origin===target.origin&&new URL(c.url).pathname==='/')
    if(!app)return self.clients.openWindow(target.href)
    if(valid(id))app.postMessage({release:id})
    else await app.navigate(target.href)
    return app.focus()
  })())
})
