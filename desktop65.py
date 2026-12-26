"""Client Qt chargé à la demande. Les travailleurs ne touchent jamais aux widgets."""
import datetime as dt
import hashlib
import json
import os
import queue
import re
import sys
import threading
import time
from pathlib import Path
from urllib.parse import unquote
from concurrent.futures import ThreadPoolExecutor
from PySide6.QtCore import (Qt, QTimer, QSize, QByteArray, QEasingCurve, QPropertyAnimation,
                            QLocale, QLibraryInfo, QTranslator, QSettings, QStandardPaths)
from PySide6.QtGui import (QColor, QPixmap, QIcon, QKeySequence, QShortcut, QTextDocument,
                           QImageReader, QCursor)
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QLabel,QHBoxLayout,QVBoxLayout,
    QGridLayout,QScrollArea,QLineEdit,QPlainTextEdit,QComboBox,QSpinBox,QDoubleSpinBox,QDialog,
    QFileDialog,QMessageBox,QTableWidget,QTableWidgetItem,QHeaderView,QAbstractItemView,
    QMenu,QProgressBar,QTextBrowser,QTabWidget,QCheckBox,QGraphicsOpacityEffect,QInputDialog,
    QButtonGroup,QSizePolicy,QColorDialog,QSplitter)
import model65 as model
from art65 import (Card,Switch,Trend,button,badge,text,glyph,line,icon,theme,COLORS,INK,DIM,CARD,BG)

PAGES=["Vue d’ensemble","Mes dépôts","Mises à jour","Téléchargements","Notifications",
       "Historique","Sauvegardes","Statistiques","Paramètres"]
NAV=["home","repos","update","down","bell","time","box","stats","settings"]
GROUPS=["Général","Apparence","Notifications","Téléchargements","GitHub","ntfy",
        "Sauvegardes","Sécurité","Diagnostic","À propos"]
DESCRIPTIONS=["Suivi des publications et activité récente","Organise tes sources et leur suivi",
              "Versions locales comparées aux publications disponibles","Transferts, file d’attente et archives vérifiées",
              "Alertes et commandes reçues","Chronologie des événements enregistrés","Copies locales et restaurations",
              "Activité mesurée sur les dépôts suivis","Préférences de Release Tracker"]


