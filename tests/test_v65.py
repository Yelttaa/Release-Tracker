"""Tests V6.5 isolés. Aucune connexion au profil installé."""
import io
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

import Receiver as rt
from tools import tracker as monitor
import model65
from test_tracker import release


class Regressions(unittest.TestCase):
    def test_digest_filters_ranking_and_legacy(self):
        state={"history":[[1,"ancien"]],"notifications":{"a/x":{"muted":True}}}
        monitor.remember(state,2,"masqué · 1","a/x")
        monitor.remember(state,3,"visible · 2","b/y")
        with patch.object(monitor,"push") as push:
            monitor.report(state,4,True)
            message=push.call_args.args[1]
            self.assertNotIn("masqué",message)
            self.assertNotIn("ancien",message)
            self.assertIn("visible",message)
            self.assertEqual(len(state["history"]),3)

    def test_no_stale_reminders(self):
        state={"notifications":{"a/x":{"reminder":[1,"v1",None]}},"deferred":{"a/x":[["a","old"]]}}
        edits=[("1","a/x",False,"remove1"),("2","a/x",False,"restore1")]
        with patch.object(monitor,"pending_additions",return_value=edits):
            monitor.apply_additions(state,"a/x","",10)
        monitor.schedule_notifications(state,"a/x",15,self.fail)
        self.assertNotIn("a/x",state["deferred"])

    def test_unknown_not_outdated(self):
        _,rows,_=rt.demo_data(int(time.time()))
        self.assertFalse(any(model65.identified(rt,r) for r in rows))
        rows[0][3]["local"]="0.1"
        self.assertEqual(sum(bool(model65.identified(rt,r)) for r in rows),1)

    @unittest.skipUnless(os.name=="nt","Windows")
    def test_concurrent_instances(self):
        from concurrent.futures import ThreadPoolExecutor
        scope=os.urandom(16).hex()
        with ThreadPoolExecutor(8) as pool:
            instances=list(pool.map(lambda _:rt.Instance(True,scope),range(12)))
        other=rt.Instance(False,scope)
        try:
            owners=[i for i in instances if i.primary]
            self.assertEqual(len(owners),1)
            self.assertTrue(other.primary)
            self.assertTrue(owners[0].requested())
            self.assertFalse(other.requested())
        finally:
            for i in instances+[other]:i.close()

    def test_priority_and_date(self):
        state={}
        monitor.notification_edit(state,"x/a","prefs2:0,0,0,5",1)
        send=Mock()
        monitor.scan(state,"x/a","test",[release(1)],1,send)
        monitor.scan(state,"x/a","test",[release(1),release(2)],2,send)
        self.assertEqual(send.call_args.args[-1],5)
        self.assertIn("Publié le",send.call_args.args[1])

    def test_batch_and_unknown(self):
        import model65 as m
        good,dupes,bad=m.parse_batch(rt,"a/a\nA/A https://github.com/x/y bad",[])
        self.assertEqual((good,dupes,bad),(["a/a","x/y"],1,1))
        row=["a/a",True,True,dict(tag="v2")]
        self.assertFalse(m.identified(rt,row))
        self.assertNotEqual(m.status(rt,row)[0],"À jour")
        row[3]["local"]="1.0"
        self.assertTrue(m.identified(rt,row))

    def test_sparse_series(self):
        import model65 as m
        item={}
        rows=[["x/y",False,True,item]]
        self.assertTrue(all(d.publications is None for d in m.series(rows,30)))
        now=int(time.time())
        monitor.observe(item,now,publications=2)
        monitor.observe(item,now,publications=2)
        self.assertEqual(m.series(rows,7)[-1].publications,2)
        self.assertEqual(m.totals(rows,7)[0],100)
        rows.append(["y/z",False,True,{}])
        point=m.series(rows,7)[-1]
        self.assertEqual((point.publications,point.measured,point.active),(2,1,2))

    def test_new_repository_preserves_previous_detections(self):
        from datetime import date
        today=date(2026,1,8)
        rows=[["x/a",False,True,{"days":{"2026-01-05":[2,2,0],"2026-01-06":[2,1,4],
                                        "2026-01-07":[1,0,0],"2026-01-08":[2,0,1]}}],
              ["x/b",False,True,{"days":{"2026-01-07":[1,1,0],"2026-01-08":[2,0,2]}}],
              ["x/c",False,False,{"days":{"2026-01-05":[1,0,7]}}]]
        for days in (7,30):
            samples=model65.series(rows,days,today)
            self.assertEqual(len(samples),days)
            self.assertEqual([s.publications for s in samples[-5:]],[None,None,4,0,3])
            self.assertEqual([s.measured for s in samples[-5:]],[0,0,1,1,2])
            self.assertTrue(all(s.active==2 for s in samples))

    def test_batch_partial(self):
        with patch.object(rt,"local_edits",return_value={}),patch.object(rt,"write_edits"), \
             patch.object(rt,"private_edit",return_value=("channel","encrypted")), \
             patch.object(rt,"post_change",side_effect=[None,OSError()]),patch.object(rt,"sync_now") as sync:
            rows=[["x/a",True,True,{}],["x/b",False,True,{}]]
            sent,msg=rt.submit_batch("",rows,"star2")
            self.assertEqual(sent,rows[:1])
            sync.assert_called_once()

    @unittest.skipUnless(os.name=="nt","Qt sous Windows")
    def test_window_qt(self):
        import desktop65 as ui
        app=ui.application()
        with patch.object(rt,"build_opener") as network,patch.object(rt,"protect") as profile:
            panel=ui.Window(rt,threading.Event(),rt.queue.Queue(),None,True)
            panel.resize(975,724)
            panel.setAttribute(ui.Qt.WA_DontShowOnScreen,True)
            panel.show()
            try:
                for page in range(9):
                    panel.navigate(page)
                    app.processEvents()
                panel.navigate(1)
                panel.search.setText("orbite")
                self.assertEqual(len(panel.visible),1)
                panel.close()
                self.assertFalse(panel.isVisible())
                self.assertFalse(panel.stop.is_set())
                network.assert_not_called()
                profile.assert_not_called()
            finally:
                panel.shutdown()
                panel.deleteLater()
                app.processEvents()


