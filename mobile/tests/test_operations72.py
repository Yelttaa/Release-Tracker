"""Écritures chiffrées et protections conservées à la transition."""
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch
import threading
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import unified71
import windows


class Persistence(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        if sys.platform!="win32":
            p=patch.object(windows,"protect",side_effect=lambda b,*a:b)
            self.addCleanup(p.stop)
            p.start()

    def test_old_commands_inert_and_protections_preserved(self):
        old=self.root/"installs72/policy.dpapi"
        old.parent.mkdir()
        target=str(self.root/"permanent")
        unified71.save_private(old,{"root":target,"repos":{"a":{"deferred":{"tag":"v1"},
            "browserExtension72":True,"approval":True}},"reports":[{"kind":"install"}]})
        before=old.read_bytes()
        valid=dict(kind="change",target="r",value=dict(field="star",before=False,next=True))
        unified71.save_private(self.root/"pending71.dpapi",[
            dict(kind="install",target="r"),dict(kind="change",value=dict(field="installAfter")),valid])
        api=SimpleNamespace(send=lambda **body:self.fail("Une commande obsolète a été envoyée"))
        agent=windows.Agent(self.root,api,[])
        self.addCleanup(agent.db.close)
        client=unified71.Client(agent,threading.Event())
        self.assertEqual(client.pending,[valid])
        keeper=client.retention_service()
        self.assertEqual(keeper.data["protectedPaths"],[target])
        self.assertEqual(keeper.local,{"a":{"browserExtension72":True}})
        self.assertFalse(hasattr(client,"mod_action"))
        for op in ("install","verify","analyze","reinstall","confirm-test73"):
            with self.assertRaises(ValueError):agent.accept(dict(id=str(windows.uuid.uuid4()),kind=op))
            with self.assertRaises(ValueError):client.retention(op)
        self.assertEqual(old.read_bytes(),before)

    def test_short_windows_file_lock(self):
        target=self.root/"prefs.dpapi"
        error=PermissionError()
        error.winerror=5
        replace=Path.replace
        attempts=[]
        def locked(path,to):
            attempts.append(path)
            if len(attempts)==1:raise error
            return replace(path,to)
        with patch.object(Path,"replace",locked):
            unified71.save_private(target,{"v":123})
        self.assertEqual(unified71.read_private(target),{"v":123})
        self.assertEqual(len(attempts),2)
