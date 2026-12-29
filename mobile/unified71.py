"""Client Windows V7.2. Une boucle de commandes, une icône et une fenêtre différée."""
import ctypes
import json
import queue
import sqlite3
import sys
import threading
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError

import windows
import Receiver as rt


def read_private(path,default=None):
    if not windows.archive.safe_path(path).exists():return default
    return json.loads(windows.protect(path.read_bytes(),True))


def save_private(path,value):
    temp=windows.archive.safe_path(path.with_suffix("."+uuid.uuid4().hex+".tmp"))
    windows.archive.safe_path(path)
    blob=windows.protect(json.dumps(value).encode())
    with temp.open("xb") as stream:
        stream.write(blob)
        stream.flush()
        windows.os.fsync(stream.fileno())
    # Un lecteur du fichier peut encore retenir brièvement le verrou Windows.
    for delay in (0.02,0.06,0.15,0.3,None):
        try:
            temp.replace(path)
            break
        except PermissionError as exc:
            if delay is None or getattr(exc,"winerror",None) not in (5,32,33):raise
            time.sleep(delay)


class Client:
    preview=False

    def __init__(self,agent,wake):
        self.agent,self.wake=agent,wake
        self.api=agent.api
        self.path=agent.root/"pending71.dpapi"
        self.lock=threading.RLock()
        self.pending=read_private(self.path,[])
        self.settings=getattr(agent,"settings",None)
        if self.settings is None:self.settings=read_private(agent.root/"settings71.dpapi",{})
        self.conflict=None
        self.idle=True
        self.previous={}
        self.recheck=threading.Event()
        self.recheck.set()
        self.review_lock=threading.Lock()
        self.baseline72=[i for i,j in getattr(agent,"jobs",{}).items() if j.get("state")=="done"
                         and not j.get("command",{}).get("auto72")]
        agent.install_capable72=True
        self.cleanup_at=0

    def mod_action(self,op,repo_id="",**params):
        from modservice72 import action
        return action(self,op,repo_id,**params)

    def remember(self):
        save_private(self.agent.root/"settings71.dpapi",self.settings)

    def store(self,changes):
        save_private(self.path,changes)
        self.pending=changes

    def flush(self):
        self.conflict=None
        while self.pending:
            edit=self.pending[0]
            try:
                self.api.send(op="desktop-action",**edit)
            except HTTPError as error:
                error.close()
                if error.code not in (400,409,404):raise
                self.conflict=edit
                return
            self.store(self.pending[1:])

    def change(self,**params):
        with self.lock:
            if params["kind"]!="change":
                self.api.send(op="desktop-action",**params)
                self.wake.set()
                return
            self.batch([params])

    def batch(self,edits):
        # Un seul journal durable avant la première requête, même pour toute la liste.
        with self.lock:
            changes=list(self.pending)
            for params in edits:
                windows.require(params["kind"]=="change")
                value=dict(params["value"])
                for prior in changes.copy():
                    if prior["target"]==params["target"] and prior["value"]["field"]==value["field"]:
                        value["before"]=prior["value"]["before"]
                        changes.remove(prior)
                if value["before"]!=value["next"]:changes.append(dict(params,value=value))
            self.store(changes)
            self.wake.set()
            self.flush()

    def resolve(self,edit,keep,current):
        with self.lock:
            windows.require(self.pending and self.pending[0]==edit)
            changes=self.pending[1:]
            if keep:changes.insert(0,dict(edit,value=dict(edit["value"],before=current)))
            self.store(changes)
            self.flush()

    def verify(self,r,detach=False):
        import installation71 as audit
        name=r["repo"].lower()
        with self.review_lock:
            if detach:tag,result=None,"dissocié"
            else:
                path=self.settings.get("installations",{}).get(name)
                windows.require(path)
                try:
                    folder=audit.directory(path,self.agent.root)
                    refs=audit.sources(self.agent,self.settings,name)
                    tag,result=audit.identify(folder,refs)
                except (ValueError,OSError):
                    tag,result=None,"indisponible"
            # La clé de comparaison protège aussi les changements intervenus pendant la lecture du disque.
            if tag!=r.get("verifiedTag"):
                self.api.send(op="desktop-files",target=r["id"],before=r.get("local"),
                              previous=r.get("verifiedAt"),tag=tag)
            return tag,result

    def review(self):
        from modservice72 import service
        installs=service(self)
        installs.review()
        import cleanup72
        cleanup72.review(installs)
        if not self.settings.get("installations"):return
        snapshot=self.load()
        for r in snapshot["repos"]:
            if installs.local.get(r["id"],{}).get("allowed"):continue
            if r.get("active") and r.get("approved") and self.settings["installations"].get(r["repo"].lower()):
                self.verify(r)

    def authorize(self,name):
        name=windows.validate_repo(name.lower())
        with self.agent.lock:
            entries=dict(self.agent.approved)
            if name not in entries and len(entries)>=20 and self.previous.get("repos"):
                inactive={r["repo"].lower() for r in self.previous["repos"] if not r["active"]}
                for retired in inactive:
                    if not any(j["command"]["repo"]==retired and j["state"] not in windows.END for j in self.agent.jobs.values()):
                        entries.pop(retired,None)
            entries.setdefault(name,{"repo":name,"star":False})
            windows.require(len(entries)<=20)
            save_private(self.agent.root/"approved71.dpapi",list(entries.values()))
            self.agent.approved=entries
            self.agent.sync_at=0
        self.wake.set()

    def load(self):
        with self.lock:
            if self.pending and not self.conflict:self.flush()
            snap=self.api.send(op="desktop",revision=self.previous.get("revision"))
            if snap.get("unchanged"):return self.previous
            self.previous=snap
            self.idle=not (snap["commands"] or any(j["state"] not in windows.END for j in snap["jobs"]))
            # Archive et chemin restent exclusivement sur le PC.
            return snap


