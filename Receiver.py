"""Release Tracker Windows. Lancement du clone en aperçu hors ligne par défaut."""
import os, sys, re, hmac, time, threading, json, subprocess, shutil, ctypes as c
from collections import deque
from pathlib import Path
from urllib.request import build_opener, HTTPRedirectHandler
from urllib.error import HTTPError

def keys(topic):
    secret = topic.encode("ascii")
    return ("rtpc-" + hmac.digest(secret,b"release-tracker/pc/channel/v1","sha256").hex()[:48],
            hmac.digest(secret,b"release-tracker/pc/signature/v1","sha256"))

def check(data,key,now,download=False):
    if not isinstance(data,str) or len(data)>800 or not data.isascii(): return
    parts=data.split("|")
    if len(parts)!=4: return
    prefix,stamp,url,mac=parts
    if prefix!=("zip1" if download else "rt1") or not stamp.isdecimal() or not -300<=now-int(stamp)<=7*86400: return
    if not hmac.compare_digest(mac,hmac.digest(key,data.rsplit("|",1)[0].encode(),"sha256").hex()): return
    return valid_link(url,download)

def valid_link(url,download):
    if download:
        if not re.fullmatch(r"https://github[.]com/[A-Za-z0-9-]+/[A-Za-z0-9_.-]+/releases/download/[A-Za-z0-9_+./%~-]+/[A-Za-z0-9_+.~%()-]+[.]zip",url,re.I): return
    elif not re.fullmatch(r"https://github[.]com/[A-Za-z0-9-]+/[A-Za-z0-9_.-]+/releases/tag/[A-Za-z0-9_+./%~-]+",url): return
    if any(p in (".","..") for p in url.split("/")) or re.search(r"%(?![0-9A-Fa-f]{2})|%(?:0[0-9a-f]|1[0-9a-f]|7f|5c|2e)",url,re.I): return
    return url

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args): return None

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "ReleaseTrackerPC"
legacy_root = Path(os.environ.get("LOCALAPPDATA", ".")) / NAME
root = legacy_root.with_name(NAME+"-V6")
script = root / "Receiver.pyw"
settings = root / "Receiver.dat"
auto = "--background" in sys.argv

class Blob(c.Structure):
    _fields_ = [("size", c.c_uint32), ("data", c.c_void_p)]

def protect(data, decrypt=False):
    buf = c.create_string_buffer(data)
    src = Blob(len(data), c.addressof(buf))
    dst = Blob()
    api = c.windll.crypt32
    fn = api.CryptUnprotectData if decrypt else api.CryptProtectData
    if not fn(c.byref(src), None, None, None, None, 1, c.byref(dst)):
        raise c.WinError()
    try:
        return c.string_at(dst.data, dst.size)
    finally:
        c.windll.kernel32.LocalFree(c.c_void_p(dst.data))

def startup(enabled):
    import migration65
    rt=sys.modules[__name__]
    return migration65.set_startup(rt,enabled,migration65.Startup(rt))

journal=root/'reception.log'
lock=threading.Lock()
def log(message):
    try:
        with lock:
            root.mkdir(parents=True,exist_ok=True)
            if journal.exists() and journal.stat().st_size>100000:
                journal.replace(root/'precedent.log')
            with journal.open('a',encoding='utf-8') as f:
                print(time.strftime('%Y-%m-%d %H:%M:%S'),message,file=f)
    except OSError:
        pass

def valid(topic):
    return isinstance(topic,str) and re.fullmatch('[-_A-Za-z0-9]{1,64}',topic)

def load_profile(legacy=False):
    import winreg
    files=(legacy_root/"Receiver.dat",None,legacy_root/"profile.dat") if legacy else (settings,)
    for p in files:
        try:
            if p is None:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\ReleaseTrackerPC') as k:
                    raw=protect(winreg.QueryValueEx(k,'Profile')[0],True)
                if len(raw)!=132: continue
                topic=raw[:130].decode('utf-16-le').split(chr(0))[0]
                gh=bool(int.from_bytes(raw[130:],'little'))
            else:
                topic,gh=json.loads(protect(p.read_bytes(),True))
            if valid(topic): return topic,bool(gh)
        except (OSError,ValueError,TypeError):
            continue
    return '',False

class Receiver:
    def __init__(self,topic,persistent=False):
        self.channel,self.key=keys(topic)
        self.seen=deque(maxlen=1024)
        self.persistent=persistent
        if persistent:
            self.seen.extend(preferences.get("received",[]))
        self.opens=deque()
        self.start=int(time.time())
        self.cursor=None

    def receive(self,event,launch):
        if event.get('event')!='message' or event.get('topic')!=self.channel: return
        mid=event.get('id')
        if not isinstance(mid,str) or not re.fullmatch('[a-zA-Z0-9_-]{1,64}',mid): return
        if mid in self.seen: return
        if not isinstance(event.get('time'),int):return
        now=time.time()
        age=now-event.get('time',0)
        if not -90<=age<(21600 if self.persistent else 90): return
        log('Appui reçu')
        payload=event.get('message','')
        download=isinstance(payload,str) and payload.startswith('zip1|')
        link=check(payload,self.key,now,download)
        if not link:
            log('Lien refusé : signature, format ou date')
            return
        delayed=self.persistent and (age>=90 or event["time"]<self.start)
        tick=time.monotonic()
        while self.opens and tick-self.opens[0]>=10:self.opens.popleft()
        if len(self.opens)>=12:
            log("Limite de 12 ouvertures en 10 secondes")
            if not self.persistent:return
            delayed=True
        if not delayed and download:
            status=enqueue(link)
            log(status)
            if not status.startswith(("ZIP ajouté","ZIP déjà")):
                if not self.persistent:return
                delayed=True
        if self.persistent:
            # Commit the command or its pending confirmation before advancing the ntfy cursor.
            with profile_lock:
                previous={key:preferences.get(key) for key in ("received","inbox")}
                try:
                    if delayed:
                        waiting=preferences.get("inbox",[])
                        if len(waiting)>=100:raise OSError("Confirmations en attente")
                        preferences["inbox"]=waiting+[[event["time"],payload]]
                    preferences["received"]=(list(self.seen)+[mid])[-1024:]
                    save_desktop_settings()
                except Exception as exc:
                    for key,old in previous.items():
                        if old is None:preferences.pop(key,None)
                        else:preferences[key]=old
                    raise OSError("Commande non enregistrée") from exc
        self.seen.append(mid)
        self.cursor=mid
        if delayed:return
        self.opens.append(tick)
        if download:return
        global last_link
        last_link=link
        try:
            launch(link)
            log('Lien transmis au navigateur')
        except OSError as exc:
            log('Erreur navigateur '+str(getattr(exc,'winerror',0)))

    def listen(self,stop,launch,server='https://ntfy.sh'):
        client=build_opener(NoRedirect)
        endpoint=server+'/'+self.channel+'/json?since='
        pause=2
        while not stop.is_set():
            since=self.cursor or ("6h" if self.persistent else str(max(self.start,int(time.time())-85)))
            try:
                with client.open(endpoint+since,timeout=65) as stream:
                    pause=2
                    log('En écoute')
                    online.set()
                    while not stop.is_set():
                        line=stream.readline(16384)
                        if not line: break
                        if stop.is_set(): return
                        try:
                            event=json.loads(line)
                            if isinstance(event,dict): self.receive(event,launch)
                        except (TypeError,ValueError,RecursionError):
                            log('Message illisible')
            except HTTPError as exc:
                log('HTTP '+str(exc.code))
                if exc.code==400: self.cursor=None
                if exc.code==429: pause=60
                exc.close()
            except Exception as exc:
                log('Connexion interrompue · '+type(exc).__name__)
            online.clear()
            if not stop.is_set(): log('Reconnexion dans '+str(pause)+' s')
            stop.wait(pause)
            pause=min(60,pause*2)

