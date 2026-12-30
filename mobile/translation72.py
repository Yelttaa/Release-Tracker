"""Traductions dans Qt. Le relais traite les notes, le PC se limite à leur affichage."""
from datetime import datetime
from math import isfinite
import re
import time
from uuid import uuid4

from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat, QTextOption
from PySide6.QtWidgets import QApplication, QPlainTextEdit, QVBoxLayout, QWidget
from shiboken6 import isValid

from art65 import Card, ComboBox, DIM, INK, COLORS, NumberField, Switch, badge, button, line, text


TITLE = "Traduction et résumés"
DEFAULTS = dict(mode="auto", detail="balanced", simpleAt=1500, summaryAt=3000,
                preferNew=True, preferStars=True, backfill=False, keepOriginal=True)
MODES = {"auto":"Automatique (recommandé)", "summary":"Toujours résumer",
         "full":"Toujours traduire intégralement", "original":"Texte original uniquement"}
DETAILS = {"short":"Court", "balanced":"Équilibré", "long":"Détaillé"}
KINDS = {"full":"Traduction intégrale", "simple":"Traduction simplifiée", "summary":"Résumé intelligent IA",
         "partial":"Traduction partielle", "original":"Texte original"}
STATES = {"queued":("Traduction en attente", "gray"), "working":("Traduction en cours…", "blue"),
          "retry":("Nouvelle tentative en attente", "orange"), "quota":("Quota atteint", "orange"),
          "ready":("Traduction terminée", "green"), "partial":("Traduction partielle", "orange"),
          "original":("Texte déjà en français.", "green"),
          "failed":("Traduction temporairement indisponible.", "red"),
          "unavailable":("Traduction temporairement indisponible.", "gray")}

# Intervalles croissants uniquement pendant la lecture, puis la synchronisation
# habituelle prend le relais. Les contrôles inchangés ne renvoient pas les notes.
POLL_MS = (900, 1500, 2200, 3200, 5000, 8000, 15000, 30000)
NOTE_FIELDS = ("aiRevision", "aiState", "aiPosition", "aiAfter", "aiKind")


def notice(field,message,tone):
    symbol={"green":"✓","red":"✕","orange":"⚠","blue":"ⓘ","gray":"•"}[tone]
    field.setText(symbol+"  "+message if message else "")
    field.setStyleSheet(f"font-size:13px;color:{COLORS[tone]};background:transparent")


def _when(ms):
    if type(ms) not in (int, float) or not ms:
        return "—"
    try:
        return datetime.fromtimestamp(ms / 1000).strftime("%d/%m à %H:%M")
    except (ValueError, OverflowError, OSError):
        return "—"


def status(p):
    state = p.get("aiState") or p.get("aiStatus")
    label, color = STATES.get(state, STATES["unavailable"])
    if state == "working" and p.get("aiKind") == "summary":
        label, color = "Génération du résumé intelligent…", "blue"
    if state == "ready" and p.get("aiKind") == "summary":
        label = "Résumé généré automatiquement."
    position = p.get("aiPosition")
    if state == "queued" and type(position) is int and position > 0:
        label += f" · Position {position}"
    after = _when(p.get("aiAfter"))
    if state in ("retry", "queued", "quota", "partial") and after != "—" and p["aiAfter"] > time.time() * 1000:
        label = "Nouvelle tentative le " + after if state == "retry" else label + " · Reprise estimée le " + after
    return label, COLORS[color]


class _Headings(QSyntaxHighlighter):
    """Accentuer les titres, sans interpréter de balisage transmis par le dépôt."""
    def __init__(self, body, accent):
        super().__init__(body.document())
        self.translated = False
        self.title = QTextCharFormat()
        self.title.setForeground(QColor(accent))
        self.title.setFontWeight(QFont.Weight.DemiBold)

    def highlightBlock(self, value):
        if self.translated and value and not value.startswith(("•", "- ")) and not self.currentBlock().previous().text():
            self.setFormat(0, self.currentBlock().length() - 1, self.title)


