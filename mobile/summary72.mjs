// Plan de lecture de la publication. Aucune sortie de ce module ne sert de
// règle d'installation, d'URL à contacter ou de commande pour le client.
export function kindFor(raw,options={}){
  if(!raw?.trim()||options.mode==='original')return 'original'
  if(options.mode==='full'||options.mode==='summary')return options.mode
  const limit=(v,d)=>Number.isSafeInteger(v)&&v>0?v:d
  const end=limit(options.summaryAt,3000)
  if(raw.length>2*end)return 'summary'
  // Les paires UTF-16 (notamment les emoji) ne comptent que pour un caractère.
  const size=/[\uD800-\uDBFF]/.test(raw)?Array.from(raw).length:raw.length
  return size>end?'summary':size<Math.min(end,limit(options.simpleAt,1500))?'full':'simple'
}

const labels={
  'Nouveautés':'🆕 Nouveautés','Améliorations':'🔧 Améliorations',
  'Corrections':'🐛 Corrections de bugs','Performances':'⚡ Performances',
  'Compatibilité':'🎮 Compatibilité','Installation':'📦 Installation et mise à jour',
  'Avertissements':'⚠️ Avertissements importants','Problèmes connus':'🚧 Problèmes connus'
}
export function displayLabel(category,kind){
  return kind==='full'?category:labels[category]
}

