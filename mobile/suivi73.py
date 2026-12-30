"""Suivi des versions et des téléchargements commun aux fiches et aux réglages Qt."""
from datetime import datetime
import re
import unicodedata
from PySide6.QtWidgets import QMenu
from art65 import ComboBox,Card,button,text,line,icon,badge,DIM,INK,COLORS
from desktop65 import scroll,application
from model65 import status
import translation72


TYPES={"unknown":"Non classé","mod":"Mod","windows":"Logiciel Windows","extension":"Extension de navigateur",
       "tools":"Scripts et outils","other":"Autre","watch":"Surveillance uniquement"}
ROLES={"primary":"Fichier principal","required":"Complément obligatoire","optional":"Facultatif",
       "variant":"Autre variante","ignore":"Ignorer"}


def choices(r):
    return list(dict.fromkeys([r.get("local") or "",r.get("downloaded") or ""]+
                              [p["tag"] for p in r["releases"]]+[""]))


def valid_text(value):
    return (not re.search("github_pat_|gh[pousr]_",value,re.I)
            and all(c.isalpha() or unicodedata.category(c).startswith("M") or c in "0123456789 ._+-"
                    for c in value))


def valid_version(r,tag):
    if not tag:return True
    if any(tag==p["tag"] for p in r["releases"]):return not re.search("github_pat_|gh[pousr]_",tag,re.I)
    return len(tag)<=90 and (tag[0].isalpha() or tag[0] in "0123456789") and valid_text(tag)


def version_field(r):
    field=ComboBox()
    field.setAccessibleName("Version installée")
    field.setEditable(True)
    field.addItems(choices(r))
    field.setInsertPolicy(ComboBox.NoInsert)
    field.lineEdit().setPlaceholderText("Non renseignée")
    field.setCurrentText(r.get("local") or "")
    field.setSizeAdjustPolicy(ComboBox.AdjustToMinimumContentsLengthWithIcon)
    field.setMinimumContentsLength(12)
    return field


def assets(r):
    return next((p for p in r["releases"] if p["tag"]==r["summary"].get("tag")
                 and p.get("archives") and not any(p.get(key) for key in ("missing","withdrawn","labOnly","ambiguousAssets"))),None)


def selection(win,r,release):
    from desk71 import action
    box,v=win.dialog("Fichiers à télécharger",650)
    v.addWidget(text("Choisis un fichier principal et ses éventuels compléments obligatoires. Les autres fichiers restent accessibles manuellement.",13,DIM,wrap=True))
    saved=r.get("assetPolicy") or {}
    roles={i["file"]:i["role"] for i in saved.get("items",[])}
    choices=[]
    for a in release["archives"]:
        name=a["file"]
        row,h=line(True)
        field=ComboBox()
        field.setAccessibleName("Rôle de "+name)
        for k,label in ROLES.items():field.addItem(label,k)
        field.setCurrentIndex(max(0,field.findData(roles.get(name,"ignore"))))
        h.addWidget(text(name,13,elide=True),1)
        h.addWidget(field)
        choices.append((name,field))
        v.addWidget(row)
    warning=text("",13,COLORS["orange"],wrap=True)
    warning.hide()
    v.addWidget(warning)
    def accept(reset=False):
        items=[dict(file=name,role=field.currentData()) for name,field in choices]
        if not reset and sum(i["role"]=="primary" for i in items)!=1:
            translation72.notice(warning,"Sélectionne un seul fichier principal.","orange")
            warning.show()
            return
        if not reset and sum(i["role"]=="required" for i in items)>=50:
            translation72.notice(warning,"Choisis jusqu’à 49 compléments obligatoires.","orange")
            warning.show()
            return
        box.accept()
        win.send(action("asset-policy",r["id"],None if reset else dict(tag=release["tag"],items=items)))
    row,h=line(True)
    if saved:h.addWidget(button("Effacer le choix",lambda:accept(True)))
    h.addStretch()
    h.addWidget(button("Annuler",box.reject))
    h.addWidget(button("Mémoriser le choix",accept,"check","main"))
    v.addWidget(row)
    box.open()
    return box


