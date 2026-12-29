"""Gestion des installations. Les données locales restent dans le client PC."""
from pathlib import PureWindowsPath
from html import escape
import re

from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QFileDialog, QHeaderView,
                               QLineEdit, QPlainTextEdit, QBoxLayout)
from shiboken6 import isValid

from art65 import (Card, ComboBox, DIM, INK, COLORS, NumberField, Switch, badge, button,
                   line, text)
from desktop65 import cell_control, fill, scroll, size_text, table
from operations72 import Operations,advice_text,auto_status,last_install,type_name


METHODS={
    "auto":"Automatique — Analyse intelligente",
    "mods":"mods\\", "plugins":"bin\\plugins\\", "scripts":"bin\\scripts\\",
    "custom":"Dossier personnalisé", "multi":"Plusieurs destinations",
    "script":"Installation assistée par script", "download":"Téléchargement uniquement",
    "manual":"Installation manuelle",
}
SIMPLE=("mods","plugins","scripts")
SMART_LABEL="Installation intelligente automatique des mods"
MODES73={"auto":"Automatique","assisted":"Assisté","manual":"Manuel"}
CHECKS73={"verified":"Vérifié","unknown":"À confirmer","conflict":"Conflit établi","none":"Aucun identifié",
          "documented":"Documentée","loaded":"Chargement confirmé, essai à valider",
          "tested":"Essai confirmé pour cette version"}
STEPS73={
    "numericBuild":"Vérifie le numéro de compilation du jeu, distinct du numéro de version.",
    "stockHost":"Confirme que l’hôte est la variante d’origine demandée par le guide.",
    "versionList":"Le moteur détecté ne figure pas dans la liste des versions citées.",
    "exact":"La version du moteur citée dans le guide diffère de la version présente.",
    "kit":"Vérifie les composants du kit requis.",
    "kitEnabled":"Vérifie le chargement du kit dans une nouvelle session.",
    "menu":"Vérifie le composant de menu et son activation.",
    "initialRun":"Effectue la première configuration demandée par l’auteur.",
    "migration":"Contrôle la migration des anciennes configurations sans déplacer les sauvegardes.",
    "managed":"Confirme la méthode d’installation du moteur.",
    "testedTag":"Teste cette version en jeu avant de la déclarer fonctionnelle.",
    "userSetup":"Termine la configuration initiale dans le jeu.",
    "nativeConflict":"Vérifie la présence d’une fonction équivalente intégrée au lanceur.",
    "removal":"Vérifie si le module incompatible mentionné dans le guide est présent.",
    "incompatibleModule":"Contrôle les modules incompatibles avant toute intervention.",
    "hostClosed":"Ferme le jeu avant toute sauvegarde ou modification.",
    "enabled":"Vérifie que le module demandé est actif dans une session de la version actuelle.",
    "backup":"Sauvegarde les profils et les réglages indiqués dans le guide.",
    "procedure":"Confirme les étapes supplémentaires auprès de l’auteur.",
}


def diagnosis73(record):
    rows=[record.get("tag") or "Version à identifier",""]
    for key,label in (("asset73","Fichier choisi"),("destination73","Destination"),
                      ("replacement73","Fichiers à remplacer"),("deps73","Dépendances"),
                      ("compat73","Compatibilité documentée"),("play73","Essai en jeu")):
        value=record.get(key)
        status=CHECKS73.get(value,"À confirmer")
        if value=="verified":status={"destination73":"Vérifiée","replacement73":"Vérifiés","deps73":"Vérifiées"}.get(key,status)
        if key=="compat73" and value=="unknown":status="Non établie par le guide"
        if key=="compat73" and value=="documented":status="Oui, selon le guide"
        if key=="play73" and value=="unknown":status="Aucun essai confirmé pour cet environnement"
        rows.append(label+"   ·   "+status)
    if "conflict" in (record.get("compat73"),record.get("play73"),record.get("deps73")):
        rows.extend(["","Installation bloquée. Résous le conflit avant de reprendre."])
    if record.get("mode73")=="assisted":
        rows.extend(["","Étapes sur ce PC","1. Ferme le jeu et vérifie la sélection dans le dossier téléchargé.",
                     "2. Contrôle les cibles et la sauvegarde. Conserve tes configurations personnelles."])
        if record.get("scripts"):
            rows.append("3. Consulte les instructions de l’auteur. La procédure externe reste à ta charge.")
        elif record.get("reinstall"):
            rows.append("3. Vérifie le plan de réinstallation propre avant de valider les remplacements.")
        else:rows.append("3. Vérifie le plan et confirme uniquement les opérations prévues par le guide.")
        rows.append("4. Après l’intervention, contrôle les fichiers puis teste le fonctionnement en jeu.")
    requirements=record.get("requirements73") or {}
    needs=requirements.get("missing",[])
    guidance={
        "merge":"Fusionne uniquement les chemins du mod. Conserve les données, réglages et scripts personnels. Vérifie ensuite le chargement de la version et ton profil.",
        "alternatives":"Vérifie la liste de versions du moteur et les autres modules installés avant tout remplacement du fichier ASI.",
        "stock":"Pour une première installation, vérifie le moteur après un démarrage. Pour une migration, sauvegarde les réglages hérités et laisse les sauvegardes du joueur à leur emplacement.",
        "menu":"Pour une installation propre, sauvegarde séparément le module et ses réglages. Ne réinjecte pas automatiquement un ancien fichier de configuration.",
        "single":"Contrôle l’installation du moteur, son menu et le lancement des scripts avant de remplacer le module.",
        "host":"Si le lanceur fournit déjà la fonction native, laisse le module en attente.",
    }
    if requirements.get("kind") in guidance:rows.extend(["",guidance[requirements["kind"]]])
    rows.extend("• "+STEPS73[key] for key in dict.fromkeys(needs) if key in STEPS73)
    saved=record.get("assistance")
    if saved:
        receipt=saved["receipt"]
        supplement=saved.get("supplement") or {}
        if supplement:
            rows.extend(["","Instructions propres à l’archive",
                         "Ce correctif exige la version "+supplement["previous"]+" déjà installée.",
                         "Ferme le jeu et conserve une copie du fichier actuel.",
                         "Remplace uniquement "+supplement["file"]+" à son emplacement d’origine après vérification.",
                         "Cible existante   ·   "+supplement.get("location","À confirmer sur le PC")])
        if saved.get("profile"):rows.extend(["","Instantané des profils vérifié sur le PC."])
        if saved.get("partial"):rows.extend(["","Couverture partielle. Contrôle les autres cibles de l’installateur."])
        rows.extend(["",f"{receipt['files']} cible(s) inventoriée(s) · {receipt['backedUp']} fichier(s) sauvegardé(s).",
                     "Seules les cibles identifiées sont couvertes. Un installateur externe peut modifier d’autres fichiers."])
        result=saved.get("check")
        if result:
            rows.extend([f"{result['matched']} / {len(saved['expected'])} empreintes de programme confirmées.",
                         f"{result['changed']} modifié(s) · {result['added']} ajouté(s) · {result['missing']} manquant(s).",
                         "Ce contrôle ne confirme pas le fonctionnement en jeu."])
            labels={"unchanged":"Inchangé","missing":"Manquant","added":"Ajouté","changed":"Modifié","absent":"Absent"}
            rows.extend(labels[x["state"]]+"   ·   "+x["path"] for x in result["details"])
        else:rows.extend(["","Fichiers de programme à contrôler",*saved["expected"]])
        if supplement:rows.extend(["","Instructions originales de l’archive",supplement["notes"]])
    return "\n".join(rows)