class Transfers(unittest.TestCase):
    def setUp(self):
        import transfers65 as module
        self.module=module
        self.url="https://github.com/x/a/releases/download/v1/test.zip"
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        for key,value in dict(root=self.root,folder=self.root,preferences={},completed={},
                              protect=lambda x,*args:x,last_file=None).items():
            scope=patch.object(rt,key,value)
            scope.start()
            self.addCleanup(scope.stop)
        self.manager=module.Manager(rt,threading.Event())
        buf=io.BytesIO()
        with rt.zipfile.ZipFile(buf,"w") as archive:archive.writestr("a.txt","payload")
        self.raw=buf.getvalue()
        self.digest="sha256:"+rt.hashlib.sha256(self.raw).hexdigest()

    def test_persistent_pause_and_cancel(self):
        m=self.manager
        m.add(self.url)
        m.add(self.url)
        m.control(self.url,"pause")
        fresh=self.module.Manager(rt,threading.Event())
        self.assertEqual(len(fresh.snapshot()),1)
        self.assertTrue(fresh.snapshot()[self.url]["pause"])
        fresh.control(self.url,"cancel")
        self.assertFalse(self.module.Manager(rt,threading.Event()).snapshot())

    def test_resume_and_server_fallback(self):
        rt.preferences["extract"]=False  # Exercise the supported ZIP-only workflow.
        for status in (206,200):
            m=self.manager
            m.add(self.url)
            j=m.items[self.url]
            j["expected"]=self.digest
            m.part(j).write_bytes(self.raw[:24])
            j["partial_id"]=m.part_id(j)
            m.persist()
            fresh=self.module.Manager(rt,threading.Event())
            stream=io.BytesIO(self.raw[24:] if status==206 else self.raw)
            stream.status=status
            stream.headers={"Content-Range":f"bytes 24-{len(self.raw)-1}/{len(self.raw)}"}
            with patch.object(rt,"metadata",return_value=(len(self.raw),self.digest)), \
                 patch.object(rt,"build_opener") as client,\
                 patch.object(rt,"open_archive") as launch:
                client.return_value.open.return_value=stream
                fresh.run_job(self.url,fresh.items[self.url])
                self.assertEqual(client.return_value.open.call_args.args[0].get_header("Range"),"bytes=24-")
                launch.assert_not_called()
                path=Path(rt.completed[self.url][2])
                self.assertEqual(path.read_bytes(),self.raw)
                path.unlink()
                m.items.clear()

    def test_reject_inconsistent_range(self):
        response=Mock(status=206,headers={"Content-Range":"bytes 15-19/20"})
        self.assertFalse(self.module.offset_allowed(response,10,20))

    def test_non_zip_refused(self):
        self.manager.add(self.url+".exe")
        self.assertFalse(self.manager.items)


