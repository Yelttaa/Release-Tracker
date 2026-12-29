"""Vues Windows des opérations réservées au PC. Aucun chemin n'est synchronisé."""
import time
from datetime import datetime
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QFileDialog, QInputDialog
from art65 import button, ComboBox, line, text, Card, COLORS, DIM, INK
from desktop65 import fill


TYPES={"unknown":"À confirmer","mod":"Mod LMB","extension":"Extension de navigateur",
       "windows":"Logiciel Windows","tools":"Scripts et outils","other":"Autre","watch":"Surveillance uniquement"}
ROLES={"primary":"Principal","required":"Obligatoire","optional":"Facultatif",
       "variant":"Variante exclusive","ignore":"Ignorer"}
DETECTIONS={"verified":"Empreinte vérifiée","declared":"Déclarée","probable":"À confirmer",
            "partial":"Partielle","conflict":"Conflit","unknown":"Inconnue"}


def type_name(r):
    if r.get("browserExtension72"):return TYPES["extension"]
    return TYPES.get(r.get("repoType"),TYPES["unknown"])


def file_choice(r):
    return next((p for p in r.get("releases",[]) if p.get("tag")==r["summary"].get("tag")
                 and p.get("archives") and not p.get("withdrawn")),None)


def auto_status(r,record,options,zip_only=False):
    """Un mode actif n'est pas une preuve d'éligibilité de la prochaine mise à jour."""
    from modui72 import ERRORS
    active=options.get("smartInstall") is True
    target=next((p for p in r.get("releases",[]) if not (p.get("missing") or p.get("withdrawn")
                 or p.get("labOnly") or p.get("tag")==r.get("ignore")) and
                 (not (p.get("prerelease") or p.get("beta")) or
                  options.get("allowBeta") and r.get("followBeta") is not False)),None)
    issue=r.get("smartIssue") or {}
    plan=record.get("plan") or {}
    reason=""
    if r.get("repoTypeConflict") or r.get("browserExtension72"):
        reason="Type de dépôt à vérifier. Les extensions restent hors du jeu."
    elif r.get("approved") is False or r.get("downloadOnly"):
        reason="Windows doit vérifier la source avant toute installation."
    elif options["method"] in ("manual","script","download"):
        reason="La méthode choisie exclut l’installation automatique."
    elif active and options.get("modeLimit73")=="manual":
        reason="Mode manuel. Seul le téléchargement est autorisé."
    elif active and options.get("modeLimit73")=="assisted":
        reason="Mode assisté. La copie nécessite une intervention sur le PC."
    elif not target:
        reason="Aucune publication compatible."
    elif zip_only and any((a.get("file") or "").lower().endswith((".zip",".rar",".7z"))
                          for a in target.get("archives") or [target]):
        reason="Le réglage de téléchargement conserve l’archive sans l’extraire."
    elif active and issue.get("release") and issue["release"]==target.get("id") and issue.get("tag")==target.get("tag"):
        reason=ERRORS.get(issue.get("reason"),"Vérifie le plan sur ce PC.")
    elif plan.get("conflicts") or record.get("conflicts"):
        reason=ERRORS["conflict"]
    elif record.get("scripts") or plan.get("scripts"):
        reason=ERRORS["script"]
    elif record.get("smartEligible") is False or record.get("state") in (
            "error","conflict","changed","manual","reinstall","ambiguous","partial","probable"):
        reason=ERRORS.get(record.get("reason"),"Vérifie le plan sur ce PC.")
    elif not (target.get("archives") or target.get("file")):
        reason="Aucun fichier compatible dans cette publication."
    available=not reason and record.get("smartEligible") is True and target.get("tag")==record.get("tag")
    return ("Indisponible" if reason else "Disponible" if available else "À vérifier par le PC",
            "Désactivé" if not active else "En attente" if reason else "Activé",reason)


def last_install(r,record):
    last=record.get("lastInstall73") or {}
    stamp=last.get("at") or r.get("lastInstalledAt")
    if type(stamp) not in (int,float) or not stamp>0:return "Non renseignée"
    try:date=datetime.fromtimestamp(stamp/1000).strftime("%d/%m/%Y à %H:%M")
    except (ValueError,OSError,OverflowError):return "Non renseignée"
    return date+("   ·   "+str(last["tag"]) if last.get("tag") else "")