# Distinct marker so the legacy single-file updater cannot install one module alone.
VERSION=651
import queue,hashlib
from urllib.parse import quote,unquote
import base64, datetime, zipfile, tempfile
from urllib.parse import urlsplit
from urllib.request import Request
online=threading.Event()

repo="Yelttaa/Release-Tracker"
api_url="https://api.github.com/repos/"+repo

history_path=root/"History.dat"
label="Version 6.5 · En attente"
check_state="En attente du moniteur"
requested_id=None
requested_at=0
refresh_health=threading.Event()
reported_expiration=None
github_ok = None
tray_image = None
last_success = 0

def read_url(url,limit=500000):
    with build_opener(NoRedirect).open(Request(url,headers={"User-Agent":"ReleaseTracker-PC"}),timeout=15) as result:
        raw=result.read(limit+1)
        if len(raw)>limit: raise ValueError()
        return json.loads(raw)

class AssetRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,url):
        target=urlsplit(url)
        if target.scheme=="https" and target.netloc in {
                "release-assets.githubusercontent.com","objects.githubusercontent.com",
                "github-releases.githubusercontent.com"}:
            return super().redirect_request(req,fp,code,msg,headers,url)
        return None

def download_folder():
    # Respect the Windows Downloads location even after a drive change.
    if os.name=="nt":
        try:
            import uuid
            guid=c.create_string_buffer(uuid.UUID("374DE290-123F-4565-9164-39C4925E467B").bytes_le)
            out=c.c_wchar_p()
            if c.windll.shell32.SHGetKnownFolderPath(guid,0,None,c.byref(out))==0:
                try: return Path(out.value)/"ReleaseTracker"
                finally: c.windll.ole32.CoTaskMemFree(c.cast(out,c.c_void_p))
        except (OSError,ValueError,TypeError): pass
    return Path.home()/"Downloads"/"ReleaseTracker"

folder=download_folder()
last_file=None
last_link=None
last_scan="Contrôle GitHub en attente"
cap=1024**3
completed = {}
preferences = {}
profile_lock = threading.RLock()
download_topic = None


def load_desktop_settings():
    global preferences,completed
    try:data=json.loads(protect((root/"Desktop.dat").read_bytes(),True))
    except FileNotFoundError:return
    if not isinstance(data.get("preferences"),dict) or not isinstance(data.get("completed"),dict):
        raise ValueError("Profil V6 illisible")
    preferences,completed=data["preferences"],data["completed"]


def save_desktop_settings():
    with profile_lock:
        tmp=root/"Desktop.tmp"
        tmp.write_bytes(protect(json.dumps(dict(preferences=preferences,completed=completed)).encode()))
        tmp.replace(root/"Desktop.dat")


def safe_archive(name,url):
    if not isinstance(url,str) or len(url)>650: return False
    if not url.lower().startswith("https://github.com/"+name.lower()+"/releases/download/"):return False
    return bool(valid_link(url,True))


manager=None


def enqueue(url,launch=True):
    return manager.add(url,launch) if manager else "File indisponible"


class DownloadError(Exception): pass

def metadata(url):
    owner,project=url.split("/")[3:5]
    tag=url.split("/releases/download/",1)[1].rsplit("/",1)[0]
    endpoint="https://api.github.com/repos/"+owner+"/"+project+"/releases/tags/"+quote(unquote(tag),safe="")
    record=read_url(endpoint,2000000)
    asset=next((x for x in record["assets"] if x.get("browser_download_url")==url and x.get("state")=="uploaded"),None)
    if not asset: raise DownloadError("Fichier indisponible sur GitHub")
    digest=asset.get("digest")
    if digest and not re.fullmatch("sha256:[0-9a-f]{64}",digest):
        raise DownloadError("Empreinte non reconnue")
    return asset["size"],digest

def file_hash(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(262144),b""):h.update(block)
    return "sha256:"+h.hexdigest()

def open_directory(path):
    if os.name!="nt" or not path.is_dir() or path.is_symlink():raise OSError()
    os.startfile(str(path),"explore")


def open_archive(path,description):
    global label,last_file
    last_file=path
    try:
        os.startfile(str(path),"open")
        label=description+" · Ouverture demandée"
    except OSError:
        label="ZIP disponible · Ouverture impossible"

def decode_history(raw):
    rows=json.loads(raw)
    if not isinstance(rows,list) or any(
        not isinstance(row,list) or len(row)!=4 or not isinstance(row[1],int)
        or not all(isinstance(row[i],str) for i in (0,2,3)) for row in rows):
        raise ValueError("Historique illisible")
    return rows


def history(strict=False):
    try:return decode_history(protect(history_path.read_bytes(),True))
    except FileNotFoundError:return []
    except Exception:
        if strict:raise
        return []

def merge(entries,events,topic):
    rows={row[0]:row for row in entries}
    for event in events:
        if not isinstance(event,dict):continue
        if event.get("topic")!=topic or event.get("event")!="message": continue
        msg=event.get("message","")
        title=event.get("title","")
        if not isinstance(title,str) or not isinstance(msg,str):continue
        if title.startswith(("[Simulation]","[TEST V6.5]","🔔 [TEST V6.5]")) or not ("/releases/tag/" in msg or msg.startswith("Version retirée")
                or title in ("Dépôt inaccessible","Suivi rétabli","Rappel de mise à jour")): continue
        if (type(event.get("time")) is not int or not 0<=event["time"]<=time.time()+300
            or not isinstance(event.get("id"),str) or not re.fullmatch("[a-zA-Z0-9_-]{1,64}",event["id"])):continue
        rows[event['id']]=[event['id'],event['time'],str(title)[:110],msg[:4096]]
    cutoff=time.time()-preferences.get("retention",60)*86400
    return sorted((row for row in rows.values() if row[1]>=cutoff),key=lambda row:row[1])[-10000:]

def history_worker(topic,stop):
    try:entries=history(strict=True)
    except Exception:
        log("Historique illisible • écriture désactivée")
        return
    while not stop.is_set():
        try:
            url="https://ntfy.sh/"+topic+"/json?poll=1&since=24h"
            with build_opener(NoRedirect).open(url,timeout=15) as response:
                fresh=merge(entries,(json.loads(line) for line in response if line.strip()),topic)
            if fresh!=entries:
                tmp=root/"history.tmp"
                tmp.write_bytes(protect(json.dumps(fresh).encode()))
                tmp.replace(history_path)
                entries=fresh
        except Exception as exc: log("Historique indisponible · "+type(exc).__name__)
        stop.wait(180)


def notify(topic,text):
    data=json.dumps(dict(topic=topic,title="Release Tracker · Surveillance",message=text,priority=4)).encode()
    with build_opener(NoRedirect).open(Request("https://ntfy.sh/",data=data,headers={"Content-Type":"application/json"}),timeout=12) as res:
        if not json.load(res).get("id"):raise ValueError()

