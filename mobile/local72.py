"""Décisions locales du PC. Le relais ne reçoit aucune adresse de fichier."""
from copy import deepcopy
from pathlib import Path
import os
import tempfile
import time

import windows
import cleanup72 as cleanup
import modengine72 as engine
import modguide72 as guide
import inventory72

az=windows.archive


def check(ok,code="unapproved"):
    if not ok:raise engine.Blocked(code,"Vérification requise sur le PC.")


def asset_names(release):
    return [a["file"] for a in release.get("archives") or [release] if a.get("file")]


def selection(row,release):
    policy=row.get("assetPolicy")
    if not policy:return None
    # Une règle distante ne peut jamais définir une destination Windows.
    choices=[dict(file=i["file"],role=i["role"]) for i in policy["items"]]
    return guide.resolve_assets(asset_names(release),dict(tag=policy["tag"],items=choices),tag=release["tag"])


def chosen_jobs(agent,row,release,*,archived=False):
    selected=selection(row,release)
    if selected and (not selected["ready"] or selected["changed"]):return []
    names=asset_names(release)
    if not selected and len(names)>1:return []
    wanted=selected["selected"] if selected else names
    with agent.lock:
        matches=[deepcopy(j) for j in agent.jobs.values()
                 if j["state"]=="done" and j.get("verified") and not j.get("recycling72")
                 and (archived or not (j.get("archived71") or j.get("recycled")))
                 and j["command"]["repo"]==row["repo"].lower()
                 and j["command"]["tag"]==release["tag"] and j["command"]["release"]==release["id"]]
    if not matches:return []
    by_file={}
    for job in sorted(matches,key=lambda j:j.get("completedAt") or 0):
        c=job["command"]
        if wanted and c["file"] not in wanted:continue
        remote=next((a for a in release.get("archives") or [release] if a.get("file")==c["file"]),None)
        if remote and remote.get("asset") and remote["asset"]!=c["asset"]:continue
        by_file[c["file"]]=job
    if not wanted and len(by_file)>1:return []
    return [by_file[f] for f in wanted] if wanted and set(wanted)==by_file.keys() else (
        list(by_file.values()) if not wanted else [])


def source_for(agent,job,*,history=False):
    cmd=job["command"]
    folder=agent.folder(job)
    if job.get("extracted"):
        check(job.get("proof") and agent.valid_folder(job),"integrity")
        return folder,job["proof"]
    if windows.asset_format(cmd["file"]) in windows.ARCHIVES:return None,None
    if history and not (folder/cmd["file"]).exists() and job.get("fileHash"):
        return None,job["fileHash"]
    check(agent.valid_file(job),"integrity")
    return folder/cmd["file"],job["fileHash"]


def bundle(service,row,jobs):
    """Assembler uniquement les pièces choisies et vérifiées, sans modifier la source."""
    entries=[source_for(service.client.agent,j) for j in jobs]
    if len(entries)==1:return entries[0]
    check(entries and all(p for p,_ in entries),"missing")
    if all(p.is_file() for p,_ in entries) and len({p.parent for p,_ in entries})==1:
        check(len({p.name.casefold() for p,_ in entries})==len(entries),"conflict")
        return entries[0][0].parent,{p.name:h for p,h in entries}
    # Les archives complémentaires sont vérifiées séparément. Pas de priorité
    # implicite en cas de doublon, même avec deux noms de casse différente.
    files={}
    size=0
    for p,h in entries:
        records,_,actual=engine._scan(p,proof=h)
        check(h==actual,"integrity")
        for rel,(digest,*_) in records.items():
            src=p/rel if p.is_dir() else p
            size+=src.stat().st_size
            check(size<=az.LIMIT and len(files)<az.COUNT,"space")
            check(rel.casefold() not in files,"conflict")
            files[rel.casefold()]=(rel,src,digest)
    if not hasattr(service,"staging"):service.staging={}
    work=tempfile.TemporaryDirectory(dir=service.home,prefix="selection-")
    service.staging[row["id"]]=work
    dest=Path(work.name)
    proofs={}
    for rel,src,digest in files.values():
        path=az.safe_path(dest/rel)
        check(path.is_relative_to(dest),"destination")
        engine._mkdir(path.parent)
        engine._copy(src,path,digest)
        proofs[rel]=digest
    return dest,proofs


