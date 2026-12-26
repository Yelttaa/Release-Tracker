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
root = Path(os.environ.get("LOCALAPPDATA", ".")) / NAME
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
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,RUN,0,
            winreg.KEY_READ | (winreg.KEY_SET_VALUE if enabled is not None else 0)) as key:
        try:current=winreg.QueryValueEx(key,NAME)[0]
        except FileNotFoundError:current=""
        if enabled is None:return str(script).casefold() in current.casefold()
        if current and str(script).casefold() not in current.casefold():raise ValueError()
        if enabled:
            exe=Path(sys.executable).with_name("pythonw.exe")
            winreg.SetValueEx(key,NAME,0,winreg.REG_SZ,f'"{exe}" -I "{script}" --background')
        elif current:winreg.DeleteValue(key,NAME)


def configure(enabled, topic="", extra=False):
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_SET_VALUE) as k:
        if not enabled:
            try: winreg.DeleteValue(k, NAME)
            except FileNotFoundError: pass
            settings.unlink(missing_ok=True)
            return
        exe = Path(sys.executable).with_name("pythonw.exe")
        if not exe.is_file():
            raise FileNotFoundError("pythonw.exe")
        command = f'"{exe}" -I "{script}" --background'
        if len(command) >= 260: raise ValueError("Chemin trop long")
        data = protect(json.dumps([topic,extra]).encode())
        root.mkdir(parents=True,exist_ok=True)
        for dest,content in [(script,local_bundle()),(settings,data)]:
            tmp=dest.with_suffix(".tmp")
            tmp.write_bytes(content)
            tmp.replace(dest)
        winreg.SetValueEx(k, NAME, 0, winreg.REG_SZ, command)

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

def load_profile():
    import winreg
    for p in (settings, None, root/'profile.dat'):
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
        self.seen.append(mid)
        self.cursor=mid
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
        if self.persistent:
            preferences["received"]=list(self.seen)
            delayed=age>=90 or event["time"]<self.start
            if delayed:
                waiting=preferences.get("inbox",[])
                preferences["inbox"]=(waiting+[[event["time"],payload]])[-25:]
            save_desktop_settings()
            if delayed:return
        tick=time.monotonic()
        while self.opens and tick-self.opens[0]>=10: self.opens.popleft()
        if len(self.opens)>=12:
            log('Limite de 12 ouvertures en 10 secondes')
            return
        self.opens.append(tick)
        if download:
            log(enqueue(link))
            return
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
VERSION=650
import queue,hashlib
from urllib.parse import quote,unquote
from http.client import IncompleteRead
import base64, datetime, zipfile, tempfile
from urllib.parse import urlsplit
from urllib.request import Request
from urllib.error import URLError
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
jobs=queue.Queue(maxsize=100)
pending=set()
last_file=None
last_link=None
last_scan="Contrôle GitHub en attente"
cap=1024**3

# One worker owns the transfer. Control events are shared with the desktop.
transfer_pause = threading.Event()
transfer_cancel = threading.Event()
current_url = None
progress = (0,0,0)
remote_open = set()
completed = {}
preferences = {}
profile_lock = threading.Lock()
download_topic = None


def load_desktop_settings():
    global preferences,completed
    try:
        data=json.loads(protect((root/"Desktop.dat").read_bytes(),True))
        preferences=data["preferences"]
        completed=data["completed"]
    except FileNotFoundError: pass
    except Exception:log("Paramètres du bureau illisibles")


def save_desktop_settings():
    with profile_lock:
        tmp=root/"Desktop.tmp"
        tmp.write_bytes(protect(json.dumps(dict(preferences=preferences,completed=completed)).encode()))
        tmp.replace(root/"Desktop.dat")


def safe_archive(name,url):
    if not isinstance(url,str) or len(url)>650: return False
    if not url.lower().startswith("https://github.com/"+name.lower()+"/releases/download/"):return False
    return bool(valid_link(url,True))


def eligible(rows, updates_only=False):
    for name,_,active,meta in rows:
        if updates_only and compare_versions(meta.get("local"),meta.get("tag"))!="Mise à jour disponible":
            continue
        url=meta.get("archive")
        ignored=meta.get("tag") and meta.get("rule",{}).get("ignore")==meta["tag"]
        if active and not ignored and not meta.get("failed") and safe_archive(name,url):
            yield name,url


def scan_zip(path):
    if os.name!="nt":return False
    tool=Path(os.environ["ProgramFiles"])/"Windows Defender"/"MpCmdRun.exe"
    try:
        result=subprocess.run([str(tool),"-Scan","-ScanType","3","-File",str(path),"-DisableRemediation"],
            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            timeout=180,creationflags=subprocess.CREATE_NO_WINDOW)
        return result.returncode==0 and path.is_file()
    except (OSError,subprocess.TimeoutExpired):
        return False


def wait_transfer():
    while transfer_pause.is_set() and not transfer_cancel.wait(.25):
        pass
    if transfer_cancel.is_set():raise DownloadError("Annulé")


def transfer_status(total,size,speed):
    if not size:return ""
    eta=f"   ·   {int((size-total)/speed)} s restantes" if speed else ""
    return f"{100*total//size} %   ·   {speed/1048576:.1f} Mo/s"+eta


def finish_download(path,description,managed,launch):
    global label,last_file
    if managed:
        wait_transfer()
        label="Analyse par Windows Defender"
        if not scan_zip(path):
            raise DownloadError("Analyse Defender non validée · ouverture bloquée")
        wait_transfer()
    if launch:
        open_archive(path,description)
    else:
        last_file=path
        label=description+" · Analyse terminée"
    return path


manager=None

def enqueue(url,launch=True):
    if manager:return manager.add(url,launch)
    with lock:
        if url in pending: return "ZIP déjà en cours"
        if jobs.full(): return "File pleine · réessaie plus tard"
        pending.add(url)
        if launch:remote_open.add(url)
        jobs.put_nowait(url)
        return "ZIP ajouté à la file"

def download_worker(stop):
    global label,current_url,progress
    while not stop.is_set():
        try: url=jobs.get(timeout=.5)
        except queue.Empty: continue
        progress=(0,0,0)
        transfer_cancel.clear()
        transfer_pause.clear()
        current_url=url
        saved=None
        try:
            for attempt in range(3):
                if stop.is_set(): return
                try:
                    name="/".join(url.split("/")[3:5]).lower()
                    dest=Path(preferences.get("folders",{}).get(name,folder))
                    saved=download_zip(url,dest,url in remote_open,True)
                    break
                except (URLError,TimeoutError,ConnectionError,IncompleteRead) as exc:
                    if isinstance(exc,HTTPError) and exc.code not in (408,429,500,502,503,504): raise
                    if attempt==2: raise
                    label=f"Nouvel essai {attempt+2}/3"
                    log(label)
                    if stop.wait(3*(attempt+1)): return
        except Exception as exc:
            label="Échec du ZIP · "+("HTTP "+str(exc.code) if isinstance(exc,HTTPError) else
                   str(exc) if isinstance(exc,DownloadError) else type(exc).__name__)
        finally:
            with lock:
                pending.discard(url)
                remote_open.discard(url)
            current_url=None
            jobs.task_done()
            log(label)
            if not stop.is_set():
                completed.pop(url,None)
                try:digest=file_hash(saved) if saved else ""
                except OSError:digest=""
                completed[url]=[int(time.time()),label,str(saved) if saved else "",digest]
                while len(completed)>100:completed.pop(next(iter(completed)))
                try:save_desktop_settings()
                except OSError:log("Historique des ZIP indisponible")
                if saved and preferences.get("notify") and download_topic:
                    try:notify(download_topic,"Téléchargement terminé sur le PC.")
                    except Exception:log("Confirmation de téléchargement indisponible")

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

def open_archive(path,description):
    global label,last_file
    last_file=path
    try:
        os.startfile(str(path),"open")
        label=description+" · Ouverture demandée"
    except OSError:
        label="ZIP disponible · Ouverture impossible"

