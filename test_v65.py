"""Tests V6.5 isolés. Aucune connexion au profil installé."""
import io
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

import Receiver as rt
import tracker as monitor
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
        self.assertFalse(list(rt.eligible(rows,True)))
        rows[0][3]["local"]="0.1"
        self.assertEqual(len(list(rt.eligible(rows,True))),1)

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
        self.assertTrue(all(v is None for d,v in m.series(rows,30)))
        now=int(time.time())
        monitor.observe(item,now,publications=2)
        monitor.observe(item,now,publications=2)
        self.assertEqual(m.series(rows,7)[-1][1],2)
        self.assertEqual(m.totals(rows,7)[0],100)
        rows.append(["y/z",False,True,{}])
        self.assertIsNone(m.series(rows,7)[-1][1])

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