MODULES=("Receiver.py","desktop65.py","art65.py","model65.py","transfers65.py","notes65.py","archives65.py","migration65.py","runtime65.py")
QT_LOCK="requirements-windows.txt"
update_lock=threading.Lock()


def bundle(files):
    import runtime65
    _,manifest=runtime65.lock(files[QT_LOCK])
    import io
    result=io.BytesIO()
    with zipfile.ZipFile(result,"w",compression=zipfile.ZIP_DEFLATED) as archive:
        for name in MODULES:
            data=files[name]
            compile(data,name,"exec")
            archive.writestr(name,data)
        archive.writestr("__main__.py",(
            "import sys, Receiver, runtime65\n"
            "from pathlib import Path\n"
            f"runtime65.configure(Path(sys.argv[0]).resolve().parent,{manifest!r})\n"
            "if '--verify-bundle' in sys.argv:\n"
            "    import desktop65, model65, art65, transfers65, archives65, notes65, migration65\n"
            "else:\n"
            "    Receiver.start(False)\n"))
    return result.getvalue()


def local_bundle():
    if zipfile.is_zipfile(sys.argv[0]):return Path(sys.argv[0]).read_bytes()
    return bundle({name:Path(__file__).with_name(name).read_bytes() for name in (*MODULES,QT_LOCK)})


def update(manual=False):
    if not update_lock.acquire(blocking=False):return "Mise à jour déjà en cours."
    try:return signed_update(manual)
    finally:update_lock.release()


def signed_update(manual):
    import runtime65
    import migration65
    import archives65 as az
    # Only signed, owner-authored commits from the default branch. Pin content to that commit.
    if not manual and (root/"no-update").exists():return
    entry=read_url(api_url+"/commits?sha=main&path=Receiver.py&per_page=1")[0]
    if (entry.get("author") or {}).get("login","").lower()!=repo.split("/")[0].lower():return
    if entry["commit"]["verification"]["verified"] is not True:return
    sha=entry["sha"]
    if not re.fullmatch("[0-9a-f]{40}",sha):return
    obj=read_url(api_url+"/contents/Receiver.py?ref="+sha)
    if obj["type"]!="file" or obj["path"]!="Receiver.py" or obj["encoding"]!="base64":return
    raw=base64.b64decode(obj["content"])
    match=re.search(rb"(?m)^VERSION=([0-9]+)\r?$",raw)
    if not match or int(match[1])<=VERSION:return "Aucune mise à jour compatible."
    az.safe_path(script)
    with zipfile.ZipFile(script) as current:
        installed=re.search(rb"(?m)^VERSION=([0-9]+)\r?$",current.read("Receiver.py"))
        if not installed:raise ValueError("Version actuelle illisible")
        if int(installed[1])>=int(match[1]):return "Mise à jour déjà préparée."
    files={"Receiver.py":raw}
    for name in (*MODULES[1:],QT_LOCK):
        data=read_url(api_url+"/contents/"+name+"?ref="+sha)
        if data.get("type")!="file" or data.get("path")!=name or data.get("encoding")!="base64":raise ValueError()
        files[name]=base64.b64decode(data["content"])
    raw=bundle(files)
    runtime65.prepare(root,files[QT_LOCK])
    with tempfile.TemporaryDirectory(prefix=".update-",dir=root) as folder:
        tmp=Path(folder)/"Receiver.new"
        migration65.write_new(tmp,raw)
        backup=Path(folder)/"previous"
        migration65.write_new(backup,script.read_bytes())
        backup.replace(root/"Receiver.previous")
        tmp.replace(script)
    log("Nouvelle version prête pour la prochaine session")
    return "Nouvelle version prête pour la prochaine session."


def run_status(record):
    if record.get("status")=="completed":
        return "Contrôle réussi" if record.get("conclusion")=="success" else "Contrôle en échec ou annulé"
    if record.get("status")=="in_progress":return "Contrôle en cours"
    return "Contrôle demandé • en attente"


def poll_requested():
    global check_state,requested_id
    run=requested_id
    if not run:return
    if time.monotonic()-requested_at>600:
        requested_id=None
        check_state="Résultat non confirmé"
        return
    data=read_url(api_url+f"/actions/runs/{run}")
    if requested_id!=run or data.get("id")!=run:return
    check_state=run_status(data)
    if data["status"]=="completed":requested_id=None

def health_worker(topic,stop):
    global last_scan, github_ok, last_success, check_state
    alarm=False
    next_update=0
    while not stop.is_set():
        try:
            data=read_url(api_url+"/actions/workflows/tracker.yml/runs?branch=main&per_page=30")
            runs=[r for r in data["workflow_runs"] if r.get("display_title") in
                  (None,"Release Tracker","Release Tracker / Check")]
            if runs and not requested_id and time.monotonic()-requested_at>600:
                check_state=run_status(runs[0])
            stamp=max((datetime.datetime.fromisoformat(r["updated_at"].replace("Z","+00:00")).timestamp()
                       for r in runs if r.get("conclusion")=="success"),default=last_success)
            late=time.time()-stamp>=2700
            github_ok, last_success = True, stamp
            last_scan=time.strftime("Dernier succès GitHub · %H h %M",time.localtime(stamp)) if stamp else "Succès GitHub non confirmé"
            if late and not alarm:
                notify(topic,"Aucune exécution réussie depuis 45 min. Vérifie GitHub Actions et cron-job.org.")
            alarm=late
        except Exception as exc:
            github_ok = False
            log("Vérification du suivi indisponible · "+type(exc).__name__)
        if time.monotonic()>=next_update:
            try:warn_expiry(topic)
            except Exception:log("Rappel d’expiration indisponible")
            try: update()
            except Exception as exc: log("Mise à jour indisponible · "+type(exc).__name__)
            next_update=time.monotonic()+86400
        deadline=time.monotonic()+180
        while not stop.is_set() and time.monotonic()<deadline:
            refresh_health.wait(min(25 if requested_id else 180,max(0,deadline-time.monotonic())))
            refresh_health.clear()
            if requested_id:
                try:poll_requested()
                except HTTPError as exc:
                    check_state="Limite GitHub • résultat en attente" if exc.code in (403,429) else "Résultat non confirmé"
                    exc.close()
                    if exc.code in (403,429):stop.wait(180)
                except Exception:check_state="Vérification interrompue • nouvel essai prévu"

def repo_name(value):
    text=value.strip()
    if "://" in text:
        u=urlsplit(text)
        if u.scheme!="https" or u.netloc.lower()!="github.com":
            raise ValueError()
        text=u.path.lstrip("/")
    name=text.rstrip("/").removesuffix(".git")
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[a-zA-Z0-9_.-]{1,100}",name) or name.split("/")[-1] in (".",".."):
        raise ValueError()
    return name

def add_message(topic,name,star,kind="add1"):
    secret=topic.encode("ascii")
    channel="rtadd-"+hmac.digest(secret,b"tracker/add/channel/v1","sha256").hex()[:48]
    key=hmac.digest(secret,b"tracker/add/key/v1","sha256")
    body=f"{kind}|{int(time.time())}|{os.urandom(12).hex()}|{int(star)}|{name}"
    return channel,body+"|"+hmac.digest(key,body.encode("ascii"),"sha256").hex()


