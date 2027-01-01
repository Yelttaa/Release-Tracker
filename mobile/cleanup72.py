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
        windows.require(op in ("cleanup-list","pin","unpin","snooze","clean"))
        if self.demo:return {"jobs":[]}
        with self.lock:
            snapshot=self.client.load()
            if op!="cleanup-list":control(self,op,jid,snapshot=snapshot)
            return {"jobs":self.cleanup_list(snapshot)}

    def cleanup_list(self,snapshot):
        if self.demo:return []
        agent=self.client.agent
        with agent.lock:
            jobs=[deepcopy(j) for j in agent.jobs.values() if member(j) or j.get("recycled") and j.get("output72")]
        groups={}
        for job in jobs:
            # Le même nom peut être réutilisé après passage en Corbeille. Ne pas
            # masquer l’échéance ni les commandes de la nouvelle copie active.
            past=tuple(job["output72"]) if job.get("recycled") else None
            try:groups.setdefault((agent.folder(job),past),[]).append(job)
            except (OSError,ValueError,KeyError):continue
        results=[]
        for (folder,_),batch in groups.items():
            group=[j for j in batch if j.get("tracked73") and j.get("output72")]
            if not group:continue
            j=group[0]
            try:reason,at=plan(self,folder,batch,snapshot)
            except (ValueError,OSError,KeyError):reason,at="unverified",0
            results.append(dict(id=j["id"],ids=[k["id"] for k in group],name=folder.name,at=j.get("completedAt",0),
                pinned=any(k.get("pinned72") for k in group),recycled=j.get("recycledAt72"),
                deadline=at or None,cleanupStatus=reason,cleanupManaged=managed(group)))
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
    """Tester la possibilité de déplacer un objet, sans le modifier."""
    if os.name!="nt":return True  # Les autres plateformes ne déplacent rien.
    import ctypes
    from ctypes import wintypes as w
    kernel=ctypes.windll.kernel32
    acquire=kernel.CreateFileW
    acquire.argtypes=(w.LPCWSTR,w.DWORD,w.DWORD,w.LPVOID,w.DWORD,w.DWORD,w.HANDLE)
    acquire.restype=w.HANDLE
    # DELETE sans FILE_FLAG_DELETE_ON_CLOSE ne supprime rien. Partager aussi
    # lecture, écriture et suppression : un observateur de l'Explorateur qui
    # autorise le déplacement ne constitue pas un verrou.
    handle=acquire(str(path),0x10000,7,None,3,0x02200000,None)
    if handle in (None,ctypes.c_void_p(-1).value):
        error=kernel.GetLastError()
        if error in (32,33):return False
        raise ctypes.WinError(error)
    return bool(kernel.CloseHandle(w.HANDLE(handle)))


def inventory(folder,check_use=False,blocked=None,*,issues=None):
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
                if len(entries_seen)>=az.COUNT*3:return None
                if name=="manifest.json" or name.endswith((".crx",".xpi")):
                    if issues is not None:issues.append("extension")
                    return None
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


def remember(agent,job,entries=None):
    """Marquer seulement les nouvelles sorties après contrôle du transfert."""
    if (protected_transfer(agent,job) or job.get("command",{}).get("file","").casefold()=="manifest.json"
            or any(Path(path).name.casefold()=="manifest.json" or path.casefold().endswith((".crx",".xpi"))
                   for path,_ in entries or ())):
        job.update(browserExtension72=True,cleanupAt=0,cleanupStatus="extension",cleanupManaged=False)
        return
    if job.get("location71") or job.get("retained") or job["command"].get("zipOnly"):
        job.update(cleanupAt=0,cleanupStatus="location",cleanupManaged=False)
        return
    if (job.get("tracked73") is True and job.get("layout")==2
            and job.get("naming")==71 and not job.get("retained") and not job.get("recycled")
            and job.get("verified") and job.get("completedAt") and
            (job.get("extracted") and job.get("proof") or job.get("fileHash"))):
        try:job["output72"]=identity(agent.folder(job))
        except (ValueError,OSError):job.pop("output72",None)
        if not job.get("output72"):job.update(cleanupStatus="unverified",cleanupManaged=False,cleanupAt=0)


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
        # completedAt est écrit après vérification et éventuelle extraction.
        # L'Explorateur est un effet facultatif, jamais une condition du délai.
        return max(at+duration,job.get("snooze72",0))


