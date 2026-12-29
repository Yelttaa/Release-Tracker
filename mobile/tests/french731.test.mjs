import test from 'node:test'
import assert from 'node:assert/strict'
import {isFrenchOriginal,translateBatch} from '../french71.mjs'
import {passages} from '../summary72.mjs'

const tag='v2.0'
test('La restauration ne devient jamais une réinitialisation',async()=>{
  const raw='Restore the previous files from your backup.'
  const invalid=await translateBatch(worker({s0:'Réinitialisez les anciens fichiers depuis votre sauvegarde.'}),raw,tag)
  assert.equal(invalid.rejections.instructions,1)
  const valid=await translateBatch(worker({s0:'Restaurez les anciens fichiers depuis votre sauvegarde.'}),raw,tag)
  assert.equal(valid.failed,0)
})

test('Une reprise de résumé refusé ne demande plus d’omettre les marqueurs',async()=>{
  const ai=worker({s0:'Ajout d’un menu.'})
  const raw='Added a menu.'
  await translateBatch(ai,raw,tag,new Map(),1,{mode:'summary'})
  assert.doesNotMatch(ai.calls[0].messages[0].content,/summarize|may omit/i)
})
test('Une empreinte isolée est recopiée localement et sans masquer une autre ligne sensible',async()=>{
  const digest='SHA-256: `'+'ab'.repeat(32)+'`'
  const ai=worker({s0:'Ajout d’une commande.'})
  const r=await translateBatch(ai,'Added a shortcut.\n'+digest,tag)
  assert.equal(r.partial,false)
  assert.ok(render(r).includes(digest))
  const zip='ZIP SHA-256 '+'cd'.repeat(32)
  const sum=await translateBatch(ai,zip,tag)
  assert.equal(sum.partial,false)
  assert.equal(sum.calls,0)
  assert.ok(render(sum).includes(zip))
  assert.ok(!JSON.stringify(ai.calls).includes('ab'.repeat(32)))
  const privateLine='token='+digest
  const other=await translateBatch(ai,'Added a shortcut.\n'+privateLine,tag)
  assert.ok(other.partial)
  assert.ok(!render(other).includes(privateLine))
  assert.ok(!JSON.stringify(ai.calls).includes('ab'.repeat(32)))
})

test('La présence d’une négation sur un prérequis ne doit jamais être inversée',async()=>{
  const text='No installer is required.'
  const good=await translateBatch(worker({s0:'Aucun installateur nécessaire.'}),text,tag)
  assert.equal(good.failed,0)
  const bad=await translateBatch(worker({s0:'Un installateur est nécessaire.'}),text,tag)
  assert.equal(bad.rejections.instructions,1)
})
const render=value=>value.notes.flat().join('\n')
function worker(response){
  const calls=[]
  return {calls,run(_model,request){
    calls.push(request)
    if(response instanceof Error)throw response
    return {response}
  }}
}

test('Détection prudente du français, y compris les finales accentuées, citations, chemins et anciens journaux',async()=>{
  const french=['Ajout d’un onglet.', 'Améliorations de la stabilité.', 'Correction d’un bug.',
    'Problème résolu.', 'Copiez `copy.dll` dans le dossier `install`.', 'Ne remplacez jamais user.ini.']
  for(const text of french)assert.equal(isFrenchOriginal(text,tag),true,text)
  const raw='## v2.0\n'+french.join('\n')+'\n## v1.0\nFixed the old menu.'
  assert.equal(isFrenchOriginal(raw,tag),true)
  for(const text of [undefined,'','## Installation','Fixed échec.ini.', 'Les menus and settings.',
    'Ajout d’un profil.\nFixed the display.', 'Attention aux données.\ntoken=exemple']){
    assert.equal(isFrenchOriginal(text,tag),false,text)
  }
  for(const length of [1499,1500,3000,3001]){
    const ai=worker({})
    const r=await translateBatch(ai,raw.padEnd(length,' '),tag)
    assert.equal(ai.calls.length,0)
    assert.equal(r.partial,false)
    for(const text of french)assert.ok(render(r).includes(text))
    assert.doesNotMatch(render(r),/Fixed/)
  }
})

