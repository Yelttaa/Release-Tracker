"""Corbeille des sources temporaires après installation vérifiée sur le PC."""
from pathlib import Path
import os
import time
import json
import sqlite3

import windows

az=windows.archive
DELAY=48*60*60*1000
WAITING={"pending","game","manual","installing","ready","changed","conflict","error",
         "partial","probable","ambiguous","reinstall"}


def browser_extension(record):
    return bool(record.get("browserExtension72") or record.get("repoType")=="extension"
                or record.get("externalType")=="extension")


def excluded(service,row):
    return (browser_extension(row) or browser_extension(service.local.get(row["id"],{}))
            or row["repo"].casefold() in service.data.get("neverCleanup72",()))


def observe_types(service,snapshot):
    """Un changement de type, même hors ligne, ne réarme pas une ancienne échéance."""
    agent=service.client.agent
    known=set(service.data.get("neverCleanup72",()))
    with agent.lock:
        known.update(j["command"]["repo"].casefold() for j in agent.jobs.values()
                     if browser_extension(j) or browser_extension(j.get("command",{})))
    dirty=len(known)!=len(service.data.get("neverCleanup72",()))
    for row in snapshot["repos"]:
        loc=service.local.get(row["id"],{})
        name=row["repo"].casefold()
        if browser_extension(row) or browser_extension(loc) or name in known:
            loc=service.local.setdefault(row["id"],{})
            if name not in known or not loc.get("browserExtension72"):
                loc["browserExtension72"]=True
                known.add(name)
                dirty=True
        if row.get("repoType")!="mod" or not row.get("active") or browser_extension(loc):
            for key in ("temporary72","approval","deferred"):
                if key in loc:
                    loc.pop(key)
                    dirty=True
    if dirty:
        service.data["neverCleanup72"]=sorted(known)
        if hasattr(service,"save"):service.save()
    agent.never_cleanup72=frozenset(known)


def extension_files(folder):
    """En cas de doute, conserver même un manifeste imbriqué, invalide ou non lisible."""
    pending=[folder]
    count=0
    while pending:
        with os.scandir(az.safe_path(pending.pop())) as entries:
            for entry in entries:
                count+=1
                if count>az.COUNT*3 or entry.name.casefold()=="manifest.json":return True
                if entry.is_dir(follow_symlinks=False):pending.append(Path(entry.path))
    return False


def protected_transfer(agent,job):
    cmd=job.get("command",{})
    return (browser_extension(job) or browser_extension(cmd)
            or cmd.get("repo","").casefold() in getattr(agent,"never_cleanup72",()))


def identity(folder):
    folder=az.safe_path(folder)
    info=folder.stat()
    windows.require(folder.is_dir() and info.st_ino)
    return [info.st_dev,info.st_ino,getattr(info,"st_birthtime_ns",None)]


def remember(agent,job):
    """Marquer seulement les nouvelles sorties après contrôle du transfert."""
    if protected_transfer(agent,job):
        job.update(browserExtension72=True,cleanupAt=0)
        return
    if job.get("command",{}).get("file","").casefold()=="manifest.json":
        job["cleanupAt"]=0
        return
    if (getattr(agent,"install_capable72",False) and job.get("layout")==2
            and job.get("naming")==71 and not job.get("retained") and not job.get("recycled")
            and job.get("verified") and job.get("completedAt") and
            (job.get("extracted") and job.get("proof") or job.get("fileHash"))):
        try:job["output72"]=identity(agent.folder(job))
        except (ValueError,OSError):pass


def trash(folder):
    # N’emprunter que l’API native de mise à la corbeille. Pas de repli sur
    # unlink, rmtree ou une commande shell si la corbeille est indisponible.
    if os.name!="nt":return False
    import ctypes
    from PySide6.QtCore import QFile
    if ctypes.windll.kernel32.GetDriveTypeW(str(folder.anchor))!=3:return False
    return QFile.supportsMoveToTrash() and QFile(str(folder)).moveToTrash()