OPTIONS={
    "autoDownload":("Téléchargement automatique",False),
    "autoInstall":("Installation automatique",False),
    "allowBeta":("Autoriser les préversions",False),
    "preserveConfig":("Conserver mes configurations",True),
    "backup":("Sauvegarde étendue avant installation",True),
    "openFolder":("Ouvrir le dossier après téléchargement",True),
    "deleteZip":("Supprimer le ZIP après extraction",True),
    "keepOld":("Conserver les anciennes versions",True),
    "notify":("Notifier après l’installation",True),
    "finalOnly":("Une seule confirmation finale",True),
    "deferGame":("Attendre la fermeture du jeu",True),
}
STATES={
    "reinstall":"Réinstallation requise","probable":"À confirmer","partial":"Installation partielle",
    "ambiguous":"Version ambiguë","unknown":"Inconnue",
    "none":"Non installé","downloaded":"Téléchargé","extracted":"Extrait",
    "ready":"Prêt à installer","pending":"En attente","game":"Jeu ouvert",
    "manual":"Installation manuelle","verified":"Installé et vérifié","declared":"Installé manuellement",
    "update":"Mise à jour disponible","conflict":"Conflit détecté","error":"Installation échouée",
    "changed":"Méthode modifiée","restored":"Version restaurée","installing":"Installation en cours",
}
CONFIDENCE={"high":"Élevée","medium":"Moyenne","low":"Faible"}
ACTIONS={"copy":"Ajouter","replace":"Remplacer","keep":"Préserver","same":"Identique","adopt":"Adopter",
         "remove":"Retirer","conflict":"Conflit"}
ERRORS={
    "instructions":"Les instructions ont changé. Vérifie le guide avant l’installation.",
    "dependency":"Vérifie les dépendances indiquées dans le guide.",
    "structure":"L’organisation des fichiers a changé. Vérifie les destinations.",
    "assets":"Vérifie le choix des fichiers de cette publication.",
    "queue":"La file de téléchargement est pleine.",
    "reinstall":"Une réinstallation est requise. Consulte le plan avant de poursuivre.",
    "ambiguous":"Plusieurs méthodes sont possibles. Vérifie le plan.",
    "interrupted":"Installation interrompue. Vérifie la récupération sur ce PC.",
    "unsupported":"Cette méthode nécessite une intervention manuelle.",
    "root":"Associe d’abord une racine d’installation valide dans les paramètres.",
    "unapproved":"Vérifie l’autorisation du dépôt et la méthode sélectionnée sur ce PC.",
    "unavailable":"La publication ou son fichier n’est plus disponible.",
    "game":"Ferme le jeu puis relance l’opération.",
    "changed":"Le plan a changé. Relance l’analyse et vérifie les destinations.",
    "modified":"Les fichiers ont changé. Vérifie leur contenu avant toute nouvelle opération.",
    "conflict":"Conflit de fichiers. Vérifie le plan et les règles de copie.",
    "space":"Espace disque insuffisant. Libère de la place puis réessaie.",
    "manual":"Cette installation demande une intervention sur le PC.",
    "script":"Les scripts nécessitent une intervention sur le PC.",
    "pending":"Une autre opération est en cours. Réessaie après sa fin.",
    "destination":"Vérifie les chemins relatifs et leurs destinations autorisées.",
    "path":"Vérifie les chemins relatifs et leurs destinations autorisées.",
    "rules":"Les règles de copie sont incomplètes ou incompatibles avec la source.",
    "backup":"La sauvegarde n’a pas pu être vérifiée.",
    "config":"Comparaison indisponible. Vérifie manuellement la configuration locale.",
    "integrity":"Intégrité non confirmée. Vérifie le téléchargement.",
    "missing":"Télécharge les fichiers de cette version avant de continuer.",
    "network":"Connexion impossible. Réessaie après la reconnexion.",
}


def method(code):
    return {"auto":"Automatique","script":"Script assisté","download":"Téléchargement seul",
            "manual":"Manuelle"}.get(code,METHODS.get(code,"À déterminer"))


def volume(size):
    if size is not None and size<1024:return f"{size} o"
    return size_text(size).replace(".",",")


def counted(n,label):
    return f"{n} {label}"+("s" if n>1 else "")


def primary(b):
    b.setStyleSheet("QPushButton#main:disabled {background:#22323b;color:#9eafbf;border-color:#33414c}")
    return b


def status(record):
    state=record.get("state","none")
    color=("red" if state in ("conflict","error") else "orange" if state in
           ("game","manual","changed","update") else "green" if state in
           ("verified","restored","ready") else "gray" if state=="none" else "blue")
    return STATES.get(state,"À vérifier"),COLORS[color]


def simple(record):
    plan=record.get("plan") or {}
    return bool(record.get("state")=="ready" and record.get("method") in SIMPLE and record.get("confidence")=="high"
            and plan.get("ready") and bool(plan.get("signature"))
            and not (record.get("ignored") or record.get("scripts") or plan.get("scripts")
                     or plan.get("changes") or plan.get("conflicts")))


def plain(value):
    """Texte non fiable. Aucun lien actif, HTML ou interprétation de commandes."""
    notes=QPlainTextEdit()
    notes.setReadOnly(True)
    notes.setPlainText(str(value))
    notes.setMinimumHeight(155)
    notes.setTabChangesFocus(True)
    return notes


def relative(raw):
    name=raw.strip().replace("\\","/")
    path=PureWindowsPath(name)
    if (path.drive or path.root or re.search(r'[<>:"|?*\x00-\x1f]',name)
            or any(not part or part.endswith((" ",".")) for part in name.split("/"))):
        raise ValueError
    return name


def rule(source,destination,exclude):
    src="." if source.strip()=="." else relative(source.rstrip("/\\"))
    if exclude:
        if src==".":raise ValueError
        return dict(source=src,exclude=True)
    return dict(source=src,destination=relative(destination.rstrip("/\\")))


def columns(headers):
    t=table(headers)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    t.setWordWrap(False)
    t.setMinimumHeight(160)
    return t


def toolbar(layout,*buttons):
    row,h=line(True,8)
    for b in buttons:h.addWidget(b,1)
    layout.addWidget(row)


def confirm(win,title,body,label,fn):
    box,v=win.dialog(title,610)
    v.addWidget(plain(body))
    accept=button(label,box.accept,"check","main")
    cancel=button("Annuler",box.reject)
    toolbar(v,cancel,accept)
    cancel.setDefault(True)
    cancel.setFocus()
    box.accepted.connect(fn)
    box.open()