def work(agent,stop,wake,client):
    delay=2
    last=None
    def audit():
        try:client.review()
        except (OSError,ValueError,TypeError,KeyError):
            client.recheck.set()
    reviewer=None
    retry_at=0
    next_review=time.monotonic()+1800
    while not stop.is_set():
        try:
            if client.pending and not client.conflict:
                with client.lock:client.flush()
            pause=agent.poll()
            if (getattr(agent,"discover73",False) or getattr(agent,"install_requests",None) or getattr(agent,"retention_requests",None)
                    or time.time()*1000>=getattr(client,"cleanup_at",float("inf"))):client.recheck.set()
            with agent.lock:
                completed=sum(j["state"]=="done" for j in agent.jobs.values())
            if last!=completed:
                client.recheck.set()
                last=completed
            if time.monotonic()>=next_review:
                next_review=time.monotonic()+1800
                client.recheck.set()
            if (client.recheck.is_set() and time.monotonic()>=retry_at and
                    (not reviewer or not reviewer.is_alive())):
                client.recheck.clear()
                reviewer=threading.Thread(target=audit,daemon=True)
                reviewer.start()
                retry_at=time.monotonic()+30
            rt.online.set()
            delay=2
        except (OSError,ValueError,KeyError,TypeError,sqlite3.Error):
            rt.online.clear()
            pause=delay
            delay=min(60,delay*2)
        wake.wait(pause)
        wake.clear()


def startup_args():
    return [str(Path(sys.executable).with_name("pythonw.exe")),"-B",str(getattr(windows,"launcher",Path(__file__).resolve())),"--background"]


def register():
    import winreg
    import subprocess
    value=subprocess.list2cmdline(startup_args())
    windows.require(len(value)<=260)
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,rt.RUN,0,winreg.KEY_READ|winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key,"ReleaseTrackerUnified71",0,winreg.REG_SZ,value)
        windows.require(winreg.QueryValueEx(key,"ReleaseTrackerUnified71")[0]==value)


def tray_logo():
    # Charger le PNG de l’application sans initialiser le moteur Qt dans la zone de notification.
    png=(windows.HERE/"public"/"192.png").read_bytes()
    create=ctypes.windll.user32.CreateIconFromResourceEx
    create.restype=ctypes.c_void_p
    create.argtypes=[ctypes.c_char_p,ctypes.c_ulong,ctypes.c_int,ctypes.c_ulong,
                     ctypes.c_int,ctypes.c_int,ctypes.c_uint]
    return create(png,len(png),1,0x30000,32,32,0)


def loop(agent,background):
    stop,wake=threading.Event(),threading.Event()
    client=Client(agent,wake)
    requests=queue.Queue()
    def tray():
        try:rt.tray(stop,requests,unified=True)
        except Exception:requests.put(0)
    def listen():
        while not stop.is_set():
            if rt.instance.requested(400):requests.put(0)
    import updater71
    rt.label=f"V{updater71.display_version()} Unified"
    try:rt.tray_image=tray_logo()
    except OSError:rt.tray_image=None
    threads=[threading.Thread(target=target,daemon=True) for target in (tray,listen,lambda:work(agent,stop,wake,client))]
    if getattr(agent,"stable",False):
        threads.append(threading.Thread(target=updater71.daily,args=(stop,client.settings),daemon=True))
    for thread in threads:thread.start()
    def ready():
        if getattr(agent,"stable",False) and getattr(windows,"launcher",None):
            updater71.healthy(updater71.home_dir())
    if background:ready()
    if not background:requests.put(0)
    while requests.empty() and not stop.wait(.2):pass
    if not stop.is_set():
        import desk71
        app=desk71.application()
        win=desk71.Unified(client,stop,requests)
        win.reveal()
        if not background:ready()
        app.exec()
    stop.set()
    wake.set()
    for thread in threads:thread.join(1)


def run():
    import msvcrt
    link=read_private(windows.ROOT/"profile71.dpapi")
    root=windows.archive.safe_path(Path(link["root"])) if link else windows.ROOT
    identity=read_private(root/"identity.bin")
    campaign=read_private(root/"comparison.dpapi")
    windows.require(identity and (not campaign or (link and link["plan"]==campaign["plan"] and (campaign["end"]<=time.time()*1000 or link.get("finished")))))
    allowed=read_private(root/"approved71.dpapi")
    windows.require(allowed and len(allowed)<=20)
    api=windows.Transport(identity["origin"],identity["credential"])
    args=sys.argv[1:]
    windows.require(args in [[],["--background"],["--register"]])
    if args==["--register"]:
        api.send(op="desktop")
        return register()
    background=args==["--background"]
    rt.instance=rt.Instance(False,scope="ReleaseTrackerPC.71",show=not background)
    try:
        if not rt.instance.primary:return
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ReleaseTracker.Unified.71")
        with windows.archive.safe_path(root/"client.lock").open("a+b") as lock:
            lock.seek(0)
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            settings=read_private(root/"settings71.dpapi",{})
            agent=windows.Agent(root,api,allowed,can_open=True,settings=settings)
            agent.stable=bool(link)
            loop(agent,background and settings.get("background",True))
    finally:rt.instance.close()


if __name__=="__main__":
    try:
        import updater71
        if not updater71.launch():run()
    except Exception as error:sys.exit("Client Unified indisponible · "+type(error).__name__)
