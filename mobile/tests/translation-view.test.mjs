import test from 'node:test'
import assert from 'node:assert/strict'
import {randomBytes,randomUUID} from 'node:crypto'
import {initial,hash,route} from '../connected.mjs'
import {translationDefaults,translationOptions,translationBlock,translationCopy,statusText,diagnostics} from '../public/translation-view.js'

const now=Date.UTC(2026,1,1,13)
const fullNotes=[['Installation','Préservez le fichier exemple.ini.'],['Avertissements','Ne démarrez pas le programme.']]
const summaryNotes=[['Installation','Conservez exemple.ini.']]
const release={id:'p0',original:'Keep the original file.',aiKind:'full',aiState:'ready',notes:fullNotes,fullNotes,summaryNotes}
test('Téléphone • le traitement n’est jamais déduit du temps écoulé',()=>{
  const text=(aiState,extra)=>statusText({aiState,...extra},now)
  assert.match(text('working'),/en cours/)
  assert.match(text('working',{aiKind:'summary'}),/Génération/)
  assert.match(text('queued',{aiPosition:3}),/position 3/)
  assert.doesNotMatch(text('queued'),/position|en cours|reprise/)
  assert.match(text('quota',{aiAfter:now+3600000}),/15:00/)
  assert.doesNotMatch(text('quota'),/reprise|en cours/)
  assert.match(text('retry',{aiAfter:now+90000}),/dans 2 min/)
  assert.doesNotMatch(text('retry',{aiAfter:now-60000}),/min|en cours/)
  assert.match(text('failed'),/Traduction temporairement indisponible/)
  assert.match(text('ready',{aiKind:'summary'}),/Résumé généré automatiquement/)
  assert.match(text('original'),/déjà en français/)
  assert.match(text('ready'),/terminée/)
  assert.match(text('partial'),/partielle/)
  for(const key of [undefined,null,'unknown','unavailable'])assert.match(text(key),/indisponible/)
})
test('Lecture • vues, copie française, notes vides, confidentialité et repli',()=>{
  const body=(p={},view='',r={})=>translationBlock({},r,{...release,...p},false,view)
  assert.match(body(),/Préservez/)
  assert.match(body({},'summary'),/Conservez/)
  assert.doesNotMatch(translationCopy(release,'summary'),/Keep|Préservez/)
  assert.match(translationCopy(release,'full'),/exemple\.ini[\s\S]*Avertissements/)
  assert.match(body({aiKind:'simple'}),/Traduction simplifiée/)
  assert.match(body({aiState:'partial'}),/Traduction partielle/)
  assert.doesNotMatch(body({},'',{translate:false}),/Préservez|Copier le texte traduit/)
  assert.match(body({},'',{translate:false}),/Keep the original/)
  assert.match(body({notes:[],original:''}),/pas fourni de notes/)
  const hostile=body({original:'<svg onload="erreur">',notes:[['<script>','<img>']]})
  assert.doesNotMatch(hostile,/<script>|<img>|<svg onload/)
  const pending=body({aiState:'queued',aiPosition:2,notes:[],original:'Détail. '.repeat(3500)})
  assert.match(pending,/position 2/)
  assert.match(pending,/<details open>/)
  const french=body({aiState:'original',notes:[],original:'## Détails\n- **Conservez** `alpha.dll`\n```\n## valeur\n```'})
  assert.match(french,/Détails\n• Conservez alpha.dll\n## valeur/)
  assert.doesNotMatch(french,/Relancer la traduction|## Détails|\*\*Conservez/)
  assert.match(translationCopy({...release,notes:[['## Installation','- **Lire** `a.ini`']]}),/^Installation\n• Lire a.ini$/)
  assert.match(pending,/Détail\. <\/p>/)
  assert.doesNotMatch(pending,/en cours|Relancer la traduction/)
  const previous=body({aiState:'working',aiKind:'summary',summaryNotes:undefined},'summary')
  assert.match(previous,/Dernière traduction disponible/)
  assert.doesNotMatch(previous,/<strong>Résumé intelligent IA/)
  assert.doesNotMatch(body({},'',{translationPrefs:{mode:'original'}}),/Relancer la traduction/)
})
test('Préférences et compteurs • héritage et distinction du budget interne',()=>{
  assert.deepEqual(translationOptions({}),translationDefaults)
  assert.equal(translationDefaults.simpleAt,1500)
  assert.deepEqual(translationOptions({translationPrefs:{preferNew:false,backfill:true}}),translationDefaults)
  assert.equal(translationDefaults.summaryAt,3000)
  assert.equal(translationOptions({translationPrefs:{summaryAt:5000}}).summaryAt,5000)
  assert.equal(translationOptions({},{translationPrefs:{summaryAt:5000}}).summaryAt,5000)
  const s={translationPrefs:{mode:'summary',summaryAt:13000,keepOriginal:false}}
  assert.equal(translationOptions(s,{translationPrefs:{mode:'auto'}}).mode,'auto')
  assert.equal(translationOptions(s,{translate:false}).mode,'original')
  assert.equal(translationOptions(s).keepOriginal,false)
  assert.doesNotMatch(diagnostics({}),/0 appels|undefined|NaN/)
  const text=diagnostics({translationStats:{translated:0,calls:3,limit:123,remaining:120,neurons:124.75,
    lastSuccess:now,resetAt:now+3600000,lastError:'<script>',lastReason:'interruption'}})
  assert.match(text,/interne/)
  assert.match(text,/123 appels/)
  assert.match(text,/120 appels/)
  assert.match(text,/estimée/)
  assert.match(text,/Traitement interrompu/)
  assert.match(text,/15:00/)
  assert.doesNotMatch(text,/<script>|undefined|NaN/)
})
test('Relais en mémoire • réglages synchronisés dans les deux sens et dédoublonnage des demandes',()=>{
  const token=randomBytes(32).toString('base64url')
  const db=initial(now),env={PC_HASH:hash(token),AI:{run:()=>assert.fail('Appel externe inattendu')}}
  let session
  const call=(path,body={},auth)=>route(db,{path:'/api/'+path,body:{...body,nonce:randomUUID(),stamp:now},session,auth},env,now)
  const pc=(op,fields={})=>call('pc',{op,...fields},'Bearer '+token)
  session=call('join',pc('pair')).cookie
  pc('poll',{sources:[{repo:'demo/lecture',bootstrap:[{id:12,tag_name:'v3',body:'Keep demo.ini.',
    published_at:new Date(now-3000).toISOString(),assets:[]}]}]})
  const r=db.s.repos[0],p=r.releases[0]
  // Simuler le stockage séparé du texte par SQLite, sans lancer de modèle.
  p.detail=hash(p.original)
  p.original=''
  const prefs={...translationDefaults,detail:'long',summaryAt:8000}
  const kind='translationSettings'
  call('action',{kind,target:'global',value:prefs})
  assert.deepEqual(pc('desktop').translationPrefs,prefs)
  assert.throws(()=>call('action',{kind,target:r.id,value:{...prefs,summaryAt:900}}))
  pc('desktop-action',{kind,target:r.id,value:{...prefs,mode:'original'}})
  const phone=call('state')
  assert.equal(translationOptions(phone,phone.repos[0]).mode,'original')
  const request=value=>call('action',{kind:'translationRequest',target:p.id,value})
  assert.throws(()=>request('summary'))
  call('action',{kind,target:r.id,value:null})
  request('summary')
  request('summary')
  assert.throws(()=>request('full'))
  const a=call('state'),b=pc('desktop')
  assert.equal(a.translationStats.waiting,1)
  assert.equal(a.translationStats.calls,0)
  assert.equal(a.repos[0].releases[0].aiPosition,1)
  assert.equal(b.repos[0].releases[0].aiState,'queued')
  assert.equal(b.repos[0].releases[0].aiKind,'summary')
  assert.deepEqual(a.translationStats,b.translationStats)
})