class Installations(Operations):
    def __init__(self,win):
        self.win=win
        self.local={}
        self.search=""
        self.scope="all"
        self.selected=None

    def request(self,op,rid="",done=None,owner=None,**params):
        """Les accès disque et réseau passent uniquement par le service Windows."""
        win=self.win
        if op=="open" and win.recycled_download(rid):return win.say("Dossier mis à la Corbeille.")
        if not hasattr(win.client,"mod_action"):
            return win.say("Service d’installation indisponible sur ce client.")
        def perform():
            try:return win.client.mod_action(op,rid,**params),None
            except Exception as exc:return None,getattr(exc,"code",None) or "error"
        def receive(response):
            data,code=response
            if not win.isVisible() or (owner is not None and not (isValid(owner) and owner.isVisible())):return
            if code is not None:
                title="Opération interrompue"
                box,v=win.dialog(title,500)
                v.addWidget(text(ERRORS.get(code,"Action indisponible. Vérifie les fichiers et relance l’analyse."),14,wrap=True))
                v.addWidget(button("Fermer",box.accept))
                return box.open()
            if done:done(data or {})
            if op not in ("view","preview","open","template"):
                self.reload()
                win.refresh()
        win.submit("mods-"+op+"-"+rid,perform,receive,quiet=op=="view" and not rid)

    def reload(self):
        def loaded(data):
            self.local=data
            if self.win.page==9:self.redraw()
            elif self.win.page==8 and self.win.settings_page==2:self.render_settings()
        self.request("view",done=loaded)

    def record(self,r):
        info=dict(r.get("installState") or {})
        info.update(self.local.get("repos",{}).get(r["id"],{}))
        if not info.get("state") or info["state"]=="none":
            info["state"]=("verified" if r.get("verifiedTag") and r.get("verifiedTag")==r.get("local")
                           else "declared" if r.get("local") else "downloaded" if r.get("downloaded") else "none")
        return info

    def repos(self):
        return [r for r in self.win.data.get("repos",[]) if r.get("active")]

    def page(self):
        win=self.win
        bar,h=line(True,8)
        query=QLineEdit(self.search)
        query.setPlaceholderText("Rechercher un dépôt…")
        query.setClearButtonEnabled(True)
        h.addWidget(query,1)
        self.filter=ComboBox()
        self.filter.setAccessibleName("Filtrer les installations")
        self.filter.setSizeAdjustPolicy(ComboBox.AdjustToContents)
        h.addWidget(self.filter)
        h.addWidget(win.toolbar_button(1030,"Analyser mon installation",self.scan_dialog,"find"))
        h.addWidget(win.toolbar_button(735,"Recommandations",self.review,"repos"))
        h.addWidget(win.toolbar_button(880,"Paramètres",lambda:win.settings(2),"settings"))
        win.canvas.addWidget(bar)
        self.list=t=columns(["Dépôt","Installée","Disponible","Méthode","État"])
        t.setMinimumHeight(98)
        t.setSelectionMode(QAbstractItemView.SingleSelection)
        t.setAccessibleName("Installations")
        t.cellDoubleClicked.connect(lambda *_:self.open_selected())
        win.canvas.addWidget(t,1)
        bar,h=line(True,7)
        self.summary=text("",12,DIM)
        h.addWidget(self.summary,1)
        self.actions=[]
        for width,label,key,fn,kind in (
                (880,"Vérifier les fichiers","shield",lambda:self.open_selected("verify"),""),
                (765,"Analyser le guide","find",lambda:self.open_selected("analyze"),""),
                (530,"Configurer","settings",self.open_selected,"main")):
            b=win.toolbar_button(width,label,fn,key,kind)
            if kind=="main":primary(b)
            self.actions.append(b)
            h.addWidget(b)
        win.canvas.addWidget(bar)
        def search(value):
            self.search=value
            self.redraw()
        def filter_changed(index):
            self.scope=self.filter.itemData(index)
            self.redraw()
        query.textChanged.connect(search)
        self.filter.activated.connect(filter_changed)
        t.itemSelectionChanged.connect(self.selection)
        self.redraw()
        self.reload()

    def fit(self):
        area=self.win.width()-self.win.sidebar.width()
        t=self.list
        t.setColumnHidden(3,area<845)
        t.setColumnHidden(2,area<710)
        t.horizontalHeader().setSectionResizeMode(4,QHeaderView.Fixed)
        t.setColumnWidth(4,183)

    def selection(self):
        t=self.list
        selection=t.selectionModel().selectedRows()
        self.selected=t.item(selection[0].row(),0).data(Qt.UserRole) if selection else None
        mod=any(r["id"]==self.selected and r.get("repoType")=="mod" and not r.get("browserExtension72")
                for r in self.repos())
        for b in self.actions[:-1]:b.setEnabled(mod)
        self.actions[-1].setEnabled(bool(self.selected))

    def open_selected(self,op="view"):
        if self.selected:self.show(self.selected,op)

    def redraw(self):
        t=self.list
        sources=[(r,self.record(r)) for r in self.repos()]
        old=t.verticalScrollBar().value()
        categories={
            "all":("Tous les dépôts",lambda r,s:True),
            "installed":("Installés",lambda r,s:s.get("verified") or r.get("local") or s["state"] in ("verified","declared","restored")),
            "update":("Mises à jour",lambda r,s:s["state"]=="update" or r["summary"].get("update")),
            "pending":("En attente",lambda r,s:s["state"] in ("ready","pending","game","installing")),
            "manual":("Installations manuelles",lambda r,s:s["state"] in ("changed","manual")),
            "conflict":("Conflits",lambda r,s:s["state"] in ("conflict","error")),
            "backups":("Sauvegardes",lambda r,s:s.get("backups")),
        }
        if not self.filter.view().isVisible():
            self.filter.clear()
            for code,(label,matches) in categories.items():
                n=sum(1 for r,s in sources if matches(r,s))
                self.filter.addItem(f"{label}  ·  {n}",code)
            self.filter.setCurrentIndex(self.filter.findData(self.scope))
        t.blockSignals(True)
        t.setRowCount(0)
        installed=count=size=0
        selected=None
        for r,s in sources:
            count+=s.get("backups") or 0
            size+=(s.get("bytes") or 0)+(s.get("backupBytes") or 0)
            installed+=int(bool(categories["installed"][1](r,s)))
            if not categories[self.scope][1](r,s) or self.search.casefold() not in (r["repo"]+" "+r["name"]).casefold():continue
            i=t.rowCount()
            current=s.get("method") or self.options(r)["method"]
            state,color=status(s)
            label=method(current) if r.get("repoType")=="mod" and not r.get("browserExtension72") else type_name(r)
            fill(t,i,[r["name"],s.get("version") or r.get("local") or "—",r["summary"].get("tag") or "—",label,state])
            t.item(i,0).setData(Qt.UserRole,r["id"])
            t.item(i,0).setToolTip(r["repo"])
            t.item(i,4).setText("")
            t.item(i,4).setData(Qt.AccessibleTextRole,state)
            marker=cell_control(badge(state,color))
            marker.setAttribute(Qt.WA_TransparentForMouseEvents)
            t.setCellWidget(i,4,marker)
            if self.selected==r["id"]:selected=i
        if t.rowCount():t.selectRow(selected or 0)
        t.blockSignals(False)
        t.verticalScrollBar().setValue(old)
        self.selection()
        details="   ·   ".join((counted(installed,"installé"),counted(count,"sauvegarde"),volume(size)))
        self.summary.setText(details if t.rowCount() else "Aucun dépôt à afficher")

    def smart(self,data=None):
        source=self.win.data if data is None else data
        return (source.get("prefs",{}).get("install72") or {}).get("smartInstall") is True

    def options(self,r=None):
        opts={k:default for k,(_,default) in OPTIONS.items()}
        opts["method"]="auto"
        opts["cleanupHours"]=48
        prefs=self.win.data.get("prefs",{})
        opts["deleteZip"]=not prefs.get("keepZip")
        opts.update(prefs.get("install72") or {})
        if r:opts.update(r.get("install72") or {})
        opts["smartInstall"]=self.smart() and (not r or bool(
            r.get("active") and r.get("repoType")=="mod" and not r.get("browserExtension72")
            and not r.get("repoTypeConflict") and not r.get("downloadOnly") and r.get("approved") is not False
            and opts["method"] not in ("manual","download","script")))
        return opts

    def automation(self,r,record):
        zip_only=r.get("zipOnly")
        if zip_only is None:zip_only=self.win.data.get("prefs",{}).get("zipOnly")
        return auto_status(r,record,self.options(r),zip_only)

    def settings(self):
        self.render_settings()
        self.reload()

    def fit_settings(self):
        layout=getattr(self,"settings_layout",None)
        if layout is not None and isValid(layout):
            wide=self.win.width()-self.win.sidebar.width()>1150
            layout.setDirection(QBoxLayout.LeftToRight if wide else QBoxLayout.TopToBottom)

    def render_settings(self):
        win=self.win
        previous=win.canvas.itemAt(1)
        if previous:
            area=previous.widget()
            win.canvas.removeWidget(area)
            area.hide()
            area.deleteLater()
        body,items=line(False,12,(2,2,10,10))
        win.canvas.addWidget(scroll(body),1)
        heading,h=line(True)
        h.addWidget(button("Préférences communes",lambda:win.settings(0),"left","quiet"))
        h.addStretch()
        h.addWidget(button("Installations",lambda:win.navigate(9),"folder"))
        items.addWidget(heading)
        items.addWidget(text("Gestion des installations",18,INK,True))
        raw=win.data.get("prefs",{}).get("install72") or {}
        card=Card(pad=15,gap=7)
        row,h=line(True)
        h.addWidget(text(SMART_LABEL,16,INK,True,wrap=True),1)
        def change(value):
            # Afficher uniquement l’état confirmé par le relais, même en cas d'erreur réseau.
            with QSignalBlocker(toggle):toggle.setChecked(self.smart())
            win.send(dict(kind="install-pref",target="global",
                          value=dict(field="smartInstall",before=raw.get("smartInstall"),next=value)))
        toggle=Switch(raw.get("smartInstall") is True,change,win.accent)
        toggle.setAccessibleName(SMART_LABEL)
        h.addWidget(toggle)
        card.col.addWidget(row)
        if self.smart():
            row,h=line(True)
            h.addWidget(text("Mode maximal",14,INK),1)
            limit=ComboBox()
            limit.setAccessibleName("Mode maximal")
            for key,caption in MODES73.items():limit.addItem(caption,key)
            limit.setCurrentIndex(limit.findData(raw.get("modeLimit73","auto")))
            def change_limit(index):
                value=limit.itemData(index)
                with QSignalBlocker(limit):limit.setCurrentIndex(limit.findData(raw.get("modeLimit73","auto")))
                win.send(dict(kind="install-pref",target="global",
                              value=dict(field="modeLimit73",before=raw.get("modeLimit73"),next=value)))
            limit.currentIndexChanged.connect(change_limit)
            h.addWidget(limit)
            card.col.addWidget(row)
            card.col.addWidget(text("Windows choisit le mode le plus sûr pour chaque version. Assisté prépare les fichiers "
                "sans les installer. Manuel conserve le téléchargement seul.",13,DIM,wrap=True))
        card.col.addWidget(text("Pour chaque nouvelle version compatible, Windows vérifie le téléchargement et le plan, "
            "attend la fermeture du jeu et sauvegarde les fichiers avant la copie. Les réglages personnels sont conservés. "
            "En cas de doute, l’installation reste en attente.",13,DIM,wrap=True))
        if self.smart() and not self.local.get("root"):
            card.col.addWidget(text("Associe la racine LMB pour permettre les installations sur ce PC.",13,COLORS["orange"],wrap=True))
        items.addWidget(card)
        wrapper,self.settings_layout=line(True,14)
        self.fit_settings()
        items.addWidget(wrapper)
        card=Card()
        card.col.addWidget(text("Dossier racine LMB",15,INK,True))
        card.col.addWidget(button("Analyser mon installation",self.scan_dialog,"find"))
        root=self.local.get("root") or "Aucun dossier associé"
        card.col.addWidget(text(root,14,win.accent,elide=True))
        if self.local.get("rootVersion"):
            card.col.addWidget(text("Version LMB détectée   ·   "+self.local["rootVersion"],13,INK,elide=True))
        card.col.addWidget(text("Les chemins restent sur ce PC. Changer de racine oblige à vérifier à nouveau les destinations et ne déplace aucun fichier.",13,DIM,wrap=True))
        candidates=ComboBox()
        candidates.setSizeAdjustPolicy(ComboBox.AdjustToMinimumContentsLengthWithIcon)
        candidates.setAccessibleName("Dossiers détectés")
        candidates.addItems([str(c) for c in self.local.get("candidates",[]) if str(c)!=str(root)])
        def choose(path):
            if path:
                confirm(win,"Associer cette racine ?",path+"\n\nLes destinations seront recalculées depuis ce dossier. Aucun fichier ne sera déplacé.",
                        "Associer",lambda:self.request("root",path=path))
        if candidates.count():
            row,h=line(True)
            h.addWidget(candidates,1)
            h.addWidget(button("Associer",lambda:choose(candidates.currentText()),"folder"))
            card.col.addWidget(row)
        if not win.client.preview:
            card.col.addWidget(button("Choisir un dossier",lambda:choose(QFileDialog.getExistingDirectory(win,"Dossier racine des installations")),"folder"))
        else:card.col.addWidget(text("Aperçu isolé • seuls les dossiers fictifs sont proposés.",12,DIM))
        game=self.local.get("game")
        card.col.addWidget(text("Jeu à surveiller • facultatif",15,INK,True))
        card.col.addWidget(text("Si le jeu se trouve hors de la racine, indique son exécutable. Seul son chemin est utilisé sur ce PC pour détecter si le jeu est ouvert.",13,DIM,wrap=True))
        if game:card.col.addWidget(text(game,13,win.accent,elide=True))
        def select_game():
            if win.client.preview:return
            path,_=QFileDialog.getOpenFileName(win,"Exécutable du jeu","","Exécutable Windows (*.exe)",
                                               options=QFileDialog.DontResolveSymlinks)
            if not path:return
            if PureWindowsPath(path).suffix.lower()!=".exe":
                return win.say("Sélectionne un exécutable Windows au format .exe.")
            confirm(win,"Surveiller cet exécutable ?",path+"\n\nLe programme ne sera ni lu ni lancé.",
                    "Enregistrer",lambda:self.request("game",path=path))
        def remove_game():
            if win.client.preview:return
            confirm(win,"Retirer cette association ?",game+"\n\nSeule la référence locale sera retirée. Le fichier restera intact.",
                    "Retirer",lambda:self.request("game",path=""))
        choose_game=button("Choisir un fichier .exe",select_game,"folder")
        choose_game.setEnabled(not win.client.preview)
        if game and not win.client.preview:
            toolbar(card.col,choose_game,button("Retirer l’association",remove_game,"close"))
        else:card.col.addWidget(choose_game)
        self.settings_layout.addWidget(card,1)
        card=Card()
        card.col.addWidget(text("Sauvegardes locales",15,INK,True))
        row,h=line(True)
        h.addWidget(text("Versions à conserver par dépôt"),1)
        keep=NumberField()
        keep.setRange(1,100)
        keep.setFixedWidth(134)
        keep.setValue(self.local.get("keep",3))
        keep.setAccessibleName("Nombre de sauvegardes par dépôt")
        h.addWidget(keep)
        h.addWidget(button("Appliquer",lambda:self.request("keep",count=keep.value()),"check"))
        card.col.addWidget(row)
        used=sum((s.get("backupBytes") or 0) for s in self.local.get("repos",{}).values())
        card.col.addWidget(text(f"{volume(used)} occupés • la dernière sauvegarde valide est conservée.",12,DIM,wrap=True))
        card.col.addStretch()
        card.col.addWidget(button("Réglages avancés" if self.smart() else "Réglages par défaut des installations",
                                  lambda:self.preferences(),"settings"))
        self.settings_layout.addWidget(card,1)
        items.addStretch()

    def preferences(self,r=None,record=None,parent=None):
        win=self.win
        box,v=win.dialog("Installation • "+r["name"] if r else "Réglages par défaut",665)
        target=r or win.data.get("prefs",{})
        raw=target.get("install72") or {}
        defaults=self.options()
        fields={}
        def add(key,label,choices):
            row,h=line(True)
            combo=ComboBox()
            combo.setAccessibleName(label)
            if r:
                if key=="method":global_label=method(defaults[key])
                elif key=="cleanupHours":global_label=f"{defaults[key]} h" if defaults[key] else "Jamais"
                else:global_label="Oui" if defaults[key] else "Non"
                combo.addItem("Par défaut · "+global_label,None)
            for value,caption in choices:combo.addItem(caption,value)
            original=raw.get(key) if r else defaults[key]
            combo.setCurrentIndex(next((i for i in range(combo.count()) if combo.itemData(i)==original),0))
            fields[key]=(combo,original)
            if key=="method":
                v.addWidget(text(label,14,INK,True))
                v.addWidget(combo)
            else:
                h.addWidget(text(label,13,wrap=True),1)
                combo.setFixedWidth(193)
                h.addWidget(combo)
                v.addWidget(row)
            return combo
        mod=not r or r.get("repoType")=="mod" and not r.get("browserExtension72")
        smart=mod and defaults["smartInstall"]
        selection=add("method","Méthode d’installation",METHODS.items()) if mod else None
        if smart:
            v.addWidget(text("Le mode intelligent gère les mises à jour compatibles. Sauvegarde, préservation des réglages et attente de fermeture du jeu sont obligatoires. "
                             "Les méthodes manuelle, par script ou de téléchargement seul excluent la copie automatique.",13,DIM,wrap=True))
        elif mod:v.addWidget(text("Les scripts restent manuels. Les copies automatiques exigent un plan validé sur ce PC pour chaque dépôt. Pour une destination personnalisée, définis d’abord les règles de copie sur la fiche.",13,DIM,wrap=True))
        for key,(title,_) in OPTIONS.items():
            if smart and key in ("autoDownload","autoInstall","deferGame","preserveConfig","backup"):continue
            if not mod and key not in ("autoDownload","allowBeta","openFolder","deleteZip","keepOld","notify"):continue
            add(key,title,[(True,"Oui"),(False,"Stables uniquement" if key=="allowBeta" else "Non")])
            if key=="preserveConfig":
                v.addWidget(text("Tes réglages ne sont jamais remplacés sans validation. Si tu désactives la conservation, toute différence impose une comparaison manuelle.",12,DIM,wrap=True))
            if key=="backup":
                v.addWidget(text("Même sans sauvegarde étendue, le dernier point de secours est conservé.",12,DIM,wrap=True))
        if mod:
            hours=[(24,"24 heures"),(48,"48 heures"),(168,"7 jours"),(0,"Jamais")]
            if raw.get("cleanupHours") and raw["cleanupHours"] not in (24,48,168):
                hours.append((raw["cleanupHours"],f"{raw['cleanupHours']} h"))
            delay=add("cleanupHours","Nettoyage des sources temporaires",hours)
            def custom():
                from PySide6.QtWidgets import QInputDialog
                n,ok=QInputDialog.getInt(box,"Conservation","Durée en heures",delay.currentData() or 48,1,8760)
                if ok:
                    if delay.findData(n)<0:delay.addItem(f"{n} h",n)
                    delay.setCurrentIndex(delay.findData(n))
            v.addWidget(button("Durée personnalisée",custom,"time","quiet"))
        automatic=fields["autoInstall"][0] if "autoInstall" in fields else None
        def restrict():
            mode=selection.currentData() or defaults["method"]
            approved=(record or {}).get("approvedMethod")
            allowed=not r or (approved in SIMPLE and mode in (approved,"auto")
                              and r.get("approved",True) and not r.get("downloadOnly")
                              and record.get("state") not in ("manual","changed","error","conflict"))
            if r and defaults["autoInstall"]:
                automatic.setItemText(0,"Par défaut · Oui" if allowed else "Par défaut · Suspendue")
            if not allowed and automatic.currentData() is True and mode!=self.options(r)["method"]:
                automatic.setCurrentIndex(automatic.count()-1)
            automatic.model().item(1 if r else 0).setEnabled(allowed)
            automatic.setToolTip("" if allowed else "Valide d’abord une méthode de copie simple sur ce PC.")
        for special in ("custom","multi") if mod else ():
            index=selection.findData(special)
            if not r or (record or {}).get("approvedMethod")!=special:
                selection.model().item(index).setEnabled(False)
        if automatic is not None:
            selection.currentIndexChanged.connect(restrict)
            restrict()
        def save():
            changes=[]
            for key,(combo,original) in fields.items():
                value=combo.currentData()
                if original!=value:
                    changes.append(dict(kind="install-pref",target=r["id"] if r else "global",
                                        value=dict(field=key,before=raw.get(key),next=value)))
            if changes:
                if parent and isValid(parent):parent.accept()
                win.send(*changes)
            box.accept()
        toolbar(v,button("Annuler",box.reject),button("Enregistrer",save,"check","main"))
        box.open()

    def detail_section(self,r,layout):
        record=self.record(r)
        title,color=status(record)
        card=Card(pad=13,gap=8)
        row,h=line(True)
        h.addWidget(text("Installation",15,INK,True),1)
        h.addWidget(badge(title,color))
        card.col.addWidget(row)
        row,h=line(True)
        if r.get("repoType")=="mod" and not r.get("browserExtension72"):
            available,mode,_=self.automation(r,record)
            label="Mode intelligent   ·   "+mode.lower()+"    /    "+available
        else:label=type_name(r)
        h.addWidget(text(label,13,DIM,elide=True),1)
        b=button("Configurer",lambda:self.show(r["id"]),"settings")
        b.setEnabled(r["active"])
        h.addWidget(b)
        card.col.addWidget(row)
        layout.addWidget(card)

    def summary_card(self,r,record,layout):
        availability,mode,reason=self.automation(r,record)
        version=record.get("version") or r.get("local")
        proof=record.get("verified") is True or version and version==r.get("verifiedTag")
        verified="vérifiée" if proof else "déclarée" if version==r.get("local") else "à confirmer"
        detail=str(version)+"   ·   "+verified if version else "Non détectée"
        current=record.get("method") or self.options(r)["method"]
        destination=record.get("destination") or (method(current) if current in SIMPLE else "À déterminer")
        description="Copie contrôlée" if current in SIMPLE else method(current)
        card=Card(pad=14,gap=6)
        if self.smart():
            latest=(r.get("summary") or {}).get("tag") or r.get("tag")
            selected=record.get("mode73") if not latest or record.get("tag")==latest else None
            if self.options(r).get("modeLimit73")=="manual":selected="manual"
            elif self.options(r).get("modeLimit73")=="assisted" and selected=="auto":selected="assisted"
            card.col.addWidget(text("Mode retenu   ·   "+MODES73.get(selected,"À déterminer"),15,self.win.accent,True))
        for label,value in (("Installation automatique",availability),("Mode intelligent",mode),
                            ("Version installée",detail),("Destination détectée",destination),
                            ("Méthode",description),("Dernière installation réussie",last_install(r,record))):
            row,h=line(True)
            h.addWidget(text(label,13,DIM))
            right=text(value,13,self.win.accent if value in ("Activé","Disponible") else INK,True,elide=True)
            right.setAlignment(Qt.AlignRight|Qt.AlignVCenter)
            h.addWidget(right,1)
            card.col.addWidget(row)
        if reason:card.col.addWidget(text(reason,13,COLORS["orange"],wrap=True))
        layout.addWidget(card)
        return reason

    def show(self,rid,op="view"):
        self.win.say({"analyze":"Analyse du guide…","verify":"Vérification des fichiers…"}.get(op,"Lecture du dossier d’installation…"))
        def display(data):
            if op!="view":return self.show(rid)
            r=next((x for x in self.repos() if x["id"]==rid),None)
            if not r:return self.win.say("Ce dépôt n’est plus suivi.")
            self.win.toast.hide()
            self.facts(r,{**self.record(r),**data})
        self.request(op,rid,display,owner=self.win)

    def facts(self,r,record):
        if r.get("repoType")!="mod" or r.get("browserExtension72"):return self.external_view(r,record)
        win=self.win
        rid=r["id"]
        recycled=win.recycled_download(rid)
        plan={} if recycled else record.get("plan") or {}
        box,v=win.dialog("Installation  ·  "+r["name"],745)
        state,color=status(record)
        row,h=line(True)
        h.addWidget(badge(state,color))
        h.addWidget(text(record.get("tag") or r["summary"].get("tag") or "—",13,DIM,elide=True),1)
        h.addWidget(button("Modifier la méthode",lambda:self.preferences(r,record,box),"settings"))
        v.addWidget(row)
        blocked=self.summary_card(r,record,v)
        if not recycled and (plan or advice_text(record.get("advice"),record)):
            v.addWidget(button("Voir le plan d’installation",lambda:self.compare(r,record,box,preview=True),"find"))
        def run(op,**params):
            box.accept()
            if op in ("analyze","verify"):return self.show(rid,op)
            self.request(op,rid,lambda _:self.show(rid),**params)
        if self.smart() and (record.get("mode73") or record.get("play73")):
            v.addWidget(button("Détail des vérifications",lambda:self.read("Vérifications et instructions",diagnosis73(record)),"find"))
            saved=record.get("assistance")
            if saved:
                token=saved["receipt"]["id"]
                label={"saved":"Préparation enregistrée","partial":"Vérification partielle","checked":"Cibles contrôlées",
                       "changed":"Changements à vérifier"}.get(record.get("preparation73"),"Sauvegarde locale")
                v.addWidget(text(label,14,win.accent,True,wrap=True))
                v.addWidget(button("Contrôler après installation",lambda:run("check73",receipt=token),"shield"))
                consent=saved.get("check",{}).get("consent")
                if consent:
                    def recover():
                        self.request("recover73",rid,lambda data:self.read("Copie récupérée",
                            "Les fichiers d’origine sont disponibles dans un dossier séparé.\n"+data["folder"]),
                            receipt=token,consent=consent)
                    v.addWidget(button("Récupérer une copie séparée",recover,"folder"))
            elif record.get("mode73")=="assisted" and record.get("binding73") and not recycled:
                v.addWidget(button("Préparer et sauvegarder",lambda:run("prepare73",binding=record["binding73"]),"shield"))
            if record.get("play73")=="loaded" and record.get("owned73") and record.get("session73"):
                def attest():
                    confirm(win,"Confirmer l’essai en jeu ?",r["name"]+"   ·   "+record["tag"]+
                        "\nConfirme uniquement si tu as utilisé les fonctions du mod avec cette version.",
                        "Confirmer",lambda:run("confirm-test73",tag=record["tag"],session=record["session73"],proof=record["owned73"]))
                v.addWidget(button("J’ai testé en jeu",attest,"shield"))
        card=Card(pad=14)
        current=method(self.options(r)["method"])
        proposal=method(record.get("recommendation") or record.get("method"))
        if not self.smart():card.col.addWidget(text("Méthode actuelle   ·   "+current+("   /   "+record["kind"] if record.get("kind") else ""),13,DIM,wrap=True))
        title="Suggestion ignorée" if record.get("ignored") else "Analyse du guide" if self.smart() else "Suggestion   ·   "+proposal
        card.col.addWidget(text(title,17,win.accent,True,wrap=True))
        source=record.get("source") or "Source non établie"
        confidence=CONFIDENCE.get(record.get("confidence"),"Non évaluée")
        card.col.addWidget(text(f"Confiance   ·   {confidence}      /      {source}",13,DIM,elide=True))
        card.col.addWidget(text(record.get("explanation") or "Analyse le guide et vérifie les fichiers téléchargés pour établir une recommandation.",13,wrap=True))
        sections=[]
        decision=record.get("update") or {}
        if decision:
            card.col.addWidget(text(decision["label"],14,win.accent,True,wrap=True))
            sections.extend((e["tag"]+"   ·   "+e["source"]+"\n"+e["excerpt"]) for e in decision["evidence"])
        if record.get("reinstall"):
            reinstall=record["reinstall"]
            detail=[]
            for key,caption in (("backup","Sauvegarder"),("remove","Retirer"),("replace","Remplacer"),
                                ("add","Ajouter"),("keep","Conserver"),("configs","Réglages"),
                                ("dependencies","Dépendances"),("progress","Progression")):
                if reinstall.get(key):detail.extend([caption,*map(str,reinstall[key])])
            if reinstall.get("reason"):detail.append(reinstall["reason"])
            def examine():
                body="\n".join(detail)
                if (reinstall.get("eligible") and record.get("mode73")!="manual"
                        and not (self.smart() and self.options(r).get("modeLimit73")=="manual")):
                    confirm(win,"Sauvegarder et réinstaller cette version ?",body,"Réinstaller",
                            lambda:run("reinstall",consent=reinstall["consent"]))
                else:self.read("Réinstallation manuelle",body or "Consulte les instructions du guide.")
            card.col.addWidget(button("Plan de réinstallation",examine,"shield"))
        if plan.get("adoption"):card.col.addWidget(button("Adopter cette installation",self.scan_dialog,"find"))
        if record.get("state")=="game":card.col.addWidget(button("Annuler l’attente",lambda:run("cancel"),"close"))
        for key,label in (("warnings","Avertissements"),("dependencies","Dépendances"),("steps","Extraits des instructions")):
            if record.get(key):sections.append(label+"\n"+"\n".join(record[key]))
        if sections:
            excerpts=plain("\n\n".join(sections))
            excerpts.setMinimumHeight(72)
            excerpts.setMaximumHeight(min(180,46+excerpts.blockCount()*19))
            card.col.addWidget(excerpts)
        if record.get("reason") in ERRORS and blocked!=ERRORS[record["reason"]]:
            card.col.addWidget(text(ERRORS[record["reason"]],13,COLORS["orange"],wrap=True))
        guide=button("Instructions originales",lambda:self.read("Instructions originales",record["guide"]),"repos")
        guide.setEnabled(bool(record.get("guide")))
        toolbar(card.col,button("Relancer l’analyse",lambda:run("analyze"),"find"),guide)
        if record.get("approvedMethod") and record.get("state")!="changed" and not self.smart():
            toolbar(card.col,button("Retirer l’autorisation locale",lambda:confirm(win,"Retirer l’autorisation ?",r["name"]+"\nLes prochaines installations nécessiteront une validation.","Retirer",lambda:run("revoke")),"shield"))
        elif record.get("method") and not decision.get("blockCopy") and not plan.get("adoption") and not self.smart():
            approval_label="Valider les règles" if record.get("recommendation",record["method"])!=record["method"] else "Accepter la suggestion"
            approve=button(approval_label,lambda:self.compare(r,record,box,approve=True),"check")
            approve.setEnabled(bool(plan.get("signature") and not (plan.get("conflicts") or record.get("scripts") or plan.get("scripts"))))
            approve.setToolTip("Vérifie d’abord les fichiers et les destinations du plan.")
            if record.get("ignored"):card.col.addWidget(approve)
            else:toolbar(card.col,approve,button("Ignorer la suggestion",lambda:run("ignore"),"close"))
        v.addWidget(card)
        scripts=[] if recycled else record.get("scripts") or []
        if recycled:v.addWidget(text("Dossier de téléchargement mis à la Corbeille.",13,DIM))
        if scripts:
            v.addWidget(text("Intervention manuelle obligatoire",15,COLORS["orange"],True))
            for script in scripts:
                row,h=line(True)
                h.addWidget(text(script["path"],13,elide=True),1)
                if script.get("changed"):h.addWidget(badge("Script modifié",COLORS["orange"]))
                h.addWidget(button("Consulter",lambda item=script:self.script(rid,item),"repos"))
                v.addWidget(row)
        conflicts=plan.get("conflicts") or []
        changes=plan.get("changes") or []
        if conflicts or changes:
            counts=[counted(len(items),name) for items,name in ((conflicts,"conflit"),(changes,"changement")) if items]
            v.addWidget(text("   ·   ".join(counts)+" à vérifier dans le comparatif",13,COLORS["orange"],True,wrap=True))
        caption="Comparer les fichiers" if scripts or conflicts or changes or not plan else "Comparer et installer"
        compare=primary(button(caption,lambda:self.compare(r,record,box),"folder","main"))
        compare.setEnabled(bool(plan))
        toolbar(v,compare,button("Éditer les règles",lambda:self.rules(r,record,box),"settings"))
        def download():
            row=next((row for row in win.rows if row[3]["source"]["id"]==rid),None)
            if row:
                box.accept()
                win.queue_rows([row])
        if recycled and win.eligible(recycled,True):
            download_button=button("Télécharger à nouveau",lambda:win.again(recycled),"down")
        else:
            download_button=button("Télécharger uniquement",download,"down")
            download_button.setEnabled(any(p["tag"]==r["summary"].get("tag") and win.eligible(p) for p in r["releases"]))
        toolbar(v,download_button,button("Vérifier les fichiers",lambda:run("verify"),"shield"))
        folder=button("Ouvrir le dossier",lambda:self.request("open",rid),"folder")
        folder.setEnabled(not recycled)
        toolbar(v,folder,
                button("Historique",lambda:self.read("Historique local","\n".join(record.get("history") or []) or "Aucune opération enregistrée."),"time"))
        if record.get("configs"):
            v.addWidget(button("Comparer les modèles de configuration",lambda:self.templates(rid,record["configs"]),"copy"))
        backups=record.get("backups") or 0
        v.addWidget(text(f"Sauvegardes   ·   {backups}    /    {volume(record.get('backupBytes') or 0)}",13,DIM))
        if backups:
            def restore():
                confirm(win,"Restaurer la version précédente ?",r["name"]+"\nVersion précédente   ·   "+(record.get("previous") or "Sauvegarde locale")+"\n\nLes fichiers de ce dépôt seront vérifiés avant remplacement.",
                        "Restaurer",lambda:run("restore"))
            v.addWidget(button("Restaurer la version précédente",restore,"time"))
        v.addWidget(button("Fermer",box.reject))
        box.open()

    def templates(self,rid,configs):
        box,v=self.win.dialog("Configurations sauvegardées",765)
        v.addWidget(text("Affichage local en lecture seule. La proposition conserve tes valeurs et ajoute les options absentes si leur format le permet.",13,DIM,wrap=True))
        choices=ComboBox()
        choices.setAccessibleName("Configuration à comparer")
        choices.setSizeAdjustPolicy(ComboBox.AdjustToMinimumContentsLengthWithIcon)
        choices.addItems([c["destination"] for c in configs])
        v.addWidget(choices)
        options=text("",13,self.win.accent,wrap=True)
        v.addWidget(options)
        columns,h=line(True)
        views=[]
        for title in ("Modèle fourni","Fusion proposée"):
            pane,layout=line()
            layout.addWidget(text(title,14,INK,True))
            view=plain("")
            view.setMinimumHeight(260)
            layout.addWidget(view)
            views.append(view)
            h.addWidget(pane,1)
        v.addWidget(columns)
        def select(index):
            fields=configs[index].get("options") or []
            options.setText(counted(len(fields),"nouvelle option") if len(fields)<=1 else f"{len(fields)} nouvelles options")
            for view in views:view.clear()
        def compare():
            name=choices.currentText()
            def show(data):
                if choices.currentText()!=name:return
                views[0].setPlainText(data.get("content") or "Modèle vide.")
                views[1].setPlainText(data.get("merged") or "Comparaison manuelle nécessaire.")
            self.request("template",rid,show,owner=box,destination=name)
        select(0)
        choices.currentIndexChanged.connect(select)
        toolbar(v,button("Fermer",box.reject),button("Comparer",compare,"find","main"))
        box.open()

    def read(self,title,body):
        box,v=self.win.dialog(title,740)
        content=plain(body)
        content.setMinimumHeight(335)
        v.addWidget(content)
        v.addWidget(button("Fermer",box.accept))
        box.open()

    def script(self,rid,script):
        win=self.win
        box,v=win.dialog("Installation assistée",715)
        v.addWidget(text(script["path"],14,INK,True,elide=True))
        v.addWidget(text("Mentionné dans les instructions" if script.get("documented") else "Non confirmé par les instructions",
                         13,win.accent if script.get("documented") else COLORS["orange"],True))
        if script.get("changed"):v.addWidget(text("Le script a changé depuis la dernière version.",13,COLORS["orange"]))
        v.addWidget(plain(script.get("content") or "Contenu indisponible."))
        v.addWidget(text("Vérifie les instructions et le contenu avant toute action. Seul le dossier peut être ouvert ici. Toute exécution reste manuelle dans Windows.",13,DIM,wrap=True))
        def reveal():
            confirm(win,"Ouvrir le dossier du script ?",script["path"]+"\n\nAucun fichier ne sera lancé.",
                    "Ouvrir le dossier",lambda:self.request("open",rid,script=script["path"]))
        toolbar(v,button("Fermer",box.reject),button("Ouvrir son dossier",reveal,"folder"))
        box.open()

    def compare(self,r,record,parent,*,approve=False,preview=False):
        win=self.win
        plan=record.get("plan") or {}
        signature,comparison=plan.get("signature"),record.get("comparison")
        box,v=win.dialog("Plan d’installation" if preview else "Comparatif avant installation",845)
        title=f"{r['name']}   ·   {record.get('version') or r.get('local') or '—'}  →  {record.get('tag') or r['summary'].get('tag') or '—'}"
        v.addWidget(text(title,15,win.accent,True,elide=True))
        advice=advice_text(record.get("advice"),record)
        if advice:
            v.addWidget(text("Avis de l’IA   ·   consultatif",14,INK,True))
            v.addWidget(text(advice,13,win.accent,wrap=True))
            v.addWidget(text("Cet avis n’autorise aucune copie. Windows contrôle chaque destination indépendamment.",13,DIM,wrap=True))
        files=plan.get("files") or []
        if preview and not files:
            v.addWidget(text("Aucun plan de fichiers vérifié sur ce PC.",13,DIM,wrap=True))
            v.addWidget(button("Fermer",box.reject))
            box.open()
            return
        from collections import Counter
        counts=Counter(f["action"] for f in files)
        counts["conflict"]=max(counts["conflict"],len(plan.get("conflicts") or []))
        summary="    ·    ".join(f"{label}  {counts[key]}" for key,label in ACTIONS.items() if counts[key])
        if summary:v.addWidget(text(summary,13,win.accent,True,wrap=True))
        v.addWidget(text(counted(len(files),"fichier")+f"   ·   {volume(plan.get('bytes'))}   ·   chemins relatifs à la racine du PC",13,DIM,wrap=True))
        t=columns(["Source","Destination","Action"])
        t.horizontalHeader().setSectionResizeMode(2,QHeaderView.Fixed)
        t.setColumnWidth(2,116)
        t.verticalHeader().setDefaultSectionSize(38)
        t.setMinimumHeight(215)
        for i,item in enumerate(files):
            fill(t,i,[item.get("source") or "—",item.get("destination") or "—",ACTIONS.get(item["action"],"À vérifier")])
            for col in (0,1):
                t.item(i,col).setToolTip("<qt>"+escape(t.item(i,col).text())+"</qt>")
        v.addWidget(t)
        previous=plan.get("previousMethod") or record.get("previousMethod") or {}
        if previous and plan.get("changes"):
            old=previous.get("destinations",[])
            new=(plan.get("method") or {}).get("destinations",[])
            if old!=new:
                def destinations(items):return "\n".join(f"{src}  →  {dst}" for src,dst in items) or "—"
                v.addWidget(text("Destinations avant / après",14,INK,True))
                v.addWidget(plain("Anciennes destinations\n"+destinations(old)+"\n\nDestinations proposées\n"+destinations(new)))
        if plan.get("skipped"):
            v.addWidget(button("Consulter les fichiers exclus",lambda:self.read("Fichiers exclus","\n".join(plan["skipped"])),"repos"))
        for key,label in (("changes","Changements à vérifier"),("conflicts","Conflits à résoudre")):
            if plan.get(key):
                v.addWidget(text(label,14,COLORS["orange"],True))
                v.addWidget(plain("\n".join(map(str,plan[key]))))
        if plan.get("conflicts"):
            v.addWidget(text("Vérifie le propriétaire de chaque fichier. Modifie la destination ou exclus le fichier concerné avant de relancer l’analyse.",13,DIM,wrap=True))
        if plan.get("configs"):
            v.addWidget(text("Configurations personnelles",14,INK,True))
            v.addWidget(plain("\n".join(c["destination"]+"   ·   "+(
                "Nouvelles options • "+", ".join(c["options"]) if c.get("options") else "Réglages préservés")
                for c in plan["configs"])))
        def apply():
            operation="approve" if approve else "install"
            def execute():
                box.accept()
                if isValid(parent):parent.accept()
                params={} if approve else {"comparison":comparison}
                self.request(operation,r["id"],lambda _:self.show(r["id"]),signature=signature,**params)
            message=("Cette méthode sera autorisée sur ce PC. Aucune copie immédiate." if approve else
                     "Les fichiers du plan validé seront appliqués sur ce PC.")
            confirm(win,"Valider cette méthode ?" if approve else "Confirmer l’installation ?",title+"\n\n"+message,
                    "Autoriser" if approve else "Installer",execute)
        allowed=(not preview and signature and (approve or comparison)
                 and record.get("mode73")!="manual" and not (self.smart() and self.options(r).get("modeLimit73")=="manual")
                 and not plan.get("adoption") and not (record.get("update") or {}).get("blockCopy")
                 and (approve or record.get("approved") or plan.get("ready") and record.get("state")!="changed")
                 and not plan.get("conflicts")
                 and not (record.get("scripts") or plan.get("scripts")))
        if allowed:
            label="Autoriser la méthode" if approve else "Mettre à jour" if record.get("version") else "Installer"
            toolbar(v,button("Annuler",box.reject),button(label,apply,"check","main"))
        else:v.addWidget(button("Fermer",box.reject))
        box.open()

    def rules(self,r,record,parent):
        win=self.win
        box,v=win.dialog("Règles de copie  ·  "+r["name"],775)
        v.addWidget(text("Un point sélectionne toute l’archive. Indique les dossiers par rapport à la racine du PC, par exemple mods, bin\\plugins ou bin\\scripts.",13,DIM,wrap=True))
        editable=self.options(r)["method"] in ("auto","custom","multi")
        if not editable:
            v.addWidget(text("Choisis d’abord la méthode Automatique sur la fiche pour mémoriser des règles personnalisées.",13,COLORS["orange"],wrap=True))
        panel,items=line(False,8)
        v.addWidget(panel)
        fields=[]
        def add(item):
            widget,h=line(True,8)
            src=QLineEdit(item.get("source",""))
            dst=QLineEdit(item.get("destination",""))
            for entry,title in ((src,"Source dans le téléchargement"),(dst,"Dossier de destination")):
                entry.setAccessibleName(title)
                entry.setPlaceholderText(title)
                h.addWidget(entry,1)
            exclude=QCheckBox("Exclure")
            exclude.setStyleSheet("QCheckBox::indicator {width:15px;height:15px;border:1px solid #8092aa;"
                                   "border-radius:4px;background:#1b222d} QCheckBox::indicator:checked {"
                                   f"background:{win.accent};border:3px solid #294842}}")
            exclude.toggled.connect(dst.setDisabled)
            exclude.setChecked(item.get("exclude",False))
            h.addWidget(exclude)
            fields.append((src,dst,exclude))
            def remove():
                items.removeWidget(widget)
                widget.hide()
                widget.deleteLater()
                fields.remove((src,dst,exclude))
            b=button("",remove,"close","quiet")
            b.setAccessibleName("Supprimer cette règle")
            b.setToolTip(b.accessibleName())
            h.addWidget(b)
            items.addWidget(widget)
        for entry in record.get("rules") or [{"source":"."}]:add(entry)
        box.resize(775,355)
        v.addWidget(button("Ajouter une règle",lambda:add({}),"plus"))
        error=text("",13,COLORS["orange"],wrap=True)
        error.hide()
        v.addWidget(error)
        def save(preview):
            parsed=[]
            try:
                for src,dst,exclude in fields:
                    parsed.append(rule(src.text(),dst.text(),exclude.isChecked()))
                if not any(not x.get("exclude") for x in parsed):raise ValueError
            except ValueError:
                error.setText("Complète les chemins relatifs et conserve au moins une règle de copie.")
                error.show()
                return
            error.hide()
            if preview:
                def display(data):
                    self.compare(r,{**record,"plan":data.get("plan",data)},box,preview=True)
                self.request("preview",r["id"],display,owner=box,rules=parsed)
            else:
                def done(_):
                    if isValid(parent):parent.accept()
                    box.accept()
                    self.show(r["id"])
                self.request("rules",r["id"],done,owner=box,rules=parsed)
        remember=primary(button("Mémoriser",lambda:save(False),"check","main"))
        remember.setEnabled(editable)
        toolbar(v,button("Annuler",box.reject),button("Prévisualiser",lambda:save(True),"find"),remember)
        box.open()

    def review(self):
        win=self.win
        box,v=win.dialog("Recommandations d’installation",1020)
        smart=self.smart()
        v.addWidget(text("Les mises à jour éligibles sont gérées automatiquement. Double-clique sur une ligne pour consulter le plan."
            if smart else "Sélectionne les dépôts à valider. Seules les copies simples à confiance élevée, sans conflit ni script, peuvent être autorisées ensemble.",13,DIM,wrap=True))
        t=columns(["Dépôt • versions","Actuelle → proposée","Cible • confiance","Automatisation"])
        t.setMinimumHeight(285)
        t.verticalHeader().setDefaultSectionSize(64)
        rows=self.repos()
        records=[self.record(r) for r in rows]
        for i,(r,s) in enumerate(zip(rows,records)):
            versions=f"{s.get('version') or r.get('local') or '—'} → {r['summary'].get('tag') or '—'}"
            methods=method(self.options(r)["method"])+"\n→ "+method(s.get("recommendation") or s.get("method"))
            target=(s.get("destination") or "À vérifier")+"\n"+CONFIDENCE.get(s.get("confidence"),"Non évaluée")
            result=("Autorisée" if s.get("approvedMethod") else "Validation possible" if simple(s)
                    else "Manuelle requise" if s.get("scripts") or s.get("state") in ("manual","changed","conflict")
                    else "À analyser")
            if smart:result=self.automation(r,s)[0] if r.get("repoType")=="mod" else type_name(r)
            fill(t,i,[r["name"]+"\n"+versions,methods,target,result])
        t.cellDoubleClicked.connect(lambda index,_:self.show(rows[index]["id"]))
        v.addWidget(t)
        hint=text("Double-clique sur une ligne pour consulter le plan.",13,DIM,wrap=True)
        v.addWidget(hint)
        def selected():
            return [i.row() for i in t.selectionModel().selectedRows()]
        def update():
            indexes=selected()
            eligible=not smart and bool(indexes) and all(simple(records[i]) and not records[i].get("approvedMethod") for i in indexes)
            accept.setEnabled(eligible)
            analyze.setEnabled(bool(indexes) and all(rows[i].get("repoType")=="mod" and not rows[i].get("browserExtension72") for i in indexes))
            if indexes:
                hint.setText(f"{len(indexes)} sélection(s)"+("" if smart else "   ·   "+("validation possible" if eligible else "vérification individuelle nécessaire")))
        def run(indices,approve):
            pending=[(rows[i]["id"],records[i].get("plan") or {}) for i in indices]
            box.accept()
            def perform():
                ok=0
                for rid,plan in pending:
                    try:
                        if approve:win.client.mod_action("approve",rid,signature=plan["signature"])
                        else:win.client.mod_action("analyze",rid)
                    except Exception:continue
                    ok+=1
                return ok
            def done(count):
                win.say(f"{count} sur {len(pending)} opération(s) réussie(s)."+(" Vérifie les autres dépôts." if count<len(pending) else ""))
                self.reload()
                win.refresh()
            win.submit("mod-review",perform,done)
        def group():
            indices=selected()
            if not indices or not all(simple(records[i]) for i in indices):return
            body="Aucune installation immédiate.\n\n"+"\n".join(
                rows[i]["name"]+"   ·   "+method(records[i]["method"]) for i in indices)
            confirm(win,"Autoriser ces méthodes sur le PC ?",body,"Autoriser",lambda:run(indices,True))
        accept=primary(button("Valider la sélection",group,"check","main"))
        analyze=button("Analyser la sélection",lambda:run(selected(),False),"find")
        toolbar(v,button("Fermer",box.reject),analyze,accept)
        accept.setVisible(not smart)
        t.itemSelectionChanged.connect(update)
        update()
        box.open()