class LocalActions:
    def scan_mods(self,rows,full):
        manager=self.manager({})
        refs=[]
        declared={}
        for rid,row in rows.items():
            if row.get("repoType")!="mod":continue
            repo=row["repo"].lower()
            if row.get("local") and row.get("localOrigin")=="manual":declared[repo]=row["local"]
            try:self.trusted(row)
            except ValueError:continue
            loc=self.local.get(rid,{})
            if self.demo:
                tag=row.get("tag") or row["summary"].get("tag")
                if tag:
                    src,proof,_=self.source(row,tag)
                    refs.append(dict(repo=repo,tag=tag,source=str(src),proof=proof))
                continue
            agent=self.client.agent
            for release in row["releases"]:
                if any(release.get(k) for k in ("withdrawn","labOnly","missing")):continue
                try:jobs=chosen_jobs(agent,row,release,archived=True)
                except (KeyError,ValueError):continue
                group=[]
                for j in jobs:
                    try:
                        src,proof=source_for(agent,j,history=True)
                        if not proof:break
                        group.append(dict(repo=repo,tag=release["tag"],source=str(src) if src else None,
                            file=j["command"]["file"],proof=proof,rules=loc.get("rules")))
                    except (ValueError,OSError):break
                if len(group)==len(jobs):refs.extend(group)
        report=inventory72.scan(manager,refs,full=full,declared=declared)
        self.scan_result=report
        for rid,row in rows.items():
            if row.get("repoType")!="mod":continue
            match=report["matches"].get(row["repo"].lower())
            if not match:continue
            if match.get("adoptable") or match.get("state") in ("partial","probable","conflict"):
                # Ne pas annoncer une adoption avant la sauvegarde et le consentement local.
                loc=self.local.setdefault(rid,{})
                if loc.get("deferred") or loc.get("transaction"):continue
                state="ambiguous" if match.get("ambiguous") else "probable" if match.get("adoptable") else match["state"]
                self.report(row,dict(state=state,reason="files",tag=match.get("tag")))
        return {k:v for k,v in report.items() if not k.startswith("_")}

    def adopt_mods(self,rows,ids):
        report=getattr(self,"scan_result",None)
        check(report and ids,"changed")
        selected=[]
        for rid in ids:
            row=rows[rid]
            self.trusted(row)
            check(row.get("repoType")=="mod")
            name=row["repo"].lower()
            match=report["matches"].get(name,{})
            check(match.get("adoptable"),"conflict")
            check(self.demo or any(p["tag"]==match["tag"] and not any(p.get(k) for k in
                ("withdrawn","missing","labOnly")) for p in row["releases"]),"unavailable")
            selected.append(name)
        results=inventory72.adopt(self.manager({}),report,selected)
        self.scan_result=None
        for rid,name in zip(ids,selected):
            loc=self.local.setdefault(rid,{})
            loc["rules"]=deepcopy(report["matches"][name]["rules"])
            loc["allowed"]=sorted({rule["destination"] for rule in loc["rules"] if rule.get("destination")})
            loc.pop("approval",None)
            result=results[name]
            self.report(rows[rid],dict(result,state="verified",tag=result["version"],reason="verified"))
        return dict(count=len(ids))

    def cleanup_list(self,snapshot):
        if self.demo:return []
        agent=self.client.agent
        with agent.lock:
            jobs=[deepcopy(j) for j in agent.jobs.values() if j.get("output72")]
        groups={}
        for job in jobs:
            # Le même nom peut être réutilisé après passage en Corbeille. Ne pas
            # masquer l’échéance ni les commandes de la nouvelle copie active.
            past=tuple(job["output72"]) if job.get("recycled") else None
            try:groups.setdefault((agent.folder(job),past),[]).append(job)
            except (OSError,ValueError):continue
        results=[]
        for (folder,_),group in groups.items():
            j=group[0]
            hours=cleanup.job_hours(snapshot,j)
            limits=[cleanup.deadline(k,hours) for k in group]
            protected=(not agent.settings.get("cleanup48",True) or not all(limits)
                       or cleanup.protected(self,folder,group,snapshot))
            results.append(dict(id=j["id"],ids=[k["id"] for k in group],name=folder.name,at=j.get("completedAt",0),
                pinned=any(k.get("pinned72") for k in group),recycled=j.get("recycledAt72"),
                deadline=None if protected else max(limits)))
        return sorted(results,key=lambda j:j["at"],reverse=True)

    def forbidden(self,rid):
        paths=[self.home,windows.HERE]
        paths.extend(self.data.get("previousRoots",[]))
        paths.extend(self.data.get(k) for k in ("root","game"))
        for key,loc in self.local.items():
            if key!=rid:paths.append(loc.get("external"))
        if not self.demo:
            paths.extend([self.client.agent.root,Path.home()/"AppData"])
            for k in ("locations71","installations"):
                paths.extend(self.client.settings.get(k,{}).values())
        paths.extend(os.getenv(k) for k in ("SystemRoot","ProgramFiles","ProgramFiles(x86)","ProgramData"))
        return [Path(p) for p in paths if p]

    def external_action(self,row,op,params):
        """Le dossier et chaque confirmation sont locaux, jamais issus d'une commande mobile."""
        import extensions72
        rid=row["id"]
        repo=row["repo"].lower()
        kind="extension" if row["repoType"]=="extension" else "software"
        loc=self.local.setdefault(rid,{})
        forbidden=self.forbidden(rid)
        storage=self.home/"independent"
        if op=="external-root":
            target=self.home.parent/"Extension-test" if self.demo else Path(params["path"])
            check(target.is_absolute(),"destination")
            path=az.safe_path(target)
            check(path.parent!=path and path!=Path.home() and path.parent.is_dir(),"destination")
            check(not path.exists() or path.is_dir(),"destination")
            if self.demo:check(path.parent==self.home.parent and path.name=="Extension-test","destination")
            for base in forbidden:
                check(not (path.is_relative_to(base) or base.is_relative_to(path)),"destination")
            if loc.get("external")!=str(path):
                loc.setdefault("protectedPaths",[]).append(str(path))
                loc["external"]=str(path)
                loc["externalType"]=kind
                for field in ("approval","deferred","inventory","result","last"):loc.pop(field,None)
                self.views.pop(rid,None)
                self.save()
            return {}
        check(loc.get("external") and loc.get("externalType")==kind,"destination")
        dest=Path(loc["external"])
        if dest.is_dir():extensions72.recover(dest,storage,forbidden=forbidden)
        if op=="external-verify":
            result=extensions72.verify(repo,dest,storage,forbidden=forbidden)
            return self.report(row,dict(result,state="verified" if result["verified"] else "conflict",
                tag=result["version"],reason="verified" if result["verified"] else "modified"))
        if op=="external-restore":
            result=extensions72.restore(repo,dest,storage,forbidden=forbidden)
            return self.report(row,dict(result,state="restored",tag=result["version"],reason="restored"))
        check(op in ("external-preview","external-apply"))
        tag=row.get("downloaded") or (row.get("tag") if self.demo else None)
        check(tag,"missing")
        src,proof,_=self.source(row,tag)
        check(src and proof,"missing")
        previous=params.get("previous")
        if previous:
            check(kind=="extension" and not self.demo and Path(previous).is_absolute(),"destination")
            previous=az.safe_path(Path(previous))
        plan=extensions72.plan(repo,tag,src,proof,dest,storage,kind=kind,forbidden=forbidden,previous=previous)
        if op=="external-preview":return {k:v for k,v in plan.items() if not k.startswith("_")}
        check(params.get("signature")==plan["signature"],"changed")
        if plan.get("migrateFrom") and plan["migrateFrom"] not in loc.setdefault("protectedPaths",[]):
            loc["protectedPaths"].append(plan["migrateFrom"])
            self.save()
        result=extensions72.install(plan,approved=params["signature"])
        check(result["verified"],"integrity")
        return self.report(row,dict(result,state="verified",tag=tag,reason="reload" if kind=="extension" else "verified"))
