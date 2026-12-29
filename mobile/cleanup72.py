"""Corbeille à 48 h. Aucune découverte par nom ni suppression récursive."""
from pathlib import Path
import os
import time
import json
import sqlite3

import windows

az=windows.archive
DELAY=48*60*60*1000
WAITING={"pending","game","manual","installing","ready","changed","conflict","error"}


def identity(folder):
    folder=az.safe_path(folder)
    info=folder.stat()
    windows.require(folder.is_dir() and info.st_ino)
    return [info.st_dev,info.st_ino,getattr(info,"st_birthtime_ns",None)]


def remember(agent,job):
    """Marquer seulement les nouvelles sorties après contrôle du transfert."""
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


def deadline(job):
    at=job.get("completedAt")
    if (job.get("state")=="done" and job.get("output72") and not job.get("recycled")
            and not job.get("recycling72") and type(at) is int and at>0):
        return at+DELAY


def protected(service,folder,group,snapshot):
    agent=service.client.agent
    paths=[service.home,*agent.settings.get("installations",{}).values()]
    paths.extend(service.data.get(k) for k in ("root","game"))
    for references in agent.settings.get("references71",{}).values():
        paths.extend(ref[1] for ref in references)
    if any(folder.is_relative_to(Path(p)) or Path(p).is_relative_to(folder) for p in paths if p):return True
    cmd=group[0]["command"]
    repo=cmd["repo"]
    # Les anciennes associations s'appuient sur les fichiers extraits comme
    # preuve de version, même si les deux dossiers sont disjoints.
    if repo in agent.settings.get("installations",{}):return True
    row=next((r for r in snapshot["repos"] if r["repo"].lower()==repo),None)
    if not row or not row.get("active"):return True
    key=row["id"]
    loc=service.local.get(key,{})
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
    if any(j.get("extracted") for j in group):
        return len(group)==1 and bool(group[0].get("proof")) and agent.valid_folder(group[0])
    # Un seul fichier supplémentaire, même un dossier vide, protège tout le lot.
    expected={j["command"]["file"] for j in group}
    return (len(expected)==len(group) and {e.name for e in folder.iterdir()}==expected
            and all(j.get("fileHash") and agent.valid_file(j) for j in group))


def mark(agent,jobs,stage):
    # Un arrêt après le déplacement ne doit jamais provoquer de seconde
    # suppression. Les dossiers dont le résultat est incertain restent gelés.
    prepared=[]
    for job in jobs:
        updated=dict(job,recycling72=stage=="pending")
        if stage=="done":updated.update(recycled=True,seq=job["seq"]+1)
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
            if not all(deadline(j) and deadline(j)<=now for j in group):continue
            if protected(service,folder,group,snapshot):continue
            if not intact(agent,folder,group):continue
            with agent.lock:
                if not agent.settings.get("cleanup48",True):break
                if any(j.get("recycled") or j.get("recycling72") or agent.folder(j)!=folder for j in group):continue
                if any(j not in group and j.get("layout")==2 and not j.get("recycled")
                       and agent.folder(j)==folder for j in agent.jobs.values()):continue
                if protected(service,folder,group,snapshot):continue
                if identity(folder)!=group[0]["output72"]:continue
                mark(agent,group,"pending")
                if trash(az.safe_path(folder)) and not folder.exists():
                    mark(agent,group,"done")
                    moved+=1
                elif folder.exists():mark(agent,group,"retry")
        except (ValueError,OSError,IndexError,KeyError,TypeError,RuntimeError,sqlite3.Error):
            continue
    return moved


def review(service):
    if service.demo:return
    client=service.client
    agent=client.agent
    now=int(time.time()*1000)
    with service.lock:
        with agent.lock:
            due=[limit for job in agent.jobs.values() if (limit:=deadline(job))]
        # Le client recalcule ce délai à chaque fin de transfert et au démarrage.
        client.cleanup_at=now+1800000
        if not due or not agent.settings.get("cleanup48",True):return
        if min(due)<=now:
            sweep(service,client.load(),now)
        future=[t for t in due if t>now]
        if future:client.cleanup_at=min(client.cleanup_at,min(future))