def delay(snapshot,row):
    return (row.get("downloads73") or {}).get("cleanupHours",
        (snapshot.get("prefs",{}).get("downloads73") or {}).get("cleanupHours",0))


def member(job):
    # Un frère en cours réserve le dossier, une annulation sans sortie ne le fait pas.
    return (job.get("layout")==2 and not job.get("recycled")
            and (job.get("state") not in ("cancelled","error") or job.get("output72")))


def same_folder(agent,job,folder):
    if not member(job) or job.get("location71"):return False
    if (agent.root/"files"/("_Archives" if job.get("archived71") else ""))!=folder.parent:return False
    try:return (folder.parent/agent.title(job))==folder
    except (ValueError,KeyError,TypeError):return job.get("output72")==identity(folder)


def control(service,op,jid,receipt_id=None,snapshot=None,requested_at=None):
    agent=service.client.agent
    if op=="snooze" and snapshot is None:snapshot=service.client.load()
    with agent.lock:
        job=agent.jobs[jid]
        windows.require(job.get("tracked73"))
        windows.require(job.get("output72") and not job.get("recycling72") and not job.get("recycled"))
        windows.require(op in ("pin","unpin","snooze","clean"))
        folder=agent.folder(job)
        now=int(time.time()*1000)
        group=[j for j in agent.jobs.values() if same_folder(agent,j,folder)]
        windows.require(job in group and not any(j.get("recycling72") for j in group))
        if op=="clean":
            windows.require(managed(group) and not any(j.get("pinned72") for j in group))
            if receipt_id:
                windows.require(type(requested_at) is int and all(0<j.get("completedAt",0)<=requested_at for j in group))
        changed=False
        for j in group:
            prior=j.get("retentionReceipts72",[])
            if receipt_id and receipt_id in prior:continue
            fields={"retentionReceipts72":[*prior[-39:],receipt_id]} if receipt_id else {}
            if op=="snooze":
                fields["snooze72"]=max(now,j.get("snooze72",0),
                    deadline(j,job_hours(snapshot,j)) or 0)+86400000
                fields["cleanNow736"]=False
            elif op=="clean":
                # L'ordre ne change ni les préférences ni les protections.
                fields["cleanNow736"]=not j.get("pinned72")
            else:
                fields.update(pinned72=op=="pin",cleanNow736=False)
            agent.update(j,**fields)
            changed=True
    if not changed:return
    if not receipt_id:service.client.urgent_cleanup=True
    service.client.cleanup_at=0
    if hasattr(service.client,"recheck"):service.client.recheck.set()
    if hasattr(service.client,"wake"):service.client.wake.set()


def temporary_type(row):
    # « Non classé » est un type explicite du relais. Une fiche absente ou
    # incomplète ne vaut jamais autorisation.
    # La catégorie décrit le dépôt. Le reçu et le chemin prouvent que la
    # sortie est temporaire, y compris pour un outil ou un logiciel Windows.
    return (row and row.get("active") and row.get("repoType") in ("mod","unknown","windows","tools","other")
            and not row.get("repoTypeConflict") and not browser_extension(row)
            and row.get("approved") is not False
            and (not row.get("downloadOnly") or row.get("approved") is True))


def job_hours(snapshot,job):
    row=next((r for r in snapshot["repos"] if r["repo"].lower()==job["command"]["repo"]),None)
    if temporary_type(row):return delay(snapshot,row)
    return 0


