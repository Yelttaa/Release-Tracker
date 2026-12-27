"""Extraction de faits du changelog et composition de notifications en texte brut."""
import html
import json
import os
from pathlib import Path
import re
import subprocess
import sys

SECTIONS=("🆕 Nouveautés","🐛 Corrections de bugs","⚡ Performances","🔧 Améliorations",
          "⚠️ Informations importantes","📦 Instructions d’installation","🚨 Incompatibilités")
# Match version titles, not a dependency version in a change.
VERSION=re.compile(r"^(?:(?:release|version|changelog|notes? de version|changes (?:for|in))\s*[:\-]?\s*)?"
                   r"v?(\d+(?:\.\d+)*(?:[-+][\w.-]+)?)(?=$|\s|:)",re.I)
HEADER=re.compile(r"^(?:what.s new|what.s changed|changelog|release notes|changes?|details?|"
                  r"bug ?fix(?:es)?|fix(?:es|ed)?|new|updating[?]?|features?|new features?|added|changed|improvements?|"
                  r"enhancements?|performance[s]?|optimisations?|breaking changes?|important|warnings?|"
                  r"known issues?|installation(?: instructions)?|notes?|corrections?(?: de bugs)?|"
                  r"améliorations?|nouveautés?|incompatibilités?|informations importantes)[:.! ]*$",re.I)
NOISE=re.compile(r"^(?:thanks?\b|thank you\b|merci (?:à|aux)\b|special thanks|sponsor|support (?:us|me)|"
                 r"donate|buy me|full changelog|view (?:the )?diff|join (?:us|our)|follow (?:us|me)|"
                 r"the full list|patreon|contributors?\b|new contributors|credits?\b|@[\w-]+ made their first|"
                 r"misc(?:ellaneous)? (?:fixes|changes)|various (?:bug )?fixes|corrections diverses)",re.I)
EN=re.compile(r"\b(?:added|changed|updated|improved|fix(?:ed|es)?|reduced|remove[ds]?|new|support for|"
              r"faster|optimized|performance|the|when|while|with|for|before|after|please|must|do not|"
              r"you|your|are|has|this|may|keep|own|take|can|will|no longer|without|during|"
              r"install|extract|close|use|open|delete|backup|back up|restore|download|copy|run|restart|crash|files?|now|loading|using|save|settings|startup|requires?|issue|unable|allow\w*)\b",re.I)
FR=re.compile(r"\b(?:la|les|le|du|des|une|pour|avec|avant|ajout\w*|corrig\w*|amélior\w*|lors|dans|"
              r"démarrage|fermez|faites|version française|nouvelles?|sauvegarde|mise en place|résolu|fichiers?|chargement|ne|sur|mise à jour|réduction)\b",re.I)
TECH=re.compile(r"(?<!\w)(?:[\w-]+(?:\.[\w-]+)+|[vV]?\d+(?:[.,]\d+)*%?|[A-Z]{2,}\d*|"
                r"\w*[a-z][A-Z]\w*|--[\w-]+|[\w-]*\d[\w-]*)(?!\w)")
URGENT=(6,4,5)
PRODUCT=re.compile(r"\b(?!(?:Open|Run|Copy|Use|Install|Delete|Download|Added|New|Fixed|Updated|Remove|The)\b)"
                   r"[A-Z][\w-]*(?: [A-Z][\w-]*)+\b(?!\.\w)|\b[A-Z][\w-]*(?= (?:edition|launcher)\b)"
                   r"|(?<!\w)\.[a-zA-Z0-9]{2,8}\b|(?<!\w)(?:[a-zA-Z]:\\|\./)[^\s,;]+(?<![.?!])")
SHORT_FR={
    "improved performance":"Performances améliorées.",
    "autosaves count too":"Les sauvegardes automatiques sont également concernées.",
    "you keep it":"Vous conservez cet élément.",
}


def prepare_sentence(src,protected):
    """Keep code and product names out of the translation vocabulary."""
    terms={}
    names=[re.escape(s) for s in sorted(set(protected),key=len,reverse=True) if s and s in src]
    matcher=re.compile("|".join(names+[PRODUCT.pattern,TECH.pattern]))
    def marker(match):
        key="ZXQ"+str(len(terms)+1)
        terms[key]=match[0]
        return key
    text=matcher.sub(marker,src)
    # Resolve common ambiguities for the small English-French model.
    for pattern,replacement in (
        (r"\b(mod|plugin|extension) still on\b",r"\1 still enabled"),
        (r"\b(mod|plugin|extension) is off\b",r"\1 is disabled"),
        (r"\bswitch the (mod|plugin|extension) off\b",r"disable the \1"),
        (r"\bgo back to that save\b","reload that save"),
        (r"\bare dropped from (that|the) save\b",r"are removed from \1 save file"),
        (r"\bwalking keys\b","movement keys"),
        (r"\binstaller knows\b","installer recognizes"),
        (r"^We have not (?:tried|tested) either on (.+?) yet\.$",r"Neither has been tested on \1 yet."),
        (r"^Own several\b","You can own several"),
        (r"^Take (.+?) off in the\b",r"Remove \1 in the"),
        (r", and putting one on fills your (\w+)\.$",r". If you wear one, your \1 is fully restored."),
    ):
        text=re.sub(pattern,replacement,text)
    return text,terms


