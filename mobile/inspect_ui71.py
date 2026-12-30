"""Dossiers de téléchargement privés, préférences et versions synchronisées."""
from pathlib import Path
from PySide6.QtWidgets import QFileDialog,QMessageBox,QCheckBox
from art65 import button,line,text,Card,NumberField,INK,DIM,COLORS
from translation72 import notice
from desktop65 import scroll,compact
from suivi73 import valid_version,version_field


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
            return win.say("Destination par défaut rétablie. Les anciens dossiers restent en place.","green")
    folder=QFileDialog.getExistingDirectory(win,"Dossier de téléchargement","",
        QFileDialog.ShowDirsOnly|QFileDialog.DontResolveSymlinks)
    if not folder:return
    key=uuid.uuid4().hex
    places=win.cfg.setdefault("locations71",{})
    try:
        base=windows.archive.safe_path(Path(folder))
        win.rt.check_directory(base)
        places[key]=str(base/"ReleaseTracker")
        dest=win.client.agent.download_root(key)
        if dest.exists() and not dest.is_dir():raise ValueError()
    except (OSError,ValueError,KeyError):
        places.pop(key,None)
        return win.say("Choisis un dossier local distinct de Release Tracker.","orange")
    if QMessageBox.question(win,"Destination locale","Utiliser le sous-dossier ReleaseTracker pour les prochains transferts ?",
            QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
        places.pop(key,None)
        return
    chosen[name]=key
    win.save()
    win.say("Destination enregistrée uniquement sur ce PC.","green")


def options(win,row,archive=False):
    from desk71 import patch
    r=row[3]["source"]
    if archive:return win.download_preferences(r,wait=True)
    box,v=win.dialog("Notifications • "+win.alias(row[0]),490)
    def option(label,value):
        c=QCheckBox(label)
        c.setChecked(value)
        v.addWidget(c)
        return c
    alerts=option("Recevoir les alertes de publication",not r.get("mute"))
    confirm=option("Confirmer les transferts sur l’iPhone",r.get("transferAlert",win.data["prefs"].get("confirmTransfer",True)) is not False)
    v.addWidget(text("ⓘ  Pour choisir les notes en français ou en langue d’origine, ouvre « Traduction et résumés » dans la fiche du dépôt.",12,COLORS["blue"],wrap=True))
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
    changes=[]
    schedule=[h.value() for h in hours]
    if schedule[0]==schedule[1]:schedule=None
    if schedule!=r.get("silentHours"):changes.append(patch(r,"silentHours",schedule))
    for field,value,initial in (("mute",not alerts.isChecked(),False),("transferAlert",confirm.isChecked(),win.data["prefs"].get("confirmTransfer",True))):
        if r.get(field,initial)!=value:changes.append(patch(r,field,value))
    win.send(*changes)


def review_all(win):
    """Saisie groupée. Les valeurs restent intactes jusqu’à confirmation."""
    from desk71 import patch
    box,v=win.dialog("Versions des dépôts",820)
    box.resize(820,min(710,win.height()))
    fields=[]
    status=text("",13,DIM,wrap=True)
    notice(status,"Corrige une version installée en choisissant une publication ou en saisissant sa référence.","blue")
    v.addWidget(status)
    body,items=line(False,8,(2,2,10,10))
    listing=scroll(body)
    listing.setMinimumHeight(134)
    v.addWidget(listing,1)
    for row in sorted([x for x in win.rows if x[2]],key=lambda x:win.alias(x[0]).casefold()):
        r=row[3]["source"]
        card=Card(pad=11)
        narrow=win.screen().availableGeometry().width()<580
        bar,h=line(True,8)
        h.addWidget(win.avatar(row[0],32))
        info,col=line(False,4)
        col.addWidget(text(win.alias(row[0]),14,INK,True,elide=True))
        col.addWidget(text("Téléchargée · "+(r.get("downloaded") or "—"),12,DIM,elide=True))
        summary=r["summary"]
        tag=summary.get("tag")
        stable=summary.get("installedPreview") and tag==summary.get("stable")
        remote=("Dernière stable · " if stable else "Disponible · ")+tag if tag else summary["status"]
        col.addWidget(text(remote,12,DIM,elide=True))
        h.addWidget(info,1)
        if narrow:
            card.col.addWidget(bar)
            bar,h=line(True,8)
        field=version_field(r)
        field.setAccessibleName("Version installée · "+win.alias(row[0]))
        preview=summary.get("installedPreview")
        h.addWidget(text("Préversion installée" if preview else "Installée",13,COLORS["purple"] if preview else DIM))
        h.addWidget(field,1)
        card.col.addWidget(bar)
        items.addWidget(card)
        fields.append((r,field))
    items.addStretch()
    if not fields:notice(status,"Aucun dépôt suivi.","gray")
    bar,h=line(True)
    h.addWidget(button("Annuler",box.reject))
    h.addStretch()
    def apply():
        edits=[]
        for r,field in fields:
            tag=field.currentText().strip() or None
            if tag==r.get("local"):continue
            if not valid_version(r,tag):
                field.setFocus()
                listing.ensureWidgetVisible(field)
                return notice(status,"Version incorrecte · "+compact(r["name"],24),"red")
            edits.append(patch(r,"local",tag))
        box.accept()
        if edits:win.send(*edits)
    confirm=button("Confirmer les versions",apply,"check","main")
    confirm.setEnabled(bool(fields))
    h.addWidget(confirm)
    v.addWidget(bar)
    box.open()
    return box
