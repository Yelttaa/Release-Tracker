"""Tests du client configuré et de ses dialogues, sans fenêtre ou icône visible."""
import os
import queue
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch,Mock
import Receiver as rt


@unittest.skipUnless(os.name=="nt","Client Qt Windows")
class Client(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["QT_QPA_PLATFORM"]="offscreen"
        import desktop65
        cls.ui=desktop65
        cls.app=desktop65.application()
        if cls.app.platformName()!="offscreen":raise AssertionError("Plateforme non isolée")

    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home=Path(temp.name)
        cfg=patch.multiple(rt,root=home,dispatch_file=home/"Dispatch.dat",preferences={},completed={},
                           journal=home/"log",history_path=home/"History.dat",manager=None,tray_image=None,
                           startup=Mock(return_value=False),build_opener=Mock(side_effect=AssertionError),
                           save_desktop_settings=Mock(),history=Mock(return_value=[]))
        cfg.start()
        self.addCleanup(cfg.stop)

    def test_native_background_is_lazy(self):
        stop=threading.Event()
        observed=[]
        def tray(stop,requests,preview):
            observed.append((preview,requests.empty()))
            stop.set()
        with patch.object(rt,"tray",side_effect=tray),patch.object(rt,"auto",True), \
             patch.object(self.ui,"application") as application,patch.object(rt,"instance",None):
            rt.desktop(stop,os.urandom(18).hex())
            application.assert_not_called()
            self.assertEqual(observed,[(False,True)])

    def test_french_glyphs(self):
        from PySide6.QtGui import QFontMetrics
        metrics=QFontMetrics(self.app.font())
        self.assertTrue(all(metrics.inFontUcs4(ord(c)) for c in "Dépôts · Vérifier l’aperçu à Noël"))

    def panel(self):
        panel=self.ui.Window(rt,threading.Event(),queue.Queue(),os.urandom(18).hex(),True)
        panel.setAttribute(self.ui.Qt.WA_DontShowOnScreen,True)
        panel.refresh_at=time.monotonic()+3600
        self.addCleanup(panel.shutdown)
        panel.resize(975,724)
        panel.show()
        self.app.processEvents()
        return panel

    def test_configured_client_dashboard_pages_and_settings(self):
        panel=self.panel()
        self.assertFalse(panel.demo)
        self.assertFalse(panel.compatible())
        panel.stamp,panel.rows,panel.alerts=rt.demo_data(int(time.time()))
        for row in panel.rows:row[3]["protocol"]=65
        panel.pictures["demo"]=self.ui.QPixmap(20,20)
        self.assertTrue(panel.compatible())
        panel.stamp-=3600
        self.assertFalse(panel.compatible())
        panel.edits={row[0].lower() for row in panel.rows}
        panel.stamp=int(time.time())
        self.assertFalse(panel.compatible())
        with patch.object(self.ui.model,"avatar",return_value=b""):
            for page in range(9):
                panel.navigate(page)
                panel.tick()
                self.app.processEvents()
                self.assertFalse(panel.grab().isNull())
            for group in range(len(self.ui.GROUPS)):
                panel.settings(group)
                self.app.processEvents()
                self.assertFalse(panel.grab().isNull())
        rt.startup.assert_called_with(None)
        rt.build_opener.assert_not_called()

    def test_startup_switch_confirmation_after_navigation(self):
        panel=self.panel()
        pending=[]
        def defer(key,work,done):
            self.assertEqual(key,"startup")
            panel.pending.add(key)
            pending.append((work,done))
        def finish():
            work,done=pending.pop()
            panel.pending.remove("startup")
            done(work())
        with patch.object(panel,"submit",side_effect=defer):
            panel.settings(0)
            panel.settings(1)
            panel.settings(0)
            self.assertEqual(len(pending),1)
            switch,caption=panel.startup_widgets
            self.assertFalse(switch.isEnabled())
            finish()
            self.assertTrue(switch.isEnabled())
            rt.startup.return_value=True
            switch.click()
            self.assertFalse(switch.isChecked())
            finish()
            self.assertTrue(switch.isChecked())
            self.assertTrue(panel.cfg["startup"])
            rt.startup.side_effect=OSError()
            switch.click()
            finish()
            self.assertTrue(switch.isHidden())
            self.assertIn("non confirmé",caption.text())
            self.assertTrue(panel.cfg["startup"])
            self.assertEqual([c.args[0] for c in rt.startup.call_args_list],[None,True,False])

    def test_windows_notification_actions_and_queue(self):
        from PySide6.QtWidgets import QAbstractButton
        from test_tracker import release
        panel=self.panel()
        item=release(1)
        link=item["html_url"]
        panel.alerts=[["demo",int(time.time()),"Demo","Version stable\n"+link]]
        panel.navigate(4)
        panel.cfg["inbox"]=[[int(time.time()),"test"]]
        panel.tick()
        self.assertEqual(panel.inbox_count,1)
        original=item["assets"]
        for assets in ([],original):
            panel.navigate(4)
            labels=[]
            timer=self.ui.QTimer()
            timer.setInterval(40)
            start=time.monotonic()
            def inspect():
                dlg=self.app.activeModalWidget()
                if not dlg:return
                if time.monotonic()-start>3:
                    dlg.reject()
                    return
                panel.tick()
                if panel.pending:return
                timer.stop()
                buttons=dlg.findChildren(QAbstractButton)
                labels.extend(b.text().strip() for b in buttons)
                download=next((b for b in buttons if b.text().strip()=="Télécharger le ZIP"),None)
                if download:download.click()
                else:dlg.reject()
            timer.timeout.connect(inspect)
            with patch.object(rt,"read_url",return_value=dict(item,assets=assets)), \
                 patch.object(rt,"enqueue",return_value="ZIP ajouté à la file") as enqueue:
                timer.start()
                try:panel.open_event(panel.filtered_events[0])
                finally:timer.stop()
                self.assertIn("Publication GitHub",labels)
                self.assertFalse(any("sur PC" in label or "sur mon PC" in label for label in labels))
                self.assertEqual(labels.count("Télécharger le ZIP"),int(bool(assets)))
                if assets:
                    enqueue.assert_called_once_with(assets[0]["browser_download_url"],False)
                    self.assertEqual(panel.page,3)
                else:enqueue.assert_not_called()

    def test_private_dialogs_cancel_without_effect(self):
        from PySide6.QtWidgets import QInputDialog,QMessageBox
        panel=self.panel()
        def cancel(action,expected):
            checked=[]
            def close():
                dlg=self.app.activeModalWidget()
                if dlg:
                    checked.append(isinstance(dlg,expected))
                    dlg.reject()
            self.ui.QTimer.singleShot(60,close)
            action()
            self.assertEqual(checked,[True])
        with patch.object(rt,"token_status") as token:
            cancel(lambda:panel.credential("replace"),QInputDialog)
            cancel(panel.expiry,QInputDialog)
            cancel(panel.forget_token,QMessageBox)
            token.assert_not_called()
        rt.build_opener.assert_not_called()
