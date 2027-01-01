"""Interface Qt Unified. La démonstration reste strictement locale."""
import base64
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import queue
import subprocess
import threading
import time
import uuid
import weakref
from urllib.error import HTTPError, URLError
from urllib.request import build_opener, ProxyHandler, Request

import windows
import updater71
import Receiver as rt
from desktop65 import Window, application, scroll, compact, size_text
from art65 import theme, Switch, Card, line, text, badge, button, icon, COLORS, INK, DIM, set_avatar
from PySide6.QtWidgets import QDialog, QInputDialog, QLineEdit, QMessageBox, QCheckBox
from art65 import ComboBox as QComboBox
from PySide6.QtCore import QTimer, Qt, QBuffer, QIODevice, QStandardPaths
from PySide6.QtGui import QImageReader, QPixmap


UNAVAILABLE="Fichier indisponible sur GitHub pour cette version"


class AvatarCache:
    """Un portrait par propriétaire, conservé sous DPAPI hors du profil synchronisé."""
    LIMIT=256*1024
    TTL=24*3600
    RETRY=5*60

    def __init__(self,results,folder=None):
        self.results=results
        self.folder=folder or Path(QStandardPaths.writableLocation(QStandardPaths.GenericCacheLocation))/"ReleaseTracker"/"avatars"
        self.disk=ThreadPoolExecutor(1,thread_name_prefix="rt-cache")
        self.network=ThreadPoolExecutor(3,thread_name_prefix="rt-avatar")
        self.retry={}
        self.labels={}
        self.keys={}

    def close(self):
        self.disk.shutdown(wait=False,cancel_futures=True)
        self.network.shutdown(wait=False,cancel_futures=True)

    @classmethod
    def decode(cls,raw):
        windows.require(0<len(raw)<=cls.LIMIT)
        buffer=QBuffer()
        buffer.setData(raw)
        buffer.open(QIODevice.ReadOnly)
        reader=QImageReader(buffer)
        windows.require(bytes(reader.format()) in (b"png",b"jpeg",b"webp",b"gif"))
        size=reader.size()
        windows.require(0<size.width()<=512 and 0<size.height()<=512)
        image=reader.read()
        windows.require(not image.isNull())
        return image.scaled(96,96,Qt.KeepAspectRatio,Qt.SmoothTransformation)

    def read(self,key,show,finish):
        from unified71 import read_private
        path=self.folder/(hashlib.sha256(key.encode()).hexdigest()+".dpapi")
        cached=None
        try:
            if windows.archive.safe_path(path).stat().st_size<=2*self.LIMIT:
                record=read_private(path)
                image=self.decode(base64.b64decode(record["image"],validate=True))
                age=time.time()-record["at"]
                cached=record
                self.results.put(("portrait",show,image,None))
                if 0<=age<self.TTL:
                    self.results.put(("portrait",finish,self.TTL-age,None))
                    return
        except (OSError,ValueError,TypeError,KeyError):
            pass
        # Le cache reste lisible immédiatement pour les autres propriétaires hors connexion.
        self.network.submit(self.fetch,key,path,cached,show,finish)

    def fetch(self,key,path,cached,show,finish):
        from unified71 import save_private
        delay=self.RETRY
        try:
            headers={"User-Agent":"ReleaseTracker-Windows","Accept":"image/png,image/jpeg,image/webp,image/gif"}
            etag=(cached or {}).get("etag")
            if isinstance(etag,str) and re.fullmatch(r'(?:W/)?"[!-~]{1,160}"',etag):
                headers["If-None-Match"]=etag
            request=Request("https://avatars.githubusercontent.com/"+key+"?s=96",headers=headers)
            try:
                with build_opener(windows.NoRedirect()).open(request,timeout=5) as response:
                    windows.require(response.status==200 and response.headers.get_content_type() in
                                    ("image/png","image/jpeg","image/webp","image/gif"))
                    raw=response.read(self.LIMIT+1)
                    image=self.decode(raw)
                    record={"image":base64.b64encode(raw).decode("ascii"),"etag":response.headers.get("ETag","")[:170]}
                    self.results.put(("portrait",show,image,None))
            except HTTPError as exc:
                exc.close()
                if exc.code!=304 or not cached or "If-None-Match" not in headers:raise
                record=cached
            delay=self.TTL
            record["at"]=time.time()
            windows.archive.safe_path(self.folder).mkdir(parents=True,exist_ok=True)
            save_private(path,record)
        except (OSError,ValueError):
            pass
        finally:
            self.results.put(("portrait",finish,delay,None))

    def request(self,owner,key,pictures):
        if self.retry.get(owner,0)>time.monotonic():return
        self.retry[owner]=float("inf")
        def show(image):
            from shiboken6 import isValid
            if self.keys.get(owner)!=key:return
            pictures[owner]=pixmap=QPixmap.fromImage(image)
            for label in list(self.labels.get(owner,())):
                if isValid(label) and label.property("portrait")==key:
                    set_avatar(label,pixmap)
        def finish(delay):
            if self.keys.get(owner)==key:self.retry[owner]=time.monotonic()+delay
        self.disk.submit(self.read,key,show,finish)

    def update(self,repos,pictures):
        keys={}
        for r in repos:
            owner=r["repo"].partition("/")[0].lower()
            if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,38}",owner):continue
            uid=r.get("avatar")
            if re.fullmatch(r"[1-9][0-9]{0,15}",str(uid)):keys[owner]=f"u/{uid}"
            else:keys.setdefault(owner,owner)
        for owner,key in self.keys.items():
            if keys.get(owner)!=key:
                self.retry.pop(owner,None)
                pictures.pop(owner,None)
                self.labels.pop(owner,None)
        self.keys=keys


