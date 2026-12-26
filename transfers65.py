"""File de transferts Windows, protégée par DPAPI et indépendante de Qt."""
import hashlib
import hmac
import json
import os
import re
import shutil
import threading
import time
import zipfile
from pathlib import Path
from http.client import IncompleteRead
from urllib.error import URLError, HTTPError
from urllib.request import Request
from urllib.parse import unquote


class Suspended(Exception):
    pass


class Cancelled(Exception):
    pass


def destination_name(url):
    name=re.sub(r"[^a-zA-Z0-9._-]+","-",unquote(url.rsplit("/",1)[1])[:-4])[:68]
    return "RT-"+url.split("/")[4][:32]+"-"+name


def offset_allowed(response,offset,total):
    if not offset:return getattr(response,"status",200)==200
    return (response.status==206 and
            response.headers.get("Content-Range")==f"bytes {offset}-{total-1}/{total}")


class Manager:
    def __init__(self,rt,stop):
        self.rt,self.stop=rt,stop
        self.path=rt.root/"Transfers.dat"
        self.cv=threading.Condition()
        self.items={}
        self.active=set()
        self.next_block=0
        self.threads=[]
        self.readonly=False
        if self.path.is_file():
            try:
                for url,item in json.loads(rt.protect(self.path.read_bytes(),True)).items():
                    if not rt.valid_link(url,True) or not re.fullmatch("[a-f0-9]{32}",item["id"]):continue
                    item.update(speed=0,state="En pause" if item.get("pause") else "En attente",cancel=False)
                    self.items[url]=item
            except Exception:
                self.readonly=True
                rt.log("File chiffrée illisible • écriture désactivée")

    def snapshot(self):
        with self.cv:return {u:j.copy() for u,j in self.items.items()}

    def persist(self):
        if self.readonly:raise OSError()
        tmp=self.path.with_suffix(".tmp")
        tmp.write_bytes(self.rt.protect(json.dumps(self.items).encode()))
        tmp.replace(self.path)

    def start(self):
        for i in range(4):
            t=threading.Thread(target=self.worker,name=f"ZIP-{i}",daemon=True)
            self.threads.append(t)
            t.start()

    def add(self,url,launch=False):
        if not self.rt.valid_link(url,True):return "Adresse ZIP refusée"
        with self.cv:
            if self.readonly:return "File indisponible"
            if url in self.items:return "ZIP déjà en cours"
            if len(self.items)>=100:return "File pleine"
            key="/".join(url.split("/")[3:5]).lower()
            folder=self.rt.preferences.get("folders",{}).get(key,str(self.rt.folder))
            self.items[url]=dict(id=os.urandom(16).hex(),folder=str(folder),pause=False,
                cancel=False,launch=launch,state="En attente",scan="En attente",speed=0,received=0,total=0)
            try:self.persist()
            except OSError:
                self.items.pop(url)
                return "Enregistrement de la file impossible"
            self.cv.notify_all()
            return "ZIP ajouté à la file"

    def control(self,url,action):
        with self.cv:
            j=self.items.get(url)
            if not j:return
            if action=="cancel":
                j["cancel"]=True
                if url not in self.active:
                    self.remove_part(j)
                    del self.items[url]
            elif action in ("pause","resume"):
                j["pause"]=action=="pause"
                j["state"]="En pause" if j["pause"] else "En attente"
                j["speed"]=0
            self.persist()
            self.cv.notify_all()

    def part(self,j):
        return Path(j["folder"])/("RT-"+j["id"]+".part")

    def remove_part(self,j):
        path=self.part(j)
        if path.is_file() and not path.is_symlink():path.unlink(missing_ok=True)

    def checkpoint(self,j):
        if j["cancel"]:raise Cancelled()
        if self.stop.is_set() or j["pause"]:raise Suspended()

    def throttle(self,j,count):
        rate=self.rt.preferences.get("bandwidth",0)
        if rate<=0:return
        with self.cv:
            self.next_block=max(time.monotonic(),self.next_block)+count/(1048576*rate)
            deadline=self.next_block
        while deadline>time.monotonic():
            self.checkpoint(j)
            self.stop.wait(max(0,min(.1,deadline-time.monotonic())))

    def worker(self):
        while not self.stop.is_set():
            with self.cv:
                ready=[url for url,j in self.items.items() if not j["pause"] and url not in self.active]
                if not ready or len(self.active)>=self.rt.preferences.get("parallel",2):
                    self.cv.wait(2)
                    continue
                url=ready[0]
                self.active.add(url)
                j=self.items[url]
            try:
                self.run_job(url,j)
            except Exception:
                self.rt.log("Échec du traitement du transfert")
            finally:
                with self.cv:
                    self.active.discard(url)
                    self.cv.notify_all()

    def run_job(self,url,j):
        rt=self.rt
        saved=None
        digest=""
        message="Échec du transfert"
        try:
            for attempt in range(3):
                self.checkpoint(j)
                try:
                    path,digest=self.transfer(url,j)
                    self.checkpoint(j)
                    j.update(state="Analyse Defender",scan="Analyse en cours",speed=0)
                    if not rt.scan_zip(path):
                        j["scan"]="Non validée"
                        raise rt.DownloadError("Analyse antivirus non validée")
                    self.checkpoint(j)
                    if rt.file_hash(path)!=digest:raise rt.DownloadError("Fichier modifié")
                    j["scan"]="Validée"
                    message="Terminé • SHA-256 vérifié" if j.get("expected") else "Terminé • sans empreinte publiée"
                    saved=path
                    rt.last_file=path
                    if j["launch"] or rt.preferences.get("auto_open",False):
                        rt.open_archive(path,message)
                    break
                except (URLError,TimeoutError,ConnectionError,IncompleteRead) as exc:
                    delay=3*(attempt+1)
                    if isinstance(exc,HTTPError):
                        exc.close()
                        if exc.code not in (408,429,500,502,503,504):raise
                        retry=(exc.headers or {}).get("Retry-After","")
                        if retry.isdecimal():delay=min(300,max(1,int(retry)))
                    if attempt==2:raise
                    j["state"]=f"Nouvel essai {attempt+2}/3"
                    for _ in range(delay*4):
                        self.checkpoint(j)
                        self.stop.wait(.25)
        except Suspended:
            with self.cv:
                j.update(speed=0,state="En pause" if j["pause"] else "En attente")
                self.persist()
            return
        except Cancelled:message="Annulé"
        except rt.DownloadError as exc:message=str(exc)
        except HTTPError as exc:message=f"Échec HTTP {exc.code}"
        except (URLError,TimeoutError,ConnectionError,IncompleteRead):
            message="Échec réseau"
        except (OSError,ValueError,zipfile.BadZipFile):
            message="Erreur de fichier ou archive incompatible"
        except Exception:message="Transfert impossible"
        with self.cv:
            try:self.remove_part(j)
            except OSError:rt.log("Fichier partiel inaccessible")
            self.items.pop(url,None)
            self.persist()
            entry=[int(time.time()),message,str(saved or ""),digest,j["received"],j["scan"],j.get("bytes",0)]
            rt.completed.pop(url,None)
            rt.completed[url]=entry
            while len(rt.completed)>500:rt.completed.pop(next(iter(rt.completed)))
            history=rt.preferences.setdefault("transfers",[])
            history.append([url,entry])
            history[:]=history[-2000:]
            rt.save_desktop_settings()
        if rt.download_topic and message!="Annulé" and rt.preferences.get("notify" if saved else "notify_failure",False):
            try:rt.notify(rt.download_topic,"Téléchargement terminé sur le PC." if saved else "Échec du téléchargement sur le PC.")
            except Exception:rt.log("Notification de transfert indisponible")

    def transfer(self,url,j):
        rt=self.rt
        j["state"]="Vérification GitHub"
        size,expected=rt.metadata(url)
        if not 0<size<=rt.cap:raise rt.DownloadError("Taille hors limite")
        dest=Path(j["folder"])
        dest.mkdir(parents=True,exist_ok=True)
        base=destination_name(url)
        tmp=self.part(j)
        if tmp.is_symlink():raise rt.DownloadError("Fichier partiel non valide")
        if tmp.exists() and (not expected or j.get("expected")!=expected or tmp.stat().st_size>size):
            self.remove_part(j)
        current=tmp.stat().st_size if tmp.exists() else 0
        with self.cv:
            j.update(total=size,expected=expected,received=current)
            self.persist()
        if expected:
            existing=dest/(base+"-"+expected[7:19]+".zip")
            if existing.is_file() and not existing.is_symlink() and existing.stat().st_size==size and rt.file_hash(existing)==expected:
                j.update(received=size)
                return existing,expected
        if shutil.disk_usage(dest).free<size-current+32*1024**2:raise rt.DownloadError("Espace disque insuffisant")
        if current<size:
            self.checkpoint(j)
            req=Request(url,headers={"Range":f"bytes={current}-"} if current else {})
            with rt.build_opener(rt.AssetRedirect).open(req,timeout=35) as data:
                if current and data.status==200:
                    self.remove_part(j)
                    current=0
                if not offset_allowed(data,current,size):raise rt.DownloadError("Réponse de reprise incorrecte")
                started=time.monotonic()
                j.update(state="En cours",received=current)
                if not current and tmp.exists():self.remove_part(j)
                with tmp.open("ab" if current else "xb") as file:
                    while True:
                        self.checkpoint(j)
                        block=data.read(131072)
                        if not block:break
                        self.throttle(j,len(block))
                        if j["received"]+len(block)>size:raise rt.DownloadError("Taille incohérente")
                        file.write(block)
                        j["received"]+=len(block)
                        j["bytes"]=j.get("bytes",0)+len(block)
                        j["speed"]=(j["received"]-current)/max(.05,time.monotonic()-started)
        if tmp.stat().st_size!=size:raise IncompleteRead(b"")
        self.checkpoint(j)
        j.update(state="Vérification du ZIP",speed=0)
        digest=rt.file_hash(tmp)
        if expected and not hmac.compare_digest(digest,expected):raise rt.DownloadError("Empreinte SHA-256 incorrecte")
        with zipfile.ZipFile(tmp) as archive:
            if not archive.infolist():raise rt.DownloadError("Archive vide")
        target=dest/(base+"-"+digest[7:19]+".zip")
        if target.exists():
            if target.is_file() and not target.is_symlink() and rt.file_hash(target)==digest:
                self.remove_part(j)
                return target,digest
            target=dest/(base+"-"+os.urandom(8).hex()+".zip")
        tmp.rename(target)
        if os.name=="nt":
            try:Path(str(target)+":Zone.Identifier").write_text("[ZoneTransfer]\nZoneId=3\n")
            except OSError:pass
        return target,digest