def restore_sentence(src,out,terms,protected):
    if not isinstance(out,str):return src
    if re.findall(r"ZXQ\d+",out)!=list(terms):return src
    if "save" in src.casefold():
        out=out.replace("le jeu sauve ","le jeu enregistre la partie ")
        out=out.replace("fichier d'enregistrement","fichier de sauvegarde")
        out=out.replace("ce jeu sauvegardé","cette sauvegarde")
        out=out.replace("le mod est désactivé ou ne charge pas","le mod est désactivé ou n’a pas pu se charger")
        out=re.sub(r"peuvent être sauvé(e?)s\b",r"peuvent être enregistré\1s",out)
    if "keys" in src:out=out.replace("clés de mouvement","touches de déplacement").replace("touches de mouvement","touches de déplacement")
    if "wardrobe" in src:out=out.replace("l'armoire","la garde-robe")
    if "launcher" in src:out=out.replace("vrai lanceur","lanceur réel")
    if src.startswith("Extract "):
        out=re.sub(r"^Extraire (?:le zip|l'archive ZIP) ","Décompressez l’archive ZIP ",out)
        if out.startswith("Décompressez "):out=out.replace(" et exécuter "," et exécutez ")
    if terms:out=re.sub(r"ZXQ\d+",lambda m:terms[m[0]],out)
    return out if trustworthy(src,out,protected) else src


def category(s,default=3):
    for i,pattern in (
        (6,r"breaking|incompatib|no longer (?:works|support)|not compatible|n’est plus compatible"),
        (4,r"important|warning|attention|known issue|unresolved|still crash|not fixed|do not|must |obligatoire|ne pas|sauvegardez"),
        (5,r"\b(?:re)?install(?:ation|ing)?\b|updating|réinstall|décompresse|unzip|extract to|copiez|installez"),
        (2,r"performance|optimi[sz]|speed up|faster|latenc|reduced (?:memory|load|cpu)|accélér|temps de chargement"),
        (1,r"\b(?:fix(?:es|ed)?|corrected|resolved|bug|corrig\w*|correction\w*|correctif\w*|résolu\w*)\b"),
        (0,r"\b(?:add(?:ed|s)?|new|features?|introduc\w*|ajout\w*|nouve\w*)\b"),
        (3,r"improv|enhanc|changed|amélior|updated")):
        if re.search(pattern,s,re.I):return i
    return default


def clean(s):
    s=re.sub(r"!\[[^\]]*\]\([^)]*\)","",s)
    s=re.sub(r"\[([^\]]+)\]\([^)]*\)",r"\1",s)
    s=re.sub(r"(?:\s+by @[\w-]+)?\s+in https?://github\.com/\S+/pull/\d+.*$","",s)
    s=re.sub(r"https?://\S+|<[^>]+>|\s+\(#\d+\)$|[\x00-\x1f\u202a-\u202e\u2066-\u2069]"," ",s)
    return " ".join(s.replace("**","").replace("__ "," ").strip(" #•*>\t").split())


