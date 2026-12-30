"""Paramètres du PC. Aucun accès au démarrage ni aux mises à jour dans la démonstration."""
from art65 import Card,Switch,NumberField,text,line,button,INK,DIM
from PySide6.QtWidgets import QMessageBox
import windows


def startup(enable=None):
    import winreg
    import unified71
    import subprocess
    name="ReleaseTrackerUnified71"
    expected=subprocess.list2cmdline(unified71.startup_args())
    flags=winreg.KEY_READ|(winreg.KEY_SET_VALUE if enable is not None else 0)
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,unified71.rt.RUN,0,flags) as key:
        try:
            value,kind=winreg.QueryValueEx(key,name)
            windows.require(value==expected and kind==winreg.REG_SZ)
            present=True
        except FileNotFoundError:present=False
        if enable is None or present==enable:return present
        if enable:unified71.register()
        else:winreg.DeleteValue(key,name)
    return startup()


def controls(win,area):
    card=Card()
    area.addWidget(card)
    card.col.addWidget(text("Démarrage et téléchargements",16,INK,True))
    live=not win.client.preview and bool(getattr(win.client.agent,"stable",False))
    def option(label,key,default=True,enabled=True):
        row,h=line(True)
        def apply(value):
            if key=="startup":
                try:windows.require(startup(value)==value)
                except (ValueError,OSError):
                    win.say("Entrée de démarrage non modifiée.","red")
                    return win.settings(1)
            win.cfg[key]=value
            win.save()
        switch=Switch(bool(win.cfg.get(key,default)),apply,win.accent)
        switch.setEnabled(enabled)
        h.addWidget(text(label,13,wrap=True),1)
        h.addWidget(switch)
        card.col.addWidget(row)
    if live:
        try:win.cfg["startup"]=startup()
        except (ValueError,OSError):live=False
    option("Lancer Unified avec Windows","startup",False,live)
    option("Démarrer en arrière-plan","background")
    card.col.addWidget(text("Ajouter depuis un iPhone de confiance",14,INK,True))
    card.col.addWidget(text("Autoriser ses dépôts publics après vérification GitHub. Aucun fichier ne sera lancé.",12,DIM,wrap=True))
    from art65 import ComboBox as QComboBox
    trust=QComboBox()
    trust.addItem("Désactivé · valider chaque dépôt sur le PC",None)
    if live:
        for mark in win.client.agent.paired:
            trust.addItem("Appareil associé · "+mark[:10],mark)
    trust.setCurrentIndex(max(0,trust.findData(win.cfg.get("trusted71"))))
    trust.setEnabled(live)
    def remember(index):
        mark=trust.itemData(index)
        if mark and QMessageBox.question(win,"Appareil de confiance","Vérifie le code "+mark[:10]+
                " dans Réglages → Appareils associés sur l’iPhone. Autoriser les téléchargements pour les dépôts ajoutés depuis cet appareil ?")!=QMessageBox.Yes:
            return win.settings(1)
        win.cfg["trusted71"]=mark
        win.save()
        win.client.agent.sync_at=0
        win.client.wake.set()
    trust.activated.connect(remember)
    card.col.addWidget(trust)
    option("Réduire près de l’horloge","minimize")
    option("Autoriser l’ouverture des dossiers sur ce PC","open_folder")
    option("Conserver les anciennes versions sur place par défaut sur ce PC","keep_versions")
    for key,label,limit,default in (("parallel","Transferts simultanés",4,2),("bandwidth","Limite globale en Mo/s · 0 pour illimité",500,0)):
        field=NumberField()
        field.setAccessibleName(label)
        field.setRange(1 if key=="parallel" else 0,limit)
        field.setValue(win.cfg.get(key,default))
        def save(value,k=key):
            win.cfg[k]=value
            win.save()
        field.valueChanged.connect(save)
        row,h=line(True)
        h.addWidget(text(label,13),1)
        h.addWidget(field)
        card.col.addWidget(row)
    card=Card()
    area.addWidget(card)
    card.col.addWidget(text("Mise à jour de Release Tracker pour Windows",16,INK,True))
    option("Vérifier le canal stable chaque jour","auto_update",True,live)
    def update_status(message):
        if message.startswith(("Accès au canal","Vérification interrompue")):color="red"
        elif message.startswith(("Version vérifiée","Retour préparé")):color="green"
        elif message.startswith("Retour majeur"):color="orange"
        elif message.startswith("Aucune"):color="gray"
        else:color="blue"
        win.say(message,color)
    def check():
        import updater71
        win.submit("version71",updater71.check,update_status)
    def revert():
        import updater71
        if QMessageBox.question(win,"Retour arrière","Revenir à la version précédente au prochain lancement ?",
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            win.submit("version71",lambda:updater71.restore(updater71.home_dir()),update_status)
    row,h=line(True)
    for label,fn in [("Vérifier maintenant",check),("Version précédente",revert)]:
        b=button(label,fn)
        b.setEnabled(live)
        h.addWidget(b)
    card.col.addWidget(row)
    if live:
        previous=windows.archive.safe_path(win.client.agent.root/"legacy71.dpapi")
        if previous.is_file():
            card.col.addWidget(button("Consulter l’historique V6 sur ce PC",lambda:legacy_history(win,previous),"time"))
    if not live:card.col.addWidget(text("Le canal stable et le démarrage Windows restent isolés pendant les essais.",12,DIM,wrap=True))


def legacy_history(win,source):
    from unified71 import read_private
    from PySide6.QtWidgets import QPlainTextEdit,QLineEdit
    from datetime import datetime
    def show(record):
        rows=[]
        for _,stamp,title,body in record.get("alerts",[]):
            rows.append((stamp,title+"\n"+body))
        profile=record["desktop"]
        items=list(profile.get("completed",{}).items())+profile.get("preferences",{}).get("transfers",[])
        for url,item in items:
            if len(item)>=2 and win.rt.valid_link(url,True):
                name,tag=windows.archive.identify(url)
                rows.append((item[0],name+" · "+tag+" · "+item[1]))
        content=[datetime.fromtimestamp(when).strftime("%d/%m/%Y · %H:%M")+"\n"+body for when,body in sorted(set(rows),reverse=True)]
        box,v=win.dialog("Historique V6 · copie locale",680)
        box.resize(680,550)
        search=QLineEdit()
        search.setPlaceholderText("Rechercher dans les alertes et les transferts V6")
        display=QPlainTextEdit()
        display.setReadOnly(True)
        def refresh(q=""):
            display.setPlainText("\n\n".join(s for s in content if q.casefold() in s.casefold()) or "Aucun événement.")
        search.textChanged.connect(refresh)
        refresh()
        v.addWidget(search)
        v.addWidget(display)
        v.addWidget(button("Fermer",box.accept))
        box.open()
    win.submit("legacy-history",lambda:read_private(source),show)
