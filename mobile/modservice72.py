"""Orchestration locale 7.2. Aucune destination ni règle fournie par le réseau."""
from copy import deepcopy
from datetime import datetime
import os
from pathlib import Path
import re
import tempfile
import threading
import time
from urllib.error import HTTPError

import windows
import modengine72 as engine
import modguide72 as guide
import local72
import cleanup72
from unified71 import read_private, save_private

az = windows.archive
guard = threading.Lock()
COPY = {*guide.DEST, "custom", "multi"}
EVENTS = {"verified":"Installation vérifiée", "changed":"Méthode à revoir", "game":"Jeu ouvert",
          "error":"Opération bloquée", "ready":"Prêt à installer", "manual":"Intervention nécessaire",
          "restored":"Version restaurée", "conflict":"Conflit", "installing":"Installation en cours",
          "reinstall":"Réinstallation nécessaire"}
REASONS = {"conflict", "game", "space", "integrity", "backup", "root", "network", "missing",
           "unavailable", "unapproved", "changed", "script", "manual", "unsupported", "modified",
           "dependency", "instructions", "structure", "config", "destination", "interrupted"}


def require(condition, code="unapproved"):
    if not condition:
        raise engine.Blocked(code, "Opération suspendue. Vérifie la méthode et les fichiers sur le PC.")


def options(snapshot, row):
    global_options=snapshot.get("prefs",{}).get("install72") or {}
    opts={"method":"auto","deferGame":True,**global_options,**(row.get("install72") or {})}
    opts["smartInstall"]=bool(global_options.get("smartInstall") is True
        and row.get("repoType")=="mod" and row.get("active") and not row.get("downloadOnly")
        and not row.get("repoTypeConflict") and not cleanup72.browser_extension(row)
        and opts["method"] not in ("manual","download","script"))
    if opts["smartInstall"]:
        limit=windows.mode_limit73(global_options.get("modeLimit73","auto"))
        opts.update(preserveConfig=True,backup=True,deferGame=True,modeLimit73=limit)
        if limit!="auto":opts["autoInstall"]=False
    return opts


def installation_releases(row):
    # Les notes affichées peuvent être traduites pendant la lecture du guide.
    # Ni leur texte ni l'état de lecture ne servent à autoriser une copie.
    # Tout champ inconnu, y compris un futur critère d'autorisation, reste comparé.
    display={"read","notes","aiState","aiKind","aiRevision","aiStatus","aiAfter","aiPosition"}
    return [{k:v for k,v in p.items() if k not in display} for p in row["releases"]]


def forward_version(previous,tag):
    """Ne pas automatiser un retour en arrière, y compris vers une bêta."""
    if not previous or previous==tag:return True
    def key(version):
        match=re.fullmatch(r"v?(\d+(?:\.\d+){0,3})(?:-(alpha|beta|rc)\.?(\d*))?(?:\+[\w.-]+)?",version,re.I)
        if not match:return None
        parts=tuple(int(x) for x in match[1].split("."))
        order={"alpha":0,"beta":1,"rc":2,"stable":3}
        return (*parts,*(0,)*(4-len(parts)),order[(match[2] or "stable").lower()],int(match[3] or 0))
    a,b=key(previous),key(tag)
    return bool(a and b and a<b)


CERTAINTY73=("verified","unknown","conflict","none")
REPORT73=dict(mode73=("auto","assisted","manual"),asset73=CERTAINTY73,
              destination73=CERTAINTY73,replacement73=CERTAINTY73,deps73=CERTAINTY73,
              compat73=("documented","unknown","conflict"),play73=("unknown","loaded","tested","conflict"),
              preparation73=("saved","checked","partial","changed"))


def assess73(info, *, selected, unique, verified, play, limit):
    """Un mode résume les contrôles. Il ne donne aucun droit de copie."""
    plan=info.get("plan") or {}
    asset="conflict" if not unique else "verified" if selected else "unknown"
    destination="conflict" if plan.get("locations") else (
        "verified" if plan.get("files") and info.get("destination") else "unknown")
    replacement="unknown"
    if plan.get("conflicts") or info.get("reason")=="modified":replacement="conflict"
    elif plan.get("files") and not plan.get("adoption") and not plan.get("locations"):
        if any(f["action"]=="remove" for f in plan["files"]):replacement="unknown"
        elif any(f["action"]=="replace" for f in plan["files"]):replacement="verified" if verified else "unknown"
        else:replacement="none" if not any(f["action"]=="same" for f in plan["files"]) else "verified"
    info.update(asset73=asset,destination73=destination,replacement73=replacement,play73=play)
    info.setdefault("compat73","unknown")
    info.setdefault("deps73","unknown")
    blocked=(asset!="verified" or info.get("ignored") or limit=="manual" or
             "conflict" in (play,info["compat73"],info["deps73"]))
    eligible=bool(not blocked and limit=="auto" and info.get("smartEligible") and
                  destination=="verified" and replacement in ("verified","none"))
    info.update(smartEligible=eligible,mode73="manual" if blocked else "auto" if eligible else "assisted")
    if not eligible and info.get("state")=="ready":
        info.update(state="manual",reason="manual")


def ceiling73(snapshot,opts,jobs):
    restrictions=snapshot.get("restrictions73") or {}
    return windows.mode_limit73(opts.get("modeLimit73","auto"),
        *(restrictions.get(j["id"],"auto") for j in jobs),
        *((j["command"].get("install72") or {}).get("modeLimit73","auto") for j in jobs))


def public(record):
    # Liste positive, sans guide, chemin, contenu de fichier ou chaîne d'erreur.
    data = {k:record[k] for k in ("state","tag","method","approvedMethod","confidence",
                                  "reason","backups","bytes","progress","smartEligible","backupBytes") if k in record}
    data.update({k:record[k] for k,values in REPORT73.items() if record.get(k) in values})
    data["conflicts"] = len((record.get("plan") or {}).get("conflicts",[]))
    for action,key in (("copy","added"),("replace","replaced"),("keep","preserved"),("same","unchanged")):
        if record.get("plan"):
            data[key]=sum(f["action"]==action for f in record["plan"]["files"])
    return data


def nearby(root):
    if not root:return []
    root = Path(root)
    prefix = re.sub(r"(?i)[._ -]v?\d+(?:\.\d+)+(?:[-+].*)?$","",root.name).casefold()
    names = []
    try:
        for folder in root.parent.iterdir():
            if folder == root or not folder.name.casefold().startswith(prefix):continue
            if re.fullmatch(r"[._ -]v?\d+(?:\.\d+)+(?:[-+].*)?",folder.name.casefold()[len(prefix):]):
                if not az.linked(folder) and any((folder/f).is_dir() and not az.linked(folder/f) for f in ("bin","mods")):
                    names.append(str(folder))
    except OSError:pass
    return sorted(names)[:20]


def setup_demo(service):
    service.temp = tempfile.TemporaryDirectory(prefix="rt-demo72-")
    service.home = Path(service.temp.name)/"local"
    service.home.mkdir()
    for version in ("1.0","1.1"):
        for sub in guide.DEST.values():
            (service.home.parent/("Atelier-"+version)/sub).mkdir(parents=True)
    service.data = {"root":str(service.home.parent/"Atelier-1.0")}


def demo_files(service, row):
    key = guide.digest(row["id"])
    if row.get("repoType")=="extension":
        import json
        version=(row.get("downloaded") or row["tag"]).removeprefix("v")
        folder=service.home.parent/("Source-"+guide.digest([key,version])[:16])
        folder.mkdir(exist_ok=True)
        manifest=dict(name="Atelier",version=version,manifest_version=3,permissions=["storage"])
        (folder/"manifest.json").write_text(json.dumps(manifest),encoding="utf-8")
        return folder,az.fingerprint(folder),None
    folder = service.home/"demo"/key
    index = service.samples.setdefault(key,len(service.samples)) % 5
    title = "Module-"+key[:6]
    sample = [
        ([title+".asi"],"Copier le module dans bin/plugins."),
        (["mods/"+title+"/theme.json","bin/scripts/"+title+".dll"],"Copier dans mods et bin/scripts."),
        (["setup.cmd",title+".ini"],"Installation avec setup.cmd. Vérifier les prérequis."),
        (["mods/"+title+"/options.ini", "mods/"+title+"/main.dll"],"Placer le dossier dans mods."),
        (["lib.dll"],"Bibliothèque autonome.")
    ][index]
    for name in sample[0]:
        path = folder/name
        path.parent.mkdir(parents=True,exist_ok=True)
        if not path.exists():path.write_text("REM Démonstration sans exécution" if name.endswith(".cmd") else title)
    return folder, az.fingerprint(folder), {"complete":True,"docs":{"README.md":sample[1]}}


