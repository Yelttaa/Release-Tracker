"""Deuxième interface du test local, sans fenêtre affichée ni accès au profil de production."""
from pathlib import Path
import json
import sys
import os
import time
import re

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ["QT_QPA_PLATFORM"]="offscreen"
import desk71
from PySide6.QtWidgets import QPushButton, QLabel
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt

port=int(sys.argv[1])
client=desk71.Demo.__new__(desk71.Demo)
client.origin="http://127.0.0.1:"+str(port)
client.cookie=sys.stdin.readline().strip()
assert re.fullmatch(r"[\w-]{43}",client.cookie)
app=desk71.application()
win=desk71.Unified(client)
win.setAttribute(Qt.WA_DontShowOnScreen,True)
win.resize(1270,810)
win.show()
win.sync_timer.stop()
win.timer.stop()
win.received(client.load())
version=desk71.updater71.display_version()
assert f"V{version} Unified" in win.windowTitle()
assert any(label.text().strip()==f"v{version}   •   Unified" for label in win.sidebar.findChildren(QLabel))
assert win.data["counts"]["stars"]==13
assert win.data["counts"]["installed"]==12
assert win.data["counts"]["updates"]==len(win.updates())
for k,widget in win.figures.items():assert widget.text()==str(win.data["counts"][k])
win.navigate(1)
QTest.qWait(240)
from inspect_ui71 import review_all
bulk=review_all(win)
QTest.qWait(130)
assert len(bulk.findChildren(desk71.QComboBox))==win.data["counts"]["tracked"]
bulk.grab().save(".local/qt71-associations.png")
bulk.reject()
i=next(i for i,row in enumerate(win.visible) if row[3]["source"]["id"]=="r0")
win.detail(win.visible[i])
QTest.qWait(150)
win.details.grab().save(".local/qt71-detail.png")
win.details.reject()

# La sélection de deux fichiers produit une commande atomique.
from PySide6.QtCore import QTimer
picked=[]
def select_pair():
    dialog=app.activeModalWidget()
    if not dialog:return
    try:
        options=dialog.findChildren(desk71.QCheckBox)
        assert len(options)==2
        confirm=next(b for b in dialog.findChildren(QPushButton) if b.text()=="Télécharger")
        options[0].click()
        assert not confirm.isEnabled()
        for option in options:option.click()
        assert confirm.isEnabled()
        dialog.grab().save(".local/qt712-files.png")
        confirm.click()
    finally:
        if dialog.isVisible():dialog.reject()

QTimer.singleShot(100,select_pair)
win.request_files(dict(id="batch",file="atlas.asi",archives=[
    dict(file="atlas.asi",asset=11,size=1.5),dict(file="atlas.ini",asset=12,size=.001)]),queue=picked)
assert picked==[desk71.action("download","batch",[11,12])]
star=win.tree.cellWidget(i,0).findChild(QPushButton)
star.click()
for _ in range(40):
    win.tick()
    QTest.qWait(60)
    if not win.pending:break
assert client.load()["counts"]["stars"]==14
win.received(client.load())
for page in range(9):
    win.navigate(page)
    QTest.qWait(240)
    win.grab().save(f".local/qt71-{page}.png")
win.settings(1)
QTest.qWait(170)
win.grab().save(".local/qt71-reglages.png")
assert any(b.text()=="Version précédente" and not b.isEnabled() for b in win.findChildren(QPushButton))
win.shutdown()
print("Qt et mobile • lecture du favori, compteurs, modification inverse et dix rendus vérifiés")
