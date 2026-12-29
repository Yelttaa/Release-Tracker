const cache='tracker-shell-unified-72-translations'
const assets=['/','/style.css','/app.js','/build.js','/art.js','/assets.js','/ui.js','/versions.js','/install72.js','/install-view.js','/translation-view.js','/outbox.js','/pages.js','/logo.svg','/apple.png','/192.png','/512.png','/app.webmanifest']
self.addEventListener('install',event=>event.waitUntil((async()=>{
  const shell=await caches.open(cache)
  await shell.addAll(assets.map(path=>new Request(new URL(path,self.location.origin),{cache:'reload'})))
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
self.addEventListener('message',event=>{
  if(event.data?.type==='can-restore')event.ports[0]?.postMessage(true)
})
self.addEventListener('push',event=>event.waitUntil((async()=>{
  let data
  try{data=event.data.json()}catch{data={}}
  if(data?.v===71&&data.type==='reconnect'&&typeof data.proof==='string'&&/^[\w-]{43}$/.test(data.proof)){
    // Échanger la preuve directement contre un cookie HttpOnly. Aucun secret
    // dans les fenêtres, le cache, les URL ou sur l'écran verrouillé.
    let ok=false
    try{
      const response=await fetch('/api/reconnect/finish',{method:'POST',credentials:'same-origin',
        redirect:'error',cache:'no-store',headers:{'Content-Type':'application/json','X-RT-Client':'mobile'},
        body:JSON.stringify({proof:data.proof}),signal:AbortSignal.timeout(7000)})
      ok=response.ok
    }catch{}
    if(ok)for(const c of await self.clients.matchAll({type:'window',includeUncontrolled:true}))
      if(new URL(c.url).origin===self.location.origin)c.postMessage({restored:true})
    await self.registration.showNotification(ok?'iPhone reconnu':'Reconnexion interrompue',{
      body:ok?'Accès rétabli sur cet appareil.':'Rouvre l’application pour réessayer.',
      icon:'/192.png',tag:'restore-device',data:{home:true}
    })
    return
  }
  const release=valid(data?.release)?data.release:null
  const badge=Number.isSafeInteger(data?.unread)&&data.unread>=0?data.unread:null
  const expiry=/^expiry-(30|7|1|0)$/.exec(data?.type||'')
  const type=expiry?'expiry':['digest','test','health','down','up','withdrawn','failure','zip','transfer','reminder','pending','extracted','installation'].includes(data?.type)?data.type:'release'
  const installation=type==='installation'&&valid(data?.installation)?data.installation:null
  const summary=/^\d+ publication\(s\) en 24 h · \d+ non lue\(s\)$/.test(data?.summary)?data.summary:'Ton récapitulatif est disponible.'
  const body={digest:summary,expiry:expiry?.[1]==='0'?'Accès GitHub expiré. Consulte les réglages.':'Renouvellement GitHub · J−'+expiry?.[1]+'. Consulte les réglages.',
    test:'Touche pour ouvrir la fiche de la publication.',health:'Changement de disponibilité du suivi.',withdrawn:'Une publication a été retirée.',failure:'Transfert interrompu. Consulte les transferts pour réessayer.',zip:'Fichier téléchargé et vérifié sur le PC.',transfer:'Téléchargement et extraction terminés sur le PC.',
    reminder:'Rappel de publication disponible.',release:'Une nouvelle alerte est disponible.'}[type]
  const display=data?.v===71?data.display:null
  const validText=(s,max)=>typeof s==='string'&&s.trim()&&s.length<=max&&!/[\x00-\x09\x0b-\x1f\x7f\u202a-\u202e\u2066-\u2069]/.test(s)
  const rich=validText(display?.title,156)&&!display.title.includes('\n')&&validText(display.body,420)
  const title=rich?display.title:type==='test'?'[TEST V7] Release Tracker':'Release Tracker'
  // Seul un identifiant interne est navigable. Aucune URL du message n’est ouverte.
  const key=valid(data?.event)?data.event:(release||'inbox')
  await self.registration.showNotification(title,{
    body:rich?display.body:(body||'Une nouvelle alerte est disponible.'),icon:'/192.png',
    tag:type+'-'+(['zip','transfer','failure','pending','installation'].includes(type)?key:(release||key)),renotify:false,data:{release,installation,expiry:!!expiry}
  })
  if(badge!==null)try{await self.navigator.setAppBadge?.(badge)}catch{}
})()))
self.addEventListener('notificationclick',event=>{
  event.notification.close()
  event.waitUntil((async()=>{
    const id=event.notification.data?.release
    const installation=event.notification.data?.installation
    const target=new URL(event.notification.data?.home?'/#home':event.notification.data?.expiry?'/#settings':valid(installation)?'/#i/'+installation:valid(id)?'/#p/'+id:'/#bell',self.location.origin)
    const windows=await self.clients.matchAll({type:'window',includeUncontrolled:true})
    const app=windows.find(c=>new URL(c.url).origin===target.origin&&new URL(c.url).pathname==='/')
    if(!app)return self.clients.openWindow(target.href)
    if(event.notification.data?.home)return app.focus()
    if(valid(installation))app.postMessage({installation})
    else if(valid(id))app.postMessage({release:id})
    else await app.navigate(target.href)
    return app.focus()
  })())
})