class Service(local72.LocalActions):
    def __init__(self,client):
        self.client = client
        self.lock = threading.RLock()
        self.demo = client.preview
        self.views, self.samples = {}, {}
        if self.demo:setup_demo(self)
        else:
            self.home = az.safe_path(client.agent.root/"installs72")
            self.home.mkdir(exist_ok=True)
            self.data = read_private(self.home/"policy.dpapi",{})
        self.local = self.data.setdefault("repos",{})
        self.queue = self.data.setdefault("reports",[])
        self.receipts = self.data.setdefault("receipts",[])
        self.seen = self.data.setdefault("seen",list(getattr(client,"baseline72",())))
        self.keep = self.data.setdefault("keep",3)
        if not self.demo:client.agent.never_cleanup72=frozenset(self.data.get("neverCleanup72",()))
        if not self.demo and not (self.home/"policy.dpapi").exists():self.save()

    def save(self):
        if self.demo:return
        save_private(self.home/"policy.dpapi",self.data)

    def set_root(self,path):
        root = az.safe_path(Path(path))
        require(root.is_dir() and root.parent!=root and root!=Path.home(),"root")
        if self.demo:require(root.parent==self.home.parent and root.name in ("Atelier-1.0","Atelier-1.1"),"root")
        else:
            forbidden = [self.client.agent.root,windows.HERE,Path.home()/"AppData"]
            forbidden += [Path(os.environ[key]) for key in ("SystemRoot","ProgramFiles","ProgramFiles(x86)","ProgramData") if key in os.environ]
            forbidden += [Path(p) for p in self.client.settings.get("locations71",{}).values() if isinstance(p,str)]
            require(all(not (root.is_relative_to(f) or f.is_relative_to(root)) for f in forbidden),"root")
        if self.data.get("root")==str(root):return
        for loc in self.local.values():
            for dest in loc.get("protectedPaths",[]):
                require(not (root.is_relative_to(dest) or Path(dest).is_relative_to(root)),"root")
        previous=self.data.get("root")
        if previous and previous not in self.data.setdefault("previousRoots",[]):self.data["previousRoots"].append(previous)
        self.scan_result=None
        self.views.clear()
        self.data["root"]=str(root)
        self.data.pop("rootVersion73",None)
        self.data.pop("game",None)
        for loc in self.local.values():
            if loc.get("external"):continue
            for field in ("approval","deferred","last","result","inventory","identity","temporary72","assisted73"):loc.pop(field,None)
        self.save()

    def manager(self,loc,rules=None,*,recover=True):
        require(self.data.get("root"),"root")
        allowed = set(guide.DEST.values())
        # Autorisations établies par l'éditeur Windows uniquement. Les anciennes
        # destinations restent lisibles pour vérifier et restaurer les fichiers.
        for rule in (rules or [])+loc.get("rules",[]):
            if rule.get("destination"):allowed.add(rule["destination"])
        allowed.update(loc.get("allowed",[]))
        root=az.safe_path(Path(self.data["root"]))
        game=self.data.get("game")
        check=(lambda:False) if self.demo else (lambda:engine.game_running(root,Path(game) if game else None))
        manager=engine.Manager(root,self.home/"backups",allowed=allowed,keep=self.keep,game_open=check)
        if recover and manager.recover():self.views.clear()
        return manager

    def trusted(self,row):
        require(row.get("active") and row.get("approved") is not False and not row.get("downloadOnly"))
        if not self.demo:
            agent=self.client.agent
            name=row["repo"].lower()
            require(name in agent.approved or name in getattr(agent,"trusted_smart",set()))

    def study(self,row,release,doc,loc):
        # Ne pas faire une seconde requête pour un transfert déjà programmé.
        publication=release["id"]
        agent=self.client.agent
        with agent.lock:
            if any(j["command"].get("release")==publication and j.get("state") not in windows.END
                   for j in agent.jobs.values()):return None
        if not doc.get("published") or row.get("assetPolicy") or release.get("ambiguousAssets"):return None
        bundle=local72.bundle_study(self.data.get("root"),row,release,doc)
        if bundle:row=bundle
        variant=local72.variant_candidates(release,doc)
        key=guide.digest(["catalogue-2",row["repo"].lower(),publication,release["tag"],doc["published"],row.get("smartAsset")])
        cache=az.safe_path(self.home/("study-"+key+".dpapi"))
        record=read_private(cache)
        if record is None:
            if variant:
                choice=local72.windows_variant(self.client.api,self.home,row,release,doc)
                if not choice:
                    loc.pop("windows73",None)
                    return None
                record,marker=choice
                record=dict(record,windows73=marker)
            else:record=local72.study_release(self.client.api,self.home,row,release,doc)
            if not record:return None
            save_private(cache,record)
        if bundle:
            loc["runtimeRef73"]=dict(key=key,repo=row["repo"].lower(),release=publication)
            return None
        if variant:
            loc["windows73"]=record["windows73"]
            row=dict(row,smartAsset=dict(tag=release["tag"],file=record["file"],
                                         asset=record["windows73"]["primary"]))
        if record["kind"]=="extension":
            loc["browserExtension72"]=True
            if record.get("suggestedExternal"):loc["suggestedExternal"]=record["suggestedExternal"]
        elif record["kind"]=="mod" and not loc.get("browserExtension72"):
            method=guide.analyze(doc,list(record["files"]),repo_type="mod",smart=True,
                                 selection=local72.selection(row,release))
            stored=loc.setdefault("studies73",{})
            stored[publication]=dict(key=key,tag=release["tag"],repo=row["repo"].lower(),
                method=method["method"],destination=" · ".join(sorted({
                    x["destination"] for x in method["proposedRules"] if x.get("destination")})),
                reason=method["reason"],**local72.reference_rules(method))
            while len(stored)>3:del stored[next(iter(stored))]
        return record["kind"]

    def study_refs(self,row,loc):
        for release in row["releases"]:
            item=loc.get("studies73",{}).get(release["id"])
            if (not item or release["tag"]!=item["tag"] or item["repo"]!=row["repo"].lower()
                    or not engine.SHA.fullmatch(item["key"])
                    or any(release.get(k) for k in ("withdrawn","labOnly","missing"))):continue
            path=az.safe_path(self.home/("study-"+item["key"]+".dpapi"))
            study=read_private(path)
            if study and study.get("kind")=="mod" and study.get("tag")==item["tag"]:
                yield dict(repo=item["repo"],tag=item["tag"],file=study["file"],
                           proof=study["files"],catalogue73=True,**local72.study_rules(item,loc))

    def runtime(self):
        refs=list(local72.runtime_references(self.client.agent))
        for loc in self.local.values():
            ref=loc.get("runtimeRef73")
            if not ref or not engine.SHA.fullmatch(ref["key"]):continue
            study=read_private(az.safe_path(self.home/("study-"+ref["key"]+".dpapi")))
            if not study:continue
            slug=ref["repo"].split("/")[-1]
            if any(Path(k).name.casefold()==slug+"-bundle.json" for k in study["files"]):
                refs.append(study["files"])
        return local72.runtime_evidence(self.data["root"],refs)

    def discover(self,snapshot):
        """Les analyses initiales ne créent ni commandes, ni approbations."""
        if self.demo or (snapshot.get("prefs",{}).get("install72") or {}).get("smartInstall") is not True:return
        if (snapshot["prefs"]["install72"]).get("modeLimit73")=="manual":return
        if not self.data.get("root") or "rootVersion73" not in self.data:
            found=local72.detect_roots()
            if not self.data.get("root") and len(found)==1:self.set_root(found[0]["path"])
            if self.data.get("root"):
                self.data["rootVersion73"]=next((r["version"] for r in found if r["path"]==self.data["root"]),None)
                self.save()
        budget=2
        for row in snapshot["repos"]:
            if not row.get("active") or row.get("downloadOnly") or row.get("repoTypeConflict"):continue
            release=next((p for p in row.get("releases",[]) if not any(p.get(k) for k in ("withdrawn","labOnly","missing"))),None)
            if not release:continue
            name,tag=row["repo"].lower(),release["tag"]
            if not guide.TAGS.fullmatch(tag) or ".." in tag:continue
            loc=self.local.setdefault(row["id"],{})
            key=guide.digest(["catalogue-2",name,tag,release.get("id"),release.get("detail"),row.get("downloaded"),
                              row.get("smartAsset"),row.get("assetPolicy")])
            if loc.get("catalogue73")==key or loc.get("retry73",0)>time.time():continue
            try:self.trusted(row)
            except ValueError:continue
            if not budget:
                self.next_discovery=time.monotonic()+25
                self.client.recheck.set()
                return
            budget-=1
            try:
                doc=guide.supplement(guide.fetch(name,tag),name)
                require(doc.get("complete") and doc.get("wikiComplete") and not doc.get("withdrawn")
                        and release["id"]=="gh-"+str(doc.get("releaseId")),"unavailable")
                save_private(self.home/(guide.digest([name,tag])+".dpapi"),doc)
                src,_,_=self.source(row,tag)
                names=guide.entries(src) if src else doc.get("files",[])
                kind=local72.classify(doc,names,src)
                pending=any(c.get("target")==release["id"] for c in snapshot.get("commands",[]))
                bundle=local72.bundle_study(self.data.get("root"),row,release,doc)
                variant=local72.variant_candidates(release,doc) and not row.get("assetPolicy")
                if ((not src or variant or bundle) and not pending and not row.get("repoTypeConflict")
                        and (bundle or row.get("repoType") not in ("windows","tools","other"))
                        and row.get("ignore")!=tag and (not release.get("prerelease") or options(snapshot,row).get("allowBeta"))):
                    detected=self.study(row,release,doc,loc)
                    if detected=="extension" or kind=="unknown" and detected:kind=detected
                if kind=="extension":
                    loc["browserExtension72"]=True
                    if src and src.is_dir():
                        loc["suggestedExternal"]=local72.extension_destination(src)
                    self.save()
                if bundle and row.get("repoType") in ("windows","tools","other"):
                    kind="unknown"  # Une référence technique ne requalifie pas un outil en mod.
                if kind!="unknown" and (kind=="extension" or not row.get("repoTypeManual")):
                    proof=loc.get("windows73") or {}
                    extra={"windows73":proof if proof.get("release")==release["id"] else None} if (
                        variant and kind=="mod" and not pending) else {}
                    self.client.api.send(op="classify73",target=row["id"],repoType=kind,tag=tag,**extra)
                loc["catalogue73"]=key
                loc.pop("retry73",None)
            except (OSError,ValueError,KeyError,TypeError,StopIteration):
                loc["retry73"]=int(time.time())+1800
            self.save()
        if self.data.get("root") and any(loc.get("studies73") for loc in self.local.values()):
            self.index_existing(snapshot)

    def index_existing(self,snapshot):
        """Inscrire en lot les rapprochements certains sans notification historique."""
        rows={r["id"]:r for r in snapshot["repos"] if r.get("active")}
        if not rows or self.demo or any(self.local.get(i,{}).get("retry73") for i in rows):return
        manager=self.manager({})
        token=guide.digest([manager.identity,[(rid,r.get("repoType"),r.get("approved"),
             self.local.get(rid,{}).get("catalogue73")) for rid,r in rows.items()]])
        if token==self.data.get("indexed73") or manager.game_open():return
        report=self.scan_mods(rows,False,quiet=True)
        certain=set(local72.inventory72.certain(report))
        selected={}
        for rid,row in rows.items():
            name=row["repo"].lower()
            if (name not in certain or not options(snapshot,row)["smartInstall"]
                    or cleanup72.excluded(self,row) or row.get("approved") is not True):continue
            tag=report["matches"][name]["tag"]
            if row.get("local") not in (None,tag) or row.get("ignore")==tag:continue
            if sum(p["tag"]==tag for p in row["releases"])!=1:continue
            selected[name]=row
        if selected:
            current=self.client.load()
            for name,old in selected.items():
                new=next((x for x in current["repos"] if x["id"]==old["id"]),None)
                require(new and new["repo"]==old["repo"] and options(current,new)["smartInstall"]
                        and new.get("local")==old.get("local") and new.get("verifiedAt")==old.get("verifiedAt")
                        and installation_releases(new)==installation_releases(old),"changed")
                self.trusted(new)
            results=local72.inventory72.adopt(manager,report,list(selected),autonomous=True)
            for name,result in results.items():
                rid=selected[name]["id"]
                loc=self.local.setdefault(rid,{})
                loc.update(inventory=result,adopted73=True)
            self.scan_result=None
        self.data["indexed73"]=token
        self.save()

    def sync_adoption(self,snapshot,row,loc):
        if not options(snapshot,row)["smartInstall"] or cleanup72.excluded(self,row):return
        self.trusted(row)
        status=self.manager(loc).verify(row["repo"].lower())
        if status["verified"] and status["version"]!=row.get("verifiedTag"):
            self.client.api.send(op="desktop-files",target=row["id"],before=row.get("local"),
                                 previous=row.get("verifiedAt"),tag=status["version"])
        loc.pop("adopted73",None)
        self.save()

    def adopt_known(self,snapshot,row):
        """Lier les anciennes versions identiques. Ne jamais déduire une installation du téléchargement."""
        if self.demo or not self.data.get("root") or not options(snapshot,row)["smartInstall"]:return
        name=row["repo"].lower()
        loc=self.local.setdefault(row["id"],{})
        manager=self.manager(loc)
        if manager.game_open() or manager.status(name).get("version"):return
        agent=self.client.agent
        with agent.lock:
            if not any(local72.verified_payload(j) and j["command"]["repo"]==name
                       for j in agent.jobs.values()):return
        # Une version existante antérieure peut ne plus avoir de dossier
        # de téléchargement. Comparer les octets du paquet publié, jamais le nom seul.
        previous=row.get("local")
        past=[p for p in row["releases"] if guide.TAGS.fullmatch(p["tag"]) and ".." not in p["tag"]
              and p["tag"]!=row.get("downloaded") and (not previous or p["tag"]==previous)
              and forward_version(p["tag"],row.get("downloaded") or "")
              and not any(p.get(k) for k in ("withdrawn","labOnly","missing","prerelease","beta"))]
        for candidate in sorted(past,key=lambda x:x.get("at") or 0,reverse=True)[:2]:
            if (candidate["id"].startswith("gh-") and candidate["id"] not in loc.get("studies73",{})
                    and sum(p["tag"]==candidate["tag"] for p in past)==1
                    and not local72.chosen_jobs(agent,row,candidate)):
                doc=guide.supplement(guide.fetch(name,candidate["tag"]),name)
                if (doc.get("complete") and not doc.get("withdrawn") and doc.get("wikiComplete")
                        and candidate["id"]=="gh-"+str(doc.get("releaseId"))):
                    self.study(row,candidate,doc,loc)
                    self.save()
        require(not cleanup72.excluded(self,row),"manual")
        rows={r["id"]:r for r in snapshot["repos"] if r.get("active")}
        report=self.scan_mods(rows,False,quiet=True)
        if name not in local72.inventory72.certain(report):return
        fresh=self.client.load()
        latest=next((r for r in fresh["repos"] if r["id"]==row["id"]),None)
        require(latest and latest["repo"].lower()==name and options(fresh,latest)["smartInstall"]
                and installation_releases(latest)==installation_releases(row),"changed")
        self.trusted(latest)
        loc["inventory"]=local72.inventory72.adopt(manager,report,[name],autonomous=True)[name]
        self.scan_result=None
        self.save()

    def source(self,row,tag,*,selected=None):
        if self.demo:return demo_files(self,row)
        release=next((p for p in row["releases"] if p["tag"]==tag and not any(p.get(k) for k in ("withdrawn","missing","labOnly"))),None)
        require(release,"unavailable")
        agent = self.client.agent
        jobs=local72.chosen_jobs(agent,row,release)
        if not jobs:return None,None,None
        src,proof=local72.bundle(self,row,jobs)
        if selected is not None:selected.extend(jobs)
        return src,proof,None

    def describe(self,row,opts,*,refresh=False,rules=None,checks=None):
        require(row.get("repoType")=="mod")
        rid=row["id"]
        loc=self.local.setdefault(rid,{})
        tag=row.get("downloaded") or (row.get("summary") or {}).get("tag") or row.get("tag")
        require(tag and guide.TAGS.fullmatch(tag),"unavailable")
        # Lier le comparatif et le futur reçu aux transferts réellement lus.
        # Un nouveau téléchargement peut se terminer pendant la lecture du guide.
        jobs=[]
        src,proof,doc=self.source(row,tag,selected=jobs)
        name=row["repo"].lower()
        def load(version):
            require(guide.TAGS.fullmatch(version),"unavailable")
            cache=self.home/(guide.digest([name,version])+".dpapi")
            saved=None if refresh and version==tag else read_private(cache)
            if saved is None or not saved.get("complete") or (opts.get("smartInstall") and saved.get("wikiComplete") is False):
                saved=guide.fetch(name,version)
                if saved.get("complete"):save_private(cache,saved)
            if opts.get("smartInstall") and saved.get("releaseId") and "wikiComplete" not in saved:
                saved=guide.supplement(saved,name)
                if saved.get("complete"):save_private(cache,saved)
            return saved
        if doc is None:doc=load(tag)
        release=next((p for p in row["releases"] if p["tag"]==tag),{})
        selection=local72.selection(row,release) if release else None
        if src and not self.demo and doc.get("complete") and "published" in doc:
            published=doc["published"]
            matches=[j["command"] for j in jobs]
            require(matches and not doc.get("withdrawn") and all(c["release"]=="gh-"+str(doc.get("releaseId"))
                    and published.get(c["file"])==[c["asset"],c["total"]]
                    for c in matches),"unavailable")
        names=list(proof) if isinstance(proof,dict) else guide.entries(src) if src else []
        owned={}
        installed=row.get("local")
        if self.data.get("root"):
            local_item=self.manager(loc)._load()["installed"].get(name,{})
            owned=local_item.get("owned",{})
            installed=local_item.get("version") or installed
        intermediate=[] if self.demo else guide.intermediate_guides(row,tag,installed,load)
        smart=opts.get("smartInstall") is True
        runtime={}
        play="unknown"
        if smart and self.data.get("root") and not self.demo:
            runtime=dict(self.runtime())
            if owned and local_item.get("version")==tag and self.manager(loc).verify(name)["verified"]:
                play=local72.observation73(Path(self.data["root"]),self.home/"observations73",name,tag,owned,runtime)
        if smart and src and any(Path(n).name.casefold()=="manifest.json" for n in names):
            if local72.classify(doc,names,src)=="extension":
                loc["browserExtension72"]=True
                self.save()
                raise engine.Blocked("manual","Une extension ne peut pas être installée dans le jeu.")
            raise engine.Blocked("manual","Manifeste à identifier sur le PC.")
        payload={}
        if smart and intermediate and owned and src and proof:
            records,_,actual=engine._scan(src,proof=proof)
            require(isinstance(proof,dict) or actual==proof,"integrity")
            payload={k:v[0] for k,v in records.items()}
        def analyze():
            return guide.analyze(doc,names,repo_type="mod",intermediate=intermediate,owned=owned,
                                 selection=selection,smart=smart,runtime=dict(runtime,payloadProof=payload,
                                 testedTag=tag if play=="tested" else None))
        info=analyze()
        needs=info.get("requirements73") or {}
        if smart and needs and checks is not None and not self.demo and src:
            current=dict(runtime)
            token=None
            root=self.data["root"]
            vault=self.home/"profiles73"
            if (needs.get("backup") and current.get("hostClosed") and jobs
                    and all(local72.verified_payload(j) for j in jobs)):
                try:
                    token=local72.backup_profiles(root,vault)
                except local72._INCOMPLETE:
                    raise engine.Blocked("backup","La sauvegarde n’a pas pu être vérifiée.") from None
                runtime["backup"]=True
                info=analyze()
                info["profileBackup73"]=token
            def revalidate():
                try:
                    if token and local72.backup_profiles(root,vault,expected=token)!=token:return False
                except local72._INCOMPLETE:
                    raise engine.Blocked("backup","La sauvegarde n’est plus confirmée.") from None
                return self.data["root"]==root and current==self.runtime() and current.get("hostClosed") is True
            checks.append(revalidate)
        info["sourceJobs"]=[j["id"] for j in jobs]
        suggested=info["method"]
        manual=opts["method"]
        custom=rules if rules is not None else loc.get("rules")
        method=suggested if manual=="auto" else manual
        if custom and manual in ("auto","custom","multi"):
            method="multi" if len({r.get("destination") for r in custom if r.get("destination")})>1 else "custom"
        if suggested=="script" or info["scripts"]:method="script"
        if custom and (rules is not None or method in ("multi","custom")):mappings=custom
        elif manual=="auto" and info.get("proposedRules"):mappings=info["proposedRules"]
        else:mappings=guide.rules_for(names,method,lua_confirmed=info.get("luaConfirmed",False))
        if rules is not None:
            method="multi" if len({r.get("destination") for r in rules if r.get("destination")})>1 else "custom"
        scripts=[]
        for rel in info["scripts"][:20]:
            path=az.safe_path(src/rel)
            az.stamp(path)
            body=b""
            if path.suffix.casefold() in (".bat",".cmd",".ps1"):
                with path.open("rb") as stream:body=stream.read(131073)
            old=loc.get("scripts",{}).get(rel)
            sha=windows.Agent.file_hash(path)
            scripts.append(dict(path=rel,changed=bool(old and old!=sha),sha=sha,
                                documented=rel in info["documentedScripts"],
                                content=body[:131072].decode("utf-8-sig","replace")+("\n[…]" if len(body)>131072 else "")))
        info.update(tag=tag,rules=mappings,method=method,scripts=scripts,recommendation=suggested,
                    approved=False,approvedMethod=None,ignored=loc.get("ignored")==info["guideHash"],
                    state="manual",history=loc.get("history",[]),plan={})
        if method!=suggested:
            info["confidence"]="medium"
            info["explanation"]+=" Méthode sélectionnée sur ce profil."
        info["destination"]=" · ".join(sorted({r["destination"] for r in mappings if r.get("destination")})) or guide.DEST.get(method,"")
        if not self.data.get("root"):info["reason"]="root"
        elif not src:info["reason"]="missing"
        else:
            manager=self.manager(loc,mappings if rules is not None else None)
            status=manager.status(name)
            # « files » dans l'inventaire est un compteur. Le plan est lié à
            # la liste exhaustive des sources du guide, y compris les exclusions.
            info["installedCount"]=status.pop("files",0)
            info.update(status)
            if method in COPY and not scripts and suggested!="script" and any(r.get("destination") for r in mappings):
                plan=manager.plan(name,tag,src,mappings,proof=proof,guide=info["guideHash"],
                                  dependencies=info["dependencies"],keep_other=bool(info["update"].get("asiOnly")),
                                  ignored_installers=info.get("ignoredInstallers",()))
                info["plan"]=plan
                if plan["locations"]:
                    info["explanation"]+=" Emplacement à confirmer sur ce PC. Autres correspondances possibles • "+" · ".join(plan["locations"][:3])
                    info.update(safe=False,confidence="low")
                    info["update"]["blockAuto"]=True
                elif (custom and plan["replacement"] and method in ("multi","custom") and
                      info["safe"] and not info["update"]["blockAuto"] and mappings==info.get("proposedRules")):
                    # Les chemins adoptés et validés sur le PC correspondent aussi
                    # aux instructions, sans aucune cible inconnue à ajouter.
                    info["confidence"]="high"
                # La signature autorise une méthode réutilisable. Le comparatif local,
                # lui, doit couvrir la version et les octets lus des deux côtés.
                info["comparison"]=engine._hash([plan["signature"],plan["version"],plan["proof"],
                                                plan["files"],plan["locations"]])
                approval=loc.get("approval",{})
                match=approval.get("signature")==plan["signature"] and approval.get("method")==method
                if match:info.update(approvedMethod=method,approved=True)
                if plan["conflicts"]:info.update(state="conflict",reason="conflict")
                elif plan["scripts"]:info.update(state="manual",reason="script",approvedMethod=None,approved=False)
                elif (approval or plan["changes"]) and not match:info.update(state="changed",reason="changed")
                elif (info.get("verified") and info["version"]==tag and info.get("signature")==plan["signature"]
                      and all(f["action"] in ("same","keep") for f in plan["files"])):
                    info.update(state="verified",reason="verified")
                elif info["ignored"]:info.update(state="manual",reason="manual")
                else:info.update(state="ready")
            elif info["version"] and not info["verified"]:info.update(state="conflict",reason="modified")
        if scripts:
            info.update(state="manual",reason="script",method="script")
            if any(s["changed"] for s in scripts):info.update(state="changed",reason="changed")
        decision=info["update"]
        if decision["blockCopy"]:
            info.update(approvedMethod=None,approved=False)
            if decision["kind"]=="clean":
                info.update(state="reinstall",reason="reinstall")
                info["reinstall"]=guide.reinstall_plan(info,info.get("plan") or {},owned)
                if info.get("plan"):info["reinstall"].update(manager.reinstall_plan(info["plan"],info))
            elif not scripts and info["state"]!="conflict":
                info.update(state="manual",reason="instructions")
        if smart:
            eligible=bool(info.get("plan") and not self.demo and jobs and all(local72.verified_payload(j) for j in jobs)
                          and forward_version(installed,tag) and len([p for p in row["releases"] if p.get("tag")==tag])==1
                          and not release.get("ambiguousAssets") and not release.get("missing")
                          and not cleanup72.excluded(self,row) and manager.autonomous(info["plan"],info))
            info["smartEligible"]=eligible
            limit=ceiling73({},opts,jobs)
            assess73(info,selected=bool(src and proof and jobs and all(local72.verified_payload(j) for j in jobs)),
                     unique=not release.get("ambiguousAssets") and not release.get("missing")
                     and len([p for p in row["releases"] if p.get("tag")==tag])==1,
                     verified=info.get("verified"),play=play,limit=limit)
            eligible=info["smartEligible"]
            if play=="loaded":
                info.update(session73=runtime.get("_session73"),owned73=guide.digest(owned))
            info["binding73"]=guide.digest([tag,proof,info["guideHash"],mappings,info["sourceJobs"]])
            info["beforeSession73"]=runtime.get("_session73")
            previous=loc.get("assisted73") or {}
            if previous.get("binding")==info["binding73"]:
                info.update(preparation73=previous["state"],assistance=previous)
            if not eligible and not self.demo and doc.get("releaseId") and src and rules is None:
                info["advice"]=local72.advisory(self.client.api,info)
            if eligible and info["state"]=="changed":
                info.update(state="ready",reason="files")
            if not eligible and info.get("smartEligible") is False and info.get("plan") and not info.get("reason"):
                info["reason"]="manual"
        if rules is None:
            if scripts and not any(s["changed"] for s in scripts):loc["scripts"]={s["path"]:s["sha"] for s in scripts}
            if info["state"] in ("changed","manual","reinstall","conflict") or info["plan"].get("adoption"):
                loc.pop("approval",None)
                info.update(approvedMethod=None,approved=False)
            self.views[rid]=info
        return info

    def flush(self):
        while self.queue:
            item=self.queue[0]
            try:
                if self.demo:self.client.change(kind="install-state",**item)
                else:self.client.api.send(op="install-state",**item)
            except HTTPError as error:
                error.close()
                if error.code not in (400,403,404,409):
                    self.client.recheck.set()
                    break
                if item.get("request") and item["value"]["state"]=="installing":
                    self.queue.pop(0)
                    self.save()
                    raise engine.Blocked("unavailable","Demande révoquée ou expirée.")
                if error.code==409 and item.get("request"):
                    # La demande a pu expirer pendant la dernière copie. Conserver
                    # l’état vérifié de l’inventaire sans rejouer l’installation.
                    item.pop("request")
                    self.save()
                    continue
            except (OSError,ValueError):
                if not self.demo:self.client.recheck.set()
                break
            self.queue.pop(0)
            self.save()

    def report(self,row,view,request=None):
        rid=row["id"]
        loc=self.local.setdefault(rid,{})
        self.views[rid]=view
        if "verified" in view:
            loc["inventory"]={k:view[k] for k in ("verified","version","backups","bytes","backupBytes","configs","previous") if k in view}
        value=public(view)
        loc["result"]=value
        if loc.get("last")!=value or request:
            loc["last"]=value
            if value["state"] in EVENTS and not view.get("observationOnly73"):
                history=loc.setdefault("history",[])
                history.insert(0,datetime.now().strftime("%d/%m/%Y %H:%M")+" · "+EVENTS[value["state"]]+" · "+(value.get("tag") or "—"))
                del history[150:]
                view["history"]=history
            item=dict(target=rid,value=value)
            if request:item["request"]=request
            # Coalescer les étapes hors connexion. Aucun contenu local en transit.
            self.queue[:]=[p for p in self.queue if p["target"]!=rid or p.get("request")!=request]
            self.queue.append(item)
        self.save()
        self.flush()
        return view

    def summary(self,row):
        rid=row["id"]
        local=self.local.get(rid,{})
        record={**(row.get("installState") or {}),**local.get("result",{}),**self.views.get(rid,{})}
        current=self.views.get(rid) or local.get("result") or {}
        if current:
            for field in REPORT73:
                if field not in current:record.pop(field,None)
        saved=local.get("assisted73")
        if saved and saved["receipt"]["tag"]==record.get("tag") and record.get("preparation73"):
            record["assistance"]=saved
        # Les empreintes sont calculées par la revue périodique ou sur demande,
        # jamais à chaque rafraîchissement du tableau de bord.
        for key,value in local.get("inventory",{}).items():record.setdefault(key,value)
        latest=(row.get("summary") or {}).get("tag") or row.get("tag")
        if latest and record.get("verified") and record.get("version")!=latest and record.get("state")=="verified":
            record["state"]="update"
        record.setdefault("history",local.get("history",[]))
        record.setdefault("rules",local.get("rules",[]))
        if row.get("repoType")!="mod":
            record={**(row.get("installState") or {})}
            if local.get("external"):record.update(external=local["external"])
        for key in ("lastInstall73","suggestedExternal"):
            if local.get(key):record[key]=local[key]
        for study in local.get("studies73",{}).values():
            if study.get("tag")==latest and row.get("repoType")=="mod":
                for key in ("method","destination","reason"):record.setdefault(key,study[key])
        return record

    def prepare73(self,row,view,loc,*,optional=False):
        """Aucune copie dans le jeu. Limiter la sauvegarde aux cibles individuelles prouvées."""
        require(view.get("mode73")=="assisted" and not cleanup72.excluded(self,row),"manual")
        previous=loc.get("assisted73") or {}
        manager=self.manager(loc)
        if previous.get("binding")==view["binding73"]:
            manager.check_assisted(previous["receipt"])
            return
        jobs=[]
        src,proof,_=self.source(row,view["tag"],selected=jobs)
        require(src and proof and jobs and all(local72.verified_payload(j) for j in jobs)
                and [j["id"] for j in jobs]==view["sourceJobs"] and
                guide.digest([view["tag"],proof,view["guideHash"],view["rules"],view["sourceJobs"]])==view["binding73"],"changed")
        records,_,actual=engine._scan(src,proof=proof)
        require(isinstance(proof,dict) or actual==proof,"integrity")
        plan=view.get("plan") or {}
        paths={}
        expected={}
        supplement={}
        partial=False
        def include(rel,digest=None):
            if not any(Path(rel).is_relative_to(base) for base in engine.DEFAULTS):return
            key=engine._key(rel)
            require(key not in paths or paths[key]==rel,"conflict")
            paths[key]=rel
            if digest and not manager._personal(rel):
                require(rel not in expected,"conflict")
                expected[rel]=digest
        if not plan.get("locations"):
            for f in plan.get("files",[]):
                include(f["destination"],f["sha256"] if f.get("source") and f["action"]!="keep" else None)
            if not plan.get("files"):
                supplement=guide.supplemental73(src,records)
                partial=True
                for name,(digest,_) in records.items():
                    parsed=guide.classify(name)
                    if parsed and Path(name).suffix.lower() not in guide.SCRIPTS|guide.IGNORE:
                        include(guide.DEST[parsed[0]]+"/"+parsed[1],digest)
                    elif not parsed and Path(name).suffix.lower() in (".asi",".dll",".pak"):
                        # Un installateur opaque ne confère aucun droit. Protéger
                        # uniquement une copie identique ou un correctif documenté
                        # à emplacement unique, jamais un homonyme choisi au hasard.
                        candidates=[place+"/"+Path(name).name for place in ("bin/plugins","mods")]
                        present={rel:engine._current(manager._target(rel)) for rel in candidates}
                        found=[rel for rel,sha in present.items() if sha]
                        patch=supplement.get("file")==name
                        if len(found)==1 and (patch or present[found[0]]==digest):
                            include(found[0],digest)
                            if patch:supplement["location"]=found[0]
                if supplement.get("location") and len(expected)==1:partial=False
        if not paths and optional:return
        require(paths,"destination")
        # Si le guide requiert les profils, les cibles individuelles ne suffisent pas.
        key=view.get("profileBackup73")
        if (view.get("requirements73") or {}).get("backup"):
            try:key=local72.backup_profiles(self.data["root"],self.home/"profiles73",expected=key)
            except local72._INCOMPLETE:
                raise engine.Blocked("backup","La sauvegarde des profils n’a pas pu être confirmée.") from None
        receipt=manager.prepare_assisted(row["repo"].lower(),view["tag"],sorted(paths.values()))
        require(receipt.get("verified"),"backup")
        saved=dict(binding=view["binding73"],receipt=receipt,expected=expected,state="saved",
                   supplement=supplement,partial=partial,profile=key,
                   targets=sorted(paths.values()),session=view.get("beforeSession73"))
        saved["stamp"]=self.assisted_stamp73(manager,saved)
        loc["assisted73"]=saved
        view.update(assistance=saved,preparation73="saved")
        self.save()

    @staticmethod
    def assisted_stamp73(manager,saved):
        # La date déclenche le travail. Seules les empreintes stabilisées valident les cibles.
        markers=[]
        for rel in saved.get("targets",saved["expected"]):
            target=manager._target(rel)
            markers.append(engine._stamp(target) if target.exists() else None)
        return guide.digest(markers)

    @staticmethod
    def check73(manager,saved):
        targets=saved["expected"]
        initial=Service.assisted_stamp73(manager,saved)
        report=manager.check_assisted(saved["receipt"],expected=targets)
        require(initial==Service.assisted_stamp73(manager,saved),"changed")
        saved["stamp"]=initial
        saved["check"]=report
        saved["state"]=("changed" if report["missing"] or any(f["personal"] and f["state"]=="changed"
                          for f in report["details"]) else "checked" if targets and not saved.get("partial")
                          and report["matched"]==len(targets) else "partial")

    def observe73(self,manager,row,view,runtime,*,confirm=None):
        """Observation en lecture seule, sans accorder la propriété des fichiers reconnus."""
        name=row["repo"].lower()
        tag=view.get("tag")
        installed=manager._load()["installed"].get(name,{})
        owned=installed.get("owned") if tag and installed.get("version")==tag else None
        if not owned:
            prepared=self.local[row["id"]].get("assisted73") or {}
            receipt=prepared.get("receipt",{})
            if (tag and receipt.get("repo")==name and receipt.get("tag")==tag==row.get("downloaded")
                    and receipt.get("root")==manager.identity and prepared.get("state")=="checked"
                    and not prepared.get("partial")):
                owned=prepared["expected"]
        if confirm is not None:
            require(owned and tag and tag==confirm.get("tag") and confirm.get("proof")==guide.digest(owned)
                    and confirm.get("session") and confirm["session"]==runtime.get("_session73"),"changed")
            require(local72.confirm_test73(manager.root,self.home/"observations73",name,tag,owned,runtime)=="tested","changed")
        status=local72.observation73(manager.root,self.home/"observations73",name,tag,owned,runtime) if owned else "unknown"
        if tag:view["play73"]=status
        if status=="loaded":
            view.update(session73=runtime.get("_session73"),owned73=guide.digest(owned))
        else:
            view.pop("session73",None)
            view.pop("owned73",None)
        if status=="conflict":view.update(mode73="manual",smartEligible=False)

    def refresh_observations73(self,snapshot):
        """Une lecture groupée après la découverte, jamais à chaque rafraîchissement graphique."""
        if self.demo or not self.data.get("root"):return
        runtime=None
        for row in snapshot["repos"]:
            loc=self.local.get(row["id"]) or {}
            opts=options(snapshot,row)
            prepared=loc.get("assisted73") or {}
            if (not opts["smartInstall"] or opts["modeLimit73"]=="manual" or cleanup72.excluded(self,row)
                    or not (loc.get("inventory",{}).get("verified") or prepared)):
                continue
            try:
                self.trusted(row)
                if runtime is None:runtime=self.runtime()
                manager=self.manager(loc)
                if manager.game_open():return
                view=self.summary(row)
                tag=view.get("tag")
                if not tag or view.get("state") not in ("verified","manual","reinstall","changed"):continue
                revised=False
                if (prepared and tag==row.get("downloaded")==prepared["receipt"]["tag"]
                        and view.get("preparation73") and
                        (self.assisted_stamp73(manager,prepared)!=prepared.get("stamp") or
                         runtime.get("_session73")!=prepared.get("session"))):
                    self.check73(manager,prepared)
                    prepared["session"]=runtime.get("_session73")
                    view.update(preparation73=prepared["state"],assistance=prepared)
                    revised=True
                if view["state"]=="verified":
                    proof=manager.verify(row["repo"].lower())
                    if not proof["verified"] or proof["version"]!=tag:continue
                before=view.get("play73","unknown")
                self.observe73(manager,row,view,runtime)
                if revised or before!=view.get("play73") or view.get("play73")=="loaded" and not self.views.get(row["id"],{}).get("session73"):
                    self.report(row,dict(view,observationOnly73=True))
            except (ValueError,OSError):continue

    def process(self,snapshot,row,op,request=None,automatic=False,**params):
        rid,name=row["id"],row["repo"].lower()
        loc=self.local.setdefault(rid,{})
        opts=options(snapshot,row)
        if op=="view":return self.summary(row)
        self.trusted(row)
        if op.startswith("external-"):
            require(not (request or automatic) and row.get("repoType") in ("extension","windows","tools","other"))
            return self.external_action(row,op,params)
        require(row.get("repoType")=="mod")
        if op in ("install","approve","reinstall","prepare73"):
            release=next((p for p in row["releases"] if p["tag"]==row.get("downloaded")),None)
            jobs=local72.chosen_jobs(self.client.agent,row,release) if release and not self.demo else []
            limit=ceiling73(snapshot,opts if opts["smartInstall"] else {},jobs)
            if opts["smartInstall"]:opts["modeLimit73"]=limit
            if not (request or automatic):require(limit!="manual","manual")
            elif not opts["smartInstall"]:require(limit=="auto","manual")
        if request or automatic:
            require(not cleanup72.excluded(self,row),"manual")
        if op=="cancel":
            require(not (request or automatic or loc.get("transaction")))
            loc.pop("deferred",None)
            self.save()
            return self.report(row,dict(state="manual",reason="manual",tag=row.get("downloaded")))
        if op=="open":
            src,_,_=self.source(row,row.get("downloaded") or row.get("tag"))
            require(src,"missing")
            folder=src if src.is_dir() else src.parent
            script=params.get("script")
            if script:
                require(script in guide.entries(src) and Path(script).suffix.lower() in guide.SCRIPTS,"script")
                folder=(src/script).parent
            require(az.safe_path(folder).is_dir(),"missing")
            if not self.demo:os.startfile(str(folder))
            return {}
        if op=="template":
            manager=self.manager(loc)
            dest=params["destination"]
            path=manager.template(name,dest)
            with path.open("rb") as stream:content=stream.read(524288).decode("utf-8-sig","replace")
            try:merged=manager.merged_config(name,dest)
            except (ValueError,OSError):merged=""
            return {"content":content,"merged":merged}
        if op=="confirm-test73":
            require(not (request or automatic or self.demo) and opts["smartInstall"])
            manager=self.manager(loc)
            view=self.summary(row)
            require(view.get("play73")=="loaded" and view.get("owned73") and not cleanup72.excluded(self,row))
            if view.get("state")=="verified":
                status=manager.verify(name)
                require(status["verified"] and status["version"]==view.get("tag"),"changed")
            self.observe73(manager,row,view,self.runtime(),confirm=params)
            return self.report(row,dict(view,observationOnly73=True))
        if op in ("verify","restore"):
            manager=self.manager(loc)
            if op=="restore":
                result=manager.restore(name)
                loc.pop("deferred",None)
                loc.pop("approval",None)
            else:result=manager.verify(name)
            state="restored" if op=="restore" else "verified" if result["verified"] else "conflict" if result["version"] else "manual"
            reason="modified" if state=="conflict" else "missing" if state=="manual" else state
            view=dict(result,tag=result["version"],state=state,reason=reason,
                      approvedMethod=loc.get("approval",{}).get("method"))
            if op=="verify" and opts["smartInstall"] and not self.demo:
                saved=loc.get("assisted73")
                if saved and saved["receipt"]["tag"]==row.get("downloaded"):
                    self.check73(manager,saved)
                    if not result["version"] or result["version"]==saved["receipt"]["tag"]:
                        view.update(tag=saved["receipt"]["tag"],mode73="assisted",preparation73=saved["state"],assistance=saved)
                if result["verified"] or view.get("preparation73")=="checked":
                    self.observe73(manager,row,view,self.runtime())
            return self.report(row,view,request)
        if op in ("ignore","revoke"):
            view=self.summary(row)
            if op=="ignore":loc["ignored"]=view.get("guideHash")
            loc.pop("approval",None)
            loc.pop("deferred",None)
            view.update(approvedMethod=None,approved=False,ignored=op=="ignore",state="manual",reason="manual")
            return self.report(row,view)
        if op in ("preview","rules"):
            require(opts["method"] in ("auto","multi","custom"),"rules")
            rules=params.get("rules")
            require(isinstance(rules,list) and rules and all(isinstance(r,dict) for r in rules),"rules")
            view=self.describe(row,opts,rules=rules)
            require(view["plan"],"rules")
            if op=="preview":return view
            loc["rules"]=deepcopy(rules)
            view.update(approvedMethod=None,approved=False)
            loc.pop("approval",None)
            loc.pop("deferred",None)
            self.views[rid]=view
            return self.report(row,view)
        if op=="reinstall":
            require(not (request or automatic) and params.get("consent"))
            view=self.describe(row,opts,refresh=True)
            require(view.get("mode73")!="manual","manual")
            consent=view.get("reinstall") or {}
            require(consent.get("eligible") and consent.get("consent")==params["consent"],"changed")
            loc.pop("approval",None)
            loc.pop("deferred",None)
            loc["transaction"]=dict(tag=view["tag"],signature=params["consent"])
            self.save()
            result=self.manager(loc).reinstall(view["plan"],view,approved=params["consent"])
            loc.pop("transaction",None)
            return self.report(row,dict(result,tag=view["tag"],state="verified",reason="verified",approvedMethod=None))
        require(op in ("approve","analyze","install","prepare73","check73","recover73"))
        if op in ("prepare73","check73","recover73"):
            require(not (request or automatic or self.demo) and opts["smartInstall"])
            if op=="prepare73":
                view=self.describe(row,opts,refresh=True,checks=[])
                require(params.get("binding") and params["binding"]==view.get("binding73"),"changed")
                self.prepare73(row,view,loc)
            else:
                saved=loc.get("assisted73")
                require(saved and saved["receipt"]["id"]==params.get("receipt"),"changed")
                manager=self.manager(loc)
                if op=="recover73":
                    require(params.get("consent") and params["consent"]==saved.get("check",{}).get("consent"))
                    return manager.restore_assisted(saved["receipt"],approved=params["consent"])
                self.check73(manager,saved)
                view=self.summary(row)
                require(view.get("tag")==saved["receipt"]["tag"],"changed")
                if view.get("state")=="verified":
                    status=manager.verify(name)
                    if not status["verified"] or status["version"]!=view["tag"]:
                        view.update(state="conflict",reason="modified",verified=False)
                view.update(assistance=saved,preparation73=saved["state"])
                self.observe73(manager,row,view,self.runtime())
            return self.report(row,view)
        if op=="install" and opts["smartInstall"] and (request or automatic):
            if opts["modeLimit73"]=="manual":
                return self.report(row,dict(state="manual",reason="manual",mode73="manual",
                                   smartEligible=False,tag=row.get("downloaded")),request)
            if request or not params.get("smart73"):require(opts["modeLimit73"]=="auto","manual")
        if op=="install" and (request or params.get("deferred")) and loc.get("result",{}).get("state")=="game":
            # Une attente prolongée ne doit déclencher ni appels répétés à
            # GitHub, ni une nouvelle alerte à chaque battement.
            if self.manager(loc).game_open():
                self.client.recheck.set()
                return loc["result"]
        if automatic and params.get("smart73"):
            require(opts["smartInstall"],"unapproved")
            # Ne pas lire les profils en cours d’écriture. Conserver l’identité du
            # transfert, puis repartir du guide et des preuves après fermeture.
            if not params.get("deferred") and self.data.get("root") and self.manager(loc).game_open():
                release=next((p for p in row["releases"] if p["tag"]==row.get("downloaded")),None)
                selected=local72.chosen_jobs(self.client.agent,row,release) if release else []
                require(selected and all(local72.verified_payload(j) for j in selected),"integrity")
                loc["deferred"]=dict(tag=release["tag"],study73=guide.digest(selected),release=release["id"])
                self.client.recheck.set()
                return self.report(row,dict(state="game",reason="game",tag=release["tag"]))
            if not params.get("deferred"):self.adopt_known(snapshot,row)
        previous=self.views.get(rid,{}).get("plan") or {}
        checks=[]
        view=self.describe(row,opts,refresh=op in ("analyze","install") or automatic or bool(request),
                           **({"checks":checks} if automatic and params.get("smart73") else {}))
        plan=view["plan"]
        if op=="analyze":return self.report(row,view,request)
        smart=bool(automatic and opts["smartInstall"] and params.get("smart73"))
        if not smart:
            require(view.get("mode73")!="manual","manual")
            if opts["smartInstall"] and (request or automatic):require(view.get("mode73")=="auto","manual")
        if smart and view.get("mode73")=="assisted":
            if (self.data.get("root") and not view.get("ignored") and not plan.get("locations")
                    and row.get("ignore")!=view["tag"] and not params.get("deferred")):
                self.prepare73(row,view,loc,optional=True)
            if view["state"] not in ("conflict","reinstall","changed","verified"):
                view.update(state="manual",reason=view.get("reason") if view.get("reason") in REASONS else "manual")
            return self.report(row,view)
        if smart and not view.get("smartEligible") and view["state"] not in ("conflict","reinstall","changed","verified"):
            return self.report(row,dict(view,state="manual",reason=view.get("reason") if view.get("reason") in REASONS else "manual"))
        if (request or automatic) and view["state"] in ("changed","conflict","manual","reinstall"):
            return self.report(row,view,request)
        require(not view["update"]["blockCopy"] and not plan.get("adoption"),"manual")
        if request or automatic:require(not view["update"]["blockAuto"],"manual")
        require(plan and view["method"] in COPY and not view["scripts"] and not plan["scripts"],"manual")
        require(not plan["conflicts"],"conflict")
        signature=plan["signature"]
        if request or automatic:
            release=next((p for p in row["releases"] if p["tag"]==view["tag"]),None)
            require(release and not release.get("withdrawn") and row.get("ignore")!=view["tag"],"unavailable")
            require(not release.get("prerelease",release.get("beta")) or opts.get("allowBeta") is True,"unapproved")
            require((view["approved"] or smart and view.get("smartEligible")) and not view.get("ignored") and view.get("complete",True))
            if automatic:
                require(smart or opts.get("autoInstall") is True and opts.get("autoDownload") is True)
                if params.get("deferred"):
                    require(params["deferred"]==plan["proof"] and params.get("signature")==signature
                            and params.get("comparison")==view["comparison"],"changed")
                # Une copie demandée manuellement ou initialement destinée au
                # téléchargement seul ne reçoit pas une autorisation rétroactive.
                selected=local72.chosen_jobs(self.client.agent,row,release)
                require(selected and [j["id"] for j in selected]==view["sourceJobs"],"changed")
                if smart:
                    require(all(local72.verified_payload(j) and j["command"].get("install72",{}).get("smartInstall") is True
                                for j in selected),"integrity")
                require(all(j["command"].get("auto72") is True and
                            (j["command"].get("install72") or {}).get("autoInstall") is True
                            for j in selected),"manual")
                eligible=[p for p in row["releases"] if not any(p.get(k) for k in ("withdrawn","missing","labOnly"))
                          and (not p.get("prerelease",p.get("beta")) or opts.get("allowBeta"))]
                require(eligible and max(eligible,key=lambda p:p.get("at") or 0)["id"]==release["id"],"unavailable")
                if view["state"]!="verified" and not smart:
                    require(view.get("verified") and plan["replacement"] and view["confidence"]=="high"
                            and view["method"] in COPY,"manual")
        else:
            require(params.get("signature")==signature,"changed")
            # Une revue d’arrière-plan peut avoir renouvelé self.views depuis
            # l’ouverture de la fiche. Seul le clic porte la preuve présentée.
            if op=="install":
                require(params.get("comparison")==view["comparison"],"changed")
            if params.get("deferred"):
                require(params["deferred"]==plan["proof"],"changed")
            elif op=="approve" and previous:
                require(previous["proof"]==plan["proof"] and previous["version"]==view["tag"],"changed")
        if op=="approve":
            loc["approval"]={"method":view["method"],"signature":signature}
            loc.pop("ignored",None)
            view.update(approved=True,approvedMethod=view["method"],ignored=False)
            if view["state"]!="verified":view.update(state="ready",reason="files")
            return self.report(row,view)
        if view["state"]=="verified":return self.report(row,view,request)
        manager=self.manager(loc)
        if request or automatic:
            # La publication, la méthode et la demande doivent toujours exister
            # après la lecture des guides, juste avant le début de la transaction.
            fresh=self.client.load()
            latest=next((r for r in fresh["repos"] if r["id"]==rid),None)
            require(latest and latest["active"] and latest.get("downloaded")==view["tag"],"unavailable")
            require(latest.get("repoType")=="mod" and latest.get("assetPolicy")==row.get("assetPolicy")
                    and latest.get("smartAsset")==row.get("smartAsset"),"changed")
            require(not cleanup72.excluded(self,latest) and latest.get("ignore")!=view["tag"],"changed")
            require(latest.get("repo")==row["repo"] and options(fresh,latest)==opts
                    and installation_releases(latest)==installation_releases(row),"changed")
            require(not any((fresh.get("restrictions73") or {}).get(j,"auto")!="auto" for j in view["sourceJobs"]),"manual")
            if request:require(any(c["id"]==request and c["target"]==rid and c.get("method")==view["method"]
                                   for c in fresh.get("installRequests",[])))
            self.trusted(latest)
        if opts.get("backup") is False:manager.keep=1
        if plan["configs"] and opts.get("preserveConfig") is False and (request or automatic):
            return self.report(row,dict(view,state="manual",reason="config",approvedMethod=None),request)
        loc["transaction"]=dict(tag=view["tag"],signature=signature)
        self.save()
        try:
            self.report(row,dict(view,state="installing",progress=0),request)
            if smart:
                require(not view.get("requirements73") or checks,"changed")
                def recheck():
                    if checks and not checks[0]():return False
                    current=self.client.load()
                    latest=next((r for r in current["repos"] if r["id"]==rid),None)
                    if (not latest or options(current,latest)!=opts or not latest.get("active")
                            or latest.get("repo")!=row["repo"] or latest.get("downloaded")!=view["tag"]
                            or latest.get("approved") is False or latest.get("ignore")==view["tag"]
                            or latest.get("smartAsset")!=row.get("smartAsset") or latest.get("assetPolicy")!=row.get("assetPolicy")
                            or installation_releases(latest)!=installation_releases(row)):return False
                    with self.client.agent.lock:
                        selected=local72.chosen_jobs(self.client.agent,latest,release)
                        return ([j["id"] for j in selected]==view["sourceJobs"] and
                                ceiling73(current,opts,selected)=="auto" and all(local72.verified_payload(j) for j in selected))
                result=manager.install(plan,approved=signature,autonomous=view,
                                       preflight=recheck)
            else:result=manager.install(plan,approved=signature)
        except engine.Blocked as err:
            if err.code!="game" or not opts["deferGame"]:
                loc.pop("transaction",None)
                raise
            if not request:loc["deferred"]=dict(tag=view["tag"],signature=signature,automatic=automatic,smart73=smart,
                                                proof=plan["proof"],comparison=view["comparison"])
            if not self.demo:self.client.recheck.set()
            view.update(state="game",reason="game")
        else:
            loc["allowed"]=sorted(set(loc.get("allowed",[]))|{r["destination"] for r in view["rules"] if r.get("destination")})
            loc.pop("deferred",None)
            view.update({k:v for k,v in result.items() if k!="files"})
            view["installedCount"]=result.get("files",0)
            if result["verified"] and not self.demo:
                loc["lastInstall73"]=dict(tag=view["tag"],at=int(time.time()*1000),
                    method=view["method"],destination=view["destination"],guideHash=view["guideHash"],
                    layout=guide.digest(view.get("files",[])),dependencies=view.get("dependencies",[]),
                    protected=[f["destination"] for f in plan["files"] if manager._personal(f["destination"])])
                agent=self.client.agent
                with agent.lock:
                    cleanup72.receipt(self,row,[agent.jobs[i] for i in view["sourceJobs"] if i in agent.jobs],result["version"])
            view.update(state="verified" if result["verified"] else "manual",
                        reason="verified" if result["verified"] else "config",progress=100,plan={})
            if smart:view["play73"]="unknown"
        loc.pop("transaction",None)
        return self.report(row,view,request)

    def call(self,op,rid="",**params):
        with self.lock:
            snapshot=self.client.load()
            if not self.demo:cleanup72.observe_types(self,snapshot)
            rows={r["id"]:r for r in snapshot["repos"] if r.get("active")}
            if op=="scan":return self.scan_mods(rows,params.get("full") is True)
            if op=="adopt":return self.adopt_mods(rows,params["ids"])
            if op=="cleanup-list":return {"jobs":self.cleanup_list(snapshot)}
            if op in ("pin","unpin","snooze"):
                require(not self.demo)
                cleanup72.control(self,op,params["jid"])
                return {"jobs":self.cleanup_list(snapshot)}
            if op=="game":
                require(not self.demo)
                if params.get("path"):
                    game=az.safe_path(Path(params["path"]))
                    require(game.is_file() and game.suffix.casefold()==".exe","game")
                    self.data["game"]=str(game)
                else:self.data.pop("game",None)
                self.save()
                return {}
            if op=="keep":
                count=params.get("count")
                require(type(count) is int and 1<=count<=100,"settings")
                self.keep=self.data["keep"]=count
                self.save()
                return {}
            if op=="root":
                if self.data.get("root")==str(params["path"]):return {}
                self.set_root(params["path"])
                for key,loc in self.local.items():
                    if key in rows and (rows[key].get("installState") or {}).get("approvedMethod"):
                        self.report(rows[key],dict(state="manual",reason="root",approvedMethod=None))
                return {}
            if op=="view" and not rid:
                if self.demo:
                    for key,row in list(rows.items())[:5]:
                        if row.get("repoType")=="mod" and key not in self.views:
                            try:self.describe(row,options(snapshot,row))
                            except (OSError,ValueError,KeyError):pass
                root=self.data.get("root","")
                return dict(root=root,rootVersion=self.data.get("rootVersion73"),game=self.data.get("game"),candidates=nearby(root),keep=self.keep,
                            repos={key:self.summary(row) for key,row in rows.items()})
            require(rid in rows,"unavailable")
            try:return self.process(snapshot,rows[rid],op,**params)
            except (ValueError,OSError) as exc:
                if op in ("install","restore","verify","reinstall"):self.failure(rows[rid],exc)
                raise

    def failure(self,row,exc,request=None):
        code=getattr(exc,"code","error")
        reason=code if code in REASONS else "error"
        state={"conflict":"conflict","changed":"changed","manual":"manual","script":"manual"}.get(reason,"error")
        self.report(row,dict(state=state,reason=reason,tag=row.get("downloaded")),request)

    def review(self):
        with self.lock:
            self.flush()
            agent=self.client.agent
            with agent.lock:
                jobs={i:deepcopy(j["command"]) for i,j in agent.jobs.items()
                      if j["state"]=="done" and not j.get("recycled") and i not in self.seen and j.get("verified")}
            discover=not self.demo and getattr(agent,"install_capable72",False) and (
                getattr(agent,"discover73",False) or time.monotonic()>=getattr(self,"next_discovery",0))
            if not (discover or jobs or getattr(agent,"install_requests",[]) or any(
                    x.get("transaction") or x.get("deferred") or x.get("allowed") or x.get("approval") or x.get("adopted73")
                    for x in self.local.values())):return
            snapshot=self.client.load()
            if discover:
                agent.discover73=False
                self.next_discovery=time.monotonic()+1800
                if (snapshot.get("prefs",{}).get("install72") or {}).get("smartInstall"):
                    self.discover(snapshot)
                    snapshot=self.client.load()
                    self.refresh_observations73(snapshot)
            cleanup72.observe_types(self,snapshot)
            rows={r["id"]:r for r in snapshot["repos"] if r.get("active")}
            for rid,loc in self.local.items():
                if rid not in rows:
                    loc.pop("approval",None)
                    loc.pop("deferred",None)
                    self.views.pop(rid,None)
            for rid,row in rows.items():
                loc=self.local.setdefault(rid,{})
                if row.get("repoType")!="mod":
                    loc.pop("approval",None)
                    loc.pop("deferred",None)
                    self.views.pop(rid,None)
                    continue
                if loc.get("adopted73"):
                    try:self.sync_adoption(snapshot,row,loc)
                    except (ValueError,OSError):self.client.recheck.set()
                if loc.get("transaction") or loc.get("allowed"):
                    try:
                        status=self.manager(loc).verify(row["repo"].lower())
                        loc["inventory"]=status
                        if loc.pop("transaction",None) or (status["version"] and not status["verified"]):
                            self.process(snapshot,row,"verify")
                    except (ValueError,OSError) as exc:
                        self.failure(row,exc)
                pending=loc.get("deferred")
                if pending:
                    if row.get("downloaded")!=pending["tag"]:
                        loc.pop("deferred",None)
                        continue
                    try:
                        if pending.get("study73"):
                            if self.manager(loc).game_open():continue
                            release=next((p for p in row["releases"] if p["id"]==pending["release"]),None)
                            require(release and guide.digest(local72.chosen_jobs(agent,row,release))==pending["study73"],"changed")
                            loc.pop("deferred",None)
                            self.process(snapshot,row,"install",automatic=True,smart73=True)
                        else:
                            self.process(snapshot,row,"install",signature=pending["signature"],automatic=pending["automatic"],
                                         deferred=pending["proof"],comparison=pending.get("comparison"),smart73=pending.get("smart73"))
                    except (ValueError,OSError) as exc:
                        loc.pop("deferred",None)
                        self.failure(row,exc)
            for req in snapshot.get("installRequests",[]):
                rid=req["target"]
                if rid not in rows or req["id"] in self.receipts:continue
                row=rows[rid]
                try:
                    require(req["kind"] in ("install","analyze","verify"))
                    if req["kind"]=="install":
                        require(req["tag"]==row.get("downloaded") and req.get("method")==self.local[rid].get("approval",{}).get("method"))
                    result=self.process(snapshot,row,req["kind"],request=req["id"])
                    if result["state"]=="game":continue
                except (ValueError,OSError) as exc:self.failure(row,exc,req["id"])
                self.receipts.append(req["id"])
                del self.receipts[:-128]
                self.save()
            for jid,cmd in jobs.items():
                row=next((r for r in rows.values() if r["repo"].lower()==cmd["repo"]),None)
                if row and row.get("repoType")=="mod" and row.get("downloaded")==cmd["tag"] and (cmd.get("auto72") or row.get("install72") or
                        snapshot.get("prefs",{}).get("install72") or self.local[row["id"]].get("approval")):
                    try:
                        smart=bool(cmd.get("auto72") and options(snapshot,row)["smartInstall"]
                                   and (cmd.get("install72") or {}).get("smartInstall") is True)
                        auto=bool(smart or cmd.get("auto72") and not (cmd.get("install72") or {}).get("smartInstall")
                                  and options(snapshot,row).get("autoInstall"))
                        # Chaque fin de transfert éveille la revue. Attendre la
                        # dernière pièce avant de réévaluer la règle approuvée.
                        release=next((p for p in row["releases"] if p["id"]==cmd["release"]
                                      and p["tag"]==cmd["tag"] and not p.get("withdrawn")),None)
                        policy=local72.selection(row,release) if release else None
                        if (policy and policy["ready"] and not policy["changed"] and
                                len(policy["selected"])>1 and not local72.chosen_jobs(agent,row,release)):
                            self.seen.append(jid)
                            continue
                        self.process(snapshot,row,"install" if auto else "analyze",automatic=auto,smart73=smart)
                    except (ValueError,OSError) as exc:self.failure(row,exc)
                elif jid in agent.dirty:
                    self.client.recheck.set()
                    continue
                self.seen.append(jid)
            self.save()


def service(client):
    with guard:
        if not hasattr(client,"installations72"):client.installations72=Service(client)
        return client.installations72


def action(client,op,repo_id="",**params):
    return service(client).call(op,repo_id,**params)
