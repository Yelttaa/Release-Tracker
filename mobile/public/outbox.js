// Une seule écriture par champ. La valeur de départ reste celle vue avant la coupure.
export function enqueue(list,patch){
  const copy=list.filter(p=>p.target!==patch.target||p.value.field!==patch.value.field)
  const prior=list.find(p=>p.target===patch.target&&p.value.field===patch.value.field)
  const value={...patch.value,before:prior?prior.value.before:patch.value.before}
  if(value.before!==value.next)copy.push({...patch,value})
  return copy
}
export function lookup(state,patch){
  return patch.target==='global'?state.prefs:patch.value.field==='read'?
    state.repos.flatMap(r=>r.releases).find(p=>p.id===patch.target):state.repos.find(r=>r.id===patch.target)
}
export function replay(state,list){
  for(const p of list){
    const row=lookup(state,p)
    if(row){
      row[p.value.field]=p.value.next
      if(p.value.field==='local')row.localOrigin='manual'
    }
  }
}