def application():
    app=QApplication.instance()
    if not app:
        QLocale.setDefault(QLocale("fr_FR"))
        app=QApplication([sys.argv[0]])
        app.setQuitOnLastWindowClosed(False)
        app.setWindowIcon(icon("logo"))
        app.translator=QTranslator(app)
        if app.translator.load("qtbase_fr",QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
            app.installTranslator(app.translator)
    return app


def combo(items,value,fn=None):
    w=QComboBox()
    w.addItems(items)
    w.setCurrentText(str(value))
    if fn:w.currentTextChanged.connect(fn)
    return w


def compact(s,n=40):
    return s[:n-1]+"…" if len(s)>n else s


def size_text(n):
    if n is None:return "—"
    return f"{n/1048576:.1f} Mo" if n>=1048576 else f"{n/1024:.1f} Ko"


def table(headers):
    t=QTableWidget(0,len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(54)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionMode(QAbstractItemView.ExtendedSelection)
    t.setShowGrid(False)
    t.horizontalHeader().setDefaultAlignment(Qt.AlignLeft|Qt.AlignVCenter)
    t.horizontalHeader().setMinimumSectionSize(38)
    t.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
    t.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    return t


def fill(t,r,values):
    t.insertRow(r)
    for i,value in enumerate(values):
        item=QTableWidgetItem(str(value))
        item.setToolTip(str(value))
        t.setItem(r,i,item)


def scroll(body):
    area=QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(body)
    return area


def panel_header(card,title,fn=None):
    bar,h=line(True)
    h.addWidget(text(title,16,INK,True))
    h.addStretch()
    if fn:h.addWidget(button("Voir tout",fn,"right","quiet"))
    card.col.addWidget(bar)
    return h


class SecureNotes(QTextBrowser):
    def loadResource(self,*args):
        return QByteArray()


class Window(QMainWindow):
    def __init__(self,rt,stop,requests,topic,isolated=False):
        super().__init__()
        self.rt,self.stop,self.requests,self.topic=rt,stop,requests,topic
        self.demo=topic is None
        self.isolated=isolated
        self.cfg={} if self.demo else rt.preferences
        self.options=None
        if self.demo and not isolated:
            self.options=QSettings(str(Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)).parent/
                                       "ReleaseTrackerPreview"/"window.ini"),QSettings.IniFormat)
            for key in ("accent","collapsed","geometry"):
                value=self.options.value(key)
                if value:self.cfg[key]=value
        if self.demo:self.stamp,self.rows,self.alerts,self.past=model.fake(rt)
        else:self.stamp,self.rows,self.alerts,self.past=0,[],list(reversed(rt.history())),rt.completed
        self.accent=self.cfg.get("accent",COLORS["green"])
        if not re.fullmatch("#[0-9a-fA-F]{6}",self.accent):self.accent=COLORS["green"]
        self.tasks=ThreadPoolExecutor(4,thread_name_prefix="rt")
        self.results=queue.Queue()
        self.pending=set()
        self.edits=set()
        self.pictures={}
        self.loaded={}
        self.sim={}
        self.read=set(self.cfg.get("read",[]))
        self.period=7
        self.mode="Tous"
        self.category="Toutes les catégories"
        self.query=""
        self.order=(1,False)
        self.page=-1
        self.settings_page=0
        self.transfer_tab=0
        self.history_search=""
        self.check_message=""
        self.refresh_at=self.rapid_until=0
        self.changed=False
        self.expanded=self.cfg.get("collapsed") not in (True,"true","1")
        self.setWindowTitle("Release Tracker   ·   6.5"+("   ·   Aperçu hors ligne" if self.demo else ""))
        self.setWindowIcon(icon("logo"))
        QApplication.instance().setStyleSheet(theme(self.accent))
        screen=self.screen().availableGeometry()
        self.setMinimumSize(min(890,screen.width()),min(590,screen.height()-35))
        self.resize(min(1350,screen.width()-48),min(874,screen.height()-72))
        if self.cfg.get("geometry"):
            self.restoreGeometry(QByteArray.fromHex(str(self.cfg["geometry"]).encode()))
        if sys.platform=="win32":
            import ctypes as c
            c.windll.dwmapi.DwmSetWindowAttribute(c.c_void_p(int(self.winId())),20,c.byref(c.c_int(1)),4)
        host,self.base=line(True,0)
        self.setCentralWidget(host)
        self.main,self.body=line(False,18,(26,23,26,18))
        self.base.addWidget(self.main,1)
        self.sidebar=None
        self.build_side()
        self.toast=text("",12,self.accent,True)
        self.toast.setWordWrap(True)
        self.toast.hide()
        self.body.addWidget(self.toast)
        self.toast_timer=QTimer(self)
        self.toast_timer.setSingleShot(True)
        self.toast_timer.timeout.connect(self.toast.hide)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(250)
        QShortcut(QKeySequence("Ctrl+F"),self,activated=self.find)
        QShortcut(QKeySequence("F5"),self,activated=self.refresh)
        self.navigate(0)
        self.tick()

    def find(self):
        self.navigate(1)
        self.search.setFocus()
        self.search.selectAll()

    def say(self,value):
        self.toast.setText(value)
        self.toast.show()
        self.toast_timer.start(6500)

    def save(self):
        self.cfg["geometry"]=bytes(self.saveGeometry().toHex()).decode()
        self.cfg["collapsed"]="1" if not self.expanded else "0"
        if self.options:
            for field in ("geometry","accent","collapsed"):
                self.options.setValue(field,self.cfg.get(field,""))
            self.options.sync()
        if not self.demo:self.rt.save_desktop_settings()

    def closeEvent(self,event):
        self.save()
        self.hide()
        event.ignore()

    def changeEvent(self,event):
        super().changeEvent(event)
        if self.isMinimized() and self.cfg.get("minimize",True):QTimer.singleShot(0,self.hide)

    def reveal(self):
        if self.isMinimized():self.showNormal()
        else:self.show()
        self.raise_()
        self.activateWindow()
        if sys.platform=="win32":
            import ctypes as c
            c.windll.user32.SetForegroundWindow(c.c_void_p(int(self.winId())))

    def shutdown(self):
        self.timer.stop()
        self.save()
        self.tasks.shutdown(wait=False,cancel_futures=True)
        self.hide()

    def submit(self,key,work,done,quiet=False):
        if key in self.pending:
            if not quiet:self.say("Opération déjà en cours.")
            return
        self.pending.add(key)
        def run():
            try:self.results.put((key,done,work(),None))
            except Exception as exc:
                code=getattr(exc,"code",None)
                if hasattr(exc,"close"):exc.close()
                error={403:"Accès refusé ou limite GitHub atteinte.",429:"Trop de requêtes. Réessaie plus tard.",
                       404:"Ressource indisponible.",401:"Connexion refusée. Vérifie le jeton."}.get(code,
                       "Opération impossible. Vérifie la connexion et les données.")
                self.results.put((key,None,None,"" if quiet else error))
        self.tasks.submit(run)

    def tick(self):
        if self.stop.is_set():
            self.shutdown()
            QApplication.quit()
            return
        while not self.requests.empty():
            page=self.requests.get()
            self.reveal()
            if page!=0:self.navigate({1:1,2:3,3:5,4:8,5:1,6:8}.get(page,0))
            if page==5:self.add()
            if page==6:self.settings(4)
        while not self.results.empty():
            key,done,payload,error=self.results.get_nowait()
            self.pending.discard(key)
            if error is not None:
                if key=="check":self.check_message="Demande non confirmée"
                if error:self.say(error)
            else:done(payload)
        if not self.isVisible():return
        now=time.monotonic()
        if not self.demo and now>=self.refresh_at and not self.pending.intersection({"sync","edit"}):
            self.refresh()
        self.update_status()
        if self.page==3:self.draw_jobs()

    def refresh(self):
        if self.demo:
            self.say("Aperçu hors ligne • Données fictives")
            return
        if "edit" in self.pending:return
        self.refresh_at=time.monotonic()+(15 if time.monotonic()<self.rapid_until else 180)
        def load():
            stamp,rows,edits=self.rt.dashboard_data(self.topic)
            return stamp,model.local_info(self.rt,rows),edits,list(reversed(self.rt.history()))
        def done(result):
            old=(self.rows,self.alerts,self.edits)
            self.stamp,self.rows,self.edits,self.alerts=result
            if (self.rows,self.alerts,self.edits)!=old:
                if self.page in (1,2):self.draw_table()
                elif self.page in (0,4,5,6,7):self.navigate(self.page)
            self.update_status()
        self.submit("sync",load,done)

    def check_now(self):
        if self.demo:
            self.check_message="Demande simulée"
            self.say("Simulation locale • Aucun contrôle envoyé à GitHub")
            QTimer.singleShot(850,lambda:setattr(self,"check_message","Contrôle simulé en cours"))
            QTimer.singleShot(2200,self.demo_success)
            return
        def done(message):
            self.check_message=self.rt.check_state
            self.say(message)
            self.rapid_until=time.monotonic()+120
            self.refresh_at=time.monotonic()+12
        self.check_message="Envoi…"
        self.submit("check",self.rt.sync_now,done)

    def demo_success(self):
        self.stamp=int(time.time())
        self.check_message="Contrôle simulé réussi"
        for r in self.rows:
            if r[2] and not r[3].get("failed"):r[3]["checked"]=self.stamp
        if self.page in (1,2):self.draw_table()

    def toggle_side(self):
        self.expanded=not self.expanded
        self.build_side()
        self.update_status()
        self.save()

    def build_side(self):
        if self.sidebar:
            self.base.removeWidget(self.sidebar)
            self.sidebar.deleteLater()
        wide=self.expanded
        side,col=line(False,5,(13,21,13,16))
        self.sidebar=side
        side.setObjectName("sidebar")
        side.setFixedWidth(219 if wide else 73)
        self.base.insertWidget(0,side)
        brand,h=line(True,8,(3,0,0,0))
        h.addWidget(glyph("logo",size=36))
        if wide:h.addWidget(text("Release Tracker",17,INK,True))
        col.addWidget(brand)
        col.addSpacing(15)
        self.nav=[]
        for i,title in enumerate(PAGES):
            if i in (0,4,8) and wide:
                if i:col.addSpacing(9)
                bar,b=line(True)
                b.addWidget(text(("  ESPACE DE TRAVAIL" if i==0 else "  ACTIVITÉ" if i==4 else "  SYSTÈME"),10,"#8290a4",True))
                if i==0:
                    b.addStretch()
                    b.addWidget(button("",self.toggle_side,"menu","quiet",DIM))
                col.addWidget(bar)
            if not wide and not i:col.addWidget(button("",self.toggle_side,"menu","quiet"))
            b=button("  "+title if wide else "",lambda n=i:self.navigate(n),NAV[i],"nav",DIM)
            if not wide:b.setFixedWidth(45)
            b.setIconSize(QSize(19,19))
            b.setToolTip(title)
            col.addWidget(b)
            self.nav.append(b)
        col.addStretch()
        self.connections=[]
        if wide:
            for key in ("GitHub","ntfy"):
                bar,h=line(True,6,(9,3,7,3))
                h.addWidget(text(key,12,DIM))
                h.addStretch()
                state=text("",12,self.accent,True)
                h.addWidget(state)
                self.connections.append(state)
                col.addWidget(bar)
            col.addSpacing(8)
        f,h=line(True,3)
        if wide:
            h.addWidget(text("  v6.5   •   "+("Aperçu" if self.demo else "En arrière-plan"),12,DIM))
            h.addStretch()
        quit_button=button("",self.stop.set,"power","quiet",DIM)
        quit_button.setToolTip("Quitter Release Tracker")
        f.setAccessibleName("Quitter")
        h.addWidget(quit_button)
        col.addWidget(f)
        self.nav_key=None

    def updates(self):
        return [r for r in self.rows if model.identified(self.rt,r)]

    def update_status(self):
        unread=sum(r[0] not in self.read for r in self.alerts)
        updates=len(self.updates())
        state=(self.page,unread,updates,self.expanded)
        if state!=self.nav_key:
            self.nav_key=state
            for i,b in enumerate(self.nav):
                on=i==self.page
                count={2:updates,4:unread}.get(i,0)
                b.setObjectName("navOn" if on else "nav")
                b.setText(("  "+PAGES[i]+(f"    {count}" if count else "")) if self.expanded else "")
                b.setToolTip(PAGES[i]+(f" · {count}" if count else ""))
                b.setIcon(icon(NAV[i],self.accent if on else DIM))
                b.style().unpolish(b)
                b.style().polish(b)
        for label,value in zip(self.connections,[
            {True:"Connecté",False:"Indisponible",None:"En attente"}[self.rt.github_ok],
            "En écoute" if self.rt.online.is_set() else "Reconnexion"]):
            label.setText("Simulation" if self.demo else value)
        if self.page==0:
            self.transfer_count.setText(str(len(self.jobs())))
            stamp=self.stamp if self.demo else self.rt.last_success or max((r[3].get("checked",0) for r in self.rows if r[2]),default=0)
            self.clock.setText(self.rt.clock_text(stamp,time.time()).removeprefix("Dans "))
            self.last.setText("Dernier succès   "+self.rt.date_text(stamp,"%d/%m à %H:%M"))
            self.scan.setText(self.check_message if self.demo else self.rt.check_state)

    def navigate(self,page):
        previous=self.page
        self.page=page
        if previous!=-1:
            self.body.removeWidget(self.holder)
            self.holder.hide()
            self.holder.deleteLater()
        self.holder,self.canvas=line(False,18)
        self.body.insertWidget(0,self.holder,1)
        title,h=line(True)
        info,v=line(False,4)
        v.addWidget(text(PAGES[page],25,INK,True))
        v.addWidget(text(DESCRIPTIONS[page],13,DIM))
        h.addWidget(info,1)
        if self.demo:h.addWidget(badge("Aperçu hors ligne",COLORS["blue"]))
        if page in (0,1,2):
            h.addWidget(button("Ajouter",self.add,"plus"))
            h.addWidget(button("Vérifier maintenant",self.check_now,"update","main"))
        elif page in (4,5):h.addWidget(button("Tout marquer comme lu",self.mark_all,"check"))
        self.canvas.addWidget(title)
        builders=(self.overview,self.repositories,self.repositories,self.downloads,
                  self.timeline,self.timeline,self.backups,self.stats,self.preferences)
        builders[page]()
        self.update_status()
        if previous!=page and previous>=0 and self.isVisible():
            effect=QGraphicsOpacityEffect(self.holder)
            self.holder.setGraphicsEffect(effect)
            anim=QPropertyAnimation(effect,b"opacity",self.holder)
            anim.setDuration(145)
            anim.setStartValue(.64)
            anim.setEndValue(1.)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            widget=self.holder
            anim.finished.connect(lambda:widget.setGraphicsEffect(None))
            anim.start()
            self.anim=anim

    def go_filtered(self,mode):
        self.mode,self.category,self.query=mode,"Toutes les catégories",""
        self.navigate(1)

    def avatar(self,name,size=34):
        label=QLabel()
        label.setFixedSize(size,size)
        label.setAlignment(Qt.AlignCenter)
        label.setTextFormat(Qt.PlainText)
        owner=name.split("/")[0].lower()
        def paint():
            if owner in self.pictures:
                label.setPixmap(self.pictures[owner].scaled(size,size,Qt.KeepAspectRatio,Qt.SmoothTransformation))
            else:
                value=name.split("/")[-1]
                color=list(COLORS.values())[sum(map(ord,value))%5]
                label.setText(value[:2].upper())
                label.setStyleSheet(f"font-size:12px;font-weight:650;background:#22{color[1:]};color:{color};border-radius:10px")
        paint()
        label.setProperty("owner",owner)
        if not self.demo and owner not in self.pictures and name.count("/")==1:
            def loaded(data):
                pix=QPixmap()
                if not pix.loadFromData(data):return
                self.pictures[owner]=pix
                for item in self.findChildren(QLabel):
                    if item.property("owner")==owner:
                        item.setStyleSheet("")
                        item.setPixmap(pix.scaled(item.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))
            self.submit("avatar"+owner,lambda:model.avatar(self.rt,name),loaded,True)
        return label

    def alias(self,name):
        return self.cfg.get("aliases",{}).get(name.lower()) or name.split("/")[-1]

    def metrics(self,layout):
        rows=[r for r in self.rows if r[2]]
        values=[
            ("Dépôts suivis",len(rows),"repos","green",lambda:self.go_filtered("Suivis")),
            ("Favoris",sum(r[1] for r in rows),"star","orange",lambda:self.go_filtered("Favoris")),
            ("Mises à jour",len(self.updates()),"update","purple",lambda:self.navigate(2)),
            ("Transferts",len(self.jobs()),"down","blue",lambda:self.navigate(3)),
            ("Alertes · 24 h",sum(0<=time.time()-a[1]<=86400 for a in self.alerts),"bell","green",lambda:self.navigate(4)),
            ("Inaccessibles",sum(bool(r[3].get("failed")) for r in rows),"alert","red",lambda:self.go_filtered("En erreur"))]
        self.grid=QGridLayout()
        self.grid.setSpacing(12)
        self.cards=[]
        for i,(label,n,key,color,fn) in enumerate(values):
            card=Card(fn,14,7)
            bar,h=line(True,3)
            number=text(n if self.stamp or i in (3,4) else "—",25,INK,True)
            h.addWidget(number,1)
            if i==3:self.transfer_count=number
            symbol=glyph(key,COLORS[color],20)
            h.addWidget(symbol)
            card.col.addWidget(bar)
            card.col.addWidget(text(label,12,DIM))
            self.cards.append(card)
        self.reflow()
        layout.addLayout(self.grid)

    def reflow(self):
        columns=6 if self.width()-self.sidebar.width()>935 else 3
        for i,card in enumerate(self.cards):
            self.grid.addWidget(card,i//columns,i%columns)
        for i in range(6):self.grid.setColumnStretch(i,int(i<columns))

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if getattr(self,"page",-1)==0 and hasattr(self,"cards"):self.reflow()
        if getattr(self,"page",-1) in (1,2) and hasattr(self,"tree"):self.table_size()

    def table_size(self):
        area=self.width()-self.sidebar.width()-52
        self.tree.setColumnHidden(5,area<865)
        self.tree.setColumnHidden(4,area<760)
        self.tree.setColumnWidth(6,158 if area<865 else 181)

    def trend(self):
        card=Card()
        header=panel_header(card,"Publications détectées")
        for period in (7,30):
            header.addWidget(button(str(period)+" j",lambda n=period:self.set_period(n),None,
                                    "active" if self.period==period else "quiet"))
        data=model.series(self.rows,self.period)
        card.col.addWidget(Trend(data,self.accent),1)
        caption="UTC   ·   "+("Période partielle, jours inconnus omis" if any(v is None for d,v in data)
                                 else f"{sum(v for d,v in data)} publications sur {self.period} jours")
        card.col.addWidget(text(caption,11,DIM))
        return card

    def set_period(self,n):
        self.period=n
        self.navigate(self.page)

    def overview(self):
        body,v=line(False,16,(2,2,9,10))
        self.canvas.addWidget(scroll(body),1)
        self.metrics(v)
        center,h=line(True,15)
        h.addWidget(self.trend(),2)
        card=Card(lambda:self.navigate(8))
        issues=[] if self.demo else model.diagnostics(self.rows,self.stamp,time.time())
        bar,b=line(True)
        bar.setMinimumHeight(32)
        b.addWidget(glyph("pulse",self.accent))
        b.addWidget(text("Surveillance",16,INK,True),1)
        b.addWidget(badge("Simulation" if self.demo else "À vérifier" if issues else "Active",
                          COLORS["orange"] if issues else self.accent))
        card.col.addWidget(bar)
        card.col.addStretch()
        card.col.addWidget(text("Prochain contrôle estimé",13,DIM))
        self.clock=text("",28,self.accent,True)
        self.last=text("",13,INK)
        self.scan=text("",12,DIM)
        self.scan.setWordWrap(True)
        card.col.addWidget(self.clock)
        card.col.addWidget(self.last)
        card.col.addWidget(self.scan)
        card.col.addStretch()
        h.addWidget(card,1)
        v.addWidget(center,4)
        bottom,h=line(True,15)
        recent=Card()
        panel_header(recent,"Dernières publications",lambda:self.navigate(1))
        rows=[r for r in self.rows if r[2] and r[3].get("published")]
        for row in sorted(rows,key=lambda r:self.rt.publication(r[3]),reverse=True)[:5]:
            name,_,_,m=row
            bar,b=line(True)
            b.addWidget(self.avatar(name))
            b.addWidget(text(compact(self.alias(name),18),14,INK,True),1)
            b.addWidget(badge(compact(m.get("tag","—"),14),COLORS["purple"] if m.get("beta") else self.accent))
            b.addWidget(text(self.rt.date_text(self.rt.publication(m),"%d/%m"),12,DIM))
            b.addWidget(button("",lambda r=row:self.detail(r),"right","quiet",DIM))
            recent.col.addWidget(bar)
        if not rows:recent.col.addWidget(text("Aucune publication reçue.",13,DIM))
        recent.col.addStretch()
        h.addWidget(recent,6)
        activity=Card()
        panel_header(activity,"Activité récente",lambda:self.navigate(5))
        for _,stamp,title,msg in self.alerts[:3]:
            self.small_event(activity,"bell",title,stamp)
        if not self.alerts:activity.col.addWidget(text("Aucune alerte enregistrée.",13,DIM))
        panel_header(activity,"Derniers téléchargements",lambda:self.navigate(3))
        for url,item in list(self.past.copy().items())[::-1][:2]:
            self.small_event(activity,"down",url.split("/")[4]+"  ·  "+item[1].split(" · ")[0],item[0])
        if not self.past:activity.col.addWidget(text("Aucun téléchargement.",13,DIM))
        activity.col.addStretch()
        h.addWidget(activity,5)
        v.addWidget(bottom,5)
        v.addStretch()

    def small_event(self,card,key,title,stamp):
        bar,h=line(True,8)
        h.addWidget(glyph(key,COLORS["blue"] if key=="down" else self.accent,16))
        h.addWidget(text(compact(title,28),13),1)
        h.addWidget(text(self.rt.date_text(stamp,"%d/%m  %H:%M"),12,DIM))
        card.col.addWidget(bar)

    def jobs(self):
        return self.sim if self.demo else {}

    def add(self):self.say("Éditeur en cours de développement")
    def detail(self,row):self.say("Fiche en cours de développement")
    def constructing(self):
        self.canvas.addWidget(text("Page en cours de développement",16,DIM))
        self.canvas.addStretch()
    repositories=downloads=timeline=backups=stats=preferences=constructing
    def mark_all(self):self.say("Historique en cours de développement")
    def draw_jobs(self):return

    def repositories(self):
        bar,h=line(True,9)
        self.search=QLineEdit(self.query)
        self.search.setPlaceholderText("Rechercher un dépôt, un propriétaire…")
        self.search.addAction(icon("find"),QLineEdit.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter_text)
        h.addWidget(self.search,2)
        modes=["Tous","Suivis","Favoris","En erreur","Préversions","Retirés","Inconnus"]
        if self.page==1:h.addWidget(combo(modes,self.mode,self.filter_mode))
        cats=sorted(set(self.cfg.get("categories",{}).values())-{""})
        h.addWidget(combo(["Toutes les catégories"]+cats,self.category,self.filter_category))
        h.addWidget(button("",self.refresh,"update"))
        self.canvas.addWidget(bar)
        self.tree=table(["","Dépôt","Installée","Disponible","Publication","Contrôle","État"])
        for i,width in enumerate([46,207,96,109,107,112,185]):
            self.tree.setColumnWidth(i,width)
        self.tree.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch)
        self.table_size()
        self.tree.horizontalHeader().sectionClicked.connect(self.reorder)
        self.tree.cellDoubleClicked.connect(lambda r,c:self.detail(self.visible[r]) if c else None)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.context)
        self.tree.itemSelectionChanged.connect(self.selected_count)
        self.canvas.addWidget(self.tree,1)
        footer,h=line(True)
        self.count=text("",12,DIM)
        h.addWidget(self.count,1)
        h.addWidget(button("Détails",lambda:self.for_one(self.detail),"repos"))
        h.addWidget(button("Favoris",self.batch_stars,"star"))
        h.addWidget(button("Suivi",self.batch_follow,"pulse"))
        h.addWidget(button("Télécharger",self.queue_selected,"down","main"))
        self.canvas.addWidget(footer)
        self.draw_table()

    def selected_count(self):
        self.count.setText(f"{len(self.visible)} dépôts   •   {len(self.tree.selectionModel().selectedRows())} sélectionné(s)")

    def selection(self):
        return [self.visible[i.row()] for i in self.tree.selectionModel().selectedRows() if i.row()<len(self.visible)]

    def for_one(self,fn):
        rows=self.selection()
        if len(rows)==1:fn(rows[0])
        else:self.say("Sélectionne un seul dépôt.")

    def filter_text(self,v):
        self.query=v
        self.draw_table()

    def filter_mode(self,v):
        self.mode=v
        self.draw_table()

    def filter_category(self,v):
        self.category=v
        self.draw_table()

    def reorder(self,col):
        self.order=(col,not self.order[1] if self.order[0]==col else False)
        self.draw_table()

    def draw_table(self):
        rt=self.rt
        running={"/".join(url.split("/")[3:5]).lower() for url in self.jobs()}
        def matches(row):
            name,star,active,m=row
            cat=self.cfg.get("categories",{}).get(name.lower(),"")
            if self.category!="Toutes les catégories" and cat!=self.category:return False
            if self.query.strip().casefold() not in (name+" "+self.alias(name)+" "+cat).casefold():return False
            if self.page==2:return model.identified(rt,row)
            return {"Tous":True,"Suivis":active,"Favoris":star and active,"Retirés":not active,
                    "En erreur":active and m.get("failed"),"Préversions":m.get("beta"),
                    "Inconnus":not m.get("local")}[self.mode]
        def version(v):
            return tuple((1,int(s)) if s.isdigit() else (0,s.lower()) for s in re.split(r"([0-9]{1,9})",v or ""))
        def order(row):
            name,star,active,m=row
            return [not star,self.alias(name).lower(),version(m.get("local")),version(m.get("tag")),
                    rt.publication(m),m.get("checked",0),model.status(rt,row,running)[0]][self.order[0]]
        t=self.tree
        t.blockSignals(True)
        selected={r[0] for r in self.selection()} if hasattr(self,"visible") else set()
        self.visible=sorted(filter(matches,self.rows),key=order,reverse=self.order[1])
        t.setUpdatesEnabled(False)
        t.setRowCount(0)
        t.horizontalHeader().setSortIndicatorShown(True)
        t.horizontalHeader().setSortIndicator(self.order[0],Qt.DescendingOrder if self.order[1] else Qt.AscendingOrder)
        for i,row in enumerate(self.visible):
            name,star,active,m=row
            fill(t,i,["","",m.get("local") or "Inconnue",m.get("tag","—"),rt.date_text(rt.publication(m)),
                      rt.date_text(m.get("checked"),"%d/%m %H:%M"),""])
            b=button("",lambda r=row:self.edit([r],"star2"),"star","quiet")
            b.setIcon(icon("star",COLORS["orange"] if star else DIM,star))
            b.setToolTip("Retirer des favoris" if star else "Ajouter aux favoris")
            t.setCellWidget(i,0,b)
            bar,h=line(True,9,(5,0,2,0))
            h.addWidget(self.avatar(name))
            info,v=line(False,1)
            v.addWidget(text(compact(self.alias(name),19),13,INK,True))
            v.addWidget(text(compact(name.split("/")[0]+"   "+self.cfg.get("categories",{}).get(name.lower(),""),32),11,DIM))
            bar.setToolTip(name)
            t.item(i,1).setToolTip(name+"\nPublication : "+rt.date_text(rt.publication(m))+"\nContrôle : "+rt.date_text(m.get("checked"),"%d/%m à %H:%M"))
            h.addWidget(info,1)
            bar.setAttribute(Qt.WA_TransparentForMouseEvents)
            t.setCellWidget(i,1,bar)
            title,color=model.status(rt,row,running)
            if name.lower() in self.edits:title,color="En attente","orange"
            bar,h=line(True,1)
            h.addWidget(badge(title,COLORS[color]))
            h.addStretch()
            bar.setAttribute(Qt.WA_TransparentForMouseEvents)
            t.setCellWidget(i,6,bar)
            if m.get("beta"):t.item(i,3).setForeground(QColor(COLORS["purple"]))
            if name in selected:
                from PySide6.QtCore import QItemSelectionModel
                t.selectionModel().select(t.model().index(i,1),QItemSelectionModel.Select|QItemSelectionModel.Rows)
        t.blockSignals(False)
        t.setUpdatesEnabled(True)
        self.selected_count()

    def context(self,pos):
        i=self.tree.rowAt(pos.y())
        if i<0:return
        row=self.visible[i]
        name,star,active,m=row
        menu=QMenu(self)
        url="https://github.com/"+name
        for key,label,fn in [
            ("open","Ouvrir sur GitHub",lambda:self.open_url(url)),
            ("repos","Voir la dernière publication",lambda:self.detail(row)),
            ("down","Télécharger le ZIP",lambda:self.queue_rows([row])),
            ("copy","Copier le lien",lambda:QApplication.clipboard().setText(url)),
            ("star","Retirer des favoris" if star else "Ajouter aux favoris",lambda:self.edit([row],"star2")),
            ("tag","Nom et catégorie",lambda:self.customize(row)),
            ("folder","Dossier des téléchargements",lambda:self.folder(row,False)),
            ("bell","Notifications",lambda:self.rules(row)),
            ("device","Associer un dossier installé",lambda:self.folder(row,True)),
            ("box","Installation et sauvegardes",lambda:self.install(row)),
            ("pause","Suspendre le suivi" if active else "Réactiver le suivi",lambda:self.edit([row],"remove1" if active else "restore1")),
            ("close","Retirer du suivi" if active else "Rétablir",lambda:self.edit([row],"remove1" if active else "restore1"))]:
            menu.addAction(icon(key),label,fn)
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def open_url(self,url):
        if self.demo:return self.say("Les liens externes sont désactivés dans l’aperçu.")
        if self.rt.valid_link(url,False) or re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+(?:/releases)?",url):
            os.startfile(url)

    def dialog(self,title,width=505):
        box=QDialog(self)
        box.setWindowTitle(title)
        box.resize(width,100)
        layout=QVBoxLayout(box)
        layout.setContentsMargins(21,19,21,19)
        layout.setSpacing(13)
        layout.addWidget(text(title,19,INK,True))
        return box,layout

    def customize(self,row):
        key=row[0].lower()
        dialog,v=self.dialog("Personnaliser le dépôt")
        alias=QLineEdit(self.cfg.get("aliases",{}).get(key,""))
        cat=QLineEdit(self.cfg.get("categories",{}).get(key,""))
        for label,w in [("Nom d’affichage",alias),("Catégorie",cat)]:
            v.addWidget(text(label,12,DIM))
            w.setMaxLength(48)
            v.addWidget(w)
        v.addWidget(button("Enregistrer",dialog.accept,"check","main"))
        if dialog.exec():
            self.cfg.setdefault("aliases",{})[key]=alias.text().strip()
            self.cfg.setdefault("categories",{})[key]=cat.text().strip()
            self.category="Toutes les catégories"
            self.save()
            self.navigate(self.page)

    def add(self):
        dialog,v=self.dialog("Ajouter des dépôts")
        v.addWidget(text("Une URL GitHub ou une paire propriétaire/dépôt par ligne.",13,DIM))
        field=QPlainTextEdit()
        field.setPlaceholderText("propriétaire/dépôt")
        v.addWidget(field)
        star=QCheckBox("Ajouter aux favoris")
        v.addWidget(star)
        report=text("",12,DIM)
        v.addWidget(report)
        def update():
            names,duplicates,errors=model.parse_batch(self.rt,field.toPlainText(),self.rows)
            report.setText(f"{len(names)} à ajouter   •   {duplicates} doublons   •   {errors} invalides")
            confirm.setEnabled(0<len(names)<=10 and not errors)
        confirm=button("Ajouter au suivi",dialog.accept,"plus","main")
        v.addWidget(text("10 demandes par lot au maximum.",12,DIM))
        v.addWidget(confirm)
        field.textChanged.connect(update)
        update()
        if dialog.exec():
            names=model.parse_batch(self.rt,field.toPlainText(),self.rows)[0]
            self.edit([[name,star.isChecked(),True,{}] for name in names],"add1")

    def batch_stars(self):
        self.edit(self.selection(),"star2")

    def batch_follow(self):
        rows=self.selection()
        self.edit(rows,"remove1" if any(r[2] for r in rows) else "restore1")

    def edit(self,rows,kind):
        if not rows:return self.say("Sélectionne au moins un dépôt.")
        if len(rows)>10:return self.say("Sélectionne au maximum 10 dépôts par demande.")
        if "edit" in self.pending or "sync" in self.pending:return self.say("Synchronisation en cours. Réessaie dans un instant.")
        if any(r[0].lower() in self.edits for r in rows):return self.say("Une modification est déjà en attente.")
        if kind=="remove1" and QMessageBox.question(self,"Suspendre le suivi",
                "Suspendre le suivi des dépôts sélectionnés ? Tu pourras les réactiver depuis le filtre Retirés.")!=QMessageBox.Yes:return
        change=[]
        for name,star,active,m in rows:
            if kind=="star2":star=not star
            if kind in ("remove1","restore1"):active=kind=="restore1"
            change.append([name,star,active,m])
        def done(result):
            sent,message=result
            by_key={r[0].lower():r for r in self.rows}
            for row in sent:
                key=row[0].lower()
                if not self.demo:self.edits.add(key)
                by_key[key]=row
            self.rows=list(by_key.values())
            self.navigate(self.page)
            self.say(message)
            self.rapid_until=time.monotonic()+120
            self.refresh_at=time.monotonic()+12
        if self.demo:
            for row in change:
                if ":" in kind:
                    rule=row[3].setdefault("rule",{})
                    if kind.startswith("prefs2:"):
                        muted,start,end,priority=map(int,kind.split(":")[1].split(","))
                        rule.update(muted=bool(muted),start=start,end=end,priority=priority)
                    elif kind.startswith("ignore2:"):rule["ignore"]=row[3].get("tag")
                    elif kind.startswith("undo2:"):rule.pop("ignore",None)
                    else:rule["reminder"]=[time.time()+86400]
                if kind=="remove1":row[3].get("rule",{}).pop("reminder",None)
            return done((change,"Modification locale • aperçu hors ligne"))
        self.submit("edit",lambda:self.rt.submit_batch(self.topic,change,kind),done)

    def queue_selected(self):
        self.queue_rows(self.selection())

    def queue_rows(self,rows):
        if not rows:return self.say("Aucun dépôt sélectionné.")
        wanted=[]
        for row in rows:
            options=model.archive_options(self.rt,row)
            if not options:continue
            if len(options)>1:
                labels=[f"{unquote(u.split('/')[-1])}   ·   {size_text(n)}" for u,n in options]
                choice,ok=QInputDialog.getItem(self,self.alias(row[0]),"Choisir le ZIP",labels,0,False)
                if not ok:continue
                options=[options[labels.index(choice)]]
            wanted.extend(options)
        self.enqueue_files(wanted)

    def enqueue_files(self,files):
        if not files:return self.say("Aucun ZIP compatible disponible.")
        count=0
        for url,size in files:
            if self.demo:
                if url not in self.sim:
                    self.sim[url]=dict(total=size or 0,received=0,speed=0,state="En attente",scan="En attente")
                    count+=1
            elif self.rt.enqueue(url,False).startswith("ZIP ajouté"):count+=1
        self.tab(0)
        self.say(f"{count} ajout(s)   •   {len(files)-count} déjà en file ou indisponible(s)")

    def detail(self,row):
        name,star,active,m=row
        dlg,v=self.dialog(self.alias(name),780)
        dlg.resize(min(810,self.width()-40),min(745,self.height()-40))
        hdr,h=line(True)
        h.addWidget(self.avatar(name,44))
        title,b=line(False,3)
        b.addWidget(text(name,14,INK,True))
        b.addWidget(text("Installée   "+(m.get("local") or "Inconnue")+"     •     Disponible   "+m.get("tag","—")+
                         "     •     Publiée le "+self.rt.date_text(self.rt.publication(m)),12,DIM))
        h.addWidget(title,1)
        h.addWidget(button("GitHub",lambda:self.open_url(model.release_link(self.rt,row)),"open"))
        v.addWidget(hdr)
        desc=text("Chargement de la fiche…",12,DIM)
        desc.setWordWrap(True)
        v.addWidget(desc)
        summary=text(m.get("summary","Aucun résumé disponible."),13,self.accent)
        summary.setWordWrap(True)
        v.addWidget(summary)
        controls,h=line(True)
        versions=QComboBox()
        h.addWidget(versions,1)
        translate=QCheckBox("Traduction locale partielle")
        h.addWidget(translate)
        h.addWidget(button("Notifications",lambda:self.rules(row),"bell"))
        v.addWidget(controls)
        tabs=QTabWidget()
        notes=SecureNotes()
        notes.setOpenExternalLinks(False)
        notes.setOpenLinks(False)
        tabs.addTab(notes,"Notes de version")
        assets=table(["Fichier","Taille","Téléchargements",""])
        assets.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch)
        assets.setColumnWidth(2,155)
        assets.setColumnWidth(3,155)
        tabs.addTab(assets,"Fichiers")
        v.addWidget(tabs,1)
        actions,h=line(True)
        def command(verb):
            dlg.accept()
            self.edit([row],verb+":"+hashlib.sha256(m["tag"].encode()).hexdigest())
        if m.get("tag"):
            ignored=m.get("rule",{}).get("ignore")==m["tag"]
            h.addWidget(button("Ne plus ignorer" if ignored else "Ignorer cette version",lambda:command("undo2" if ignored else "ignore2")))
            h.addWidget(button("Rappel dans 24 h",lambda:command("remind2"),"clock"))
        h.addWidget(button("Installer…",lambda:(dlg.accept(),self.install(row)),"box"))
        selected=[]
        dl=button("Télécharger",lambda:(dlg.accept(),self.queue_rows([selected[0]])),"down","main")
        dl.setEnabled(False)
        h.addWidget(dl)
        v.addWidget(actions)
        def show(data):
            if not dlg.isVisible():return
            description,releases=data
            desc.setText(compact(description,250))
            if not releases:
                notes.setPlainText("Aucune publication disponible.")
                return
            def pick(*args):
                record=releases[versions.currentIndex()]
                raw=(record.get("body") or "Notes non fournies.")[:30000]
                if translate.isChecked():raw=self.rt.translate_notes(raw)
                raw=re.sub(r"!\[([^\]]*)\]\([^)]*\)",r"\1",raw)
                raw=raw.replace("<","&lt;").replace(">","&gt;")
                notes.setMarkdown(raw)
                assets.setRowCount(0)
                choices=[]
                for asset in record.get("assets",[]):
                    if asset.get("state")!="uploaded":continue
                    i=assets.rowCount()
                    url=asset.get("browser_download_url")
                    size=asset.get("size")
                    fill(assets,i,[asset["name"],size_text(size),asset.get("download_count","—"),""])
                    if self.rt.safe_archive(name,url):
                        choices.append([url,size])
                        assets.setCellWidget(i,3,button("Télécharger",lambda u=url,n=size:(dlg.accept(),self.enqueue_files([(u,n)])),"down"))
                selected[:]=[[name,star,True,dict(archives=choices,tag=record["tag_name"])]]
                dl.setEnabled(bool(choices))
            for record in releases:
                versions.addItem(record["tag_name"]+"    •    "+self.rt.date_text(self.rt.publication({"published":record["published_at"]})))
            versions.currentIndexChanged.connect(pick)
            translate.toggled.connect(pick)
            pick()
        def fetch():
            if self.demo:show(model.fake_details(row))
            elif name in self.loaded and time.monotonic()-self.loaded[name][0]<300:show(self.loaded[name][1])
            else:
                def load():
                    try:return model.detail_data(self.rt,name)
                    except Exception:return ("Fiche indisponible. Vérifie le réseau ou la limite GitHub.",[])
                def loaded(data):
                    if data[1]:self.loaded[name]=(time.monotonic(),data)
                    show(data)
                self.submit("details"+name,load,loaded)
        QTimer.singleShot(0,fetch)
        dlg.exec()

    def rules(self,row):
        name,_,_,meta=row
        rule=meta.get("rule",{})
        dlg,v=self.dialog("Notifications • "+self.alias(name))
        enabled=QCheckBox("Recevoir les alertes de ce dépôt")
        enabled.setChecked(not rule.get("muted"))
        v.addWidget(enabled)
        options=["Automatique","Minimum","Basse","Normale","Haute","Urgente"]
        priority=combo(options,options[rule.get("priority",0)])
        v.addWidget(text("Priorité sur l’iPhone",12,DIM))
        v.addWidget(priority)
        bar,h=line(True)
        hours=[]
        for field,title in [("start","Silence de"),("end","à")]:
            h.addWidget(text(title))
            hour=QSpinBox()
            hour.setRange(0,23)
            hour.setSuffix(" h")
            hour.setValue(rule.get(field,0))
            hours.append(hour)
            h.addWidget(hour)
        v.addWidget(bar)
        v.addWidget(text("Heure de Paris • deux heures identiques désactivent le silence.",12,DIM))
        if rule.get("reminder"):v.addWidget(text("Rappel prévu le "+self.rt.date_text(rule["reminder"][0],"%d/%m à %H:%M")))
        v.addWidget(button("Enregistrer",dlg.accept,"check","main"))
        if dlg.exec():
            self.edit([row],f"prefs2:{int(not enabled.isChecked())},{hours[0].value()},{hours[1].value()},{priority.currentIndex()}")

    def folder(self,row,installation):
        if self.demo:return self.say("Les dossiers personnels restent inaccessibles dans l’aperçu.")
        path=QFileDialog.getExistingDirectory(self,"Associer un dossier")
        if not path:return
        if installation:
            try:self.rt.check_directory(Path(path))
            except (OSError,ValueError):return self.say("Dossier incompatible ou protégé.")
        self.cfg.setdefault("installations" if installation else "folders",{})[row[0].lower()]=path
        self.save()
        self.refresh()

    def jobs(self):
        if self.demo:return self.sim
        return self.rt.manager.snapshot() if self.rt.manager else {}

    def archive_batch(self):
        dlg,v=self.dialog("Tout télécharger")
        options=["Mises à jour identifiées uniquement","Toutes les archives compatibles"]
        field=combo(options,options[0])
        v.addWidget(field)
        v.addWidget(text("Les versions locales inconnues sont exclues du premier choix.",12,DIM))
        v.addWidget(button("Continuer",dlg.accept,"down","main"))
        if dlg.exec():
            rows=self.updates() if field.currentIndex()==0 else self.rows
            self.queue_rows([r for r in rows if r[3].get("tag")!=r[3].get("rule",{}).get("ignore")])

    def downloads(self):
        bar,h=line(True)
        for i,title in enumerate(["File d’attente","Historique","ZIP disponibles"]):
            h.addWidget(button(title,lambda idx=i:self.tab(idx),None,"active" if self.transfer_tab==i else "quiet"))
        h.addStretch()
        h.addWidget(button("Tout télécharger",self.archive_batch,"down","main"))
        self.canvas.addWidget(bar)
        self.job_area=None
        self.job_signature=None
        self.job_views={}
        self.draw_jobs()

    def tab(self,idx):
        self.transfer_tab=idx
        self.navigate(3)

    def transfer_action(self,url,action):
        if self.demo:
            if action=="cancel":self.sim.pop(url,None)
            else:self.sim[url]["state"]="En pause" if action=="pause" else "En cours"
        else:self.rt.manager.control(url,action)
        self.draw_jobs()

    def destination(self,path):
        if self.demo:return self.say("Simulation • aucun fichier sur disque")
        dest=Path(path)
        if dest.is_dir():os.startfile(str(dest))
        else:self.say("Dossier inaccessible.")

    def draw_jobs(self):
        jobs=self.jobs()
        if self.demo:
            now=time.monotonic()
            elapsed=min(.5,now-getattr(self,"last_animation",now))
            self.last_animation=now
            for u,j in list(jobs.items())[:self.cfg.get("parallel",2)]:
                if j["state"]=="En pause":continue
                speed=min(850000,int(self.cfg.get("bandwidth",0)*1048576) or 850000)
                j.update(state="En cours",speed=speed,received=j["received"]+int(elapsed*speed))
                if j["received"]>=j["total"]:
                    self.past[u]=[int(time.time()),"Simulation","",None,j["total"],"Simulée"]
                    self.sim.pop(u,None)
        mode=self.transfer_tab
        history=list(self.cfg.get("transfers",[])) or list(self.past.copy().items())
        options=[r for r in self.rows if model.archive_options(self.rt,r)]
        signature=(mode,tuple((url,j["state"]) for url,j in jobs.items()),len(history),len(options))
        if self.job_signature!=signature:
            self.job_signature=signature
            if self.job_area:
                self.canvas.removeWidget(self.job_area)
                self.job_area.hide()
                self.job_area.deleteLater()
            self.job_views={}
            body,v=line(False,12,(2,2,9,10))
            self.job_area=scroll(body)
            self.canvas.addWidget(self.job_area,1)
            if mode==2:
                for row in options:
                    name,_,_,m=row
                    card=Card(pad=14)
                    bar,h=line(True)
                    h.addWidget(self.avatar(name))
                    h.addWidget(text(compact(self.alias(name),22),14,INK,True),1)
                    h.addWidget(text(compact(m.get("tag","—"),14),12,DIM))
                    h.addWidget(badge(str(len(model.archive_options(self.rt,row)))+" ZIP",self.accent))
                    h.addWidget(button("",lambda r=row:self.folder(r,False),"folder"))
                    h.addWidget(button("Télécharger",lambda r=row:self.queue_rows([r]),"down"))
                    card.col.addWidget(bar)
                    v.addWidget(card)
            else:
                entries=history[::-1][:150] if mode else list(jobs.items())
                for url,item in entries:
                    name="/".join(url.split("/")[3:5])
                    tag=unquote(url.split("/releases/download/")[-1].rsplit("/",1)[0])
                    filename=unquote(url.split("/")[-1])
                    card=Card(pad=16)
                    bar,h=line(True)
                    h.addWidget(self.avatar(name))
                    title,sub=line(False,2)
                    sub.addWidget(text(compact(self.alias(name)+"  ·  "+tag,35),14,INK,True))
                    sub.addWidget(text(compact(filename,38),12,DIM))
                    h.addWidget(title,1)
                    card.col.addWidget(bar)
                    if mode:
                        h.addWidget(text(self.rt.date_text(item[0],"%d/%m  %H:%M"),12,DIM))
                        if item[2]:h.addWidget(button("Dossier",lambda p=item[2]:self.destination(Path(p).parent),"folder"))
                        card.col.addWidget(text(compact(item[1],50)+"   •   "+size_text(item[4] if len(item)>4 else None)
                            +"   •   Defender : "+(item[5] if len(item)>5 else "Inconnu"),12,self.accent if item[2] else DIM))
                    else:
                        paused=item["state"]=="En pause"
                        h.addWidget(badge(item["state"],COLORS["orange"] if paused else self.accent))
                        h.addWidget(button("",lambda u=url,a="resume" if paused else "pause":self.transfer_action(u,a),"play" if paused else "pause"))
                        h.addWidget(button("",lambda u=url:self.transfer_action(u,"cancel"),"close"))
                        progress=QProgressBar()
                        progress.setTextVisible(False)
                        card.col.addWidget(progress)
                        detail=text("",12,DIM)
                        detail.setWordWrap(True)
                        card.col.addWidget(detail)
                        self.job_views[url]=progress,detail
                    v.addWidget(card)
            if not v.count():
                card=Card(pad=32)
                card.col.addWidget(glyph("down",self.accent,35),0,Qt.AlignCenter)
                msg=text("Aucun transfert en cours" if mode==0 else "Aucun élément disponible",16,INK,True)
                card.col.addWidget(msg,0,Qt.AlignCenter)
                if mode==0:card.col.addWidget(button("Explorer les archives",lambda:self.tab(2),"box"),0,Qt.AlignCenter)
                v.addWidget(card)
            v.addStretch()
        for url,(progress,detail) in self.job_views.items():
            j=jobs[url]
            total,done=j["total"],j["received"]
            speed=j["speed"] if j["state"]=="En cours" else 0
            pct=min(100,100*done//max(1,total))
            progress.setValue(pct)
            eta=f"{max(0,int((total-done)/speed))} s" if speed else "—"
            detail.setText(f"{pct} %    •    {size_text(done)} / {size_text(total)}    •    {speed/1048576:.1f} Mo/s    •    Temps restant {eta}    •    Defender : {j['scan']}")

    def mark_all(self):
        self.read={a[0] for a in self.alerts}
        self.cfg["read"]=list(self.read)
        self.save()
        self.navigate(self.page)

    def history_rows(self):
        entries=[]
        for entry in self.alerts:
            key,stamp,title,body=entry
            name,link=model.event_source(self.rt,entry)
            if self.demo:
                match=next((r for r in self.rows if r[0].endswith("/"+title)),None)
                if match:name,link=match[0],match[3].get("url","")
            entries.append((key,stamp,name,title,body,model.event_type(title+" "+body),link))
        if self.page==5:
            for url,item in self.cfg.get("transfers",[]) or list(self.past.copy().items()):
                name="/".join(url.split("/")[3:5])
                entries.append((None,item[0],name,self.alias(name),item[1],"Téléchargement",""))
        return sorted(entries,key=lambda r:r[1],reverse=True)

    def timeline(self):
        self.events=self.history_rows()
        if self.cfg.get("inbox") and not self.demo and self.page==4:
            self.canvas.addWidget(button(f"Commandes en attente   •   {len(self.cfg['inbox'])}",self.inbox,"device","main"))
        bar,h=line(True,7)
        self.timeline_search=QLineEdit(self.history_search)
        self.timeline_search.setPlaceholderText("Rechercher…")
        self.timeline_search.setClearButtonEnabled(True)
        h.addWidget(self.timeline_search,1)
        self.by_source=combo(["Tous les dépôts"]+sorted({e[2] for e in self.events}),"Tous les dépôts")
        self.by_source.setMaximumWidth(185)
        self.by_type=combo(["Tous les types"]+sorted({e[5] for e in self.events}),"Tous les types")
        self.by_age=combo(["Toute la période","24 heures","7 jours","30 jours","60 jours","90 jours"],"Toute la période")
        for field in [self.by_source,self.by_type,self.by_age]:
            h.addWidget(field)
            field.currentIndexChanged.connect(self.draw_timeline)
        self.timeline_search.textChanged.connect(self.draw_timeline)
        self.canvas.addWidget(bar)
        self.timeline_list=table(["","Événement","Détail","Date et heure",""])
        t=self.timeline_list
        t.verticalHeader().setDefaultSectionSize(67)
        for i,width in enumerate([48,164,215,132,94]):t.setColumnWidth(i,width)
        t.horizontalHeader().setSectionResizeMode(2,QHeaderView.Stretch)
        t.cellDoubleClicked.connect(lambda i,c:self.open_event(self.filtered_events[i]))
        self.canvas.addWidget(t,1)
        bottom,h=line(True)
        self.event_count=text("",12,DIM)
        h.addWidget(self.event_count,1)
        self.unread=QCheckBox("Non lues uniquement")
        self.unread.toggled.connect(self.draw_timeline)
        h.addWidget(self.unread)
        if self.page==5:h.addWidget(button("Exporter",self.export_history,"down"))
        self.canvas.addWidget(bottom)
        self.draw_timeline()

    def draw_timeline(self,*args):
        t=self.timeline_list
        self.history_search=self.timeline_search.text()
        needle=self.history_search.lower()
        cutoff=time.time()-[1000000,1,7,30,60,90][self.by_age.currentIndex()]*86400
        t.setRowCount(0)
        self.filtered_events=[]
        for e in self.events:
            key,stamp,name,title,body,category,link=e
            unread=key and key not in self.read
            if (stamp<cutoff or (self.unread.isChecked() and not unread)
                or needle not in (title+" "+body+" "+name).lower()
                or (self.by_source.currentIndex() and name!=self.by_source.currentText())
                or (self.by_type.currentIndex() and category!=self.by_type.currentText())):continue
            self.filtered_events.append(e)
            i=t.rowCount()
            fill(t,i,["","",body.split("\n")[0],self.rt.date_text(stamp,"%d/%m/%y  %H:%M"),""])
            t.item(i,0).setIcon(icon("dot" if unread else "down" if not key else "ok",self.accent if unread else DIM, bool(unread)))
            box,b=line(False,3,(5,6,0,6))
            b.addWidget(text(compact(self.alias(name),20),14,INK,bool(unread)))
            b.addWidget(text(category,12,self.accent if unread else DIM))
            box.setAttribute(Qt.WA_TransparentForMouseEvents)
            t.setCellWidget(i,1,box)
            t.item(i,2).setToolTip(body)
            controls,h=line(True,2)
            h.addWidget(button("",lambda entry=e:self.open_event(entry),"right","quiet"))
            if link:h.addWidget(button("",lambda url=link:self.open_url(url),"open","quiet",DIM))
            t.setCellWidget(i,4,controls)
        self.event_count.setText(f"{len(self.filtered_events)} événements enregistrés")

    def open_event(self,event):
        key,stamp,name,title,body,category,link=event
        if key:
            self.read.add(key)
            self.cfg["read"]=[a[0] for a in self.alerts if a[0] in self.read]
            self.save()
            self.draw_timeline()
        dlg,v=self.dialog(compact(title,40),590)
        v.addWidget(text(category+"   ·   "+self.rt.date_text(stamp,"%d/%m/%Y à %H:%M"),13,DIM))
        note=text(body,14)
        note.setWordWrap(True)
        note.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(note)
        if link:
            row=next((r for r in self.rows if r[0].lower()==name.lower()),None)
            v.addWidget(button("Ouvrir la publication",lambda:self.open_url(link),"open"))
            def archive():
                dlg.accept()
                if self.demo:
                    if row:self.queue_rows([row])
                    return
                tag=unquote(link.split("/releases/tag/")[1])
                def fetch():
                    data=self.rt.read_url("https://api.github.com/repos/"+name+"/releases/tags/"+self.rt.quote(tag,safe=""),2000000)
                    return [[a["browser_download_url"],a.get("size")] for a in data["assets"]
                            if a.get("state")=="uploaded" and self.rt.safe_archive(name,a.get("browser_download_url"))]
                self.submit("archives",fetch,lambda choices:self.queue_rows([[name,False,True,dict(archives=choices,tag=tag)]]))
            v.addWidget(button("Télécharger cette version",archive,"down","main"))
        dlg.exec()

    def export_history(self):
        if self.demo:return self.say("Export désactivé dans l’aperçu.")
        if QMessageBox.question(self,"Exporter l’historique",
              "Créer un fichier local non chiffré contenant les noms et messages affichés ? Ne le partage pas.",
              QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        path,_=QFileDialog.getSaveFileName(self,"Historique privé","","JSON (*.json)")
        if path:
            with Path(path).open("x",encoding="utf-8") as file:
                json.dump([dict(date=e[1],depot=e[2],type=e[5],texte=e[4]) for e in self.filtered_events],file,ensure_ascii=False)

    def inbox(self):
        if self.demo:return
        item=self.cfg["inbox"][0]
        payload=item[1]
        download=payload.startswith("zip1|")
        url=self.rt.check(payload,self.rt.keys(self.topic)[1],time.time(),download)
        if url:
            choice=QMessageBox.question(self,"Commande signée en attente",
                ("Télécharger le ZIP ?" if download else "Ouvrir la publication ?")+"\n"+url+
                "\nNon pour ignorer, Annuler pour garder en attente.",QMessageBox.Yes|QMessageBox.No|QMessageBox.Cancel,QMessageBox.Cancel)
            if choice==QMessageBox.Cancel:return
            if choice==QMessageBox.Yes:
                if download:
                    if not self.rt.enqueue(url).startswith("ZIP"):return self.say("File indisponible.")
                else:self.open_url(url)
        self.cfg["inbox"]=[r for r in self.cfg["inbox"] if r!=item]
        self.save()
        self.navigate(4)

    def stats(self):
        body,v=line(False,16,(2,2,9,10))
        self.canvas.addWidget(scroll(body),1)
        percent,top=model.totals(self.rows,self.period)
        entries=[r for _,r in (self.cfg.get("transfers",[]) or list(self.past.copy().items())) if
                 time.time()-r[0]<self.period*86400 and r[2]]
        volumes=[r[6] if len(r)>6 else r[4] if self.demo else None for r in entries]
        values=[("Contrôles réussis",f"{percent:.1f} %" if percent is not None else "—","ok"),
                ("ZIP enregistrés",len(entries) if entries or self.demo else "—","down"),
                ("Volume transféré",size_text(sum(volumes)) if volumes and None not in volumes else "—","box")]
        bar,h=line(True,14)
        for name,value,key in values:
            card=Card()
            card.col.addWidget(glyph(key,self.accent))
            card.col.addWidget(text(value,23,INK,True))
            card.col.addWidget(text(name,12,DIM))
            h.addWidget(card,1)
        v.addWidget(bar)
        card=self.trend()
        card.setMinimumHeight(252)
        v.addWidget(card)
        ranking=Card()
        panel_header(ranking,"Dépôts les plus actifs")
        if not top:ranking.col.addWidget(text("Données insuffisantes.",13,DIM))
        for count,name in top[:5]:
            bar,h=line(True)
            h.addWidget(self.avatar(name,28))
            h.addWidget(text(compact(self.alias(name),23),13,INK,True),1)
            progress=QProgressBar()
            progress.setMaximum(max(1,top[0][0]))
            progress.setValue(count)
            progress.setTextVisible(False)
            h.addWidget(progress,3)
            h.addWidget(text(f"{count} publications",12,DIM))
            ranking.col.addWidget(bar)
        v.addWidget(ranking)
        hint=text("Calcul sur les contrôles par dépôt observés et les transferts consignés sur ce PC. Un tiret indique des données insuffisantes.",12,DIM)
        hint.setWordWrap(True)
        v.addWidget(hint)
        v.addStretch()