def _plain(value):
    """Afficher les titres et les emphases sans altérer la source ni interpréter son HTML."""
    if not isinstance(value, str):
        return ""
    lines, fence = [], ""
    for line in value.split("\n"):
        marker = line.lstrip()[:3]
        if marker in ("```", "~~~") and (not fence or marker == fence):
            fence = "" if fence else marker
            continue
        if not fence and not line.startswith(("    ", "\t")):
            line = re.sub(r"^ {0,3}#{1,6}\s+", "", line)
            line = re.sub(r"^(\s*)[-*+]\s+", r"\1• ", line)
            line = re.sub(r"`([^`]+)`|\*\*([^*]+)\*\*",
                          lambda m: m.group(1) or m.group(2), line)
        lines.append(line)
    return "\n".join(lines)


def _render(sections):
    """Les textes distants restent du texte brut, y compris les fragments HTML."""
    if isinstance(sections, str):
        return _plain(sections)
    groups = []
    for group in sections or []:
        if not isinstance(group, list) or not all(isinstance(s, str) for s in group):
            continue
        parts = [_plain(s.strip()) for s in group if s.strip()]
        if parts:
            groups.append("\n".join([parts[0], *(s if s.startswith(("•", "- ")) else "• " + s
                                                for s in parts[1:])]))
    return "\n\n".join(groups)


def _repo(data, rid):
    return next((r for r in data["repos"] if r["id"] == rid), {})


def _prefs(data, repo):
    defaults = DEFAULTS | (data.get("translationPrefs") or {})
    values = defaults | (repo.get("translationPrefs") or {}) | dict(preferNew=True, backfill=False)
    if repo.get("translate") is False:
        values["mode"] = "original"
    return values


def _watch(win, box, fn):
    """Une seule source de synchronisation pour les fiches et le tableau de bord."""
    win.translation_views[box] = fn
    box.finished.connect(lambda *_:win.translation_views.pop(box, None))


def _call(operation):
    try:
        return operation(), ""
    except (OSError, ValueError, TimeoutError) as error:
        import windows
        safe = windows.error_message(error)
        if hasattr(error, "close"):
            error.close()
        public=getattr(error,"public_message",None)
        if isinstance(public,str) and public in windows.PUBLIC_ERRORS:
            return None,safe
        return None, {429:"Trop de demandes. Réessaie plus tard.", 404:"Publication indisponible.",
                      409:"Données modifiées. Vérifie la dernière synchronisation.",
                      400:"Demande refusée. Vérifie les réglages."}.get(getattr(error, "code", 0),
                      safe)


