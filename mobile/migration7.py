"""Passerelle temporaire V6 vers V7. Aucun appel de publication, aucune écriture dans la V6."""
from collections import Counter
from datetime import datetime
import json
import re
import sys
import time
import uuid
from urllib.parse import unquote
from urllib.request import build_opener, Request
import windows


def require(test, message="Validation refusée"):
    if not test:
        raise ValueError(message)


def live_catalog():
    import tempfile
    import Receiver as legacy
    topic, _ = legacy.load_profile()
    require(topic)
    original = legacy.root
    try:
        # Le lecteur V6 met en cache les réponses. L’isoler dans le dossier du client V7.
        with tempfile.TemporaryDirectory(dir=windows.ROOT) as temp:
            legacy.root = windows.Path(temp)
            stamp, rows = legacy.fetch_list(topic, True)
    finally:
        legacy.root = original
    changes = legacy.local_edits(topic)
    view = legacy.preview_changes([r[:3] for r in rows], changes, stamp)
    require(not changes and -300 <= time.time()-stamp <= 4500, "Catalogue en attente ou ancien")
    refs = {windows.validate_repo(name.lower()): star for name, star, active in view if active}
    require(len(refs) == sum(r[2] for r in view))
    return refs, {r[0].lower(): r[3] for r in rows}


def public_releases(repo):
    url = "https://api.github.com/repos/" + windows.validate_repo(repo) + "/releases?per_page=100"
    req = Request(url, headers={"User-Agent": "Release-Tracker-Mobile", "Accept": "application/vnd.github+json"})
    with build_opener(windows.NoRedirect()).open(req, timeout=16) as response:
        raw = response.read(8388609)
        require(len(raw) <= 8388608)
        rows = json.loads(raw)
        require(isinstance(rows, list))
    return [dict(id="gh-"+str(r["id"]), tag=r["tag_name"],
                 at=int(datetime.fromisoformat(r["published_at"].replace("Z", "+00:00")).timestamp()*1000))
            for r in rows if not r.get("draft") and r.get("published_at")]


def save(data):
    path = windows.archive.safe_path(windows.ROOT / "comparison.dpapi")
    tmp = path.with_suffix("."+uuid.uuid4().hex)
    with tmp.open("xb") as f:
        f.write(windows.protect(json.dumps(data).encode()))
    tmp.replace(path)


def load():
    path = windows.archive.safe_path(windows.ROOT / "comparison.dpapi")
    if path.exists():
        return json.loads(windows.protect(path.read_bytes(), True))


def selection(refs, original, total, stars, exclude=False):
    selected = dict(refs)
    if exclude:
        require(len(original) == 1)
        selected.pop(original[0]["repo"].lower())
    require(len(selected) == total and sum(selected.values()) == stars, "Périmètre modifié")
    return [dict(repo=repo,star=star) for repo,star in selected.items()]


def prepare(total, stars, exclude=False):
    require(not load(), "Migration déjà préparée")
    original = json.loads((windows.ROOT / "sources.json").read_text(encoding="utf-8-sig"))
    refs, info = live_catalog()
    sources = selection(refs, original, total, stars, exclude)
    initial = {}
    equal = 0
    for item in sources:
        name = item["repo"]
        rows = public_releases(name)
        initial[name] = [r["id"] for r in rows]
        equal += info.get(name,{}).get("tag") == max(rows,key=lambda x:x["at"],default={}).get("tag")
    save(dict(plan=str(uuid.uuid4()), sources=sources, initial=initial, active=False,
              exclude=exclude, history={}, known={}, prepared=int(time.time()*1000)))
    print("Sources publiques confirmées", len(initial), "favoris", stars, "versions V6 concordantes", equal)