def download_zip(url,destination=None,launch=True,managed=False):
    global label,progress
    dest=destination or folder
    label="Vérification du ZIP sur GitHub"
    size,expected=metadata(url)
    if not 0<size<=cap: raise DownloadError("Taille hors limite (1 Gio)")
    dest.mkdir(parents=True,exist_ok=True)
    name=re.sub(r"[^a-zA-Z0-9._-]+","-",unquote(url.rsplit("/",1)[1])[:-4])[:68]
    base="RT-"+url.split("/")[4][:32]+"-"+name
    if expected:
        existing=dest/(base+"-"+expected[7:19]+".zip")
        if existing.is_file() and not existing.is_symlink() and existing.stat().st_size==size and file_hash(existing)==expected:
            return finish_download(existing,"Déjà téléchargé · SHA-256 vérifié",managed,launch)
    if shutil.disk_usage(dest).free<size+32*1024**2: raise DownloadError("Espace disque insuffisant")
    tmp=None
    try:
        total=0
        h=hashlib.sha256()
        with build_opener(AssetRedirect).open(url,timeout=35) as data:
            with tempfile.NamedTemporaryFile(dir=dest,delete=False,suffix=".part") as f:
                tmp=Path(f.name)
                started=time.monotonic()
                while True:
                    if managed:
                        before=time.monotonic()
                        wait_transfer()
                        started+=time.monotonic()-before
                    block=data.read(262144)
                    if not block: break
                    total+=len(block)
                    if total>size: raise DownloadError("Taille incohérente")
                    h.update(block)
                    f.write(block)
                    progress=(total,size,total/max(.01,time.monotonic()-started))
                    label=f"ZIP {total*100//size} % · {size/1048576:.1f} Mo"
        if total!=size: raise IncompleteRead(b'',size-total)
        digest="sha256:"+h.hexdigest()
        if expected and not hmac.compare_digest(expected,digest):raise DownloadError("Empreinte SHA-256 incorrecte")
        with zipfile.ZipFile(tmp) as archive:
            if not archive.infolist(): raise DownloadError("Archive vide")
        if managed:wait_transfer()
        target=dest/(base+"-"+digest[7:19]+".zip")
        if target.exists():
            if target.is_file() and not target.is_symlink() and file_hash(target)==digest:
                return finish_download(target,"Archive identique",managed,launch)
            target=dest/(base+"-"+os.urandom(8).hex()+".zip")
        tmp.rename(target)
        if os.name=="nt":
            try: Path(str(target)+":Zone.Identifier").write_text("[ZoneTransfer]\nZoneId=3\n")
            except OSError: pass
        description="ZIP enregistré · "+("SHA-256 vérifié" if expected else "Empreinte GitHub absente")
        return finish_download(target,description,managed,launch)
    finally:
        if tmp: tmp.unlink(missing_ok=True)

def history():
    try: return json.loads(protect(history_path.read_bytes(),True))
    except Exception: return []

def merge(entries,events,topic):
    rows={row[0]:row for row in entries}
    for event in events:
        if event.get("topic")!=topic or event.get("event")!="message": continue
        msg=event.get("message","")
        title=event.get("title","")
        if not isinstance(title,str) or not isinstance(msg,str):continue
        if title.startswith("[Simulation]") or not ("/releases/tag/" in msg or msg.startswith("Version retirée")
                or title in ("Dépôt inaccessible","Suivi rétabli","Rappel de mise à jour")): continue
        if not isinstance(event.get('time'),int) or not event.get('id'): continue
        rows[event['id']]=[event['id'],event['time'],str(title)[:110],msg[:4096]]
    cutoff=time.time()-preferences.get("retention",60)*86400
    return sorted((row for row in rows.values() if row[1]>=cutoff),key=lambda row:row[1])[-10000:]

def history_worker(topic,stop):
    entries=history()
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

MODULES=("Receiver.py","desktop65.py","art65.py","model65.py","transfers65.py","notes65.py")


def bundle(files):
    import io
    result=io.BytesIO()
    with zipfile.ZipFile(result,"w",compression=zipfile.ZIP_DEFLATED) as archive:
        for name in MODULES:
            data=files[name]
            compile(data,name,"exec")
            archive.writestr(name,data)
        archive.writestr("__main__.py","import Receiver\nReceiver.start(False)\n")
    return result.getvalue()


def local_bundle():
    if zipfile.is_zipfile(sys.argv[0]):return Path(sys.argv[0]).read_bytes()
    return bundle({name:Path(__file__).with_name(name).read_bytes() for name in MODULES})


def update(manual=False):
    # Only signed, owner-authored commits from the default branch. Pin content to that commit.
    if not manual and (root/"no-update").exists():return
    entry=read_url(api_url+"/commits?sha=main&path=Receiver.py&per_page=1")[0]
    if (entry.get("author") or {}).get("login","").lower()!=repo.split("/")[0].lower():return
    if not entry["commit"]["verification"]["verified"]:return
    sha=entry["sha"]
    if not re.fullmatch("[0-9a-f]{40}",sha):return
    obj=read_url(api_url+"/contents/Receiver.py?ref="+sha)
    if obj["type"]!="file" or obj["path"]!="Receiver.py" or obj["encoding"]!="base64":return
    raw=base64.b64decode(obj["content"])
    match=re.search(rb"(?m)^VERSION=([0-9]+)\r?$",raw)
    if not match or int(match[1])<=VERSION:return "Aucune mise à jour compatible."
    files={"Receiver.py":raw}
    for name in MODULES[1:]:
        data=read_url(api_url+"/contents/"+name+"?ref="+sha)
        if data.get("type")!="file" or data.get("path")!=name or data.get("encoding")!="base64":raise ValueError()
        files[name]=base64.b64decode(data["content"])
    raw=bundle(files)
    tmp=root/"Receiver.new"
    tmp.write_bytes(raw)
    shutil.copyfile(script,root/"Receiver.previous")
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
            runs=data["workflow_runs"]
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

def send_add(topic,text,star):
    name=repo_name(text)
    result=read_url("https://api.github.com/repos/"+name)
    if result.get("private") is not False or result.get("disabled") or result.get("full_name","").lower()!=name.lower():
        raise ValueError()
    name=repo_name(result["full_name"])
    post_change(*add_message(topic,name,star))
    return name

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

