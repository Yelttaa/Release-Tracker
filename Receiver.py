"""Release Tracker Windows. Double-clic pour installer. Options --stop, --remove, --setup."""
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
        for dest,content in [(script,Path(__file__).read_bytes()),(settings,data)]:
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
    def __init__(self,topic):
        self.channel,self.key=keys(topic)
        self.seen=deque(maxlen=1024)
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
        if not -90<=now-event.get('time',0)<90: return
        log('Appui reçu')
        payload=event.get('message','')
        download=isinstance(payload,str) and payload.startswith('zip1|')
        link=check(payload,self.key,now,download)
        if not link:
            log('Lien refusé : signature, format ou date')
            return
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
            since=self.cursor or str(max(self.start,int(time.time())-85))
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

VERSION = 540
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
label="Version 5.4 · En attente"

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
jobs=queue.Queue(maxsize=10)
pending=set()
last_file=None
last_link=None
last_scan="Contrôle GitHub en attente"
cap=1024**3

def enqueue(url):
    with lock:
        if url in pending: return "ZIP déjà en cours"
        if jobs.full(): return "File pleine · réessaie plus tard"
        pending.add(url)
        jobs.put_nowait(url)
        return "ZIP ajouté à la file"

def download_worker(stop):
    global label
    while not stop.is_set():
        try: url=jobs.get(timeout=.5)
        except queue.Empty: continue
        try:
            for attempt in range(3):
                if stop.is_set(): return
                try:
                    download_zip(url)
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
            with lock: pending.discard(url)
            jobs.task_done()
            log(label)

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

def download_zip(url):
    global label
    label="Vérification du ZIP sur GitHub"
    size,expected=metadata(url)
    if not 0<size<=cap: raise DownloadError("Taille hors limite (1 Gio)")
    folder.mkdir(parents=True,exist_ok=True)
    name=re.sub(r"[^a-zA-Z0-9._-]+","-",unquote(url.rsplit("/",1)[1])[:-4])[:68]
    base="RT-"+url.split("/")[4][:32]+"-"+name
    if expected:
        existing=folder/(base+"-"+expected[7:19]+".zip")
        if existing.is_file() and not existing.is_symlink() and existing.stat().st_size==size and file_hash(existing)==expected:
            open_archive(existing,"Déjà téléchargé · SHA-256 vérifié")
            return
    if shutil.disk_usage(folder).free<size+32*1024**2: raise DownloadError("Espace disque insuffisant")
    tmp=None
    try:
        total=0
        h=hashlib.sha256()
        with build_opener(AssetRedirect).open(url,timeout=35) as data:
            with tempfile.NamedTemporaryFile(dir=folder,delete=False,suffix=".part") as f:
                tmp=Path(f.name)
                while True:
                    block=data.read(262144)
                    if not block: break
                    total+=len(block)
                    if total>size: raise DownloadError("Taille incohérente")
                    h.update(block)
                    f.write(block)
                    label=f"ZIP {total*100//size} % · {size/1048576:.1f} Mo"
        if total!=size: raise IncompleteRead(b'',size-total)
        digest="sha256:"+h.hexdigest()
        if expected and not hmac.compare_digest(expected,digest):raise DownloadError("Empreinte SHA-256 incorrecte")
        with zipfile.ZipFile(tmp) as archive:
            if not archive.infolist(): raise DownloadError("Archive vide")
        target=folder/(base+"-"+digest[7:19]+".zip")
        if target.exists():
            if target.is_file() and not target.is_symlink() and file_hash(target)==digest:
                open_archive(target,"Archive identique")
                return
            target=folder/(base+"-"+os.urandom(8).hex()+".zip")
        tmp.rename(target)
        if os.name=="nt":
            try: Path(str(target)+":Zone.Identifier").write_text("[ZoneTransfer]\nZoneId=3\n")
            except OSError: pass
        open_archive(target,"ZIP enregistré · "+("SHA-256 vérifié" if expected else "Empreinte GitHub absente"))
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
        if title.startswith("[Simulation]") or not ("/releases/tag/" in msg or msg.startswith("Version retirée")): continue
        if not isinstance(event.get('time'),int) or not event.get('id'): continue
        rows[event['id']]=[event['id'],event['time'],str(title)[:110],msg[:1000]]
    return sorted(rows.values(),key=lambda row:row[1])[-20:]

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