dispatch_file=root/"Dispatch.dat"
token_url=("https://github.com/settings/personal-access-tokens/new?name=Release-Tracker-PC"
           "&target_name="+repo.split("/")[0]+"&expires_in=90&actions=write")

def expiration_header(res):
    global reported_expiration
    value=getattr(res,"headers",{}).get("GitHub-Authentication-Token-Expiration")
    if isinstance(value,str):
        try:
            token_days(value[:10])
            reported_expiration=value[:10]
        except ValueError:pass


def dispatch_check(token):
    global requested_id, check_state,requested_at
    if not re.fullmatch(r"github_pat_[A-Za-z0-9_]{20,250}",token): raise ValueError()
    request=Request(api_url+"/actions/workflows/tracker.yml/dispatches",
                    data=b'{"ref":"main"}',
                    headers={"X-GitHub-Api-Version":"2026-03-10","Authorization":"Bearer "+token,"User-Agent":"ReleaseTracker-PC",
                             "Content-Type":"application/json","Accept":"application/vnd.github+json"})
    with build_opener(NoRedirect).open(request,timeout=12) as res:
        if res.status not in (200,204): raise OSError()
        expiration_header(res)
        try:run=json.load(res).get("workflow_run_id") if res.status==200 else None
        except (ValueError,TypeError,AttributeError):run=None
        requested_id=run if type(run)==int and run>0 else None
        requested_at=time.monotonic()
        check_state="Contrôle demandé" if requested_id else "Demande acceptée • résultat non confirmé"
        refresh_health.set()

def probe_account(token):
    request=Request("https://api.github.com/user",
                    headers={"Authorization":"Bearer "+token,"User-Agent":"ReleaseTracker-PC",
                             "Accept":"application/vnd.github+json"})
    with build_opener(NoRedirect).open(request,timeout=12) as res:
        if res.status!=200 or not json.load(res).get("login"): raise OSError()
        expiration_header(res)

def token_status(mode, candidate=None):
    if mode=="replace":
        value=(candidate or "").strip()
        if not re.fullmatch(r"github_pat_[A-Za-z0-9_]{20,250}",value):
            return "bad","Format invalide","Utilise un jeton GitHub à granularité fine."
    else:
        try:
            value=protect(dispatch_file.read_bytes(),True).decode("ascii")
        except FileNotFoundError:
            return "bad","Aucun jeton enregistré","Les contrôles programmés restent actifs."
        except Exception:
            return "bad","Jeton illisible","Windows ne peut pas lire le jeton avec cette session."
    try:
        if mode=="probe":
            probe_account(value)
            return "ok","Jeton enregistré et actif","GitHub reconnaît le jeton. Teste la connexion pour vérifier les droits Actions."
        dispatch_check(value)
    except HTTPError as exc:
        headers=exc.headers or {}
        exc.close()
        if exc.code==401:
            return "bad","Jeton refusé","Le jeton est invalide, expiré ou révoqué."
        if exc.code==429 or (exc.code==403 and (headers.get("X-RateLimit-Remaining")=="0" or headers.get("Retry-After"))):
            return "wait","Limite GitHub atteinte","Réessaie plus tard."
        if exc.code in (403,404):
            return "wait","Accès refusé ou indisponible","Vérifie le dépôt sélectionné et les droits Actions en écriture."
        return "wait","Vérification impossible",f"GitHub a répondu HTTP {exc.code}. Réessaie plus tard."
    except ValueError:
        return "bad","Format illisible","Vérifie le jeton enregistré."
    except Exception:
        return "wait","Connexion non confirmée","Vérifie le réseau et réessaie. Le contrôle a pu être reçu."
    if mode=="replace":
        tmp=dispatch_file.with_suffix(".tmp")
        try:
            tmp.write_bytes(protect(value.encode("ascii")))
            tmp.replace(dispatch_file)
        except Exception:
            return "bad","Enregistrement impossible","GitHub a accepté le contrôle mais Windows n’a pas enregistré ce jeton."
    return "ok","Jeton enregistré et actif","GitHub a accepté le contrôle. Les droits Actions sont confirmés."

def sync_now():
    global check_state
    if not dispatch_file.is_file():
        check_state="Contrôle programmé • jeton absent"
        return "Contrôle sous 30 min. Active « Synchro immédiate » pour accélérer."
    try:
        dispatch_check(protect(dispatch_file.read_bytes(),True).decode("ascii"))
        return "Contrôle demandé à GitHub. Synchronisation en cours."
    except Exception:
        check_state="Demande non confirmée"
        return "Lancement immédiat non confirmé. Le contrôle programmé prendra le relais."

def edits_file(topic):
    return root/("Edits-"+hmac.digest(topic.encode(),b"local-edits","sha256").hex()[:32]+".dat")

def local_edits(topic):
    try:
        edits=json.loads(protect(edits_file(topic).read_bytes(),True))
        return {key:v for key,v in edits.items() if 0<=time.time()-v[3]<21600}
    except Exception: return {}

def write_edits(topic,edits):
    try:
        dest=edits_file(topic)
        tmp=dest.with_suffix(".tmp")
        tmp.write_bytes(protect(json.dumps(edits).encode()))
        tmp.replace(dest)
    except Exception: log("État provisoire indisponible")


def preview_changes(rows,edits,stamp):
    view={name.lower():[name,star,active] for name,star,active in rows}
    for key,(name,star,active,when,*flags) in list(edits.items()):
        if key in view:
            if view[key][2]==active and (not flags or view[key][1]==star) and stamp>when:
                del edits[key]
                continue
            view[key][2]=active
            if flags: view[key][1]=star
        else: view[key]=[name,star,active]
    return list(view.values())

def post_change(channel,message):
    req=Request("https://ntfy.sh/"+channel,data=message.encode("ascii"),
                headers={"Content-Type":"text/plain; charset=utf-8","Cache":"yes"})
    with build_opener(NoRedirect).open(req,timeout=12) as res:
        if not json.load(res).get("id"):raise OSError()

def private_edit(topic, name, star, kind):
    channel, body = add_message(topic, repo_name(name), star, kind)
    key = hmac.digest(topic.encode("ascii"), b"tracker/edit/v2", "sha256")
    iv = os.urandom(16)
    token = b"\x80" + int(time.time()).to_bytes(8, "big") + iv
    token += windows_cbc(key[16:], iv, body.encode("ascii"), encrypt=True)
    token += hmac.digest(key[:16], token, "sha256")
    return channel, "edit2|" + base64.urlsafe_b64encode(token).decode("ascii")

def windows_cbc(key, iv, data, encrypt=False):
    # AES-CBC with PKCS7 via the Windows CNG provider.
    b=c.WinDLL("bcrypt.dll",winmode=0x800)
    alg=c.c_void_p()
    handle=c.c_void_p()
    def check(code):
        if code: raise ValueError("AES")
    check(b.BCryptOpenAlgorithmProvider(c.byref(alg),"AES",None,0))
    try:
        check(b.BCryptGenerateSymmetricKey(alg,c.byref(handle),None,0,key,len(key),0))
        try:
            out=c.create_string_buffer(len(data)+16)
            size=c.c_ulong()
            operation = b.BCryptEncrypt if encrypt else b.BCryptDecrypt
            check(operation(handle,data,len(data),None,c.create_string_buffer(iv),len(iv),
                                  out,len(out),c.byref(size),1))
            return out.raw[:size.value]
        finally:
            b.BCryptDestroyKey(handle)
    finally:
        b.BCryptCloseAlgorithmProvider(alg,0)