class Reader(QWidget):
    """Ne pas confondre l’extrait du tableau de bord avec la traduction intégrale."""
    def __init__(self, win, box, publication):
        super().__init__()
        self.win, self.box = win, box
        self.key = publication["id"]
        self.rid = next((r["id"] for r in win.data["repos"]
                         if any(p["id"] == self.key for p in r["releases"])), None)
        self.requesting = self.fetching = False
        self.loaded = self.wanted = self.rendered = None
        self.texts = {}
        self.retry_at = self.failures = 0
        self.feedback = ""
        self.feedback_tone = "gray"
        self.poll_count = 0
        self.poll_timer = QTimer(self)
        self.poll_timer.setSingleShot(True)
        self.poll_timer.timeout.connect(self.poll)
        box.finished.connect(self.poll_timer.stop)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(11)
        wide = win.screen().availableGeometry().width() >= 500
        row, h = line(wide)
        self.kind = badge(KINDS["original"], win.accent)
        self.state = text("", 13, DIM, wrap=True)
        h.addWidget(self.kind)
        h.addWidget(self.state, 1)
        layout.addWidget(row)
        row, h = line(wide, 7)
        self.controls = {}
        for key, title in (("summary", "Résumé français"), ("full", "Traduction intégrale"),
                           ("original", "Texte original")):
            b = button(title, lambda k=key:self.choose(k))
            self.controls[key] = b
            h.addWidget(b, 1)
        layout.addWidget(row)
        self.body = QPlainTextEdit()
        self.body.setReadOnly(True)
        self.body.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.body.setMinimumHeight(155)
        self.body.setAccessibleName("Notes de publication")
        self.body.setStyleSheet("QPlainTextEdit{padding:10px;font-size:14px;background:#161b22}")
        self.headings = _Headings(self.body, win.accent)
        self.displayed = ""
        layout.addWidget(self.body, 1)
        self.hint = text("", 12, DIM, wrap=True)
        layout.addWidget(self.hint)
        row, h = line(wide, 8)
        self.retry = button("Relancer la traduction", lambda:self.request("retry"), "update")
        self.copy = button("Copier la traduction", self.copy_text, "copy")
        h.addWidget(self.retry)
        h.addWidget(self.copy)
        if wide:h.addStretch()
        layout.addWidget(row)
        _watch(win, box, self.sync)
        if self.rid and publication.get("detail"):
            self.sync(win.data)
        else:
            self.receive(win.data, publication)

    def active(self):
        return isValid(self) and self.box in self.win.translation_views

    def sync(self, data):
        repo = _repo(data, self.rid)
        p = next((r for r in repo.get("releases", []) if r["id"] == self.key), None)
        self.receive(data, p or dict(id=self.key, withdrawn=True))

    def receive(self, data, p):
        previous_mode = getattr(self, "preferences", {}).get("mode")
        self.preferences = _prefs(data, _repo(data, self.rid))
        token = (p.get("detail"), p.get("aiRevision") or 0)
        # Un état global parti avant la réponse de la fiche ne doit pas annuler
        # une traduction déjà parvenue au lecteur.
        if (not p.get("withdrawn") and self.loaded and self.loaded[0] == token[0]
                and self.loaded[1] > token[1]):
            self.show_text()
            return
        self.publication = dict(p)
        if p.get("withdrawn"):
            self.texts = {}
            self.token = self.loaded = None
            self.feedback = ""
        elif not p.get("detail"):
            self.token = self.loaded = None
            self.extract(p)
        else:
            if previous_mode != "original" and self.preferences["mode"] == "original" and "original" not in self.texts:
                self.loaded = None
            if previous_mode == "original" and self.preferences["mode"] != "original":
                self.loaded = None
            if getattr(self, "token", None) != token:
                if not self.loaded or self.loaded[0] != token[0]:
                    self.texts.clear()
                    self.poll_count = 0
                self.token = token
                self.retry_at = self.failures = 0
                self.feedback = ""
            if self.loaded != token and self.failures < 5 and time.monotonic() >= self.retry_at:
                self.fetch()
        self.show_text()

    def pending(self):
        p = self.publication
        return (self.loaded and self.loaded == self.token and self.preferences["mode"] != "original"
                and (p.get("aiState") or p.get("aiStatus")) in ("queued", "working")
                and (p.get("aiAfter") or 0) <= time.time()*1000 and self.poll_count < len(POLL_MS)
                and self.failures < 5)

    def poll(self):
        self.poll_timer.stop()
        if not self.active() or not self.box.isVisible() or self.box.isMinimized() or not self.pending():
            return
        self.poll_count += 1
        self.fetch(check=True)

    def fetch(self, check=False):
        if self.fetching or not self.token:
            return
        token, client, key = self.token, self.win.client, self.key
        params = dict(target=key)
        if check:
            params.update(afterDetail=token[0], afterRevision=token[1])
        self.fetching = True
        def query():
            # La recette HTTPS isole les fichiers comme la démo, mais reste
            # authentifiée avec le transport du client Windows.
            return (client.call("notes", params) if client.preview and callable(getattr(client, "call", None))
                    else client.api.send(op="desktop-notes", **params))
        def display(result):
            if not self.active():
                return
            self.fetching = False
            if self.token != token:
                self.fetch()
                return
            data, error = result
            if (not data or data.get("id") != key or data.get("detail") != token[0]
                    or (type(data.get("aiRevision")) is int and data["aiRevision"] < token[1])
                    or (data.get("unchanged") and (not check or data.get("aiRevision") != token[1]))):
                self.feedback = error or "Notes non synchronisées. Nouvelle lecture au prochain contrôle."
                self.feedback_tone = "red" if error else "orange"
                self.failures += 1
                self.retry_at = time.monotonic() + (3, 10, 30, 60)[min(self.failures - 1, 3)]
            else:
                # JSON omet ces champs dès la fin d'une attente ou d'un quota.
                if data.get("aiState"):
                    self.publication.update(aiAfter=None, aiPosition=None)
                self.publication.update({k:data[k] for k in NOTE_FIELDS if k in data})
                self.loaded = self.token = (token[0], self.publication.get("aiRevision") or 0)
                self.retry_at = self.failures = 0
                self.feedback = ""
                if not data.get("unchanged"):
                    self.extract(data)
            self.show_text()
        # Une fermeture suivie d’une réouverture ne doit pas abandonner la nouvelle lecture.
        self.win.submit("notes-" + uuid4().hex, lambda:_call(query), display)

    def extract(self, data):
        p = self.publication
        kind = data.get("aiKind") or p.get("aiKind")
        state = data.get("aiState") or p.get("aiState") or p.get("aiStatus")
        if state == "partial":
            kind = "partial"
        self.texts = {"original":_plain(data.get("original")), "summary":_render(data.get("summaryNotes")),
                      "full":_render(data.get("fullNotes"))}
        notes = _render(data.get("notes"))
        if notes:
            if kind in KINDS and not self.texts.get(kind) and state in ("ready", "partial"):
                self.texts[kind] = notes
            elif not kind and not self.texts["original"]:
                self.texts["original"] = notes
            elif not kind and p.get("aiStatus") == "ready":
                self.texts["full"] = notes
        self.texts = {k:v for k,v in self.texts.items() if isinstance(v, str) and v}

    def choose(self, kind):
        if kind in self.texts:
            self.wanted = kind
            self.feedback = ""
            self.show_text()
        elif kind == "original":
            self.wanted = kind
            self.loaded = None
            self.fetch()
        else:
            self.request(kind)

    def locked(self):
        return time.monotonic() < self.win.translation_limits.get(self.key, 0)

    def request(self, kind):
        if (self.locked() or self.requesting or self.publication.get("withdrawn") or not self.token
                or "translation-" + self.key in self.win.pending):
            return
        self.requesting = True
        self.feedback = "Envoi de la demande…"
        self.feedback_tone = "blue"
        self.show_text()
        client = self.win.client
        def send():
            return client.change(kind="translationRequest", target=self.key, value=kind)
        def done(result):
            _, error = result
            expiry = time.monotonic() + (5 if error else 20)
            self.win.translation_limits[self.key] = expiry
            if self.active():
                self.requesting = False
                self.feedback = error or "Demande transmise au relais."
                self.feedback_tone = "red" if error else "green"
                if not error:
                    self.wanted = kind if kind != "retry" else None
                    self.poll_count = 0
                self.show_text()
            if not error:
                self.win.refresh()
        self.win.submit("translation-" + self.key, lambda:_call(send), done)

    def copy_text(self):
        if self.rendered and self.rendered != "original":
            QApplication.clipboard().setText(self.body.toPlainText())
            self.feedback = "Traduction copiée."
            self.feedback_tone = "green"
            self.show_text()

    def show_text(self):
        p = self.publication
        mode = self.preferences["mode"]
        options = [self.wanted, mode, p.get("aiKind"), "partial", "simple", "full", "summary", "original"]
        selected = next((key for key in options if self.texts.get(key)), None)
        if p.get("withdrawn"):
            content = "Publication retirée."
        elif not selected:
            content = ("Chargement des notes…" if self.fetching else "Notes temporairement indisponibles."
                       if self.failures else "Aucune note de publication.")
        else:
            content = self.texts[selected]
            if selected != "original" and not self.preferences["keepOriginal"]:
                self.texts.pop("original", None)
        if self.displayed != content or selected != self.rendered:
            self.displayed = content
            self.headings.translated = selected not in (None, "original")
            self.body.setPlainText(content)
        self.rendered = selected
        self.kind.setText(KINDS.get(selected, "Publication"))
        label, color = ("", DIM) if mode == "original" or p.get("withdrawn") else status(p)
        notice(self.state,label,next((key for key,value in COLORS.items() if value==color),"gray"))
        self.hint.setVisible(bool(self.feedback))
        notice(self.hint,self.feedback,self.feedback_tone)
        state = p.get("aiState") or p.get("aiStatus")
        if not self.pending() or self.fetching:
            self.poll_timer.stop()
        elif not self.poll_timer.isActive():
            delay = max(POLL_MS[self.poll_count], int(1000 * (self.retry_at - time.monotonic())))
            self.poll_timer.start(delay)
        allowed = (mode != "original" and bool(self.token) and not self.locked() and not self.requesting
                   and not self.fetching and state not in ("queued", "working", "retry", "quota", "original"))
        self.retry.setEnabled(allowed and state != "ready")
        self.copy.setEnabled(selected not in (None, "original"))
        for name, b in self.controls.items():
            present = name in self.texts or (name == "original" and bool(self.token))
            b.setEnabled(present or allowed)
            style = "active" if name == selected else ""
            if b.objectName() != style:
                b.setObjectName(style)
                b.style().unpolish(b)
                b.style().polish(b)