class Demo:
    preview=True

    def __init__(self):
        self.origin="http://127.0.0.1:4778"
        self.cookie=subprocess.check_output(["node","pair-preview.mjs","--pipe"],cwd=windows.HERE,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),stderr=subprocess.DEVNULL).decode()
        windows.require(len(self.cookie)==43)

    def call(self,path,data=None):
        headers={"X-RT-Client":"mobile","Origin":self.origin,"Content-Type":"application/json","Cookie":"rt7="+self.cookie}
        req=Request(self.origin+"/api/"+path,data=None if data is None else json.dumps(data).encode(),headers=headers)
        with build_opener(ProxyHandler({}),windows.NoRedirect()).open(req,timeout=4) as f:
            return json.loads(f.read(1048576))

    def load(self):
        return self.call("desktop")


    def change(self,**params):
        return self.call("action",dict(params,stamp=int(time.time()*1000),nonce=str(uuid.uuid4())))


def action(kind,target="",value=None):
    return dict(kind=kind,target=target,value=value)


def patch(r,field,value):
    return action("change",r.get("id","global"),dict(field=field,before=r.get(field),next=value))


def timestamp(ms):
    return dt.datetime.fromtimestamp(ms/1000).strftime("%d/%m à %H:%M") if ms else "—"


def file_caption(a):
    size=size_text(round(a["size"]*1048576)).replace(".",",")
    return f'{a["file"].rsplit(".",1)[-1].upper()}   ·   {a["file"]}   ·   {size}'


def same_asset(row,asset):
    if row.get("asset") is not None and asset.get("asset") is not None:
        return row["asset"]==asset["asset"]
    return not row.get("file") or row["file"]==asset["file"]