def decode_list(token,topic,dashboard=False):
    import zlib
    key=hmac.digest(topic.encode("ascii"),b"tracker/list/key/"+(b"v2" if dashboard else b"v1"),"sha256")
    raw=base64.b64decode(token,altchars=b"-_",validate=True)
    if len(raw)<73 or raw[0]!=128 or not hmac.compare_digest(raw[-32:],hmac.digest(key[:16],raw[:-32],"sha256")):
        raise ValueError()
    stamp=int.from_bytes(raw[1:9],"big")
    packed=windows_cbc(key[16:],raw[9:25],raw[25:-32])
    stream=zlib.decompressobj()
    unpacked=stream.decompress(packed,4*1024*1024)
    if not stream.eof or stream.unused_data:raise ValueError("Liste invalide")
    rows=json.loads(unpacked)
    if not isinstance(rows,list):raise ValueError()
    for row in rows:
        if len(row)!=(4 if dashboard else 3): raise ValueError()
        name,star,active=row[:3]
        if repo_name(name)!=name or type(star)!=bool or type(active)!=bool: raise ValueError()
        if dashboard:
            meta=row[3]
            if not isinstance(meta.get("tag",""),str) or type(meta.get("checked",0))!=int: raise ValueError()
            if not 0<=meta.get("checked",0)<=stamp+300: raise ValueError()
            if meta.get("published"): publication(meta)
    return stamp,rows

def fetch_list(topic,dashboard=False):
    version=b"v2" if dashboard else b"v1"
    channel="rtlist-"+hmac.digest(topic.encode("ascii"),b"tracker/list/channel/"+version,"sha256").hex()[:48]
    cache=root/(channel+".bin")
    groups={}
    candidates=[]
    cached=None
    try:
        cached=cache.read_bytes()
        candidates.append(cached)
    except OSError: pass
    try:
        with build_opener(NoRedirect).open("https://ntfy.sh/"+channel+"/json?poll=1&since=12h",timeout=12) as res:
            # Keep complete recent snapshots even when the 12 h feed exceeds one MiB.
            for line in res.read(8*1024*1024).splitlines():
                try:
                    event=json.loads(line)
                    if event.get("topic")!=channel or event.get("event")!="message": continue
                    tag,ident,index,count,part=event["message"].split("|")
                    i,n=int(index),int(count)
                    if tag!="list1" or not 0<=i<n<=32: continue
                    parts=groups.setdefault((ident,n),{})
                    parts[i]=part.encode("ascii")
                    if len(parts)==n:
                        token=b"".join(parts[j] for j in range(n))
                        if hashlib.sha256(token).hexdigest()[:24]==ident: candidates.append(token)
                except (KeyError,ValueError,TypeError,AttributeError): continue
    except Exception:
        if not candidates: raise
    latest=None
    for token in reversed(candidates):
        if latest and token==latest[2]:continue
        # The timestamp is authenticated by decode_list before a candidate can win.
        if latest:
            try: candidate_stamp=int.from_bytes(base64.urlsafe_b64decode(token[:12])[1:9],"big")
            except ValueError: continue
            if candidate_stamp<=latest[0]:continue
        try: stamp,rows=decode_list(token,topic,dashboard)
        except Exception: continue
        if stamp<=time.time()+300 and (not latest or stamp>latest[0]):
            latest=(stamp,rows,token)
    if not latest: raise ValueError()
    if latest[2]==cached:return latest[:2]
    try:
        tmp=cache.with_suffix(".tmp")
        tmp.write_bytes(latest[2])
        tmp.replace(cache)
    except OSError: pass
    return latest[:2]

def publication(meta):
    value = meta.get("published")
    return datetime.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() if value else 0

def dashboard_data(topic):
    try:
        stamp, rows = fetch_list(topic, True)
    except (OSError, ValueError):
        stamp, rows = fetch_list(topic)
    details = {r[0].lower():r[3] for r in rows if len(r)==4}
    edits = local_edits(topic)
    count = len(edits)
    view = preview_changes([r[:3] for r in rows], edits, stamp)
    if len(edits)!=count:
        write_edits(topic, edits)
    return stamp, [r+[details.get(r[0].lower(), {})] for r in view], set(edits)

def translate_notes(text):
    # Small offline glossary. Unrecognized phrases remain visible in the original language.
    words = {
        "breaking changes":"Changements incompatibles","what's new":"Nouveautés",
        "new features":"Nouvelles fonctionnalités", "bug fixes":"Corrections de bugs",
        "fixed a crash":"Correction d’un plantage", "on startup":"au démarrage",
        "on launch":"au lancement", "when loading":"au chargement de",
        "improved performance":"Amélioration des performances",
        "performance improvements":"Améliorations des performances",
        "stability improvements":"Améliorations de la stabilité",
        "known issues":"Problèmes connus", "release notes":"Notes de version",
        "full changelog":"Historique complet", "installation instructions":"Instructions d’installation",
        "user interface":"Interface utilisateur","keyboard shortcuts":"raccourcis clavier",
        "save files":"fichiers de sauvegarde","memory leak":"fuite de mémoire",
        "improvements":"Améliorations","changes":"Modifications","fixes":"Correctifs",
        "added":"Ajout", "removed":"Suppression", "fixed":"Correction", "updated":"Mise à jour",
        "improved":"Amélioration","settings":"paramètres","compatibility":"compatibilité",
        "translations":"traductions", "dependencies":"dépendances",
    }
    pattern=r"\b(?:"+"|".join(map(re.escape,words))+r")\b"
    return re.sub(pattern,lambda m:words[m[0].lower()],text,flags=re.I|re.ASCII)


def portable_settings(settings):
    return {"format":1, "notify":bool(settings.get("notify")), "order":settings.get("order","Nom")
            if settings.get("order") in ("Nom","Publication","Favoris","Contrôle") else "Nom"}


def import_settings(data):
    if (not isinstance(data,dict) or data!=portable_settings(data) or type(data.get("notify"))!=bool
            or type(data.get("format"))!=int):
        raise ValueError()
    return {key:data[key] for key in ("notify","order")}


def token_days(value):
    if not value:return None
    return (datetime.date.fromisoformat(value)-datetime.date.today()).days


def warn_expiry(topic):
    days=token_days(preferences.get("expires"))
    if days is None or days>14 or not dispatch_file.is_file():return
    stage=14 if days>7 else 7 if days>1 else 1 if days==1 else 0
    marker=f"{preferences['expires']}/{stage}"
    if preferences.get("expiry_warning")==marker:return
    today=datetime.date.today().isoformat()
    if preferences.get("warned")==today:return
    notify(topic, "Jeton GitHub à renouveler." if days<=0 else f"Le jeton GitHub expire dans {days} j.")
    preferences["warned"]=today
    preferences["expiry_warning"]=marker
    save_desktop_settings()


def renamed_source(name,meta):
    link=meta.get("url")
    if not link or not valid_link(link,False):return ""
    candidate="/".join(link.split("/")[3:5])
    return candidate if candidate.lower()!=name.lower() else ""