def _row(col, title, field):
    row, h = line(True)
    h.addWidget(text(title, 14, INK, wrap=True), 1)
    h.addWidget(field)
    field.setAccessibleName(title)
    col.addWidget(row)


class Preferences:
    """Un envoi unique pour l’ensemble des réglages, aucun envoi à l’ouverture."""
    def __init__(self, win, repo=None):
        self.win = win
        self.target = repo["id"] if repo else "global"
        self.box, layout = win.dialog(TITLE, 607)
        self.saving = False
        self.fields = {}
        self.local = None
        if repo:
            layout.addWidget(text(repo["name"], 15, win.accent, True, elide=True))
            self.local = Switch(False, self.validate, win.accent)
            _row(layout, "Personnaliser ce dépôt", self.local)
        else:
            layout.addWidget(text("Préférences communes à Windows et à l’iPhone", 13, DIM, wrap=True))
        card = self.card = Card(pad=15)
        layout.addWidget(card)
        for key, title, choices in (("mode", "Traitement des notes", MODES), ("detail", "Détail du résumé", DETAILS)):
            field = self.fields[key] = ComboBox()
            for value, label in choices.items():
                field.addItem(label, value)
            field.currentIndexChanged.connect(self.validate)
            _row(card.col, title, field)
        for key, title, lo, hi in (("simpleAt", "Simplifier à partir de", 200, 10000),
                                   ("summaryAt", "Résumer au-delà de", 500, 50000)):
            field = self.fields[key] = NumberField()
            field.setRange(lo, hi)
            field.setSingleStep(100)
            field.setSuffix(" caractères")
            field.setMinimumWidth(199)
            field.valueChanged.connect(self.validate)
            _row(card.col, title, field)
        for key, title in (("preferStars", "Priorité aux favoris"),
                           ("keepOriginal", "Conserver le texte original sur cet appareil")):
            field = self.fields[key] = Switch(True, self.validate, win.accent)
            _row(card.col, title, field)
        card.col.addWidget(text("Les nouveautés sont prioritaires. Les anciennes publications sont traduites "
                                "à l’ouverture de leur fiche. Le texte original reste consultable.",
                                12, DIM, wrap=True))
        self.message = text("", 13, COLORS["orange"], wrap=True)
        layout.addWidget(self.message)
        self.reload = button("Relire les réglages synchronisés", lambda:self.load(win.data), "update")
        layout.addWidget(self.reload)
        row, h = line(True)
        h.addWidget(button("Annuler", self.box.reject))
        h.addStretch()
        self.save = button("Enregistrer", self.apply, "check", "main")
        h.addWidget(self.save)
        layout.addWidget(row)
        self.load(win.data)
        _watch(win, self.box, self.sync)
        self.box.open()

    def snapshot(self, data):
        repo = _repo(data, self.target) if self.local is not None else {}
        values = _prefs(data, repo)
        custom = repo.get("translationPrefs") is not None or repo.get("translate") is False
        return values, custom

    def load(self, data):
        self.loading = True
        self.before = self.snapshot(data)
        values, custom = self.before
        if self.local is not None:
            self.local.setChecked(custom)
        self.conflict = False
        self.reload.hide()
        for key, field in self.fields.items():
            if isinstance(field, ComboBox):
                field.setCurrentIndex(max(0, field.findData(values[key])))
            elif isinstance(field, NumberField):
                field.setValue(values[key])
            else:
                field.setChecked(values[key])
        self.loading = False
        self.validate()

    def sync(self, data):
        if self.saving or self.before == self.snapshot(data):
            return
        if self.dirty():
            self.conflict = True
            self.reload.show()
            self.validate()
        else:
            self.load(data)

    def read(self):
        if self.local is not None and not self.local.isChecked():
            return None
        return {key:(field.currentData() if isinstance(field, ComboBox) else
                     field.value() if isinstance(field, NumberField) else field.isChecked())
                for key, field in self.fields.items()} | dict(preferNew=True, backfill=False)

    def dirty(self):
        values, custom = self.before
        return self.read() != (values if custom or self.local is None else None)

    def validate(self, *_):
        if getattr(self, "loading", True) or self.saving:
            return
        values = self.read()
        self.card.setEnabled(values is not None)
        for key in ("simpleAt", "summaryAt"):
            self.fields[key].setEnabled(bool(values and values["mode"] == "auto"))
        issue = ""
        if self.conflict:
            issue = "Les préférences ont changé sur un autre appareil. Relis-les avant d’enregistrer."
        elif values and values["summaryAt"] <= values["simpleAt"]:
            issue = "Le seuil du résumé doit dépasser celui de la simplification."
        notice(self.message,issue,"orange")
        self.message.setVisible(bool(issue))
        self.save.setEnabled(not issue and self.dirty())

    def apply(self):
        if self.saving or not self.save.isEnabled():
            return
        client, target, values = self.win.client, self.target, self.read()
        if "translation-settings-" + target in self.win.pending:
            notice(self.message,"Synchronisation des préférences en cours.","blue")
            self.message.show()
            return
        self.saving = True
        self.save.setEnabled(False)
        self.card.setEnabled(False)
        if self.local is not None:
            self.local.setEnabled(False)
        notice(self.message,"Synchronisation des préférences…","blue")
        self.message.show()
        def send():
            return client.change(kind="translationSettings", target=target, value=values)
        def done(result):
            _, error = result
            if self.box in self.win.translation_views:
                if error:
                    self.saving = False
                    if self.local is not None:
                        self.local.setEnabled(True)
                    self.validate()
                    notice(self.message,error,"red")
                    self.message.show()
                else:
                    self.box.accept()
            if not error:
                self.win.refresh()
        self.win.submit("translation-settings-" + target, lambda:_call(send), done)


