from pathlib import Path
import tempfile
import sys
import io
import threading
import unittest
from unittest.mock import patch
import zipfile
from types import SimpleNamespace
import os

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import profile71
import windows
import unified71


class Parity(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        if os.name!="nt":
            fake=patch.object(windows,"protect",side_effect=lambda x,*args:x)
            fake.start()
            self.addCleanup(fake.stop)

    def test_current_not_frozen_scope(self):
        snap=dict(repos=[dict(repo="demo/atlas",active=True,star=False)])
        with self.assertRaises(ValueError):profile71.current_sources(snap,{"demo/atlas":True})
        with self.assertRaises(ValueError):profile71.current_sources(snap,{})
        self.assertEqual(profile71.current_sources(snap,{"demo/atlas":False}),[dict(repo="demo/atlas",star=False)])

    def test_no_path_in_payload(self):
        prefs=dict(extract=False,delete_zip=False,installations={"demo/atlas":str(self.root)},aliases={"demo/atlas":"privé"},
                   archive_rules={"demo/atlas":{"extract":True,"notify":False}})
        meta={"demo/atlas":{"rule":{"start":22,"end":7,"translate":False}}}
        profile=dict(preferences=prefs)
        r=profile71.legacy_payload(profile,dict(repos=[dict(repo="demo/atlas",id="a",active=True)]),meta)
        self.assertNotIn("privé",str(r))
        self.assertNotIn(str(self.root),str(r))
        self.assertTrue(r["prefs"]["zipOnly"])
        self.assertEqual(r["rules"],[dict(id="a",silentHours=[22,7],translate=False,zipOnly=False,transferAlert=False)])
        self.assertEqual(profile71.desktop_settings(profile,self.root)["aliases"],prefs["aliases"])

    def test_interrupt_after_three_preserves_remaining_edits(self):
        accepted=set()
        def send(**params):
            if len(accepted)==3:raise ConnectionError()
            accepted.add(params["target"])
        agent=SimpleNamespace(root=self.root,api=SimpleNamespace(send=send))
        client=unified71.Client(agent,threading.Event())
        edits=[dict(kind="change",target=str(i),value=dict(field="local",before=None,next="v1")) for i in range(17)]
        with self.assertRaises(ConnectionError):client.batch(edits)
        resumed=unified71.Client(agent,threading.Event())
        self.assertEqual(len(resumed.pending),14)
        agent.api.send=lambda **kw:accepted.add(kw["target"])
        resumed.flush()
        self.assertEqual(len(accepted),17)
        self.assertEqual(resumed.pending,[])

    def test_snapshot_no_overwrite_no_traversal(self):
        src=self.root/"backup.dpapi"
        out=self.root/"copy"
        for name in ("../file","mobile/../f","mobile/CON","windows/a:b","mobile/valid.dat"):
            data=io.BytesIO()
            with zipfile.ZipFile(data,"w") as z:z.writestr(name,b"safe")
            src.write_bytes(windows.protect(data.getvalue()))
            if name=="mobile/valid.dat":
                self.assertEqual(profile71.restore_copy(src,out),1)
                self.assertEqual((out/name).read_bytes(),b"safe")
                with self.assertRaises(ValueError):profile71.restore_copy(src,out)
            else:
                with self.assertRaises(ValueError):profile71.restore_copy(src,out)
                self.assertFalse(out.exists())

    def test_journal_complete_minimized_and_batched(self):
        rows=[[str(i),123,"Titre confidentiel","https://github.com/demo/atlas/releases/tag/v1\nTexte privé"] for i in range(201)]
        snap=dict(repos=[dict(id="r",repo="demo/atlas")])
        batches=[]
        def record(**fields):
            self.assertEqual(fields["op"],"desktop-import-history")
            batches.append(fields["events"])
            return dict(received=len(batches[-1]))
        self.assertEqual(profile71.sync_history(SimpleNamespace(send=record),dict(alerts=rows,desktop={}),snap),201)
        self.assertEqual([len(x) for x in batches],[100,100,1])
        self.assertEqual(batches[2][0],dict(source="r",kind="release",ordinal=200,tag="v1",at=123000))
        for word in ("confidentiel","privé","github","atlas"):self.assertNotIn(word,str(batches))
