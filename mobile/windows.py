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
from urllib.error import HTTPError, URLError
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


class ExpiredDelivery(ValueError):
    """Redemander une remise fraîche sans refuser la demande conservée sur le relais."""


class Unavailable(ValueError):
    """La publication ou le fichier demandé ne correspond plus à GitHub."""


MAX_ACTIVE = 100
MAX_TOTAL = MAX_ACTIVE * 4
ACTIVE_LIMIT = f"Limite de {MAX_ACTIVE} dépôts actifs atteinte."
PUBLIC_ERRORS = frozenset((
    ACTIVE_LIMIT, f"Limite de {MAX_TOTAL} dépôts actifs et inactifs atteinte.",
    "Ce dépôt est déjà surveillé.", "Ce dépôt est hors suivi. Rétablis-le depuis la liste des dépôts.",
    "Adresse GitHub invalide. Utilise https://github.com/auteur/dépôt.",
    "Dépôt introuvable ou privé.", "Dépôt introuvable.", "Dépôt privé ou inaccessible.",
    "Quota GitHub atteint.", "Accès GitHub non autorisé.", "GitHub temporairement indisponible.",
    "Dépôt déplacé, vérifie son adresse GitHub.", "Réponse GitHub invalide.",
    "Contrôle déjà demandé dans les 30 dernières minutes", "Publication indisponible",
    "Profil plein", "Requête trop grande", "Dossier protégé.", "Fichier indisponible",
    "Réglage déjà modifié, synchronise la fiche.", "Type déjà modifié, synchronise la fiche.",
    "Catalogue modifié", "Élément introuvable", "Version incorrecte.",
))


def error_message(exc):
    """Ne pas afficher les URL, les chemins locaux ou une réponse brute."""
    if isinstance(exc, HTTPError):
        message = getattr(exc, "public_message", None)
        if isinstance(message, str) and message in PUBLIC_ERRORS:
            return message
        if exc.code >= 500:
            return "Relais Cloudflare indisponible."
        return {401: "Association nécessaire.", 403: "Accès refusé.",
                409: "Conflit de synchronisation. Actualise les données.",
                429: "Trop de requêtes. Réessaie dans quelques instants."}.get(exc.code, "Erreur de synchronisation.")
    if isinstance(exc, (TimeoutError, URLError, ConnectionError)):
        return "Connexion Internet indisponible." if not isinstance(exc, TimeoutError) else "Délai de connexion dépassé."
    if isinstance(exc, ValueError) and exc.args == (ACTIVE_LIMIT,):
        return ACTIVE_LIMIT
    if isinstance(exc, OSError):
        return "Accès aux données indisponible."
    return "Erreur de synchronisation."


