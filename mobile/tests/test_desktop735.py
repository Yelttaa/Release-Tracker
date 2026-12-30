"""Profils fictifs hors écran, sans dépôt réel ni requête réseau."""
from email.message import Message
from io import BytesIO
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError


def repo(i,status="À jour (stable)",**extra):
    p=dict(id="p"+str(i),tag="v2.0.0",at=1_700_000_000_000)
    return dict(id=str(i),name="Projet"+str(i),repo="exemple/Projet"+str(i),avatar=123,
                active=True,star=i%2==0,releases=[p],local="v2.0.0",fetchStatus="ok",
                summary=dict(status=status,tag=p["tag"],stable=p["tag"],update=False,**extra))


def snapshot(repos):
    return dict(repos=repos,last=0,prefs={},jobs=[],counts={},activity=[],recent=[])


@unittest.skipUnless(sys.platform=="win32","Client Windows Qt")
class Desktop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        cls.addClassCleanup(sys.path.pop,0)
        with patch.dict(os.environ,QT_QPA_PLATFORM="offscreen"):
            import desk71
            cls.app=desk71.application()
        cls.ui=desk71

    def setUp(self):
        self.assertEqual(self.app.platformName(),"offscreen")
        self.win=self.ui.Unified(SimpleNamespace(preview=True))
        self.addCleanup(self.dispose)
        self.win.sync_timer.stop()
        self.win.timer.stop()
        self.win.show()

    def dispose(self):
        from PySide6.QtCore import QEvent
        self.win.shutdown()
        self.win.deleteLater()
        self.app.sendPostedEvents(None,QEvent.DeferredDelete)

    def settle(self):
        for _ in range(4):self.app.processEvents()

    def test_preview_and_no_release(self):
        from PySide6.QtWidgets import QLabel
        import model65
        w=self.win
        first=repo(0,"Préversion installée",installedPreview=True)
        first["local"]="v2.0.1-test1"
        repos=[first]
        for i,(state,expected,color) in enumerate((
                ("pending","Synchronisation en cours","blue"),("empty","Aucune publication","gray"),
                ("tags","Tags uniquement","gray"),("error","Erreur de récupération","red"),
                ("inaccessible","Dépôt inaccessible","red"),("quota","Quota GitHub atteint","orange")),1):
            r=repo(i,expected)
            r.update(releases=[],fetchStatus=state,local=None,summary=dict(status=expected,update=False))
            repos.append(r)
            row=self.ui.presentation(snapshot([r]))[0][0]
            self.assertEqual(model65.status(None,row),(expected,color))
            self.assertNotIn("tag",row[3])
            self.assertNotIn("published",row[3])
        w.received(snapshot(repos))
        self.assertFalse(w.updates())
        w.navigate(1)
        self.settle()
        self.assertEqual(w.tree.item(0,2).text(),"v2.0.1-test1")
        self.assertEqual(w.tree.item(0,3).toolTip(),"Dernière stable · v2.0.0")
        self.assertEqual(w.tree.item(0,6).toolTip(),"Préversion installée")
        self.assertEqual(w.tree.item(0,2).foreground().color().name(),self.ui.COLORS["purple"])
        self.assertEqual(w.tree.item(2,3).text(),"—")
        self.assertEqual(w.tree.item(2,6).toolTip(),"Aucune publication")
        w.filter_mode("Préversions")
        self.assertEqual(len(w.visible),1)
        w.detail(w.visible[0])
        self.settle()
        children=self.app.activeModalWidget().findChildren(QLabel)
        self.assertTrue(any(label.text()=="Dernière stable" for label in children))
        self.assertTrue(any(label.text()=="Préversion installée" and self.ui.COLORS["purple"] in label.styleSheet()
                            for label in children))

    def test_search_filter_geometry_and_pagination(self):
        from PySide6.QtWidgets import QLabel
        w=self.win
        for n in (20,21,30,50,100):
            rows=[repo(i,"Nouvelle préversion disponible" if i%2 else "Mise à jour stable disponible") for i in range(n)]
            w.received(snapshot(rows))
            if w.page!=1:w.navigate(1)
            self.assertEqual(w.tree.rowCount(),n)
        for size in ((640,300),(900,530),(1280,720),(2560,1440)):
            w.resize(*size)
            self.settle()
            self.assertEqual(w.tree.horizontalScrollBar().maximum(),0)
            for idx in (0,1):
                mark=w.tree.cellWidget(idx,6).findChild(QLabel)
                self.assertGreaterEqual(mark.width(),mark.minimumSizeHint().width())
                self.assertLessEqual(mark.heightForWidth(mark.width()),mark.height()+1)
                self.assertLessEqual(mark.geometry().right(),w.tree.columnWidth(6))
        w.search.setText("Projet99")
        self.assertEqual(len(w.visible),1)
        w.search.clear()
        w.filter_mode("Favoris")
        self.assertEqual(len(w.visible),50)
        w.navigate(4)
        self.settle()
        self.assertEqual(len(w.filtered_events),75)
        w.next_events.click()
        self.assertEqual(len(w.filtered_events),25)
        w.received(dict(w.data,synced=1))
        self.assertEqual(len(w.filtered_events),25)
        w.received(snapshot(rows[:-1]))
        self.assertEqual(len(w.filtered_events),24)
        w.timeline_search.setText("Projet0")
        self.assertEqual(len(w.filtered_events),1)
        self.assertEqual(w.filtered_events[0][2],"exemple/Projet0")

    def test_color_and_sanitized_error(self):
        w=self.win
        def fail():
            raise URLError("détail confidentiel")
        w.submit("test",fail,self.fail)
        self.assertTrue(self.wait(lambda:not w.results.empty()))
        w.tick()
        self.assertNotIn("confidentiel",w.toast.text())
        self.assertIn(self.ui.COLORS["red"],w.toast.styleSheet())
        for kind,symbol in (("blue","ⓘ"),("orange","⚠"),("green","✓"),("gray","•")):
            w.say("État",kind)
            self.assertIn(self.ui.COLORS[kind],w.toast.styleSheet())
            self.assertIn(symbol,w.toast.text())

    def test_table_keeps_unchanged_rows_and_targets_the_right_repository(self):
        from PySide6.QtWidgets import QPushButton
        w=self.win
        rows=[repo(i) for i in range(100)]
        w.received(snapshot(rows))
        w.navigate(1)
        self.settle()
        retained=w.tree.cellWidget(0,1)
        w.received(dict(snapshot([dict(r) for r in rows]),seen=555))
        self.assertIs(w.tree.cellWidget(0,1),retained)
        w.search.setText("Projet9")
        w.reorder(1)
        w.reorder(1)
        w.search.clear()
        self.settle()
        sent=[]
        w.send=sent.append
        for i in (0,10,89,99):
            target=w.visible[i][3]["source"]
            self.assertEqual(w.tree.item(i,1).toolTip().splitlines()[0],target["repo"])
            w.tree.cellWidget(i,0).findChild(QPushButton).click()
            self.assertEqual(sent[-1]["target"],target["id"])
            self.assertEqual(sent[-1]["value"]["next"],not target["star"])

    def test_limit_with_connected_relay(self):
        w=self.win
        w.received(snapshot([repo(i) for i in range(100)]))
        def add(**params):
            error=HTTPError("",422,"",{},None)
            error.public_message=self.ui.windows.ACTIVE_LIMIT
            raise error
        w.client.change=add
        with patch.object(self.ui.QInputDialog,"getText",return_value=("https://github.com/exemple/projet101",True)):
            w.add()
        self.assertTrue(self.wait(lambda:not w.results.empty()))
        w.tick()
        self.assertFalse(w.error)
        self.assertEqual(len(w.rows),100)
        self.assertIn("Limite de 100 dépôts actifs atteinte",w.toast.text())
        self.assertIn(self.ui.COLORS["red"],w.toast.styleSheet())

    def wait(self,condition):
        end=time.monotonic()+5
        while time.monotonic()<end:
            if condition():return True
            time.sleep(.005)
        return False

    def test_avatars_private_cache_and_offline(self):
        from PySide6.QtCore import QBuffer,QIODevice
        from PySide6.QtGui import QImage
        from PySide6.QtWidgets import QLabel
        from unified71 import read_private,save_private
        w=self.win
        data=snapshot([repo(1),repo(2)])
        image=QImage(80,80,QImage.Format_ARGB32)
        image.fill(0xff001122)
        buffer=QBuffer()
        buffer.open(QIODevice.WriteOnly)
        self.assertTrue(image.save(buffer,"PNG"))
        raw=bytes(buffer.data())
        thread=threading.current_thread()
        seen=[]
        def open_avatar(request,timeout):
            seen.append((request,threading.current_thread()))
            result=BytesIO(raw)
            result.status=200
            result.headers=Message()
            result.headers["Content-Type"]="image/png"
            result.headers["ETag"]='"v1"'
            return result
        with TemporaryDirectory() as temp,patch.object(self.ui,"build_opener") as opener:
            folder=Path(temp).resolve()/"cache"
            def load():
                if w.portraits:w.portraits.close()
                w.pictures.clear()
                w.portraits=cache=self.ui.AvatarCache(w.results,folder)
                cache.update(data["repos"],w.pictures)
                w.navigate(1)
                self.settle()
                def complete():
                    w.tick()
                    return cache.retry.get("exemple",float("inf"))!=float("inf")
                self.assertTrue(self.wait(complete))
                cache.close()
                self.assertIn("exemple",w.pictures)
                for i in range(2):
                    label=next(x for x in w.tree.cellWidget(i,1).findChildren(QLabel) if x.property("owner"))
                    self.assertFalse(label.pixmap().isNull())
            w.received(data)
            opener.return_value.open.side_effect=open_avatar
            load()
            self.assertEqual(len(seen),1)
            self.assertIsNot(seen[0][1],thread)
            self.assertEqual(seen[0][0].full_url,"https://avatars.githubusercontent.com/u/123?s=96")
            self.assertNotIn("Authorization",seen[0][0].headers)
            path,=list(folder.glob("*.dpapi"))
            self.assertNotIn(raw[:8],path.read_bytes())
            load()
            self.assertEqual(len(seen),1)
            def expire():
                old=read_private(path)
                old["at"]=1
                save_private(path,old)
            expire()
            opener.return_value.open.side_effect=HTTPError("",304,"",{},None)
            load()
            sent=opener.return_value.open.call_args.args[0]
            self.assertEqual(sent.get_header("If-none-match"),'"v1"')
            self.assertGreater(read_private(path)["at"],1)
            expire()
            opener.return_value.open.side_effect=URLError("hors ligne")
            load()
            self.assertEqual(read_private(path)["at"],1)
            with self.assertRaises(ValueError):self.ui.AvatarCache.decode(b"<svg></svg>")
            with self.assertRaises(ValueError):self.ui.AvatarCache.decode(b"a"*262145)
