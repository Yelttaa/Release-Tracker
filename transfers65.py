"""File de transferts Windows, protégée par DPAPI et indépendante de Qt."""
import hmac
import json
import os
import re
import shutil
import threading
import time
import zipfile
import archives65 as az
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
                saved=json.loads(rt.protect(az.safe_path(self.path).read_bytes(),True))
                if not isinstance(saved,dict) or len(saved)>100:raise ValueError()
                for url,item in saved.items():
                    if (not rt.valid_link(url,True) or not re.fullmatch("[a-f0-9]{32}",item["id"])
                        or not Path(item["folder"]).is_absolute() or not isinstance(item["pause"],bool)
                        or not isinstance(item["launch"],bool)):raise ValueError()
                    if item.get("cancel"):continue
                    item.update(speed=0,state="En pause" if item["pause"] else "En attente",cancel=False)
                    self.items[url]=item
            except Exception:
                self.items.clear()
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
        if self.readonly:return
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
                cancel=False,launch=launch,state="En attente",integrity="En attente",speed=0,received=0,total=0)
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

    def part_id(self,j):
        path=az.safe_path(self.part(j))
        return az.stamp(path)[:2]

    def remove_part(self,j):
        path=self.part(j)
        if path.exists() and self.part_id(j)==j.get("partial_id"):
            path.unlink()
            j.pop("partial_id",None)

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
                with self.cv:
                    j.update(pause=True,state="En pause",speed=0,integrity="Écriture impossible")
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
        success=duplicate=removed=False
        folder,proof,count=None,"",0
        policy=az.options(rt.preferences,az.identify(url)[0].lower())
        j["extract"]=policy["extract"]
        def tick():self.checkpoint(j)
        def before_publish(folder,proof,count,digest):
            with self.cv:
                j["published"]=[str(folder),proof,count,digest]
                self.persist()
        try:
            for attempt in range(3):
                self.checkpoint(j)
                try:
                    path,digest=self.transfer(url,j)
                    if path is None:
                        folder,proof,count=j.pop("previous")
                        folder=Path(folder)
                        j["integrity"]="Dossier vérifié"
                        message="Déjà extrait • fichiers vérifiés"
                        success=duplicate=True
                        break
                    tick()
                    j.update(state="Vérification de l’intégrité",integrity="En attente",speed=0)
                    if j.get("expected") and not hmac.compare_digest(j["expected"],digest):
                        raise rt.DownloadError("Empreinte SHA-256 incorrecte")
                    az.inspect(path,tick)
                    tick()
                    if rt.file_hash(path)!=digest:raise rt.DownloadError("Fichier modifié")
                    j["integrity"]="CRC et SHA-256" if j.get("expected") else "CRC vérifié"
                    if policy["extract"]:
                        _,base=az.location(rt,j["folder"],url)
                        existing=az.previous(rt,url,base,digest,tick,j.get("published"))
                        if existing:
                            folder,proof,count=existing
                            duplicate=True
                        else:
                            folder=az.destination(base,path)
                            proof,count=az.extract(rt,path,digest,folder,j,tick,before_publish)
                        message="Déjà extrait" if duplicate else "Extraction terminée"
                        j.update(state=message,speed=0)
                        if not policy["keep_versions"] and not duplicate:
                            try:az.retire(rt,url,folder,tick)
                            except (OSError,az.Unsafe):message+=" • anciennes versions conservées"
                        if policy["delete_zip"]:
                            try:removed=az.delete_owned(rt,path,j,digest,folder,proof,tick)
                            except (OSError,az.Unsafe):removed=False
                            message+=" • ZIP supprimé" if removed else " • ZIP conservé"
                        if not removed:saved=path
                    else:
                        saved=path
                        message="Terminé • SHA-256 vérifié" if j.get("expected") else "Terminé • sans empreinte publiée"
                    success=True
                    break
                except (URLError,TimeoutError,ConnectionError,IncompleteRead) as exc:
                    delay=3*(attempt+1)
                    if isinstance(exc,HTTPError):
                        exc.close()
                        if exc.code not in (408,429,500,502,503,504):raise
                        retry=(exc.headers or {}).get("Retry-After","")
                        if retry.isdecimal():delay=min(300,max(1,int(retry)))
                    if attempt==2:
                        if j.get("expected") and 0<j["received"]<j["total"] and self.part(j).is_file():
                            j.update(pause=True,integrity="Interruption réseau • reprise disponible")
                            raise Suspended() from exc
                        raise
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
        except az.Unsafe as exc:message=str(exc)
        except HTTPError as exc:message=f"Échec HTTP {exc.code}"
        except (URLError,TimeoutError,ConnectionError,IncompleteRead):
            message="Échec réseau"
        except (OSError,ValueError,zipfile.BadZipFile):
            message="Erreur de fichier ou archive incompatible"
        except Exception:message="Transfert impossible"
        if not success:
            folder,proof,count=None,"",0
            if message!="Annulé" and j["state"] in ("Extraction en cours","Validation des fichiers"):
                message="Échec de l’extraction • "+message
        if success and folder and policy["open_folder"] and not self.stop.is_set():
            try:
                if az.safe_path(folder).is_dir():rt.open_directory(folder)
            except (OSError,az.Unsafe):message+=" • ouverture impossible"
        elif saved and not folder and (j["launch"] or rt.preferences.get("auto_open",False)):
            rt.open_archive(saved,message)
        if saved:rt.last_file=saved
        retained=j.get("archive","")
        with self.cv:
            try:self.remove_part(j)
            except (OSError,az.Unsafe):rt.log("Fichier partiel inaccessible")
            entry=[int(time.time()),message,str(saved or ""),digest,j["received"],j.get("integrity","Non confirmée"),j.get("bytes",0),
                   str(folder or ""),proof,count,retained if not removed else ""]
            rt.completed.pop(url,None)
            rt.completed[url]=entry
            while len(rt.completed)>500:rt.completed.pop(next(iter(rt.completed)))
            history=rt.preferences.setdefault("transfers",[])
            history.append([url,entry])
            history[:]=history[-2000:]
            self.items.pop(url,None)
            rt.save_desktop_settings()
            self.persist()
        if not rt.download_topic or duplicate or message=="Annulé":return
        if (policy["notify"] if success else rt.preferences.get("notify_failure",False)):
            if success and folder:
                text=az.confirmation(url,j["received"],count,removed,bool(j.get("bytes")))
            elif success:text="Archive vérifiée sur le PC."
            else:text="Échec du téléchargement sur le PC.\n"+message
            try:rt.notify(rt.download_topic,text)
            except Exception:rt.log("Notification de transfert indisponible")

    def transfer(self,url,j):
        rt=self.rt
        j["state"]="Vérification GitHub"
        size,expected=rt.metadata(url)
        if not 0<size<=rt.cap:raise rt.DownloadError("Taille hors limite")
        dest,base_folder=az.location(rt,j["folder"],url)
        dest.mkdir(parents=True,exist_ok=True)
        base=destination_name(url)
        tmp=self.part(j)
        if az.linked(tmp) or tmp.exists() and self.part_id(j)!=j.get("partial_id"):
            raise rt.DownloadError("Fichier partiel non reconnu")
        if tmp.exists() and (not expected or j.get("expected")!=expected or tmp.stat().st_size>size):
            self.remove_part(j)
        current=tmp.stat().st_size if tmp.exists() else 0
        with self.cv:
            j.update(total=size,expected=expected,received=current)
            self.persist()
        if j.get("extract") and j.get("published") and not Path(j.get("archive","")).is_file():
            known=expected or j.get("digest")
            prior=az.previous(rt,url,base_folder,known,lambda:self.checkpoint(j),j["published"])
            if prior:
                j.update(previous=(str(prior[0]),*prior[1:]),received=size)
                return None,known
        if j.get("extract") and expected:
            prior=az.previous(rt,url,base_folder,expected,lambda:self.checkpoint(j))
            if prior:
                j.update(previous=(str(prior[0]),*prior[1:]),received=size)
                return None,expected
        if j.get("archive"):
            staged=Path(j["archive"])
            if staged.parent==dest and staged.is_file() and az.stamp(staged)==j.get("owned"):
                digest=rt.file_hash(staged)
                if digest==expected or (not expected and digest==j.get("digest") and staged.stat().st_size==size):
                    j.update(received=size)
                    return staged,digest
            j.pop("owned",None)
            j.pop("archive",None)
        if expected:
            existing=dest/(base+"-"+expected[7:19]+".zip")
            if existing.is_file() and not existing.is_symlink() and existing.stat().st_size==size and rt.file_hash(existing)==expected:
                az.stamp(existing)
                j.update(received=size,archive=str(existing))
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
                if current and self.part_id(j)!=j.get("partial_id"):raise az.Unsafe("Fichier partiel remplacé")
                with tmp.open("ab" if current else "xb") as file:
                    if not current:
                        with self.cv:
                            j["partial_id"]=self.part_id(j)
                            self.persist()
                    info=os.fstat(file.fileno())
                    if [info.st_dev,info.st_ino]!=j["partial_id"]:raise az.Unsafe("Fichier partiel remplacé")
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
        j.update(state="Vérification de l’intégrité",speed=0)
        if self.part_id(j)!=j["partial_id"]:raise az.Unsafe("Fichier partiel remplacé")
        digest=rt.file_hash(tmp)
        if expected and not hmac.compare_digest(expected,digest):
            refused=dest/("RT-"+os.urandom(16).hex()+".zip.refuse")
            tmp.rename(refused)
            j["archive"]=str(refused)
            raise rt.DownloadError("Empreinte SHA-256 incorrecte • fichier refusé")
        target=dest/(base+"-"+digest[7:19]+".zip")
        if target.exists():
            if target.is_file() and not target.is_symlink() and rt.file_hash(target)==digest:
                az.stamp(target)
                j["archive"]=str(target)
                self.remove_part(j)
                return target,digest
            target=dest/(base+"-"+os.urandom(8).hex()+".zip")
        tmp.rename(target)
        if os.name=="nt":
            try:Path(str(target)+":Zone.Identifier").write_text("[ZoneTransfer]\nZoneId=3\n")
            except OSError:pass
        j.update(archive=str(target),owned=az.stamp(target),digest=digest)
        with self.cv:self.persist()
        return target,digest