def show_history():
    from tkinter import Tk,Text
    w=Tk()
    w.title("Release Tracker   ·   20 dernières alertes")
    t=Text(w,bg="#101827",fg="#e4ecfc",font=("Segoe UI",11),wrap="word",padx=24,pady=20,width=72,height=24)
    t.pack(fill="both",expand=True)
    t.tag_configure("title",foreground="#5ee3c0",font=("Segoe UI",12,"bold"))
    rows=history()
    if not rows:t.insert("end","Aucune alerte enregistrée pour le moment.")
    for _,stamp,title,msg in reversed(rows):
        t.insert("end",time.strftime("%d/%m  %H:%M   ",time.localtime(stamp))+title+"\n","title")
        t.insert("end",msg+"\n\n")
    t.configure(state="disabled")
    w.mainloop()

def notify(topic,text):
    data=json.dumps(dict(topic=topic,title="Release Tracker · Surveillance",message=text,priority=4)).encode()
    with build_opener(NoRedirect).open(Request("https://ntfy.sh/",data=data,headers={"Content-Type":"application/json"}),timeout=12) as res:
        if not json.load(res).get("id"):raise ValueError()

def update():
    # Only signed, owner-authored commits from the default branch. Pin content to that commit.
    if (root/"no-update").exists():return
    entry=read_url(api_url+"/commits?sha=main&path=Receiver.py&per_page=1")[0]
    if (entry.get("author") or {}).get("login","").lower()!=repo.split("/")[0].lower():return
    if not entry["commit"]["verification"]["verified"]:return
    sha=entry["sha"]
    if not re.fullmatch("[0-9a-f]{40}",sha):return
    obj=read_url(api_url+"/contents/Receiver.py?ref="+sha)
    if obj["type"]!="file" or obj["path"]!="Receiver.py" or obj["encoding"]!="base64":return
    raw=base64.b64decode(obj["content"])
    match=re.search(rb"(?m)^VERSION = ([0-9]+)\r?$",raw)
    if not match or int(match[1])<=VERSION:return
    compile(raw,str(script),"exec")
    if script.read_bytes()==raw:return
    tmp=root/"Receiver.new"
    tmp.write_bytes(raw)
    shutil.copyfile(script,root/"Receiver.previous")
    tmp.replace(script)
    log("Nouvelle version prête pour la prochaine session")

def health_worker(topic,stop):
    global last_scan
    alarm=False
    next_update=0
    while not stop.is_set():
        try:
            data=read_url(api_url+"/actions/workflows/tracker.yml/runs?status=success&per_page=3")
            runs=data["workflow_runs"]
            stamp=max(datetime.datetime.fromisoformat(r["updated_at"].replace("Z","+00:00")).timestamp() for r in runs)
            late=time.time()-stamp>=2700
            last_scan=time.strftime("Dernier succès GitHub · %H h %M",time.localtime(stamp))
            if late and not alarm:
                notify(topic,"Aucune exécution réussie depuis 45 min. Vérifie GitHub Actions et cron-job.org.")
            alarm=late
        except Exception as exc:log("Vérification du suivi indisponible · "+type(exc).__name__)
        if time.monotonic()>=next_update:
            try: update()
            except Exception as exc: log("Mise à jour indisponible · "+type(exc).__name__)
            next_update=time.monotonic()+86400
        stop.wait(180)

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

def dispatch_check(token):
    if not re.fullmatch(r"github_pat_[A-Za-z0-9_]{20,250}",token): raise ValueError()
    request=Request(api_url+"/actions/workflows/tracker.yml/dispatches",
                    data=b'{"ref":"main"}',
                    headers={"Authorization":"Bearer "+token,"User-Agent":"ReleaseTracker-PC",
                             "Content-Type":"application/json","Accept":"application/vnd.github+json"})
    with build_opener(NoRedirect).open(request,timeout=12) as res:
        if res.status not in (200,204): raise OSError()

def probe_account(token):
    request=Request("https://api.github.com/user",
                    headers={"Authorization":"Bearer "+token,"User-Agent":"ReleaseTracker-PC",
                             "Accept":"application/vnd.github+json"})
    with build_opener(NoRedirect).open(request,timeout=12) as res:
        if res.status!=200 or not json.load(res).get("login"): raise OSError()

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