def _qty(n, unit=""):
    if type(n) not in (int, float) or not isfinite(n) or n < 0:
        return "—"
    return f"{n:,.2f}".replace(",", " ").rstrip("0").rstrip(".").replace(".", ",") + unit


def diagnostic(win):
    box, layout = win.dialog("Diagnostic · Traduction et résumés", 586)
    fields = {}
    for section, metrics in (
            ("Activité du relais", (("translated", "Traductions aujourd’hui"), ("summaries", "Résumés aujourd’hui"),
                                  ("waiting", "En attente"), ("errors", "En erreur"), ("retries", "Nouvelles tentatives"),
                                  ("averageMs", "Temps moyen"), ("lastSuccess", "Dernier succès"),
                                  ("lastError", "Dernière erreur"))),
            ("Workers AI · estimations du relais", (("calls", "Appels aujourd’hui"),
                    ("neurons", "Consommation estimée"), ("remaining", "Budget interne restant"),
                    ("limit", "Plafond interne quotidien"), ("resetAt", "Réinitialisation du budget")))):
        card = Card(pad=14, gap=7)
        card.col.addWidget(text(section, 15, INK, True))
        for key, title in metrics:
            value = fields[key] = text("—", 13, win.accent, True)
            _row(card.col, title, value)
        layout.addWidget(card)
    if win.client.preview and callable(getattr(win.client, "call", None)):
        layout.addWidget(text("Démonstration locale sans appel à Workers AI.", 12, DIM, wrap=True))
    layout.addWidget(text("Les compteurs et le budget interne de Release Tracker ne mesurent pas le quota officiel de Cloudflare. "
                          "Heures affichées sur ce PC. Un tiret indique une donnée indisponible.", 12, DIM, wrap=True))
    layout.addWidget(button("Fermer", box.accept))
    def sync(data):
        stats = data.get("translationStats") or {}
        for key, label in fields.items():
            value = stats.get(key)
            if key in ("lastSuccess", "lastError", "resetAt"):
                label.setText(_when(value))
            else:
                label.setText(_qty(value, {"averageMs":" ms", "neurons":" neurones", "remaining":" appels",
                                           "limit":" appels"}.get(key, "")))
    sync(win.data)
    _watch(win, box, sync)
    box.open()