def advice_text(advice,record=None):
    """Traduire uniquement les codes connus. Un avis ne devient jamais une règle de copie."""
    targets={"plugins":"bin/plugins","mods":"mods","scripts":"bin/scripts",
             "preserve":"Conserver","manual":"Vérifier manuellement"}
    reasons={"guide":"instructions du guide","structure":"arborescence de l’archive",
             "type":"type de fichier","preserve":"données à préserver","installer":"installateur requis",
             "ambiguity":"destination ambiguë","dependency":"dépendance à vérifier","conflict":"conflit signalé"}
    if not isinstance(advice,list) or not 1<=len(advice)<=8:return ""
    groups=[]
    if record and record.get("files"):
        from local72 import abstract_plan
        summary=abstract_plan(record)
        if not summary or len(summary["groups"])!=len(advice):return ""
        groups=summary["groups"]
    kinds={"config":"Configuration","data":"Données","installer":"Installateur","resource":"Ressources",
           "unknown":"Autres fichiers"}
    places={"root":"racine","nested":"sous-dossier"}
    rows=[]
    for i,a in enumerate(advice):
        if (not isinstance(a,dict) or set(a)!={"id","target","reason"} or type(a["id"]) is not int
                or a["id"]!=i or not isinstance(a["target"],str) or a["target"] not in targets
                or not isinstance(a["reason"],str) or a["reason"] not in reasons):return ""
        source=f"Groupe {i+1}"
        if groups:
            kind,folder=groups[i]["kind"],groups[i]["structure"]
            source=f"{kinds.get(kind,kind.upper())} ({places.get(folder,folder)})"
        rows.append(f"{source}   →   {targets[a['target']]}   ·   {reasons[a['reason']]}")
    return "\n".join(rows)