def enable_dispatch(parent=None):
    import tkinter as tk
    from tkinter import messagebox
    w=tk.Toplevel(parent) if parent else tk.Tk()
    if parent:
        w.transient(parent)
        w.grab_set()
    w.title("Release Tracker   ·   Synchro immédiate")
    bg="#101827"
    w.configure(padx=22,pady=18,bg=bg)
    w.resizable(False,False)
    colors={"ok":"#73e8be","bad":"#ffa78f","wait":"#ffd28a"}
    def label(parent,text,size=10,color="#bdd0e6"):
        item=tk.Label(parent,text=text,bg=bg,fg=color,font=("Segoe UI",size),justify="left",wraplength=495)
        item.pack(anchor="w",pady=4)
        return item
    def button(parent,text,command,primary=False):
        item=tk.Button(parent,text=text,command=command,relief="flat",padx=10,pady=6,
                       font=("Segoe UI",10),bg="#64e4c1" if primary else "#263750",
                       fg="#102535" if primary else "white")
        item.pack(side="left",padx=(0,6))
        return item
    label(w,repo)
    title=label(w,"Synchro immédiate",16,"white")
    detail=label(w,"")
    detail.configure(width=60,anchor="w")
    controls=tk.Frame(w,bg=bg)
    controls.pack(anchor="w",pady=9)
    editor=tk.Frame(w,bg=bg)
    label(editor,"Limite le jeton à "+repo+" et autorise Actions en lecture et écriture.")
    field=tk.Entry(editor,show="*",width=48,font=("Segoe UI",11))
    field.pack(fill="x",ipady=5,pady=5)
    label(editor,"Seul un jeton validé sera enregistré. Le test lance un contrôle.")
    bar=tk.Frame(editor,bg=bg)
    bar.pack(anchor="w",pady=6)
    results=queue.Queue()
    busy=False
    def edit():
        editor.pack(fill="x",pady=6)
        field.focus_set()
    def cancel():
        field.delete(0,"end")
        editor.pack_forget()
    def render(result):
        kind,text,hint=result
        title.configure(text="●  "+text,fg=colors[kind])
        detail.configure(text=hint)
        exists=dispatch_file.is_file()
        replace.configure(text="Remplacer le jeton" if exists else "Ajouter un jeton")
        for item in [test,forget]:
            item.configure(state="normal" if exists else "disabled")
        if not exists: edit()
    def poll(mode):
        nonlocal busy
        try: result=results.get_nowait()
        except queue.Empty:
            w.after(100,poll,mode)
            return
        busy=False
        for item in buttons: item.configure(state="normal")
        if mode=="replace":
            if result[0]=="ok":
                cancel()
                preferences.pop("expires",None)
                save_desktop_settings()
            elif dispatch_file.is_file():
                result=(result[0],"Nouveau jeton non enregistré",result[1]+". "+result[2]+" Ancien jeton conservé.")
        render(result)
    def run(mode):
        nonlocal busy
        if busy:return
        busy=True
        value=field.get().strip() if mode=="replace" else None
        if mode=="replace":field.delete(0,"end")
        for item in buttons: item.configure(state="disabled")
        title.configure(text="Vérification en cours…",fg=colors["wait"])
        detail.configure(text="Vérification du jeton enregistré…" if mode=="probe" else "Demande de contrôle envoyée à GitHub…")
        def worker():
            try: results.put(token_status(mode,value))
            except Exception: results.put(("wait","Vérification impossible","Réessaie plus tard."))
        threading.Thread(target=worker,daemon=True).start()
        w.after(100,poll,mode)
    def remove():
        if not messagebox.askyesno("Oublier le jeton","Effacer le jeton de ce PC ? Les vérifications programmées continueront.",parent=w,default="no"):return
        try: dispatch_file.unlink(missing_ok=True)
        except OSError:
            detail.configure(text="Impossible de supprimer le fichier local.")
            return
        cancel()
        preferences.pop("expires",None)
        save_desktop_settings()
        render(("bad","Aucun jeton enregistré","Jeton effacé de ce PC. Il reste à le révoquer sur GitHub si nécessaire."))
    test=button(controls,"Tester la connexion",lambda:run("test"),True)
    replace=button(controls,"Remplacer le jeton",edit)
    forget=button(controls,"Oublier le jeton",remove)
    save=button(bar,"Tester et activer",lambda:run("replace"),True)
    create=button(bar,"Créer sur GitHub",lambda:os.startfile(token_url))
    back=button(bar,"Annuler",cancel)
    buttons=[test,replace,forget,field,save,create,back]
    label(w,"« Tester la connexion » lance un contrôle réel. Le jeton reste masqué.")
    if dispatch_file.is_file(): run("probe")
    else: render(("bad","Aucun jeton enregistré","Les contrôles programmés restent actifs."))
    if not parent:w.mainloop()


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

def remember_edit(topic,name,star,active):
    edits=local_edits(topic)
    edits[name.lower()]=[name,star,active,int(time.time())]
    write_edits(topic,edits)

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
    rows=json.loads(zlib.decompress(packed))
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
            for line in res.read(1024*1024).splitlines():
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

def filtered(rows, query="", mode="Tous", order="Nom"):
    match = query.casefold().strip()
    def include(row):
        name, star, active, meta = row
        return match in name.casefold() and {
            "Tous":True, "Suivis":active, "Favoris":star and active,
            "Retirés":not active, "En erreur":active and meta.get("failed")
        }[mode]
    def rank(row):
        name, star, active, meta = row
        return {"Nom":0, "Publication":-publication(meta),
                "Contrôle":-meta.get("checked",0), "Favoris":not star}[order], name.casefold()
    return sorted(filter(include, rows), key=rank)




def changelog(name,tag):
    name=repo_name(name)
    row=read_url("https://api.github.com/repos/"+name+"/releases/tags/"+quote(tag,safe=""),2000000)
    if row.get("tag_name")!=tag:raise ValueError()
    return (row.get("body") or "Aucune note de version disponible.")[:30000]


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
        if approved!=conflicts or not scan_zip(path) or file_hash(path)!=digest:raise ValueError()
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


def submit_change(topic, name, star, active, kind):
    name = repo_name(name)
    if kind == "add1":
        info = read_url("https://api.github.com/repos/"+name)
        if info.get("private") is not False or info.get("disabled") or info.get("full_name","").lower()!=name.lower():
            raise ValueError()
        name = repo_name(info["full_name"])
    post_change(*private_edit(topic, name, star, kind))
    edits = local_edits(topic)
    edits[name.lower()] = [name, star, active, int(time.time()), True]
    write_edits(topic, edits)
    return sync_now()


# Tk is loaded only when the user requests the window. All widgets live on the main thread.
BG, SIDE, CARD, EDGE = "#101319", "#161a22", "#1b202a", "#303746"
INK, SUB, MINT, GOLD, BLUE = "#f3f6fc", "#a9b5c9", "#63e4bf", "#ffcb75", "#9ebeff"


