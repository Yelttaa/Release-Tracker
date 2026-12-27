const paths={
  copy:'M9 9h12v12H9z M15 6V3H3v12h3',
  share:'M12 15V2m-5 5 5-5 5 5M6 10H3v11h18V10h-3',
  folder:'M2 5h8l2 3h10v12H2z',
  trash:'M3 6h18M9 6V3h6v3m-10 0 1 15h12l1-15M10 10v7m4-7v7',
  warning:'M12 3 2 21h20L12 3zm0 6v5m0 3v.1',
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
const marks={
 orbit:'<circle cx="23" cy="24" r="10" fill="#b9a2ff"/><circle cx="21" cy="22" r="8" fill="#d2c3ff"/><ellipse cx="24" cy="24" rx="20" ry="6.8" transform="rotate(-36 24 24)" stroke="#fff" stroke-width="2.1" fill="none"/><circle cx="34" cy="9" r="1.9" fill="#fff"/>',
 prism:'<path d="M24 5 43 37H5Z" fill="#a2fbff"/><path d="m24 5 5 23 14 9z" fill="#45b6ff"/><path d="M5 37 29 28 24 5Z" fill="#35deed"/><path d="m29 28 14 9H5z" fill="#628cff"/><path d="m24 5-9 24 14-1z" fill="#dbffff"/>',
 wave:'<path d="M8 22v5m6-11v16m7-22v28m7-21v15m7-19v20m6-12v5" stroke="#ffac59" stroke-width="3.6" fill="none" stroke-linecap="round"/>',
 mountain:'<path d="M3 35 18 11 33 35Z" fill="#5be0bf"/><path d="m16 35 14-21 15 21Z" fill="#9ffce6"/><path d="m16 35 8-12 9 12z" fill="#209e94"/>',
 sun:'<path d="m24 4 4 12 11-7-6 12 12 3-12 5 6 11-11-7-4 12-4-12-11 7 7-11-12-5 12-3L9 9l11 7z" fill="#ffb9cf"/><circle cx="24" cy="24" r="6" fill="white"/>'
}
export function avatar(r){
  const photo=Number.isSafeInteger(r.avatar)&&r.avatar>0?`<img alt="" loading="lazy" src="/api/avatar/${r.avatar}">`:''
  return `<span class="avatar ${Object.hasOwn(marks,r.art)?r.art:'orbit'}">${photo}<svg viewBox="0 0 48 48" aria-hidden="true">${marks[r.art]||marks.orbit}</svg></span>`
}
export function silk(){
  const lines=Array.from({length:23},(_,i)=>{
    const t=i/22
    return `<path opacity="${.22+.58*Math.sin(Math.PI*t)}" d="M-10 ${121+32*t} C65 ${71-22*t} 88 ${162+17*t} 196 ${118-15*t} S260 ${-55+145*t} 384 ${41+44*t}"/>`
  }).join('')
  return `<svg class="silk" viewBox="0 0 360 170" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="silk"><stop stop-color="currentColor" stop-opacity="0"/><stop offset=".38" stop-color="currentColor" stop-opacity=".14"/><stop offset=".85" stop-color="currentColor"/><stop offset="1" stop-color="currentColor" stop-opacity=".3"/></linearGradient></defs><g stroke="url(#silk)" stroke-width=".92" fill="none">${lines}</g></svg>`
}