def deadline(job,hours=48):
    at=job.get("completedAt")
    if browser_extension(job) or browser_extension(job.get("command",{})):return None
    if type(hours) is not int or not 1<=hours<=8760 or job.get("pinned72"):return None
    if (job.get("state")=="done" and job.get("output72") and not job.get("recycled")
            and not job.get("recycling72") and type(at) is int and at>0):
        return max(at+hours*3600000,job.get("snooze72",0))


def delay(snapshot,row):
    return (row.get("install72") or {}).get("cleanupHours",
        (snapshot.get("prefs",{}).get("install72") or {}).get("cleanupHours",48))


def receipt(service,row,jobs,version):
    """Conserver les identifiants locaux exacts, jamais tous les fichiers d’un tag."""
    if row.get("repoType")!="mod" or excluded(service,row):return
    loc=service.local[row["id"]]
    ready=loc.setdefault("temporary72",{})
    for j in jobs:
        if protected_transfer(service.client.agent,j):continue
        if j.get("output72") and not j.get("location71") and j["command"]["tag"]==version:
            if j.get("extracted"):
                try:
                    if extension_files(service.client.agent.folder(j)):continue
                except (OSError,ValueError):
                    continue
            ready[j["id"]]=dict(version=version,identity=j["output72"],root=service.data.get("root"))
    service.client.cleanup_at=0


def control(service,op,jid,receipt_id=None,snapshot=None):
    agent=service.client.agent
    if op=="snooze" and snapshot is None:snapshot=service.client.load()
    with agent.lock:
        job=agent.jobs[jid]
        windows.require(job.get("output72") and not job.get("recycling72") and not job.get("recycled"))
        windows.require(op in ("pin","unpin","snooze"))
        folder=agent.folder(job)
        now=int(time.time()*1000)
        for j in agent.jobs.values():
            if j.get("layout")!=2 or j.get("recycled") or agent.folder(j)!=folder:continue
            windows.require(not j.get("recycling72"))
            prior=j.get("retentionReceipts72",[])
            if receipt_id and receipt_id in prior:continue
            fields={"retentionReceipts72":[*prior[-39:],receipt_id]} if receipt_id else {}
            if op=="snooze":
                fields["snooze72"]=max(now,j.get("snooze72",0),j.get("completedAt",0)+
                    job_hours(snapshot,j)*3600000)+86400000
            else:fields["pinned72"]=op=="pin"
            agent.update(j,**fields)
    service.client.cleanup_at=0


def job_hours(snapshot,job):
    row=next((r for r in snapshot["repos"] if r["repo"].lower()==job["command"]["repo"]),None)
    if row and row.get("active") and row.get("repoType")=="mod" and not browser_extension(row):return delay(snapshot,row)
    return 0


