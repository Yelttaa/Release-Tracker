"""Mesures comparables V6 et V7. Le compte rendu produit ne contient que des agrégats."""
from collections import defaultdict
from datetime import datetime
from difflib import SequenceMatcher
import hashlib
import json
import math
import time
import re
from statistics import median
import unicodedata
from urllib.request import build_opener
import windows


SLOT = 1800000


def snapshots():
    """Lecture passive des instantanés authentifiés, sans écriture dans le cache de la V6."""
    import Receiver as legacy
    import hmac
    topic,_=legacy.load_profile()
    if not topic: raise ValueError()
    channel="rtlist-"+hmac.digest(topic.encode("ascii"),b"tracker/list/channel/v2","sha256").hex()[:48]
    groups={}
    with build_opener(windows.NoRedirect()).open("https://ntfy.sh/"+channel+"/json?poll=1&since=24h",timeout=15) as result:
        for line in result.read(16*1024*1024).splitlines():
            try:
                event=json.loads(line)
                if event.get("topic")!=channel or event.get("event")!="message": continue
                tag,ident,index,count,part=event["message"].split("|")
                i,n=int(index),int(count)
                if tag!="list1" or not 0<=i<n<=32: continue
                parts=groups.setdefault((ident,n),{})
                parts[i]=part.encode("ascii")
                if len(parts)==n:
                    encoded=b"".join(parts[j] for j in range(n))
                    if hashlib.sha256(encoded).hexdigest()[:24]!=ident: continue
                    try:
                        stamp,rows=legacy.decode_list(encoded,topic,True)
                    except (ValueError,OSError):
                        continue
                    if stamp<=time.time()+300: yield stamp,rows
                    del groups[(ident,n)]
            except (KeyError,ValueError,TypeError,AttributeError,IndexError): continue


def slots(data, now):
    first = (data["start"]+SLOT-1)//SLOT
    last = min(now, data["end"]-1)//SLOT
    return set(range(first,last+1))