def enable_dispatch():
    import tkinter as tk
    from tkinter import messagebox
    w=tk.Tk()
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
    label(editor,"Choisis Only select repositories, limite le jeton à "+repo+" et autorise Actions en lecture et écriture.")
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
            if result[0]=="ok": cancel()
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
    w.mainloop()


def sync_now():
    if not dispatch_file.is_file():
        return "Contrôle sous 30 min. Active « Synchro immédiate » pour accélérer."
    try:
        dispatch_check(protect(dispatch_file.read_bytes(),True).decode("ascii"))
        return "Contrôle demandé à GitHub. Synchronisation en cours."
    except Exception:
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
    for key,(name,star,active,when) in list(edits.items()):
        if key in view:
            if view[key][2]==active and stamp>=when:
                del edits[key]
                continue
            view[key][2]=active
        else: view[key]=[name,star,active]
    return list(view.values())

def post_change(channel,message):
    req=Request("https://ntfy.sh/"+channel,data=message.encode("ascii"),
                headers={"Content-Type":"text/plain; charset=utf-8","Cache":"yes"})
    with build_opener(NoRedirect).open(req,timeout=12) as res:
        if not json.load(res).get("id"):raise OSError()

def windows_cbc(key, iv, data):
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
            out=c.create_string_buffer(len(data))
            size=c.c_ulong()
            check(b.BCryptDecrypt(handle,data,len(data),None,c.create_string_buffer(iv),len(iv),
                                  out,len(data),c.byref(size),1))
            return out.raw[:size.value]
        finally:
            b.BCryptDestroyKey(handle)
    finally:
        b.BCryptCloseAlgorithmProvider(alg,0)

def decode_list(token,topic):
    import zlib
    key=hmac.digest(topic.encode("ascii"),b"tracker/list/key/v1","sha256")
    raw=base64.b64decode(token,altchars=b"-_",validate=True)
    if len(raw)<73 or raw[0]!=128 or not hmac.compare_digest(raw[-32:],hmac.digest(key[:16],raw[:-32],"sha256")):
        raise ValueError()
    stamp=int.from_bytes(raw[1:9],"big")
    packed=windows_cbc(key[16:],raw[9:25],raw[25:-32])
    rows=json.loads(zlib.decompress(packed))
    for name,star,active in rows:
        if repo_name(name)!=name or type(star)!=bool or type(active)!=bool: raise ValueError()
    return stamp,rows

def fetch_list(topic):
    channel="rtlist-"+hmac.digest(topic.encode("ascii"),b"tracker/list/channel/v1","sha256").hex()[:48]
    cache=root/(channel+".bin")
    groups={}
    candidates=[]
    try: candidates.append(cache.read_bytes())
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
        try: stamp,rows=decode_list(token,topic)
        except Exception: continue
        if stamp<=time.time()+300 and (not latest or stamp>latest[0]):
            latest=(stamp,rows,token)
    if not latest: raise ValueError()
    try: cache.write_bytes(latest[2])
    except OSError: pass
    return latest[:2]

