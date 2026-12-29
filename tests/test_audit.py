"""Recette sans identifiants réels, sans modification de Run et sans envoi réseau."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import Receiver as rt
import migration65 as migration
import runtime65


class MemoryRun:
    def __init__(self,value):
        self.value=value

    def read(self):
        return self.value

    def change(self,expected,desired):
        if self.value!=expected:raise ValueError()
        self.value=desired


class StartupChecks(unittest.TestCase):
    def setUp(self):
        self.registry=migration.Startup(rt)
        self.local=MemoryRun("ancienne commande")
        for field,fn in (("_local",self.local.read),("_replace",self.local.change)):
            mock=patch.object(self.registry,field,side_effect=fn)
            mock.start()
            self.addCleanup(mock.stop)

    def test_unconfirmed_entry_never_changed(self):
        with patch.object(self.registry,"_confirm",side_effect=OSError):
            with self.assertRaises(OSError):self.registry.change(self.local.value,None)
        self.registry._replace.assert_not_called()

    def test_removed_registration_mode_cannot_launch_a_session(self):
        from tools import recette_windows65
        result=subprocess.run([sys.executable,"-I","-B",recette_windows65.__file__,"--session-github"],
                              capture_output=True,timeout=10)
        self.assertNotEqual(result.returncode,0)
        self.assertIn(b"--registre-temporaire",result.stderr)

    def test_unconfirmed_write_restores_exact_previous_state(self):
        for previous,desired in (("avant","après"),(None,"ajout"),("avant",None)):
            with self.subTest(previous=previous,desired=desired):
                self.local.value=previous
                with patch.object(self.registry,"_confirm",side_effect=[None,OSError(),None]) as check:
                    with self.assertRaises(OSError):self.registry.change(previous,desired)
                    self.assertEqual([c.args[0] for c in check.call_args_list],[previous,desired,previous])
                self.assertEqual(self.local.value,previous)

    def test_concurrent_change_never_reverted(self):
        def verify(value):
            if value=="nouvelle":
                self.local.value="tierce"
                raise OSError()
        with patch.object(self.registry,"_confirm",side_effect=verify):
            with self.assertRaises(OSError):self.registry.change(self.local.value,"nouvelle")
        self.assertEqual(self.local.value,"tierce")

    def test_provider_timeout_never_reports_success(self):
        with patch.dict(os.environ,{"SystemRoot":"Windows","UNRELATED":"ignored"}), \
             patch.object(subprocess,"run",side_effect=subprocess.TimeoutExpired("probe",30)) as run:
            with self.assertRaises(OSError):self.registry.read()
        self.assertEqual(run.call_args.kwargs["timeout"],30)
        self.assertNotIn("UNRELATED",run.call_args.kwargs["env"])
        self.assertNotIn(self.local.value,str(run.call_args.args))
        self.assertEqual(run.call_args.kwargs["stdout"],subprocess.DEVNULL)

    @unittest.skipUnless(os.name=="nt","Registre Windows simulé")
    def test_missing_run_key_requires_two_independent_reads(self):
        import winreg
        with patch.object(subprocess,"run") as process,patch.object(winreg,"OpenKey") as local:
            process.return_value.returncode=20
            with self.assertRaises(OSError):self.registry._confirm(None)
            local.side_effect=PermissionError()
            with self.assertRaises(OSError):self.registry._confirm(None)
            local.side_effect=FileNotFoundError()
            self.registry._confirm(None)
            with self.assertRaises(OSError):self.registry._confirm("commande")
            process.return_value.returncode=21
            with self.assertRaises(OSError):self.registry._confirm(None)


@unittest.skipUnless(os.name=="nt","DPAPI et lancement isolé Windows")
class Migration(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base=Path(temp.name).resolve()
        old=base/"previous"
        old.mkdir()
        dest=base/"candidate"
        cfg=patch.multiple(rt,root=dest,legacy_root=old,script=dest/"Receiver.pyw",
                           settings=dest/"Receiver.dat",history_path=dest/"History.dat",
                           dispatch_file=dest/"Dispatch.dat",journal=dest/"log",preferences={},completed={})
        cfg.start()
        self.addCleanup(cfg.stop)
        # No network access on test machines without the pinned client environment.
        provision=patch.object(runtime65,"prepare")
        provision.start()
        self.addCleanup(provision.stop)
        self.old=old
        self.exe=Path(sys.executable).with_name("pythonw.exe")
        self.before=migration.command(old/"Receiver.pyw",self.exe)
        self.runkey=MemoryRun(self.before)
        self.topic=os.urandom(24).hex()
        self.history=[["row",int(time.time()),"Exemple","Version retirée"]]
        self.token=os.urandom(28).hex()
        (old/"Receiver.pyw").write_bytes(b"VERSION = 540\n")
        (old/"Receiver.dat").write_bytes(rt.protect(json.dumps([self.topic,True]).encode()))
        (old/"History.dat").write_bytes(rt.protect(json.dumps(self.history).encode()))
        (old/"Dispatch.dat").write_bytes(rt.protect(self.token.encode()))
        (old/"no-update").touch()
        edit=rt.edits_file(self.topic).name
        (old/edit).write_bytes(rt.protect(json.dumps({"x/a":["x/a",True,True,int(time.time())]}).encode()))
        self.initial=self.snapshot()

    def snapshot(self):
        return {p.name:p.read_bytes() for p in self.old.iterdir()}

    def install(self):
        topic,extra=rt.load_profile(legacy=True)
        migration.install(rt,topic,extra,self.runkey)

    def test_roundtrip_real_dpapi_and_isolated_zipapp(self):
        self.install()
        self.assertTrue(migration.owns(self.runkey.value,rt.script))
        self.assertEqual(rt.load_profile(),(self.topic,True))
        self.assertEqual(rt.history(),self.history)
        self.assertTrue((rt.root/"no-update").exists())
        self.assertEqual(rt.protect(rt.dispatch_file.read_bytes(),True).decode(),self.token)
        self.assertIn("x/a",rt.local_edits(self.topic))
        self.assertEqual(len(rt.preview_changes([],rt.local_edits(self.topic),0)),1)
        for f in rt.root.glob("*.dat"):
            self.assertNotIn(self.topic.encode(),f.read_bytes())
            self.assertNotIn(self.token.encode(),f.read_bytes())
        migration.rollback(rt,self.runkey)
        self.assertEqual(self.runkey.value,self.before)
        self.assertEqual(self.initial,self.snapshot())

    def test_disabled_startup_stays_disabled(self):
        self.runkey.value=None
        with patch.object(migration,"validate_package"):self.install()
        self.assertIsNone(self.runkey.value)
        migration.set_startup(rt,True,self.runkey)
        self.assertTrue(migration.set_startup(rt,None,self.runkey))
        migration.rollback(rt,self.runkey)
        self.assertIsNone(self.runkey.value)
        self.assertEqual(self.initial,self.snapshot())

    def test_conflicting_registration_is_not_overwritten(self):
        self.runkey.value=self.before+" --other"
        with self.assertRaises(ValueError):self.install()
        self.assertFalse(rt.root.exists())
        self.assertEqual(self.initial,self.snapshot())

    def test_incomplete_package_never_activated(self):
        with patch.object(migration,"validate_package",side_effect=ValueError()):
            with self.assertRaises(ValueError):self.install()
        self.assertFalse(rt.root.exists())
        self.assertEqual(self.initial,self.snapshot())
        self.assertEqual(self.runkey.value,self.before)

    def test_restart_after_failed_registration(self):
        with patch.object(migration,"validate_package"):
            with patch.object(self.runkey,"change",side_effect=OSError()):
                with self.assertRaises(OSError):self.install()
            self.assertEqual(self.runkey.value,self.before)
            self.install()
            self.assertTrue(migration.owns(self.runkey.value,rt.script))
            self.runkey.value="another application"
            with self.assertRaises(ValueError):migration.rollback(rt,self.runkey)
        self.assertEqual(self.initial,self.snapshot())

    def test_unreadable_profile_is_not_replaced(self):
        rt.root.mkdir()
        path=rt.root/"Desktop.dat"
        path.write_bytes(b"invalid")
        with self.assertRaises((ValueError,OSError)):rt.load_desktop_settings()
        self.assertEqual(path.read_bytes(),b"invalid")
        rt.history_path.write_bytes(b"invalid")
        with patch.object(rt,"build_opener") as client:
            rt.history_worker(self.topic,threading.Event())
            client.assert_not_called()
        self.assertEqual(rt.history_path.read_bytes(),b"invalid")

    def test_single_owner_across_processes(self):
        scope="RTTest"+os.urandom(12).hex()
        owner=rt.Instance(False,scope)
        try:
            self.assertTrue(owner.primary)
            code=("import sys; sys.path.insert(0,sys.argv[1]); import Receiver as app;"
                  "other=app.Instance(False,sys.argv[2]); assert not other.primary; other.close()")
            subprocess.run([sys.executable,"-I","-B","-c",code,str(Path(rt.__file__).parent),scope],
                           timeout=12,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
            self.assertTrue(owner.requested(500))
        finally:owner.close()
        again=rt.Instance(False,scope)
        try:self.assertTrue(again.primary)
        finally:again.close()
