"""Client V7 indépendant. Aucun accès aux répertoires, profils et processus Windows de la V6."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit, quote
from urllib.request import build_opener, HTTPRedirectHandler, Request
import uuid
from transfer7 import receive, windows_reader, unpack_native

HERE = Path(__file__).resolve().parent
ROOT = HERE / ".local" / "pc"
sys.path.insert(0, str(HERE.parent))
import archives65 as archive

HOSTS = {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}
IDENT = re.compile(r"[a-z0-9][a-z0-9-]{0,38}/[a-z0-9_][a-z0-9_.-]{0,99}")
ORDER = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")
END = {"error", "cancelled", "done"}


def mode_limit73(*values):
    """Un transfert en cours ne gagne jamais de droits après sa mise en file."""
    if not all(x in ("auto","assisted","manual") for x in values) or "manual" in values:return "manual"
    return "assisted" if "assisted" in values else "auto"


def restrict73(command,result,*,extracting=False):
    prefs=command.get("install72") or {}
    if not command.get("auto72") or prefs.get("smartInstall") is not True:return False
    before=prefs.get("modeLimit73","auto")
    limit=mode_limit73(before,result.get("modeLimit73","auto"),
                       (result.get("restrictions73") or {}).get(command.get("id"),"auto"))
    if limit=="auto":return False
    retain=limit=="manual" and not extracting and asset_format(command["file"]) in ARCHIVES
    if before==limit and prefs.get("autoInstall") is False and (not retain or command.get("zipOnly")):return False
    prefs.update(modeLimit73=limit,autoInstall=False)
    if retain:command.update(zipOnly=True,keepZip=True)
    return True


def require(ok):
    if not ok:
        raise ValueError("Donnée non autorisée")


ARCHIVES={"zip","rar","7z"}


def asset_format(name):
    require(isinstance(name,str) and re.fullmatch(
        r"[a-z0-9_+()-][a-z0-9_.+() -]{0,134}\.(asi|dll|zip|rar|7z|ini|json|xml|luau|lua|pak|txt)",name,re.ASCII|re.I))
    require(not re.fullmatch(r"(?:sha(?:1|256|512)(?:sums?)?|checksums?|md5sums?|readme|license|changelog)(?:[-_.].*)?\.txt",
                             name,re.ASCII|re.I))
    return archive.component(name).rsplit(".",1)[-1].lower()


def protect(value, decrypt=False):
    """DPAPI dans la session Windows courante, sans interface interactive."""
    from ctypes import wintypes as w

    class Blob(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("data", ctypes.c_void_p)]

    buf = ctypes.create_string_buffer(value)
    source = Blob(len(value), ctypes.addressof(buf))
    dest = Blob()
    func = ctypes.windll.crypt32.CryptUnprotectData if decrypt else ctypes.windll.crypt32.CryptProtectData
    if not func(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(dest)):
        raise OSError("Protection Windows indisponible")
    try:
        return ctypes.string_at(dest.data, dest.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dest.data))


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class AssetRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urlsplit(newurl)
        require(parsed.scheme == "https" and parsed.netloc in HOSTS)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def trusted_origin(url):
    parsed = urlsplit(url)
    require(parsed.scheme == "https" and parsed.hostname and parsed.netloc == parsed.hostname
            and not parsed.path and not parsed.query and not parsed.fragment)
    return url


def validate_repo(repo):
    require(IDENT.fullmatch(repo))
    return repo


class Transport:
    def __init__(self, origin, credential):
        self.origin = trusted_origin(origin)
        self.credential = credential

    def send(self, **body):
        data = dict(body, stamp=time.time_ns() // 1000000, nonce=str(uuid.uuid4()))
        req = Request(self.origin + "/api/pc", data=json.dumps(data).encode(), headers={
            "Content-Type": "application/json", "User-Agent": "Release-Tracker-Mobile",
            "Authorization": "Bearer " + self.credential})
        with build_opener(NoRedirect()).open(req, timeout=12) as response:
            return json.loads(response.read(8 * 1024 * 1024))

    def public_id(self,name):
        url="https://api.github.com/repos/"+validate_repo(name)
        req=Request(url,headers={"User-Agent":"Release-Tracker-Mobile","Accept":"application/vnd.github+json"})
        with build_opener(NoRedirect()).open(req,timeout=10) as stream:
            require(stream.status==200 and stream.geturl()==url)
            data=json.loads(stream.read(256000))
        require(data.get("private") is False and data.get("disabled") is False and data.get("visibility")=="public")
        full=data["full_name"]
        require(type(data["id"]) is int and data["id"]>0 and isinstance(full,str) and full.isascii()
                and full.lower()==name and data["html_url"]=="https://github.com/"+full)
        return data["id"]

    def resolve(self, c):
        # Vérifier la publication auprès de GitHub. Le serveur ne fournit jamais d’URL à lancer.
        repo, tag = validate_repo(c["repo"]), c["tag"]
        require(re.fullmatch(r"[\w.+-]{1,90}", tag, re.ASCII) and tag not in (".", ".."))
        rid = c["release"].removeprefix("gh-")
        require(rid.isdecimal() and len(rid) < 20)
        url = "https://api.github.com/repos/" + repo + "/releases/" + rid
        with build_opener(NoRedirect()).open(Request(url, headers={"User-Agent": "Release-Tracker-Mobile"}), timeout=12) as stream:
            meta = json.loads(stream.read(2097152))
        require("gh-" + str(meta["id"]) == c["release"] and meta["tag_name"] == tag and not meta["draft"])
        if c["kind"] == "open":
            return "https://github.com/" + repo + "/releases/tag/" + tag
        asset_format(c["file"])
        asset = next(a for a in meta["assets"] if a["id"] == c["asset"])
        require(asset.get("state","uploaded")=="uploaded")
        require(asset["name"] == c["file"] and asset["size"] == c["total"])
        digest = asset.get("digest")
        if digest:
            require(re.fullmatch("sha256:[0-9a-f]{64}", digest))
        # Reprendre la casse du nom public uniquement si le dépôt est bien le même.
        published = urlsplit(meta.get("html_url") or "").path.split("/")
        if len(published) >= 3 and "/".join(published[1:3]).lower() == repo:
            repo = "/".join(published[1:3])
        return "https://github.com/" + repo + "/releases/download/" + tag + "/" + quote(c["file"],safe=".+-"), digest

    def stream(self, url, offset=0):
        require(urlsplit(url).netloc == "github.com" and urlsplit(url).scheme == "https")
        headers = {"User-Agent": "Release-Tracker-Mobile"}
        if offset:
            require(isinstance(offset, int) and 0 < offset < 1073741824)
            headers["Range"] = f"bytes={offset}-"
        req = Request(url, headers=headers)
        return build_opener(AssetRedirect()).open(req, timeout=20)


class Cancelled(Exception):
    pass


class Agent:
    def __init__(self, root, api, approved, delete=True, can_open=False, settings=None):
        self.settings=settings if settings is not None else {}
        self.root = archive.safe_path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.api, self.delete, self.can_open = api, delete, can_open
        self.paired=[]
        self.automatic={}
        self.trusted_smart=set()
        self.revision71=None
        self.approved = {validate_repo(r["repo"].lower()):dict(r) for r in approved}
        self.db = sqlite3.connect(archive.safe_path(root / "jobs.sqlite"), check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS operations (id TEXT PRIMARY KEY, accepted INT, job TEXT)")
        self.db.execute("CREATE TABLE IF NOT EXISTS sources (name TEXT PRIMARY KEY, star INT, active INT)")
        self.lock = threading.RLock()
        self.workers = {}
        self.bandwidth_lock=threading.Lock()
        self.next_block=0
        self.jobs, self.ack, self.sync_at = {}, None, 0
        self.translations = {}
        self.dirty = set()
        for key, raw in self.db.execute("SELECT id,job FROM operations WHERE job IS NOT NULL"):
            job = self.jobs[key] = json.loads(raw)
            if job["state"] not in END:
                job["started"] = False
                if job.get("fileHash") and self.valid_file(job):
                    self.update(job,state="done",verified=True,extracted=False,removed=False,count=0)
                elif job.get("proof") and self.valid_folder(job):
                    self.update(job, state="done", extracted=True, verified=True)
                else:
                    self.update(job, state="error", speed=0)
            self.dirty.add(key)

    @staticmethod
    def file_hash(path):
        with path.open("rb") as f:
            return hashlib.file_digest(f, "sha256").hexdigest()

    @staticmethod
    def title(job):
        cmd = job["command"]
        name = validate_repo(cmd["repo"]).split("/")[1]
        name = job.get("display_name", name)
        require(name.isascii() and name.lower() == cmd["repo"].split("/")[1])
        tag = cmd["tag"]
        require(re.fullmatch(r"[\w.+-]{1,90}", tag, re.ASCII) and tag not in (".", ".."))
        index = job.get("copy", 1)
        require(type(index) is int and 1 <= index <= 1000)
        suffix = "" if index == 1 else f" ({index})"
        if job.get("naming")==71:
            # Préserver le tag, même si le nom du dépôt doit être abrégé.
            if tag.endswith("."):tag+="_"
            limit=140-len(tag)-len(suffix)-3
            if len(name)>limit:name=name[:limit-11]+"-"+hashlib.sha256(name.encode()).hexdigest()[:10]
            if archive.DEVICE.fullmatch(name):name="RT-"+name[:limit-3]
            return archive.component(f"{name} - {tag}{suffix}")
        # Ancienne convention pour les dossiers créés avant la V7.1.
        def compact(value):
            if len(value) > 54:
                value = value[:42] + "-" + hashlib.sha256(value.encode()).hexdigest()[:10]
            return archive.slug(value)
        return archive.component(f"{compact(name)} - {compact(tag)}{suffix}")

    def download_root(self, key):
        # Aucune destination du PC n’est acceptée depuis une commande réseau.
        target=archive.safe_path(Path(self.settings["locations71"][key]))
        require(target.name=="ReleaseTracker" and target.parent.is_dir())
        for forbidden in (self.root,HERE,*self.settings.get("installations",{}).values()):
            base=Path(forbidden).resolve()
            require(not target.is_relative_to(base) and not base.is_relative_to(target))
        return target

    def folder(self, job):
        require(ORDER.fullmatch(job["id"]))
        if job.get("layout") == 2:
            base=self.download_root(job["location71"]) if job.get("location71") else self.root / "files"
            if job.get("archived71"):base=base/"_Archives"
            return archive.safe_path(base / self.title(job))
        return archive.safe_path(self.root / "files" / job["id"] / "contenu")

    def assign_title(self, job):
        c=job["command"]
        fmt=asset_format(c["file"])
        if fmt not in ARCHIVES and not c.get("repeat"):
            for other in self.jobs.values():
                oc=other["command"]
                if (other.get("layout")==2 and other["state"] not in ("cancelled","error")
                    and not other.get("recycled") and not other.get("recycling72")
                    and other["id"]!=job["id"] and oc["repo"]==c["repo"] and oc["release"]==c["release"]
                    and oc["tag"]==c["tag"] and asset_format(oc["file"]) not in ARCHIVES
                    and other.get("location71")==job.get("location71") and other.get("copy")==1
                    and oc["file"].casefold()!=c["file"].casefold()):
                    job.update(layout=2,naming=71,copy=1)
                    return
        pending = {self.title(j).casefold() for j in self.jobs.values()
                   if j.get("layout") == 2 and not j.get("recycled") and j["state"] != "cancelled" and j["id"] != job["id"]}
        for number in range(1,1001):
            attempt = dict(job, layout=2, naming=71, copy=number)
            folder = self.folder(attempt)
            if folder.name.casefold() in pending or folder.exists():
                continue
            if not (folder.parent / (folder.name + "." + fmt)).exists():
                job.update(layout=2, naming=71, copy=number)
                return
        raise ValueError("Aucun nom disponible")

    def valid_folder(self, job):
        try:
            path = self.folder(job)
            return path.is_dir() and archive.fingerprint(path) == job.get("proof")
        except (ValueError, OSError):
            return False

    def valid_file(self,job):
        try:
            name=job["command"]["file"]
            require(asset_format(name) not in ARCHIVES)
            path=archive.safe_path(self.folder(job)/name)
            stamp=archive.stamp(path)
            return (stamp[2]==job["command"]["total"] and self.file_hash(path)==job.get("fileHash")
                    and archive.stamp(path)==stamp)
        except (ValueError,OSError):
            return False

    def checked_destination(self, job):
        require(self.can_open and job["state"] == "done" and job["verified"] and not job.get("recycled") and not job.get("recycling72"))
        require((job["command"]["repo"] in self.approved or job["command"]["repo"] in self.automatic) and ORDER.fullmatch(job["id"]))
        fmt=asset_format(job["command"]["file"])
        if fmt not in ARCHIVES:
            require(self.valid_file(job))
            return str(self.folder(job))
        if job["command"].get("zipOnly") or job.get("retained"):
            path = archive.safe_path(self.folder(job).parent / (self.title(job)+"."+fmt))
            require(path.is_file() and self.file_hash(path)==job.get("archiveHash"))
            return str(path.parent)
        require(job.get("extracted") and self.valid_folder(job))
        return str(self.folder(job))

    def show_completed(self, job):
        # Le dossier de sortie est construit sur ce PC, jamais reçu du téléphone.
        os.startfile(self.checked_destination(job))

    def update(self, job, **fields):
        with self.lock:
            job.update(fields)
            if fields.get("state")=="done" and getattr(self,"install_capable72",False):
                from cleanup72 import remember
                remember(self,job)
            job["seq"] += 1
            self.dirty.add(job["id"])
            with self.db:
                self.db.execute("UPDATE operations SET job=? WHERE id=?", (json.dumps(job), job["id"]))

    def accept(self, c):
        ident, op = c["id"], c["kind"]
        require(ORDER.fullmatch(ident))
        prior = self.db.execute("SELECT accepted FROM operations WHERE id=?", (ident,)).fetchone()
        if prior:
            return bool(prior[0])
        require(c["expires"] > time.time()*1000)
        if c["repo"] not in self.approved:
            pin=self.automatic.get(c["repo"])
            require(pin and (pin[0]==self.settings.get("trusted71") or
                             pin[0]=="pc" and c["repo"] in self.trusted_smart) and op!="open")
            if op=="download":c=dict(c,publicId=pin[1])
        require(op in ("download", "pause", "resume", "cancel", "retry", "folder", "open"))
        if op == "download":
            asset_format(c["file"])
            require(type(c["asset"]) is int and c["asset"]>0)
            require(type(c["total"]) is int and 0 < c["total"] <= 1073741824)
            require(not any(j["command"]["release"] == c["release"] and j["command"]["asset"]==c["asset"] and j["state"] != "cancelled"
                            and not (c.get("repeat") is True and j["state"]=="done")
                            for j in self.jobs.values()))
            job = dict(id=ident, command=c, state="queued", bytes=0, seq=1, speed=0)
            location=self.settings.get("selected71",{}).get(c["repo"])
            if location:job["location71"]=location
            self.assign_title(job)
            with self.db:
                self.db.execute("INSERT INTO operations VALUES(?,1,?)", (ident, json.dumps(job)))
            self.jobs[ident] = job
            self.dirty.add(ident)
            return True
        if op != "open":
            # Une commande de suivi doit désigner exactement le transfert autorisé sur ce PC.
            j = self.jobs[c["target"]]
            require(j["command"]["repo"] == c["repo"] and j["command"]["release"] == c.get("release"))
        if op in ("open", "folder"):
            require(self.can_open)
            if op == "folder":
                destination = self.checked_destination(j)
            else:
                destination = self.api.resolve(c)
            # Ne jamais rejouer un lancement après une interruption.
            with self.db:
                self.db.execute("INSERT INTO operations VALUES(?,0,NULL)", (ident,))
            os.startfile(destination)
            with self.db:
                self.db.execute("UPDATE operations SET accepted=1 WHERE id=?", (ident,))
            return True
        if op == "retry":
            require(j["state"] == "error" and (not self.folder(j).exists() or
                    asset_format(j["command"]["file"]) not in ARCHIVES and not self.valid_file(j)))
            self.assign_title(j)
            self.update(j, state="queued", bytes=0, speed=0, verified=False, extraction=0, proof=None, fileHash=None, count=0)
        elif op == "cancel":
            require(j["state"] in ("running", "queued", "paused", "checking"))
            self.update(j, state="cancelled", speed=0)
        elif op == "pause":
            require(j["state"] in ("running", "queued"))
            self.update(j, state="paused", speed=0)
        else:
            require(j["state"] == "paused")
            self.update(j, state="running" if j.get("started") else "queued")
        with self.db:
            self.db.execute("INSERT INTO operations VALUES(?,1,NULL)", (ident,))
        return True

    def run_job(self, j):
        try:
            self.download(j)
        except Cancelled:
            pass
        except Exception:
            with self.lock:
                if j["state"] != "cancelled":
                    self.update(j, state="error", speed=0, started=False)

    def publish_file(self,j,path,digest,tick):
        # Uniquement un dossier neuf ou celui créé pour des fichiers frères de la même publication.
        folder=self.folder(j)
        c=j["command"]
        target=archive.safe_path(folder/c["file"])
        with self.lock:
            tick()
            if folder.exists():
                require(any(t is not j and t["state"]=="done" and t.get("fileHash")
                    and t["command"]["repo"]==c["repo"] and t["command"]["release"]==c["release"]
                    and self.folder(t)==folder and self.valid_file(t) for t in self.jobs.values()))
            else:
                folder.mkdir()
            require(not archive.safe_path(target).exists())
            require(archive.stamp(path)[:2]==j["identity"] and self.file_hash(path)==digest)
            self.update(j,fileHash=digest,completedAt=int(time.time()*1000))
            if os.name=="nt":
                path.rename(target)  # Refuse de remplacer une destination apparue entre-temps.
            else:
                os.link(path,target)
                path.unlink()
            require(self.valid_file(j))
            self.update(j,state="done",verified=True,extracted=False,removed=False,count=0,started=False)

    def download(self, j):
        c = j["command"]
        fmt=asset_format(c["file"])
        individual=fmt not in ARCHIVES
        folder = self.folder(j)
        folder.parent.mkdir(parents=True, exist_ok=True)
        archive.safe_path(folder.parent)
        require(individual or not folder.exists())
        archive.free_space(folder.parent, c["total"])
        if c.get("publicId"):
            pin=self.automatic.get(c["repo"])
            require(pin and (pin[0]==self.settings.get("trusted71") or
                             pin[0]=="pc" and c["repo"] in self.trusted_smart) and pin[1]==c["publicId"])
            require(self.api.public_id(c["repo"])==pin[1])
        url, reference = self.api.resolve(c)
        if j.get("layout") == 2:
            parts = urlsplit(url).path.split("/")
            if len(parts) >= 3 and parts[2].isascii() and "/".join(parts[1:3]).lower() == c["repo"]:
                self.update(j, display_name=parts[2])
                folder = self.folder(j)
                require(individual or not folder.exists())
        path = archive.safe_path(folder.parent / ((".rt-"+secrets.token_hex(16)+".part") if individual
                                                   else self.title(j)+"."+fmt))
        def tick():
            while j["state"] == "paused":
                time.sleep(.1)
            if j["state"] == "cancelled":
                raise Cancelled()

        def record(received, speed):
            self.update(j, bytes=received, speed=speed)

        def remember(target):
            self.update(j, partial=target.name, identity=archive.stamp(target)[:2])

        streamed=[]
        received = receive(self.api, url, reference, c["total"], path, tick, record, remember,
                           lambda size:self.throttle(size,tick),streamed)
        while True:
            tick()
            with self.lock:
                if j["state"] == "running":
                    self.update(j, bytes=received, speed=0, state="checking")
                    break
        require(archive.stamp(path)[:2]==j["identity"])
        if os.name=="nt":
            Path(str(path)+":Zone.Identifier").write_text("[ZoneTransfer]\nZoneId=3\n")
        original = archive.stamp(path)
        digest = self.file_hash(path)
        require(streamed==[digest] and original[:2]==j["identity"] and original[2]==c["total"])
        require(not reference or "sha256:" + digest == reference)
        if getattr(self,"install_capable72",False) and reference:
            self.update(j,githubSha256=digest)
        policy=dict(self.settings.get("archive71",{}).get(c["repo"],{}))
        if getattr(self,"install_capable72",False) and isinstance(c.get("install72"),dict):
            if c.get("openFolder") is False:policy["open"]=False
            if c.get("keepOld") is False:policy.setdefault("keepVersions",False)
            if c.get("keepZip") or c["install72"].get("deleteZip") is False:policy["keepZip"]=True
        if individual:
            self.publish_file(j,path,digest,tick)
            return self.open_result(j,policy)
        native=windows_reader(fmt) if fmt!="zip" else None
        retained=fmt!="zip" and native is None
        if fmt=="zip":
            archive.inspect(path,tick)
        elif not retained and c.get("zipOnly"):
            unpack_native(native,path,fmt,None,tick,lambda n:None,None)
        with self.lock:
            tick()
            keep_archive=c.get("zipOnly") or retained
            if not keep_archive:
                self.update(j, verified=True, state="extracting", extraction=0)
        if keep_archive:
            require(archive.stamp(path)==original and self.file_hash(path)==digest and archive.stamp(path)==original)
            with self.lock:
                tick()
                self.update(j,state="done",verified=True,extracted=False,removed=False,count=0,started=False,
                            archiveHash=digest,retained=retained,completedAt=int(time.time()*1000))
            return self.open_result(j,policy)

        # L'unique dossier d'une archive peut être la destination elle-même.
        layout=bool(getattr(self,"install_capable72",False) and (c.get("install72") or {}).get("smartInstall") is True)
        meter = dict(integrity="CRC et SHA-256" if reference else "CRC vérifié",preserveLayout=layout)

        def progress():
            tick()
            percent = int(100 * meter.get("unpacked", 0) / max(meter.get("expanded", 0), 1))
            if percent > j.get("extraction", 0):
                self.update(j, extraction=percent)

        def prepare(target, proof, count, sha):
            self.update(j, proof=proof, count=count)

        if native is None:
            proof, count = archive.extract(self, path, digest, folder, meter, progress, prepare)
        else:
            def confirm(proof,count):
                require(archive.stamp(path)==original and self.file_hash(path)==digest)
                prepare(folder,proof,count,digest)
            def native_progress(seen):
                # La taille décompressée totale n’est connue qu’à la fin du flux.
                if seen>=meter.get("next",0):
                    meter["next"]=seen+1048576
                    self.update(j,unpacked=seen)
            proof,count=unpack_native(native,path,fmt,folder,tick,native_progress,confirm,
                                      **({"preserve_layout":True} if layout else {}))
        require(archive.fingerprint(folder) == proof)
        removed = False
        if (self.delete and not policy.get("keepZip",c.get("keepZip")) and j.get("identity") == original[:2] and archive.stamp(path) == original
                and self.file_hash(path) == digest and archive.stamp(path) == original):
            try:
                path.unlink()
                removed = True
            except OSError:
                pass
        self.update(j, state="done", count=count, extracted=True, removed=removed, archiveHash=digest, extraction=100, started=False,
                    completedAt=int(time.time()*1000), extractedPath=str(folder))
        if not policy.get("keepVersions",self.settings.get("keep_versions",True)):
            self.archive_previous(j)
        self.open_result(j,policy)

    def throttle(self,size,tick):
        limit=self.settings.get("bandwidth",0)
        if not limit:return
        with self.bandwidth_lock:
            self.next_block=max(time.monotonic(),self.next_block)+size/(limit*1048576)
            deadline=self.next_block
        while True:
            tick()
            delay=deadline-time.monotonic()
            if delay<=0:return
            time.sleep(min(.1,delay))

    def archive_previous(self,current):
        # Déplacer uniquement les sorties intactes appartenant à ce profil, jamais un dossier associé.
        from Receiver import compare_versions
        managed=getattr(self,"install_capable72",False)
        if managed:
            import cleanup72
            if cleanup72.protected_transfer(self,current):return
        for j in list(self.jobs.copy().values()):
            if (j is current or j.get("recycled") or j.get("recycling72") or j["state"]!="done" or not j.get("extracted") or j.get("archived71")
                    or j.get("layout")!=2 or j["command"]["repo"]!=current["command"]["repo"]
                    or compare_versions(j["command"]["tag"],current["command"]["tag"])!="Mise à jour disponible"
                    or j.get("completedAt",0)>=current["completedAt"]):continue
            try:
                src=self.folder(j)
                if src.parent!=self.folder(current).parent or not self.valid_folder(j):continue
                if managed and (cleanup72.protected_transfer(self,j) or cleanup72.extension_files(src)):continue
                if any(Path(p).is_relative_to(src) or src.is_relative_to(Path(p)) for p in self.settings.get("installations",{}).values()):continue
                dest=self.folder(dict(j,archived71=True))
                dest.parent.mkdir(exist_ok=True)
                archive.safe_path(dest)
                with self.lock:
                    if dest.exists() or j.get("archived71") or not src.is_dir():continue
                    src.rename(dest)
                    self.update(j,archived71=True,extractedPath=str(dest))
            except (ValueError,OSError,KeyError):
                continue

    def open_result(self,j,policy):
        # Effet unique à la fin du transfert, jamais lors de la relecture du journal.
        if self.can_open and policy.get("open",self.settings.get("open_folder",True)):
            try:
                self.show_completed(j)
            except (OSError, ValueError, NotImplementedError, AttributeError):
                # Si l’Explorateur est indisponible, la commande manuelle reste utilisable.
                pass

    def reconcile_sources(self,result):
        self.paired=[x for x in result.get("paired",[]) if isinstance(x,str) and re.fullmatch(r"[a-f0-9]{64}",x)]
        trusted=self.settings.get("trusted71")
        current={}
        smart=bool(getattr(self,"install_capable72",False) and result.get("smartInstall") is True)
        if trusted in self.paired or smart:
            for r in result["sources"]:
                name=validate_repo(r["repo"])
                if not r["active"] or name in self.approved:continue
                if trusted in self.paired and r.get("addedBy")==trusted:owner=trusted
                elif smart and r.get("addedOnPC") is True and not r.get("addedBy"):owner="pc"
                else:continue
                try:
                    pin=self.automatic.get(name)
                    if pin and pin[0]==owner:current[name]=pin
                    elif len(current)+len(self.approved)<20:current[name]=(owner,self.api.public_id(name))
                except (ValueError,OSError,KeyError,TypeError):
                    continue
        promoted=set(current) if smart else set()
        changed=current!=self.automatic or promoted!=self.trusted_smart
        self.automatic=current
        self.trusted_smart=promoted
        return changed

    def refresh_profile(self, sources):
        import summary7
        self.translations = {}
        for r in sources:
            name = validate_repo(r["repo"])
            with self.lock, self.db:
                self.db.execute("INSERT OR REPLACE INTO sources VALUES (?,?,?)", (name, r["star"], r["active"]))
            if (name not in self.approved and name not in self.automatic) or not r["active"]:
                continue
            # Borner les résumés à chaque passage afin que le client continue de relever les commandes.
            if len(self.translations) >= 2:
                continue
            for pub in r["pending"]:
                try:
                    entry = summary7.summarize(pub)
                except (ValueError, OSError, RuntimeError, KeyError, TypeError):
                    continue
                groups = entry["notes"]
                if len(groups) <= 10 and all(0 < len(s) <= 1300 for g in groups for s in g):
                    self.translations[name] = [entry]

    def poll(self):
        full = time.monotonic() >= self.sync_at
        fields = {"trust71":True}
        if getattr(self,"install_capable72",False):fields.update(install72=True,smart73=True)
        if full:
            catalog={**{name:({"star":False,"downloadOnly":False,
                               "smartTrusted73":self.automatic[name][0]!="pc"} if name in self.trusted_smart
                              else {"star":False,"downloadOnly":True}) for name in self.automatic},**self.approved.copy()}
            fields.update(summaryRevision=2, machine="PC Windows", version="7.3.0 Unified" if fields.get("install72") else "7.1.2 Unified", sources=[
                dict(item, repo=name, translations=self.translations.get(name, []))
                for name, item in catalog.items()])
        with self.lock:
            # Le rapport reste publicable même si une future version ajoute des données locales.
            shared = ("id","seq","state","bytes","speed","count","verified","extracted","extraction","removed","completedAt","retained","unpacked","recycled","cleanupAt")
            if fields.get("install72") and getattr(self,"retention_ack",None):
                fields["retentionAck"]=list(self.retention_ack)[:40]
            reports = [{k:self.jobs[key][k] for k in shared if k in self.jobs[key]}
                       for key in list(self.dirty)[:24]]
        if self.ack:
            fields.update(ack=self.ack[0], accepted=self.ack[1])
        # Bornes du relais. Ne pas bloquer les accusés de réception sur de longs textes.
        if full:
            remaining = 88000
            for source in fields["sources"]:
                size = len(json.dumps(source["translations"]))
                if size > remaining:
                    source["translations"] = []
                else:
                    remaining -= size
        result = self.api.send(op="poll", reports=reports, **fields)
        if fields.get("install72"):self.install_requests=result.get("installRequests",[])
        with self.lock:
            if fields.get("install72"):
                self.retention_ack=getattr(self,"retention_ack",set())-set(fields.get("retentionAck",()))
                self.retention_requests=result.get("retention72",[])
            self.ack = None
            for report in reports:
                if report["seq"] == self.jobs[report["id"]]["seq"]:
                    self.dirty.discard(report["id"])
            cmd = result.get("command")
            if fields.get("install72"):
                if cmd:restrict73(cmd,result)
                for job in self.jobs.values():
                    if job["state"] in END and job["id"] not in (result.get("restrictions73") or {}):continue
                    if job["state"] not in ("error","cancelled") and restrict73(job["command"],result,
                            extracting=job["state"] in ("done","extracting")):
                        self.update(job)
            if cmd:
                try:
                    accepted = self.accept(cmd)
                except (KeyError, OSError, ValueError, TypeError, StopIteration):
                    accepted = False
                self.ack = (cmd["id"], accepted)
                if accepted and cmd["kind"] == "download":
                    self.dirty.add(cmd["id"])
            self.workers={k:t for k,t in self.workers.items() if t.is_alive()}
            limit=max(1,min(4,int(self.settings.get("parallel",2))))
            for j in self.jobs.values():
                if len(self.workers)>=limit:break
                if j["state"]!="queued" or j["id"] in self.workers:continue
                self.update(j,state="running",started=True)
                task=threading.Thread(target=self.run_job,args=(j,),daemon=True)
                self.workers[j["id"]]=task
                task.start()
        if full:
            changed=self.reconcile_sources(result)
            if result.get("smartInstall") is True and (changed or getattr(self,"promotion73",False)
                    or result.get("reconcile")!=getattr(self,"revision71",None)):
                self.discover73=True
            self.promotion73=changed and result.get("smartInstall") is True
            self.revision71=result.get("reconcile")
            self.refresh_profile(result["sources"])
            self.sync_at = time.monotonic() + (5 if self.translations else 120)
            if changed:
                self.sync_at=0
                return .25
        elif result.get("reconcile")!=self.revision71:
            self.sync_at=0
            return .25
        if self.ack:
            return .25
        if self.dirty or any(j["state"] in {"running", "checking", "extracting"} for j in self.jobs.values()):
            return 3
        if self.translations:
            return 5
        return 12 if any(j["state"] == "paused" for j in self.jobs.values()) else 30


def setup(origin):
    origin = trusted_origin(origin)
    ROOT.mkdir(parents=True, exist_ok=True)
    file = archive.safe_path(ROOT / "identity.bin")
    credential = secrets.token_urlsafe(32)
    result = subprocess.run(["node", "--input-type=module", "-e",
        "import * as webpush from 'web-push';process.stdout.write(JSON.stringify(webpush.generateVAPIDKeys()))"],
        cwd=HERE, capture_output=True, check=True)
    vapid = json.loads(result.stdout)
    bundle = dict(origin=origin, credential=credential, vapid=vapid)
    with file.open("xb") as f:
        f.write(protect(json.dumps(bundle).encode()))
    sources = ROOT / "sources.json"
    if not sources.exists():
        with sources.open("x", encoding="utf-8") as f:
            f.write("[]\n")
    print("Identité V7 protégée par Windows. Aucun envoi effectué.")


def main():
    op = sys.argv[1]
    if op == "init":
        return setup(sys.argv[2])
    require(op in ("configure", "pair", "run"))
    identity = json.loads(protect(archive.safe_path(ROOT / "identity.bin").read_bytes(), True))
    api = Transport(identity["origin"], identity["credential"])
    if op == "configure":
        require(sys.argv[2:] == ["--confirm-upload"])
        env = dict(PC_HASH=hashlib.sha256(api.credential.encode()).hexdigest(),
                   PUBLIC_ORIGIN=api.origin, VAPID_SUBJECT=api.origin,
                   VAPID_PUBLIC=identity["vapid"]["publicKey"], VAPID_PRIVATE=identity["vapid"]["privateKey"])
        subprocess.run(["node", "node_modules/wrangler/bin/wrangler.js", "secret", "bulk"],
                       cwd=HERE, input=json.dumps(env).encode(), check=True)
        return
    if op == "pair":
        pin = api.send(op="pair")["pin"]
        require(re.fullmatch(r"[\w-]{43}", pin))
        subprocess.run(["node", "pair.mjs"], input=(api.origin + "/#pair=" + pin).encode(), cwd=HERE, check=True)
        return
    import msvcrt
    with archive.safe_path(ROOT / "client.lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        import migration7
        comparison = migration7.load()
        approved = (comparison["sources"] if comparison and comparison["active"] else
                    json.loads(archive.safe_path(ROOT / "sources.json").read_text(encoding="utf-8-sig")))
        require(isinstance(approved, list) and len(approved) <= 20)
        require(all(set(r) <= {"repo", "star", "local"} and isinstance(r["repo"], str) for r in approved))
        agent = Agent(ROOT, api, approved, delete="--keep" not in sys.argv, can_open="--open" in sys.argv)
        delay = 2
        while True:
            try:
                pause = agent.poll()
                delay = 2
            except (OSError, ValueError, KeyError, TypeError):
                print("Relais indisponible ou données refusées. Nouvelle tentative en cours.")
                pause = delay
                delay = min(delay * 2, 60)
            time.sleep(pause)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception:
        sys.exit("Client V7 arrêté. Vérifie le profil local, les accès et la disponibilité du relais.")