def protected_path(agent,folder):
    paths=[*getattr(agent,"protected_paths73",()),*agent.settings.get("installations",{}).values()]
    for references in agent.settings.get("references71",{}).values():
        paths.extend(ref[1] for ref in references)
    return any(folder.is_relative_to(Path(p)) or Path(p).is_relative_to(folder) for p in paths if p)


def managed(group):
    return all(j.get("managed731") is True and j.get("tracked73") is True and j.get("output72")
               and j.get("verified") and not j.get("retained") and not j.get("location71")
               and j["state"]=="done" and not j["command"].get("zipOnly") for j in group)


def protection(service,folder,group,snapshot):
    agent=service.client.agent
    ids={j["id"] for j in group}
    if any(req.get("target") in ids and req.get("id") not in getattr(agent,"retention_ack",set())
           for req in getattr(agent,"retention_requests",[])):return "pending"
    # Une demande arrivée sur le téléphone après le dernier poll est prioritaire.
    if any(req.get("target") in ids and req.get("value") in ("keep","delay")
           for req in snapshot.get("retention72") or ()):return "pending"
    if any(j.get("state") not in windows.END for j in group):return "pending"
    if protected_path(agent,folder):return "associated"
    cmd=group[0]["command"]
    repo=cmd["repo"]
    if repo in agent.settings.get("installations",{}):return "associated"
    row=next((r for r in snapshot["repos"] if r["repo"].lower()==repo),None)
    if any(protected_transfer(agent,j) for j in group) or (row and excluded(service,row)):return "extension"
    if not temporary_type(row):return "source"
    if row.get("downloadOnly"):
        # Le droit de télécharger ne donne aucun droit sur un autre chemin.
        # Exiger la même identité GitHub, validée par ce PC, pour tout le lot.
        pin=agent.automatic.get(repo)
        if (not pin or repo in agent.pending_trust or pin[0] not in ("pc",agent.settings.get("trusted71"))
                or not pin[0] or not pin[1] or any(j["command"].get("publicId")!=pin[1] for j in group)):
            return "source"
    if any(j.get("pinned72") for j in group):return "pinned"
    if any(j.get("location71") for j in group) or folder.parent not in (
            agent.root/"files",agent.root/"files"/"_Archives"):return "location"
    if not managed(group):return "unverified"
    if any(c.get("target") in ids or c.get("target")==cmd["release"] for c in snapshot.get("commands",[])):return "pending"
    return None


def protected(service,folder,group,snapshot):
    return bool(protection(service,folder,group,snapshot))


def plan(service,folder,group,snapshot):
    if any(j.get("recycled") for j in group):return "recycled",0
    if any(j.get("recycling72") for j in group):return "uncertain",0
    if not service.client.agent.settings.get("cleanup48",True):return "disabled",0
    reason=protection(service,folder,group,snapshot)
    if reason:return reason,0
    hours=job_hours(snapshot,group[0])
    if not duration_ms(hours):return "disabled",0
    if not folder.is_dir():return "missing",0
    if not receipt_matches(folder,group):return "unverified",0
    limits=[deadline(j,hours) for j in group]
    if not all(limits):
        # Une ancienne commande « téléchargement uniquement » a pu recevoir
        # un zéro artificiel. Ne jamais le réinterpréter automatiquement.
        if not all(j.get("completedAt") and j["command"].get("publicId") and
                   (j["command"].get("downloads73") or {}).get("cleanupHours")==0 for j in group):
            return "disabled",0
        default="manual"
        at=0
    else:
        at=max(limits)
        default="scheduled"
    if all(j.get("cleanNow736") for j in group):
        status=group[0].get("cleanupStatus")
        return (status if status in ("locked","failed","unavailable") else "pending"),0
    status=group[0].get("cleanupStatus")
    # Une vérification anticipée peut avoir temporairement ramené cleanupAt
    # à zéro. Recalculer le délai ne vérifie pas le contenu du dossier.
    if status in ("personal","modified","extension","unverified"):return status,at
    if group[0].get("cleanupAt")==at and status in ("locked","failed","unavailable"):return status,at
    return default,at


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