class Suivi:
    def context(self,pos):
        i=self.tree.rowAt(pos.y())
        if i<0:return
        row=self.visible[i]
        name,star,active,_=row
        menu=QMenu(self)
        url="https://github.com/"+name
        for key,label,fn in [
            ("repos","Voir les versions",lambda:self.detail(row)),
            ("down","Télécharger",lambda:self.queue_rows([row])),
            ("open","Ouvrir sur GitHub",lambda:self.open_url(url)),
            ("copy","Copier le lien",lambda:application().clipboard().setText(url)),
            ("star","Retirer des favoris" if star else "Ajouter aux favoris",lambda:self.edit([row],"star2")),
            ("tag","Nom et catégorie",lambda:self.customize(row)),
            ("settings","Options de téléchargement",lambda:self.download_preferences(row[3]["source"])),
            ("folder","Dossier des téléchargements",lambda:self.download_directory(row)),
            ("bell","Notifications",lambda:self.rules(row)),
            ("pause","Suspendre le suivi" if active else "Réactiver le suivi",lambda:self.edit([row],"remove1" if active else "restore1"))]:
            if key=="down" and not self.download_options(row):continue
            menu.addAction(icon(key),label,fn)
        menu.exec(self.tree.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def download_directory(self,row):
        from inspect_ui71 import downloads
        downloads(self,row)

    def version_panel(self,row,box,v,set_value):
        r=row[3]["source"]
        summary=r["summary"]
        top,h=line(True)
        h.addWidget(self.avatar(r["repo"],30))
        h.addWidget(text(r["repo"],13,DIM,elide=True),1)
        if r.get("category"):h.addWidget(text(r["category"],13,self.accent,elide=True),1)
        message,color=status(self.rt,row)
        h.addWidget(badge(message,COLORS[color]))
        v.addWidget(top)
        versions,h=line(True,9)
        remote=summary.get("tag")
        installed_preview=summary.get("installedPreview")
        stable=installed_preview and remote and remote==summary.get("stable")
        beta=remote and remote==summary.get("beta")
        remote_title="Dernière stable" if stable else "Dernière préversion" if beta else "Disponible"
        for title,tag,color in (("Installée",r.get("local"),COLORS["purple"] if installed_preview else INK),
                                ("Téléchargée",r.get("downloaded"),INK),
                                (remote_title,remote,COLORS["purple"] if beta else self.accent)):
            card=Card(pad=13,gap=5)
            card.col.addWidget(text(title,12,DIM))
            label=text(tag or "—",17,color,True,elide=True)
            label.setAccessibleName(title)
            label.setToolTip(tag or "Non renseignée")
            card.col.addWidget(label)
            h.addWidget(card,1)
        v.addWidget(versions)
        origin=("Version déclarée après téléchargement" if r.get("localOrigin")=="download"
                else "Version renseignée" if r.get("local") else "Version installée non renseignée")
        v.addWidget(text(origin,12,DIM,wrap=True))
        def modify():
            form,layout=self.dialog("Version installée",470)
            layout.addWidget(text("Choisis une version ou saisis une référence personnalisée. Vide le champ pour effacer la déclaration.",13,DIM,wrap=True))
            field=version_field(r)
            layout.addWidget(field)
            feedback=text("",12,COLORS["orange"],wrap=True)
            feedback.hide()
            layout.addWidget(feedback)
            def save():
                value=field.currentText().strip() or None
                if not valid_version(r,value):
                    translation72.notice(feedback,"Utilise au plus 90 caractères, des lettres, chiffres, espaces, points, tirets, + ou _.","orange")
                    feedback.show()
                    field.setFocus()
                    return
                form.accept()
                if value!=r.get("local"):set_value("local",value)
            bar,b=line(True)
            b.addWidget(button("Effacer",field.clearEditText))
            b.addStretch()
            b.addWidget(button("Annuler",form.reject))
            b.addWidget(button("Enregistrer",save,"check","main"))
            layout.addWidget(bar)
            form.open()
        bar,h=line(self.screen().availableGeometry().width()>=570)
        h.addWidget(button("Modifier la version",modify,"repos"))
        h.addWidget(button("Nom et catégorie",lambda:self.customize(row),"tag"))
        h.addWidget(button("Téléchargements",lambda:self.download_preferences(r),"down"))
        v.addWidget(bar)
        bar,h=line(True)
        h.addWidget(button("Notifications",lambda:self.rules(row),"bell"))
        h.addWidget(button(translation72.TITLE,lambda:translation72.Preferences(self,r),"repos"))
        h.addStretch()
        v.addWidget(bar)
        v.addWidget(text("Publications",16,INK,True))

    def download_preferences(self,r=None,*,wait=False):
        from desk71 import action,patch
        prefs=self.data.get("prefs",{})
        raw=(r or prefs).get("downloads73") or {}
        target=r["id"] if r else "global"
        box,v=self.dialog("Options de téléchargement",600)
        fields={}
        common={}
        def add(key,label,values,selected,original,group=fields):
            row,h=line(True)
            field=ComboBox()
            field.setAccessibleName(label)
            field.setMinimumWidth(192)
            for title,val in values:field.addItem(title,val)
            field.setCurrentIndex(next((i for i in range(field.count()) if field.itemData(i)==selected),0))
            h.addWidget(text(label,13,INK,wrap=True),1)
            h.addWidget(field)
            v.addWidget(row)
            group[key]=(field,original,field.currentData())
            return field
        inherit=[("Réglage global",None)] if r else []
        if r:
            v.addWidget(text(r["repo"],14,self.accent,True,elide=True))
            kind=add("repoType","Type de dépôt",[(v,k) for k,v in TYPES.items()],r.get("repoType","unknown"),r.get("repoType"),common)
            add("followBeta","Suivre les préversions",[("Oui",True),("Non",False)],r.get("followBeta",True),r.get("followBeta"),common)
            add("zipOnly","Traitement des archives",inherit+[("Archive seule",True),("Extraire",False)],r.get("zipOnly"),r.get("zipOnly"),common)
        for key,label,default in (
            ("autoDownload","Télécharger les nouveautés",False),
            ("allowBeta","Télécharger aussi les préversions",False),
            ("openFolder","Ouvrir le dossier après téléchargement",True),
            ("deleteZip","Supprimer l’archive après extraction",not prefs.get("keepZip")),
            ("keepOld","Garder les anciennes versions sur place",True)):
            add(key,label,inherit+[("Oui",True),("Non",False)],raw.get(key,None if r else default),raw.get(key))
        cleanup=[("Conserver",0),("Après 15 min",0.25),("Après 48 h",48)]
        if raw.get("cleanupHours") and raw["cleanupHours"] not in (0.25,48):
            cleanup.append(("Après "+str(raw["cleanupHours"])+" h",raw["cleanupHours"]))
        clean=add("cleanupHours","Nettoyage des dossiers temporaires",inherit+cleanup,
                  raw.get("cleanupHours",None if r else 0),raw.get("cleanupHours"))
        helptext=text("À 15 min, Windows envoie les dossiers temporaires à la Corbeille, même vides. Les dossiers modifiés nécessitent une autorisation dans les paramètres Windows. Les extensions et dossiers personnalisés restent exclus.",12,DIM,wrap=True)
        v.addWidget(helptext)
        v.addWidget(text("Le suivi indique la version comme installée après vérification d’un fichier direct ou extraction complète. Une archive seule ne change pas cette version. L’installation reste manuelle.",12,DIM,wrap=True))
        if r:
            publication=assets(r)
            if publication:
                choice=button("Choisir les fichiers de la publication",lambda:selection(self,r,publication),"box")
                v.addWidget(choice)
            row=next((x for x in self.rows if x[3]["source"]["id"]==r["id"]),None)
            if row:
                folder=button("Dossier des téléchargements",lambda:self.download_directory(row),"folder")
                folder.setEnabled(not self.client.preview)
                v.addWidget(folder)
            def state():
                mode=kind.currentData()
                for field,_,_ in fields.values():field.setEnabled(mode!="watch")
                clean.setEnabled(mode in ("mod","unknown") and not (r.get("browserExtension72")
                    or r.get("repoTypeConflict") or r.get("downloadOnly") or r.get("approved") is False))
                common["zipOnly"][0].setEnabled(mode!="watch")
                if publication:choice.setEnabled(mode!="watch")
                if row:folder.setEnabled(mode!="watch" and not self.client.preview)
            kind.currentIndexChanged.connect(state)
            state()
        def save():
            changes=[]
            for key,(field,_,initial) in common.items():
                if field.isEnabled() and field.currentData()!=initial:changes.append(patch(r,key,field.currentData()))
            for key,(field,before,initial) in fields.items():
                if not field.isEnabled() or field.currentData()==initial:continue
                changes.append(action("download-pref",target,dict(field=key,before=before,next=field.currentData())))
            box.accept()
            if changes:self.send(*changes)
        bar,h=line(True)
        h.addStretch()
        h.addWidget(button("Annuler",box.reject))
        h.addWidget(button("Enregistrer",save,"check","main"))
        v.addWidget(bar)
        if wait:box.exec()
        else:box.open()
        return box

    def retention(self):
        def display(data):
            box,v=self.dialog("Conservation des téléchargements",680)
            v.addWidget(text("Les versions et l’historique restent disponibles après le passage à la Corbeille. Un dossier occupé sera vérifié à nouveau après sa fermeture.",13,DIM,wrap=True))
            if not data["jobs"]:v.addWidget(text("Aucun téléchargement géré dans ce profil.",14))
            for job in data["jobs"]:
                card=Card(pad=12)
                card.col.addWidget(text(job["name"],14,INK,True,elide=True))
                when=job["deadline"]
                if job["recycled"]:
                    detail="Corbeille · "+datetime.fromtimestamp(job["recycled"]/1000).strftime("%d/%m/%Y à %H:%M")
                elif job["pinned"]:detail="Toujours conserver"
                elif when:detail="Contrôle prévu le "+datetime.fromtimestamp(when/1000).strftime("%d/%m à %H:%M")
                else:detail="Aucun nettoyage programmé"
                row,h=line(True)
                h.addWidget(text(detail,13,DIM,wrap=True),1)
                if not job["recycled"]:
                    def apply(op,jid=job["id"]):
                        box.accept()
                        request(op,jid)
                    if when:h.addWidget(button("Reporter de 24 h",lambda a=apply:a("snooze"),"time"))
                    pin=job["pinned"]
                    h.addWidget(button("Rétablir la règle" if pin else "Toujours conserver",
                                       lambda a=apply,p=pin:a("unpin" if p else "pin"),"shield"))
                card.col.addWidget(row)
                v.addWidget(card)
            v.addWidget(button("Fermer",box.accept))
            box.open()
        def request(op,jid=None):
            self.submit("retention",lambda:self.client.retention(op,jid),display)
        if self.client.preview:return self.say("Les fichiers de ce PC restent protégés dans l’aperçu.")
        request("cleanup-list")

    def backups(self):
        body,area=line(False,12,(2,2,10,10))
        self.canvas.addWidget(scroll(body),1)
        card=Card()
        card.col.addWidget(text("Préférences de Windows",16,INK,True))
        card.col.addWidget(text("Les identifiants, les chemins et les dossiers personnels sont exclus du fichier JSON.",13,DIM,wrap=True))
        bar,h=line(True)
        for val,label in ((True,"Exporter les préférences"),(False,"Importer les préférences")):
            b=button(label,lambda v=val:self.transfer_preferences(v),"repos")
            b.setEnabled(not self.client.preview)
            h.addWidget(b)
        card.col.addWidget(bar)
        area.addWidget(card)
        card=Card()
        card.col.addWidget(text("Historique",16,INK,True))
        card.col.addWidget(text("Choisis une période ou les dépôts à inclure dans la copie chiffrée avec ton compte Windows.",13,DIM,wrap=True))
        card.col.addWidget(button("Ouvrir l’historique",lambda:self.navigate(5),"time"))
        area.addWidget(card)
        area.addStretch()
