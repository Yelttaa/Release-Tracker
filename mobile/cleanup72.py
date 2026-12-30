"""Conservation des téléchargements vérifiés, exclusivement dans le profil du client."""
from pathlib import Path
import os
import time
import json
import sqlite3
import threading
import stat
from copy import deepcopy

import windows

az=windows.archive
DELAY=48*60*60*1000

class Retention:
    """Aucune écriture dans les anciens profils. N'importer que les protections."""
    def __init__(self,client):
        self.client=client
        self.lock=threading.RLock()
        self.demo=client.preview
        self.home=client.agent.root
        self.file=self.home/"retention73.dpapi"
        from unified71 import read_private
        self.data=read_private(self.file) if not self.demo else {}
        if self.data is None:
            old=read_private(self.home/"installs72/policy.dpapi",{})
            paths=[old.get("root"),old.get("game"),*old.get("previousRoots",[])]
            records={}
            for rid,record in old.get("repos",{}).items():
                paths.extend(record.get("protectedPaths",[]))
                paths.append(record.get("external"))
                if browser_extension(record):records[rid]={"browserExtension72":True}
            self.data={"protectedPaths":[p for p in paths if p],"repos":records,
                       "neverCleanup72":old.get("neverCleanup72",[])}
        self.local=self.data.setdefault("repos",{})
        client.agent.never_cleanup72=frozenset(self.data.get("neverCleanup72",()))
        client.agent.protected_paths73=tuple(self.data.get("protectedPaths",()))

    def save(self):
        if not self.demo:
            from unified71 import save_private
            save_private(self.file,self.data)

    def call(self,op,jid=None):
        windows.require(op in ("cleanup-list","pin","unpin","snooze"))
        if self.demo:return {"jobs":[]}
        with self.lock:
            snapshot=self.client.load()
            if op!="cleanup-list":control(self,op,jid,snapshot=snapshot)
            return {"jobs":self.cleanup_list(snapshot)}

    def cleanup_list(self,snapshot):
        if self.demo:return []
        agent=self.client.agent
        with agent.lock:
            jobs=[deepcopy(j) for j in agent.jobs.values() if j.get("tracked73") and j.get("output72")]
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
            hours=job_hours(snapshot,j)
            limits=[deadline(k,hours) for k in group]
            blocked=(not agent.settings.get("cleanup48",True) or not all(limits)
                       or protected(self,folder,group,snapshot))
            results.append(dict(id=j["id"],ids=[k["id"] for k in group],name=folder.name,at=j.get("completedAt",0),
                pinned=any(k.get("pinned72") for k in group),recycled=j.get("recycledAt72"),
                deadline=None if blocked else max(limits)))
        return sorted(results,key=lambda j:j["at"],reverse=True)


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
    if dirty:
        service.data["neverCleanup72"]=sorted(known)
        if hasattr(service,"save"):service.save()
    agent.never_cleanup72=frozenset(known)


def available(path):
    """Un lecteur, éditeur ou dossier surveillé doit différer la mise en Corbeille."""
    if os.name!="nt":return True  # Les autres plateformes ne déplacent rien.
    import ctypes
    from ctypes import wintypes as w
    kernel=ctypes.windll.kernel32
    acquire=kernel.CreateFileW
    acquire.argtypes=(w.LPCWSTR,w.DWORD,w.DWORD,w.LPVOID,w.DWORD,w.DWORD,w.HANDLE)
    acquire.restype=w.HANDLE
    # OPEN_EXISTING, sans partage, accès en lecture, sans suivre les jonctions.
    handle=acquire(str(path),0x80000000,0,None,3,0x02200000,None)
    if handle in (None,ctypes.c_void_p(-1).value):return False
    return bool(kernel.CloseHandle(w.HANDLE(handle)))