def extract(row):
    body=html.unescape(row.get("body") or "")
    body=re.sub(r"<!--.*?(?:-->|\Z)","",body,flags=re.S)
    tag=row.get("tag_name","").lower().lstrip("v")
    title=(row.get("name") or "").strip()
    if tag and re.search(r"(?<![\w.])v?"+re.escape(tag)+r"$",title,re.I):title=""
    if title.lower().lstrip("v")==tag:title=""
    blocks={None:[]}
    section=None
    kind=3
    skip=fenced=False
    for raw in [title,*body.splitlines()]:
        if raw.lstrip().startswith(("```","~~~")):
            fenced=not fenced
            continue
        if fenced:continue
        s=clean(raw)
        heading=raw.lstrip().startswith(("#","**"))
        label=re.sub(r"^[^\w\[]+","",s).strip("[] ").replace("] "," ").strip("`")
        version=VERSION.match(label)
        if re.match(r"^(?:previous releases?|older versions?|historique|précédemment|previous versions?|anciennes versions?|unreleased)\b",label,re.I):
            section="excluded"
            continue
        if version and (heading or version.end()==len(label) or re.match(r"^v?\d+\.\d+[\s:]+[-:(]",label)):
            section=version[1].casefold()
            blocks.setdefault(section,[])
            kind,skip=3,False
            continue
        if not s:continue
        if heading and raw.strip().startswith("**") and "**" in raw.strip()[2:] and not raw.strip().endswith("**"):
            heading=False
            kind=4 if re.match(r"^\*\*[^*]+:\*\*",raw.strip()) else 3
        if heading or HEADER.fullmatch(label):
            skip=bool(re.match(r"^(?:credits?|crédits?|contributors?|new contributors|acknowledg|thanks|sponsors?|roadmap|todo)\b",label,re.I))
            kind=category(label)
            if HEADER.fullmatch(label) or len(label.split())<2:continue
        s=re.sub(r"^(?:[-+*•]|\d+[.)]|\[[ xX]\])\s+","",s).strip()
        if skip or section=="excluded" or NOISE.match(s) or HEADER.fullmatch(s):continue
        # Keep consequences and caveats with the instruction that precedes them.
        for line in ([s] if len(s)<420 else re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ü])",s)):
            if len(line)<6 or NOISE.match(line) or not re.search(r"\w+\s+\S",line):continue
            protected=re.findall(r"`([^`]+)`",line)
            line=line.replace("`","").strip()
            group=category(line,kind)
            if kind!=3 and group not in (4,6):group=kind
            blocks[section].append((group,line,protected))
    # If multiple versions are present, never infer that an unlabelled preamble is current.
    candidates=blocks.get(tag,[]) if len(blocks)>1 else blocks[None]
    unique={}
    for entry in candidates:
        unique.setdefault(entry[1].casefold().rstrip("."),entry)
    entries=list(unique.values())
    ranked=sorted(entries,key=lambda r:(r[0] not in URGENT,len(r[1])>440,len(r[1])<17))
    return ranked[:10]


def translate(lines):
    here=Path(__file__).resolve().parent
    if not (here/".translation"/"model.bin").is_file():return lines
    env={k:v for k,v in os.environ.items() if k.upper() in {"SYSTEMROOT","WINDIR","TEMP","TMP","LANG"}}
    run=subprocess.run([sys.executable,"-I","-B",str(here/"translate_worker.py")],
        input=json.dumps(lines).encode(),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
        env=env,timeout=22,check=True,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    return json.loads(run.stdout)


def trustworthy(src,out,protected):
    if not isinstance(out,str) or not out.strip() or "\n" in out or "�" in out or "<unk>" in out:return False
    if not .45*len(src)<=len(out)<=2.6*len(src):return False
    if not all(name in out for name in protected+TECH.findall(src)):return False
    if "<" in out or "http://" in out or "https://" in out:return False
    if re.findall(r"\d+",out)!=re.findall(r"\d+",src):return False
    if re.search(r"\b(?:not|never|no longer|don't|cannot|can't|won't|doesn't)\b",src,re.I) and not re.search(r"\b(?:pas|jamais|plus|aucune?|impossible|ni)\b",out,re.I):return False
    if re.search(r"\bbefore\b",src,re.I) and not re.search(r"\bavant\b",out,re.I):return False
    if re.search(r"\b(?:after|afterwards)\b",src,re.I) and not re.search(r"\b(?:après|ensuite|puis)\b",out,re.I):return False
    if re.search(r"\bnever\b",src,re.I) and not re.search(r"\bjamais\b",out,re.I):return False
    return True


def details(row,automatic=True):
    entries=extract(row)
    lines=[line for _,line,_ in entries]
    crash=any(group==1 and re.search(r"crash|plantage|segfault",line,re.I) for group,line,_ in entries)
    queue=[]
    chunks=[]
    for i,line in enumerate(lines):
        parts=re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ü])",line) if automatic else [line]
        chunks.append(parts)
        if not automatic:continue
        for j,sentence in enumerate(parts):
            names=[name for name in entries[i][2] if name in sentence]
            if re.fullmatch(r"fix(?:ed)? (?:a )?crash (?:on (?:startup|launch)|at startup)\.?",sentence,re.I):
                parts[j]="Correction des plantages au démarrage."
            elif sentence.casefold().rstrip(".") in SHORT_FR:
                parts[j]=SHORT_FR[sentence.casefold().rstrip(".")]
            elif (EN.search(sentence) and not FR.search(sentence) and len(sentence)<420
                  and not re.search(r"ZXQ\d+",sentence,re.I)):
                prepared,terms=prepare_sentence(sentence,names)
                units=re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ü])",prepared)
                queue.append((i,j,units,terms,names))
    if queue:
        try:
            batch=[unit for _,_,units,_,_ in queue for unit in units]
            translated=translate(batch)
            if not isinstance(translated,list) or len(translated)!=len(batch):raise ValueError()
            results=iter(translated)
            for i,j,units,terms,names in queue:
                outputs=[next(results) for _ in units]
                if all(isinstance(out,str) and out.strip() and out!=unit
                       for unit,out in zip(units,outputs)):
                    chunks[i][j]=restore_sentence(chunks[i][j]," ".join(outputs),terms,names)
        except Exception:
            pass  # The source text is the fallback. No exception contents enter the logs.
    lines=[" ".join(part) for part in chunks]
    groups=[]
    for group in (6,4,5,0,1,2,3):
        bullets=["• "+lines[i] for i,(g,_,_) in enumerate(entries) if g==group and len(lines[i].encode())<=1200]
        if bullets:groups.append("\n".join([SECTIONS[group],*dict.fromkeys(bullets)]))
    return "\n\n".join(groups) or "Aucune note détaillée exploitable pour cette version.",crash


