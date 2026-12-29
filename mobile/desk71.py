"""Adaptateur Qt V7.1. La démonstration reste strictement locale."""
import datetime as dt
import json
import re
import queue
import subprocess
import threading
import time
import uuid
from urllib.request import build_opener, ProxyHandler, Request

import windows
import updater71
import Receiver as rt
from desktop65 import Window, application, scroll, compact, size_text
from art65 import theme, Switch, Card, line, text, badge, button, icon, COLORS, INK, DIM
from PySide6.QtWidgets import QInputDialog, QLineEdit, QMessageBox, QCheckBox
from art65 import choose_item, ComboBox as QComboBox
from PySide6.QtCore import QTimer, Qt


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

    def mod_action(self,op,repo_id="",**params):
        from modservice72 import action
        return action(self,op,repo_id,**params)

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


def presentation(data):
    rows,alerts,read=[],[],set()
    for r in data["repos"]:
        name=r["repo"]
        order=r["releases"]
        selected=next((p for p in order if p["tag"]==r["summary"].get("tag")),next((p for p in order if not p.get("withdrawn")),None))
        meta=dict(unified=r["summary"],source=r,failed=r.get("failed",False),days=r.get("days",{}),local=r.get("local"),downloaded=r.get("downloaded"),
                  checked=(r.get("checked") or data["last"] or 0)//1000)
        if selected:
            p=selected
            meta.update(tag=p["tag"],beta=p.get("beta"),summary=p.get("notes",""),
                url=f"https://github.com/{name}/releases/tag/{p['tag']}",
                published=dt.datetime.fromtimestamp(p["at"]/1000,dt.timezone.utc).isoformat())
            if p.get("file"):
                meta["archives"]=[[f"https://github.com/{name}/releases/download/{p['tag']}/{a['file']}",round(a["size"]*1048576)] for a in p.get("archives") or [p]]
        rows.append([name,r["star"],r["active"],meta])
        for p in order:
            if not r["active"] or p.get("dismissed"):continue
            if p.get("read"):read.add(p["id"])
            title=("Préversion" if p.get("beta") else "Version stable")+" · "+p["tag"]
            body=title+"\n\n"+p.get("notes","")+"\n\n"+f"https://github.com/{name}/releases/tag/{p['tag']}"
            alerts.append((p["id"],p["at"]//1000,title,body))
    return rows,sorted(alerts,key=lambda a:a[1],reverse=True),read


from dashboard71 import Dashboard
from modui72 import Installations
import translation72


class Unified(Dashboard,Window):
    unified=True
    page_titles=Window.page_titles+["Installations"]
    page_icons=Window.page_icons+["folder"]
    page_descriptions=Window.page_descriptions+["Méthodes, fichiers et interventions sur ce PC"]
    page_order=(0,1,2,3,9,4,5,6,7,8)

    def extra_page(self,page):
        if page==9:self.mods.page()

    def fit_page(self):
        super().fit_page()
        if self.page==9:self.mods.fit()
        elif self.page==8 and self.settings_page==2:self.mods.fit_settings()

    def __init__(self,client,stop=None,requests=None):
        self.client=client
        self.mods=Installations(self)
        self.file_preview=client.preview
        self.version=updater71.display_version()
        self.environment="Démo liée" if client.preview else "V"+self.version
        self.details=None
        self.detail_key=None
        self.translation_views={}
        self.translation_limits={}
        self.transfers={}
        self.recycled_ids=set()
        self.data={}
        self.last_sync=0
        self.error=False
        self.busy=False
        super().__init__(rt,stop or threading.Event(),requests or queue.Queue(),None,True)
        self.setWindowTitle(f"Release Tracker   ·   V{self.version} Unified   ·   "+("Aperçu en direct" if client.preview else "Windows"))
        if not client.preview:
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
        if self.translation_views or self.data.get("prefs",{}).get("sync",True) or self.error or getattr(self.client,"pending",None):self.refresh()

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
            except Exception:return None
        self.submit("unified",fetch,self.received)

    def received(self,data):
        self.busy=False
        self.error=data is None
        if data is None:return
        self.last_sync=time.time()
        for update in list(self.translation_views.values()):update(data)
        if self.translation_limits:
            now=time.monotonic()
            self.translation_limits={k:t for k,t in self.translation_limits.items() if t>now}
        if not self.client.preview:
            self.sync_timer.setInterval(3500 if self.detail_key or self.translation_views else 10000 if self.client.idle else 4000)
        recycled={j["id"] for j in data.get("jobs",[]) if self.is_recycled(j)}
        cleanup_changed=self.recycled_ids!=recycled
        if data==self.data and not cleanup_changed:return
        self.recycled_ids=recycled
        old_detail=next((x for x in self.data.get("repos",[]) if x["id"]==self.detail_key),None)
        smart_changed=self.mods.smart()!=self.mods.smart(data)
        self.data=data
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
        self.cfg.update({k:v for k,v in data.get("prefs",{}).items() if k in ("alerts","quiet","keepZip","installAfter","sync")})
        self.cfg["categories"]={r["repo"].lower():r["category"] for r in data["repos"] if r.get("category")}
        for r in data["repos"]:self.cfg.setdefault("aliases",{}).setdefault(r["repo"].lower(),r["name"])
        if self.detail_key and self.details and self.details.isVisible():
            updated=next((row for row in self.rows if row[3]["source"]["id"]==self.detail_key),None)
            if updated and (updated[3]["source"]!=old_detail or cleanup_changed or smart_changed) and application().activeModalWidget()==self.details:
                self.details.accept()
                self.detail(updated)
        if self.page in (1,2):self.draw_table()
        elif self.page==9:
            self.mods.redraw()
            self.mods.reload()
        elif self.page==8 and self.settings_page==2 and smart_changed:self.mods.render_settings()
        elif self.page!=8 or self.settings_page==0:self.navigate(self.page)
        self.update_status()

    def update_status(self):
        super().update_status()
        state="Conflit à résoudre" if getattr(self.client,"conflict",None) else "Hors ligne" if self.error else "Synchronisation" if self.busy else "Connecté" if self.last_sync else "En attente"
        for label,value in zip(self.connections,[state,"Connecté" if self.data.get("pc") else "Déconnecté"]):
            label.setText(value)
        if self.page==0:
            s=max(0,int((self.data.get("next") or 0)/1000-time.time()))
            self.clock.setText(f"{s//60} min {s%60:02d} s" if self.data else "—")
            n=self.data.get("counts",{})
            self.transfer_count.setText(str(n.get("active","—")))
            if self.error:self.clock.setText("Hors ligne")
            self.scan.setText(f"{n.get('installed',0)} installées   ·   {n.get('pending',0)} en attente\n"+
                (state if self.error or not self.last_sync else self.data.get("monitor") or "Synchronisé à "+time.strftime("%H:%M:%S",time.localtime(self.last_sync))))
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
        def send_batch():
            if hasattr(self.client,"batch") and all(c["kind"]=="change" for c in changes):
                try:self.client.batch(changes)
                except OSError:
                    if not self.client.pending:raise
                    return False
            else:
                for params in changes:self.client.change(**params)
        def done(_):
            if _ is False:
                self.error=True
                return self.say("Modifications enregistrées sur ce PC. Reprise à la reconnexion.")
            self.say("Conflit · clique sur Synchroniser" if getattr(self.client,"conflict",None) else "Modification synchronisée")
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
        if ok and url.strip():self.send(action("add","",url.strip()))

    def mark_all(self):
        self.send(action("readAll"))

    def download_options(self,row):
        return row[3].get("archives",[]) if row[2] and not row[3].get("failed") else []

    def eligible(self,p,again=False):
        if not p.get("file") or p.get("withdrawn"):return []
        if any(r.get("repoType")=="watch" and any(v["id"]==p["id"] for v in r["releases"])
               for r in self.data.get("repos",[])):return []
        result=[]
        for a in p.get("archives") or [p]:
            if any(c["kind"]=="download" and c["target"]==p["id"] and c.get("file",p["file"])==a["file"]
                   for c in self.data.get("commands",[])):continue
            existing=self.job(p,a["file"])
            if (not existing and not again) or (again and existing and existing["state"]=="done"):
                result.append(a)
        return result

    def request_files(self,p,again=False,queue=None):
        choices=self.eligible(p,again)
        if not choices:return self.say("Aucun fichier disponible pour cette action.")
        asset=None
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

    def job(self,p,file=None):
        retired=None
        for j in self.data.get("jobs",[]):
            if j["release"]!=p["id"] or j["state"]=="cancelled":continue
            if file is not None and (j.get("file") or p["file"])!=file:continue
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
        r=row[3]["source"]
        box,v=self.dialog("Personnaliser ce dépôt")
        alias=QLineEdit(self.alias(row[0]))
        category=QLineEdit(r.get("category") or "")
        for title,field,limit in (("Nom local sur le PC",alias,48),("Catégorie commune",category,40)):
            field.setMaxLength(limit)
            v.addWidget(text(title,13,DIM))
            v.addWidget(field)
        v.addWidget(button("Enregistrer",box.accept,"check","main"))
        if box.exec():
            self.cfg.setdefault("aliases",{})[row[0].lower()]=alias.text().strip()
            self.save()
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
                    self.client.authorize(r["repo"])
                    box.accept()
            v.addWidget(button("Autoriser ce dépôt sur le PC",allow,"shield"))
        from inspect_ui71 import evidence_bar
        v.addWidget(text(r["summary"]["status"]+"   ·   "+r["summary"].get("installation",""),14,self.accent,True))
        self.mods.type_field(r,v)
        if r.get("verifiedAt"):
            proof=("Fichiers identifiés • "+r["verifiedTag"]) if r.get("verifiedTag") else "Contrôle sans preuve"
            v.addWidget(text(proof+"   ·   "+timestamp(r["verifiedAt"]),12,DIM))
        stamp={"extraction":"Dernière extraction","relay":"Confirmation du transfert"}.get(r.get("dateSource"),"Dernier téléchargement")
        for title,val in (("Installée",r.get("local")),("Téléchargée",r.get("downloaded")),
                          ("Dernière stable",r["summary"].get("stable")),("Dernière préversion",r["summary"].get("beta")),
                          (stamp,timestamp(r.get("downloadedAt")))):
            w,h=line(True)
            h.addWidget(text(title,13,DIM),1)
            label=text(val or "—",14,INK,True,elide=True)
            label.setAlignment(Qt.AlignRight|Qt.AlignVCenter)
            h.addWidget(label,2)
            v.addWidget(w)
        def set_value(field,value):
            box.accept()
            self.send(patch(r,field,value))
        def installed():
            choices=[p["tag"] for p in r["releases"]]+[""]
            if r.get("local") and r["local"] not in choices:choices.insert(0,r["local"])
            value,ok=choose_item(box,"Version installée","Sélectionne ou saisis la version. Vide pour effacer.",choices,
                                         choices.index(r["local"]) if r.get("local") else 0,True)
            if ok:set_value("local",value.strip() or None)
        def category():
            value,ok=QInputDialog.getText(box,"Catégorie","Catégorie commune",text=r.get("category",""))
            if ok:set_value("category",value.strip())
        self.mods.detail_section(r,v)
        evidence_bar(self,box,v,row,installed,lambda:set_value("local",r["downloaded"]))
        bar,h=line(True)
        h.addWidget(button("Modifier la version",installed,"repos"))
        h.addWidget(button("Catégorie",category,"box"))
        h.addWidget(button("Ignorer les préversions" if r.get("followBeta") else "Suivre les préversions",
                           lambda:set_value("followBeta",not r.get("followBeta")),"update"))
        v.addWidget(bar)
        v.addWidget(button(translation72.TITLE,lambda:translation72.Preferences(self,r),"repos"))
        policy=r.get("install72") or {}
        if not (self.mods.smart() or r.get("browserExtension72") or r.get("repoType") in ("watch","extension")
                or r.get("installState") or policy.get("method") or policy.get("autoInstall")):
            select=QComboBox()
            select.addItems(["Réglage global","Oui","Non"])
            select.setCurrentIndex([None,True,False].index(r.get("installAfter")))
            select.activated.connect(lambda i:set_value("installAfter",[None,True,False][i]))
            bar,h=line(True)
            h.addWidget(text("Marquer comme installée après extraction"),1);h.addWidget(select)
            v.addWidget(bar)
        mode=QComboBox()
        mode.addItems(["Réglage global","Archive seule","Extraire"])
        mode.setCurrentIndex([None,True,False].index(r.get("zipOnly")))
        mode.activated.connect(lambda i:set_value("zipOnly",[None,True,False][i]))
        bar,h=line(True)
        h.addWidget(text("Après le téléchargement"),1);h.addWidget(mode)
        v.addWidget(bar)
        body,items=line(False,10,(2,2,12,2))
        area=scroll(body)
        area.setMinimumHeight(max(142,min(245,self.screen().availableGeometry().height()-558)))
        v.addWidget(area)
        for p in r["releases"]:
            card=Card(pad=13)
            bar,h=line(True)
            h.addWidget(text(p["tag"],15,INK,True,elide=True),1)
            for label,flag in (("Vérifiée" if r.get("verifiedTag")==p["tag"] else "Déclarée",r.get("local")==p["tag"]),("Téléchargée",r.get("downloaded")==p["tag"]),
                    ("Dernière stable",r["summary"].get("stable")==p["tag"]),("Préversion",p.get("beta"))):
                if flag:h.addWidget(badge(label,self.accent))
            card.col.addWidget(bar)
            bar,h=line(True)
            if p.get("file"):card.col.addWidget(self.file_info(p))
            job=self.job(p)
            if self.eligible(p):
                h.addWidget(button("Télécharger",lambda p=p:self.request_files(p),"down","main"))
            if job and job["state"]=="done":
                if self.is_recycled(job):
                    h.addWidget(badge("Dossier mis à la Corbeille",DIM))
                    if self.eligible(p,True):h.addWidget(button("Télécharger à nouveau",lambda p=p:self.again(p),"down"))
                else:
                    h.addWidget(button("Dossier",lambda j=job:self.destination(j["id"]),"folder"))
                    h.addWidget(button("",lambda p=p:self.again(p),"down"))
                    h.itemAt(h.count()-1).widget().setToolTip("Télécharger à nouveau")
            elif job and job["state"]=="error":
                h.addWidget(button("Réessayer",lambda j=job:self.send(action("retry",j["id"])),"update","main"))
            if h.count()>1 or self.screen().availableGeometry().width()<700:
                h.addStretch()
                card.col.addWidget(bar)
                bar,h=line(True)
            h.addWidget(button("Marquer comme installée",lambda p=p:set_value("local",p["tag"]),"check"))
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
        self.tree.horizontalHeaderItem(2).setText("Sur le PC")
        from operations72 import TYPES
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
        self.search.parentWidget().layout().addWidget(selector)
        if self.page==1:
            from inspect_ui71 import review_all
            self.search.parentWidget().layout().addWidget(self.toolbar_button(690,"Installations",lambda:review_all(self),"folder"))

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

    def map_jobs(self):
        publications={p["id"]:(r,p) for r in self.data["repos"] for p in r["releases"]}
        names={"queued":"En attente","running":"En cours","paused":"En pause","checking":"Vérification",
               "extracting":"Extraction en cours","cancelled":"Annulé","error":"Échec","done":"Extraction terminée"}
        self.transfers={}
        history=[]
        for j in sorted(self.data["jobs"],key=lambda x:x["at"]):
            if j["release"] not in publications:continue
            r,p=publications[j["release"]]
            url=f"https://github.com/{r['repo']}/releases/download/{p['tag']}/{j.get('file') or p.get('file') or 'archive.zip'}"
            total=j.get("total") or round(p.get("size",0)*1048576)
            state=names[j["state"]]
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

    def associate_copy(self,name,directory,version):
        super().associate_copy(name,directory,version)
        r=next((r for r in self.data["repos"] if r["repo"].lower()==name.lower()),None)
        if r and version not in ("","Inconnue","Non détectée"):
            self.send(patch(r,"local",version))

    def folder(self,row,installation):
        if not installation:
            from inspect_ui71 import downloads
            return downloads(self,row)
        from inspect_ui71 import associate
        associate(self,row)

    def destination(self,key):
        if not self.client.preview and (str(key) in self.cfg.get("backups",{}).values()
                or any(str(key)==record[3] for record in self.cfg.get("snapshots",[]))
                or str(key) in self.cfg.get("installations",{}).values()):
            folder=windows.archive.safe_path(windows.Path(key))
            if folder.is_dir():windows.os.startfile(str(folder))
            return
        if any(j["id"]==key and j["state"]=="done" and not self.is_recycled(j) for j in self.data["jobs"]):
            self.send(action("folder",key))

    def preferences(self):
        if self.settings_page==2:return self.mods.settings()
        if self.settings_page!=0:
            return self.windows_settings()
        body,area=line(False,11,(2,2,10,10))
        self.canvas.addWidget(scroll(body),1)
        area.addWidget(text("Préférences communes",18,INK,True))
        area.addWidget(button(translation72.TITLE,lambda:translation72.Preferences(self),"repos"))
        area.addWidget(button("Diagnostic · Traduction et résumés",lambda:translation72.diagnostic(self),"pulse"))
        area.addWidget(button("Gestion des installations",lambda:self.settings(2),"folder"))
        prefs=self.data.get("prefs",{})
        for key,label,description in (
            ("zipOnly","Conserver les archives sans extraction","Vérifier et conserver l’archive sans l’extraire ni déclarer une installation."),
            ("installAfter","Marquer comme installée après extraction","Désactivé par défaut. Ne lance aucun fichier et ne déplace rien dans les jeux."),
            ("keepZip","Conserver l’archive après extraction","Les archives en échec sont toujours conservées."),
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
            if key=="installAfter" and self.mods.smart():continue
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
                    elif ok:self.say("Indique une heure valide.")
                card.col.addWidget(button("Choisir l’heure",choose_time,"clock"))
            area.addWidget(card)
        area.addWidget(button("Autres paramètres de Windows",lambda:self.settings(1),"settings"))
        area.addStretch()

    def windows_settings(self):
        body,area=line(False,12,(2,2,10,10))
        self.canvas.addWidget(scroll(body),1)
        area.addWidget(button("Préférences communes",lambda:self.settings(0),"left","quiet"))
        area.addWidget(button("Gestion des installations",lambda:self.settings(2),"folder"))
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
        row,h=line(True)
        label="Nettoyer les sources temporaires vérifiées"
        h.addWidget(text(label,15,INK,True,wrap=True),1)
        def cleanup(value):
            if self.client.preview:return
            settings=self.client.settings
            previous=settings.get("cleanup48")
            settings["cleanup48"]=value
            try:self.client.remember()
            except (OSError,ValueError):
                if previous is None:settings.pop("cleanup48",None)
                else:settings["cleanup48"]=previous
                toggle.blockSignals(True)
                toggle.setChecked(settings.get("cleanup48",True))
                toggle.blockSignals(False)
                self.say("Impossible d’enregistrer le réglage de nettoyage.")
        toggle=Switch(True if self.client.preview else self.client.settings.get("cleanup48",True),cleanup,self.accent)
        toggle.setAccessibleName(label)
        toggle.setEnabled(not self.client.preview)
        h.addWidget(toggle)
        card.col.addWidget(row)
        card.col.addWidget(text("Les sources intactes ayant servi à installer un mod vérifié peuvent rejoindre la Corbeille selon le délai choisi. Les dossiers permanents restent protégés.",13,DIM,wrap=True))
        card.col.addWidget(button("Conservation des téléchargements",self.mods.retention,"time"))
        area.addWidget(card)
        card=Card()
        card.col.addWidget(text("Données de Windows",16,INK,True))
        card.col.addWidget(text("Les chemins et les identifiants restent sur ce PC.",13,DIM))
        bar,h=line(True)
        for val,label in ((True,"Exporter les préférences"),(False,"Importer les préférences")):
            b=button(label,lambda v=val:self.transfer_preferences(v),"repos")
            b.setEnabled(not self.client.preview)
            h.addWidget(b)
        card.col.addWidget(bar)
        area.addWidget(card)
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
                    self.say("Préférences locales exportées sans identifiants.")
            else:
                path,_=QFileDialog.getOpenFileName(self,"Préférences locales","","JSON (*.json)")
                if not path:return
                with windows.Path(path).open("rb") as f:data=json.loads(f.read(4097))
                self.cfg.update(model.validate(data,rt))
                self.save()
                self.say("Préférences locales restaurées. Les réglages communs restent synchronisés.")
        except (ValueError,OSError,KeyError,TypeError):
            self.say("Vérifie le format et choisis un fichier de destination inexistant.")

    def export_history(self):
        if self.client.preview:return self.say("Historique fictif · export désactivé.")
        from PySide6.QtWidgets import QFileDialog
        if QMessageBox.question(self,"Exporter l’historique","Créer une copie locale protégée par Windows ?")!=QMessageBox.Yes:return
        path,_=QFileDialog.getSaveFileName(self,"Historique privé","","Sauvegarde chiffrée (*.dpapi)")
        if not path:return
        try:
            with windows.Path(path).open("xb") as f:f.write(windows.protect(json.dumps(self.filtered_events).encode()))
            self.say("Historique protégé enregistré.")
        except OSError:self.say("Échec de l’export. Choisis un nouveau fichier.")
