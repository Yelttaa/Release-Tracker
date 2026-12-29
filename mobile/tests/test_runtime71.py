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

    def test_launch_request_retains_first_menu_and_order(self):
        requests=app.LaunchRequests()
        self.assertFalse(requests.ready.is_set())
        requests.put(4)
        requests.put_nowait(2)
        self.assertTrue(requests.ready.is_set())
        self.assertEqual([requests.get_nowait(),requests.get_nowait()],[4,2])

    @unittest.skipUnless(os.name=="nt","Signal natif Windows")
    def test_background_wait_ends_on_tray_exit_menu_or_relaunch(self):
        for action in ("exit","menu","reopen","tray_error"):
            with self.subTest(action=action):
                scope="UnifiedTest."+uuid.uuid4().hex
                owner=app.rt.Instance(False,scope,False)
                self.addCleanup(owner.close)
                desk=MagicMock()
                def tray(stop,requests,**kwargs):
                    if action=="exit":stop.set()
                    elif action=="menu":requests.put(4)
                    elif action=="tray_error":raise OSError()
                    else:
                        other=app.rt.Instance(False,scope,True)
                        other.close()
                    if not stop.wait(3):stop.set()  # Borne en cas de régression.
                with patch.object(app.rt,"instance",owner,create=True),patch.object(app.rt,"tray",tray), \
                     patch.object(app,"tray_logo",return_value=None),patch.object(app,"work"), \
                     patch.dict(sys.modules,{"desk71":desk}):
                    app.loop(self.agent,True)
                if action=="exit":desk.application.assert_not_called()
                else:
                    desk.Unified.return_value.reveal.assert_called_once_with()
                    pages=desk.Unified.call_args.args[2]
                    self.assertEqual(pages.get_nowait(),4 if action=="menu" else 0)
                    self.assertTrue(pages.empty())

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