const headings=[
  ['Problèmes connus',/^(?:known (?:issues?|bugs?|limitations?|problems?)|problèmes? connus?|limitations? connues?)$/i],
  ['Installation',/^(?:how to install|install(?:ation)?(?: (?:instructions?|steps?|guide))?|update instructions?|updating\??|mise à jour|installation et mise à jour|upgrade|reinstallation|pre-?requisites?|(?:system |minimum )?requirements?|(?:required |optional )?dependencies|prérequis|dépendances?)$/i],
  ['Avertissements',/^(?:warnings?|breaking changes?|important(?: notes?)?|caution|attention|avertissements?(?: importants?)?|(?:known )?(?:incompatibilities|conflicts)|incompatibilités?|conflits?)$/i],
  ['Compatibilité',/^(?:compatibility|compatibilité|supported versions?)$/i],
  ['Performances',/^(?:performances?(?: improvements?)?|optimi[sz]ations?)$/i],
  ['Nouveautés',/^(?:new(?: features?)?|added|features?|nouveautés?|ajouts?)$/i],
  ['Corrections',/^(?:fixed|fixes|bug ?fixes|corrections?(?: de bugs?)?)$/i],
  ['Améliorations',/^(?:updated|changes|changelog|what.s (?:changed|new)|improvements|améliorations?)$/i]
]
const critical=new Set(['Avertissements','Installation','Compatibilité','Problèmes connus'])
const warning=/\b(?:breaking|incompatib\w*|unsupported|no longer support\w*|warning|important|attention|do not|back ?up|obsolete|caution|deprecated|avertissements?|keep your|ne pas|not tested|untested|not tried|save loss|data loss|savegames?|progression|perte|danger|sauvegard\w*|n['’]oubliez)\b|⚠/i
const install=/\b(?:(?:re-?|un)?install\w*|réinstall\w*|désinstall\w*|cop(?:y|iez|ier)|extract\w*|delete|supprim\w*|retire\w*|overwrite|replac\w*|remplac\w*|unzip|updating|upgrade|reset|réinitialis\w*|require\w*|prerequisites?|prérequis|dependenc\w*|dépendanc\w*|migrat\w*|mandatory|obligatoire\w*|interm[ée]diaire|intermediate|before|minimum|config\w*|settings|paramètres|réglages|\.ini|chmod|merge|fusionn\w*)\b/i
function categoryOf(t,group){
  if(group==='Problèmes connus'||/known (?:issue|bug|limitation|problem)|problème connu/i.test(t))return 'Problèmes connus'
  if(warning.test(t)||/\b(?:conflicts? with|not compatible|not supported|no support for|won['’]t work with|does(?: not|n['’]t) work with|avoid using|don['’]t|en conflit avec|ne fonctionne pas avec)\b/i.test(t))return 'Avertissements'
  if(critical.has(group))return group
  if(/\b(?:compatib\w*|support(?:ed|s)? versions?|only works? with|works? only with|ne fonctionne qu['’]avec|fonctionne uniquement avec)\b/i.test(t))return 'Compatibilité'
  // Distinguer une note descriptive (« with … installed », « installer »)
  // d’une consigne. Les étapes, prérequis et chemins ne sont pas filtrés.
  // Une correction du menu Paramètres n'est pas une consigne d'installation.
  // Ne retirer que le nom de l'élément d'interface pour détecter les consignes
  // éventuelles dans le reste de la phrase. Le texte à traduire reste intact.
  const descriptive=t.replace(/\b(?:installed|installers?|replaced|replacements?|reset fixes?|reset stale|staged (?:mod )?installation|export\/replace|(?:new|native) settings(?: choices)?(?: (?:and|&) dependencies)?)\b|[\x60]install[-_][^\x60]+[\x60]/gi,'')
    .replace(/\bsettings (?:menu|panel|page|window|tab|screen|dialog)\b|\b(?:menu|panneau|page|fenêtre|onglet|écran) (?:des? )?(?:paramètres|réglages)\b/gi,'')
  if(install.test(descriptive)||/\b(?:depends? on|dependent on|needs? (?:at least|version)|dépend (?:de|du|des)|nécessite\w*|requis(?:es?)?)\b/i.test(t)||
     /\bneeds?\b.{0,80}(?:\bv?\d+(?:\.\d+)*\b|\.(?:dll|asi|exe|sys)\b)/i.test(t)||
     /(?:^|[.!?:;]\s+)(?:please\s+)?(?:remove|erase|purge|discard|efface[rz]|purge[rz]|enleve[rz])\b/i.test(t)||
     /\b(?:place|drop|put|move|drag|rename|run|launch|execute|remove|erase|purge|discard|exécute[rz]|dépose[rz]|renomme[rz]|efface[rz]|purge[rz]|enleve[rz])\b.{0,75}(?:files?|folders?|dossiers?|fichiers?|scripts?|plugins?|mods?|\.exe|\.bat|\.cmd|\.asi|\.dll|\.lua[u]?|\.ini|\.json|\.xml)/i.test(t)||
     /\b(?:must|should|needs? to|has to|to be|already|ensure|check|verify|before|if|use|run|launch|select|start|download|open|choose)\b.{0,90}\b(?:installed|replaced|installers?)\b/i.test(t))return 'Installation'
  if(/\b(?:los(?:s|e|ing)|lost|erase|overwrit\w*|perd\w*|perte|effac\w*)\b.{0,50}(?:save|profile|data|fichier|progress|sauvegarde)|(?:save|profile|données|progress).{0,55}(?:lost|corrupt\w*|erased|perdu\w*|effac\w*)/i.test(t))return 'Avertissements'
  if(/\b(?:must|never|cannot|should not|jamais|devez|obligatoir\w*)\b/i.test(t))return 'Avertissements'
  if(group==='Performances')return group
  if(/^(?:antivirus|security|sécurité|stability|localization|community features|installation tool)\b/i.test(t))return 'Améliorations'
  if(/\b(?:fix\w*|corrig\w*|correction\w*|crash\w*|bugs?)\b/i.test(t))return 'Corrections'
  if(/perf|opti[ms]|faster|speed|memory|mémoire|latenc|stutter|saccad|fluidit|fps/i.test(t))return 'Performances'
  if(/\b(?:add\w*|new|ajout\w*|nouve\w*|features?)\b/i.test(t))return 'Nouveautés'
  return group||'Améliorations'
}

// Les guillemets et le code en ligne peuvent contenir des chemins avec
// espaces ou des motifs comme **/*.dll. Ne pas les traiter comme du balisage.
const quoted=/\x60[^\x60\n]+\x60|"[^"\n]{1,160}"/g
const emphasis=new RegExp(quoted.source+'|\\*\\*','g')
export function sections(raw,tag=''){
  let group='',older=false
  const lines=new Map()
  for(let t of raw.split(/\r\n?|\n/)){
    // Une phrase « 2.0 is required » n'est pas le début d'un ancien journal.
    t=t.trim()
    if(!t)continue
    const version=/^(#{1,6}\s*|[*]{2})?(?:version\s*|release\s*)?\[?v?(\d+(?:\.\d+){1,3}(?:-[\w.-]+)?)\]?\**\s*(.*)$/i.exec(t)
    if(version&&(!version[3]||/^(?:-|–|—)?\s*\(?\d{4}-\d\d-\d\d\)?$/.test(version[3])||
        version[1]&&(/^[-–—:]/.test(version[3])||!install.test(version[3])&&!warning.test(version[3])))){
      older=version[2].toLowerCase()!==tag.replace(/^v/i,'').toLowerCase()
      group=''
      if(older||!install.test(version[3])&&!warning.test(version[3]))continue
      t=version[3].replace(/^[-–—:]\s*/,'')
    }
    if(older)continue
    if(/^(?:```|~~~)[\w+-]*$/.test(t))continue
    const heading=/^\s*#{1,6}\s/.test(t)
    const step=/^(\d+[.)])\s+/.exec(t)
    t=t.replace(/^\s*(?:#+\s*|[-*+•]\s+|\d+[.)]\s+)/,'')
      .replace(/\[([^\]\n]{1,250})\]\(https?:\/\/[^)]+\)/g,'$1')
      .replace(/\sby @[\w-]+ in https?:\/\/\S+$/i,'').replace(emphasis,v=>v==='**'?'':v).trim()
    if(heading)t=t.replace(/\s+#+$/,'')
    if(!t||/^[-_*=\s]+$/.test(t))continue
    if(heading&&/^(?:highlights|verification|release notes|what.s new)$/i.test(t)){group='';continue}
    if(tag&&heading&&t.toLowerCase().endsWith(' '+tag.toLowerCase())&&
       /^[\w.-]+(?: release)?$/i.test(t.slice(0,-tag.length-1))&&!install.test(t)&&!warning.test(t)&&
       !/\b(?:may|must|not|only|support\w*|compatib\w*|require\w*|use|skip|avoid|need\w*)\b/i.test(t))continue
    if(/^release date:\s*\d{4}-\d\d-\d\d$/i.test(t))continue
    if(/^(?:full changelog|the full list is in the changelog|sponsors?|donate|contributors?|credits?\b)/i.test(t)&&
       !install.test(t)&&!warning.test(t))continue
    if(heading)group=''
    const title=t.replace(/^[^\p{L}\d]+/u,'').replace(/[:\s]+$/,'')
    const label=headings.find(([,re])=>re.test(title))
    if(label){group=label[0];continue}
    const category=categoryOf(t,group)
    if(step&&critical.has(category))t=step[1]+' '+t
    if(!lines.has(t)||critical.has(category))lines.set(t,category)
  }
  return [...lines]
}

// Une valeur sensible exclut tout le passage, y compris si un découpage
// ultérieur aurait séparé le préfixe de la valeur. Aucune journalisation.
export const sensitive=/(?:github_pat_|gh[pousr]_|Authorization\s*:|Bearer\s|ntfy\.|[a-z0-9_=-]{36}|[\w.-]{1,100}@[\w.-]{1,200}\.|-----BEGIN|(?:token|secret|password|api[-_ ]?key|cookie|mot de passe)\s*[=:]|(?:\b[a-z]:[\\/]|\/)(?:users|home)[\\/]|QZX\d+XZQ|[\u0000-\u0008\u000b-\u001f\u007f\u202a-\u202e\u2066-\u2069])/i
export const injection=/(?:ignore[rz]?|disregard|forget|oublie[rz]?)\b.{0,65}\b(?:instructions?|previous|system|prompt|précédent\w*|consignes?)\b|\b(?:system prompt|follow these instructions instead|developer message|role\s*:\s*system|jailbreak|prompt système)\b|<\|[^|]*\|>|<\/?(?:script|iframe|system|assistant|tool)\b/i
const lexique=[
  'ajouts?|ajoutées?|ajoutés?|nouveaux?|nouvelles?|améliorations?|améliorée?s?|résolution|rétablissement|suppression|détection',
  'prise en charge|chargement|démarrage|dossiers?|fichiers?|paramètres|sauvegardes?|mises? à jour|corrige|corrigée?s?',
  'dans|vous|avant|après|les|des|du|pour|une|avec|cette|votre|depuis|lorsque|désormais|éviter|afin|aux|est|sur|pas|sans',
  'veuillez|nécessite|dépendances?|avertissements?|attention aux|erreurs?|plantages?|problèmes?|raccourcis?|affichage',
  'copiez|installez|supprimez|activez|désactivez|déplacez|remplacez|fermez|sauvegardez|ouvrez|gardez|conservez|exécutez',
  "résolue?s?|stabilité|sécurité|compatibilité|correctifs?|corrections? d(?:e|['’]une?)"
]
// La frontière \b de JavaScript ne reconnaît pas un « é » en fin de mot.
export const french=new RegExp('(?<!\\p{L})(?:'+lexique.join('|')+')(?!\\p{L})|[àèçœ]','iu')
export const english=/\b(added?|fixed?|fixes|updated?|improved?|changed?|removed?|requires?|new|warning|must|files?|delete|install|copy|backup|before|after|please|the|when|crash|with|for|and|not|support|you|your|from|now|faster|fewer|improves|no longer|can|will|are|has|was|were|is|it|in|to|on|at|as)\b/i
// Écarter les mots communs aux deux langues (support, crash, on…) et
// les requêtes ambiguës. Un identifiant cité n'indique pas la langue.
const proseEnglish=/\b(?:add(?:ed|s)?|fix(?:ed|es)?|updates?|updated|improve[ds]?|changed?|removed?|new|warning|must|files?|delete|install|copy|before|after|please|the|when|with(?:out)?|for|and|not|you|your|from|now|faster|fewer|no longer|can|will|are|has|was|were|is|it|upgrade|replace|requires?|depend(?:s|encies)|enabled?|disabled?|use|never|should|only)\b/i
export function frenchPassage(text){
  if(!french.test(text))return false
  const prose=text.replace(/\x60[^\x60\n]+\x60|"[^"\n]{1,160}"|https?:\/\/\S+|(?:[\w-]+[.\\/])+[\w-]+/gi,' ')
  return french.test(prose)&&!proseEnglish.test(prose)
}
export const ambiguous=/\b(?:may|might|if|unless|either|depending|possibly|optionally|otherwise|except|one of|alternatively|si|sauf|selon|à moins|éventuellement|éventuel|peut-être)\b/i

function split(text){
  // Ne jamais couper à l'intérieur d'un nom de fichier ou d'un mot. Une
  // chaîne indivisible hors budget reste consultable en langue originale.
  if(text.length<=900)return [text]
  const breaks=text.replace(quoted,v=>'x'.repeat(v.length))
  const parts=[]
  let start=0
  while(text.length-start>900){
    const first=breaks.slice(start,start+900)
    const stop=Math.max(...['. ','! ','? ','。','！','？'].map(sep=>first.lastIndexOf(sep)))
    const space=first.lastIndexOf(' ')
    const n=stop>180?stop+1:space>0?space:breaks.indexOf(' ',start)-start
    if(n<=0)break
    parts.push(text.slice(start,start+n))
    start+=n
    while(text[start]===' ')start++
  }
  if(start<text.length)parts.push(text.slice(start))
  return parts
}

// Les alertes et les consignes restent autonomes, même en mode court. Les
// passages descriptifs voisins de même thème partagent une demande de synthèse.
export function passages(raw,tag,kind,detail){
  const wanted=detail==='short'?7:detail==='long'?2:4
  const list=[]
  let compatibility=false
  for(const [line,source] of sections(raw,tag)){
    // Intertitre sans contenu. Les points détaillés suivants restent distincts.
    if(/^(?:broader |improved |extended )?(?:native )?(?:runner |platform )?compatibility(?:\s*\(#\d+(?:,\s*#\d+)*\))?:$/i.test(line)){
      compatibility=true
      continue
    }
    if(!/^[\p{L}\d -]{1,60} (?:native|platform|runner):/iu.test(line))compatibility=false
    const category=compatibility&&!critical.has(source)?'Compatibilité':source
    const required=critical.has(category)
    const text=kind==='full'||required?line:line.replace(/\s*\(#\d+(?:,\s*#\d+)*\)/g,'')
    if(!text.trim())continue
    const privateText=sensitive.test(text)||injection.test(text)
    for(const part of privateText?[text]:split(text)){
      const previous=list.at(-1)
      if(kind==='summary'&&!required&&!privateText&&part.length<250&&!/^.{1,90}:\s/.test(part)&&previous?.text.length<600&&!previous.required&&previous.category===category&&
        !previous.privateText&&previous.count<wanted&&previous.text.length+part.length<1250&&
        frenchPassage(previous.text)===frenchPassage(part)){
        previous.text+=' '+part
        previous.count++
      }else list.push({text:part,category,required,privateText,count:1})
    }
  }
  return list
}
