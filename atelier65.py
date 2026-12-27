"""Atelier local explicitement démarré. Un seul rendu visible, validation hors processus."""
import hashlib
import importlib
import json
from pathlib import Path
import sys
import time
from PySide6.QtCore import QTimer,QProcess,QRect,Qt
from PySide6.QtWidgets import QApplication,QDialog,QPlainTextEdit,QVBoxLayout
import art65
import notes65
import archives65
import model65
import desktop65 as ui

ROOT=Path(__file__).resolve().parent
OUT=ROOT/"preview65"
OUT.mkdir(exist_ok=True)
WATCH={".py",".pyw",".svg",".qss",".css",".yml",".toml",".txt"}
SKIP={".git",".venv","__pycache__","preview65","build","dist",".codex"}
STATUS=OUT/"test.json"


def sources():
    import os
    result=[]
    for base,dirs,files in os.walk(ROOT):
        dirs[:]=sorted(d for d in dirs if d not in SKIP and not d.startswith(".") and not (Path(base)/d).is_symlink())
        for f in sorted(files):
            p=Path(base)/f
            if p.suffix.lower() not in WATCH or p.is_symlink():continue
            s=p.stat()
            result.append((str(p.relative_to(ROOT)),s.st_mtime_ns,s.st_size))
    return tuple(result)


def target_screen():
    screens=QApplication.screens()
    primary=QApplication.primaryScreen()
    # Respect the last manual placement, including a screen to the left of the primary.
    saved=OUT/"position.json"
    if not saved.exists():saved=OUT/"primary.json"
    if saved.is_file():
        try:
            rect=QRect(*json.loads(saved.read_text()))
            for screen in screens:
                if screen.availableGeometry().contains(rect.center()):return screen
        except (ValueError,TypeError,OSError):pass
    return next((s for s in screens if s!=primary),primary)