class Integration(unittest.TestCase):
    def test_version_manifest_and_diff(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)/"local"
            base.mkdir()
            (base/"manifest.json").write_text('{"version":"1.0"}')
            (base/"keep.txt").write_text("unchanged")
            self.assertEqual(rt.local_version(base),"1.0")
            path=Path(d)/"example.zip"
            with rt.zipfile.ZipFile(path,"w") as archive:
                archive.writestr("manifest.json",'{"version":"2.0"}')
                archive.writestr("keep.txt","unchanged")
                archive.writestr("added.txt","new")
            args=base,path,"v2",rt.file_hash(path)
            self.assertEqual(dict(rt.preview_files(*args)),{
                "keep.txt":"Identique","manifest.json":"Conflit","added.txt":"Nouveau"})
            conflicts=rt.prepare_update(*args)
            with patch.object(rt.shutil,"disk_usage",return_value=Mock(free=0)):
                with self.assertRaises(OSError):rt.prepare_update(*args,approved=conflicts)
            self.assertEqual(rt.local_version(base),"1.0")
            self.assertEqual(len(list(Path(d).iterdir())),2)

    def test_package(self):
        data=rt.local_bundle()
        with rt.zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertEqual(set(archive.namelist()),set(rt.MODULES)|{"__main__.py"})
            self.assertIsNone(archive.testzip())

    def test_requested_not_success(self):
        with patch.object(rt,"requested_id",42),patch.object(rt,"requested_at",time.monotonic()), \
             patch.object(rt,"check_state","demandé"),patch.object(rt,"read_url") as read:
            read.return_value=dict(id=19,status="completed",conclusion="success")
            rt.poll_requested()
            self.assertEqual(rt.check_state,"demandé")
            read.return_value=dict(id=42,status="in_progress")
            rt.poll_requested()
            self.assertIn("en cours",rt.check_state)
            read.return_value=dict(id=42,status="completed",conclusion="failure")
            rt.poll_requested()
            self.assertIn("échec",rt.check_state)

    def test_retention_and_dedup(self):
        now=int(time.time())
        topic=os.urandom(16).hex()
        sample=dict(topic=topic,event="message",message="Version retirée",title="fictif")
        events=[dict(sample,id=str(i),time=now-i*86400) for i in range(40)]
        with patch.object(rt,"preferences",{"retention":30}),patch.object(time,"time",return_value=now):
            self.assertEqual(len(rt.merge([],events+events,topic)),31)

    def test_expiry_header(self):
        with patch.object(rt,"reported_expiration",None):
            rt.expiration_header(Mock(headers={"GitHub-Authentication-Token-Expiration":"2030-01-02 00:00:00 UTC"}))
            self.assertEqual(rt.reported_expiration,"2030-01-02")
