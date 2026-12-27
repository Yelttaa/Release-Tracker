"""Gestion locale du dossier associé et comparaison des fichiers attendus."""
from PySide6.QtWidgets import QFileDialog, QMessageBox
from art65 import button,line
from pathlib import Path
import installation71


def associate(win,row):
    if win.client.preview:
        return win.say("Aperçu fictif • les dossiers personnels sont protégés.")
    path=QFileDialog.getExistingDirectory(win,"Dossier contenant les fichiers installés","",
            QFileDialog.ShowDirsOnly|QFileDialog.DontResolveSymlinks)
    if not path:return
    try:
        folder=installation71.directory(Path(path),win.client.agent.root)
    except (OSError,ValueError):
        return win.say("Choisis un dossier local distinct de Release Tracker, sans lien ni jonction.")
    name=row[0].lower()
    win.cfg.setdefault("installations",{})[name]=str(folder)
    win.save()
    compare(win,row)


def compare(win,row,detach=False):
    if win.client.preview:return win.say("Comparaison réservée au client Windows associé.")
    source=row[3]["source"]
    name=row[0].lower()
    if detach:
        if QMessageBox.question(win,"Dissocier ce dossier","Retirer le lien et la vérification des fichiers ? Aucun fichier ne sera supprimé.",
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
    def done(result):
        tag,reason=result
        if detach:
            win.cfg["installations"].pop(name,None)
            win.save()
        notices={"identique":"Fichiers vérifiés • "+(tag or ""),
                 "ambigu":"Plusieurs versions identiques. Choisis la version manuellement.",
                 "différent":"Fichiers différents. Aucune installation vérifiée.",
                 "indisponible":"Aucune extraction intacte à comparer. Choisis la version manuellement.",
                 "dissocié":"Dossier dissocié. Aucun fichier modifié."}
        win.say(notices[reason])
        win.refresh()
    def work():
        try:return win.client.verify(source,detach)
        except OSError:
            if not detach:win.client.recheck.set()
            raise
    win.say("Comparaison des fichiers en cours…" if not detach else "Dissociation en cours…")
    win.submit("compare-files",work,done)


def evidence_bar(win,box,v,row,select,declare):
    r=row[3]["source"]
    folder=win.cfg.get("installations",{}).get(row[0].lower())
    bar,h=line(True)
    def run(task):
        box.accept()
        task(win,row)
    if r.get("downloaded")!=r.get("local") or not r.get("local"):
        h.addWidget(button("Marquer comme installée",declare if r.get("downloaded") else select,"check","main"))
    link=button("Changer le dossier" if folder else "Associer un dossier",lambda:run(associate),"folder")
    if folder:link.setToolTip(folder)
    h.addWidget(link)
    if folder:
        h.addWidget(button("Comparer",lambda:run(compare),"check"))
        h.addWidget(button("Dissocier",lambda:run(lambda w,r:compare(w,r,True))))
    h.addStretch()
    v.addWidget(bar)


def downloads(win,row):
    if win.client.preview:return win.say("Aperçu fictif • les dossiers personnels sont protégés.")
    import uuid
    import windows
    name=row[0].lower()
    chosen=win.cfg.setdefault("selected71",{})
    if name in chosen:
        answer=QMessageBox.question(win,"Destination","Revenir au dossier par défaut pour les prochains transferts ? Choisis Non pour changer de dossier.",
            QMessageBox.Yes|QMessageBox.No|QMessageBox.Cancel,QMessageBox.Cancel)
        if answer==QMessageBox.Cancel:return
        if answer==QMessageBox.Yes:
            chosen.pop(name)
            win.save()
            return win.say("Destination par défaut rétablie. Les anciens dossiers restent en place.")
    folder=QFileDialog.getExistingDirectory(win,"Dossier de téléchargement • hors des installations","",
        QFileDialog.ShowDirsOnly|QFileDialog.DontResolveSymlinks)
    if not folder:return
    key=uuid.uuid4().hex
    places=win.cfg.setdefault("locations71",{})
    try:
        base=windows.archive.safe_path(Path(folder))
        installation71.legacy.check_directory(base)
        places[key]=str(base/"ReleaseTracker")
        dest=win.client.agent.download_root(key)
        if dest.exists() and not dest.is_dir():raise ValueError()
    except (OSError,ValueError,KeyError):
        places.pop(key,None)
        return win.say("Choisis un dossier local hors des installations et du profil.")
    if QMessageBox.question(win,"Destination locale","Utiliser le sous-dossier ReleaseTracker pour les prochains transferts ?",
            QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
        places.pop(key,None)
        return
    chosen[name]=key
    win.save()
    win.say("Destination enregistrée uniquement sur ce PC.")


def options(win,row,archive=False):
    from PySide6.QtWidgets import QCheckBox
    from desk71 import patch
    name=row[0].lower()
    r=row[3]["source"]
    box,v=win.dialog(("Extraction • " if archive else "Notifications • ")+win.alias(row[0]),490)
    def option(label,value):
        c=QCheckBox(label)
        c.setChecked(value)
        v.addWidget(c)
        return c
    if archive:
        policy=win.cfg.get("archive71",{}).get(name,{})
        default=option("Utiliser les réglages communs","keepZip" not in policy)
        keep=option("Conserver le ZIP après extraction",policy.get("keepZip",win.data["prefs"].get("keepZip",False)))
        keep.setDisabled(default.isChecked())
        default.toggled.connect(keep.setDisabled)
        opening=option("Ouvrir le dossier après vérification",policy.get("open",True))
    else:
        alerts=option("Recevoir les alertes de publication",not r.get("mute"))
        confirm=option("Confirmer les transferts sur l’iPhone",r.get("transferAlert") is not False)
        translate=option("Traduire les notes de publication",r.get("translate") is not False)
    v.addWidget(button("Enregistrer",box.accept,"check","main"))
    if not box.exec():return
    if archive:
        state={"open":opening.isChecked()}
        if not default.isChecked():state["keepZip"]=keep.isChecked()
        win.cfg.setdefault("archive71",{})[name]=state
        win.save()
        win.say("Options enregistrées. Le mode ZIP seul conserve toujours l’archive vérifiée.")
    else:
        changes=[]
        for field,value,initial in (("mute",not alerts.isChecked(),False),("transferAlert",confirm.isChecked(),True),
                                    ("translate",translate.isChecked(),True)):
            if r.get(field,initial)!=value:changes.append(patch(r,field,value))
        win.send(*changes)