class Operations:
    def type_field(self,r,layout):
        row,h=line(True)
        h.addWidget(text("Type de dépôt",14,INK,True),1)
        if r.get("repoType") not in (None,"unknown"):
            h.addWidget(text("Manuel" if r.get("repoTypeManual") else "Détecté",12,DIM))
        field=ComboBox()
        field.setAccessibleName("Type de dépôt")
        for code,title in TYPES.items():field.addItem(title,code)
        field.setCurrentIndex(max(0,field.findData(r.get("repoType"))))
        def choose(index):
            code=field.itemData(index)
            if code==r.get("repoType"):return
            self.win.send(dict(kind="change",target=r["id"],value=dict(field="repoType",
                            before=r.get("repoType"),next=code)))
        field.activated.connect(choose)
        h.addWidget(field)
        layout.addWidget(row)
        if r.get("repoType")!="watch" and file_choice(r):
            layout.addWidget(button("Choisir les fichiers de la publication",lambda:self.assets(r),"box"))

    def assets(self,r):
        from modui72 import toolbar
        from local72 import selection
        publication=file_choice(r)
        if not publication:return
        box,v=self.win.dialog("Fichiers de la publication",740)
        v.addWidget(text("Choisis un seul fichier principal. Seuls le principal et les compléments obligatoires sont téléchargés automatiquement. Toute nouvelle variante suspend le choix.",13,DIM,wrap=True))
        items=[]
        saved=r.get("assetPolicy") or {}
        policy={i["file"]:i["role"] for i in saved.get("items",[])}
        try:resolved=selection(r,publication)
        except (ValueError,KeyError):resolved=None
        if resolved and resolved["ready"] and saved.get("tag")!=publication["tag"]:
            for name in resolved["selected"]:policy[name]="primary" if name==resolved["selected"][-1] else "required"
        for a in publication["archives"]:
            row,h=line(True)
            name=a["file"]
            h.addWidget(text(name,13,elide=True),1)
            role=ComboBox()
            role.setAccessibleName("Rôle de "+name)
            for k,label in ROLES.items():role.addItem(label,k)
            role.setCurrentIndex(role.findData(policy.get(name,"ignore")))
            h.addWidget(role)
            items.append((name,role))
            v.addWidget(row)
        feedback=text("",13,COLORS["orange"],wrap=True)
        v.addWidget(feedback)
        def save():
            choices=[dict(file=f,role=c.currentData()) for f,c in items]
            if sum(c["role"]=="primary" for c in choices)!=1:
                feedback.setText("Sélectionne un seul fichier principal.")
                return
            self.win.send(dict(kind="asset-policy",target=r["id"],value=dict(tag=publication["tag"],items=choices)))
            box.accept()
        toolbar(v,button("Annuler",box.reject),button("Mémoriser le choix",save,"check","main"))
        box.open()

    def scan_dialog(self):
        from modui72 import toolbar
        box,v=self.win.dialog("Analyser mon installation",610)
        v.addWidget(text("Lecture seule des trois dossiers de la racine LMB. Les empreintes et les chemins restent sur ce PC. Aucun fichier ne sera lancé ou déplacé.",14,wrap=True))
        v.addWidget(text(self.local.get("root") or "Sélectionne une racine dans les paramètres.",13,DIM,elide=True))
        if self.local.get("rootVersion"):
            v.addWidget(text("Version LMB détectée   ·   "+self.local["rootVersion"],13,self.win.accent,elide=True))
        def start(full):
            box.accept()
            self.win.say("Inventaire des fichiers en cours…")
            self.request("scan",done=self.scan_view,full=full)
        toolbar(v,button("Analyse complète",lambda:start(True),"find"),
                button("Analyse rapide",lambda:start(False),"update","main"))
        v.addWidget(button("Annuler",box.reject))
        box.open()

    def scan_view(self,report):
        from modui72 import confirm,toolbar,columns
        self.win.toast.hide()
        box,v=self.win.dialog("Résultat de l’analyse",845)
        v.addWidget(text(f"{len(report['files'])} fichiers    ·    {report['hashed']} empreintes calculées    ·    {report['cached']} en cache    ·    {report['skipped']} ignorés",14,self.win.accent,True,wrap=True))
        v.addWidget(text("Seules les correspondances exactes et uniques sont sélectionnables. Une adoption crée une sauvegarde et ne vaut pas accord pour les prochaines mises à jour.",13,DIM,wrap=True))
        choices=[]
        for r in self.repos():
            if r.get("repoType")!="mod":continue
            match=report["matches"].get(r["repo"].lower(),{})
            row,h=line(True,8)
            cb=QCheckBox()
            cb.setAccessibleName("Adopter "+r["name"])
            cb.setEnabled(bool(match.get("adoptable")))
            h.addWidget(cb)
            h.addWidget(text(r["name"],14,INK,True,elide=True),1)
            state=match.get("state","unknown")
            h.addWidget(text(DETECTIONS[state],13,COLORS["green"] if state=="verified" else DIM))
            h.addWidget(text(match.get("tag") or "—",13,elide=True),1)
            def examine(r=r,m=match):
                lines=[m.get("reason","Aucune preuve suffisante."),*m.get("files",())]
                if m.get("ambiguous"):lines.extend(["Versions possibles",*m["ambiguous"]])
                if m.get("missing"):lines.extend(["Composants absents",*m["missing"]])
                self.read(r["name"],"\n".join(lines))
            h.addWidget(button("Examiner",examine,"find"))
            v.addWidget(row)
            if cb.isEnabled():choices.append((r,cb))
        def inventory():
            panel,col=self.win.dialog("Inventaire local",880)
            t=columns(["Chemin relatif","Rôle","Version","Taille"])
            t.setMinimumHeight(285)
            for i,f in enumerate(report["files"]):
                role="Partagé" if f["shared"] else "Ancien possible" if f["obsolete"] else (
                    {"config":"Réglages","progress":"Progression","module":"Module","personal":"Personnel",
                     "resource":"Ressource","dependency":"Dépendance","script":"Script","save":"Sauvegarde"}.get(f["role"],
                    "Inconnu" if f["unknown"] else "Fichier"))
                fill(t,i,[f["path"],role,f.get("version") or "—",str(f["size"])+" o"])
                t.item(i,0).setToolTip(f["path"]+"\nSHA-256  "+f["sha256"]+"\n"+"\n".join(f["owners"]+f["candidates"]))
            col.addWidget(t)
            col.addWidget(button("Fermer",panel.reject))
            panel.open()
        if choices:
            def adopt():
                selected=[r for r,c in choices if c.isChecked()]
                if not selected:return
                def agree():
                    box.accept()
                    self.request("adopt",ids=[r["id"] for r in selected],
                                 done=lambda d:self.win.say(f"Installations adoptées et sauvegardées · {d['count']}"))
                confirm(self.win,"Valider les correspondances ?","\n".join(r["name"] for r in selected),
                        "Sauvegarder et adopter",agree)
            accept=button("Adopter cette installation" if len(choices)==1 else "Adopter la sélection",adopt,"check","main")
            def update():accept.setEnabled(any(c.isChecked() for _,c in choices))
            for _,cb in choices:cb.toggled.connect(update)
            update()
            def select_all():
                for _,cb in choices:cb.setChecked(True)
            toolbar(v,button("Sélectionner les certitudes",select_all),accept)
        toolbar(v,button("Fermer",box.reject),button("Examiner les fichiers",inventory,"folder"))
        box.open()

    def retention(self):
        def display(data):
            box,v=self.win.dialog("Conservation des téléchargements",790)
            v.addWidget(text("Une source temporaire doit avoir servi à une installation vérifiée. Le déplacement dans la Corbeille exige un dernier contrôle d’intégrité.",13,DIM,wrap=True))
            if not data["jobs"]:v.addWidget(text("Aucun téléchargement géré dans ce profil.",14))
            for job in data["jobs"]:
                card=Card(pad=12)
                card.col.addWidget(text(job["name"],14,INK,True,elide=True))
                when=job["deadline"]
                if job["recycled"]:
                    detail="Corbeille · "+datetime.fromtimestamp(job["recycled"]/1000).strftime("%d/%m/%Y à %H:%M")
                elif job["pinned"]:detail="Toujours conserver"
                elif when:
                    minutes=max(0,int((when-time.time()*1000)/60000))
                    detail=f"Prochain contrôle dans {minutes//60} h {minutes%60:02d} min"
                else:detail="Protégé · aucun nettoyage programmé"
                row,h=line(True)
                h.addWidget(text(detail,13,DIM,wrap=True),1)
                if not job["recycled"]:
                    def apply(op,jid=job["id"]):
                        box.accept()
                        self.request(op,jid=jid,done=display)
                    if when:h.addWidget(button("Reporter de 24 h",lambda a=apply:a("snooze"),"time"))
                    pin=job["pinned"]
                    h.addWidget(button("Rétablir la règle" if pin else "Toujours conserver",
                                       lambda a=apply,p=pin:a("unpin" if p else "pin"),"shield"))
                card.col.addWidget(row)
                v.addWidget(card)
            v.addWidget(button("Fermer",box.accept))
            box.open()
        self.request("cleanup-list",done=display)

    def external_view(self,r,record):
        from modui72 import confirm,toolbar
        rid=r["id"]
        win=self.win
        box,v=win.dialog(type_name(r)+"  ·  "+r["name"],710)
        kind=r.get("repoType")
        self.type_field(r,v)
        if r.get("browserExtension72") and kind!="extension":
            v.addWidget(text("Une extension de navigateur a été détectée. Confirme son type avant toute copie. Elle ne sera jamais installée dans le jeu.",14,DIM,wrap=True))
            v.addWidget(button("Fermer",box.reject))
            box.open()
            return
        if kind in (None,"unknown","watch"):
            v.addWidget(text("Surveillance et alertes uniquement." if kind=="watch" else
                "Type à confirmer. Seul le téléchargement est disponible.",14,DIM,wrap=True))
            v.addWidget(button("Fermer",box.reject))
            box.open()
            return
        extension=kind=="extension"
        v.addWidget(text("Dossier permanent indépendant",16,win.accent,True))
        v.addWidget(text(record.get("external") or "Aucun dossier associé",13,wrap=True))
        if extension:
            v.addWidget(text("Cette extension reste hors du jeu. Son dossier permanent est exclu du nettoyage automatique.",13,DIM,wrap=True))
        v.addWidget(text("Choisis un dossier réservé à ce projet. Une sauvegarde précède chaque remplacement. Aucune exécution automatique."+
                         (" Les nouveaux accès sont présentés avant validation. Recharge ensuite l’extension dans ton navigateur." if extension else ""),13,DIM,wrap=True))
        def run(op,**params):
            box.accept()
            self.request(op,rid,lambda _:self.show(rid),**params)
        proposed=record.get("suggestedExternal")
        if extension and proposed and not record.get("external"):
            v.addWidget(text("Dossier détecté sur ce PC",14,INK,True))
            v.addWidget(text(proposed,13,win.accent,elide=True))
            v.addWidget(button("Utiliser le dossier détecté",lambda:confirm(win,"Associer ce dossier ?",
                proposed+"\n\nSeule l’association sera enregistrée. Aucun fichier ne sera copié.",
                "Associer",lambda:run("external-root",path=proposed)),"folder"))
        def choose():
            if win.client.preview:return run("external-root")
            parent=QFileDialog.getExistingDirectory(win,"Dossier permanent réservé au projet","",
                                                  options=QFileDialog.DontResolveSymlinks)
            if parent:
                confirm(win,"Associer ce dossier ?",parent+"\nAucun fichier ne sera déplacé.",
                        "Associer",lambda:run("external-root",path=parent))
        v.addWidget(button("Choisir un dossier",choose,"folder"))
        def preview(plan):
            rows=[f"Version proposée   ·   {plan['version']}",plan["destination"]]
            if plan.get("migrateFrom"):
                rows.extend(["Ancienne copie conservée",plan["migrateFrom"]])
            for k,label in (("addedPermissions","Nouvelles permissions"),("addedHosts","Nouveaux domaines"),
                            ("removedPermissions","Permissions retirées"),("removedHosts","Domaines retirés"),
                            ("conflicts","Conflits")):
                if plan.get(k):rows.extend(["\n"+label,*map(str,plan[k])])
            rows.append("\nFichiers")
            for f in plan["files"]:
                action={"copy":"Ajouter","replace":"Remplacer","same":"Identique","keep":"Préserver",
                        "remove":"Retirer","conflict":"Conflit","adopt":"Adopter"}.get(f["action"],"Examiner")
                rows.append(action+"  ·  "+str(f.get("destination") or f.get("path") or f.get("source")))
            if not plan["ready"]:return self.read("Intervention nécessaire","\n".join(rows))
            confirm(win,"Valider cette copie sur le PC ?","\n".join(rows),
                    "Sauvegarder et copier",lambda:run("external-apply",signature=plan["signature"],previous=plan.get("migrateFrom")))
        if record.get("external"):
            if extension and not win.client.preview:
                def migrate():
                    old=QFileDialog.getExistingDirectory(win,"Ancienne extension à comparer, sans la déplacer","",
                                                        options=QFileDialog.DontResolveSymlinks)
                    if old:self.request("external-preview",rid,preview,owner=box,previous=old)
                v.addWidget(button("Comparer avec une ancienne installation",migrate,"folder"))
            v.addWidget(button("Examiner les fichiers et les accès" if extension else "Examiner les fichiers",
                        lambda:self.request("external-preview",rid,preview,owner=box),"find","main"))
            v.addWidget(button("Vérifier cette installation",lambda:run("external-verify"),"shield"))
            if record.get("reason")=="reload":
                v.addWidget(text("Recharge l’extension dans ton navigateur.",14,win.accent,True))
            if record.get("backups"):
                v.addWidget(button("Restaurer la version précédente",lambda:confirm(win,"Restaurer ?",
                    "Restaurer la copie vérifiée de ce projet.","Restaurer",lambda:run("external-restore")),"time"))
        toolbar(v,button("Fermer",box.reject),button("Préférences",lambda:self.preferences(r,record,box),"settings"))
        box.open()