def verify_content(agent,folder,group,hours,blocked,*,checked=None):
    """Accepter un sous-ensemble des fichiers reçus, jamais des données ajoutées."""
    if not receipt_matches(folder,group):return "unverified"
    issues=[]
    before=inventory(folder,check_use=True,blocked=blocked,issues=issues)
    if before is None:
        return "locked" if blocked else issues[0] if issues else "unverified"
    if hours!=0.25:
        if not intact(agent,folder,group):return "modified"
    elif any(stat.S_ISREG(info[0]) for info in before.values()):
        j=group[0]
        if j.get("extracted"):
            with agent.lock:
                row=agent.db.execute("SELECT entries FROM contents736 WHERE id=?",(j["id"],)).fetchone()
            if row:
                original=json.loads(row[0])
                if az.manifest(original)!=j["proof"]:return "unverified"
                expected=dict(original)
                current=[]
                az.fingerprint(folder,entries=current)
                for path,digest in current:
                    if path not in expected:return "personal"
                    if expected[path]!=digest:return "modified"
            elif not agent.valid_folder(j):
                # Les anciennes versions ne conservaient qu'une empreinte globale.
                return "unverified"
        else:
            allowed={j["command"]["file"]:j for j in group}
            for path,info in before.items():
                name=Path(path).relative_to(folder).as_posix()
                if name not in allowed or not stat.S_ISREG(info[0]):return "personal"
                if not agent.valid_file(allowed[name]):return "modified"
    if checked is not None:checked.update(before)
    elif inventory(folder,check_use=True,blocked=blocked)!=before:
        return "locked" if blocked else "modified"
    return None


def report(agent,group,status,at=None):
    with agent.lock:
        for j in group:
            fields={"cleanupStatus":status,"cleanupManaged":bool(managed(group))}
            if at is not None:fields["cleanupAt"]=at
            if any(j.get(k)!=v for k,v in fields.items()):agent.update(j,**fields)


def mark(agent,jobs,stage):
    # Un arrêt après le déplacement ne doit jamais provoquer de seconde
    # suppression. Les dossiers dont le résultat est incertain restent gelés.
    prepared=[]
    for job in jobs:
        updated=dict(job,recycling72=stage=="pending")
        if stage=="done":
            updated.pop("cleanupAt",None)
            updated.update(recycled=True,seq=job["seq"]+1,recycledAt72=int(time.time()*1000),
                           cleanupStatus="recycled",cleanupManaged=False,cleanNow736=False)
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
    """Décision locale, même pour une commande demandée depuis le téléphone."""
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
        if not member(job) or job.get("location71"):continue
        try:candidates.setdefault(agent.folder(job),[]).append(job)
        except (ValueError,OSError,KeyError):continue
    for folder,group in candidates.items():
        try:
            def changed():
                return (not agent.settings.get("cleanup48",True) or protected(service,folder,group,snapshot)
                        or any(j.get("recycled") or agent.folder(j)!=folder for j in group)
                        or any(j not in group and same_folder(agent,j,folder) for j in agent.jobs.values())
                        or identity(folder)!=group[0]["output72"])
            with agent.lock:
                status,at=plan(service,folder,group,snapshot)
                manual=all(j.get("cleanNow736") for j in group)
                if not manual and not (at and at<=now):continue
                if manual and (status not in ("pending","locked","failed","unavailable") or changed()):
                    for j in group:agent.update(j,cleanNow736=False)
                    continue
                if changed() or any(j.get("recycling72") for j in group):continue
                hours=job_hours(snapshot,group[0])
                if not manual and not all(deadline(j,hours) and deadline(j,hours)<=now for j in group):continue
                mark(agent,group,"pending")
            blocked=[]
            checked={}
            try:
                reason=verify_content(agent,folder,group,hours,blocked,checked=checked)
            except (ValueError,OSError,IndexError,KeyError,TypeError,RuntimeError,sqlite3.Error) as exc:
                reason="locked" if getattr(exc,"winerror",None) in (32,33) else "failed"
            with agent.lock:
                if not reason:
                    try:
                        if changed():reason="unverified"
                        elif inventory(folder,check_use=True,blocked=blocked)!=checked:
                            reason="locked" if blocked else "modified"
                    except OSError as exc:reason="locked" if getattr(exc,"winerror",None) in (32,33) else "failed"
                    except (ValueError,KeyError):reason="unverified"
                if not reason:
                    if trash(az.safe_path(folder)) and not folder.exists():
                        mark(agent,group,"done")
                        moved+=1
                        continue
                    if not folder.exists():
                        report(agent,group,"uncertain")
                        continue
                    if not available(folder):
                        reason="locked"
                        blocked.append(folder)
                    else:reason="unavailable"
                mark(agent,group,"retry")
                if blocked:waiting.append((folder,group[0]["output72"],blocked[0]))
                if manual and reason not in ("locked","failed","unavailable"):
                    for j in group:agent.update(j,cleanNow736=False)
                report(agent,group,reason)
        except (ValueError,OSError,IndexError,KeyError,TypeError,RuntimeError,sqlite3.Error):
            # Après une interruption au moment du déplacement, ne pas rejouer.
            try:report(agent,group,"uncertain" if any(j.get("recycling72") for j in group) else "failed")
            except (OSError,ValueError,sqlite3.Error):pass
    service.client.cleanup_blocked=tuple(waiting)
    return moved