def list_dialog(topic):
    import tkinter as tk
    w=tk.Tk()
    w.title("Release Tracker   ·   Mes dépôts")
    bg="#101827"
    w.configure(bg=bg,padx=20,pady=16)
    w.minsize(540,390)
    def line(size,fg):
        item=tk.Label(w,bg=bg,fg=fg,font=("Segoe UI",size),anchor="w")
        item.pack(fill="x",pady=4)
        return item
    title=line(15,"white")
    title.config(text="Mes dépôts")
    line(10,"#adc2dc").config(text="Rechercher par nom ou propriétaire     ·     ★ Favori")
    query=tk.StringVar(master=w)
    search=tk.Entry(w,textvariable=query,font=("Segoe UI",12),relief="flat")
    search.pack(fill="x",ipady=5,pady=6)
    search.focus_set()
    bottom=tk.Frame(w,bg=bg)
    bottom.pack(side="bottom",fill="x",pady=6)
    status=tk.Label(w,bg=bg,fg="#93e4cc",font=("Segoe UI",10),wraplength=550,justify="left",anchor="w")
    status.pack(side="bottom",fill="x",pady=6)
    pane=tk.Frame(w,bg=bg)
    pane.pack(fill="both",expand=True)
    scroll=tk.Scrollbar(pane)
    scroll.pack(side="right",fill="y")
    box=tk.Listbox(pane,height=16,width=62,font=("Segoe UI",11),exportselection=False,
                   relief="flat",bg="#1d2b42",fg="white",selectbackground="#236b77",
                   activestyle="none",yscrollcommand=scroll.set)
    box.pack(fill="both",expand=True)
    scroll.config(command=box.yview)
    rows=[]
    shown=[]
    pending={}
    results=queue.Queue()
    busy=False
    def selection(event=None):
        idx=box.curselection()
        row=shown[idx[0]] if idx else None
        enabled=row and not busy
        active=not row or row[2]
        action.config(text="Retirer du suivi" if active else "Réactiver",
                      bg="#ffb6a4" if active else "#64e4c1",state="normal" if enabled else "disabled")
        return row
    def draw(*args):
        box.delete(0,"end")
        shown.clear()
        for row in sorted(rows,key=lambda r:(not r[2],r[0].lower())):
            name,star,active=row
            if query.get().strip().lower() not in name.lower(): continue
            shown.append(row)
            suffix="   ·   En attente" if name.lower() in pending else "" if active else "   ·   Retiré"
            box.insert("end",(" ★  " if star else "     ")+name+suffix)
            if not active: box.itemconfig("end",fg="#a6b5c9")
        title.config(text=f"Mes dépôts   ·   {sum(r[2] for r in rows)} suivis   ·   {sum(not r[2] for r in rows)} retirés")
        selection()
    def worker(row):
        try:
            if row:
                name,star,active=row
                post_change(*add_message(topic,name,star,"remove1" if active else "restore1"))
                remember_edit(topic,name,star,not active)
                results.put(("sent",(row,"Demande envoyée. Synchronisation…")))
                results.put(("dispatch",sync_now()))
            else: results.put(("list",fetch_list(topic)))
        except Exception:
            results.put(("error","Impossible de synchroniser. Vérifie ta connexion et réessaie après le prochain contrôle."))
    def poll():
        nonlocal busy
        try: kind,data=results.get_nowait()
        except queue.Empty:
            w.after(120,poll)
            return
        if kind=="dispatch":
            status.config(text=data)
            busy=False
            refresh.config(state="normal")
            selection()
            return
        busy=kind=="sent"
        refresh.config(state="disabled" if busy else "normal")
        if busy: w.after(120,poll)
        if kind=="list":
            pending.clear()
            pending.update(local_edits(topic))
            stamp,items=data
            rows[:]=preview_changes(items,pending,stamp)
            write_edits(topic,pending)
            status.config(text="Dernière liste reçue le "+time.strftime("%d/%m à %H:%M",time.localtime(stamp))+"   ·   Contrôle toutes les 30 min")
        elif kind=="sent":
            row,message=data
            name,star,active=row
            pending[name.lower()]=[name,star,not active,int(time.time())]
            rows[:]=preview_changes(rows,pending,0)
            status.config(text=message)
        else: status.config(text=data)
        draw()
        if kind=="sent":
            for pos,item in enumerate(shown):
                if item[0]==name: box.selection_set(pos)
            if box.curselection(): box.see(box.curselection()[0])
            selection()
        if pending and kind!="error" and dispatch_file.exists():
            if time.time()-max(v[3] for v in pending.values())<100:
                schedule_poll()
    timer=None
    def schedule_poll():
        nonlocal timer
        if timer: w.after_cancel(timer)
        timer=w.after(12000,start)
    def start(row=None):
        nonlocal busy
        if busy:return
        busy=True
        refresh.config(state="disabled")
        selection()
        status.config(text="Transmission…" if row else "Synchronisation…")
        threading.Thread(target=worker,args=(row,),daemon=True).start()
        w.after(120,poll)
    def change():
        row=selection()
        if not row:return
        start(row)
    refresh=tk.Button(bottom,text="Actualiser",command=start,relief="flat",padx=14,pady=5)
    refresh.pack(side="left")
    action=tk.Button(bottom,command=change,relief="flat",padx=14,pady=5)
    action.pack(side="right")
    box.bind("<<ListboxSelect>>",selection)
    query.trace_add("write",draw)
    w.bind("<Escape>",lambda event:w.destroy())
    start()
    w.mainloop()