def protected(service,folder,group,snapshot):
    agent=service.client.agent
    paths=[service.home,*agent.settings.get("installations",{}).values()]
    paths.extend(service.data.get(k) for k in ("root","game"))
    paths.extend(service.data.get("previousRoots",[]))
    for local in service.local.values():
        paths.extend(local.get("protectedPaths",[]))
        paths.append(local.get("external"))
    for references in agent.settings.get("references71",{}).values():
        paths.extend(ref[1] for ref in references)
    if any(folder.is_relative_to(Path(p)) or Path(p).is_relative_to(folder) for p in paths if p):return True
    cmd=group[0]["command"]
    repo=cmd["repo"]
    # Les anciennes associations s'appuient sur les fichiers extraits comme
    # preuve de version, même si les deux dossiers sont disjoints.
    if repo in agent.settings.get("installations",{}):return True
    row=next((r for r in snapshot["repos"] if r["repo"].lower()==repo),None)
    if not row or not row.get("active") or row.get("repoType")!="mod":return True
    if excluded(service,row) or any(protected_transfer(agent,j) for j in group):return True
    if row.get("approved") is False or row.get("downloadOnly"):return True
    if any(j.get("location71") or j.get("pinned72") for j in group):return True
    if folder.parent not in (agent.root/"files",agent.root/"files"/"_Archives"):return True
    key=row["id"]
    loc=service.local.get(key,{})
    for j in group:
        proof=loc.get("temporary72",{}).get(j["id"])
        if not proof or proof.get("identity")!=j.get("output72") or proof.get("version")!=j["command"]["tag"]:return True
        if not proof.get("root") or proof["root"]!=service.data.get("root"):return True
    if loc.get("deferred") or loc.get("transaction"):return True
    if any(q["target"]==key for q in snapshot.get("installRequests",[])):return True
    if any(c.get("target") in {cmd["release"],*(j["id"] for j in group)} for c in snapshot.get("commands",[])):return True
    for status in (row.get("installState"),loc.get("result")):
        if status and status.get("state") in WAITING and status.get("tag") in (None,cmd["tag"]):return True
    return False


def intact(agent,folder,group):
    marker=identity(folder)
    if not all(j.get("layout")==2 and j.get("naming")==71 and j.get("verified")
               and j.get("output72")==marker and not j.get("retained")
               and j["command"]["repo"]==group[0]["command"]["repo"]
               and j["command"]["release"]==group[0]["command"]["release"] for j in group):return False
    if extension_files(folder):return False
    if any(j.get("extracted") for j in group):
        return len(group)==1 and bool(group[0].get("proof")) and agent.valid_folder(group[0])
    # Un seul fichier supplémentaire, même un dossier vide, protège tout le lot.
    expected={j["command"]["file"] for j in group}
    return (len(expected)==len(group) and {e.name for e in folder.iterdir()}==expected
            and all(j.get("fileHash") and agent.valid_file(j) for j in group))


def still_installed(service,snapshot,job):
    """Un reçu ancien ne prouve pas que le module est encore présent au terme du délai."""
    repo=job["command"]["repo"]
    row=next((r for r in snapshot["repos"] if r["repo"].lower()==repo),None)
    if not row:return False
    # Un inventaire en attente de reprise bloque le nettoyage. Ne jamais
    # déclencher une restauration (donc une écriture dans le jeu) depuis ici.
    manager=service.manager(service.local[row["id"]],recover=False)
    return manager.verify(repo)["verified"]


def mark(agent,jobs,stage):
    # Un arrêt après le déplacement ne doit jamais provoquer de seconde
    # suppression. Les dossiers dont le résultat est incertain restent gelés.
    prepared=[]
    for job in jobs:
        updated=dict(job,recycling72=stage=="pending")
        if stage=="done":
            updated.pop("cleanupAt",None)
            updated.update(recycled=True,seq=job["seq"]+1,recycledAt72=int(time.time()*1000))
        prepared.append(updated)
    with agent.db:
        for j in prepared:
            cursor=agent.db.execute("UPDATE operations SET job=? WHERE id=?",(json.dumps(j),j["id"]))
            windows.require(cursor.rowcount==1)
    for job,record in zip(jobs,prepared):
        job.update(record)
        if stage=="done":agent.dirty.add(job["id"])