def begin(api, data):
    proof = api.send(op="evidence")
    if proof.get("plan") != data["plan"]:
        require(not proof.get("plan") and time.time()*1000-data["prepared"]<3600000)
        refs, _ = live_catalog()
        selected = {x["repo"]: x["star"] for x in data["sources"]}
        original = json.loads((windows.ROOT / "sources.json").read_text(encoding="utf-8-sig"))
        rows = selection(refs, original, len(selected), sum(selected.values()), data["exclude"])
        require({x["repo"]: x["star"] for x in rows} == selected)
        data["counts"] = proof["counts"]
        save(data)
    require(not proof["closed"])
    ack = api.send(op="adopt",plan=data["plan"],sources=data["sources"])
    data.update(active=True,start=ack["start"],end=ack["end"])
    save(data)
    print("Comparaison démarrée", date(data["start"]), "fin prévue", date(data["end"]))


def date(ms):
    return datetime.fromtimestamp(ms/1000).strftime("%d/%m/%Y %H:%M:%S")


def evidence(data, proof):
    require(proof.get("plan") == data["plan"] and not proof["closed"])
    rows = [r for r in proof["sources"] if r["active"]]
    require({r["repo"]:r["star"] for r in rows} == {x["repo"]:x["star"] for x in data["sources"]})
    print("Actifs",len(rows),"favoris",sum(r["star"] for r in rows),"autorisés",sum(bool(r["approved"]) for r in rows))
    print("Sources lues",sum(r["last"]>=data["start"] for r in rows),"fiches",sum(r["amount"] for r in rows),
          "traductions",sum(r["translated"] for r in rows))
    print("Écart compteurs depuis l’import",{k:v-data["counts"][k] for k,v in proof["counts"].items()})
    print("Contrôles",len(proof["checks"]), "complets",sum(c["result"]=="ok" and c["sources"]==len(rows) for c in proof["checks"]),
          "sans agent",sum(not c["online"] for c in proof["checks"]))
    return rows


def releases6(history, data):
    events = {}
    for event, when, title, body in history:
        if not data["start"] <= when*1000 < data["end"]+7200000 or title.startswith(("[Simulation]", "[TEST", "Rappel")):
            continue
        if not body.strip().split("\n")[0].strip() in ("🟢 Version stable", "🟣 Préversion"):
            continue
        links = re.findall(r"https://github[.]com/([\w.-]+/[\w.-]+)/releases/tag/([^\s]+)", body, flags=re.I)
        if links:
            repo, tag = links[-1]
            if repo.lower() in data["initial"]:
                events[event] = [repo.lower(),unquote(tag)]
    return events


def reconcile(known, history, proof):
    expected = Counter((r["repo"],r["tag"]) for r in known.values())
    six = Counter(tuple(r) for r in history.values())
    seven = Counter((e["repo"],e["tag"]) for e in proof["events"] if e["notice"])
    sent = Counter((e["repo"],e["tag"]) for e in proof["events"] if e["accepted"])
    def repetitions(received):
        return sum(max(0,n-max(1,expected[k])) for k,n in received.items())
    return dict(reference=sum(expected.values()), v6=sum(six.values()), v7=sum(seven.values()),
                absent6=sum((expected-six).values()), absent7=sum((expected-seven).values()),
                double6=repetitions(six), double7=repetitions(seven), hors_reference6=len(six.keys()-expected.keys()),
                hors_reference7=len(seven.keys()-expected.keys()),
                apple=sum(sent.values()), non_confirmes=sum((seven-sent).values()),
                erreurs=sum(e["failed"] for e in proof["events"]), saturation=proof["overflow"])