def add_dialog(topic):
    import tkinter as tk
    w=tk.Tk()
    w.title("Release Tracker   ·   Ajouter un dépôt")
    w.configure(bg="#101827",padx=24,pady=20)
    w.resizable(False,False)
    def line(text,fg="#adc2dc",size=10):
        elem=tk.Label(w,text=text,bg="#101827",fg=fg,font=("Segoe UI",size),anchor="w",justify="left")
        elem.pack(fill="x",pady=4)
        return elem
    line("Ajouter un dépôt GitHub", "#ffffff",16)
    line("Colle l’URL d’un dépôt public ou saisis propriétaire/dépôt.")
    field=tk.Entry(w,font=("Segoe UI",12),width=52,relief="flat",bg="#eaf3fc",fg="#142332")
    field.pack(fill="x",ipady=7,pady=8)
    field.focus_set()
    star=tk.BooleanVar(value=False)
    tk.Checkbutton(w,text="Favori · notifications prioritaires",variable=star,bg="#101827",
                   selectcolor="#293c53",activebackground="#101827",fg="white",
                   activeforeground="white",font=("Segoe UI",10)).pack(anchor="w",pady=6)
    hint=line("Le dépôt apparaîtra dans Mes dépôts dès l’envoi.","#93e4cc")
    hint.configure(wraplength=440)
    results=queue.Queue()
    def worker(value,fav):
        try:
            name=send_add(topic,value,fav)
            remember_edit(topic,name,fav,True)
            results.put((True,name+" · "+sync_now()))
        except HTTPError as exc:
            results.put((False,"Dépôt introuvable ou privé." if exc.code==404 else f"Erreur HTTP {exc.code}. Réessaie plus tard."))
        except ValueError: results.put((False,"Vérifie l’URL. Utilise la page principale du dépôt GitHub."))
        except Exception: results.put((False,"Connexion impossible. Vérifie ton réseau puis réessaie."))
    def poll():
        try: ok,message=results.get_nowait()
        except queue.Empty:
            w.after(120,poll)
            return
        button.configure(state="normal",text="Ajouter un autre dépôt" if ok else "Réessayer")
        field.configure(state="normal")
        if ok:
            field.delete(0,"end")
            star.set(False)
        hint.configure(text=message,fg="#74ecc8" if ok else "#ffac96")
        field.focus_set()
    def submit():
        if button.cget("state")=="disabled": return
        value=field.get()
        try: repo_name(value)
        except ValueError:
            hint.configure(text="Colle l’adresse https://github.com/propriétaire/dépôt",fg="#ffac96")
            return
        button.configure(state="disabled",text="Vérification…")
        field.configure(state="disabled")
        hint.configure(text="Vérification du dépôt public…",fg="#adc2dc")
        threading.Thread(target=worker,args=(value,star.get()),daemon=True).start()
        w.after(120,poll)
    button=tk.Button(w,text="Ajouter au suivi",command=submit,font=("Segoe UI",11,"bold"),relief="flat",bg="#64e4c1",fg="#0c2530")
    button.pack(fill="x",ipady=5,pady=9)
    w.bind("<Return>",lambda event:submit())
    w.bind("<Escape>",lambda event:w.destroy())
    w.mainloop()



def tray(stop,topic):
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
        if msg==0x8062 and lp in (0x202,0x205):
            menu=P(user.CreatePopupMenu())
            try:
                options=[label, "Historique des alertes","Dossier des ZIP","Journal de connexion","Modifier la liste GitHub initiale",
                         "Quitter", last_scan,"Rouvrir le dernier ZIP","Rouvrir la dernière page","Voir les contrôles GitHub","Ajouter un dépôt…","Mes dépôts…","Synchro immédiate…"]
                for i in [1,7,12,11,13,8,9,2,3,10,5,4,6]:
                    text=options[i-1]
                    user.AppendMenuW(menu,1 if i in (1,7) or (i==8 and not last_file) or (i==9 and not last_link) else 0,i,text)
                pos=w.POINT()
                user.GetCursorPos(c.byref(pos))
                user.SetForegroundWindow(P(hwnd))
                selected=user.TrackPopupMenu(menu,0x102,pos.x,pos.y,0,P(hwnd),None)
                if selected==13: enable_dispatch()
                if selected==12: list_dialog(topic)
                if selected==11: add_dialog(topic)
                if selected==2: show_history()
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
    wc=WC(0,handler,0,0,inst,None,None,None,None,"ReleaseTrackerSilent4")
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
        while not stop.wait(.15):
            while user.PeekMessageW(c.byref(msg),None,0,0,1):
                user.TranslateMessage(c.byref(msg))
                user.DispatchMessageW(c.byref(msg))
            current=(online.is_set(),label,jobs.qsize())
            if current!=last:
                data.icon=user.LoadIconW(None,32516 if current[0] else 32515)
                data.tip=("Release Tracker · "+("En écoute" if current[0] else "Reconnexion")+" · "+label+(f" · {jobs.qsize()} en attente" if jobs.qsize() else ""))[:125]
                added=bool(shell.Shell_NotifyIconW(1 if added else 0,c.byref(data)))
                if added:last=current
    finally:
        shell.Shell_NotifyIconW(2,c.byref(data))
        user.DestroyWindow(P(hwnd))


