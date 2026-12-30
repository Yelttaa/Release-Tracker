"""Client Qt hors écran, profil temporaire et transport limité à la boucle locale."""
import os
from pathlib import Path
import re
import sys
import tempfile
import threading
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ["QT_QPA_PLATFORM"]="offscreen"
os.environ["NO_PROXY"]="127.0.0.1"
import desk71
import translation72
import unified71
import windows
from PySide6.QtWidgets import QComboBox,QDialog,QPushButton,QScrollArea
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from shiboken6 import isValid


class Loopback(windows.Transport):
    def __init__(self):
        port=int(sys.argv[1])
        assert 0<port<=65535
        self.origin=f"http://127.0.0.1:{port}"
        self.credential=sys.stdin.readline().strip()
        assert re.fullmatch(r"[\w-]{43}",self.credential)


def wait():
    for _ in range(160):
        win.tick()
        QTest.qWait(30)
        if not win.pending and not win.busy:return
    raise AssertionError("Le client Qt attend toujours le relais local.")


def row():
    return win.data["repos"][0]


def translations(repo,simple,summary,detail,update=None):
    form=translation72.Preferences(win,repo)
    QTest.qWait(90)
    assert form.fields["simpleAt"].value()==simple
    assert form.fields["summaryAt"].value()==summary
    assert form.fields["detail"].currentData()==detail
    assert form.fields["mode"].currentData()=="auto"
    if repo is not None:assert form.local.isChecked()==("translationPrefs" in repo)
    assert not form.save.isEnabled()
    if update is None:
        form.box.reject()
        return
    if update=="inherit":
        form.local.click()
    else:
        new_simple,new_summary,level=update
        form.fields["simpleAt"].setValue(new_simple)
        form.fields["summaryAt"].setValue(new_summary)
        field=form.fields["detail"]
        field.setCurrentIndex(field.findData(level))
    QTest.qWait(100)
    assert form.save.isEnabled()
    if repo and update!="inherit":
        assert form.box.grab().save(".local/qt72-paired-translation.png")
    form.save.click()
    wait()
    assert not isValid(form.box) or not form.box.isVisible()
    win.received(client.load())


def cleanup(expected,change=...):
    dialog=win.download_preferences(row())
    QTest.qWait(100)
    fields={c.accessibleName():c for c in dialog.findChildren(QComboBox)}
    combo=fields["Nettoyage des dossiers temporaires"]
    folder=fields["Ouvrir le dossier après téléchargement"]
    mode={None:None,48:False,0:True}
    assert combo.currentData()==expected
    assert folder.currentData() is mode[expected]
    if change is ...:
        dialog.reject()
        return
    folder.setCurrentIndex(next(i for i in range(folder.count()) if folder.itemData(i) is mode[change]))
    combo.setCurrentIndex(next(i for i in range(combo.count()) if combo.itemData(i)==change))
    assert combo.currentData()==change
    area=next(a for a in dialog.findChildren(QScrollArea) if a.isAncestorOf(combo))
    area.ensureWidgetVisible(combo,20,60)
    QTest.qWait(60)
    if change==0:assert dialog.grab().save(".local/qt73-paired-downloads.png")
    next(b for b in dialog.findChildren(QPushButton) if b.text()=="Enregistrer").click()
    wait()
    win.received(client.load())
    overrides=row().get("downloads73") or {}
    assert overrides.get("cleanupHours")==change
    assert overrides.get("openFolder") is mode[change]


with tempfile.TemporaryDirectory(prefix="rt72-paired-") as root:
    agent=SimpleNamespace(api=Loopback(),root=Path(root),settings={},jobs={})
    client=unified71.Client(agent,threading.Event())
    # Garder le vrai chargement et les envois du client. L'interface de prévisualisation
    # empêche tout enregistrement dans le profil ou démarrage des automatismes Windows.
    client.preview=True
    app=desk71.application()
    win=desk71.Unified(client)
    win.setAttribute(Qt.WA_DontShowOnScreen,True)
    win.resize(1320,908)
    win.show()
    win.sync_timer.stop()
    win.timer.stop()
    try:
        for line in sys.stdin:
            command=line.strip()
            win.received(client.load())
            assert row()["repoType"]=="mod"
            if command=="initial":
                translations(None,1500,3000,"balanced")
                translations(row(),1500,3000,"balanced")
                cleanup(None)
            elif command=="edit":
                translations(None,1200,3400,"long", (1500,3000,"balanced"))
                translations(row(),1400,4300,"long",(1700,5300,"short"))
                cleanup(48,0)
            elif command=="reset":
                translations(row(),1700,5300,"short","inherit")
                cleanup(0,None)
            elif command=="verify":
                translations(row(),1500,3000,"balanced")
                cleanup(None)
            elif command=="withdraw":
                assert win.data["pc"] is False
                assert [c["asset"] for c in win.data["commands"]]==[117]
                win.navigate(3)
                QTest.qWait(100)
                next(b for b in win.job_area.findChildren(QPushButton) if b.isVisible() and b.text()=="Annuler").click()
                wait()
                assert win.data["commands"]==[]
            elif command=="request":
                win.send(desk71.action("download","gh-9",117))
                wait()
                assert [c["asset"] for c in win.data["commands"]]==[117]
            elif command=="empty":
                assert not win.data["commands"] and not win.data["jobs"]
            else:
                raise AssertionError("Étape de vérification inattendue.")
            print("ok-"+command,flush=True)
    finally:
        win.shutdown()
