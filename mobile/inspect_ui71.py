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
        if h.count()>1:
            h.addStretch()
            v.addWidget(bar)
            bar,h=line(True)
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
    from art65 import NumberField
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
        opening=option("Ouvrir le dossier après vérification",policy.get("open",win.cfg.get("open_folder",True)))
        previous=option("Garder les anciennes versions ici",policy.get("keepVersions",win.cfg.get("keep_versions",True)))
    else:
        alerts=option("Recevoir les alertes de publication",not r.get("mute"))
        confirm=option("Confirmer les transferts sur l’iPhone",r.get("transferAlert",win.data["prefs"].get("confirmTransfer",True)) is not False)
        translate=option("Traduire les notes de publication",r.get("translate") is not False)
        from art65 import text
        hbar,h=line(True)
        h.addWidget(text("Silence à Paris"))
        hours=[]
        for n in r.get("silentHours") or [0,0]:
            hour=NumberField()
            hour.setAccessibleName("Fin du silence" if hours else "Début du silence")
            hour.setRange(0,23)
            hour.setValue(n)
            hour.setSuffix(" h")
            hours.append(hour)
            h.addWidget(hour)
        v.addWidget(hbar)
        v.addWidget(text("Deux heures identiques désactivent cette plage.",12))
    v.addWidget(button("Enregistrer",box.accept,"check","main"))
    if not box.exec():return
    if archive:
        state={"open":opening.isChecked(),"keepVersions":previous.isChecked()}
        if not default.isChecked():state["keepZip"]=keep.isChecked()
        win.cfg.setdefault("archive71",{})[name]=state
        win.save()
        win.say("Options enregistrées. Le mode ZIP seul conserve toujours l’archive vérifiée.")
    else:
        changes=[]
        schedule=[h.value() for h in hours]
        if schedule[0]==schedule[1]:schedule=None
        if schedule!=r.get("silentHours"):changes.append(patch(r,"silentHours",schedule))
        for field,value,initial in (("mute",not alerts.isChecked(),False),("transferAlert",confirm.isChecked(),win.data["prefs"].get("confirmTransfer",True)),
                                    ("translate",translate.isChecked(),True)):
            if r.get(field,initial)!=value:changes.append(patch(r,field,value))
        win.send(*changes)


def review_all(win):
    """Révision en lot, sans recherche sur le disque ni déclaration implicite."""
    from art65 import text,Card,INK,DIM
    from desktop65 import scroll,compact
    from desk71 import patch
    from art65 import ComboBox as QComboBox
    box,v=win.dialog("Confirmer les installations",920)
    box.resize(920,min(730,win.height()))
    fields=[]
    paths={}
    bar,h=line(True)
    status=text("",13,DIM)
    h.addWidget(status,1)
    def suggest():
        for r,field in fields:
            if not r.get("local") and r.get("downloaded") and not field.currentText().strip():
                field.setCurrentText(r["downloaded"])
    h.addWidget(button("Proposer les versions téléchargées",suggest,"down"))
    v.addWidget(bar)
    v.addWidget(text("Les versions saisies restent déclarées jusqu’à la comparaison des fichiers. Les dossiers restent sur ce PC.",12,DIM,wrap=True))
    body,items=line(False,8,(2,2,10,10))
    listing=scroll(body)
    listing.setMinimumHeight(134)
    v.addWidget(listing,1)
    def choose(key,link):
        raw=QFileDialog.getExistingDirectory(box,"Dossier contenant les fichiers installés","",
                QFileDialog.ShowDirsOnly|QFileDialog.DontResolveSymlinks)
        if not raw:return
        try:
            path=installation71.directory(Path(raw),win.client.agent.root)
        except (OSError,ValueError):
            return status.setText("Dossier incompatible ou lien. Choisis un dossier local.")
        paths[key]=str(path)
        link.setText(compact(path.name,20))
        link.setToolTip(str(path))
    for row in sorted([x for x in win.rows if x[2]],key=lambda x:win.alias(x[0]).casefold()):
        name=row[0].lower()
        r=row[3]["source"]
        card=Card(pad=11)
        narrow=win.screen().availableGeometry().width()<915
        bar,h=line(True,12)
        info,col=line(False,4)
        col.addWidget(text(win.alias(row[0]),14,INK,True,elide=True))
        col.addWidget(text("Téléchargée · "+(r.get("downloaded") or "—"),12,DIM,elide=True))
        h.addWidget(info,1)
        folder=win.cfg.get("installations",{}).get(name)
        link=button(compact(Path(folder).name,20) if folder else "Associer",lambda:None,"folder")
        link.setFixedWidth(200)
        link.clicked.connect(lambda checked=False,k=name,b=link:choose(k,b))
        link.setDisabled(win.client.preview)
        link.setToolTip(folder or ("Aperçu sans accès au disque" if win.client.preview else "Choisir un dossier local"))
        h.addWidget(link)
        if narrow:
            card.col.addWidget(bar)
            bar,h=line(True,12)
            h.addStretch()
        value=QComboBox()
        value.setEditable(True)
        value.lineEdit().setMaxLength(90)
        value.lineEdit().setPlaceholderText("Non renseignée")
        value.setFixedWidth(184)
        value.addItems(list(dict.fromkeys([r.get("local") or "","",r.get("downloaded") or ""]+
                                         [p["tag"] for p in r["releases"]])))
        h.addWidget(value)
        evidence=text(r["summary"]["installation"],12,DIM)
        evidence.setFixedWidth(164)
        evidence.setWordWrap(True)
        h.addWidget(evidence)
        card.col.addWidget(bar)
        items.addWidget(card)
        fields.append((r,value))
    status.setText(str(len(fields))+" dépôts suivis")
    bar,h=line(True)
    h.addWidget(button("Annuler",box.reject))
    h.addStretch()
    def apply():
        edits=[]
        for r,field in fields:
            tag=field.currentText().strip() or None
            if tag==r.get("local"):continue
            if tag and not installation71.TAG.fullmatch(tag):
                field.setFocus()
                return status.setText("Version incorrecte · "+compact(r["name"],24))
            edits.append(patch(r,"local",tag))
        if paths:
            win.cfg.setdefault("installations",{}).update(paths)
            win.save()
            win.client.recheck.set()
            win.client.wake.set()
        box.accept()
        if edits:win.send(*edits)
        elif paths:win.say("Comparaison des fichiers demandée.")
    h.addWidget(button("Confirmer les versions",apply,"check","main"))
    v.addWidget(bar)
    box.open()
    return box
