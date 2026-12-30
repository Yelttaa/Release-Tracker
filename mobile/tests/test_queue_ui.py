"""Parcours de la file de téléchargements avec un relais fictif et Qt hors écran."""
import datetime as dt
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.error import HTTPError


@unittest.skipUnless(sys.platform=="win32","Client Qt pour Windows")
class QueueUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        cls.addClassCleanup(sys.path.pop,0)
        with patch.dict(os.environ,QT_QPA_PLATFORM="offscreen"):
            import desk71
            cls.app=desk71.application()
        cls.ui=desk71

    def setUp(self):
        win=self.win=self.ui.Unified(SimpleNamespace(preview=True))
        self.addCleanup(win.shutdown)
        win.sync_timer.stop()
        win.timer.stop()
        win.show()
        self.at=int(dt.datetime(2025,9,10,9,15).timestamp()*1000)
        files=[dict(id=f"r{i}",tag=f"v{i}",at=self.at,file="exemple.asi",size=2)
               for i in [3,2,1]]
        source=dict(id="demo",name="Atlas",repo="exemple/Atlas",repoType="mod",active=True,star=True,
                    summary=dict(status="Mise à jour",tag="v3",stable="v3",update=True),releases=files)
        self.one=dict(id="a",kind="download",target="r2",tag="v2",file="exemple.asi",requestedAt=self.at)
        self.two=dict(self.one,id="b",target="r1",tag="v1",file="exemple.ini")
        self.other=dict(self.one,id="other",kind="open")
        self.sent=dict(self.one,id="sent",file="envoyé.zip",sent=True)
        self.data=dict(last=0,repos=[source],jobs=[],prefs={},counts={},pc=False,
                       commands=[self.one,self.other,self.sent,self.two])
        win.received(self.data)
        win.navigate(3)
        self.settle()

    def settle(self):
        for _ in range(4):self.app.processEvents()

    def labels(self):
        from PySide6.QtWidgets import QLabel
        return " ".join(x.text() for x in self.win.job_area.findChildren(QLabel) if x.isVisible())

    def buttons(self,title):
        from PySide6.QtWidgets import QPushButton
        return [b for b in self.win.job_area.findChildren(QPushButton) if b.isVisible() and b.text()==title]

    def test_only_pending_downloads_have_controls(self):
        self.assertIn("En attente de connexion du PC",self.labels())
        self.assertIn("10/09/2025 à 09:15",self.labels())
        self.assertNotIn("expir",self.labels().lower())
        self.assertNotIn("Aucun transfert",self.labels())
        self.assertEqual(len(self.buttons("Annuler")),2)
        self.assertLess(self.labels().index("exemple.asi"),self.labels().index("exemple.ini"))
        with patch.object(self.win,"send") as send:
            self.buttons("Annuler")[1].click()
            send.assert_called_once_with(self.ui.action("withdraw","b"))
        self.win.received(dict(self.data,pc=True,commands=[self.sent,self.other]))
        self.settle()
        self.assertIn("Transmise au PC",self.labels())
        self.assertFalse(self.buttons("Annuler"))
        self.assertFalse(self.buttons("Annuler toutes les demandes"))
        self.win.received(dict(self.data,pc=True,commands=[]))
        self.settle()
        self.assertIn("Aucun transfert",self.labels())

    def test_group_only_cancels_the_confirmed_snapshot(self):
        box=self.ui.QMessageBox
        def while_open(*args):
            self.win.received(dict(self.data,commands=[*self.data["commands"],dict(self.one,id="new")]))
            return box.Yes
        with patch.object(self.win,"send") as send:
            with patch.object(box,"question",return_value=box.No):
                self.buttons("Annuler toutes les demandes")[0].click()
                send.assert_not_called()
            with patch.object(box,"question",side_effect=while_open):
                self.buttons("Annuler toutes les demandes")[0].click()
                send.assert_called_once_with(self.ui.action("withdrawAll","downloads",["a","b"]))

    def test_old_snapshot_reloads_after_withdraw_conflict(self):
        err=HTTPError("https://example.invalid",409,"conflit",{},None)
        with patch.object(self.win.client,"change",create=True,side_effect=err), \
                patch.object(self.win,"submit",side_effect=lambda key,work,done:done(work())), \
                patch.object(self.win,"refresh") as reload:
            self.win.busy=True
            self.buttons("Annuler")[0].click()
            self.assertTrue(self.win.reload_queue)
            self.win.received(self.data)
            self.assertFalse(self.win.reload_queue)
            self.assertTrue(reload.called)
            self.assertIn("La file a changé",self.win.toast.text())

    def test_asset_identity_survives_same_filename_and_new_release(self):
        release=dict(self.data["repos"][0]["releases"][1],asset=77)
        prior=dict(self.one,asset=75)
        self.win.received(dict(self.data,commands=[prior]))
        picked=[]
        self.win.request_files(release,queue=picked)
        self.assertEqual(picked,[self.ui.action("download","r2",77)])
        self.win.received(dict(self.data,commands=[dict(prior,asset=77)]))
        self.assertFalse(self.win.eligible(release))

    def test_refresh_preserves_queue_scroll(self):
        rows=[dict(self.one,id=str(i),file=f"composant{i}.dll") for i in range(25)]
        self.win.received(dict(self.data,commands=rows))
        self.settle()
        self.win.job_area.verticalScrollBar().setValue(450)
        self.win.received(dict(self.data,commands=rows,last=50))
        self.settle()
        self.assertEqual(self.win.job_area.verticalScrollBar().value(),450)

    def test_unavailable_asset_offers_versions_without_replay(self):
        from PySide6.QtWidgets import QPushButton
        job=dict(id="a",state="error",issue="unavailable",undispatched=True,
                 release="r2",tag="v2",file="exemple.asi",at=self.at)
        self.win.received(dict(self.data,pc=True,commands=[],jobs=[job]))
        self.settle()
        self.assertIn("Fichier indisponible sur GitHub",self.labels())
        with patch.object(self.win,"send") as send:
            self.buttons("Autres versions")[0].click()
            self.settle()
            dlg=self.app.activeModalWidget()
            self.assertIsNotNone(dlg)
            titles=[b.text() for b in dlg.findChildren(QPushButton)]
            self.assertNotIn("Réessayer",titles)
            self.assertIn("Télécharger",titles)
            dlg.reject()
            send.assert_not_called()

    def test_long_file_active_transfer_and_small_window(self):
        from PySide6.QtWidgets import QPushButton
        job=dict(id="active",state="running",release="r3",file="encours.zip",
                 at=self.at,total=1048576,bytes=524288,percent=50)
        self.win.received(dict(self.data,commands=[dict(self.one,file="x"*180+".zip")],jobs=[job]))
        for width,height in ((640,300),(1280,720)):
            self.win.resize(width,height)
            self.settle()
            self.assertEqual(self.win.job_area.horizontalScrollBar().maximum(),0)
            self.assertIn("En cours",self.labels())
            self.assertEqual(len(self.buttons("Annuler")),1)
            for b in self.win.job_area.findChildren(QPushButton):
                if b.isVisible():self.assertGreaterEqual(b.width()+3,b.minimumSizeHint().width())