class Dashboard:
    pages = (("\ue80f", "Vue d’ensemble"), ("\ue8b7", "Mes dépôts"),
             ("\ue896", "Téléchargements"), ("\ue81c", "Historique"), ("\ue713", "Paramètres"))

    def __init__(self, topic, stop, requests, preview=False):
        global tk, ttk, messagebox
        import tkinter as tk
        from tkinter import ttk, messagebox
        self.topic, self.stop, self.requests, self.preview = topic, stop, requests, preview
        self.stamp, self.rows, self.alerts = demo_data(int(time.time())) if preview else (0, [], history())
        self.edits = set()
        self.page, self.busy, self.results = 0, False, queue.Queue()
        self.refresh_at, self.rapid_until = 0, 0
        self.demo_updates=True
        self.simulated=[]
        self.demo_pause=False
        self.win = w = tk.Tk()
        w.title("Release Tracker   ·   6.0"+("   ·   Aperçu hors ligne" if preview else ""))
        w.configure(bg=BG)
        w.minsize(910,560)
        width, height = min(1120,w.winfo_screenwidth()-60), min(748,w.winfo_screenheight()-96)
        w.geometry(f"{width}x{height}+{max(0,(w.winfo_screenwidth()-width)//2)}+{max(0,(w.winfo_screenheight()-height)//2-20)}")
        w.protocol("WM_DELETE_WINDOW", w.withdraw)
        w.bind("<Unmap>",lambda e: w.withdraw() if e.widget==w and w.state()=="iconic" else None)
        w.bind("<Escape>",lambda e:w.withdraw() if e.widget.winfo_toplevel()==w else None)
        w.bind("<Control-f>",self.focus_search)
        w.bind("<F5>",lambda e:self.refresh())
        w.report_callback_exception = self.ui_error
        self.query, self.mode, self.order = tk.StringVar(w), tk.StringVar(w,"Tous"), tk.StringVar(w,preferences.get("order","Nom"))
        self.notice = tk.StringVar(w, "Aperçu hors ligne   ·   Données fictives, modifications temporaires" if preview else "Chargement…")
        self.timer, self.connections = tk.StringVar(w), tk.StringVar(w)
        style = ttk.Style(w)
        style.theme_use("clam")
        style.layout("Treeview", [("Treeview.treearea", {"sticky":"nswe"})])
        style.configure("Treeview",background=CARD,fieldbackground=CARD,foreground=INK,
                        rowheight=44,borderwidth=0,font=("Segoe UI",10))
        style.configure("Treeview.Heading",background="#242b37",foreground=SUB,
                        font=("Segoe UI",9,"bold"),relief="flat",padding=(6,9))
        style.map("Treeview",background=[("selected","#23463f")],foreground=[("selected",INK)])
        style.map("Treeview.Heading",background=[("active",EDGE)])
        style.configure("Vertical.TScrollbar",background=EDGE,troughcolor=CARD,
                        bordercolor=CARD,arrowcolor=SUB,lightcolor=EDGE,darkcolor=EDGE,width=11)
        style.configure("Horizontal.TProgressbar",background=MINT,troughcolor=EDGE,borderwidth=0)
        self.side = side = self.frame(w,SIDE)
        side.pack(side="left",fill="y")
        side.configure(width=204)
        side.pack_propagate(False)
        brand = self.frame(side,SIDE)
        brand.pack(fill="x",padx=17,pady=(26,6))
        self.text(brand,"\ue895",MINT,21,icon=True).pack(side="left")
        self.text(brand," Release Tracker",INK,13,True).pack(side="left")
        self.text(side,"6.0   /   "+("APERÇU" if preview else "WINDOWS"),SUB,9,True).pack(anchor="w",padx=25,pady=(0,30))
        self.nav=[]
        for i,(icon,title) in enumerate(self.pages):
            line = self.frame(side,SIDE)
            line.pack(fill="x",padx=12,pady=3)
            glyph = self.text(line,icon,SUB,13,icon=True)
            glyph.pack(side="left",padx=(12,8),pady=11)
            caption = self.text(line,title,SUB,10)
            caption.pack(side="left")
            self.nav.append((line,glyph,caption))
            for widget in self.nav[-1]:
                widget.configure(cursor="hand2")
                widget.bind("<Button-1>",lambda e,n=i:self.navigate(n))
            line.configure(takefocus=True)
            line.bind("<Return>",lambda e,n=i:self.navigate(n))
        self.button(side,"Quitter "+("l’aperçu" if preview else "Release Tracker"),stop.set).pack(side="bottom",fill="x",padx=16,pady=18)
        self.text(side,"",MINT,10,var=self.connections).pack(side="bottom",anchor="w",padx=22)
        self.text(side,"CONNEXIONS",SUB,9,True).pack(side="bottom",anchor="w",padx=22,pady=7)
        main = self.frame(w)
        main.pack(fill="both",expand=True,padx=26,pady=(22,14))
        self.text(main,"",SUB,9,var=self.notice).pack(side="bottom",fill="x",pady=(10,0))
        self.body = self.frame(main)
        self.body.pack(fill="both",expand=True)
        for v in (self.mode,self.order,self.query):
            v.trace_add("write",self.redraw)
        self.navigate(0)
        w.update_idletasks()
        if os.name=="nt":
            try:
                hwnd=c.c_void_p(c.windll.user32.GetParent(w.winfo_id()))
                c.windll.dwmapi.DwmSetWindowAttribute(hwnd,20,c.byref(c.c_int(1)),4)
            except OSError: pass
        self.tick()

    def frame(self,parent,color=BG):
        return tk.Frame(parent,bg=color)

    def text(self,parent,value,fg=INK,size=10,bold=False,icon=False,var=None):
        return tk.Label(parent,bg=parent["bg"],fg=fg,text=value,textvariable=var,
                        font=("Segoe MDL2 Assets" if icon else "Segoe UI",size,"bold" if bold else "normal"),
                        justify="left",anchor="w",borderwidth=0)

    def button(self,parent,value,command,primary=False):
        color = MINT if primary else "#2b3240"
        hover = "#93efd5" if primary else "#394355"
        fg = BG if primary else INK
        b=tk.Button(parent,text=value,command=command,bg=color,fg=fg,
                    activebackground=hover,activeforeground=fg,cursor="hand2",relief="flat",
                    borderwidth=0,padx=14,pady=8,font=("Segoe UI",10,"bold" if primary else "normal"))
        b.bind("<Enter>",lambda e:b.configure(bg=hover))
        b.bind("<Leave>",lambda e:b.configure(bg=color))
        return b

    def ui_error(self,*args):
        self.notice.set("Action impossible. Actualise les données et réessaie.")
        if not self.preview: log("Interface · action indisponible")

    def navigate(self,page):
        self.page=page
        for i,items in enumerate(self.nav):
            for widget in items:
                widget.configure(bg="#203c39" if page==i else SIDE)
                if widget!=items[0]: widget.configure(fg=MINT if page==i else SUB)
        for child in self.body.winfo_children(): child.destroy()
        head=self.frame(self.body)
        head.pack(fill="x",pady=(0,18))
        self.text(head,self.pages[page][1],INK,20,True).pack(side="left")
        if page in (0,1):
            self.button(head,"↻   Vérifier maintenant",self.check_now,True).pack(side="right")
            self.button(head,"＋  Ajouter",self.add).pack(side="right",padx=9)
            if page==0: self.cards()
            else: self.filters()
            self.repositories()
        elif page==2: self.downloads()
        elif page==3: self.notifications()
        else: self.preferences()
        self.redraw()

    def cards(self):
        panel=self.frame(self.body)
        panel.pack(fill="x",pady=(0,23))
        self.metrics=[]
        for i,(title,color,symbol) in enumerate([("Dépôts suivis",MINT,"\ue8b7"),("Favoris",GOLD,"\ue735"),
                                                   ("Alertes sur 24 h",BLUE,"\uea8f")]):
            panel.columnconfigure(i,weight=1,uniform="stats")
            cell=self.frame(panel,CARD)
            cell.grid(row=0,column=i,sticky="ew",padx=(0,10) if i<2 else 0)
            self.text(cell,symbol,color,17,icon=True).pack(side="right",padx=17)
            self.text(cell,title,SUB).pack(anchor="w",padx=16,pady=(12,0))
            value=self.text(cell,"—",INK,21,True)
            value.pack(anchor="w",padx=16,pady=(1,12))
            self.metrics.append(value)
        bar=self.frame(self.body,"#182c2d")
        bar.pack(fill="x",pady=(0,19))
        self.text(bar,"\ue823",MINT,15,icon=True).pack(side="left",padx=(15,10),pady=14)
        self.text(bar,"Prochain contrôle estimé",INK).pack(side="left")
        self.text(bar,"",MINT,11,True,var=self.timer).pack(side="left",padx=10)
        self.checked=self.text(bar,"",SUB,9)
        self.checked.pack(side="right",padx=14)
        line=self.frame(self.body)
        line.pack(fill="x",pady=(0,10))
        self.text(line,"Dernières publications",INK,13,True).pack(side="left")
        self.button(line,"Tous les dépôts   →",lambda:self.navigate(1)).pack(side="right")

    def filters(self):
        bar=self.frame(self.body)
        bar.pack(fill="x",pady=(0,14))
        self.text(bar,"\ue721",SUB,13,icon=True).pack(side="left",padx=(0,7))
        self.search=tk.Entry(bar,bg=CARD,fg=INK,insertbackground=INK,relief="flat",
                             font=("Segoe UI",11),textvariable=self.query,width=12)
        self.search.pack(side="left",fill="x",expand=True,ipady=7)
        self.button(bar,"×",lambda:self.query.set("")).pack(side="left")
        for label,var,options in (("Filtre",self.mode,["Tous","Suivis","Favoris","Retirés","En erreur"]),
                                  ("Tri",self.order,["Nom","Publication","Contrôle","Favoris"])):
            self.text(bar,label,SUB,9).pack(side="left",padx=(12,5))
            menu=tk.OptionMenu(bar,var,*options)
            menu.config(bg=EDGE,fg=INK,activebackground=EDGE,activeforeground=MINT,
                        relief="flat",highlightthickness=0,font=("Segoe UI",10),width=10)
            menu["menu"].config(bg=CARD,fg=INK,activebackground=EDGE,activeforeground=MINT)
            menu.pack(side="left")

    def focus_search(self,event):
        if self.page!=1: self.navigate(1)
        self.search.focus_set()
        self.search.select_range(0,"end")

    def table(self,fields):
        panel=self.frame(self.body,CARD)
        panel.pack(fill="both",expand=True)
        scroll=ttk.Scrollbar(panel,orient="vertical")
        scroll.pack(side="right",fill="y")
        table=ttk.Treeview(panel,columns=[x[0] for x in fields],show="headings",selectmode="browse",
                           yscrollcommand=scroll.set,height=3)
        table.pack(fill="both",expand=True)
        scroll.configure(command=table.yview)
        for key,title,width,stretch in fields:
            table.column(key,width=width,minwidth=38,stretch=stretch,anchor="w")
            table.heading(key,text=title,anchor="w")
        table.tag_configure("dim",foreground=SUB)
        table.tag_configure("pending",foreground=GOLD)
        table.tag_configure("alt",background="#1e2430")
        return table

    def repositories(self):
        actions=self.frame(self.body)
        actions.pack(side="bottom",fill="x",pady=(12,0))
        self.count=self.text(actions,"",SUB,9)
        self.count.pack(side="left")
        self.follow=self.button(actions,"Retirer du suivi",lambda:self.change(False))
        self.follow.pack(side="right")
        self.favorite=self.button(actions,"Favori",lambda:self.change(True))
        self.favorite.pack(side="right",padx=8)
        self.button(actions,"Actualiser",self.refresh).pack(side="right")
        self.detail_button=self.button(actions,"Détails",lambda:self.details(None))
        self.detail_button.pack(side="right",padx=6)
        self.tree=self.table([("star","★",38,False),("name","Dépôt",148,True),
                              ("tag","Version",91,True),("date","Publication",105,False),
                              ("check","Contrôle",111,False),("state","État",100,False)])
        self.tree.bind("<<TreeviewSelect>>",self.selection)
        self.tree.bind("<Double-1>",self.details)
        self.tree.bind("<Return>",self.details)
        if self.page==1:
            for field,order in [("star","Favoris"),("name","Nom"),("date","Publication"),("check","Contrôle")]:
                self.tree.heading(field,command=lambda key=order:self.order.set(key))

    def selected(self):
        ids=self.tree.selection()
        return self.visible.get(ids[0]) if ids else None

    def selection(self,*args):
        row=self.selected()
        enabled="normal" if row and row[0].lower() not in self.edits else "disabled"
        self.detail_button.configure(state="normal" if row else "disabled")
        self.follow.configure(state=enabled,text="Réactiver" if row and not row[2] else "Retirer du suivi")
        self.favorite.configure(state=enabled,text="★   Retirer des favoris" if row and row[1] else "☆   Ajouter aux favoris")

    def redraw(self,*args):
        if self.page not in (0,1): return
        active=[r for r in self.rows if r[2]]
        if self.page==0:
            for widget,value in zip(self.metrics,(len(active),sum(r[1] for r in active),
                                                  sum(time.time()-a[1]<=86400 for a in self.alerts))):
                widget.configure(text=str(value) if self.stamp or widget==self.metrics[2] else "—")
            self.checked.configure(text="Dernier contrôle   "+date_text(self.last_check(),"%d/%m à %H:%M"))
            rows=filtered(active,order="Publication")
        else:
            rows=filtered(self.rows,self.query.get(),self.mode.get(),self.order.get())
        tree=self.tree
        previous=tree.selection()
        pos=tree.yview()[0]
        tree.delete(*tree.get_children())
        self.visible={r[0].lower():r for r in rows}
        for i,(key,(name,star,active,meta)) in enumerate(self.visible.items()):
            status=("En attente" if key in self.edits else "Retiré" if not active else
                    "En erreur" if meta.get("failed") else "Déplacé" if renamed_source(name,meta) else "Préversion" if meta.get("beta") else
                    "Stable" if meta.get("tag") else "Suivi")
            tags=["alt"] if i%2 else []
            if not active: tags.append("dim")
            if status in ("En attente","En erreur"): tags.append("pending")
            tree.insert("","end",iid=key,tags=tags,values=("  ★" if star else "",name,meta.get("tag","—"),
                        date_text(publication(meta)),date_text(meta.get("checked"),"%d/%m   %H:%M"),status))
        if previous and previous[0] in self.visible:
            tree.selection_set(previous[0])
            tree.yview_moveto(pos)
        self.count.configure(text=f"{len(rows)} dépôt"+("s" if len(rows)>1 else "") if rows else "Aucun dépôt affiché")
        self.selection()

    def details(self,event):
        row=self.selected()
        if not row:return
        name,star,active,meta=row
        if event and getattr(event,"num",None)==1 and not self.tree.identify_row(event.y):return
        dialog=tk.Toplevel(self.win,bg=CARD,padx=22,pady=18)
        dialog.title("Détails et notifications")
        dialog.transient(self.win)
        dialog.grab_set()
        def line(text,fg=INK,size=10,bold=False):
            label=self.text(dialog,text,fg,size,bold)
            label.configure(wraplength=535)
            label.pack(anchor="w",pady=4)
        line(name,MINT,14,True)
        moved=renamed_source(name,meta)
        if moved:line("Nouvelle adresse à vérifier   ·   "+moved,GOLD)
        line("Version   "+meta.get("tag","—")+"     ·     Publication   "+date_text(publication(meta),"%d/%m/%Y à %H:%M"))
        line("Dernier succès   "+date_text(meta.get("checked"),"%d/%m/%Y à %H:%M"),SUB)
        line(meta.get("summary","Aucun résumé disponible."),BLUE)
        tools=self.frame(dialog,CARD)
        tools.pack(fill="x",pady=5)
        self.button(tools,"Gérer l’installation…",lambda:(dialog.destroy(),self.installation(row))).pack(side="left")
        if meta.get("tag"):
            self.button(tools,"Notes de version",lambda:(dialog.destroy(),self.notes(name,meta["tag"]))).pack(side="left",padx=8)
        rule=meta.get("rule",{})
        muted=tk.BooleanVar(dialog,rule.get("muted",False))
        line("Notifications du dépôt",INK,11,True)
        tk.Checkbutton(dialog,variable=muted,text="Désactiver les alertes de version",bg=CARD,fg=INK,
                       activebackground=CARD,activeforeground=MINT,selectcolor=BG,font=("Segoe UI",10)).pack(anchor="w")
        bar=self.frame(dialog,CARD)
        bar.pack(fill="x",pady=6)
        start,end=[tk.IntVar(dialog,rule.get(field,0)) for field in ("start","end")]
        for label,var in [("Silence de",start),("h   à",end)]:
            self.text(bar,label,SUB).pack(side="left")
            tk.Spinbox(bar,from_=0,to=23,width=3,wrap=True,state="readonly",textvariable=var,
                       readonlybackground=EDGE,fg=INK,font=("Segoe UI",11)).pack(side="left",padx=6)
        self.text(bar,"h   ·   Paris",SUB).pack(side="left")
        line("Deux heures identiques désactivent la plage silencieuse.",SUB,9)
        def apply(action):
            if self.busy:
                line("Synchronisation en cours. Réessaie dans un instant.",GOLD)
                return
            if action=="prefs2":
                value=f"{int(muted.get())},{start.get()},{end.get()}"
            else:
                value=hashlib.sha256(meta["tag"].encode()).hexdigest()
            if self.preview:
                settings=meta.setdefault("rule",{})
                if action=="prefs2":settings.update(muted=muted.get(),start=start.get(),end=end.get())
                elif action=="ignore2":settings["ignore"]=meta["tag"]
                elif action=="undo2":settings.pop("ignore",None)
                else:settings["reminder"]=[time.time()+86400,meta["tag"]]
                self.notice.set("Notification simulée   ·   Aucun envoi")
            else:
                self.submit(row,action+":"+value)
            dialog.destroy()
        if rule.get("reminder"):
            line("Rappel prévu le "+date_text(rule["reminder"][0],"%d/%m à %H:%M"),GOLD)
        actions=self.frame(dialog,CARD)
        actions.pack(fill="x",pady=(12,0))
        if meta.get("tag"):
            ignored=rule.get("ignore")==meta["tag"]
            self.button(actions,"Ne plus ignorer" if ignored else "Ignorer la version",
                        lambda:apply("undo2" if ignored else "ignore2")).pack(side="left")
            self.button(actions,"Rappel dans 24 h",lambda:apply("remind2")).pack(side="left",padx=6)
        self.button(actions,"Enregistrer",lambda:apply("prefs2"),True).pack(side="right")

    def notes(self,name,tag):
        def display(text):
            dialog=tk.Toplevel(self.win,bg=CARD,padx=16,pady=14)
            dialog.title("Notes de version   ·   "+tag)
            dialog.transient(self.win)
            self.text(dialog,"Traduction locale partielle des expressions courantes",SUB).pack(anchor="w",pady=6)
            body=tk.Text(dialog,bg=BG,fg=INK,wrap="word",width=72,height=21,padx=14,pady=12,
                         font=("Segoe UI",10),relief="flat")
            body.pack(fill="both",expand=True)
            def show(value):
                body.configure(state="normal")
                body.delete("1.0","end")
                body.insert("1.0",value)
                body.configure(state="disabled")
            self.button(dialog,"Original",lambda:show(text)).pack(side="left",pady=8)
            self.button(dialog,"Traduction partielle",lambda:show(translate_notes(text)),True).pack(side="right",pady=8)
            show(text)
            self.notice.set("Notes de version chargées")
        if self.preview:display("New features\n• Added keyboard shortcuts\n\nBug fixes\n• Fixed a crash on startup")
        else:self.run(lambda:changelog(name,tag),display)

    def installation(self,row):
        if self.preview:return self.preview_notice()
        from tkinter import filedialog
        name,_,_,meta=row
        key=name.lower()
        tag=meta.get("tag","")
        paths=preferences.setdefault("installations",{})
        backups=preferences.setdefault("backups",{})
        def choose():
            path=filedialog.askdirectory(parent=self.win,title="Associer le dossier du programme",mustexist=True)
            if not path:return
            check_directory(Path(path))
            paths[key]=path
            save_desktop_settings()
            self.installation(row)
        if key not in paths:return choose()
        directory=Path(paths[key])
        local=local_version(directory)
        dialog=tk.Toplevel(self.win,bg=CARD,padx=22,pady=20)
        dialog.title("Installation portable")
        dialog.transient(self.win)
        dialog.grab_set()
        def line(value,color=INK):
            label=self.text(dialog,value,color)
            label.configure(wraplength=540)
            label.pack(anchor="w",pady=6)
        line(name+"   ·   "+compare_versions(local,tag),MINT)
        line(str(directory))
        line("Version locale   "+(local or "Inconnue")+"     ·     Disponible   "+(tag or "—"))
        line("Seuls les ZIP avec version.txt à la racine sont compatibles. Le programme crée une sauvegarde et une copie séparée, sans modifier l’original.",SUB)
        bar=self.frame(dialog,CARD)
        bar.pack(fill="x",pady=10)
        def done(target):
            self.notice.set("Copie préparée dans "+str(target))
            os.startfile(str(target.parent))
        def ready(pair):
            backup,stage=pair
            backups[key]=str(backup)
            save_desktop_settings()
            done(stage)
        def prepare():
            dialog.destroy()
            entry=completed.get(meta.get("archive"))
            if not entry or len(entry)<4 or not entry[2] or not safe_archive(name,meta.get("archive")):
                self.notice.set("Télécharge d’abord le ZIP vérifié depuis la page Téléchargements.")
                return
            args=(directory,Path(entry[2]),tag,entry[3])
            def confirm(conflicts):
                names="\n".join(sorted(conflicts)[:12])
                if len(conflicts)>12:names+="\n…"
                if messagebox.askyesno("Confirmer la préparation",
                        f"Dans la nouvelle copie, {len(conflicts)} fichier(s) proviendront du ZIP à la place des fichiers locaux.\n{names}\nCréer la sauvegarde et la copie ?",default="no",parent=self.win):
                    self.run(lambda:prepare_update(*args,approved=conflicts),ready)
            self.run(lambda:prepare_update(*args),confirm)
        def restore():
            dialog.destroy()
            self.run(lambda:restore_snapshot(Path(backups[key])),done)
        self.button(bar,"Changer de dossier",lambda:(dialog.destroy(),choose())).pack(side="left")
        if key in backups:self.button(bar,"Restaurer une copie",restore).pack(side="left",padx=6)
        self.button(bar,"Préparer la mise à jour",prepare,True).pack(side="right")

    def add(self):
        dialog=tk.Toplevel(self.win,bg=CARD,padx=22,pady=20)
        dialog.title("Ajouter un dépôt")
        dialog.transient(self.win)
        dialog.grab_set()
        self.text(dialog,"Adresse GitHub ou propriétaire/dépôt",INK,11,True).pack(anchor="w")
        field=tk.Entry(dialog,width=42,bg=BG,fg=INK,insertbackground=INK,relief="flat",font=("Segoe UI",11))
        field.pack(fill="x",ipady=7,pady=12)
        star=tk.BooleanVar(dialog,False)
        tk.Checkbutton(dialog,variable=star,text="Ajouter aux favoris",bg=CARD,fg=INK,selectcolor=BG,
                       activebackground=CARD,activeforeground=MINT,font=("Segoe UI",10)).pack(anchor="w")
        error=self.text(dialog,"",GOLD,9)
        error.pack(anchor="w",pady=6)
        def confirm(*args):
            try: name=repo_name(field.get())
            except ValueError:
                error.configure(text="Saisis une adresse GitHub de dépôt valide.")
                return
            if any(r[0].lower()==name.lower() for r in self.rows):
                error.configure(text="Dépôt déjà présent. Vérifie aussi les dépôts retirés.")
                return
            if self.busy:
                error.configure(text="Synchronisation en cours. Réessaie dans un instant.")
                return
            row=[name,star.get(),True,{}]
            dialog.destroy()
            self.submit(row,"add1")
        self.button(dialog,"Ajouter",confirm,True).pack(side="right")
        self.button(dialog,"Annuler",dialog.destroy).pack(side="right",padx=8)
        dialog.bind("<Return>",confirm)
        dialog.bind("<Escape>",lambda e:dialog.destroy())
        field.focus_set()

    def change(self,favorite):
        row=self.selected()
        if not row:return
        name,star,active,meta=row
        if not favorite and active and not messagebox.askyesno("Retirer du suivi",
                f"Suspendre le suivi de {name} ?\nTu pourras le réactiver depuis Mes dépôts.",parent=self.win):
            return
        self.submit([name,not star if favorite else star,active if favorite else not active,meta],
                    "star2" if favorite else "remove1" if active else "restore1")

    def submit(self,row,kind):
        def sent(message):
            key=row[0].lower()
            self.rows=[r for r in self.rows if r[0].lower()!=key]+[row]
            if not self.preview:
                self.edits.add(key)
                self.expedite()
            self.notice.set(message)
            self.redraw()
        if self.preview: sent("Modification simulée   ·   Aucun envoi")
        else: self.run(lambda:submit_change(self.topic,*row[:3],kind),sent)

    def run(self,work,done):
        if self.busy:
            self.notice.set("Une opération est déjà en cours.")
            return
        self.busy=True
        self.notice.set("Opération en cours…")
        def worker():
            try: self.results.put((done,work()))
            except Exception:
                self.results.put((self.notice.set,"Opération impossible. Vérifie la connexion, les fichiers et les données saisies."))
        threading.Thread(target=worker,daemon=True).start()

    def expedite(self):
        self.refresh_at=time.monotonic()+12
        self.rapid_until=time.monotonic()+105

    def check_now(self):
        if self.preview:
            self.stamp=int(time.time())
            for row in self.rows:
                if row[2]:row[3]["checked"]=self.stamp
            self.redraw()
            self.notice.set("Contrôle simulé   ·   Aucune requête GitHub")
        else:
            self.run(sync_now,self.dispatched)

    def dispatched(self,message):
        self.notice.set(message)
        self.expedite()

    def refresh(self):
        if self.preview:
            self.notice.set("Aperçu hors ligne   ·   Aucune connexion externe")
            return
        def received(result):
            self.stamp,self.rows,self.edits=result
            self.alerts=history()
            issues=diagnostics(self.rows,self.stamp,time.time())
            self.notice.set("Liste du "+date_text(self.stamp,"%d/%m à %H:%M")+
                            ("   ·   "+issues[0] if issues else "")+
                            ("   ·   Modifications en attente" if self.edits else ""))
            if self.page==3: self.navigate(3)
            else: self.redraw()
        self.run(lambda:dashboard_data(self.topic),received)

    def last_check(self):
        return max((r[3].get("checked",0) for r in self.rows if r[2]),default=0) or (0 if self.preview else last_success)

    def tick(self):
        if self.stop.is_set():
            self.win.destroy()
            return
        try:
            self.poll_desktop()
        finally:
            delay=500 if self.win.state()=="withdrawn" or not self.busy else 100
            self.timer_id=self.win.after(delay,self.tick)

    def poll_desktop(self):
        while not self.requests.empty():
            page=self.requests.get_nowait()
            self.win.deiconify()
            self.win.lift()
            self.win.focus_force()
            self.navigate({5:1,6:4}.get(page,page))
            if page==6 and not self.preview:self.credentials()
            if page==5:self.add()
        if not self.results.empty():
            done,result=self.results.get_nowait()
            self.busy=False
            done(result)
        hidden=self.win.state()=="withdrawn"
        if not hidden:
            now=time.monotonic()
            if not self.preview and not self.busy and now>=self.refresh_at:
                self.refresh_at=now+(12 if now<self.rapid_until else 180)
                self.refresh()
            self.timer.set(clock_text(self.last_check(),time.time()))
            gh="Simulation" if self.preview else {None:"En attente",True:"Connecté",False:"Indisponible"}[github_ok]
            nt="Simulation" if self.preview else "En écoute" if online.is_set() else "Reconnexion"
            self.connections.set(f"GitHub   ·   {gh}\nntfy        ·   {nt}")
            if self.page==2:self.update_downloads()

    def notifications(self):
        waiting=preferences.get("inbox",[])
        if waiting and not self.preview:
            self.button(self.body,f"Commandes différées   ·   {len(waiting)}",self.process_inbox,True).pack(anchor="w",pady=8)
        self.text(self.body,"Les 20 dernières alertes conservées sur ce PC",SUB).pack(anchor="w",pady=(0,12))
        panel=self.frame(self.body,CARD)
        panel.pack(fill="both",expand=True)
        scroll=ttk.Scrollbar(panel)
        scroll.pack(side="right",fill="y")
        box=tk.Text(panel,bg=CARD,fg=INK,padx=18,pady=16,font=("Segoe UI",10),wrap="word",
                    relief="flat",yscrollcommand=scroll.set)
        box.pack(fill="both",expand=True)
        scroll.config(command=box.yview)
        box.tag_configure("title",foreground=MINT,font=("Segoe UI",11,"bold"))
        if not self.alerts:box.insert("end","Aucune alerte enregistrée.")
        for _,stamp,title,msg in reversed(self.alerts):
            box.insert("end",date_text(stamp,"%d/%m   %H:%M")+"     "+title+"\n","title")
            box.insert("end",msg+"\n\n")
        box.configure(state="disabled")

    def process_inbox(self):
        if self.preview:return
        waiting=preferences.get("inbox",[])
        if not waiting:return
        item=waiting[0]
        stamp,payload=item
        download=payload.startswith("zip1|")
        link=check(payload,keys(self.topic)[1],time.time(),download)
        if link:
            action="Télécharger le ZIP" if download else "Ouvrir la publication"
            answer=messagebox.askyesnocancel("Commande différée",action+" ?\n"+date_text(stamp,"%d/%m à %H:%M")+"\n"+link+
                                             "\n\nNon pour ignorer, Annuler pour garder en attente.",parent=self.win)
            if answer is None:return
            if answer:
                if download:
                    result=enqueue(link)
                    self.notice.set(result)
                    if "pleine" in result:return
                else:os.startfile(link)
        else:self.notice.set("Commande expirée ou non valide.")
        preferences["inbox"]=[row for row in preferences.get("inbox",[]) if row!=item]
        save_desktop_settings()
        self.navigate(3)

    def diagnostic(self):
        issues=[] if self.preview else diagnostics(self.rows,self.stamp,time.time())
        message="Simulation hors ligne" if self.preview else "\n".join(issues) or "Aucune anomalie détectée."
        messagebox.showinfo("Diagnostic",message+"\n\n"+self.connections.get(),parent=self.win)

    def expiration(self):
        if self.preview:return self.preview_notice()
        from tkinter import simpledialog
        value=simpledialog.askstring("Expiration du jeton","Date indiquée par GitHub (AAAA-MM-JJ)\nEfface la date pour désactiver le rappel.",
                                     initialvalue=preferences.get("expires",""),parent=self.win)
        if value is None:return
        try:token_days(value.strip())
        except ValueError:
            self.notice.set("Date invalide. Format attendu AAAA-MM-JJ.")
            return
        preferences["expires"]=value.strip()
        preferences.pop("warned",None)
        save_desktop_settings()
        self.notice.set("Date enregistrée. Rappel durant les sept derniers jours." if value.strip() else "Rappel désactivé.")

    def transfer_settings(self,export):
        if self.preview:return self.preview_notice()
        from tkinter import filedialog
        options=dict(parent=self.win,filetypes=[("Préférences JSON","*.json")])
        if export:
            path=filedialog.asksaveasfilename(**options,title="Exporter le tri et les confirmations",defaultextension=".json")
            if not path:return
            try:
                with Path(path).open("x",encoding="utf-8") as file:
                    json.dump(portable_settings(dict(preferences,order=self.order.get())),file,ensure_ascii=False)
            except FileExistsError:
                self.notice.set("Choisis un nouveau fichier pour préserver le précédent.")
                return
            self.notice.set("Tri et confirmations exportés sans données privées.")
        else:
            path=filedialog.askopenfilename(**options,title="Importer le tri et les confirmations")
            if not path:return
            with Path(path).open("rb") as file:
                data=file.read(4097)
            if len(data)>4096:raise ValueError()
            values=import_settings(json.loads(data))
            preferences.update(values)
            save_desktop_settings()
            self.order.set(values["order"])
            self.navigate(4)
            self.notice.set("Tri et confirmations importés.")

    def preferences(self):
        tools=self.frame(self.body)
        tools.pack(side="bottom",fill="x",pady=6)
        for label,action in [("Diagnostic",self.diagnostic),("Expiration du jeton",self.expiration),
                             ("Importer",lambda:self.transfer_settings(False)),("Exporter",lambda:self.transfer_settings(True))]:
            self.button(tools,label,action).pack(side="left",padx=(0,6))
        for title,desc,action,callback in [
            ("Synchronisation immédiate","Jeton GitHub protégé par Windows DPAPI.","Gérer le jeton",self.credentials),
            ("Mises à jour de Release Tracker","Vérification quotidienne, application à la prochaine session.","",None),
            ("Fin de téléchargement","Recevoir une confirmation sur ntfy, sans nom de fichier.","",None),
            ("Journal de connexion","Consulter les événements locaux et les erreurs.","Ouvrir",lambda:os.startfile(str(journal)))]:
            panel=self.frame(self.body,CARD)
            panel.pack(fill="x",pady=(0,10))
            if callback:
                self.button(panel,action,self.preview_notice if self.preview else callback).pack(side="right",padx=14)
            elif title.startswith("Mises"):
                enabled=self.demo_updates if self.preview else not (root/"no-update").exists()
                self.update_button=self.button(panel,"Activées" if enabled else "Désactivées",self.toggle_updates)
                self.update_button.pack(side="right",padx=14)
            else:
                self.notify_button=self.button(panel,"Activée" if preferences.get("notify") else "Désactivée",self.toggle_notify)
                self.notify_button.pack(side="right",padx=14)
            self.text(panel,title,INK,11,True).pack(anchor="w",padx=16,pady=(14,4))
            desc_label=self.text(panel,desc,SUB)
            desc_label.configure(wraplength=500)
            desc_label.pack(anchor="w",padx=16,pady=(0,14))

    def toggle_notify(self):
        preferences["notify"]=not preferences.get("notify")
        if not self.preview:save_desktop_settings()
        self.notify_button.configure(text="Activée" if preferences["notify"] else "Désactivée")

    def preview_notice(self):
        self.notice.set("Aperçu isolé   ·   Aucun accès au profil Windows")

    def toggle_updates(self):
        enabled=self.update_button["text"]=="Activées"
        self.demo_updates=not enabled
        if not self.preview:
            flag=root/"no-update"
            if enabled:flag.touch()
            else:flag.unlink(missing_ok=True)
        self.update_button.configure(text="Désactivées" if enabled else "Activées")

    def credentials(self):
        enable_dispatch(self.win)

    def downloads(self):
        actions=self.frame(self.body)
        actions.pack(fill="x",pady=(0,12))
        self.button(actions,"Tout télécharger",lambda:self.queue_release(True),True).pack(side="left")
        self.button(actions,"Télécharger",lambda:self.queue_release(False)).pack(side="left",padx=6)
        self.button(actions,"Dossier du dépôt",self.choose_folder).pack(side="left")
        self.button(actions,"Dossier des ZIP",self.open_folder).pack(side="right")
        panel=self.frame(self.body,CARD)
        panel.pack(fill="x",pady=(0,14))
        self.cancel=self.button(panel,"Annuler",self.cancel_transfer)
        self.cancel.pack(side="right",padx=(6,12))
        self.pause=self.button(panel,"Pause",self.pause_transfer)
        self.pause.pack(side="right")
        self.transfer=self.text(panel,"",MINT,10,True)
        self.transfer.pack(anchor="w",padx=14,pady=(12,3))
        self.bar=ttk.Progressbar(panel,maximum=100)
        self.bar.pack(fill="x",padx=14,pady=(3,12))
        tabs=self.frame(self.body)
        tabs.pack(fill="x",pady=(0,8))
        for mode in ("ZIP disponibles","File d’attente","Historique"):
            self.button(tabs,mode,lambda key=mode:self.switch_transfers(key)).pack(side="left",padx=(0,5))
        self.download_list=self.table([("name","Dépôt",172,True),("status","État",280,True),("date","Version / Date",142,False)])
        self.download_list.bind("<<TreeviewSelect>>",self.show_destination)
        self.switch_transfers("ZIP disponibles")

    def switch_transfers(self,mode):
        self.transfer_mode=mode
        self.last_transfers=None
        self.update_downloads()

    def queue_release(self,all_rows):
        selected=self.download_list.selection()
        if not all_rows and (not selected or self.transfer_mode!="ZIP disponibles"):
            self.notice.set("Sélectionne un dépôt dans les ZIP disponibles.")
            return
        only=False
        if all_rows and not self.preview:
            only=messagebox.askyesnocancel("Téléchargements","Oui pour les mises à jour identifiées uniquement.\nNon pour toutes les archives compatibles.",parent=self.win)
            if only is None:return
            for name,_,_,meta in self.rows:
                path=preferences.get("installations",{}).get(name.lower())
                if path:meta["local"]=local_version(Path(path))
        urls=[url for name,url in eligible(self.rows,only) if all_rows or name.lower()==selected[0]]
        if not urls:
            self.notice.set("Aucun ZIP unique compatible.")
            return
        if self.preview:
            self.simulated=list(dict.fromkeys(self.simulated+urls))
            self.notice.set("File simulée   ·   Aucun fichier téléchargé")
        else:
            if all_rows and not messagebox.askyesno("Télécharger les ZIP",
                    f"Vérifier et télécharger les {len(urls)} ZIP disponibles ? Les archives resteront fermées.",parent=self.win):
                return
            count=sum(enqueue(url,False).startswith("ZIP ajouté") for url in urls)
            self.notice.set(f"{count} ajout(s)   ·   {len(urls)-count} doublon(s) ou file pleine")
        self.switch_transfers("File d’attente")

    def show_destination(self,event):
        selected=self.download_list.selection()
        if not self.preview and selected and self.transfer_mode=="ZIP disponibles":
            self.notice.set("Destination   ·   "+str(preferences.get("folders",{}).get(selected[0],folder)))

    def choose_folder(self):
        if self.preview:return self.preview_notice()
        selection=self.download_list.selection()
        if not selection or self.transfer_mode!="ZIP disponibles":
            self.notice.set("Sélectionne un dépôt dans les ZIP disponibles.")
            return
        from tkinter import filedialog
        path=filedialog.askdirectory(parent=self.win,title="Destination des ZIP de ce dépôt",mustexist=True)
        if path:
            preferences.setdefault("folders",{})[selection[0]]=path
            save_desktop_settings()
            self.show_destination(None)

    def pause_transfer(self):
        if self.preview:self.demo_pause=not self.demo_pause
        elif transfer_pause.is_set():transfer_pause.clear()
        else:transfer_pause.set()
        self.update_downloads()

    def cancel_transfer(self):
        if self.preview:
            if self.simulated:self.simulated.pop(0)
            self.demo_pause=False
        elif current_url:transfer_cancel.set()
        self.update_downloads()

    def open_folder(self):
        if self.preview:return self.preview_notice()
        folder.mkdir(parents=True,exist_ok=True)
        os.startfile(str(folder))

    def update_downloads(self):
        if self.preview:
            waiting=self.simulated
            current=waiting[0] if waiting else None
            paused=self.demo_pause
            stats=(37*1048576,100*1048576,3*1048576)
            past={}
        else:
            current=current_url
            with jobs.mutex:waiting=([current] if current else [])+list(jobs.queue)
            paused=transfer_pause.is_set()
            stats=progress
            past=completed.copy()
        title="En pause" if paused else "Simulation" if self.preview else label
        self.transfer.configure(text=title+"   "+transfer_status(*stats) if current else "Aucun transfert en cours")
        self.bar["value"]=100*stats[0]/max(stats[1],1) if current else 0
        self.pause.configure(text="Reprendre" if paused else "Pause",state="normal" if current else "disabled")
        self.cancel.configure(state="normal" if current else "disabled")
        if self.transfer_mode=="ZIP disponibles":
            versions={r[0]:r[3].get("tag","—") for r in self.rows}
            items=[(name.lower(),name,"Déjà récupéré" if past.get(url,[0,0,""])[2] else "ZIP unique",versions[name])
                   for name,url in eligible(self.rows)]
        elif self.transfer_mode=="File d’attente":
            items=[(i,"/".join(url.split("/")[3:5]),"En attente" if url!=current else title,"—")
                   for i,url in enumerate(waiting)]
        else:
            items=[(i,"/".join(url.split("/")[3:5]),entry[1],date_text(entry[0],"%d/%m à %H:%M"))
                   for i,(url,entry) in enumerate(reversed(past.items()))]
        if self.last_transfers==items:return
        self.last_transfers=items
        tree=self.download_list
        tree.heading("status",text=self.transfer_mode+"   ·   "+str(len(items)))
        tree.delete(*tree.get_children())
        for key,*values in items:tree.insert("","end",iid=str(key),values=values)



