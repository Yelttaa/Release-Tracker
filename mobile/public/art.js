const paths={
  copy:'M9 9h12v12H9z M15 6V3H3v12h3',
  share:'M12 15V2m-5 5 5-5 5 5M6 10H3v11h18V10h-3',
  folder:'M2 5h8l2 3h10v12H2z',
  trash:'M3 6h18M9 6V3h6v3m-10 0 1 15h12l1-15M10 10v7m4-7v7',
  warning:'M12 3 2 21h20L12 3zm0 6v5m0 3v.1',
  error:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M9 9l6 6m0-6-6 6',
  info:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 11v5m0-9v.15',
  home:'M3 9.8 12 2l9 7.8V20a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z',
  repo:'M5 18V5a2 2 0 0 1 2-2h12v18H7a2 2 0 0 1 0-4h12M9 3v8l2-1.6 2 1.6V3',
  bell:'M5 10a7 7 0 1 1 14 0c0 3 1 4.5 2 6q.5 1-1 1H4q-1.5 0-1-1c1-1.5 2-3 2-6m5 10q2 2 4 0',
  download:'M12 3v12m-5-5 5 5 5-5M4 15v4q0 2 2 2h12q2 0 2-2v-4',
  settings:'M9.5 4 10 2h4l.5 2 2.8 1.6 2-.4 2.1 3.6-1.6 1.7v3l1.6 1.7-2.1 3.6-2-.4-2.8 1.6-.5 2h-4l-.5-2-2.8-1.6-2 .4-2.1-3.6 1.6-1.7v-3L2.6 8.8l2.1-3.6 2 .4z M15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0',
  pc:'M3 4h18v13H3z M9 21h6m-3 0v-4',
  refresh:'M20 10a8.4 8.4 0 0 0-14-4L3 9m0-5v5h5m-4 5a8.4 8.4 0 0 0 14 4l3-3m0 5v-5h-5',
  clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2',
  right:'M9 5l7 7-7 7',back:'M15 5l-7 7 7 7', cross:'M6 6l12 12M6 18 18 6',
  check:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M8 12l3 3 5-6',
  box:'M3 7l9-5 9 5v10l-9 5-9-5zM3 7l9 5 9-5M12 12v10M8 4l9 5',
  star:'m12 2 3 6.5 7 1-5 4.8 1.3 7-6.3-3.4-6.3 3.4 1.3-7-5-4.8 7-1z',
  plus:'M5 12h14M12 5v14',search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6',
  pause:'M8 5v14m8 0V5',play:'M6 4l14 8-14 8z',
  link:'M14 4h6v6m0-6-10 10M10 5H5q-1 0-1 1v13q0 1 1 1h13q1 0 1-1v-5',
  moon:'M21 13A9 9 0 0 1 11 3a9 9 0 1 0 10 10z',
  phone:'M7 2h10q1 0 1 2v16q0 2-1 2H7q-1 0-1-2V4q0-2 1-2M11 19h2',
  power:'M12 2v10M7 5a9 9 0 1 0 10 0',
  mute:'M4 4l16 16M5 10c0 3-1 5-2 7h14M9 4a7 7 0 0 1 10 6q0 2 1 4M10 20q2 2 4 0',
  activity:'M2 12h5l3-8 4 16 3-8h5', shield:'M12 2 4 5v7q0 6 8 10 8-4 8-10V5zM8 12l3 3 5-6',
  down:'M12 3v17m-7-7 7 7 7-7',
  git:'M7 3a2 2 0 1 0 .01 0M7 17a2 2 0 1 0 .01 0M17 4a2 2 0 1 0 .01 0M7 7v10m0-2c2-5 10 0 10-7',
}
export const icon=(name,size=21,fill=false)=>`<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="${fill?'currentColor':'none'}" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name]}"/></svg>`
const palette=['orbit','prism','wave','mountain','sun']
export function avatar(r){
  const photo=Number.isSafeInteger(r.avatar)&&r.avatar>0?' data-avatar="'+r.avatar+'"':''
  const initials=String(r.name||r.owner||'').normalize('NFD').replace(/[^a-z0-9]/gi,'').slice(0,2).toUpperCase()||'?'
  const tone=palette[initials.charCodeAt(0)%palette.length]
  const stamp='<text x="24" y="31" fill="currentColor" text-anchor="middle" font-size="20" font-weight="650">'+initials+'</text>'
  return `<span class="avatar ${tone}"${photo}><svg viewBox="0 0 48 48" aria-hidden="true">${stamp}</svg></span>`
}
// Seule la route privée du relais fournit les images. Aucune URL de profil ou
// de dépôt dans le cache, aucun appel vers GitHub depuis le téléphone.
const cacheName='rt-avatars-v1',day=86400000
const pictures=new Map()
let observer,persistent,connected,storage,epoch=0
export function clearAvatars(){
  epoch++
  observer?.disconnect()
  pictures.clear()
  persistent=false
  storage?.then(db=>db?.close())
  storage=null
  try{indexedDB.deleteDatabase(cacheName)}catch{}
}
function openStore(){
  return storage??=new Promise((resolve,reject)=>{
    const request=indexedDB.open(cacheName,1)
    request.onupgradeneeded=()=>request.result.createObjectStore('images')
    request.onerror=reject
    request.onsuccess=()=>{
      const db=request.result
      db.onversionchange=()=>{db.close();storage=null}
      resolve(db)
    }
  }).catch(()=>null)
}
async function store(id,generation,record){
  if(!persistent)return
  const db=await openStore()
  if(!db||generation!==epoch)return
  return new Promise((resolve,reject)=>{
    const txn=db.transaction('images',record?'readwrite':'readonly')
    const images=txn.objectStore('images')
    const request=record?images.put(record,id):images.get(id)
    txn.oncomplete=()=>resolve(request.result)
    txn.onabort=reject
  }).catch(()=>null)
}
async function decode(response){
  if(!response.ok||!/^image\/(png|jpeg|webp|gif)$/i.test(response.headers.get('Content-Type'))||
      Number(response.headers.get('Content-Length'))>262144)throw new Error()
  const image=await response.blob()
  if(!image.size||image.size>262144)throw new Error()
  const data=await new Promise((resolve,reject)=>{
    const reader=new FileReader()
    reader.onload=()=>resolve(reader.result)
    reader.onerror=reject
    reader.readAsDataURL(image)
  })
  return data
}
function display(element,data){
  if(!element.isConnected||!data)return
  const photo=element.querySelector('img')||new Image()
  if(photo.src===data)return
  photo.alt=''
  photo.decoding='async'
  photo.src=data
  element.append(photo)
}
async function load(id,entry,generation){
  const path='/api/avatar/'+id
  const cached=await store(id,generation)
  let tag=''
  if(cached&&epoch===generation&&typeof cached.data==='string'&&cached.data.length<360000&&
      /^data:image\/(png|jpeg|webp|gif);base64,/i.test(cached.data)){
    entry.data=cached.data
    entry.until=cached.saved+day
    tag=cached.etag
    for(const node of entry.nodes)display(node,entry.data)
  }
  if(generation!==epoch||!connected||entry.until>Date.now())return
  const response=await fetch(path,{credentials:'same-origin',referrerPolicy:'no-referrer',redirect:'error',
    headers:tag?{'If-None-Match':tag}:{},signal:AbortSignal.timeout(7000),cache:'no-store'})
  const fresh=response.status===304&&tag?entry.data:await decode(response)
  if(generation!==epoch)return
  entry.data=fresh
  entry.until=Date.now()+day
  await store(id,generation,{data:fresh,saved:Date.now(),etag:response.headers.get('ETag')||tag})
}
function reveal(node){
  const id=node.dataset.avatar
  if(!/^\d{1,16}$/.test(id))return
  if(!pictures.has(id))pictures.set(id,{nodes:new Set(),until:0})
  const entry=pictures.get(id)
  display(node,entry.data)
  if(entry.until>Date.now())return
  entry.nodes.add(node)
  const generation=epoch
  entry.pending??=load(id,entry,generation).catch(()=>{entry.until=Date.now()+300000}).finally(()=>{
    if(epoch===generation)for(const element of entry.nodes)display(element,entry.data)
    entry.nodes.clear()
    entry.pending=null
  })
}
export function refreshAvatars(keep,online){
  if(!keep&&persistent!==false)clearAvatars()
  persistent=keep
  connected=online
  // Observateur unique, même si plusieurs fiches reprennent le même auteur.
  if(globalThis.IntersectionObserver)observer??=new IntersectionObserver(entries=>{
    for(const entry of entries)if(entry.isIntersecting&&entry.target.isConnected){
      observer.unobserve(entry.target)
      reveal(entry.target)
    }
  },{rootMargin:'150px'})
  observer?.disconnect()
  for(const node of document.querySelectorAll('.avatar[data-avatar]')){
    const entry=pictures.get(node.dataset.avatar)
    if(entry?.data)display(node,entry.data)
    if(!entry||entry.until<=Date.now())observer?observer.observe(node):reveal(node)
  }
}
export function silk(){
  const lines=Array.from({length:23},(_,i)=>{
    const t=i/22
    return `<path opacity="${.22+.58*Math.sin(Math.PI*t)}" d="M-10 ${121+32*t} C65 ${71-22*t} 88 ${162+17*t} 196 ${118-15*t} S260 ${-55+145*t} 384 ${41+44*t}"/>`
  }).join('')
  return `<svg class="silk" viewBox="0 0 360 170" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="silk"><stop stop-color="currentColor" stop-opacity="0"/><stop offset=".38" stop-color="currentColor" stop-opacity=".14"/><stop offset=".85" stop-color="currentColor"/><stop offset="1" stop-color="currentColor" stop-opacity=".3"/></linearGradient></defs><g stroke="url(#silk)" stroke-width=".92" fill="none">${lines}</g></svg>`
}