def place(window,screen,restore=True):
    area=screen.availableGeometry()
    primary=screen==QApplication.primaryScreen()
    key="primary" if primary else "secondary"
    saved=OUT/(key+".json")
    if (OUT/"position.json").is_file():saved=OUT/"position.json"
    geometry=None
    if restore and saved.is_file():
        try:
            rect=QRect(*json.loads(saved.read_text()))
            if any(s.availableGeometry().contains(rect.center()) for s in QApplication.screens()):geometry=rect
        except (ValueError,TypeError,OSError):pass
    if not geometry:
        w=min(1340,area.width()-32)
        h=min(910,area.height()-64)
        x=area.right()-w-18 if primary else area.x()+(area.width()-w)//2
        geometry=QRect(x,area.y()+(area.height()-h)//2,w,h)
    window.winId()
    window.windowHandle().setScreen(screen)
    window.setGeometry(geometry)


class Atelier:
    pinned=True
    def __init__(self,host):
        self.host=host
        self.app=QApplication.instance()
        self.log=[]
        self.changes=0
        self.snapshot=sources()
        self.validated=None
        self.screen=target_screen()
        self.last_rect=None
        self.due=time.monotonic()+.8
        self.busy=False
        self.last=time.time()
        self.process=QProcess(self.app)
        self.process.setWorkingDirectory(str(ROOT))
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.error)
        self.process.setProcessChannelMode(QProcess.MergedChannels)
        self.process.readyReadStandardOutput.connect(lambda:self.process.readAllStandardOutput())
        self.refresh(0,True)
        self.timer=QTimer(self.app)
        self.timer.timeout.connect(self.poll)
        self.timer.start(350)
        self.app.aboutToQuit.connect(self.finish)

    def finish(self):
        self.timer.stop()
        if self.process.state()!=QProcess.NotRunning:self.process.waitForFinished(15000)

    def history(self):
        dlg=QDialog(self.host.panel)
        dlg.setWindowTitle("Atelier • Tests et rendus")
        dlg.resize(680,480)
        box=QPlainTextEdit()
        box.setReadOnly(True)
        box.setPlainText("\n".join(self.log[-220:]))
        box.verticalScrollBar().setValue(box.verticalScrollBar().maximum())
        QVBoxLayout(dlg).addWidget(box)
        dlg.exec()

    def message(self,s):
        self.log.append(time.strftime("%H:%M:%S")+"   "+s)
        self.info.setText(s)

    def refresh(self,page,first=False):
        h=self.host
        old=h.panel
        if not first:
            importlib.invalidate_caches()
            for module in (art65,model65,notes65,archives65,ui):importlib.reload(module)
        new=ui.Window(h.rt,h.stop,h.requests,None,True)
        if old:
            new.cfg=old.cfg.copy()
            new.accent=old.accent
            new.expanded=old.expanded
            new.period=old.period
            for key in ("settings_page","transfer_tab","sample","query","category","order","mode","history_search","past"):
                if hasattr(old,key):setattr(new,key,getattr(old,key))
            new.rows,new.alerts,new.sim,new.read=old.rows,old.alerts,old.sim,old.read
            new.build_side()
            self.app.setStyleSheet(ui.theme(new.accent))
        if first:place(new,self.screen)
        else:
            new.windowHandle().setScreen(old.screen())
            new.setGeometry(old.geometry())
        new.navigate(page)
        bar,b=ui.line(True,9,(14,0,14,0))
        b.addWidget(ui.glyph("pulse",ui.COLORS["green"]))
        b.addWidget(ui.text("DIRECT  •  6.5",11,ui.COLORS["green"],True))
        self.info=ui.text("Surveillance du projet activée",12)
        b.addWidget(self.info,1)
        b.addWidget(ui.button("Journal des tests",self.history,"check","quiet"))
        new.statusBar().setSizeGripEnabled(False)
        new.statusBar().addWidget(bar,1)
        new.setWindowTitle("Release Tracker   ·   6.5   ·   Aperçu hors ligne   ·   Direct")
        new.setAttribute(Qt.WA_ShowWithoutActivating,True)
        h.panel=new
        if old and old.isMaximized():new.showMaximized()
        else:new.show()
        if old:
            old.shutdown()
            old.deleteLater()
        self.changes+=1

    def poll(self):
        panel=self.host.panel
        if self.host.owner.requested():panel.reveal()
        screen=panel.screen()
        self.screen=screen
        if panel.isVisible() and not panel.isMaximized() and not panel.isMinimized():
            rect=panel.geometry().getRect()
            if rect!=self.last_rect:
                self.last_rect=rect
                try:(OUT/"position.json").write_text(json.dumps(rect))
                except OSError:self.message("Position conservée pour cette session")
        try:snapshot=sources()
        except OSError:return
        if snapshot!=self.snapshot:
            self.snapshot=snapshot
            self.due=time.monotonic()+.65
            self.message("Enregistrement détecté • validation en attente")
        if self.busy:
            try:data=json.loads(STATUS.read_text(encoding="utf-8"))
            except (OSError,ValueError):return
            if data.get("time",0)>self.last:
                self.last=data["time"]
                self.message(data["title"])
                self.log.extend(data.get("tests",[]))
        elif self.due and time.monotonic()>=self.due:
            self.due=0
            self.busy=True
            self.testing=self.snapshot
            self.last=time.time()
            self.message("Tests du projet en cours…")
            self.process.start(sys.executable,["-B",str(ROOT/"verify65.py")])
        elif self.validated and not self.app.activeModalWidget():
            validated,self.validated=self.validated,None
            if self.snapshot!=validated:return
            page=panel.page
            try:
                selection=OUT/"page.txt"
                if selection.exists():page=int(selection.read_text().strip())
                self.refresh(page)
                QTimer.singleShot(450,self.capture)
                data=json.loads(STATUS.read_text(encoding="utf-8"))
                self.message("Actualisé   •   "+data["title"])
                self.log.extend(data.get("tests",[]))
                (OUT/"live.json").write_text(json.dumps(dict(page=page,version=self.changes,
                    screens=len(self.app.screens()),secondary=self.screen!=self.app.primaryScreen(),
                    visible=self.host.panel.isVisible(),rect=self.host.panel.geometry().getRect())))
            except Exception as exc:
                self.message("Erreur de rendu • dernière fenêtre conservée • "+type(exc).__name__)

    def capture(self):
        if self.host.panel.isVisible():
            self.host.panel.grab().scaledToWidth(975,Qt.SmoothTransformation).save(str(OUT/"live.png"))

    def finished(self,code,reason):
        self.busy=False
        if code==0 and self.testing==self.snapshot:
            self.validated=self.testing
        elif code:
            self.message("Vérification en échec • dernière fenêtre conservée")
            try:
                data=json.loads(STATUS.read_text(encoding="utf-8"))
                self.log.extend(data.get("tests",[]))
            except (OSError,ValueError):pass

    def error(self,*args):
        self.busy=False
        self.message("Vérification interrompue • dernière fenêtre conservée")


def attach(host):
    host.timer.stop()
    host.controller=Atelier(host)