def diagnostics(rows,stamp,now):
    checks=[]
    if not online.is_set():checks.append("ntfy en reconnexion")
    if github_ok is False:checks.append("API GitHub indisponible")
    if last_success and now-last_success>=2700:checks.append("Aucun succès GitHub depuis 45 min")
    if not stamp or now-stamp>=2700:checks.append("Liste absente ou ancienne")
    errors=sum(bool(r[2] and r[3].get("failed")) for r in rows)
    moved=sum(bool(renamed_source(r[0],r[3])) for r in rows)
    if errors:checks.append(f"{errors} dépôt(s) inaccessible(s)")
    if moved:checks.append(f"{moved} changement(s) d’adresse à vérifier")
    days=token_days(preferences.get("expires"))
    if days is not None and days<=7:checks.append("Renouveler le jeton GitHub")
    return checks


def manifest_version(name,raw):
    try:
        value=raw.decode("utf-8-sig").strip()
        if name.endswith(".json"):
            record=json.loads(value)
            value=record.get("version") if isinstance(record,dict) else None
        return value if isinstance(value,str) and re.fullmatch(r"[a-zA-Z0-9._+-]{1,100}",value) else ""
    except (ValueError,TypeError):
        return ""


VERSION_FILES=("version.txt","version.json","manifest.json","package.json")


def local_version(directory):
    for name in VERSION_FILES:
        path=directory/name
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size>65536:continue
            result=manifest_version(name,path.read_bytes())
            if result:return result
        except OSError:continue
    return ""




def compare_versions(local,remote):
    if not local or not remote:return "Version inconnue"
    def parts(value):
        if not re.fullmatch(r"[vV]?\d+(\.\d+){0,4}",value):return None
        values=list(map(int,value.lstrip("vV").split(".")))
        return values+[0]*(5-len(values))
    a,b=parts(local),parts(remote)
    if local==remote or (a and a==b):return "À jour"
    if not a or not b:return "Comparaison manuelle"
    return "Mise à jour disponible" if a<b else "Version locale plus récente"


def check_directory(path):
    if not path.is_absolute() or path.parent==path or not path.is_dir() or path.resolve()!=path:
        raise ValueError()
    if path.drive.startswith("\\\\"):raise ValueError()
    if root.resolve().is_relative_to(path) or path.is_relative_to(root.resolve()):raise ValueError()


def checked_files(directory):
    check_directory(directory)
    total=0
    def fail(error):raise error
    for parent,dirs,files in os.walk(directory,onerror=fail):
        for name in dirs+files:
            path=Path(parent)/name
            if path.is_symlink() or getattr(path.lstat(),"st_file_attributes",0)&1024:raise ValueError()
        for name in files:
            path=Path(parent)/name
            total+=path.stat().st_size
            if total>4*cap:raise ValueError()
            yield path.relative_to(directory)


def plan_archive(archive,tag):
    files={}
    if len(archive.infolist())>10000 or sum(i.file_size for i in archive.infolist())>cap:
        raise ValueError()
    for info in archive.infolist():
        parts=info.filename.removesuffix("/").split("/")
        if (info.flag_bits&1 or (info.external_attr>>16)&0o170000==0o120000 or
                any(not re.fullmatch(r"[\w .()+-]{1,120}",p) or p.endswith((" ",".")) or
                    re.fullmatch(r"(?i)(con|prn|aux|nul|com[\d¹²³]|lpt[\d¹²³]) *(\..*)?",p) for p in parts)):
            raise ValueError()
        if info.is_dir():continue
        rel=Path(*parts)
        key=str(rel).casefold()
        if key in files:raise ValueError()
        files[key]=(rel,info)
    versions=[name for name in VERSION_FILES if name in files]
    if not versions:raise ValueError()
    version=files[versions[0]][1]
    if version.file_size>65536 or compare_versions(manifest_version(versions[0],archive.read(version)),tag)!="À jour":
        raise ValueError()
    return files


def copy_snapshot(directory,output):
    for rel in checked_files(directory):
        target=output/rel
        target.parent.mkdir(parents=True,exist_ok=True)
        with (directory/rel).open("rb") as src,target.open("xb") as dest:
            shutil.copyfileobj(src,dest)


def preview_files(directory,path,tag,digest):
    if not digest or path.is_symlink() or file_hash(path)!=digest:raise ValueError()
    originals={str(p).casefold():p for p in checked_files(directory)}
    preview=[]
    with zipfile.ZipFile(path) as archive:
        for key,(relative,info) in plan_archive(archive,tag).items():
            action="Nouveau"
            if key in originals:
                target=directory/originals[key]
                action="Conflit"
                if target.stat().st_size==info.file_size:
                    hashed=hashlib.sha256()
                    with archive.open(info) as stream:
                        for block in iter(lambda:stream.read(262144),b""):hashed.update(block)
                    if "sha256:"+hashed.hexdigest()==file_hash(target):action="Identique"
            preview.append([str(originals.get(key,relative)),action])
    return preview


def require_space(directory,amount):
    if shutil.disk_usage(directory).free<amount+64*1024**2:raise OSError("Espace disque insuffisant")


def prepare_update(directory,path,tag,digest,approved=None):
    """Prepare a separate portable copy. Never write into the selected installation."""
    check_directory(directory)
    if not digest or path.is_symlink() or file_hash(path)!=digest:raise ValueError()
    with zipfile.ZipFile(path) as archive:
        files=plan_archive(archive,tag)
        originals=list(checked_files(directory))
        conflicts={str(p) for p in originals if str(p).casefold() in files}
        if approved is None:return conflicts
        if approved!=conflicts or file_hash(path)!=digest:raise ValueError()
        require_space(directory.parent,2*sum((directory/p).stat().st_size for p in originals)+sum(i.file_size for _,i in files.values()))
        container=Path(tempfile.mkdtemp(prefix="RT-",dir=directory.parent))
        backup,stage=container/"Sauvegarde",container/"Préparation incomplète"
        backup.mkdir()
        copy_snapshot(directory,backup)
        stage.mkdir()
        for rel in checked_files(backup):
            if str(rel) in conflicts:continue
            target=stage/rel
            target.parent.mkdir(parents=True,exist_ok=True)
            with (backup/rel).open("rb") as src,target.open("xb") as dest:
                shutil.copyfileobj(src,dest)
        for rel,info in files.values():
            target=stage/rel
            target.parent.mkdir(parents=True,exist_ok=True)
            with archive.open(info) as src,target.open("xb") as dest:
                shutil.copyfileobj(src,dest)
            if os.name=="nt":
                Path(str(target)+":Zone.Identifier").write_text("[ZoneTransfer]\nZoneId=3\n")
        ready=container/"Nouvelle version"
        stage.rename(ready)
        return backup,ready


def restore_snapshot(backup):
    check_directory(backup)
    require_space(backup.parent,sum((backup/p).stat().st_size for p in checked_files(backup)))
    target=Path(tempfile.mkdtemp(prefix="Restauration-",dir=backup.parent))
    copy_snapshot(backup,target)
    return target