def synchronize(service,snapshot):
    """Enregistrer les décisions du propriétaire avant le contrôle des dossiers."""
    observe_types(service,snapshot)
    agent=service.client.agent
    with agent.lock:
        for req in getattr(agent,"retention_requests",[]):
            op={"keep":"pin","delay":"snooze","clean":"clean"}.get(req.get("value"))
            job=agent.jobs.get(req.get("target"))
            if op=="clean" and (not job or not managed([job]) or req.get("release")!=job["command"]["release"]
                    or not job.get("completedAt") or req.get("completion")!=job["completedAt"]):
                op=None
            if (op and job and job.get("tracked73") and job.get("output72")
                    and not job.get("recycled") and not job.get("recycling72")):
                try:control(service,op,job["id"],req["id"],snapshot,req.get("at"))
                except (ValueError,OSError,KeyError):
                    # Un reçu obsolète ou un volume indisponible ne doit pas
                    # bloquer les autres lots. Ne pas perdre une protection.
                    if op!="clean":continue
            agent.retention_ack=getattr(agent,"retention_ack",set())|{req["id"]}
        if hasattr(service,"cleanup_list"):
            for group in service.cleanup_list(snapshot):
                for jid in group["ids"]:
                    job=agent.jobs[jid]
                    if job.get("recycled") or job.get("state")!="done" or not job.get("verified"):continue
                    if not job.get("managed731") and not job.get("cleanupAt"):continue
                    values=dict(cleanupAt=group["deadline"] or 0,cleanupStatus=group["cleanupStatus"],
                                cleanupManaged=bool(group["cleanupManaged"]))
                    if any(job.get(k)!=v for k,v in values.items()):agent.update(job,**values)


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
            requested=any(j.get("cleanNow736") and not j.get("recycled") for j in agent.jobs.values())
        if requested or (due and min(due)<=now):
            sweep(service,snapshot,now)
            with agent.lock:
                due=[limit for job in agent.jobs.values() if (limit:=deadline(job,job_hours(snapshot,job)))]
        future=[t for t in due if t>now]
        if future:client.cleanup_at=min(client.cleanup_at,min(future))
        with agent.lock:
            if any(not j.get("recycled") and j.get("cleanupStatus") in ("locked","failed","unavailable","pending")
                   for j in agent.jobs.values()):
                client.cleanup_at=min(client.cleanup_at,now+30000)
        if getattr(agent,"dirty",None) and hasattr(client,"wake"):client.wake.set()