test('Une section bilingue conserve sa phrase française sans la transmettre dans le lot',async()=>{
  const line='Ajout du menu de choix des profils.'
  const long='Amélioration des performances du rendu des fenêtres. '.repeat(4).trim()
  const raw=[line,'Added a shortcut.',long,'Copiez votre sauvegarde.'].join('\n')
  const ai=worker({s0:'Ajout d’un raccourci.'})
  const r=await translateBatch(ai,raw,tag,new Map(),0,{mode:'summary'})
  assert.equal(r.failed,0)
  assert.deepEqual(JSON.parse(ai.calls[0].messages[1].content),{s0:'Added a shortcut.'})
  assert.ok(render(r).includes(line))
  assert.ok(render(r).includes(long))
  assert.ok(render(r).includes('Copiez votre sauvegarde.'))
})

test('Un résumé direct contraint le JSON par clé, sans doubler les appels, et nettoie le Markdown',async()=>{
  const source='## Features ##\n- **Added a shortcut.**\n## Requirements\n- Requires >= v1.0.\n'
  const ai=worker(Object.freeze({s0:'## **Ajout d’un raccourci.**',c1:'Nécessite QZX1XZQ.'}))
  const result=await translateBatch(ai,source.padEnd(3100,' '),tag)
  assert.equal(ai.calls.length,1)
  const request=ai.calls[0]
  assert.equal(request.response_format.type,'json_schema')
  assert.deepEqual(request.response_format.json_schema,{
    type:'object',properties:{s0:{type:'string'},c1:{type:'string'}},required:['s0','c1'],additionalProperties:false
  })
  assert.match(request.messages[0].content,/Directly summarize/)
  assert.ok(Buffer.byteLength(request.messages[0].content)<700)
  assert.deepEqual(result.rejections,{})
  assert.equal(result.kind,'summary')
  assert.doesNotMatch(render(result),/##|\*\*|QZX/)
  assert.match(render(result),/Nécessite >= v1\.0\./)
})

test('Noms et numéros absents de la prose condensée restent lisibles, consignes toujours intégrales',async()=>{
  const raw=['Improved rendering in release.7z for v1.2.3-beta+build.8.', 'Depends on core.dll.',
    'Conflicts with alpha.asi.', 'Never overwrite user.ini.','## Required dependencies','other.dll'].join('\n')
  const pieces=passages(raw,tag,'summary','short')
  assert.deepEqual(pieces.map(p=>p.required),[false,true,true,true,true])
  const ai=worker({s0:'Amélioration du rendu.',c1:'Dépend de QZX1XZQ.',
    c2:'Incompatible avec QZX1XZQ.',c3:'N’écrasez jamais QZX1XZQ.'})
  const r=await translateBatch(ai,raw,tag,new Map(),0,{mode:'summary',detail:'short'})
  assert.equal(r.error,'')
  assert.deepEqual(r.rejections,{})
  for(const term of ['release.7z','v1.2.3-beta+build.8','core.dll','alpha.asi','user.ini','other.dll']){
    assert.ok(render(r).includes(term),term)
  }
  assert.doesNotMatch(JSON.stringify(ai.calls),/release\.7z|beta\+build|core\.dll|alpha\.asi|user\.ini|other\.dll/)
})

test('Obligations, interdictions et incompatibilités maintenues dans les deux sens',async()=>{
  for(const [text,good,bad] of [
    ['Never overwrite user.ini.', 'N’écrasez jamais QZX1XZQ.', 'Écrasez QZX1XZQ.'],
    ['You must not delete user.ini.', 'Ne supprimez pas QZX1XZQ.', 'Supprimez QZX1XZQ.'],
    ['Not compatible with v1.0.', 'Incompatible avec QZX1XZQ.', 'Compatible avec QZX1XZQ.'],
    ['Depends on addon.dll.', 'Dépend de QZX1XZQ.', 'Disponible avec QZX1XZQ.'],
    ['No support for v1.0.', 'Aucune prise en charge de QZX1XZQ.', 'Prise en charge de QZX1XZQ.'],
    ['Only works with core.dll.', 'Ne fonctionne qu’avec QZX1XZQ.', 'Fonctionne avec QZX1XZQ.'],
    ['Needs v2 or newer.', 'Nécessite QZX1XZQ ou une version ultérieure.', 'Nécessite QZX1XZQ.'],
    ['Added a feature.', 'Ajout d’une fonctionnalité.', 'Écrasez le dossier.']
  ]){
    assert.equal((await translateBatch(worker({s0:good}),text,tag)).failed,0,text)
    const result=await translateBatch(worker({s0:bad}),text,tag)
    assert.deepEqual(result.rejections,{instructions:1},text)
    assert.equal(result.error,'invalid')
    assert.ok(render(result).includes(text))
  }
})

test('Un chemin cité traversant la coupure de 900 caractères garde les espaces et les jokers',()=>{
  const path='`Game Mods/New Components/**/*.asi`'
  const text='Copy '+'support files '.repeat(63)+path+' before proceeding.'
  const pieces=passages(text,tag,'summary','short')
  assert.ok(pieces.length>1)
  assert.ok(pieces.some(p=>p.text.includes(path)))
  assert.equal(pieces.map(p=>p.text).join(' '),text)
  const deps=passages('Needs CoreDLL v2 or newer.\nOnly works with core.dll.\nNo support for v1.0.',tag,'summary','short')
  assert.deepEqual(deps.map(p=>p.category),['Installation','Compatibilité','Avertissements'])
  assert.ok(deps.every(p=>p.required))
})

test('Les diagnostics ne contiennent ni le texte ni la réponse et ne perdent pas les passages sains',async()=>{
  const text='Added a menu.\nAdded a file.\nCopy demo.ini.\nRequires core.dll.\nFixed visibility.\nImproved loading.\nAdded a shortcut.'
  const memory=new Map()
  const ai=worker({s0:'Ajout d’un menu.',s1:'Added a file.',s2:'Copiez la configuration.',
    s3:'Lisez QZX1XZQ.',s4:'Correction de 7 défauts.',s5:'Bon'})
  const first=await translateBatch(ai,text,tag,memory)
  assert.equal(first.done,1)
  assert.equal(first.failed,6)
  assert.deepEqual(first.rejections,{language:1,markers:1,instructions:1,content:1,length:1,missing:1})
  assert.equal(memory.size,1)
  for(const failure of ['{"s0":', new Error("JSON Mode couldn't be met for a private passage")]){
    const ai=worker(failure)
    const retry=await translateBatch(ai,text,'v3.0',memory,1)
    assert.deepEqual(retry.rejections,{schema:6})
    assert.equal(retry.error,'invalid')
    assert.doesNotMatch(ai.calls[0].messages[1].content,/Added a menu/)
    assert.doesNotMatch(JSON.stringify(retry),/private passage/)
    assert.equal(retry.calls,1)
  }
})

test('Même passage, autre version et autre rubrique, zéro inférence si le mode reste identique',async()=>{
  const memory=new Map(),ai=worker({s0:'Le menu est plus lisible.'})
  const raw='The menu is easier to read.'
  const first=await translateBatch(ai,'## v2.0\n## Changes\n'+raw,tag,memory)
  const second=await translateBatch(ai,'## v2.1\n## Performance\n'+raw,'v2.1',memory)
  assert.equal(ai.calls.length,1)
  assert.equal(first.notes[0][0],'Améliorations')
  assert.deepEqual(second.notes,[['Performances','Le menu est plus lisible.']])
  assert.equal(second.neurons,0)
})