def inventory(folder,check_use=False,blocked=None):
    """Refuser les extensions, liens et arbres ambigus, même imbriqués."""
    def busy(path):
        if not check_use or available(path):return False
        if blocked is not None:blocked.append(Path(path))
        return True
    entries_seen={}
    pending=[folder]
    while pending:
        parent=az.safe_path(pending.pop())
        if busy(parent):return None
        with os.scandir(parent) as entries:
            for entry in entries:
                name=entry.name.casefold()
                if len(entries_seen)>=az.COUNT*3 or name=="manifest.json" or name.endswith((".crx",".xpi")):return None
                # Sous Windows, DirEntry.stat peut indiquer zéro lien même pour
                # un fichier normal. Lire l'identité réelle, sans suivre de lien.
                info=os.stat(entry.path,follow_symlinks=False)
                if getattr(info,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:return None
                if stat.S_ISDIR(info.st_mode):pending.append(Path(entry.path))
                elif not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or busy(entry.path):return None
                entries_seen[entry.path]=(info.st_mode,info.st_size,info.st_mtime_ns,info.st_ino)
    return entries_seen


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
    if (job.get("tracked73") is True and job.get("layout")==2
            and job.get("naming")==71 and not job.get("retained") and not job.get("recycled")
            and job.get("verified") and job.get("completedAt") and
            (job.get("extracted") and job.get("proof") or job.get("fileHash"))):
        try:job["output72"]=identity(agent.folder(job))
        except (ValueError,OSError):job.pop("output72",None)


def trash(folder):
    # N’emprunter que l’API native de mise à la corbeille. Pas de repli sur
    # unlink, rmtree ou une commande shell si la corbeille est indisponible.
    if os.name!="nt":return False
    import ctypes
    from PySide6.QtCore import QFile
    if ctypes.windll.kernel32.GetDriveTypeW(str(folder.anchor))!=3:return False
    return QFile.supportsMoveToTrash() and QFile(str(folder)).moveToTrash()


def duration_ms(hours):
    # Un quart d'heure est représenté exactement en JSON. Les délais historiques
    # restent des heures entières. Ne jamais arrondir un délai invalide.
    if type(hours) is float and hours==0.25:return 15*60000
    if type(hours) is int and 1<=hours<=8760:return hours*3600000
    return 0


def deadline(job,hours=48):
    at=job.get("completedAt")
    if browser_extension(job) or browser_extension(job.get("command",{})):return None
    # Un dépôt protégé ou un réglage « Jamais » à la réception de la
    # commande reste protégé si le classement ou la règle change plus tard.
    initial=job.get("command",{}).get("downloads73",{})
    if not isinstance(initial,dict):return None
    previous=initial.get("cleanupHours",hours)
    duration=duration_ms(hours)
    if not duration_ms(previous) or not duration or job.get("pinned72"):return None
    if (job.get("managed731") is True and job.get("tracked73") is True
            and job.get("state")=="done" and job.get("output72") and not job.get("recycled")
            and not job.get("recycling72") and type(at) is int and at>0):
        if hours==0.25:
            # Les anciens reçus ne datent que la fin de la vérification.
            # Depuis 7.3.3, zéro protège une sortie qui n'a jamais été ouverte.
            opened=job.get("openedAt733",at)
            if type(opened) is not int or opened<=0:return None
            at=max(at,opened)
        return max(at+duration,job.get("snooze72",0))


def delay(snapshot,row):
    return (row.get("downloads73") or {}).get("cleanupHours",
        (snapshot.get("prefs",{}).get("downloads73") or {}).get("cleanupHours",0))


def control(service,op,jid,receipt_id=None,snapshot=None):
    agent=service.client.agent
    if op=="snooze" and snapshot is None:snapshot=service.client.load()
    with agent.lock:
        job=agent.jobs[jid]
        windows.require(job.get("tracked73"))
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
                fields["snooze72"]=max(now,j.get("snooze72",0),
                    deadline(j,job_hours(snapshot,j)) or 0)+86400000
            else:fields["pinned72"]=op=="pin"
            agent.update(j,**fields)
    service.client.cleanup_at=0


def temporary_type(row):
    # « Non classé » est un type explicite du relais. Une fiche absente ou
    # incomplète ne vaut jamais autorisation.
    return (row and row.get("active") and row.get("repoType") in ("mod","unknown")
            and not row.get("repoTypeConflict") and not browser_extension(row)
            and row.get("approved") is not False and not row.get("downloadOnly"))


def job_hours(snapshot,job):
    row=next((r for r in snapshot["repos"] if r["repo"].lower()==job["command"]["repo"]),None)
    if temporary_type(row):return delay(snapshot,row)
    return 0


def protected_path(agent,folder):
    paths=[*getattr(agent,"protected_paths73",()),*agent.settings.get("installations",{}).values()]
    for references in agent.settings.get("references71",{}).values():
        paths.extend(ref[1] for ref in references)
    return any(folder.is_relative_to(Path(p)) or Path(p).is_relative_to(folder) for p in paths if p)


def protected(service,folder,group,snapshot):
    agent=service.client.agent
    # Une seconde demande iPhone peut arriver pendant le calcul des empreintes.
    # Relire les demandes du lot sous verrou avant la mise en Corbeille.
    ids={j["id"] for j in group}
    if any(req.get("target") in ids and req.get("id") not in getattr(agent,"retention_ack",set())
           for req in getattr(agent,"retention_requests",[])):return True
    if protected_path(agent,folder):return True
    cmd=group[0]["command"]
    repo=cmd["repo"]
    # Les anciennes associations s'appuient sur les fichiers extraits comme
    # preuve de version, même si les deux dossiers sont disjoints.
    if repo in agent.settings.get("installations",{}):return True
    row=next((r for r in snapshot["repos"] if r["repo"].lower()==repo),None)
    if not temporary_type(row):return True
    if excluded(service,row) or any(protected_transfer(agent,j) for j in group):return True
    if any(j.get("managed731") is not True or j.get("location71") or j.get("pinned72")
           or j["command"].get("zipOnly") for j in group):return True
    if folder.parent not in (agent.root/"files",agent.root/"files"/"_Archives"):return True
    if any(j.get("tracked73") is not True or not j.get("output72") for j in group):return True
    if any(c.get("target") in ids or c.get("target")==cmd["release"] for c in snapshot.get("commands",[])):return True
    return False


def receipt_matches(folder,group):
    marker=identity(folder)
    if any(j.get("extracted") for j in group) and len(group)!=1:return False
    return all(j.get("managed731") is True and j.get("layout")==2 and j.get("naming")==71 and j.get("verified") is True
               and j.get("output72")==marker and not j.get("retained")
               and isinstance(j.get("proof" if j.get("extracted") else "fileHash"),str)
               and len(j["proof" if j.get("extracted") else "fileHash"])==64
               and j["command"]["repo"]==group[0]["command"]["repo"]
               and j["command"]["release"]==group[0]["command"]["release"] for j in group)


def intact(agent,folder,group):
    if not receipt_matches(folder,group):return False
    if any(j.get("extracted") for j in group):
        return len(group)==1 and bool(group[0].get("proof")) and agent.valid_folder(group[0])
    # Un seul fichier supplémentaire, même un dossier vide, protège tout le lot.
    expected={j["command"]["file"] for j in group}
    return (len(expected)==len(group) and {e.name for e in folder.iterdir()}==expected
            and all(j.get("fileHash") and agent.valid_file(j) for j in group))


def movable(agent,folder,group):
    # Entre l'inventaire initial et la fin du calcul des empreintes, le contenu
    # peut changer. Contrôler aussi les fichiers ouverts avant tout déplacement.
    before=inventory(folder)
    return before is not None and intact(agent,folder,group) and inventory(folder,check_use=True)==before


def retry_ready(client):
    """Sonder uniquement le verrou constaté, sans nouvelle lecture du relais."""
    for folder,marker,path in getattr(client,"cleanup_blocked",()):
        try:
            if identity(folder)!=marker or not az.safe_path(path).exists() or available(path):
                return True
        except (OSError,ValueError):
            # La prochaine revue contrôlera à nouveau l'identité et les protections.
            return True
    return False


def recyclable(agent,folder,group,hours,blocked,modified):
    if not receipt_matches(folder,group):return False
    before=inventory(folder)
    if before is None:return False
    empty=all(stat.S_ISDIR(info[0]) for info in before.values())
    # L'autorisation des fichiers ajoutés est locale au PC et limitée à 15 min.
    # Elle n'est jamais applicable à l'archivage des anciennes versions.
    if not (hours==0.25 and (empty or modified)) and not intact(agent,folder,group):return False
    return inventory(folder,check_use=True,blocked=blocked)==before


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
        if stage=="done":
            # update() ne retire pas les champs absents de la ligne SQLite.
            job.pop("cleanupAt",None)
            agent.dirty.add(job["id"])


def sweep(service,snapshot,now=None):
    """Une seule passe locale après synchronisation. Lecture longue hors verrou."""
    now=int(time.time()*1000) if now is None else now
    agent=service.client.agent
    waiting=[]
    service.client.cleanup_blocked=()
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
                modified=agent.settings.get("cleanupModified15") is True
                mark(agent,group,"pending")
            # L'enregistrement de la réservation SQLite peut être lent. Vérifier
            # les fichiers après celui-ci, sans bloquer les autres transferts.
            blocked=[]
            try:valid=recyclable(agent,folder,group,hours,blocked,modified)
            except (ValueError,OSError,IndexError,KeyError,TypeError,RuntimeError,sqlite3.Error):
                valid=False
            if not valid:
                with agent.lock:mark(agent,group,"retry")
                if blocked:waiting.append((folder,group[0]["output72"],blocked[0]))
                continue
            with agent.lock:
                if (not agent.settings.get("cleanup48",True) or protected(service,folder,group,snapshot)
                        or (modified and agent.settings.get("cleanupModified15") is not True)
                        or any(agent.folder(j)!=folder for j in group)
                        or any(j not in group and j.get("layout")==2 and not j.get("recycled")
                               and agent.folder(j)==folder for j in agent.jobs.values())
                        or identity(folder)!=group[0]["output72"]):
                    mark(agent,group,"retry")
                    continue
                if trash(az.safe_path(folder)) and not folder.exists():
                    mark(agent,group,"done")
                    moved+=1
                elif folder.exists():
                    mark(agent,group,"retry")
                    if not available(folder):waiting.append((folder,group[0]["output72"],folder))
        except (ValueError,OSError,IndexError,KeyError,TypeError,RuntimeError,sqlite3.Error):
            continue
    service.client.cleanup_blocked=tuple(waiting)
    return moved


def synchronize(service,snapshot):
    """Les commandes distantes peuvent seulement allonger la conservation."""
    observe_types(service,snapshot)
    agent=service.client.agent
    with agent.lock:
        for req in getattr(agent,"retention_requests",[]):
            op={"keep":"pin","delay":"snooze"}.get(req.get("value"))
            job=agent.jobs.get(req.get("target"))
            if op and job and job.get("tracked73") and job.get("output72") and not job.get("recycled"):
                control(service,op,job["id"],req["id"],snapshot)
            agent.retention_ack=getattr(agent,"retention_ack",set())|{req["id"]}
        if hasattr(service,"cleanup_list"):
            for group in service.cleanup_list(snapshot):
                at=0 if group["pinned"] else group["deadline"] or 0
                for jid in group["ids"]:
                    job=agent.jobs[jid]
                    if not job.get("managed731") and not job.get("cleanupAt"):continue
                    if not job.get("recycled") and job.get("cleanupAt")!=at:
                        agent.update(job,cleanupAt=at)


def review(service):
    if service.demo:return
    client=service.client
    agent=client.agent
    now=int(time.time()*1000)
    with service.lock:
        client.cleanup_blocked=()
        with agent.lock:
            needed=getattr(agent,"retention_requests",None) or any(
                j.get("tracked73") and j.get("output72") and not j.get("recycled")
                and (j.get("managed731") or j.get("cleanupAt")) for j in agent.jobs.values())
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