def message(row,event,transition,published,summary,zip_link):
    state="🟣 Préversion" if row.get("prerelease") else "🟢 Version stable"
    if event not in ("Préversion","Version stable"):state+=" · "+event
    parts=[f"{state}\n{transition}\nPublié le {published}",summary]
    assets=[a for a in row.get("assets",[]) if a.get("state")=="uploaded"]
    if assets:
        chosen=next((a for a in assets if zip_link and a.get("browser_download_url")==zip_link),None)
        size=chosen["size"] if chosen else sum(a["size"] for a in assets)
        label=(f"{size/1048576:.1f} Mo".replace(".",",") if size>=1048576 else
               f"{round(size/1024)} Ko" if size>=1024 else f"{size} octets")
        info=("Fichier ZIP  ·  "+chosen["name"] if chosen else f"{len(assets)} fichier(s) au total")
        if not chosen and sum(a["name"].lower().endswith(".zip") for a in assets)>1:
            info+="\nPlusieurs ZIP · Choisis le fichier sur GitHub."
        parts.append(f"📦 Téléchargement\nTaille  ·  {label}\n{info}")
    return "\n\n".join(parts)


def encode(body):
    return json.dumps(body,ensure_ascii=False,separators=(",",":")).encode()


def fit(body,content,link):
    """Keep the transition, attachment and direct link. Remove whole bullets only."""
    parts=content.split("\n\n")
    tail=["🔗 Publication GitHub\n"+link] if link and "/releases/tag/" in link else [link] if link else []
    if parts[-1].startswith("📦 Téléchargement\n"):tail.insert(0,parts.pop())
    def place():
        body["message"]="\n\n".join(parts+tail)
        return len(encode(body))<=3850
    while not place() and len(parts)>1:
        lines=parts[-1].splitlines()
        if len(lines)>2:parts[-1]="\n".join(lines[:-1])
        else:parts.pop()
    if not place() and parts and parts[0].count("\n")>1:
        parts[0]=parts[0].rsplit("\n",1)[0]
    if not place():
        parts[:]=["Voir la publication sur GitHub."]
    if not place():raise ValueError("Message trop volumineux")
    return body


def examples(automatic=False):
    """Fictitious data only, no topic, signature or network."""
    items=[]
    for title,tag,prior,body in [
        ("Atelier","v2.3.3","v2.3.1","## New\nAdded support for multiple profiles.\n## Fixed\nFixed a crash when opening the settings menu.\n## Performance\nRéduction du temps de chargement des aperçus."),
        ("Nuance","v4.0-rc1","v3.8","## Incompatibilités\nLes profils v2 ne sont plus compatibles.\n## Installation\nCopiez le fichier `nuance.json` avant la migration.\n## Améliorations\nL’aperçu conserve le niveau de zoom."),
        ("Épure","v1.5","v1.4","")]:
        beta="rc" in tag
        link=f"https://github.com/example/demo/releases/tag/{tag}"
        zip_url=link.replace("/tag/","/download/")+f"/demo-{tag}.zip"
        row=dict(tag_name=tag,body=body,prerelease=beta,
                 assets=[] if not body else [dict(name="demo-"+tag+".zip",size=12845056,state="uploaded",browser_download_url=zip_url)])
        content=message(row,"Préversion" if beta else "Version stable",prior+" → "+tag,
                        "12/05/2026 à 16:30",details(row,automatic)[0],zip_url if body else None)
        items.append(fit({"title":"🔔 "+title,"link":link,"archive":zip_url if body else None,
                          "size":12845056},content,link))
    return items
