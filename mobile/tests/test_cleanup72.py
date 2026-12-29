"""Vrais dossiers synthétiques. Le déplacement est doublé dans le laboratoire."""
from pathlib import Path
import tempfile
import json
import sys
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import uuid

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import cleanup72 as clean
import windows


class Cleanup(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        self.agent=windows.Agent(self.home/"profil",None,[dict(repo="demo/orbite")],can_open=True)
        self.agent.install_capable72=True
        self.addCleanup(self.agent.db.close)
        self.now=2*clean.DELAY
        self.row={"repo":"demo/orbite","id":"r","active":True}
        self.snap=dict(repos=[self.row],installRequests=[],commands=[])
        self.client=SimpleNamespace(agent=self.agent,load=lambda:self.snap)
        self.s=SimpleNamespace(client=self.client,home=self.agent.root/"installs72",data={},local={},
                               demo=False,lock=self.agent.lock)
        self.bin=self.home/"corbeille-de-test"
        def move(path):
            self.assertEqual(path.parent.resolve(),(self.agent.root/"files").resolve())
            self.assertFalse(self.bin.exists())
            path.rename(self.bin)
            return True
        double=patch.object(clean,"trash",side_effect=move)
        self.addCleanup(double.stop)
        self.trash=double.start()

    def create(self,name="test.asi",age=clean.DELAY,archive=False):
        ident=str(uuid.uuid4())
        cmd=dict(repo="demo/orbite",file=name,tag="v1",release="gh-1",asset=1,total=3)
        j=dict(id=ident,layout=2,copy=1,naming=71,command=cmd,state="queued",seq=0)
        base=self.agent.folder(j)
        base.mkdir(parents=True,exist_ok=True)
        target=base/("test.dll" if archive else name)
        target.write_bytes(b"abc")
        self.agent.jobs[ident]=j
        with self.agent.db:self.agent.db.execute("INSERT INTO operations VALUES(?,1,?)",(ident,json.dumps(j)))
        proof={"proof":windows.archive.fingerprint(base)} if archive else {"fileHash":self.agent.file_hash(target)}
        self.agent.update(j,state="done",verified=True,completedAt=self.now-age,extracted=archive,**proof)
        return j,base

    def run_sweep(self):return clean.sweep(self.s,self.snap,self.now)

    def test_exact_deadline_and_receipt(self):
        job,folder=self.create(age=clean.DELAY-1)
        self.assertEqual(self.run_sweep(),0)
        self.now+=1
        self.assertEqual(self.run_sweep(),1)
        self.assertFalse(folder.exists())
        self.assertEqual((self.bin/"test.asi").read_bytes(),b"abc")
        self.assertTrue(job["recycled"])
        self.assertEqual(job["state"],"done")
        self.assertTrue(job["verified"])
        row=self.agent.db.execute("SELECT job FROM operations").fetchone()
        self.assertTrue(json.loads(row[0])["recycled"])
        self.assertRaises(ValueError,self.agent.checked_destination,job)
        self.bin.rename(folder)
        self.assertEqual(self.run_sweep(),0)
        self.assertTrue(folder.exists())

    def test_shared_last_download_and_one_move(self):
        first,_=self.create("test.asi")
        second,_=self.create("reglages.ini",age=1)
        self.assertFalse(self.run_sweep())
        self.now+=clean.DELAY
        self.assertEqual(self.run_sweep(),1)
        self.assertTrue(first["recycled"] and second["recycled"])
        self.assertEqual(self.trash.call_count,1)

    def test_archive_intact_only(self):
        job,folder=self.create("exemple.zip",archive=True)
        (folder/"personnel").mkdir()
        self.assertEqual(self.run_sweep(),0)
        (folder/"personnel").rename(self.home/"conserve")
        self.assertEqual(self.run_sweep(),1)
        self.assertTrue(job["recycled"])

    def test_new_modified_or_unknown_files(self):
        job,folder=self.create()
        (folder/"personnel.txt").write_text("à conserver")
        self.assertFalse(self.run_sweep())
        (folder/"personnel.txt").rename(self.home/"conserve")
        (folder/"test.asi").write_bytes(b"xyz")
        self.assertFalse(self.run_sweep())
        self.trash.assert_not_called()

    def test_replaced_directory_same_bytes(self):
        job,folder=self.create()
        folder.rename(self.home/"autre")
        folder.mkdir()
        (folder/"test.asi").write_bytes(b"abc")
        self.assertFalse(self.run_sweep())
        self.trash.assert_not_called()

    def test_no_retroactive_cleanup_or_unverified_data(self):
        job,_=self.create()
        for key in ("output72","verified","completedAt","fileHash"):
            original=job.pop(key)
            self.assertFalse(self.run_sweep())
            job[key]=original
        self.trash.assert_not_called()

    def test_user_disabled_and_pending_commands(self):
        job,folder=self.create()
        self.agent.settings["cleanup48"]=False
        self.assertFalse(self.run_sweep())
        self.agent.settings.clear()
        self.snap["installRequests"]=[{"target":"r"}]
        self.assertFalse(self.run_sweep())
        self.snap["installRequests"]=[]
        self.snap["commands"]=[{"target":job["id"]}]
        self.assertFalse(self.run_sweep())
        self.snap["commands"]=[]
        for stage in clean.WAITING:
            self.row["installState"]=dict(state=stage,tag="v1")
            self.assertFalse(self.run_sweep())
        self.row["installState"]=dict(state="verified",tag="v1")
        self.s.local["r"]={"deferred":{"tag":"v1"}}
        self.assertFalse(self.run_sweep())
        self.s.local.clear()
        self.assertEqual(self.run_sweep(),1)

    def test_no_permanent_fallback(self):
        job,folder=self.create()
        self.trash.side_effect=None
        self.trash.return_value=False
        self.assertFalse(self.run_sweep())
        self.assertFalse(job.get("recycled"))
        self.assertTrue(folder.exists())
        self.assertFalse(job["recycling72"])

    def test_preserve_old_installation_and_game_paths(self):
        job,folder=self.create()
        self.agent.settings["installations"]={"demo/orbite":str(self.home/"installation")}
        self.assertFalse(self.run_sweep())
        self.agent.settings.clear()
        self.s.data["root"]=str(folder/"jeu")
        self.assertFalse(self.run_sweep())
        self.s.data.clear()
        self.s.data["game"]=str(folder/"programme.exe")
        self.assertFalse(self.run_sweep())
        self.trash.assert_not_called()

    def test_recovery_after_interruption(self):
        job,folder=self.create()
        self.trash.side_effect=OSError("interruption")
        self.assertFalse(self.run_sweep())
        self.assertTrue(folder.exists())
        self.assertFalse(self.run_sweep())
        self.trash.assert_called_once()
        self.assertTrue(job["recycling72"])

    def test_timer_uses_completion_and_no_early_cleanup(self):
        job,folder=self.create(age=1000)
        with patch.object(clean.time,"time",return_value=self.now/1000):
            clean.review(self.s)
        self.assertGreater(self.client.cleanup_at,self.now)
        with patch.object(clean.time,"time",return_value=(job["completedAt"]+clean.DELAY)/1000):
            clean.review(self.s)
        self.assertTrue(job["recycled"])
