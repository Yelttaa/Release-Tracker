import test from 'node:test'
import assert from 'node:assert/strict'
import {initial} from '../demos/fixtures.mjs'
import {transfers,sheet,withdrawable} from '../public/pages.js'

const requestedAt=Date.UTC(2025,11,31,23,17)
const download={id:'a',kind:'download',target:'p0',file:'module.asi',tag:'v2.3',requestedAt}
test('PWA · la date, la version et le fichier de la demande sont conservés sans compteur',()=>{
  const s=initial(requestedAt+90*86400000)
  s.pc=false
  s.commands=[download,{...download,id:'b',sent:true,file:'autre.dll'}]
  const html=transfers(s,false)
  assert.match(html,/En attente de connexion du PC/)
  assert.match(html,/Orbite · v2\.3</)
  assert.match(html,/module\.asi/)
  assert.match(html,/01\/01\/2026 à 00:17/)
  assert.doesNotMatch(html,/Expire|6 h|NaN|Invalid Date/)
  assert.doesNotMatch(sheet(s,'detail','p0',false)[1],/6 h/)
  assert.equal(html.match(/data-action="withdraw"/g).length,1)
  assert.match(html,/Annuler toutes les demandes/)
  s.commands.push({...download,id:'c',kind:'open',expires:requestedAt+120000})
  const snapshot=withdrawable(s)
  s.commands.push({...download,id:'d'})
  assert.deepEqual(snapshot,['a'])
  assert.deepEqual(withdrawable(s),['a','d'])
  assert.match(sheet(s,'withdrawAll',snapshot,false)[1],/Une demande/)
  s.commands=s.commands.filter(c=>c.sent||c.kind==='open')
  assert.doesNotMatch(transfers(s,false),/Annuler toutes les demandes/)
})

test('PWA · un téléchargement devenu indisponible propose un choix sans substitution',()=>{
  const s=initial(requestedAt+86400000)
  const [p,previous]=s.repos[0].releases
  previous.file='ancienne.zip'
  previous.size=4
  p.withdrawn=true
  s.jobs=[{...download,issue:'unavailable',release:p.id,state:'error',error:'Fichier indisponible',at:s.last}]
  for(const view of [transfers(s,false),sheet(s,'jobInfo','a',false)[1]]){
    assert.match(view,/Choisir une autre version/)
    assert.match(view,/module\.asi/)
    assert.doesNotMatch(view,/data-action="retry"|NaN/)
  }
  const choices=sheet(s,'alternatives','a',false)[1]
  assert.match(choices,/data-action="detail" data-id="h0"/)
  assert.doesNotMatch(choices,/data-action="download"|data-id="p0"/)
  s.repos[0].ignore=previous.tag
  assert.match(transfers(s,false),/Aucune autre version/)
  delete s.repos[0].ignore
  previous.withdrawn=true
  assert.match(transfers(s,false),/Aucune autre version/)
})
