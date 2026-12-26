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