def main():
    if os.name!='nt': raise OSError('Windows requis')
    import winreg
    api=c.WinDLL('kernel32',use_last_error=True)
    api.CreateEventW.restype=c.c_void_p
    handle=c.c_void_p(api.CreateEventW(None,1,0,r'Local\ReleaseTrackerPC.Silent.3'))
    exists=c.get_last_error()==183
    if not handle: raise c.WinError()
    if '--remove' in sys.argv or '--stop' in sys.argv:
        if exists: api.SetEvent(handle)
        if '--remove' in sys.argv:
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,RUN,0,winreg.KEY_READ|winreg.KEY_SET_VALUE) as k:
                try:
                    if str(script).lower() in winreg.QueryValueEx(k,NAME)[0].lower():
                        winreg.DeleteValue(k,NAME)
                except FileNotFoundError: pass
            settings.unlink(missing_ok=True)
            script.unlink(missing_ok=True)
            dispatch_file.unlink(missing_ok=True)
            for f in root.glob("Edits-*.dat"): f.unlink(missing_ok=True)
        return
    if exists:
        if auto: return
        if script.exists() and script.read_bytes()==Path(__file__).read_bytes():
            os.startfile(str(journal))
            return
        api.SetEvent(handle)
        api.CloseHandle(handle)
        for _ in range(50):
            time.sleep(.1)
            handle=c.c_void_p(api.CreateEventW(None,1,0,r'Local\ReleaseTrackerPC.Silent.3'))
            if not handle: raise c.WinError()
            if c.get_last_error()!=183: break
            api.CloseHandle(handle)
        else: raise RuntimeError("Ancienne instance toujours active")
    topic,extra=load_profile()
    if not auto:
        if c.windll.user32.FindWindowW('ReleaseTrackerPC.Native.2',None):
            input("Quitte l’ancien Release Tracker près de l’horloge, puis appuie sur Entrée.")
            if c.windll.user32.FindWindowW('ReleaseTrackerPC.Native.2',None): return
        if not topic or '--setup' in sys.argv:
            topic=input('Nom du sujet ntfy, sans ntfy.sh/ : ').strip()
        if not valid(topic): raise ValueError('Sujet ntfy invalide')
        configure(True,topic,False)
        log('Démarrage automatique configuré · v5')
        api.CloseHandle(handle)
        exe=Path(sys.executable).with_name('pythonw.exe')
        subprocess.Popen([str(exe),'-I',str(script),'--background'],creationflags=subprocess.CREATE_NO_WINDOW,cwd=root)
        return
    if not valid(topic): raise ValueError('Profil absent')
    stop=threading.Event()
    def halt():
        api.WaitForSingleObject(handle,0xffffffff)
        stop.set()
    threading.Thread(target=halt,daemon=True).start()
    receiver=Receiver(topic)
    threading.Thread(target=receiver.listen,args=(stop,os.startfile),daemon=True).start()
    threading.Thread(target=download_worker,args=(stop,),daemon=True).start()
    for worker in (history_worker,health_worker):
        threading.Thread(target=worker,args=(topic,stop),daemon=True).start()
    try: tray(stop,topic)
    except Exception as exc:
        log("Icône indisponible · "+type(exc).__name__)
        stop.wait()
    log('Arrêt')

if __name__=='__main__':
    try: main()
    except Exception as exc:
        log('Démarrage impossible · '+type(exc).__name__)
        if not auto and sys.stdin:
            input('Erreur : '+type(exc).__name__+' · Entrée pour quitter.')
