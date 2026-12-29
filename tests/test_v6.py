"""Tests isolés, sans connexion ni accès au profil utilisateur."""
import io
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import Receiver as app
import model65
from tools import tracker
from test_tracker import release


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.topic = os.urandom(16).hex()
        self.now = int(time.time())
        self.state = {}

    def test_latest_and_failure(self):
        draft = dict(release(4), draft=True)
        tracker.scan(self.state, "a/b", "b", [release(3, True), draft, release(1)], self.now, None)
        tracker.unavailable(self.state, "a/b", "b", None)
        meta = self.state["sources"]["a/b"]["latest"]
        self.assertEqual((meta["tag"], meta["checked"], meta["beta"]), ("v3", self.now, True))
        self.assertGreater(app.publication(meta), 0)

    @unittest.skipUnless(os.name=="nt", "Chiffrement Windows")
    def test_encrypted_dashboard(self):
        self.test_latest_and_failure()
        packets = []
        def record(req, timeout):
            self.assertNotIn(b"a/b", req.data)
            packets.append(json.dumps(dict(topic=req.full_url.split("/")[-1],
                                          event="message", message=req.data.decode())).encode())
            return io.BytesIO(b'{"id":"ok"}')
        with patch.object(tracker.http,"open",side_effect=record):
            tracker.publish_list("*a/b",self.state,self.topic,self.now,True)
        with tempfile.TemporaryDirectory() as d, patch.object(app,"root",Path(d)), patch.object(app,"build_opener") as client:
            client.return_value.open.return_value = io.BytesIO(b"\n".join(packets))
            stamp, rows, edits = app.dashboard_data(self.topic)
            self.assertEqual(stamp,self.now)
            self.assertTrue(rows[0][3]["failed"])
            self.assertEqual(rows[0][3]["tag"],"v3")
            client.return_value.open.side_effect = OSError()
            self.assertEqual(app.dashboard_data(self.topic), (stamp,rows,edits))
            with self.assertRaises(ValueError):
                app.decode_list(next(Path(d).glob("*.bin")).read_bytes(),self.topic)

    @unittest.skipUnless(os.name=="nt", "Chiffrement Windows")
    def test_encrypted_favorite(self):
        for star in (False, True):
            channel, message = app.private_edit(self.topic,"example/one",star,"star2")
            self.assertNotIn("example",message)
            event = dict(topic=channel,event="message",message=message)
            data = (json.dumps(event)+"\n").encode()
            with patch.object(tracker.http,"open",return_value=io.BytesIO(data*2)):
                tracker.apply_additions(self.state,"*example/one",self.topic,self.now)
            self.assertEqual(bool(tracker.combined("*example/one", self.state)[1]),star)
        self.assertEqual(len(self.state["add_receipts"]),2)

    def test_pending_favorite(self):
        edits={"x/a":["x/a",True,True,10,True]}
        self.assertTrue(app.preview_changes([["x/a",False,True]],edits,20)[0][1])
        self.assertTrue(edits)
        app.preview_changes([["x/a",True,True]],edits,21)
        self.assertFalse(edits)

    @unittest.skipUnless(os.name=="nt","Filtres Qt")
    def test_filter(self):
        _,ui=self.qt_preview()
        rows=[["x/Z",True,True,{"checked":30}],["y/a",True,False,{}],["x/b",False,True,{}]]
        ui.rows=rows
        ui.navigate(1)
        ui.order=(5,True)
        ui.search.setText(" X/ ")
        self.assertEqual(ui.visible,[rows[0],rows[2]])
        ui.search.clear()
        for mode,expected in [("Retirés",rows[1]),("Favoris",rows[0])]:
            ui.filter_mode(mode)
            self.assertEqual(ui.visible,[expected])

    def test_countdown(self):
        self.assertEqual(app.clock_text(0,100), "En attente")
        self.assertEqual(app.clock_text(100,101), "Dans 29 min 59 s")
        self.assertIn("attente",app.clock_text(100,2000))

    def qt_preview(self):
        from desktop65 import application, Window, Qt
        instance=application()
        ui=Window(app,app.threading.Event(),app.queue.Queue(),None,True)
        ui.setAttribute(Qt.WA_DontShowOnScreen,True)
        self.addCleanup(ui.shutdown)
        ui.resize(975,724)
        ui.show()
        instance.processEvents()
        return instance,ui

    @unittest.skipUnless(os.name=="nt","Interface Qt Windows")
    def test_preview_offline(self):
        with patch.object(app,"build_opener") as network, patch.object(app,"load_profile") as profile, \
             patch.object(app,"protect") as dpapi, patch.object(app,"history") as history, patch.object(app,"log") as log:
            instance,ui=self.qt_preview()
            self.assertEqual((len(ui.rows),sum(r[1] for r in ui.rows)),(15,14))
            ui.navigate(1)
            instance.processEvents()
            self.assertEqual(ui.tree.horizontalScrollBar().maximum(),0)
            ui.search.setText("orbite")
            self.assertEqual(ui.tree.rowCount(),1)
            ui.tree.selectRow(0)
            ui.edit(ui.selection(),"star2")
            self.assertFalse(next(r for r in ui.rows if r[0]=="demo/Orbite")[1])
            ui.edit([["demo/test",True,True,{}]],"add1")
            ui.check_now()
            self.assertEqual(len(ui.rows),16)
            for page in range(9):
                ui.navigate(page)
                instance.processEvents()
                self.assertEqual(ui.page,page)
            ui.refresh()
            ui.close()
            self.assertFalse(ui.isVisible() or ui.stop.is_set())
            for mock in (network,profile,dpapi,history,log): mock.assert_not_called()

    def test_eligible(self):
        rows=app.demo_data(self.now)[1]
        self.assertEqual(len([r for r in rows if model65.archive_options(app,r)]),10)
        rows[0][2]=False
        rows[1][3]["archive"]=rows[3][3]["archive"]
        rows[3][3]["failed"]=True
        self.assertEqual(len([r for r in rows if model65.archive_options(app,r)]),7)
        self.assertFalse(app.safe_archive("x/a","https://github.com/x/a/releases/download/v1/test.exe"))

    def test_download_controls(self):
        from transfers65 import Manager, Cancelled, Suspended
        with tempfile.TemporaryDirectory() as d,patch.object(app,"root",Path(d)),patch.object(app,"protect",side_effect=lambda b:b):
            manager=Manager(app,app.threading.Event())
            url=release(1)["assets"][0]["browser_download_url"]
            manager.add(url)
            item=manager.items[url]
            manager.control(url,"pause")
            with self.assertRaises(Suspended):manager.checkpoint(item)
            manager.control(url,"resume")
            manager.checkpoint(item)
            manager.control(url,"cancel")
            with self.assertRaises(Cancelled):manager.checkpoint(item)
            self.assertFalse(manager.snapshot())

    @unittest.skipUnless(os.name=="nt","DPAPI")
    def test_preferences_dpapi(self):
        with tempfile.TemporaryDirectory() as d,patch.object(app,"root",Path(d)), \
             patch.object(app,"preferences",{"folders":{"example/project":"sample"}}),patch.object(app,"completed",{}):
            app.save_desktop_settings()
            self.assertNotIn(b"example/project",(Path(d)/"Desktop.dat").read_bytes())
            app.preferences={}
            app.load_desktop_settings()
            self.assertEqual(app.preferences["folders"]["example/project"],"sample")

    def test_submission_is_private(self):
        with patch.object(app,"private_edit",return_value=("channel","encrypted")), \
             patch.object(app,"post_change") as post, patch.object(app,"local_edits",return_value={}), \
             patch.object(app,"write_edits") as saved,patch.object(app,"sync_now",return_value="ok"):
            sent,reply=app.submit_batch(self.topic,[["x/z",True,True,{}]],"star2")
            self.assertEqual(len(sent),1)
            self.assertTrue(reply.endswith("ok"))
            post.assert_called_once_with("channel","encrypted")
            self.assertTrue(saved.call_args.args[1]["x/z"][1])

    def test_silent_notifications(self):
        for hour,expected in [(22,True),(1,True),(7,False),(18,False)]:
            now=int(tracker.datetime(2026,1,1,hour,tzinfo=tracker.PARIS).timestamp())
            self.assertEqual(tracker.quiet_hours(22,7,now),expected)
            self.assertFalse(tracker.quiet_hours(0,0,now))
        tracker.notification_edit(self.state,"x/a","prefs2:0,22,7",now)
        sent=[]
        deliver=lambda *a:sent.append(a)
        tracker.schedule_notifications(self.state,"x/a",now+5*3600,deliver)("titre","message")
        self.assertFalse(sent)
        tracker.schedule_notifications(self.state,"x/a",now+15*3600,deliver)
        self.assertEqual(sent,[("titre","message")])

    def test_ignore_and_remind(self):
        sent=[]
        deliver=lambda *a:sent.append(a)
        tracker.scan(self.state,"x/a","Demo",[release(1)],self.now,deliver)
        suffix=":"+app.hashlib.sha256(b"v1").hexdigest()
        for kind in ("ignore2","remind2"):
            self.assertTrue(tracker.notification_edit(self.state,"x/a",kind+suffix,self.now))
        tracker.scan(self.state,"x/a","Demo",[release(1,asset=3)],self.now+1,deliver)
        self.assertFalse(sent)
        tracker.schedule_notifications(self.state,"x/a",self.now+86400,deliver)
        tracker.schedule_notifications(self.state,"x/a",self.now+86401,deliver)
        self.assertEqual(len(sent),1)
        self.assertEqual(sent[0][0],"Rappel de mise à jour")

    def test_delayed_action(self):
        with patch.object(app,"preferences",{}),patch.object(app,"log"),patch.object(app,"save_desktop_settings"):
            link="https://github.com/x/a/releases/tag/v1"
            payload=tracker.desktop_action(self.topic,link)["body"]
            receiver=app.Receiver(self.topic,True)
            event=dict(event="message",topic=receiver.channel,time=self.now-300,id="abc",message=payload)
            receiver.receive(event,self.fail)
            app.Receiver(self.topic,True).receive(event,self.fail)
            self.assertEqual(len(app.preferences["inbox"]),1)

    def test_portable_copy(self):
        with tempfile.TemporaryDirectory() as d,\
             patch.object(app.os,"startfile",create=True) as launch:
            source=Path(d)/"original"
            source.mkdir()
            (source/"version.txt").write_text("1.0")
            (source/"personal.txt").write_text("local")
            path=Path(d)/"release.zip"
            with app.zipfile.ZipFile(path,"w") as archive:
                archive.writestr("version.txt","2.0")
                archive.writestr("new.txt","new")
            args=(source,path,"v2",app.file_hash(path))
            conflicts=app.prepare_update(*args)
            self.assertEqual(conflicts,{"version.txt"})
            with self.assertRaises(ValueError):app.prepare_update(*args,approved=set())
            backup,stage=app.prepare_update(*args,approved=conflicts)
            self.assertEqual(app.local_version(stage),"2.0")
            self.assertEqual(app.local_version(source),"1.0")
            self.assertFalse((source/"new.txt").exists())
            self.assertEqual((stage/"personal.txt").read_text(),"local")
            restored=app.restore_snapshot(backup)
            self.assertEqual(app.local_version(restored),"1.0")
            self.assertEqual((restored/"personal.txt").read_text(),"local")
            launch.assert_not_called()

    def test_unsafe_archives(self):
        for name in ("../escape","C:/test","/absolute","CON.txt","file:extra","dir\\..\\file","version.TXT"):
            with self.subTest(name=name),app.zipfile.ZipFile(io.BytesIO(),"w") as archive:
                archive.writestr("version.txt","2")
                archive.writestr(name,"data")
                with self.assertRaises(ValueError):app.plan_archive(archive,"v2")

    def test_versions(self):
        self.assertEqual(app.compare_versions("1.10","v1.9"),"Version locale plus récente")
        self.assertEqual(app.compare_versions("1.0","v1"),"À jour")
        self.assertEqual(app.compare_versions("1.0-rc","v1"),"Comparaison manuelle")

    def test_export_allowlist(self):
        data=app.portable_settings({"notify":True,"folders":{"x/a":"private"},"inbox":["private"],"order":"private"})
        self.assertNotIn("private",json.dumps(data))
        self.assertEqual(app.import_settings(data),{"notify":True,"order":"Nom"})
        with self.assertRaises(ValueError):app.import_settings(dict(data,extra="x"))
        with self.assertRaises(ValueError):app.import_settings(dict(data,notify=1))

    def test_diagnostics(self):
        rows=[["x/a",False,True,dict(failed=True,url="https://github.com/x/new/releases/tag/v1")]]
        self.assertEqual(app.renamed_source("x/a",rows[0][3]),"x/new")
        self.assertFalse(app.renamed_source("x/a",dict(url="https://invalid.example/x/new")))
        self.assertGreaterEqual(len(app.diagnostics(rows,0,self.now)),3)
        self.assertNotIn("x/a",str(app.diagnostics(rows,0,self.now)))

    def test_expiry_warn_once(self):
        with patch.object(app,"preferences",{"expires":app.datetime.date.today().isoformat()}), \
             patch.object(app,"dispatch_file") as token,patch.object(app,"notify") as send, \
             patch.object(app,"save_desktop_settings"):
            token.is_file.return_value=True
            app.warn_expiry(self.topic)
            app.warn_expiry(self.topic)
            send.assert_called_once()

    @unittest.skipUnless(os.name=="nt","Chiffrement Windows")
    def test_encrypted_preferences_end_to_end(self):
        raw="x/demo"
        channel,message=app.private_edit(self.topic,raw,False,"prefs2:1,22,6")
        event=dict(topic=channel,event="message",message=message)
        stream=io.BytesIO(json.dumps(event).encode())
        with patch.object(tracker.http,"open",return_value=stream):
            tracker.apply_additions(self.state,raw,self.topic,self.now)
        self.assertEqual(self.state["notifications"][raw],dict(muted=True,start=22,end=6))
        self.assertNotIn(raw,str(self.state["add_notices"]))

    def test_empty_dashboard_legacy(self):
        with patch.object(app,"fetch_list",side_effect=[ValueError(),(123,[["x/a",False,True]])]), \
             patch.object(app,"local_edits",return_value={}),patch.object(app,"write_edits"):
            self.assertEqual(app.dashboard_data(self.topic),(123,[["x/a",False,True,{}]],set()))

    @unittest.skipUnless(os.name=="nt","File Qt Windows")
    def test_preview_queue(self):
        from model65 import archive_options
        _,panel=self.qt_preview()
        rows=app.demo_data(self.now)[1]
        files=[f for row in rows for f in archive_options(app,row)[:1]]
        with patch.object(app,"enqueue") as enqueue:
            panel.enqueue_files(files)
            panel.enqueue_files(files)
            self.assertEqual(len(panel.sim),10)
            url=files[0][0]
            panel.transfer_action(url,"pause")
            self.assertEqual(panel.sim[url]["state"],"En pause")
            panel.transfer_action(url,"resume")
            self.assertEqual(panel.sim[url]["state"],"En cours")
            panel.transfer_action(url,"cancel")
            self.assertEqual(len(panel.sim),9)
            enqueue.assert_not_called()

    def test_translation(self):
        self.assertIn("plantage au démarrage",app.translate_notes("Fixed a crash on startup"))
        self.assertEqual(app.translate_notes("v4.2 (2026)"),"v4.2 (2026)")
        with patch.object(app,"read_url",side_effect=[{"private":False},[dict(release(1),body="notes")]]):
            self.assertEqual(model65.detail_data(app,"x/a")[1][0]["body"],"notes")

    @unittest.skipUnless(os.name=="nt","Intégration Windows")
    def test_preview_tray_lifecycle(self):
        instance,panel=self.qt_preview()
        errors=[]
        def start():
            try:app.tray(panel.stop,panel.requests,True,hidden=True)
            except Exception as exc:errors.append(type(exc).__name__)
        worker=app.threading.Thread(target=start,daemon=True)
        worker.start()
        try:
            panel.close()
            self.assertFalse(panel.isVisible())
            for command,page in [(1,1),(2,3),(3,5),(4,8),(0,8)]:
                panel.requests.put(command)
                panel.tick()
                instance.processEvents()
                self.assertTrue(panel.isVisible())
                self.assertEqual(panel.page,page)
                self.assertTrue(worker.is_alive())
                panel.hide()
        finally:
            panel.stop.set()
            worker.join(timeout=2)
        self.assertFalse(errors)
        self.assertFalse(worker.is_alive())