def sweep(service,snapshot,now=None):
    """Une seule passe locale après synchronisation. Lecture longue hors verrou."""
    now=int(time.time()*1000) if now is None else now
    agent=service.client.agent
    observe_types(service,snapshot)
    if not agent.settings.get("cleanup48",True):return 0
    moved=0
    with agent.lock:
        known=list(agent.jobs.values())
    candidates={}
    for job in known:
        if job.get("layout")!=2 or job.get("recycled"):continue
        try:candidates.setdefault(agent.folder(job),[]).append(job)
        except (ValueError,OSError,KeyError):continue
    for folder,group in candidates.items():
        try:
            hours=job_hours(snapshot,group[0])
            if not all(deadline(j,hours) and deadline(j,hours)<=now for j in group):continue
            if protected(service,folder,group,snapshot):continue
            with agent.lock:
                if not agent.settings.get("cleanup48",True):break
                if any(j.get("recycled") or j.get("recycling72") or agent.folder(j)!=folder for j in group):continue
                if any(j not in group and j.get("layout")==2 and not j.get("recycled")
                       and agent.folder(j)==folder for j in agent.jobs.values()):continue
                if protected(service,folder,group,snapshot):continue
                if not all(deadline(j,hours) and deadline(j,hours)<=now for j in group):continue
                if identity(folder)!=group[0]["output72"]:continue
                mark(agent,group,"pending")
            # L'enregistrement de la réservation SQLite peut être lent. Vérifier
            # les fichiers après celui-ci, sans bloquer les autres transferts.
            try:valid=still_installed(service,snapshot,group[0]) and intact(agent,folder,group)
            except (ValueError,OSError,IndexError,KeyError,TypeError,RuntimeError,sqlite3.Error):
                valid=False
            if not valid:
                with agent.lock:mark(agent,group,"retry")
                continue
            with agent.lock:
                if (not agent.settings.get("cleanup48",True) or protected(service,folder,group,snapshot)
                        or any(agent.folder(j)!=folder for j in group)
                        or any(j not in group and j.get("layout")==2 and not j.get("recycled")
                               and agent.folder(j)==folder for j in agent.jobs.values())
                        or identity(folder)!=group[0]["output72"]):
                    mark(agent,group,"retry")
                    continue
                if trash(az.safe_path(folder)) and not folder.exists():
                    mark(agent,group,"done")
                    moved+=1
                elif folder.exists():mark(agent,group,"retry")
        except (ValueError,OSError,IndexError,KeyError,TypeError,RuntimeError,sqlite3.Error):
            continue
    return moved


def synchronize(service,snapshot):
    """Les commandes distantes peuvent seulement allonger la conservation."""
    observe_types(service,snapshot)
    agent=service.client.agent
    with agent.lock:
        for req in getattr(agent,"retention_requests",[]):
            op={"keep":"pin","delay":"snooze"}.get(req.get("value"))
            job=agent.jobs.get(req.get("target"))
            if op and job and job.get("output72") and not job.get("recycled"):
                control(service,op,job["id"],req["id"],snapshot)
            agent.retention_ack=getattr(agent,"retention_ack",set())|{req["id"]}
        if hasattr(service,"cleanup_list"):
            for group in service.cleanup_list(snapshot):
                at=0 if group["pinned"] else group["deadline"] or 0
                for jid in group["ids"]:
                    job=agent.jobs[jid]
                    if not job.get("recycled") and job.get("cleanupAt")!=at:
                        agent.update(job,cleanupAt=at)


def review(service):
    if service.demo:return
    client=service.client
    agent=client.agent
    now=int(time.time()*1000)
    with service.lock:
        with agent.lock:
            needed=getattr(agent,"retention_requests",None) or any(
                j.get("output72") and not j.get("recycled") for j in agent.jobs.values())
        # Le client recalcule ce délai à chaque fin de transfert et au démarrage.
        client.cleanup_at=now+1800000
        if not needed:return
        snapshot=client.load()
        synchronize(service,snapshot)
        if not agent.settings.get("cleanup48",True):return
        with agent.lock:
            due=[limit for job in agent.jobs.values() if (limit:=deadline(job,job_hours(snapshot,job)))]
        if due and min(due)<=now:
            sweep(service,snapshot,now)
            with agent.lock:
                due=[limit for job in agent.jobs.values() if (limit:=deadline(job,job_hours(snapshot,job)))]
        future=[t for t in due if t>now]
        if future:client.cleanup_at=min(client.cleanup_at,min(future))
