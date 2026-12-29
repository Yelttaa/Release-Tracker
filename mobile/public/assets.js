// Métadonnées GitHub uniquement. Aucun chemin ni URL n’est fourni par le téléphone.
export const format=file=>file?.split('.').at(-1)?.toUpperCase()||''
export const isArchive=file=>['ZIP','RAR','7Z'].includes(format(file))
export function allowedName(name){
  return typeof name==='string'&&/^[a-z0-9_+()-][a-z0-9_.+() -]{0,134}\.(asi|dll|zip|rar|7z|ini|json|xml|lua|luau|pak|txt)$/i.test(name)
    &&!/^(?:(?:con|prn|aux|nul|com\d|lpt\d) *\.|desktop\.ini$)/i.test(name)
    &&!/^(?:sha(?:1|256|512)(?:sums?)?|checksums?|md5sums?|readme|license|changelog)(?:[-_.].*)?\.txt$/i.test(name)
}
export const filesFor=p=>p?.archives?.length?p.archives:p?.file?[{asset:p.asset,file:p.file,size:p.size}]:[]
export const matchAsset=(row,file)=>row.asset!=null?row.asset===file.asset:!row.file||row.file===file.file
export function availableFiles(s,p){
  return filesFor(p).map(a=>{
    const job=s.jobs.find(j=>j.release===p.id&&j.state!=='cancelled'&&matchAsset(j,a))
    const pending=s.commands.some(c=>c.kind==='download'&&c.target===p.id&&matchAsset(c,a))
    return {...a,job,pending}
  })
}