def audit(data, proof):
    import compare48 as report
    import Receiver as legacy
    import sqlite3
    require(proof.get("plan") == data["plan"] and not proof["closed"])
    rows = [r for r in proof["sources"] if r["active"]]
    selected = {r["repo"]:r["star"] for r in data["sources"]}
    active = {r["repo"]:r["star"] for r in rows}
    local={}
    try:
        db=sqlite3.connect((windows.ROOT / "jobs.sqlite").as_uri()+"?mode=ro",uri=True)
        try:
            local={k:bool(v) for k,v in db.execute("SELECT name, star FROM sources WHERE active=1")}
        finally:
            db.close()
    except sqlite3.Error:
        local=None
    refs,info={},{}
    errors=0
    newest=0
    try:
        for stamp,batch in report.snapshots():
            report.remember6(data,stamp,batch)
            if stamp>newest:
                newest=stamp
                refs={r[0].lower():r[1] for r in batch if r[2]}
                info={r[0].lower():r[3] for r in batch if r[2]}
    except (OSError,ValueError):
        errors+=1
    if not newest or time.time()-newest>4500:
        errors+=1
    try:
        history=legacy.history(strict=True)
    except Exception:
        history=[]
        errors+=1
    if "earlierMarkers" not in data and history:
        previous=[row for row in history if row[1]*1000<data["start"]]
        sample=releases6(previous,dict(data,start=0))
        labels,markers=report.earlier_texts(rows,previous,sample)
        if "earlier" not in data or len(labels)>=len(data["earlier"]):
            data["earlier"],data["earlierMarkers"]=labels,markers
    alerts=releases6(history,data)
    data["history"].update(alerts)
    report.texts(data,rows,info,history,alerts)
    unread=0
    blocked=False
    for name in selected:
        try:
            if blocked:
                unread+=1
                continue
            entries=public_releases(name)
            require(len(entries)<100 or min(x["at"] for x in entries)<data["start"],"Couverture GitHub incomplète")
            for item in entries:
                if data["start"]<=item["at"]<data["end"] and item["id"] not in data["initial"][name]:
                    data["known"][item["id"]] = dict(repo=name,tag=item["tag"],at=item["at"])
        except (OSError,ValueError,TypeError,KeyError) as error:
            unread+=1
            blocked=getattr(error,"code",0) in (403,429)
    data["audit"]=reconcile(data["known"],data["history"],proof)
    stamp=data["auditAt"]=int(time.time()*1000)
    probe=dict(scope=len((refs.keys()^active.keys())|(selected.keys()^active.keys())),
               favorites=sum(refs[k]!=active[k] for k in refs.keys()&active.keys()),
               versions=sum(info[r["repo"]].get("tag")!=r["latest"] for r in rows if r["repo"] in info),
               pc=sum(local.get(k)!=active.get(k) for k in local.keys()|active.keys()) if local is not None else -1,
               unread=unread, read_errors=errors)
    data.setdefault("observations",{})[str(stamp)]=probe
    save(data)
    report.write_report(data,proof)
    print("Indicateurs de synchronisation",probe)
    print("Fenêtre",date(data["start"]),date(data["end"]),"observation intermédiaire",stamp<data["end"])
    print("Comptages à rapprocher",data["audit"])
    print("Comparaison des textes",report.wording(data["latestTexts"]))
    if unread or errors or local is None:
        raise ValueError("Mesures partielles enregistrées")


def main():
    mode, *args = sys.argv[1:]
    if mode == "prepare":
        require(len(args) in (2,3) and (len(args)==2 or args[2]=="--exclude-test"))
        return prepare(int(args[0]),int(args[1]),len(args)==3)
    data = load()
    require(data)
    ident = json.loads(windows.protect((windows.ROOT/"identity.bin").read_bytes(),True))
    api = windows.Transport(ident["origin"],ident["credential"])
    if mode=="begin":
        return begin(api,data)
    if mode=="restore":
        require(args==["--confirm"])
        require(api.send(op="restore",plan=data["plan"])["closed"])
        data["active"]=False
        save(data)
        print("Profil précédent réactivé. Relancer le seul client V7.")
        return
    require(mode in ("status","audit"))
    proof = api.send(op="evidence", summaries=mode=="audit")
    if mode=="audit":
        audit(data,proof)
    else:
        evidence(data,proof)


if __name__=="__main__":
    try:
        main()
    except Exception as error:
        sys.exit("Comparaison suspendue sans divulgation des données. Catégorie " + type(error).__name__)
