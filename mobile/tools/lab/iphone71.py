"""Assistant de recette iPhone. N’utilise que le profil et le relais réservés aux essais."""
import sys
from pathlib import Path
import time
import subprocess
import threading
from PySide6.QtWidgets import QDialog,QVBoxLayout,QLabel,QMessageBox
from PySide6.QtCore import QTimer,Qt
from PySide6.QtGui import QPixmap
from lab71 import Lab,lab,agent,windows
from unified71 import Client,work
from desk71 import Unified,application,theme,button,text,COLORS,INK,DIM


RUN_ONCE=r"Software\Microsoft\Windows\CurrentVersion\RunOnce"


def schedule_once(enable=True):
    """Activé uniquement par clic dans l'assistant. Aucun remplacement d'une valeur existante."""
    import winreg
    args=[str(Path(sys.executable).with_name("pythonw.exe")),"-B",str(Path(__file__).resolve()),"--once"]
    windows.require(Path(args[0]).is_file())
    command=subprocess.list2cmdline(args)
    windows.require(len(command)<=260)
    name="ReleaseTracker71LabOnce"
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,RUN_ONCE,0,winreg.KEY_READ|winreg.KEY_SET_VALUE) as key:
        try:
            value=winreg.QueryValueEx(key,name)
            windows.require(value==(command,winreg.REG_SZ))
            if not enable:winreg.DeleteValue(key,name)
        except FileNotFoundError:
            if enable:winreg.SetValueEx(key,name,0,winreg.REG_SZ,command)
        if enable:windows.require(winreg.QueryValueEx(key,name)==(command,winreg.REG_SZ))


def qr(url):
    # Le fragment temporaire reste en mémoire. Aucun argument, fichier ou journal ne le contient.
    script="""import QRCode from 'qrcode'
let url=''
for await (const s of process.stdin)url+=s
process.stdout.write(await QRCode.toBuffer(url,{margin:4,width:290,errorCorrectionLevel:'M'}))"""
    data=subprocess.run(["node","--input-type=module","-e",script],input=url.encode("ascii"),capture_output=True,
        cwd=windows.HERE,timeout=10,check=True,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)).stdout
    picture=QPixmap()
    windows.require(picture.loadFromData(data,"PNG") and picture.width()==290)
    return picture


class Pair(QDialog):
    def __init__(self,api):
        super().__init__()
        self.api=api
        self.setWindowTitle("Test RT 7.1 · iPhone")
        self.setMinimumWidth(495)
        v=QVBoxLayout(self)
        v.setContentsMargins(26,24,26,24)
        v.setSpacing(14)
        v.addWidget(text("Associer l’iPhone de test",20,INK,True))
        v.addWidget(text("Catalogue fictif   ·   Aucun accès à ta V6 ou à ta V7 Mobile",12,DIM))
        self.info=QLabel("1. Scanne ce QR avec l’appareil photo. Dans Safari, touche Partager → Sur l’écran d’accueil. Ouvre ensuite Test RT 7.1.")
        self.info.setWordWrap(True)
        v.addWidget(self.info)
        self.image=QLabel()
        self.image.setFixedSize(290,290)
        self.image.setPixmap(qr(api.origin+"/"))
        v.addWidget(self.image,0,Qt.AlignHCenter)
        self.stamp=text("Lien d’installation sans code d’accès",13,COLORS["green"])
        v.addWidget(self.stamp,0,Qt.AlignHCenter)
        self.make=button("Générer le QR d’association",self.issue,"device","main")
        v.addWidget(self.make)
        v.addWidget(button("Ouvrir le client de test Windows",self.accept,"repos"))
        self.once=button("Lancer le test à la prochaine connexion",self.plan,"clock")
        self.scheduled=False
        v.addWidget(self.once)
        self.clock=QTimer(self)
        self.clock.timeout.connect(self.tick)
        self.finished.connect(self.reset)

    def plan(self):
        try:
            schedule_once(not self.scheduled)
            self.scheduled=not self.scheduled
            self.once.setText("Annuler le lancement unique" if self.scheduled else "Lancer le test à la prochaine connexion")
            self.stamp.setText("Lancement unique prévu · données fictives" if self.scheduled else "Lancement annulé")
        except (OSError,ValueError):
            QMessageBox.warning(self,"Démarrage de test","Le lancement unique n’a pas pu être vérifié.")

    def issue(self):
        self.reset()
        try:
            self.deadline=time.monotonic()+120
            pin=self.api.send(op="pair")["pin"]
            self.image.setPixmap(qr(self.api.origin+"/#pair="+pin))
            self.info.setText("2. Scanne ce nouveau QR. Si Safari s’ouvre, touche Copier le code, puis colle-le dans Test RT 7.1. Ne partage jamais ce QR.")
            self.tick()
            self.clock.start(500)
        except Exception:
            self.stamp.setText("Connexion impossible. Réessaie dans un instant.")

    def reset(self):
        self.clock.stop()
        self.image.clear()

    def tick(self):
        seconds=int(self.deadline-time.monotonic())
        if seconds<=0:
            self.reset()
            self.stamp.setText("Code expiré · génère un nouveau QR")
        else:self.stamp.setText(f"Code privé à usage unique · {seconds} s")


def run():
    import msvcrt
    gui=application()
    gui.setStyleSheet(theme(COLORS["green"]))
    gui.setQuitOnLastWindowClosed(True)
    try:
        api=Lab()
        if sys.argv[1:]==["--check"]:
            windows.require(gui.platformName()=="offscreen")
            dialog=Pair(api)
            dialog.reset()
            print("Assistant de recette et QR local validés, aucune association créée.")
            return
        once=sys.argv[1:]==["--once"]
        windows.require(once or len(sys.argv)==1)
        with (lab/"recette.lock").open("a+b") as lock:
            lock.seek(0)
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            if not once:
                dialog=Pair(api)
                if not dialog.exec():return
            pc=agent(api)
            stop,wake=threading.Event(),threading.Event()
            client=Client(pc,wake)
            client.preview=True
            thread=threading.Thread(target=work,args=(pc,stop,wake,client),daemon=True)
            window=Unified(client,stop)
            window.setWindowTitle("Test RT 7.1 · "+("Démarrage unique · " if once else "")+"Cloudflare · Données fictives")
            window.sync_timer.setInterval(5000)
            thread.start()
            window.reveal()
            window.refresh()
            gui.exec()
            stop.set()
            wake.set()
            thread.join(2)
    except Exception:
        if sys.argv[1:]:raise
        QMessageBox.warning(None,"Test RT 7.1","Vérifie la connexion et ferme toute autre instance du client de recette.")


if __name__=="__main__":run()