def demo_data(now):
    names = ("Orbite", "Prisme", "Quartz", "Atlas", "Nova", "Lumen", "Onde", "Iris",
             "Boréal", "Mistral", "Pixel", "Aube", "Rivage", "Halo", "Delta")
    rows, alerts = [], []
    for i, name in enumerate(names):
        stamp = now-3600*(1+i*i)
        tag = f"v{1+i%4}.{(i*7+4)%10}.{i%3}"
        meta = dict(tag=tag, checked=now-427, beta=i in (2,7),summary="Amélioration des performances et corrections de stabilité.",
                    published=datetime.datetime.fromtimestamp(stamp, datetime.timezone.utc).isoformat())
        project="demo/"+name.replace("é","e")
        if i%3!=2:meta["archive"]=f"https://github.com/{project}/releases/download/{tag}/exemple.zip"
        rows.append([project, i!=10, True, meta])
        if i<6:
            alerts.append([str(i),stamp,name, "Préversion" if meta["beta"] else "Version stable"])
            alerts[-1][-1] += "   ·   "+tag+"\nAméliorations de la stabilité et des performances."
    return now-427, rows, alerts[::-1]


def clock_text(stamp, now):
    if not stamp:
        return "En attente"
    seconds = int(stamp+1800-now)
    if seconds<=0:
        return "En attente du contrôle"
    return f"Dans {seconds//60:02d} min {seconds%60:02d} s"


def date_text(stamp, fmt="%d/%m/%Y"):
    return time.strftime(fmt, time.localtime(stamp)) if stamp else "—"


def submit_batch(topic,rows,kind):
    if not 1<=len(rows)<=10:raise ValueError()
    sent=[]
    edits=local_edits(topic)
    for name,star,active,meta in rows:
        try:
            name=repo_name(name)
            if kind=="add1":
                info=read_url("https://api.github.com/repos/"+name)
                if info.get("private") is not False or info.get("disabled") or info.get("full_name","").lower()!=name.lower():
                    continue
            post_change(*private_edit(topic,name,star,kind))
            edits[name.lower()]=[name,star,active,int(time.time()),True]
            sent.append([name,star,active,meta])
        except HTTPError as exc:
            exc.close()
            if exc.code in (403,429):break
        except (OSError,ValueError):continue
    if not sent:raise ValueError()
    write_edits(topic,edits)
    return sent,f"{len(sent)}/{len(rows)} transmis. "+sync_now()


def tray(stop,requests,preview=False,*,hidden=False,unified=False):
    from ctypes import wintypes as w
    user=c.windll.user32
    shell=c.windll.shell32
    P=c.c_void_p
    I=c.c_ssize_t
    callback=c.WINFUNCTYPE(I,P,w.UINT,w.WPARAM,w.LPARAM)
    class WC(c.Structure):
        _fields_=[("style",w.UINT),("proc",callback),("a",c.c_int),("b",c.c_int),("instance",P),
                  ("icon",P),("cursor",P),("bg",P),("menu",w.LPCWSTR),("name",w.LPCWSTR)]
    class NI(c.Structure):
        _fields_=[("size",w.DWORD),("hwnd",P),("id",w.UINT),("flags",w.UINT),("msg",w.UINT),
                  ("icon",P),("tip",c.c_wchar*128),("state",w.DWORD),("mask",w.DWORD),
                  ("text",c.c_wchar*256),("timeout",w.UINT),("title",c.c_wchar*64),
                  ("info",w.DWORD),("guid",c.c_ubyte*16),("balloon",P)]
    for fn in (user.CreateWindowExW,user.LoadIconW,user.CreatePopupMenu,c.windll.kernel32.GetModuleHandleW):
        fn.restype=P
    user.DefWindowProcW.restype=I
    user.DefWindowProcW.argtypes=[P,w.UINT,w.WPARAM,w.LPARAM]
    restart=user.RegisterWindowMessageW("TaskbarCreated")
    data=NI()
    @callback
    def handler(hwnd,msg,wp,lp):
        if msg==restart and not hidden:
            shell.Shell_NotifyIconW(0,c.byref(data))
            return 0
        if msg==0x8062 and lp==0x203:
            requests.put(0)
            return 0
        if msg==0x8062 and lp==0x205:
            menu=P(user.CreatePopupMenu())
            try:
                options=[label, "Historique des alertes","Dossier des ZIP","Journal de connexion","Modifier la liste GitHub initiale",
                         "Quitter", last_scan,"Rouvrir le dernier ZIP","Rouvrir la dernière page","Voir les contrôles GitHub","Ajouter un dépôt…","Mes dépôts…","Synchro immédiate…"]
                options.extend(["Ouvrir Release Tracker"+(" · Aperçu" if preview else ""),"Téléchargements","Paramètres"])
                for i in ([14,12,11,15,2,16,6] if preview or unified else [14,1,7,12,11,15,13,8,9,2,3,10,5,4,16,6]):
                    text=options[i-1]
                    user.AppendMenuW(menu,1 if i in (1,7) or (i==8 and not last_file) or (i==9 and not last_link) else 0,i,text)
                pos=w.POINT()
                user.GetCursorPos(c.byref(pos))
                user.SetForegroundWindow(P(hwnd))
                selected=user.TrackPopupMenu(menu,0x102,pos.x,pos.y,0,P(hwnd),None)
                pages={14:0,12:1,15:2,2:3,16:4,11:5,13:6}
                if selected in pages: requests.put(pages[selected])
                if selected==3:
                    folder.mkdir(parents=True,exist_ok=True)
                    os.startfile(str(folder))
                if selected==4: os.startfile(str(journal))
                if selected==5: os.startfile("https://github.com/"+repo+"/settings/secrets/actions/WATCH_LIST")
                if selected==6: stop.set()
                if selected==8 and last_file and last_file.is_file(): os.startfile(str(last_file))
                if selected==9 and last_link: os.startfile(last_link)
                if selected==10: os.startfile("https://github.com/"+repo+"/actions")
            finally:user.DestroyMenu(menu)
            return 0
        return user.DefWindowProcW(hwnd,msg,wp,lp)
    inst=c.windll.kernel32.GetModuleHandleW(None)
    wc=WC(8,handler,0,0,inst,None,None,None,None,"ReleaseTrackerWindow71" if unified else "ReleaseTrackerWindow6")
    if not user.RegisterClassW(c.byref(wc)):raise c.WinError()
    hwnd=user.CreateWindowExW(0,wc.name,"Release Tracker",0,0,0,0,0,None,None,P(inst),None)
    if not hwnd:raise c.WinError()
    data.size=c.sizeof(data)
    data.hwnd=hwnd
    data.id=1
    data.flags=7
    data.msg=0x8062
    msg=w.MSG()
    last=None
    added=False
    try:
        while not stop.is_set():
            user.MsgWaitForMultipleObjectsEx(0,None,450,0x04ff,4)
            while user.PeekMessageW(c.byref(msg),None,0,0,1):
                user.TranslateMessage(c.byref(msg))
                user.DispatchMessageW(c.byref(msg))
            count=len(manager.snapshot()) if manager else 0
            current=(online.is_set(),label,count,tray_image)
            if not hidden and current!=last:
                data.icon=tray_image or user.LoadIconW(None,32516 if current[0] else 32515)
                data.tip=("Release Tracker · "+("En écoute" if current[0] else "Reconnexion")+" · "+label+(f" · {count} transfert(s)" if count else ""))[:125]
                if preview:data.tip="Release Tracker 6.5 · Aperçu hors ligne"
                added=bool(shell.Shell_NotifyIconW(1 if added else 0,c.byref(data)))
                if added:last=current
    finally:
        if added:shell.Shell_NotifyIconW(2,c.byref(data))
        if tray_image:user.DestroyIcon(P(tray_image))
        user.DestroyWindow(P(hwnd))
        user.UnregisterClassW(wc.name,P(inst))


