from pathlib import Path
import tempfile
import sys
import os
import unittest
from unittest.mock import patch, MagicMock
from types import SimpleNamespace
import threading
import uuid
from urllib.error import HTTPError

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import unified71 as app
import windows


class Relay:
    def __init__(self):
        self.online=False
        self.category=None
        self.writes=0

    def send(self,op,**kw):
        if not self.online:raise ConnectionError()
        if op=="desktop":
            if kw.get("revision")=="ok":return {"unchanged":True}
            return {"revision":"ok","commands":[],"jobs":[]}
        if op!="desktop-action":raise AssertionError()
        value=kw["value"]
        if self.category==value["next"]:return {}
        if self.category!=value["before"]:raise HTTPError(None,409,"Conflict",None,None)
        self.writes+=1
        self.category=value["next"]
        return {}


class Runtime(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.relay=Relay()
        self.agent=SimpleNamespace(root=self.root,api=self.relay)
        self.wake=threading.Event()
        if os.name!="nt":
            fake=patch.object(windows,"protect",side_effect=lambda x,*args:x)
            fake.start()
            self.addCleanup(fake.stop)

    def edit(self,client,value):
        client.change(kind="change",target="r1",value=dict(field="category",before=None,next=value))

    def test_disconnect_restart_and_idempotent_recovery(self):
        client=app.Client(self.agent,self.wake)
        with self.assertRaises(OSError):self.edit(client,"Audio")
        restarted=app.Client(self.agent,self.wake)
        self.assertEqual(len(restarted.pending),1)
        self.relay.online=True
        snap=restarted.load()
        self.assertEqual(restarted.load(),snap)
        self.assertEqual(self.relay.writes,1)
        self.assertEqual(self.relay.category,"Audio")
        self.assertFalse(restarted.pending)
        stale=app.Client(self.agent,self.wake)
        self.edit(stale,"Audio")
        self.assertEqual(self.relay.writes,1)

    def test_conflict_requires_explicit_choice(self):
        client=app.Client(self.agent,self.wake)
        self.relay.online=True
        self.relay.category="Outils"
        self.edit(client,"Audio")
        self.assertIsNotNone(client.conflict)
        self.assertEqual(self.relay.category,"Outils")
        client.resolve(client.conflict,True,self.relay.category)
        self.assertEqual(self.relay.category,"Audio")

    def test_do_not_replay_a_download_when_its_receipt_is_unknown(self):
        client=app.Client(self.agent,self.wake)
        with self.assertRaises(OSError):client.change(kind="download",target="gh-123")
        self.assertEqual(client.pending,[])

    def test_independent_startup_command_without_registry_write(self):
        registry=MagicMock()
        registry.KEY_READ=1
        registry.KEY_SET_VALUE=2
        value=[]
        registry.SetValueEx.side_effect=lambda *args:value.append(args)
        registry.QueryValueEx.side_effect=lambda *args:(value[0][-1],1)
        with patch.dict(sys.modules,{"winreg":registry}):app.register()
        self.assertEqual(value[0][1],"ReleaseTrackerUnified71")
        self.assertIn("unified71.py",value[0][-1])
        self.assertIn("--background",value[0][-1])
        self.assertNotIn("Receiver.pyw",value[0][-1])

    @unittest.skipUnless(os.name=="nt","Windows uniquement")
    def test_background_single_owner_and_reopen(self):
        scope="UnifiedTest."+uuid.uuid4().hex
        owner=app.rt.Instance(False,scope,False)
        self.addCleanup(owner.close)
        other=app.rt.Instance(False,scope,True)
        self.addCleanup(other.close)
        self.assertTrue(owner.primary)
        self.assertFalse(other.primary)
        self.assertTrue(owner.requested(300))

    def test_seed_contains_neither_private_names_nor_paths(self):
        from stage71 import seed_items
        snap={"repos":[dict(repo="demo/atlas",active=True,approved=True,id="ref")]}
        found={"demo/atlas":dict(installed="v2",folder=str(self.root),downloaded="v3",at=23,extracted=True)}
        rows=seed_items(snap,found)
        self.assertEqual(rows,[dict(id="ref",downloaded="v3",installed="v2",at=23,extracted=True)])
        found["demo/atlas"]["dateSource"]="extraction"
        self.assertEqual(seed_items(snap,found)[0]["dateSource"],"extraction")
        found["demo/atlas"].update(at=0,dateSource="journal")
        self.assertIsNone(seed_items(snap,found)[0]["at"])
