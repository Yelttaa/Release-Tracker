"""Rendu depuis les widgets Qt fictifs, sans accès au bureau ni au profil."""
import sys
import notes65
import json
import queue
import threading
import zipfile
from pathlib import Path
from unittest.mock import patch
import Receiver as rt
from desktop65 import Window,application,Qt,QTimer,QApplication
from PySide6.QtGui import QPixmap,QPainter,QColor

app=application()
out=Path("preview65")
out.mkdir(exist_ok=True)
pages=[int(v) for v in sys.argv[1:]] or list(range(9))
errors=[]
sys.excepthook=lambda kind,error,trace:errors.append(kind.__name__)


def screenshot(widget,name):
    pix=widget.grab()
    assert not pix.isNull() and pix.save(str(out/(name+".png")))
    return pix


with patch.object(rt,"build_opener",side_effect=AssertionError) as net, patch.object(rt,"protect",side_effect=AssertionError) as dpapi:
    if 4 in pages:
        (out/"iphone.json").write_text(json.dumps(notes65.examples(True)),encoding="utf-8")
    ui=Window(rt,threading.Event(),queue.Queue(),None,True)
    ui.setAttribute(Qt.WA_DontShowOnScreen,True)
    def capture_details():
        dialog=QApplication.activeModalWidget()
        if dialog:screenshot(dialog,"fiche")
        if dialog:dialog.reject()

    for full in (True,False):
        ui.resize(1320,864) if full else ui.resize(975,724)
        sheet=QPixmap(1470,1100 if not full else 972)
        sheet.fill(QColor("#263440"))
        painter=QPainter(sheet)
        for i in pages:
            ui.hide()
            if i==3:
                for n,row in enumerate(ui.rows[:2]):
                    ui.sim[row[3]["archive"]]=dict(total=64000000,received=18200000+n*20000000,
                                speed=0,state="En pause" if n else "En cours",integrity="En attente")
                    if n:ui.sim[row[3]["archive"]].update(state="Extraction en cours",expanded=80000000,unpacked=46000000)
            else:ui.sim.clear()
            ui.navigate(i)
            ui.show()
            for _ in range(4):app.processEvents()
            pix=screenshot(ui,str(i) if full else "compact-"+str(i))
            sample=pix.scaledToWidth(484,Qt.SmoothTransformation)
            sample.setDevicePixelRatio(1)
            painter.drawPixmap(490*(i%3),(366 if not full else 324)*(i//3),sample)
        painter.end()
        assert sheet.save(str(out/("pages.png" if full else "compact.png")))
    if 4 in pages:
        for i in range(3):
            ui.hide()
            ui.show_sample(i)
            ui.show()
            for _ in range(4):app.processEvents()
            from PySide6.QtWidgets import QAbstractButton
            buttons=[b for b in ui.holder.findChildren(QAbstractButton) if b.isVisible()]
            labels=[b.text().strip() for b in buttons]
            assert not any("sur PC" in label or "sur mon PC" in label for label in labels)
            assert labels.count("Télécharger le ZIP")==int(i!=2)
            screenshot(ui,"iphone"+str(i))
            if i==0:
                buttons[labels.index("Télécharger le ZIP")].click()
                assert ui.page==3 and ui.jobs()
                ui.sim.clear()
        ui.hide()
        ui.show_sample(3)
        ui.show()
        def verify_windows():
            dialog=QApplication.activeModalWidget()
            if dialog:
                from PySide6.QtWidgets import QAbstractButton
                labels=[b.text().strip() for b in dialog.findChildren(QAbstractButton)]
                screenshot(dialog,"windows")
                dialog.reject()
                assert "Télécharger le ZIP" in labels and "Publication GitHub" in labels
                assert not {"🖥️ Ouvrir sur PC","📥 ZIP sur PC"}.intersection(labels)
        QTimer.singleShot(170,verify_windows)
        QTimer.singleShot(1000,lambda:QApplication.activeModalWidget() and QApplication.activeModalWidget().reject())
        ui.open_event(ui.filtered_events[0])
    if 1 in pages:
        ui.hide()
        ui.navigate(1)
        ui.show()
        QTimer.singleShot(170,capture_details)
        QTimer.singleShot(800,lambda:QApplication.activeModalWidget() and QApplication.activeModalWidget().reject())
        ui.detail(ui.rows[1])
    if 8 in pages:
        ui.hide()
        ui.resize(1140,880)
        ui.settings(3)
        ui.show()
        for _ in range(5):app.processEvents()
        screenshot(ui,"extraction")
        def verify_options():
            dialog=QApplication.activeModalWidget()
            if dialog:
                from PySide6.QtWidgets import QCheckBox
                from art65 import Switch
                fields=dialog.findChildren(Switch)
                defaults=next(b for b in dialog.findChildren(QCheckBox) if b.text())
                defaults.setChecked(False)
                screenshot(dialog,"options")
                dialog.accept()
                assert len(fields)==5 and all(f.isEnabled() and f.isChecked() for f in fields)
        QTimer.singleShot(100,verify_options)
        QTimer.singleShot(800,lambda:QApplication.activeModalWidget() and QApplication.activeModalWidget().reject())
        ui.archive_settings(ui.rows[0])
        assert ui.rows[0][0].lower() in ui.cfg["archive_rules"]
        ui.hide()
        ui.tab(1)
        ui.show()
        for _ in range(4):app.processEvents()
        screenshot(ui,"historique-zip")
    ui.shutdown()
    net.assert_not_called()
    dpapi.assert_not_called()
if errors:raise RuntimeError(errors)
if len(pages)==9:
    with zipfile.ZipFile(out/"Captures-V6.5.zip","w") as archive:
        for i,title in enumerate(["Vue-ensemble","Depots","Mises-a-jour","Telechargements","Notifications","Historique","Sauvegardes","Statistiques","Parametres"]):
            archive.write(out/f"{i}.png",f"{i+1}-{title}.png")
        archive.write(out/"fiche.png","Fiche.png")
        archive.write(out/"windows.png","Windows.png")
        for name in ("extraction","options","historique-zip"):
            archive.write(out/(name+".png"),name+".png")
        for i in range(3):archive.write(out/f"iphone{i}.png",f"Notification-{i+1}.png")
