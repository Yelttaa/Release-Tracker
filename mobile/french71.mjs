// Traduire les seules notes publiques. Aucun objet du profil ni secret dans l'entrée du modèle.
const model='@cf/meta/m2m100-1.2b'
const french=/\b(ajout|nouveau|nouvelle|corrigé|amélioration|fichiers|paramètres|dans|vous|avant|sauvegarde|mise à jour|les|des|pour|une)\b/i
const english=/\b(added?|fixed?|fixes|updated?|improved?|changed?|removed?|performance|requires?|new|warning|must|files?|delete|install|copy|backup|before|after|please|the|when|crash|with|for|and|not|support)\b/i
const sensitive=/(?:github_pat_|gh[pousr]_|Authorization:|Bearer\s|ntfy\.|[a-z0-9_=-]{36}|[\w.-]+@[\w.-]+\.)/i
const protectedTerms=/\x60[^\x60\n]+\x60|https?:\/\/\S+|\b(?:[a-z0-9_.-]+[\\/])+[a-z0-9_.-]+|(?:--?|\/)[a-zA-Z][\w-]*|\b(?:[a-z0-9_-]+\.)+[a-z0-9_-]+\b|\b(?:[A-Z]{2,}\w*|[A-Za-z]+[A-Z]\w+|\w*[_\d]\w*)\b/g
function heading(s){
  if(/breaking|incompatib|unsupported|no longer support/i.test(s))return 'Incompatibilités'
  if(/warning|important|must|attention|do not|back ?up|obsolete|caution|deprecated|requires?|⚠/i.test(s))return 'Informations importantes'
  if(/install|cop(y|ier)|extract|delete|supprim|replace|unzip/i.test(s))return 'Installation'
  if(/fix|corrig|crash|bug/i.test(s))return 'Corrections'
  if(/perf|optim|faster|speed|memory|mémoire/i.test(s))return 'Performances'
  if(/add|new|ajout|nouve/i.test(s))return 'Nouveautés'
  return 'Améliorations'
}
export function sections(raw,tag){
  let group='',older=false
  const lines=new Map()
  for(let t of raw.split(/\r?\n/)){
    const version=/^\s*(?:#{1,6}\s*|[*]{2})?(?:version\s*|release\s*)?\[?v?(\d+(?:\.\d+){1,3}(?:-[\w.-]+)?)\]?(?:\s|$|\*)/i.exec(t)
    if(version){
      older=version[1].toLowerCase()!==tag.replace(/^v/i,'').toLowerCase()
      group=''
      continue
    }
    if(older)continue
    const h=/^\s*#+\s/.test(t)
    t=t.replace(/^\s*(?:#+\s*|[-*+•]\s+)/,'').replace(/\[([^\]]+)\]\(https?:\/\/[^)]+\)/g,'$1')
      .replace(/\s+by @[\w-]+ in https?:\/\/\S+$/i,'').replace(/\*\*/g,'').trim()
    if(!t||/^(?:full changelog|sponsors?|donate|contributors?|https?:\/\/|credits?\b)/i.test(t))continue
    if(h&&t.length<56&&/^(?:new features|features|fixes|bug fixes|changes|changelog|what.s changed|improvements|installation|warnings?|breaking changes|important|performance|corrections|nouveautés)[:\s]*$/i.test(t)){
      group=heading(t==='Features'?'New':t)
      continue
    }
    const kind=heading(t)
    if(!lines.has(t))lines.set(t,group&&(['Installation','Informations importantes','Incompatibilités'].includes(group)||kind==='Améliorations')?group:kind)
  }
  const rank=g=>['Installation','Informations importantes','Incompatibilités'].includes(g)?0:1
  return [...lines].sort((a,b)=>rank(a[1])-rank(b[1]))
}
export async function translate(ai,raw,tag,budget=14){
  const blocks=new Map()
  let calls=0,done=0,partial=false,bytes=0
  for(const [text,kind] of sections(raw,tag)){
    if(bytes+text.length>6400||text.length>1100){partial=true;continue}
    const dict=[]
    const masked=text.replace(protectedTerms,v=>{dict.push(v);return 'QZX'+dict.length+'XZQ'})
    let line=text
    if(english.test(masked)&&!french.test(masked)){
      if(calls<budget&&masked.length<=520&&!sensitive.test(text)){
        calls++
        try{
          const answer=await ai.run(model,{text:masked,source_lang:'english',target_lang:'french'})
          let value=answer?.translated_text?.trim()
          const markers=value?.match(/QZX\d+XZQ/g)||[]
          if(!value||value===masked||/[\x00-\x1f<>]|https?:\/\/|(\b\w+\b\s+)\1{4}/i.test(value)||
            value.length>Math.max(80,masked.length*3)||value.length<masked.length*.45||
            markers.length!==dict.length||!dict.every((_,i)=>markers.includes('QZX'+(i+1)+'XZQ'))||
            /\b(?:not|never|don't|cannot)\b/i.test(masked)&&!/\b(?:pas|jamais|aucun|aucune|sans|impossible)\b/i.test(value))throw Error()
          value=value.replace(/\ble backup\b/gi,'la sauvegarde').replace(/\bles backups\b/gi,'les sauvegardes')
          line=value.replace(/QZX(\d+)XZQ/g,(_,n)=>dict[Number(n)-1])
          done++
        }catch{partial=true}
      }else partial=true
    }else if(french.test(text))done++
    else partial=true
    const entries=blocks.get(kind)||[]
    if(entries.length>=18){partial=true;continue}
    entries.push(line)
    blocks.set(kind,entries)
    bytes+=line.length
  }
  return {calls,done,partial,notes:[...blocks].map(([label,lines])=>[label,...lines])}
}