def remember6(data, stamp, rows):
    expected = data["initial"]
    checked = {r[0].lower(): r[3].get("checked",0)*1000 for r in rows if r[2]}
    values = [checked[k] for k in expected if k in checked and checked[k]]
    if not values or not data["start"] <= max(values) < data["end"]:
        return
    step = max(values)//SLOT
    count = sum(x//SLOT==step for x in values)
    complete = count==len(expected) and set(checked)==set(expected)
    # Un catalogue peut être réémis sans contrôle supplémentaire.
    data.setdefault("checks6",{})[str(max(values))] = dict(at=max(values),ok=complete,sources=count)


def cadence(rows, expected):
    good = sorted({r["at"] for r in rows if r["ok"] and r["at"]//SLOT in expected})
    covered = {stamp//SLOT for stamp in good}
    return dict(ok=len(covered),extra=len(good)-len(covered),gaps=len(expected-covered),
                failed=sum(not r["ok"] for r in rows if r["at"]//SLOT in expected),
                intervals=[(b-a)/1000 for a,b in zip(good,good[1:])])


def normal(text):
    text = unicodedata.normalize("NFC",text).casefold().replace("’","'")
    return " ".join(re.findall(r"[\w]+(?:[./'+-][\w]+)*%?",text))


def text6(body):
    # Le message V6 débute par état, transition et date. Exclure les données de l’archive.
    content = body.split("\n\n",1)
    if len(content)<2:
        return ""
    return re.split(r"\n\n(?:📦 Téléchargement|🔗 Publication GitHub)",content[1])[0]


def translation(a,b,clipped=False):
    left,right=normal(a),normal(b)
    if not left or not right:
        return "absent"
    if left==right:
        return "same"
    if clipped and right.startswith(left):
        return "prefix"
    return "different"


def markers(a,b):
    # Le relais borne l’extrait en unités UTF-16 JavaScript. Un texte à la limite
    # ne permet pas de déduire qu'une référence de fin a disparu de la traduction.
    if len(b.encode("utf-16-le",errors="surrogatepass"))>=3600:
        return {"limited":True}
    left,right=normal(a).split(),normal(b).split()
    if not left or not right:
        return {}
    result={"overlap":round(100*SequenceMatcher(None,left,right,autojunk=False).ratio())}
    patterns={"numbers":r"\d+(?:[.,]\d+)*%?",
              "files":r"\b[\w.-]+\.(?:dll|ini|txt|json|zip|xml|cfg|exe|toml|yaml|yml|log|csv|lua|dat)\b"}
    for key,pattern in patterns.items():
        first,second=(sorted(re.findall(pattern,s.casefold())) for s in (a,b))
        if first or second:
            result[key]=first==second
    return result


def describe_markers(rows):
    scores=[r["overlap"] for r in rows if "overlap" in r]
    limited=sum(bool(r.get("limited")) for r in rows)
    if not scores and not limited:
        return "Aucune paire disponible pour comparer les repères techniques."
    parts=[]
    if scores:
        parts.append(f"{len(scores)} paire(s) comparée(s), similarité des suites de mots de {min(scores)} à {max(scores)} %.")
        for field,label in (("numbers","chiffres"),("files","noms de fichiers reconnus")):
            matches=[r[field] for r in rows if field in r]
            if matches:
                parts.append(f"Écarts sur les {label} — {matches.count(False)} sur {len(matches)}.")
    if limited:
        parts.append(f"{limited} extrait(s) à la limite de lecture exclus de cette analyse.")
    return " ".join(parts)


def texts(data, sources, meta, history, alerts):
    latest=[]
    for r in sources:
        prev=meta.get(r["repo"],{})
        if not prev.get("tag") or prev.get("tag")!=r["latest"]:
            continue
        summary=prev.get("summary","")
        match=next((x for x in r.get("summaries",[]) if x["tag"]==r["latest"] and x["ready"]),{})
        latest.append(translation(summary,match.get("text",""),len(summary)>=650))
    data["latestTexts"]=latest
    times=data.setdefault("time6",{})
    pairs=data.setdefault("pairs",{})
    by_repo={r["repo"]:r.get("summaries",[]) for r in sources}
    for key,when,_,body in history:
        if key not in alerts:
            continue
        times[key]=when*1000
        repo,tag=alerts[key]
        match=next((x for x in by_repo.get(repo,[]) if x["tag"]==tag and x["ready"]),{})
        a,b=text6(body),match.get("text","")
        result=translation(a,b)
        if result!="absent" or key not in pairs:
            pairs[key]=result
            data.setdefault("markers",{})[key]=markers(a,b)


def earlier_texts(sources, history, alerts):
    # Échantillon de contexte seulement. Ne pas l’inclure dans les alertes ni les délais de la campagne.
    items={(r["repo"],x["tag"]):x.get("text","") for r in sources
           for x in r.get("summaries",[]) if x.get("ready")}
    pairs={}
    for key,_,_,body in history:
        if key in alerts and tuple(alerts[key]) in items:
            k=tuple(alerts[key])
            a,b=text6(body),items[k]
            pairs[k]=translation(a,b),markers(a,b)
    return [label for label,_ in pairs.values()],[m for _,m in pairs.values()]


def delays(data,proof):
    six=defaultdict(list)
    for event,(repo,tag) in data["history"].items():
        if event in data.get("time6",{}):
            six[repo,tag].append(data["time6"][event])
    seven=defaultdict(list)
    for e in proof["events"]:
        if e.get("acceptedAt"):
            seven[e["id"]].append(e["acceptedAt"])
    times6,times7,delta=[],[],[]
    for rid,row in data["known"].items():
        at=row.get("at")
        if not at: continue
        stamp6=min((t for t in six[row["repo"],row["tag"]] if t>=at),default=None)
        stamp7=min((t for t in seven[rid] if t>=at),default=None)
        if stamp6: times6.append((stamp6-at)/1000)
        if stamp7: times7.append((stamp7-at)/1000)
        if stamp6 and stamp7: delta.append((stamp7-stamp6)/1000)
    return times6,times7,delta


def duration(seconds):
    sign="−" if seconds<0 else ""
    minutes,rest=divmod(abs(round(seconds)),60)
    return f"{sign}{minutes} min {rest:02d} s"


def timing(values):
    if not values: return "aucun délai mesurable"
    v=sorted(values)
    return (f"{len(v)} mesure(s), médiane {duration(median(v))}, "
            f"95ᵉ percentile {duration(v[math.ceil(.95*len(v))-1])}, maximum {duration(v[-1])}")


def wording(labels):
    return (f"{labels.count('same')} identiques après normalisation, "
            f"{labels.count('prefix')} extraits concordants, "
            f"{labels.count('different')} différents et {labels.count('absent')} non comparables")


def when(ms):
    return datetime.fromtimestamp(ms/1000).strftime("%d/%m/%Y à %H h %M min %S s")


def report(data,proof,now):
    expected=slots(data,now)
    c6=cadence(data.get("checks6",{}).values(),expected)
    c7=cadence([dict(at=c["at"],ok=c["result"]=="ok" and c["sources"]==len(data["initial"]))
                for c in proof["checks"]],expected)
    a=data["audit"]
    t6,t7,gap=delays(data,proof)
    probes=list(data.get("observations",{}).values())
    phase="intermédiaire" if now<data["end"] else "de fin de fenêtre"
    total=len(data["initial"])
    errors=sum(bool(p["versions"] or p["favorites"] or p["scope"] or p["pc"] or p["read_errors"]) for p in probes)
    matched=sum(e["id"] in data["known"] for e in proof["events"])
    out=[f"# Release Tracker · bilan {phase}",
         f"Période du {when(data['start'])} au {when(data['end'])}, heure du PC. Relevé du {when(now)}.",
         "## Cadence de surveillance",
         f"{total} dépôts, {len(expected)} créneaux écoulés sur 96. Un passage complet couvre toute la sélection. "
         "Les relevés de comparaison Codex sont distincts des vérifications effectuées à la demi-heure.",
         "| Mesure | V6 | V7 |\n|---|---:|---:|\n"+
         f"| Créneaux complets observés | {c6['ok']} | {c7['ok']} |\n"+
         f"| Créneaux sans preuve complète | {c6['gaps']} | {c7['gaps']} |\n"+
         f"| Contrôles supplémentaires | {c6['extra']} | {c7['extra']} |\n"+
         f"| Relevés incomplets ou en erreur | {c6['failed']} | {c7['failed']} |",
         "Intervalle V6 entre contrôles complets — "+timing(c6["intervals"])+".",
         "Intervalle V7 entre contrôles complets — "+timing(c7["intervals"])+".",
         "Les instantanés V6 sont authentifiés, les créneaux V7 proviennent du relais. Un relevé manquant peut être causé par la rétention du canal, une interruption ou le délai d’un passage en cours.",
         "## Publications et notifications",
         f"{a['reference']} publication(s) publique(s) de référence. {matched} détection(s) V7 correspondant à ces identifiants. "
         f"{a['v6']} alertes V6 observées et {a['v7']} alertes V7 créées, dont {a['apple']} acceptées par Apple.",
         f"Sans alerte rapprochée — V6 {a['absent6']}, V7 {a['absent7']}. Doublons possibles — V6 {a['double6']}, V7 {a['double7']}. "
         f"Hors référence — V6 {a['hors_reference6']}, V7 {a['hors_reference7']}.",
         f"Envois V7 sans acceptation constatée {a['non_confirmes']}. Échecs définitifs {a['erreurs']}. "
         f"Journal saturé {'oui' if a['saturation'] else 'non'}.",
         "Délai de publication à ntfy — "+timing(t6)+".",
         "Délai de publication à l’acceptation par Apple — "+timing(t7)+".",
         "Écart V7 moins V6 pour les mêmes publications — "+timing(gap)+".",
         "Une valeur négative indique une acceptation Apple plus tôt que l’horodatage ntfy. Ces horodatages serveur ne mesurent pas la réception physique sur l’iPhone. Une alerte sur chaque canal est attendue. Les rappels et simulations sont exclus.",
         "## Traductions",
         "Dernières versions communes au relevé — "+wording(data.get("latestTexts",[]))+".",
         "Échantillon historique commun, exclu des compteurs de la campagne — "+wording(data.get("earlier",[]))+".",
         describe_markers(data.get("earlierMarkers",[])),
         "Nouvelles alertes V6 et fiches V7 — "+wording(list(data.get("pairs",{}).values()))+".",
         describe_markers(list(data.get("markers",{}).values())),
         "La similarité porte sur les mots dans leur ordre d’apparition. Ce pourcentage ne mesure pas la qualité de la traduction. Les chiffres et les noms de fichiers reconnus sont comparés séparément sur les paires qui en contiennent.",
         "Comparaison des textes disponibles sans les icônes de présentation. Le catalogue V6 est limité à 650 caractères et peut contenir le texte original. Les alertes V6 sont comparées aux résumés V7, limités à 1 800 caractères pour ce relevé. Un écart de texte ne démontre pas une erreur de traduction. La bannière système V7 est volontairement générique.",
         "## Synchronisation",
         f"{len(probes)} rapprochement(s), dont {errors} avec un écart. Au dernier relevé, "
         f"{probes[-1]['versions']} divergence(s) de version, {probes[-1]['favorites']} de favori, "
         f"{probes[-1]['scope']} de périmètre et {probes[-1]['pc']} entre la base PC et le relais.",
         f"Sources GitHub inaccessibles au dernier relevé {probes[-1]['unread']}. "
         f"Erreurs de lecture et sources non vérifiées depuis le début {sum(p['unread']+p['read_errors'] for p in probes)}. "
         f"Contrôles V7 réussis sans agent Windows {sum(not c['online'] and c['result']=='ok' for c in proof['checks'])}.",
         "Vérifier les écarts après le passage suivant. Les publications retirées entre deux contrôles, les préférences de silence et la réutilisation d’un tag peuvent limiter le rapprochement. Aucun changement de production n’est automatique."]
    if not a["reference"]:
        out.append("Aucune publication nouvelle observée. La fiabilité des alertes automatiques et leur délai restent à établir sur des événements réels.")
    if errors or c6['gaps'] or c7['gaps'] or any(p['unread'] for p in probes) or a["saturation"]:
        out.append("Les écarts ou lacunes indiqués ci-dessus nécessitent une vérification avant toute conclusion sur l’exhaustivité.")
    return "\n\n".join(out)+"\n"


def write_report(data,proof):
    target=windows.archive.safe_path(windows.ROOT.parent / "MESURES-48H.md")
    tmp=windows.archive.safe_path(target.with_suffix(".tmp"))
    tmp.write_text(report(data,proof,data["auditAt"]),encoding="utf-8")
    tmp.replace(target)