def tray(stop,requests,preview=False):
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
        if msg==restart:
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
                for i in ([14,12,11,15,2,16,6] if preview else [14,1,7,12,11,15,13,8,9,2,3,10,5,4,16,6]):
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
    wc=WC(8,handler,0,0,inst,None,None,None,None,"ReleaseTrackerWindow6")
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
            count=len(manager.snapshot()) if manager else jobs.qsize()
            current=(online.is_set(),label,count,tray_image)
            if current!=last:
                data.icon=tray_image or user.LoadIconW(None,32516 if current[0] else 32515)
                data.tip=("Release Tracker · "+("En écoute" if current[0] else "Reconnexion")+" · "+label+(f" · {count} transfert(s)" if count else ""))[:125]
                if preview:data.tip="Release Tracker 6.5 · Aperçu hors ligne"
                added=bool(shell.Shell_NotifyIconW(1 if added else 0,c.byref(data)))
                if added:last=current
    finally:
        shell.Shell_NotifyIconW(2,c.byref(data))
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
    finally:instance.close()
    if launch:
        subprocess.Popen(launch,creationflags=subprocess.CREATE_NO_WINDOW,cwd=root)


instance=None


def desktop(stop,topic=None):
    preview=topic is None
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
    handle=c.c_void_p(api.CreateEventW(None,1,0,r'Local\ReleaseTrackerPC.Silent.3'))
    exists=c.get_last_error()==183
    if not handle: raise c.WinError()
    if exists:
        api.CloseHandle(handle)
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
    topic,extra=load_profile()
    if not auto and (not zipfile.is_zipfile(sys.argv[0]) or "--setup" in sys.argv):
        if c.windll.user32.FindWindowW('ReleaseTrackerPC.Native.2',None):
            input("Quitte l’ancien Release Tracker près de l’horloge, puis appuie sur Entrée.")
            if c.windll.user32.FindWindowW('ReleaseTrackerPC.Native.2',None): return
        if not topic or '--setup' in sys.argv:
            import getpass
            topic=getpass.getpass('Sujet ntfy (masqué) : ').strip()
        if not valid(topic): raise ValueError('Sujet ntfy invalide')
        configure(True,topic,False)
        log('Démarrage automatique configuré · v6')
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
        (Path(__file__).resolve()!=script.resolve() and '--install-v6' not in sys.argv)):
    start(True)
elif __name__=='__main__':
    try: start(False)
    except Exception as exc:
        log('Démarrage impossible · '+type(exc).__name__)
        if not auto and sys.stdin:
            input('Erreur : '+type(exc).__name__+' · Entrée pour quitter.')
