import test from 'node:test'
import assert from 'node:assert/strict'
import {initial} from '../demos/fixtures.mjs'
import {repoList,alerts,sheet} from '../public/pages.js'
import {avatar} from '../public/art.js'
import {feedback,failureMessage,noticeLevel,home} from '../public/ui.js'
import {MAX_ACTIVE,limitMessage} from '../public/versions.js'

const now=Date.UTC(2026,1,1,13)
function sample(count=1){
  const s=initial(now)
  const base=s.repos[0]
  s.repos=Array.from({length:count},(_,i)=>({...base,avatar:i+1,name:'Source '+i,id:'r'+i,
    star:i%2===0,local:'v2.5.0-test1',releases:[{...base.releases[0],id:'p'+i,at:now}]}))
  return s
}

test('PWA · erreurs explicites, cause non reconnue masquée, messages et bannières sémantiques',()=>{
  assert.equal(failureMessage(422,limitMessage),limitMessage)
  assert.equal(failureMessage(403,'Dépôt privé ou inaccessible.'),'Dépôt privé ou inaccessible.')
  assert.equal(failureMessage(429,'Quota GitHub atteint.'),'Quota GitHub atteint.')
  assert.match(failureMessage(503,'trace-interne'),/Cloudflare/)
  assert.doesNotMatch(failureMessage(422,'trace-interne'),/trace-interne/)
  for(const [type,level] of [['transfer','success'],['failure','error'],['expiry-30','warning'],['pending','neutral'],['release','info']]){
    assert.equal(noticeLevel({type}),level)
    const markup=feedback('<b>test</b>',level)
    assert.ok(markup.includes('data-level="'+level+'"'))
    assert.match(markup,/<svg/)
    assert.doesNotMatch(markup,/<b>|undefined/)
  }
  assert.equal(noticeLevel({type:'health',availability:'up'}),'success')
  assert.equal(noticeLevel({type:'health',availability:'down'}),'error')
})

test('PWA · listes, filtres et recherche sur les 100 dépôts, pagination sans perte',()=>{
  for(const n of [20,21,30,50,MAX_ACTIVE]){
    const s=sample(n)
    const rows=(filter,q='')=>(repoList(s,filter,q).match(/class="row source"/g)||[]).length
    assert.equal(rows('all'),n)
    assert.equal(rows('fav'),Math.ceil(n/2))
    assert.equal(rows('all','Source '+(n-1)),1)
    assert.equal(rows('updates'),0)
    assert.equal((alerts(s,'all').match(/class="swipe"/g)||[]).length,Math.min(n,60))
    assert.equal((alerts(s,'all','','',n).match(/class="swipe"/g)||[]).length,n)
    assert.match(alerts(s,'all','Source '+(n-1)),new RegExp('data-id="p'+(n-1)+'"'))
  }
})

test('PWA · préversion installée et dernière stable distinctes, date réelle et aucun retour proposé',()=>{
  const s=sample()
  const card=sheet(s,'repoInfo','r0')[1]
  assert.match(card,/data-level="preview"/)
  assert.match(card,/Préversion installée/)
  assert.match(card,/Dernière stable.+v2\.4\.0/)
  assert.match(card,/01\/02\/2026 à 14:00/)
  assert.match(home(s,false),/Préversion installée/)
  const list=repoList(s,'all','')
  assert.match(list,/Installée · v2\.5\.0-test1/)
  assert.match(list,/Dernière stable · v2\.4\.0/)
  assert.doesNotMatch(list,/→|Mise à jour stable disponible/)
  s.repos[0].releases[0].tag='v2.7.0-rc3'
  assert.match(alerts(s,'beta'),/Préversion/)
  assert.match(sheet(s,'detail','p0')[1],/class="version beta"/)
})

test('PWA · le statut de la source ne fabrique aucune publication',()=>{
  const s=sample()
  Object.assign(s.repos[0],{releases:[],local:null,tag:'ancien'})
  for(const [fetchStatus,label] of Object.entries({empty:'Aucune publication',tags:'Tags uniquement',error:'Erreur de récupération',
    inaccessible:'Dépôt inaccessible',quota:'Quota GitHub atteint',pending:'Synchronisation en cours'})){
    s.repos[0].fetchStatus=fetchStatus
    const list=repoList(s,'all','')
    assert.ok(list.includes(label))
    assert.doesNotMatch(list,/ancien|Non détectée/)
    assert.doesNotMatch(sheet(s,'repoInfo','r0')[1],/Publiée le|Dernière stable/)
    assert.ok(home(s,false).includes(label))
  }
})

test('PWA · identifiant numérique uniquement, initiales sûres si aucune image',()=>{
  assert.match(avatar({avatar:123,name:'Nuage'}),/data-avatar="123"/)
  for(const id of [0,-1,'1','https://example.invalid/',Number.MAX_SAFE_INTEGER+1]){
    assert.doesNotMatch(avatar({avatar:id,name:'<img src=x>'}),/data-avatar|https:|<img|src=/)
  }
})
