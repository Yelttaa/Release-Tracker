// Historique paginé indépendant de la ligne du profil. Les anciennes notifications
// sont des événements typés, sans recopier les messages ntfy, chemins ou URL.
import {need} from './domain.mjs'
import {createHash} from 'node:crypto'
const idOf=value=>createHash('sha256').update(JSON.stringify(value)).digest('hex')
const labels={
  release:['Publication','box'],withdrawn:['Version retirée','warning'],down:['Dépôt inaccessible','warning'],
  up:['Suivi rétabli','check'],reminder:['Rappel','bell'],transfer:['Téléchargement','download'],
  failed:['Transfert interrompu','warning'],other:['Notification','bell']
}
export function normalized(s,events,now){
  need(Array.isArray(events)&&events.length<=100)
  return events.map(event=>{
    need(event&&Object.hasOwn(labels,event.kind))
    const {at,kind,source,tag,ordinal}=event
    need(Number.isSafeInteger(at)&&at>=0&&at<=now+300000&&Number.isSafeInteger(ordinal)&&ordinal>=0&&ordinal<20000)
    const repo=source==null?null:s.repos.find(r=>r.id===source)
    need(source===null||repo)
    need(tag===null||repo&&typeof tag==='string'&&/^[a-zA-Z0-9][a-zA-Z0-9_.+-]{0,89}$/.test(tag))
    const [label,icon]=labels[kind]
    const text='V6 · '+label+(repo?' · '+repo.name:'')+(tag?' '+tag:'')
    return {key:idOf([at,kind,source,tag,ordinal]),at,source,text,icon}
  })
}
export function initHistory(sql){
  sql.exec('CREATE TABLE IF NOT EXISTS history71(k TEXT PRIMARY KEY, at INTEGER NOT NULL, content TEXT NOT NULL)')
  sql.exec('CREATE INDEX IF NOT EXISTS chronology71 ON history71(at DESC,k DESC)')
}
export function append(sql,items){
  for(const item of items){
    const {key,...data}=item
    sql.exec('INSERT OR IGNORE INTO history71(k,at,content) VALUES(?,?,?)',key||idOf(data),data.at,JSON.stringify(data))
  }
}
export function historyPage(sql,cursor){
  const valid=Array.isArray(cursor)&&cursor.length===2&&Number.isSafeInteger(cursor[0])&&/^[\da-f]{64}$/.test(cursor[1])
  need(cursor==null||valid)
  const rows=sql.exec('SELECT k,at,content FROM history71 '+(valid?'WHERE (at,k)<(?,?) ':'')+
    'ORDER BY at DESC,k DESC LIMIT 101',...(valid?cursor:[])).toArray()
  return {events:rows.slice(0,100).map(row=>JSON.parse(row.content)),
    next:rows.length>100?[rows[99].at,rows[99].k]:null}
}