class Transport:
    def __init__(self, origin, credential):
        self.origin = trusted_origin(origin)
        self.credential = credential

    def send(self, **body):
        data = dict(body, stamp=time.time_ns() // 1000000, nonce=str(uuid.uuid4()))
        req = Request(self.origin + "/api/pc", data=json.dumps(data).encode(), headers={
            "Content-Type": "application/json", "User-Agent": "Release-Tracker-Mobile",
            "Authorization": "Bearer " + self.credential})
        try:
            with build_opener(NoRedirect()).open(req, timeout=12) as response:
                return json.loads(response.read(16 * 1024 * 1024))
        except HTTPError as exc:
            try:
                payload = json.loads(exc.read(4096))
                message = payload.get("error") if isinstance(payload, dict) else None
                if isinstance(message, str) and message in PUBLIC_ERRORS:
                    exc.public_message = message
            except (ValueError, OSError, RecursionError):
                pass
            finally:
                exc.close()
            raise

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
        if "gh-" + str(meta["id"]) != c["release"] or meta["tag_name"] != tag or meta["draft"]:
            raise Unavailable()
        if c["kind"] == "open":
            return "https://github.com/" + repo + "/releases/tag/" + tag
        asset_format(c["file"])
        asset = next((a for a in meta["assets"] if a["id"] == c["asset"]), None)
        if (not asset or asset.get("state","uploaded")!="uploaded" or
                asset["name"]!=c["file"] or asset["size"]!=c["total"]):
            raise Unavailable()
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
        self.trust_retry=0
        self.discovered73=False
        self.retention_ready=False
        self.pending_trust=set()
        self.revision71=None
        self.approved = {validate_repo(r["repo"].lower()):dict(r) for r in approved}
        self.db = sqlite3.connect(archive.safe_path(root / "jobs.sqlite"), check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS operations (id TEXT PRIMARY KEY, accepted INT, job TEXT)")
        self.db.execute("CREATE TABLE IF NOT EXISTS sources (name TEXT PRIMARY KEY, star INT, active INT)")
        self.db.execute("CREATE TABLE IF NOT EXISTS public_pins735 (name TEXT PRIMARY KEY, source TEXT, public_id INTEGER)")
        # Inventaire local séparé du journal envoyé au relais. Un fichier sorti
        # manuellement ne doit pas rendre les autres impossibles à vérifier.
        self.db.execute("CREATE TABLE IF NOT EXISTS contents736 (id TEXT PRIMARY KEY, entries TEXT NOT NULL)")
        self.lock = threading.RLock()
        self.workers = {}
        self.bandwidth_lock=threading.Lock()
        self.next_block=0
        self.jobs, self.ack, self.sync_at = {}, None, 0
        self.translations = {}
        self.dirty = set()
        self.cleanup_revision=None
        # L'ordre d'insertion est celui des demandes acceptées, même après redémarrage.
        self.recheck = {}
        for key, raw in self.db.execute("SELECT id,job FROM operations WHERE job IS NOT NULL ORDER BY rowid"):
            job = self.jobs[key] = json.loads(raw)
            if job["state"]=="queued" and not job.get("started") and job["command"].get("kind")=="download":
                # L'arrêt a pu précéder la réponse du relais. Conserver l'identifiant
                # et attendre son accord actuel avant toute écriture de fichier.
                self.recheck[key]=True
            elif job["state"] not in END:
                job["started"] = False
                entries=[]
                if job.get("fileHash") and self.valid_file(job):
                    self.update(job,state="done",verified=True,extracted=False,removed=False,count=0,
                                completedAt=int(time.time()*1000))
                elif job.get("proof") and self.valid_folder(job,entries=entries):
                    # Interruption après publication du dossier. N'enregistrer
                    # que l'inventaire conforme à l'empreinte déjà enregistrée.
                    self.update(job,state="done",extracted=True,verified=True,entries736=entries,
                                completedAt=int(time.time()*1000))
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
        for forbidden in (self.root,HERE,*self.settings.get("installations",{}).values(),
                          *getattr(self,"protected_paths73",())):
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
                    and other.get("managed731")==job.get("managed731")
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

    def valid_folder(self, job, *, entries=None):
        try:
            path = self.folder(job)
            return path.is_dir() and archive.fingerprint(path,entries=entries) == job.get("proof")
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
            # Les archives historiques restent à leur ancienne adresse.
            if job.get("archiveFolder73"):
                path=archive.safe_path(self.folder(job)/job["command"]["file"])
            else:
                path=archive.safe_path(self.folder(job).parent / (self.title(job)+"."+fmt))
            require(path.is_file() and self.file_hash(path)==job.get("archiveHash"))
            return str(path.parent)
        require(job.get("extracted") and self.valid_folder(job))
        return str(self.folder(job))

    def show_completed(self, job):
        # Le dossier de sortie est construit sur ce PC, jamais reçu du téléphone.
        os.startfile(self.checked_destination(job))
        self.opened(job)

    def opened(self,job):
        # La première ouverture sert uniquement au diagnostic. Le délai part
        # de completedAt, même si l'Explorateur échoue ou n'est jamais demandé.
        with self.lock:
            if job.get("openedAt733")!=0 or not job.get("output72") or job.get("recycled"):return
            self.update(job,openedAt733=max(job["completedAt"],int(time.time()*1000)))
            if getattr(self,"cleanup_refresh",None):self.cleanup_refresh.set()
            if getattr(self,"transfer_wake",None):self.transfer_wake.set()

    def update(self, job, *, entries736=None, **fields):
        with self.lock:
            updated=dict(job,**fields)
            if fields.get("state")=="done" and updated.get("tracked73"):
                from cleanup72 import remember
                remember(self,updated,entries736)
            updated["seq"] += 1
            with self.db:
                if entries736 is not None and updated.get("output72") and updated.get("managed731"):
                    require(updated.get("extracted") and archive.manifest(entries736)==updated["proof"])
                    self.db.execute("INSERT OR REPLACE INTO contents736 VALUES (?,?)",
                                    (job["id"],json.dumps(entries736,separators=(",",":"))))
                cursor=self.db.execute("UPDATE operations SET job=? WHERE id=?", (json.dumps(updated), job["id"]))
                require(cursor.rowcount==1)
            # Ne jamais annoncer une réussite dont l'écriture locale a échoué.
            job.update(updated)
            self.dirty.add(job["id"])
            if fields.get("state") in END and getattr(self,"transfer_wake",None):
                self.transfer_wake.set()

    def accept(self, c):
        ident, op = c["id"], c["kind"]
        require(ORDER.fullmatch(ident))
        require(op in ("download", "pause", "resume", "cancel", "retry", "folder", "open"))
        prior = self.db.execute("SELECT accepted FROM operations WHERE id=?", (ident,)).fetchone()
        if prior:
            if op=="download":
                previous=self.jobs[ident]["command"]
                require(all(previous[k]==c[k] for k in ("repo","release","tag","asset","file","total")))
            return bool(prior[0])
        if not c["expires"]>time.time()*1000:
            if op=="download":raise ExpiredDelivery()
            raise ValueError()
        if c["repo"] not in self.approved:
            pin=self.automatic.get(c["repo"])
            require(pin and pin[0] in (self.settings.get("trusted71"),"pc") and op!="open")
            if op=="download":c=dict(c,publicId=pin[1])
        if op == "download":
            c={k:v for k,v in c.items() if k not in ("install72","installAfter","autoInstall","smartInstall")}
            asset_format(c["file"])
            require(type(c["asset"]) is int and c["asset"]>0)
            require(type(c["total"]) is int and 0 < c["total"] <= 1073741824)
            require(not any(j["command"]["release"] == c["release"] and j["command"]["asset"]==c["asset"] and j["state"] != "cancelled"
                            and not (c.get("repeat") is True and j["state"]=="done")
                            for j in self.jobs.values()))
            job = dict(id=ident, command=c, tracked73=True, state="queued", bytes=0, seq=1, speed=0,openedAt733=0)
            location=self.settings.get("selected71",{}).get(c["repo"])
            if location:job["location71"]=location
            # Reçu local, jamais déduit de l'âge d'un dossier ou d'une ancienne
            # commande rejouée. Ne pas mélanger ces sorties avec celles de 7.3.0.
            job["managed731"]=not (location or c.get("zipOnly") or c.get("browserExtension72"))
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
            if op=="folder":self.opened(j)
            return True
        if op == "retry":
            require(j["state"] == "error" and (not self.folder(j).exists() or
                    asset_format(j["command"]["file"]) not in ARCHIVES and not self.valid_file(j)))
            self.assign_title(j)
            self.update(j, state="queued", bytes=0, speed=0, verified=False, extraction=0, proof=None, fileHash=None, count=0, issue=None)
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
        except Exception as error:
            if isinstance(error,HTTPError):error.close()
            with self.lock:
                if j["state"] not in END:
                    missing=isinstance(error,Unavailable) or isinstance(error,HTTPError) and error.code in (404,410)
                    self.update(j, state="error", speed=0, started=False, issue="unavailable" if missing else None)

    def publish_file(self,j,path,digest,tick):
        # Uniquement un dossier neuf ou celui créé pour des fichiers frères de la même publication.
        folder=self.folder(j)
        c=j["command"]
        target=archive.safe_path(folder/c["file"])
        with self.lock:
            tick()
            if folder.exists():
                require(any(t is not j and t["state"]=="done" and t.get("fileHash")
                    and t.get("managed731")==j.get("managed731")
                    and not t.get("recycling72") and not t.get("recycled")
                    and t["command"]["repo"]==c["repo"] and t["command"]["release"]==c["release"]
                    and self.folder(t)==folder and self.valid_file(t) for t in self.jobs.values()))
            else:
                folder.mkdir()
            require(not archive.safe_path(target).exists())
            require(archive.stamp(path)[:2]==j["identity"] and self.file_hash(path)==digest)
            self.update(j,fileHash=digest)
            if os.name=="nt":
                path.rename(target)  # Refuse de remplacer une destination apparue entre-temps.
            else:
                os.link(path,target)
                path.unlink()
            require(self.valid_file(j))
            self.update(j,state="done",verified=True,extracted=False,removed=False,count=0,started=False,
                        completedAt=int(time.time()*1000))

    def download(self, j):
        c = j["command"]
        require(c["repo"] in self.approved or c.get("publicId"))
        fmt=asset_format(c["file"])
        individual=fmt not in ARCHIVES
        folder = self.folder(j)
        # Au démarrage, ne jamais écrire avant d'avoir chargé les exclusions
        # du profil, y compris pour un ordre resté en attente hors connexion.
        if not hasattr(self,"protected_paths73"):
            require(not (self.root/"installs72/policy.dpapi").exists() and not (self.root/"retention73.dpapi").exists())
        from cleanup72 import protected_path
        require(not protected_path(self,folder))
        folder.parent.mkdir(parents=True, exist_ok=True)
        archive.safe_path(folder.parent)
        require(individual or not folder.exists())
        archive.free_space(folder.parent, c["total"])
        if c.get("publicId"):
            pin=self.automatic.get(c["repo"])
            require(pin and pin[0] in (self.settings.get("trusted71"),"pc") and pin[1]==c["publicId"])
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
                    self.update(j, bytes=received, speed=0, state="checking",receivedAt736=int(time.time()*1000))
                    break
        require(archive.stamp(path)[:2]==j["identity"])
        if os.name=="nt":
            Path(str(path)+":Zone.Identifier").write_text("[ZoneTransfer]\nZoneId=3\n")
        original = archive.stamp(path)
        digest = self.file_hash(path)
        require(streamed==[digest] and original[:2]==j["identity"] and original[2]==c["total"])
        require(not reference or "sha256:" + digest == reference)
        if reference:
            self.update(j,githubSha256=digest)
        policy=dict(self.settings.get("archive71",{}).get(c["repo"],{}))
        if c.get("openFolder") is False:policy["open"]=False
        if c.get("keepOldExplicit") is True:policy["keepVersions"]=True
        elif c.get("keepOld") is False:policy.setdefault("keepVersions",False)
        if c.get("keepZip") or (c.get("downloads73") or {}).get("deleteZip") is False:policy["keepZip"]=True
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
                folder.mkdir()
                target=archive.safe_path(folder/c["file"])
                require(not target.exists() and archive.stamp(path)==original)
                if os.name=="nt":path.rename(target)
                else:
                    os.link(path,target)
                    path.unlink()
                require(archive.stamp(target)[:2]==original[:2] and self.file_hash(target)==digest)
                self.update(j,state="done",verified=True,extracted=False,removed=False,count=0,started=False,archiveFolder73=True,
                            archiveHash=digest,retained=retained,completedAt=int(time.time()*1000))
            return self.open_result(j,policy)

        # Les noms et les niveaux de l'archive sont nécessaires à la copie manuelle.
        meter = dict(integrity="CRC et SHA-256" if reference else "CRC vérifié",preserveLayout=True)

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
                                      preserve_layout=True)
        entries=[]
        require(archive.fingerprint(folder,entries=entries) == proof)
        removed = False
        if (self.delete and not policy.get("keepZip",c.get("keepZip")) and j.get("identity") == original[:2] and archive.stamp(path) == original
                and self.file_hash(path) == digest and archive.stamp(path) == original):
            try:
                path.unlink()
                removed = True
            except OSError:
                pass
        self.update(j, state="done", count=count, extracted=True, removed=removed, archiveHash=digest, extraction=100, started=False,
                    completedAt=int(time.time()*1000), extractedPath=str(folder),entries736=entries)
        if not policy.get("keepVersions",self.settings.get("keep_versions",True)):
            try:self.archive_previous(j)
            except (OSError,ValueError,sqlite3.Error):pass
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
        import cleanup72
        if cleanup72.protected_transfer(self,current):return
        if not hasattr(self,"protected_paths73") and (self.root/"installs72/policy.dpapi").exists():return
        for j in list(self.jobs.copy().values()):
            if (j is current or j.get("managed731") is not True or not j.get("tracked73")
                    or j.get("location71") or j.get("recycled") or j.get("recycling72")
                    or j["state"]!="done" or not j.get("extracted") or j.get("archived71")
                    or j.get("layout")!=2 or j["command"]["repo"]!=current["command"]["repo"]
                    or compare_versions(j["command"]["tag"],current["command"]["tag"])!="Mise à jour disponible"
                    or j.get("completedAt",0)>=current["completedAt"]):continue
            try:
                src=self.folder(j)
                if src.parent!=self.folder(current).parent or cleanup72.protected_path(self,src):continue
                if j.get("pinned72") or cleanup72.protected_transfer(self,j) or not cleanup72.movable(self,src,[j]):continue
                dest=self.folder(dict(j,archived71=True))
                if cleanup72.protected_path(self,dest):continue
                dest.parent.mkdir(exist_ok=True)
                archive.safe_path(dest)
                with self.lock:
                    if (dest.exists() or j.get("archived71") or j.get("pinned72") or j.get("recycling72")
                            or j.get("recycled") or cleanup72.identity(src)!=j["output72"]):continue
                    src.rename(dest)
                    try:self.update(j,archived71=True,extractedPath=str(dest))
                    except (ValueError,sqlite3.Error):
                        if not src.exists():dest.rename(src)
                        raise
            except (ValueError,OSError,KeyError):
                continue

    def open_result(self,j,policy):
        # Effet unique à la fin du transfert, jamais lors de la relecture du journal.
        if self.can_open and self.settings.get("open_folder",True) and policy.get("open",True):
            try:
                self.show_completed(j)
            except (OSError, ValueError, NotImplementedError, AttributeError):
                # Si l’Explorateur est indisponible, la commande manuelle reste utilisable.
                pass

    def reconcile_sources(self,result):
        self.paired=[x for x in result.get("paired",[]) if isinstance(x,str) and re.fullmatch(r"[a-f0-9]{64}",x)]
        trusted=self.settings.get("trusted71")
        current={}
        waiting=set()
        require(len(result["sources"]) <= MAX_TOTAL and sum(bool(r["active"]) for r in result["sources"]) <= MAX_ACTIVE)
        # Réutiliser uniquement l'identifiant public. La provenance et l'appairage sont
        # contrôlés ici, puis l'identité GitHub est revérifiée avant chaque transfert.
        with self.lock:
            cached={name:(owner,pin) for name,owner,pin in self.db.execute("SELECT * FROM public_pins735")}
        budget=4
        for r in result["sources"]:
            name=validate_repo(r["repo"])
            if not r["active"] or name in self.approved:continue
            if trusted in self.paired and r.get("addedBy")==trusted:owner=trusted
            elif r.get("addedOnPC") is True and not r.get("addedBy"):owner="pc"
            else:continue
            try:
                pin=self.automatic.get(name) or cached.get(name)
                if pin and pin[0]==owner and type(pin[1]) is int and pin[1]>0:
                    current[name]=pin
                elif budget and self.trust_retry<=time.monotonic():
                    budget-=1
                    current[name]=(owner,self.api.public_id(name))
                else:waiting.add(name)
            except OSError as error:
                status=getattr(error,"code",None)
                if status is None or status in (403,408,429) or status>=500:
                    waiting.add(name)
                    if status in (403,429):
                        reset=(getattr(error,"headers",None) or {}).get("X-RateLimit-Reset","")
                        delay=int(reset)-time.time() if str(reset).isdigit() and len(str(reset))<=12 else 120
                        self.trust_retry=time.monotonic()+max(60,min(delay+2,3600))
                if isinstance(error,HTTPError):error.close()
            except (ValueError,KeyError,TypeError):
                continue
        if current!=cached:
            with self.lock, self.db:
                self.db.execute("DELETE FROM public_pins735")
                self.db.executemany("INSERT INTO public_pins735 VALUES (?,?,?)",
                                    [(k,*v) for k,v in current.items()])
        changed=current!=self.automatic or waiting!=self.pending_trust
        self.pending_trust=waiting
        self.automatic=current
        return changed

    def refresh_profile(self, sources):
        # Une transaction par synchronisation. Ne pas réécrire les favoris inchangés.
        rows=[(validate_repo(r["repo"]),r["star"],r["active"]) for r in sources]
        with self.lock:
            previous=set(self.db.execute("SELECT name, star, active FROM sources"))
            changes=[row for row in rows if row not in previous]
            if changes:
                with self.db:
                    self.db.executemany("INSERT OR REPLACE INTO sources VALUES (?,?,?)",changes)
        self.translations = {}
        for r,(name,_,_) in zip(sources,rows):
            if (name not in self.approved and name not in self.automatic) or not r["active"]:
                continue
            # Borner les résumés à chaque passage afin que le client continue de relever les commandes.
            if len(self.translations) >= 2:
                break
            for pub in r["pending"]:
                import summary7
                try:
                    entry = summary7.summarize(pub)
                except (ValueError, OSError, RuntimeError, KeyError, TypeError):
                    continue
                groups = entry["notes"]
                if len(groups) <= 10 and all(0 < len(s) <= 1300 for g in groups for s in g):
                    self.translations[name] = [entry]

    def poll(self):
        full = time.monotonic() >= self.sync_at
        fields = {"trust71":True,"downloads73":True,"cleanup736":True}
        if self.pending_trust:fields["pendingTrust73"]=sorted(self.pending_trust)
        if full:
            catalog={**{name:{"star":False,"downloadOnly":True} for name in self.automatic},**self.approved.copy()}
            fields.update(summaryRevision=2, machine="PC Windows", version="7.3.6 Unified", sources=[
                dict(item, repo=name, translations=self.translations.get(name, []))
                for name, item in catalog.items()])
        with self.lock:
            # Le rapport reste publicable même si une future version ajoute des données locales.
            shared = ("id","seq","state","bytes","speed","count","verified","extracted","extraction","removed",
                      "completedAt","retained","unpacked","recycled","cleanupAt","cleanupStatus","cleanupManaged")
            if getattr(self,"retention_ack",None):
                fields["retentionAck"]=list(self.retention_ack)[:40]
            # Laisser au relais les demandes sans créneau libre. Elles restent
            # annulables et soumises à révocation, même pendant un long transfert.
            limit=max(1,min(4,int(self.settings.get("parallel",2))))
            busy=sum(t.is_alive() for t in self.workers.values())
            if self.recheck or busy+sum(j["state"]=="queued" for j in self.jobs.values())>=limit:
                fields["holdDownloads73"]=True
            batch=sorted(self.dirty-self.recheck.keys(),key=lambda key:self.jobs[key]["state"] not in END)[:24]
            reports = [{k:self.jobs[key][k] for k in shared if k in self.jobs[key]} for key in batch]
            for report in reports:
                if report["state"]=="error" and self.jobs[report["id"]].get("issue")=="unavailable":
                    report["issue"]="unavailable"
        # Bornes du relais. Ne pas bloquer les accusés de réception sur de longs textes.
        if full:
            remaining = min(88000, max(0, 130000-len(json.dumps(dict(fields,reports=reports)))))
            for source in fields["sources"]:
                size = len(json.dumps(source["translations"]))
                if size > remaining:
                    source["translations"] = []
                else:
                    remaining -= size
        if full and not self.discovered73:
            # Reconstituer les autorisations de l'appareil avant de distribuer les
            # demandes restées sur le relais pendant l'arrêt de Windows.
            result=self.api.send(op="poll",reports=[],discovery73=True,**fields)
            self.reconcile_sources(result)
            self.discovered73=True
            return .25
        if not self.ack and self.recheck and busy<limit:
            self.ack=(next(iter(self.recheck)),True)
        if self.ack:
            fields.update(ack=self.ack[0], accepted=self.ack[1])
        result = self.api.send(op="poll", reports=reports, **fields)
        revision=result.get("cleanupRevision")
        if revision is not None and revision!=self.cleanup_revision:
            self.cleanup_revision=revision
            if getattr(self,"cleanup_refresh",None):self.cleanup_refresh.set()
        with self.lock:
            self.retention_ack=getattr(self,"retention_ack",set())-set(fields.get("retentionAck",()))
            self.retention_requests=result.get("retention72",[])
            self.retention_ready=True
            # Une suspension temporaire de la source ne vaut pas révocation.
            # Continuer la synchronisation des sources pendant cette attente.
            suspended=False
            if self.ack and self.ack[1]:
                job=self.jobs.get(self.ack[0])
                if job and job["state"]=="queued":
                    suspended=result.get("pendingAck73")==job["id"]
                    if not suspended and result.get("ackDownload73")!=job["id"]:
                        self.update(job,state="cancelled")
            if self.ack:
                if suspended:
                    self.recheck[self.ack[0]]=True
                else:
                    self.recheck.pop(self.ack[0],None)
                self.ack=None
            for report in reports:
                if report["seq"] == self.jobs[report["id"]]["seq"]:
                    self.dirty.discard(report["id"])
            cmd = result.get("command")
            expired=False
            if cmd and (not suspended or cmd.get("kind")!="download"):
                try:
                    accepted = self.accept(cmd)
                except ExpiredDelivery:
                    # Une veille peut avoir interrompu le traitement de la réponse HTTP.
                    expired=True
                except (KeyError, OSError, ValueError, TypeError, StopIteration):
                    accepted = False
                if not expired:
                    self.ack = (cmd["id"], accepted)
                    if accepted and cmd["kind"] == "download":
                        self.dirty.add(cmd["id"])
            self.workers={k:t for k,t in self.workers.items() if t.is_alive()}
            for j in self.jobs.values():
                if len(self.workers)>=limit:break
                if j["state"]!="queued" or j["id"] in self.workers:continue
                if j["id"] in self.recheck or self.ack and j["id"]==self.ack[0]:break
                self.update(j,state="running",started=True)
                task=threading.Thread(target=self.run_job,args=(j,),daemon=True)
                self.workers[j["id"]]=task
                task.start()
        if full:
            changed=self.reconcile_sources(result)
            self.revision71=result.get("reconcile")
            self.refresh_profile(result["sources"])
            self.sync_at = time.monotonic() + (5 if self.translations else 120)
            if changed:
                if getattr(self,"cleanup_refresh",None):self.cleanup_refresh.set()
                self.sync_at=0
                return .25
        elif result.get("reconcile")!=self.revision71:
            self.sync_at=0
            return .25
        if suspended and not self.ack:
            return 12
        if self.ack or expired or self.recheck and len(self.workers)<limit:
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
        require(isinstance(approved, list) and len(approved) <= MAX_ACTIVE)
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