class Instance:
    """Atomic per-session ownership. A relaunch signals the owner, even during startup."""
    def __init__(self, preview, scope="ReleaseTrackerPC.65", show=True):
        self.api = c.WinDLL("kernel32", use_last_error=True)
        create = self.api.CreateEventW
        create.argtypes = [c.c_void_p, c.c_int, c.c_int, c.c_wchar_p]
        create.restype = c.c_void_p
        prefix = "Local\\" + scope + (".Preview" if preview else ".Desktop")
        self.signal = c.c_void_p(create(None,0,0,prefix+".Show"))
        if not self.signal: raise c.WinError()
        c.set_last_error(0)
        self.owner = c.c_void_p(create(None,1,0,prefix+".Owner"))
        self.primary = c.get_last_error()!=183
        if not self.owner: raise c.WinError()
        if not self.primary and show:
            self.api.SetEvent(self.signal)

    def requested(self, timeout=0):
        return self.api.WaitForSingleObject(self.signal,timeout)==0

    def close(self):
        self.api.CloseHandle(self.owner)
        self.api.CloseHandle(self.signal)


def start(preview):
    global instance
    instance=Instance(preview,show=not auto)
    launch=None
    try:
        if instance.primary:
            if preview:desktop(threading.Event())
            else:launch=main()
        elif {"--install-v6","--rollback-v6"}.intersection(sys.argv):
            raise RuntimeError("Récepteur V6 déjà actif")
    finally:instance.close()
    if launch:
        subprocess.Popen(launch,creationflags=subprocess.CREATE_NO_WINDOW,cwd=root)


instance=None


def taskbar_identity(preview):
    """Identify the hosted app before either the native tray or Qt creates a window."""
    if sys.platform!="win32":return
    name="ReleaseTracker.Windows.Preview" if preview else "ReleaseTracker.Windows.Desktop"
    setter=c.windll.shell32.SetCurrentProcessExplicitAppUserModelID
    setter.argtypes=[c.c_wchar_p]
    setter.restype=c.c_long
    return setter(name)==0


def desktop(stop,topic=None):
    preview=topic is None
    taskbar_identity(preview)
    requests=queue.Queue()
    def run_tray():
        try:tray(stop,requests,preview)
        except Exception:
            if not preview:log("Icône indisponible")
            requests.put(0)
    thread=threading.Thread(target=run_tray,daemon=True)
    thread.start()
    if instance:
        def listen_show():
            while not stop.is_set():
                if instance.requested(400):requests.put(0)
        listener=threading.Thread(target=listen_show,daemon=True)
        listener.start()
    if preview or not preferences.get("background",True) or not auto:requests.put(0)
    while not stop.is_set() and requests.empty():
        stop.wait(.20)
    if not stop.is_set():
        from desktop65 import Window,application
        qt=application()
        panel=Window(sys.modules[__name__],stop,requests,topic)
        panel.reveal()
        qt.exec()
    stop.set()
    thread.join(timeout=1)
    if instance:listener.join(timeout=1)


def main():
    global download_topic,manager
    if os.name!='nt': raise OSError('Windows requis')
    import winreg
    api=c.WinDLL('kernel32',use_last_error=True)
    api.CreateEventW.restype=c.c_void_p
    c.set_last_error(0)
    handle=c.c_void_p(api.CreateEventW(None,1,0,r'Local\ReleaseTrackerPC.Silent.3'))
    exists=c.get_last_error()==183
    if not handle: raise c.WinError()
    if exists:
        api.CloseHandle(handle)
        if "--install-v6" in sys.argv or "--rollback-v6" in sys.argv:
            raise RuntimeError("Récepteur déjà actif")
        return
    if "--rollback-v6" in sys.argv:
        import migration65
        rt=sys.modules[__name__]
        try:migration65.rollback(rt,migration65.Startup(rt))
        finally:api.CloseHandle(handle)
        print("Démarrage précédent rétabli. Profils conservés.")
        return
    if '--remove' in sys.argv or '--stop' in sys.argv:
        if '--remove' in sys.argv:
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,RUN,0,winreg.KEY_READ|winreg.KEY_SET_VALUE) as k:
                try:
                    if str(script).lower() in winreg.QueryValueEx(k,NAME)[0].lower():
                        winreg.DeleteValue(k,NAME)
                except FileNotFoundError: pass
            settings.unlink(missing_ok=True)
            script.unlink(missing_ok=True)
            dispatch_file.unlink(missing_ok=True)
            (root/"Desktop.dat").unlink(missing_ok=True)
            for f in root.glob("Edits-*.dat"): f.unlink(missing_ok=True)
        return
    installing="--install-v6" in sys.argv and not zipfile.is_zipfile(sys.argv[0])
    topic,extra=load_profile(installing)
    if not auto and (not zipfile.is_zipfile(sys.argv[0]) or "--setup" in sys.argv):
        if c.windll.user32.FindWindowW('ReleaseTrackerPC.Native.2',None):
            input("Quitte l’ancien Release Tracker près de l’horloge, puis appuie sur Entrée.")
            if c.windll.user32.FindWindowW('ReleaseTrackerPC.Native.2',None): return
        if installing:
            import migration65
            if not topic and (legacy_root/"Receiver.pyw").exists():
                raise ValueError("Profil précédent illisible")
            if not topic:
                import getpass
                topic=getpass.getpass('Sujet ntfy (masqué) : ').strip()
            rt=sys.modules[__name__]
            migration65.install(rt,topic,extra,migration65.Startup(rt))
        else:
            raise ValueError("Utiliser le profil V6 déjà installé")
        api.CloseHandle(handle)
        exe=Path(sys.executable).with_name('pythonw.exe')
        return [str(exe),'-I',str(script),'--background']
    if not valid(topic): raise ValueError('Profil absent')
    load_desktop_settings()
    download_topic=topic
    stop=threading.Event()
    def halt():
        api.WaitForSingleObject(handle,0xffffffff)
        stop.set()
    threading.Thread(target=halt,daemon=True).start()
    from transfers65 import Manager
    manager=Manager(sys.modules[__name__],stop)
    manager.start()
    receiver=Receiver(topic,persistent=True)
    threading.Thread(target=receiver.listen,args=(stop,os.startfile),daemon=True).start()
    for worker in (history_worker,health_worker):
        threading.Thread(target=worker,args=(topic,stop),daemon=True).start()
    try: desktop(stop,topic)
    except Exception as exc:
        log("Icône indisponible · "+type(exc).__name__)
        stop.wait()
    log('Arrêt')

if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parent))

if __name__=='__main__' and ('--preview' in sys.argv or
        (Path(__file__).resolve()!=script.resolve() and not {"--install-v6","--rollback-v6"}.intersection(sys.argv))):
    start(True)
elif __name__=='__main__':
    try: start(False)
    except Exception as exc:
        if "--install-v6" in sys.argv or "--rollback-v6" in sys.argv:
            raise SystemExit("Bascule interrompue • vérifier le profil, le paquet et les instances actives.") from None
        log('Démarrage impossible · '+type(exc).__name__)
        if not auto and sys.stdin:
            input('Erreur : '+type(exc).__name__+' · Entrée pour quitter.')