def presentation(data):
    rows,alerts,read=[],[],set()
    for r in data["repos"]:
        name=r["repo"]
        order=r["releases"]
        summary=r["summary"]
        selected=next((p for p in order if not p.get("withdrawn") and p["tag"]==summary.get("tag")),None)
        failed=r.get("fetchStatus") in ("error","inaccessible","quota","full") or r.get("failed",False)
        meta=dict(unified=summary,source=r,failed=failed,days=r.get("days",{}),local=r.get("local"),downloaded=r.get("downloaded"),
                  checked=(r.get("checked") or data["last"] or 0)//1000)
        if summary.get("tag"):
            meta.update(tag=summary["tag"],beta=summary["tag"]==summary.get("beta"))
            at=summary.get("publishedAt") or (selected or {}).get("at")
            if at:meta["published"]=dt.datetime.fromtimestamp(at/1000,dt.timezone.utc).isoformat()
        if selected:
            p=selected
            meta.update(beta=bool(p.get("beta") or p.get("prerelease") or meta["beta"]),summary=p.get("notes",""),
                url=f"https://github.com/{name}/releases/tag/{p['tag']}")
            if p.get("file"):
                meta["archives"]=[[f"https://github.com/{name}/releases/download/{p['tag']}/{a['file']}",round(a["size"]*1048576)] for a in p.get("archives") or [p]]
        rows.append([name,r["star"],r["active"],meta])
        for p in order:
            if not r["active"] or p.get("dismissed"):continue
            if p.get("read"):read.add(p["id"])
            title=("Préversion" if p.get("beta") or p.get("prerelease") or p["tag"]==summary.get("beta") else "Version stable")+" · "+p["tag"]
            body=title+"\n\n"+p.get("notes","")+"\n\n"+f"https://github.com/{name}/releases/tag/{p['tag']}"
            alerts.append((p["id"],p["at"]//1000,title,body))
    return rows,sorted(alerts,key=lambda a:a[1],reverse=True),read


from dashboard71 import Dashboard
from suivi73 import Suivi
import translation72


class Unified(Suivi,Dashboard,Window):
    unified=True
    page_descriptions=list(Window.page_descriptions)
    page_descriptions[6]="Préférences et historique de Release Tracker"

    def __init__(self,client,stop=None,requests=None):
        self.client=client
        self.file_preview=client.preview
        self.version=updater71.display_version()
        self.environment="Démo liée" if client.preview else "V"+self.version
        self.details=None
        self.detail_key=None
        self.detail_dirty=False
        self.translation_views={}
        self.translation_limits={}
        self.transfers={}
        self.recycled_ids=set()
        self.data={}
        self.publications={}
        self.last_sync=0
        self.error=False
        self.sync_problem=""
        self.busy=False
        self.reload_queue=False
        self.portraits=None
        super().__init__(rt,stop or threading.Event(),requests or queue.Queue(),None,True)
        self.setWindowTitle(f"Release Tracker   ·   V{self.version} Unified   ·   "+("Aperçu en direct" if client.preview else "Windows"))
        if not client.preview:
            self.portraits=AvatarCache(self.results)
            self.cfg=client.settings
            self.expanded=self.cfg.get("collapsed") not in (True,"true","1")
            self.build_side()
            if self.cfg.get("geometry"):
                from PySide6.QtCore import QByteArray
                self.restoreGeometry(QByteArray.fromHex(str(self.cfg["geometry"]).encode()))
            self.cfg.setdefault("minimize",True)
        self.sync_timer=QTimer(self)
        self.sync_timer.timeout.connect(self.automatic)
        self.sync_timer.start(1800 if client.preview else 9000)

    def automatic(self):
        if self.portraits and self.isVisible():
            for owner,labels in self.portraits.labels.items():
                if labels:self.portraits.request(owner,self.portraits.keys[owner],self.pictures)
        if self.translation_views or self.data.get("prefs",{}).get("sync",True) or self.error or getattr(self.client,"pending",None):self.refresh()

    def avatar(self,name,size=34):
        label=super().avatar(name,size)
        owner=label.property("owner")
        key=self.portraits and self.portraits.keys.get(owner)
        if key:
            label.setProperty("portrait",key)
            self.portraits.labels.setdefault(owner,weakref.WeakSet()).add(label)
            self.portraits.request(owner,key,self.pictures)
        return label

    def shutdown(self):
        for box in self.findChildren(QDialog):
            if box.isVisible():box.reject()
        if hasattr(self,"sync_timer"):self.sync_timer.stop()
        if self.portraits:self.portraits.close()
        super().shutdown()

    def say(self,value,kind="blue"):
        translation72.notice(self.toast,value,kind)
        self.toast.show()
        self.toast_timer.start(6500)

    def report_error(self,exc):
        return windows.error_message(exc)

    def save(self):
        super().save()
        if not self.client.preview:self.client.remember()

    def closeEvent(self,event):
        if self.client.preview:
            self.stop.set()
            event.accept()
        else:super().closeEvent(event)

    def refresh(self):
        if not self.isVisible() or self.busy:return
        self.busy=True
        def fetch():
            try:return self.client.load()
            except Exception as exc:
                message=self.report_error(exc)
                if hasattr(exc,"close"):exc.close()
                return message
        self.submit("unified",fetch,self.received)

    def received(self,data):
        self.busy=False
        if self.reload_queue:
            # La lecture en cours pouvait précéder le retrait de la demande.
            self.reload_queue=False
            if self.isVisible():return self.refresh()
        self.error=data is None or isinstance(data,str)
        if self.error:
            message=data or "Erreur de synchronisation. Nouvelle tentative automatique."
            if self.sync_problem!=message:self.say(message,"red")
            self.sync_problem=message
            return
        if self.sync_problem:self.say("Synchronisation rétablie.","green")
        self.sync_problem=""
        self.last_sync=time.time()
        for update in list(self.translation_views.values()):update(data)
        if self.translation_limits:
            now=time.monotonic()
            self.translation_limits={k:t for k,t in self.translation_limits.items() if t>now}
        if not self.client.preview:
            self.sync_timer.setInterval(3500 if self.detail_key or self.translation_views else 10000 if self.client.idle else 4000)
        recycled={j["id"] for j in data.get("jobs",[]) if self.is_recycled(j)}
        cleanup_changed=self.recycled_ids!=recycled
        if data==self.data and not cleanup_changed:
            if self.detail_dirty:self.refresh_detail()
            return
        self.recycled_ids=recycled
        if self.detail_key:
            def detail_state(snapshot):
                repo=next((x for x in snapshot["repos"] if x["id"]==self.detail_key),None)
                ids={p["id"] for p in repo["releases"]} if repo else set()
                jobs=[(j["id"],j["state"]) for j in snapshot["jobs"] if j["release"] in ids]
                queue=[c for c in snapshot.get("commands",[]) if c["target"] in ids]
                return repo,jobs,queue
            self.detail_dirty|=cleanup_changed or detail_state(data)!=detail_state(self.data)
        previous_tab=self.transfer_tab
        if self.page==3 and previous_tab==0:
            previous={j["id"] for j in self.data.get("jobs",[]) if j.get("issue")=="unavailable"}
            failed=any(j.get("issue")=="unavailable" and j["id"] not in previous for j in data["jobs"])
            if failed and not any(c["kind"]=="download" for c in data.get("commands",[])) and all(
                    j["state"] in windows.END for j in data["jobs"]):
                self.transfer_tab=1
        self.data=data
        if self.portraits:self.portraits.update(data["repos"],self.pictures)
        accent={"menthe":COLORS["green"],"bleu":COLORS["blue"],"lilas":COLORS["purple"]}.get(data["prefs"].get("color"),COLORS["green"])
        if self.accent!=accent:
            self.accent=accent
            self.cfg.setdefault("legacyAccent71",self.cfg.get("accent"))
            self.cfg["accent"]=accent
            application().setStyleSheet(theme(accent))
            self.build_side()
        self.stamp=(data.get("last") or 0)//1000
        self.rows,self.alerts,self.read=presentation(data)
        self.map_jobs()
        self.cfg.update({k:v for k,v in data.get("prefs",{}).items() if k in ("alerts","quiet","keepZip","sync")})
        self.cfg["categories"]={r["repo"].lower():r["category"] for r in data["repos"] if r.get("category")}
        for r in data["repos"]:self.cfg.setdefault("aliases",{}).setdefault(r["repo"].lower(),r["name"])
        if self.detail_dirty:self.refresh_detail()
        if self.page in (1,2):self.draw_table()
        elif self.page in (4,5):self.update_timeline()
        elif self.page==3:
            position=self.job_area.verticalScrollBar().value() if previous_tab==self.transfer_tab else 0
            self.navigate(3)
            if position:
                # Qt recalcule la plage de défilement après la mise en page.
                area=self.job_area
                QTimer.singleShot(0,area,lambda:area.verticalScrollBar().setValue(position))
        elif self.page!=8 or self.settings_page==0:self.navigate(self.page)
        self.update_status()

    def refresh_detail(self):
        # Conserver une saisie en cours, même pendant une synchronisation.
        if not self.details or application().activeModalWidget()!=self.details:return
        updated=next((row for row in self.rows if row[3]["source"]["id"]==self.detail_key),None)
        self.details.accept()
        if updated:self.detail(updated)

    def update_status(self):
        super().update_status()
        state="Conflit à résoudre" if getattr(self.client,"conflict",None) else "Échec de synchro" if self.error else "Synchronisation" if self.busy else "Connecté" if self.last_sync else "En attente"
        for label,value in zip(self.connections,[state,"Connecté" if self.data.get("pc") else "Déconnecté"]):
            label.setText(value)
            color=COLORS[{"Connecté":"green","En attente":"gray","Synchronisation":"blue","Échec de synchro":"red"}.get(value,"orange")]
            label.setToolTip(self.sync_problem if value=="Échec de synchro" else value)
            if label.property("stateColor")!=color:
                label.setProperty("stateColor",color)
                label.setStyleSheet(f"color:{color};font-size:12px;font-weight:600;background:transparent;")
        if self.page==0:
            s=max(0,int((self.data.get("next") or 0)/1000-time.time()))
            self.clock.setText(f"{s//60} min {s%60:02d} s" if self.data else "—")
            n=self.data.get("counts",{})
            self.transfer_count.setText(str(n.get("active","—")))
            if self.error:self.clock.setText("—")
            self.scan.setText(f"{n.get('installed',0)} installées   ·   {n.get('pending',0)} en attente\n"+
                (self.sync_problem or state if self.error or not self.last_sync else self.data.get("monitor") or "Synchronisé à "+time.strftime("%H:%M:%S",time.localtime(self.last_sync))))
            self.transfer_count.setText(str(sum(j["state"] not in windows.END for j in self.data.get("jobs",[]))))

    def check_now(self):
        conflict=getattr(self.client,"conflict",None)
        if not conflict:return self.refresh()
        target=conflict["target"]
        field=conflict["value"]["field"]
        sources=self.data["repos"]
        if field=="read":sources=[p for r in sources for p in r["releases"]]
        row=self.data["prefs"] if target=="global" else next((r for r in sources if r["id"]==target),None)
        if row is None:
            if QMessageBox.question(self,"Modification en attente",
                    "L’élément a disparu. Abandonner uniquement cette modification locale ?",
                    QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
                self.submit("resolve",lambda:self.client.resolve(conflict,False,None),lambda _:self.refresh())
            return
        box=QMessageBox(self)
        box.setTextFormat(Qt.PlainText)
        box.setWindowTitle("Conflit de synchronisation")
        box.setText(f"Sur ce PC • {conflict['value']['next']}\nSur le relais • {row.get(field)}")
        mine=box.addButton("Garder ma valeur",QMessageBox.AcceptRole)
        remote=box.addButton("Garder le relais",QMessageBox.DestructiveRole)
        box.addButton(QMessageBox.Cancel)
        box.exec()
        if box.clickedButton() in (mine,remote):
            keep=box.clickedButton()==mine
            self.submit("resolve",lambda:self.client.resolve(conflict,keep,row.get(field)),lambda _:self.refresh())

    def send(self,*changes):
        if not changes:return
        withdrawal=changes[0]["kind"] in ("withdraw","withdrawAll")
        def send_batch():
            if hasattr(self.client,"batch") and all(c["kind"]=="change" for c in changes):
                try:self.client.batch(changes)
                except HTTPError:
                    raise
                except (ConnectionError,TimeoutError,URLError):
                    if not self.client.pending:raise
                    return False
            else:
                try:
                    for params in changes:self.client.change(**params)
                except HTTPError as error:
                    if not withdrawal or error.code!=409:raise
                    error.close()
                    return "stale"
        def done(result):
            if result is False:
                self.error=True
                return self.say("Modifications enregistrées sur ce PC. Reprise à la reconnexion.","orange")
            if result=="stale":self.say("La file a changé. Vérifie les transferts en cours.","orange")
            elif getattr(self.client,"conflict",None):self.say("Conflit · clique sur Synchroniser","orange")
            else:self.say("Dépôt ajouté." if changes[0]["kind"]=="add" else "Modification synchronisée","green")
            if self.busy:self.reload_queue=True
            self.refresh()
        self.submit("unified-edit",send_batch,done)

    def edit(self,rows,kind):
        if not rows:return self.say("Sélectionne un dépôt.")
        if kind=="remove1" and QMessageBox.question(self,"Suspendre","Suspendre le suivi sur les deux appareils ?")!=QMessageBox.Yes:return
        if kind not in ("star2","remove1","restore1"):return self.detail(rows[0])
        self.send(*(patch(m["source"],"star",not star) if kind=="star2" else
                    patch(m["source"],"active",kind=="restore1") for _,star,_,m in rows))

    def add(self):
        url,ok=QInputDialog.getText(self,"Ajouter un dépôt","Adresse publique GitHub")
        if not ok:return
        if not url.strip():return self.say("Adresse GitHub invalide.","red")
        self.send(action("add","",url.strip()))

    def mark_all(self):
        self.send(action("readAll"))

    def download_options(self,row):
        r=row[3]["source"]
        if not r["active"] or r.get("failed") or r.get("repoType")=="watch":return []
        p=next((p for p in r["releases"] if p["tag"]==row[3].get("tag")),None)
        return row[3].get("archives",[]) if p and self.eligible(p) else []

    def eligible(self,p,again=False):
        if not p.get("file") or p.get("withdrawn") or p.get("missing") or p.get("labOnly"):return []
        owner=self.publications.get(p["id"],({},None))[0]
        if (owner.get("repoType")=="watch" or owner.get("approved") is False
            or owner.get("ignore") and owner["ignore"]==p.get("tag") or not owner.get("active",True)):return []
        result=[]
        for a in p.get("archives") or [p]:
            if any(c["kind"]=="download" and c["target"]==p["id"] and same_asset(c,a)
                   for c in self.data.get("commands",[])):continue
            existing=self.job(p,a)
            if (not existing and not again) or (again and existing and existing["state"]=="done"):
                result.append(a)
        return result

    def request_files(self,p,again=False,queue=None):
        choices=self.eligible(p,again)
        if not choices:return self.say("Aucun fichier disponible pour cette action.")
        asset=choices[0].get("asset")
        if p.get("archives"):
            box,v=self.dialog("Choisir les fichiers",580)
            v.addWidget(text("Sélectionne un ou plusieurs fichiers de cette publication.",13,DIM))
            body,items=line(False,8,(2,2,10,2))
            checks=[]
            owner=next((r for r in self.data.get("repos",[]) if p in r["releases"]),{})
            preferred=(owner.get("assetPolicy") or {}).get("selected",[])
            for a in choices:
                option=QCheckBox(file_caption(a))
                option.setToolTip(file_caption(a))
                option.setChecked(a["file"] in preferred if owner.get("assetPolicy") else not checks)
                items.addWidget(option)
                checks.append(option)
            items.addStretch()
            area=scroll(body)
            area.setMinimumHeight(min(330,len(choices)*48+40))
            v.addWidget(area)
            confirm=button("Télécharger",box.accept,"down","main")
            def update_selection():
                confirm.setEnabled(0<sum(opt.isChecked() for opt in checks)<=50)
            for option in checks:option.toggled.connect(update_selection)
            update_selection()
            v.addWidget(confirm)
            if not box.exec():return
            asset=[a["asset"] for a,opt in zip(choices,checks) if opt.isChecked()]
            if not asset:return
        cmd=action("again" if again else "download",p["id"],asset)
        if queue is not None:queue.append(cmd)
        else:self.send(cmd)

    def queue_rows(self,rows):
        changes=[]
        for row in rows:
            source=next((r for r in self.data["repos"] if r["repo"].lower()==row[0].lower()),None)
            if not source or not source["active"]:continue
            p=next((p for p in source["releases"] if p["tag"]==row[3].get("tag")),None)
            if p and self.eligible(p):self.request_files(p,queue=changes)
        if changes:self.send(*changes)
        else:self.say("Aucun nouveau fichier compatible. Consulte la fiche pour ouvrir un dossier existant.")

    def is_recycled(self,job):
        jobs=getattr(getattr(self.client,"agent",None),"jobs",{})
        return bool(job.get("recycled") or jobs.get(job["id"],{}).get("recycled"))

    def recycled_download(self,rid):
        repo=next((r for r in self.data.get("repos",[]) if r["id"]==rid),None)
        if not repo:return None
        tag=repo.get("downloaded") or repo["summary"].get("tag")
        release=next((p for p in repo["releases"] if p["tag"]==tag),None)
        if release:
            job=self.job(release)
            if job and self.is_recycled(job):return release
        return None

    def job(self,p,asset=None):
        retired=None
        for j in self.data.get("jobs",[]):
            if j["release"]!=p["id"] or j["state"]=="cancelled":continue
            if asset is not None and not same_asset(j,asset):continue
            if not self.is_recycled(j):return j
            retired=j
        return retired

    def file_info(self,p):
        files=p.get("archives") or [p]
        label=text(file_caption(files[0]) if len(files)==1 else f"{len(files)} fichiers disponibles",12,DIM)
        label.setWordWrap(True)
        label.setToolTip("\n".join(map(file_caption,files)))
        return label

    def customize(self,row):
        from suivi73 import valid_text
        r=row[3]["source"]
        box,v=self.dialog("Personnaliser ce dépôt")
        alias=QLineEdit(self.alias(row[0]))
        category=QLineEdit(r.get("category") or "")
        for title,field,limit in (("Nom local sur le PC",alias,48),("Catégorie commune",category,40)):
            field.setMaxLength(limit)
            field.setAccessibleName(title)
            v.addWidget(text(title,13,DIM))
            v.addWidget(field)
        warning=text("⚠  Utilise des lettres, chiffres, espaces, points, tirets, + ou _.",12,COLORS["orange"],wrap=True)
        warning.hide()
        v.addWidget(warning)
        def save():
            if not valid_text(category.text()):
                warning.show()
                category.setFocus()
                return
            box.accept()
        v.addWidget(button("Enregistrer",save,"check","main"))
        if box.exec():
            self.cfg.setdefault("aliases",{})[row[0].lower()]=alias.text().strip()
            self.save()
            if category.text().strip()!=(r.get("category") or ""):
                self.send(patch(r,"category",category.text().strip()))
            self.navigate(self.page)

    def rules(self,row):
        from inspect_ui71 import options
        options(self,row)

    def archive_settings(self,row):
        from inspect_ui71 import options
        options(self,row,True)

    def detail(self,row):
        r=row[3]["source"]
        box,v=self.dialog(self.alias(row[0]),670)
        self.details=box
        self.detail_key=r["id"]
        if not self.client.preview:self.sync_timer.setInterval(3500)
        box.finished.connect(lambda *args:self.forget(box))
        if not self.client.preview and not r.get("approved"):
            def allow():
                if QMessageBox.question(box,"Autorisation locale","Autoriser les téléchargements de ce dépôt sur ce PC ?")==QMessageBox.Yes:
                    box.accept()
                    def authorized(_):
                        self.say("Téléchargements autorisés sur ce PC.","green")
                        self.refresh()
                    self.submit("approve",lambda:self.client.authorize(r["repo"]),authorized)
            v.addWidget(button("Autoriser ce dépôt sur le PC",allow,"shield"))
        def set_value(field,value):
            box.accept()
            self.send(patch(r,field,value))
        self.version_panel(row,box,v,set_value)
        body,items=line(False,10,(2,2,12,2))
        area=scroll(body)
        screen=self.screen().availableGeometry()
        narrow=screen.width()<540
        area.setMinimumHeight(max(224 if narrow else 160,min(360,screen.height()-440)))
        v.addWidget(area)
        if not r["releases"] and r["summary"]["status"]=="Tags uniquement":
            items.addWidget(text("Ce dépôt propose des tags sans publication GitHub.",13,DIM,wrap=True))
        for p in r["releases"]:
            card=Card(pad=13)
            bar,h=line(True)
            h.addWidget(text(p["tag"],15,INK,True,elide=True),1)
            if narrow:
                card.col.addWidget(bar)
                bar,h=line(True,5)
            preview=p.get("beta") or p.get("prerelease") or p["tag"]==r["summary"].get("beta")
            for label,flag,color in (("Installée",r.get("local")==p["tag"],"green"),
                                     ("Téléchargée",r.get("downloaded")==p["tag"],"blue"),
                                     ("Préversion",preview,"purple")):
                if flag:h.addWidget(badge(label,COLORS[color]))
            if h.count():card.col.addWidget(bar)
            bar,h=line(True)
            if p.get("file"):card.col.addWidget(self.file_info(p))
            job=self.job(p)
            if self.eligible(p):
                h.addWidget(button("Télécharger",lambda p=p:self.request_files(p),"down","main"))
            if job and job["state"]=="done":
                if self.is_recycled(job):
                    h.addWidget(badge("Dossier mis à la Corbeille",DIM))
                    if self.eligible(p,True):h.addWidget(button("Télécharger à nouveau",lambda p=p:self.again(p),"down"))
                elif job.get("extracted") or job.get("verified") and (job.get("zipOnly") or job.get("fileOnly")):
                    h.addWidget(button("Dossier",lambda j=job:self.destination(j["id"]),"folder"))
                    if self.eligible(p,True):
                        h.addWidget(button("",lambda p=p:self.again(p),"down"))
                        h.itemAt(h.count()-1).widget().setToolTip("Télécharger à nouveau")
            elif job and job.get("issue")=="unavailable":
                card.col.addWidget(text("✕  "+UNAVAILABLE+". Choisis une autre version si disponible.",12,COLORS["red"],wrap=True))
            elif job and job["state"]=="error" and r.get("repoType")!="watch":
                h.addWidget(button("Réessayer",lambda j=job:self.send(action("retry",j["id"])),"update","main"))
            if h.count()>1 or self.screen().availableGeometry().width()<700:
                h.addStretch()
                card.col.addWidget(bar)
                bar,h=line(True)
            if r.get("local")!=p["tag"]:
                h.addWidget(button("Marquer comme installée",lambda p=p:set_value("local",p["tag"]),"check"))
                if narrow:
                    card.col.addWidget(bar)
                    bar,h=line(True)
            h.addWidget(button("Notes",lambda p=p:self.notes(p),"repos"))
            h.addWidget(button("Réactiver" if r.get("ignore")==p["tag"] else "Ignorer",
                       lambda p=p:set_value("ignore",None if r.get("ignore")==p["tag"] else p["tag"])))
            link=button("",lambda p=p:self.open_url("https://github.com/"+r["repo"]+"/releases/tag/"+p["tag"]),"open","quiet")
            link.setToolTip("Ouvrir la publication GitHub")
            h.addWidget(link)
            card.col.addWidget(bar)
            items.addWidget(card)
        items.addStretch()
        box.open()

    def forget(self,box):
        if self.details is box:
            self.details=self.detail_key=None
            self.detail_dirty=False
            if not self.client.preview:self.sync_timer.setInterval(10000 if self.client.idle else 4000)

    def note_view(self,box,p):
        return translation72.Reader(self,box,p)

    def notes(self,p):
        box,v=self.dialog("Changements • "+p["tag"],660)
        box.resize(660,610)
        view=self.note_view(box,p)
        v.addWidget(view)
        if p.get("file"):v.addWidget(self.file_info(p))
        if self.eligible(p):v.addWidget(button("Télécharger",lambda:self.request_files(p),"down","main"))
        bar,h=line(True)
        repo=next((r["repo"] for r in self.data["repos"] if r["id"]==view.rid),None)
        if repo:
            url=f"https://github.com/{repo}/releases/tag/{p['tag']}"
            h.addWidget(button("Publication GitHub",lambda:self.open_url(url),"open","quiet"))
        h.addStretch()
        h.addWidget(button("Fermer",box.accept))
        v.addWidget(bar)
        box.open()
        if not p.get("read"):self.send(patch(p,"read",True))

    def repositories(self):
        super().repositories()
        from suivi73 import TYPES
        from art65 import ComboBox
        selector=ComboBox()
        selector.setAccessibleName("Filtrer par type de dépôt")
        selector.addItem("Tous les types",None)
        for value,label in TYPES.items():selector.addItem(label,value)
        selector.setCurrentIndex(max(0,selector.findData(getattr(self,"type_filter",None))))
        def filter_type(index):
            self.type_filter=selector.itemData(index)
            self.draw_table()
        selector.activated.connect(filter_type)
        selector.setSizeAdjustPolicy(ComboBox.AdjustToMinimumContentsLengthWithIcon)
        selector.setMinimumContentsLength(8)
        selector.setMaximumWidth(195)
        bar=self.search.parentWidget().layout()
        self.repo_filters=(bar.itemAt(bar.count()-2).widget(),selector)
        self.search_hint=self.search.placeholderText()
        bar.addWidget(selector)
        if self.page==1:
            from inspect_ui71 import review_all
            bar.addWidget(self.toolbar_button(760,"Versions",lambda:review_all(self),"repos"))

    def filter_category(self,value):
        if self.repo_filters[0].currentIndex()==0:value="Toutes les catégories"
        super().filter_category(value)

    def fit_page(self):
        super().fit_page()
        if self.page not in (1,2) or not hasattr(self,"repo_filters"):return
        from shiboken6 import isValid
        category,kind=self.repo_filters
        if not isValid(category) or not isValid(kind):return
        tight=self.width()-self.sidebar.width()<800
        self.search.setPlaceholderText("Rechercher" if tight else self.search_hint)
        for field,title,label,width in ((category,"Toutes les catégories","Catégories",119),
                                        (kind,"Tous les types","Types",93)):
            blocked=field.blockSignals(True)
            field.setItemText(0,label if tight else title)
            field.setMaximumWidth(width if tight else 195)
            field.setToolTip(title if not field.currentIndex() else field.currentText())
            field.blockSignals(blocked)

    def again(self,p):
        if QMessageBox.question(self,"Nouvelle copie","Télécharger à nouveau sans remplacer les fichiers existants ?")==QMessageBox.Yes:
            self.request_files(p,True)

    def open_url(self,url):
        if self.client.preview:return super().open_url(url)
        if rt.valid_link(url,False):windows.os.startfile(url)

    def open_event(self,event):
        for r in self.data.get("repos",[]):
            for p in r["releases"]:
                if p["id"]!=event[0]:continue
                if not p.get("read"):self.send(patch(p,"read",True))
                box,v=self.dialog(self.alias(r["repo"])+" · "+p["tag"],660)
                box.resize(660,610)
                area=self.note_view(box,p)
                v.addWidget(area)
                bar,h=line(True)
                h.addWidget(button("Publication GitHub",lambda:self.open_url(event[-1]),"open","quiet"))
                h.addStretch()
                if p.get("file"):v.addWidget(self.file_info(p))
                if self.eligible(p):
                    h.addWidget(button("Télécharger",lambda:self.request_files(p),"down","main"))
                elif self.eligible(p,True):
                    h.addWidget(button("Télécharger à nouveau",lambda:self.again(p),"down","main"))
                v.addWidget(bar)
                box.open()
                return
        super().open_event(event)

    def withdraw_requests(self,ids):
        question=(f"Annuler les demandes de téléchargement en attente ({len(ids)}) ?\n"
                  "Les transferts déjà transmis au PC continueront.")
        if QMessageBox.question(self,"Annuler toutes les demandes",question,
                                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            self.send(action("withdrawAll","downloads",list(ids)))

    def draw_requests(self,layout):
        commands=[c for c in self.data.get("commands",[]) if c["kind"]=="download"]
        if not commands:return
        # Limiter la confirmation à cette vue, même si une autre demande arrive entre-temps.
        ids=tuple(c["id"] for c in commands if c.get("id") and not c.get("sent"))
        header,h=line(True)
        h.addWidget(text(f"Demandes en attente · {len(commands)}",14,INK,True,elide=True),1)
        if ids:
            h.addWidget(button("Annuler toutes les demandes",lambda:self.withdraw_requests(ids),"close"))
        layout.addWidget(header)
        for cmd in commands:
            r,p=self.publications.get(cmd["target"],({},{}))
            tag=cmd.get("tag") or p.get("tag") or "—"
            name=r.get("repo")
            card=Card(pad=15)
            bar,row=line(True)
            if name:row.addWidget(self.avatar(name))
            title,col=line(False,2)
            label=self.alias(name) if name else "Publication"
            col.addWidget(text(f"{label}  ·  {tag}",14,INK,True,elide=True))
            col.addWidget(text(cmd.get("file") or p.get("file") or "—",12,DIM,elide=True))
            row.addWidget(title,1)
            if cmd.get("id") in ids:
                cancel=button("Annuler",lambda ident=cmd["id"]:self.send(action("withdraw",ident)),"close")
                cancel.setAccessibleName(f"Annuler la demande de {label} {tag} · {cmd.get('file','')}")
                row.addWidget(cancel)
            card.col.addWidget(bar)
            status="Transmise au PC" if cmd.get("sent") else (
                "En attente de transfert" if self.data.get("pc") else "En attente de connexion du PC")
            at=cmd.get("requestedAt")
            date=dt.datetime.fromtimestamp(at/1000).strftime("%d/%m/%Y à %H:%M") if at else "—"
            card.col.addWidget(text(f"ⓘ  {status}   ·   Demande du {date}",12,COLORS["blue"],wrap=True))
            layout.addWidget(card)

    def history_action(self,name,item,row):
        if item[1]!=UNAVAILABLE:return
        source=next((r for r in self.rows if r[0]==name),None)
        if source:row.addWidget(button("Autres versions",lambda:self.detail(source),"repos"))

    def draw_jobs(self):
        if self.job_signature is None:self.cleanup_rows={}
        super().draw_jobs()
        if self.transfer_tab==1:self.update_cleanup_rows(int(time.time()*1000))

    def map_jobs(self):
        self.publications=publications={p["id"]:(r,p) for r in self.data["repos"] for p in r["releases"]}
        names={"queued":"En attente","running":"En cours","paused":"En pause","checking":"Vérification",
               "extracting":"Extraction en cours","cancelled":"Annulé","error":"Échec","done":"Extraction terminée"}
        self.transfers={}
        history=[]
        for j in sorted(self.data["jobs"],key=lambda x:x["at"]):
            if j["release"] not in publications:continue
            r,p=publications[j["release"]]
            tag=j.get("tag") or p["tag"]
            url=f"https://github.com/{r['repo']}/releases/download/{tag}/{j.get('file') or p.get('file') or 'archive.zip'}"
            total=j.get("total") or round(p.get("size",0)*1048576)
            state=UNAVAILABLE if j.get("issue")=="unavailable" else names[j["state"]]
            if j["state"]=="done" and (j.get("zipOnly") or j.get("fileOnly")):
                state=url.rsplit(".",1)[-1].upper()+" vérifié"
            if j["state"] in windows.END:
                done=j["state"]=="done"
                recycled=self.is_recycled(j)
                if recycled:state="Dossier mis à la Corbeille"
                history.append((url,[j["at"]//1000,state,"","",total,"SHA-256 vérifié" if j.get("verified") else "",
                                     total if done else 0,j["id"] if done and not recycled else ""]))
            else:
                self.transfers[url]=dict(id=j["id"],state=state,total=total,speed=j.get("speed",0),
                    received=j.get("bytes",int(total*j.get("percent",0)/100)),expanded=100,unpacked=int(j.get("extraction",0)))
        self.cfg["transfers"]=history
        self.past=dict(history)
        if not self.client.preview:
            for url,item in history:
                j=self.client.agent.jobs.get(item[7])
                if j and j.get("proof") and j["state"]=="done" and not j.get("recycled"):
                    self.past[url]=item[:7]+[str(self.client.agent.folder(j)),j["proof"],j["count"]]

    def jobs(self):
        return self.transfers

    def transfer_action(self,url,kind):
        if url in self.transfers:self.send(action(kind,self.transfers[url]["id"]))

    def destination(self,key):
        if any(j["id"]==key and j["state"]=="done" and not self.is_recycled(j) for j in self.data["jobs"]):
            self.send(action("folder",key))

    def preferences(self):
        if self.settings_page!=0:
            return self.windows_settings()
        body,area=line(False,11,(2,2,10,10))
        self.canvas.addWidget(scroll(body),1)
        area.addWidget(text("Préférences communes",18,INK,True))
        area.addWidget(button(translation72.TITLE,lambda:translation72.Preferences(self),"repos"))
        area.addWidget(button("Diagnostic · Traduction et résumés",lambda:translation72.diagnostic(self),"pulse"))
        area.addWidget(button("Téléchargements et conservation",lambda:self.download_preferences(),"down"))
        prefs=self.data.get("prefs",{})
        for key,label,description in (
            ("zipOnly","Conserver les archives sans extraction","Le fichier est vérifié et conservé. La version installée ne change pas."),
            ("confirmTransfer","Confirmer les téléchargements","Envoyer une confirmation sur les appareils associés."),
            ("notifyFailure","Alerter en cas d’échec","Aucune information personnelle dans la bannière."),
            ("alerts","Alertes de publication","Gérer les notifications de la V7 sur les appareils associés."),
            ("priority","Priorité aux favoris","Traiter leurs alertes en premier. Les réglages de concentration d’iOS restent prioritaires."),
            ("digest","Récapitulatif quotidien","Bilan des publications des dernières 24 heures à "+prefs.get("digestAt","19:00")+" · heure de Paris."),
            ("digestStars","Limiter le bilan aux favoris","Les autres dépôts restent surveillés."),
            ("digestEmpty","Envoyer le bilan même sans nouveauté","Confirmer une journée sans publication."),
            ("quiet","Mode silencieux",f"De {prefs.get('start','22:00')} à {prefs.get('end','07:00')} · heure de Paris."),
            ("sync","Actualisation automatique","Synchroniser à chaque réouverture et lorsque la fenêtre est visible.")):
            if key in ("digestStars","digestEmpty") and not prefs.get("digest"):continue
            card=Card(pad=15)
            w,h=line(True)
            sub,v=line(False,5)
            v.addWidget(text(label,14,INK,True))
            v.addWidget(text(description,12,DIM,wrap=True))
            h.addWidget(sub,1)
            h.addWidget(Switch(bool(prefs.get(key,key in ('confirmTransfer','priority'))),lambda val,k=key:self.send(patch(prefs,k,val)),self.accent))
            card.col.addWidget(w)
            if key=="digest" and prefs.get("digest"):
                def choose_time():
                    value,ok=QInputDialog.getText(self,"Récapitulatif quotidien","Heure de Paris · HH:mm",text=prefs.get("digestAt","19:00"))
                    if ok and re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",value):self.send(patch(prefs,"digestAt",value))
                    elif ok:self.say("Indique une heure valide.","orange")
                card.col.addWidget(button("Choisir l’heure",choose_time,"clock"))
            area.addWidget(card)
        area.addWidget(button("Autres paramètres de Windows",lambda:self.settings(1),"settings"))
        area.addStretch()

    def windows_settings(self):
        body,area=line(False,12,(2,2,10,10))
        self.canvas.addWidget(scroll(body),1)
        area.addWidget(button("Préférences communes",lambda:self.settings(0),"left","quiet"))
        area.addWidget(button("Téléchargements et conservation",lambda:self.download_preferences(),"down"))
        prefs=self.data.get("prefs",{})
        card=Card()
        card.col.addWidget(text("Apparence sur les deux appareils",16,INK,True))
        bar,h=line(True)
        for key,label in (("menthe","Menthe"),("bleu","Bleu"),("lilas","Lilas")):
            h.addWidget(button(label,lambda k=key:self.send(patch(prefs,"color",k)),
                               None,"active" if key==prefs.get("color","menthe") else ""))
        card.col.addWidget(bar)
        area.addWidget(card)
        card=Card()
        card.col.addWidget(text("Mode silencieux · heure de Paris",16,INK,True))
        bar,h=line(True)
        for key,label in (("start","Début"),("end","Fin")):
            def edit(k=key,title=label):
                answer,ok=QInputDialog.getText(self,title,"Heure au format HH:mm",text=prefs.get(k,""))
                if ok:self.send(patch(prefs,k,answer))
            h.addWidget(button(label+" · "+prefs.get(key,"—"),edit,"clock"))
        card.col.addWidget(bar)
        area.addWidget(card)
        card=Card()
        def cleanup_option(label,key,default):
            row,h=line(True)
            h.addWidget(text(label,15,INK,True,wrap=True),1)
            def cleanup(value):
                if self.client.preview:return
                settings=self.client.settings
                previous=settings.get(key)
                settings[key]=value
                try:self.client.remember()
                except (OSError,ValueError):
                    if previous is None:settings.pop(key,None)
                    else:settings[key]=previous
                    toggle.blockSignals(True)
                    toggle.setChecked(settings.get(key,default) is True)
                    toggle.blockSignals(False)
                    self.say("Impossible d’enregistrer le réglage de nettoyage.","red")
                    return
                if hasattr(self.client,"recheck"):self.client.recheck.set()
                if hasattr(self.client,"wake"):self.client.wake.set()
            checked=not self.client.preview and self.client.settings.get(key,default) is True
            toggle=Switch(checked,cleanup,self.accent)
            toggle.setAccessibleName(label)
            toggle.setEnabled(not self.client.preview)
            h.addWidget(toggle)
            card.col.addWidget(row)
        cleanup_option("Autoriser le nettoyage des téléchargements temporaires","cleanup48",True)
        card.col.addWidget(text("Seuls les dossiers temporaires vérifiés peuvent rejoindre la Corbeille. Les fichiers ajoutés ou modifiés, les extensions de navigateur et les dossiers personnalisés restent protégés.",13,DIM,wrap=True))
        card.col.addWidget(button("Conservation des téléchargements",self.retention,"time"))
        area.addWidget(card)
        area.addWidget(button("Sauvegardes de Release Tracker",lambda:self.navigate(6),"box"))
        from controls71 import controls
        controls(self,area)
        area.addWidget(text("Dernière synchronisation · "+timestamp(self.last_sync*1000),13,DIM))
        area.addStretch()

    def transfer_preferences(self,export):
        if self.client.preview:return
        from PySide6.QtWidgets import QFileDialog
        import model65 as model
        try:
            if export:
                path,_=QFileDialog.getSaveFileName(self,"Préférences locales","","JSON (*.json)")
                if path:
                    with windows.Path(path).open("x",encoding="utf-8") as f:json.dump(model.portable(self.cfg),f)
                    self.say("Préférences locales exportées sans identifiants.","green")
            else:
                path,_=QFileDialog.getOpenFileName(self,"Préférences locales","","JSON (*.json)")
                if not path:return
                with windows.Path(path).open("rb") as f:data=json.loads(f.read(4097))
                self.cfg.update(model.validate(data,rt))
                self.save()
                self.say("Préférences locales restaurées. Les réglages communs restent synchronisés.","green")
        except (ValueError,OSError,KeyError,TypeError):
            self.say("Vérifie le format et choisis un fichier de destination inexistant.","red")

    def export_history(self):
        if self.client.preview:return self.say("Historique fictif · export désactivé.")
        from PySide6.QtWidgets import QFileDialog
        if QMessageBox.question(self,"Exporter l’historique","Créer une copie locale protégée par Windows ?")!=QMessageBox.Yes:return
        path,_=QFileDialog.getSaveFileName(self,"Historique privé","","Sauvegarde chiffrée (*.dpapi)")
        if not path:return
        try:
            with windows.Path(path).open("xb") as f:f.write(windows.protect(json.dumps(self.filtered_events).encode()))
            self.say("Historique protégé enregistré.","green")
        except OSError:self.say("Échec de l’export. Choisis un nouveau fichier.","red")
