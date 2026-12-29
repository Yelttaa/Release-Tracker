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
        self.row={"repo":"demo/orbite","id":"r","active":True,"repoType":"mod"}
        self.snap=dict(repos=[self.row],installRequests=[],commands=[])
        self.client=SimpleNamespace(agent=self.agent,load=lambda:self.snap)
        self.s=SimpleNamespace(client=self.client,home=self.agent.root/"installs72",data={"root":str(self.home/"jeu")},local={"r":{}},
                               demo=False,lock=self.agent.lock)
        self.s.manager=lambda loc,recover:SimpleNamespace(verify=lambda repo:{"verified":True})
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
        clean.receipt(self.s,self.row,[j],"v1")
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

    def test_same_version_downloaded_after_recycling_has_its_own_controls(self):
        from local72 import LocalActions
        self.s.cleanup_list=lambda snapshot:LocalActions.cleanup_list(self.s,snapshot)
        first,path=self.create()
        second,_=self.create("reglages.ini")
        self.assertEqual(self.run_sweep(),1)
        self.now+=1000
        fresh,new_path=self.create(age=1)
        self.assertEqual(new_path,path)
        groups=self.s.cleanup_list(self.snap)
        self.assertEqual(len(groups),2)
        current=next(g for g in groups if not g["recycled"])
        past=next(g for g in groups if g["recycled"])
        self.assertCountEqual(past["ids"],[first["id"],second["id"]])
        self.assertEqual(current["ids"],[fresh["id"]])
        clean.synchronize(self.s,self.snap)
        self.assertEqual(fresh["cleanupAt"],fresh["completedAt"]+clean.DELAY)
        clean.control(self.s,"pin",current["id"])
        self.now+=clean.DELAY
        self.assertFalse(self.run_sweep())
        self.assertTrue(new_path.exists())
        self.trash.assert_called_once()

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

    def test_file_added_during_reservation_is_preserved(self):
        job,folder=self.create()
        original=clean.mark
        added=folder/"personnel.txt"
        def reserve(agent,jobs,stage):
            original(agent,jobs,stage)
            if stage=="pending":added.write_text("nouveau")
        with patch.object(clean,"mark",side_effect=reserve):
            self.assertFalse(self.run_sweep())
        self.assertEqual(added.read_text(),"nouveau")
        self.assertFalse(job.get("recycling72"))
        self.trash.assert_not_called()

    def test_installation_rechecked_before_trash_without_recovery(self):
        import modengine72
        job,folder=self.create()
        root=Path(self.s.data["root"])
        root.mkdir()
        manager=modengine72.Manager(root,self.s.home/"sauvegardes",game_open=lambda:False)
        def readonly(loc,*,recover):
            self.assertFalse(recover)
            return manager
        self.s.manager=readonly
        self.assertFalse(self.run_sweep())
        plan=manager.plan(self.row["repo"],"v1",folder/"test.asi",[dict(source="test.asi",destination="bin/plugins")])
        manager.install(plan,approved=plan["signature"])
        target=root/"bin/plugins/test.asi"
        target.write_bytes(b"mod")
        self.assertFalse(self.run_sweep())
        self.assertEqual(target.read_bytes(),b"mod")
        self.assertTrue(folder.is_dir())
        self.trash.assert_not_called()
        target.write_bytes(b"abc")
        original=clean.mark
        def reserve(agent,jobs,stage):
            original(agent,jobs,stage)
            if stage=="pending":target.write_bytes(b"mod")
        with patch.object(clean,"mark",side_effect=reserve):
            self.assertFalse(self.run_sweep())
        self.trash.assert_not_called()
        self.assertFalse(job.get("recycling72"))
        self.assertEqual(target.read_bytes(),b"mod")
        target.write_bytes(b"abc")
        self.assertEqual(self.run_sweep(),1)

    def test_new_transfer_during_final_check_protects_folder(self):
        job,folder=self.create()
        original=clean.intact
        def enqueue(agent,base,group):
            ok=original(agent,base,group)
            other=dict(job,id=str(uuid.uuid4()),state="queued",recycling72=False)
            agent.jobs[other["id"]]=other
            return ok
        with patch.object(clean,"intact",side_effect=enqueue):
            self.assertFalse(self.run_sweep())
        self.assertTrue(folder.is_dir())
        self.assertFalse(job.get("recycling72"))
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
        self.s.local["r"]["deferred"]={"tag":"v1"}
        self.assertFalse(self.run_sweep())
        self.s.local["r"].pop("deferred")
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

    def test_external_reference_without_local_receipt_is_not_disposable(self):
        j,folder=self.create()
        self.s.local["r"].clear()
        (self.home/"application.txt").write_text(str(folder))
        self.assertEqual(self.run_sweep(),0)
        self.trash.assert_not_called()

    def test_permanent_and_non_mod_destinations(self):
        j,folder=self.create()
        for kind in ("extension","other","windows","tools","watch","unknown",None):
            self.row["repoType"]=kind
            self.assertFalse(self.run_sweep())
        self.row["repoType"]="mod"
        self.s.local["external"]={"protectedPaths":[str(folder)]}
        self.assertFalse(self.run_sweep())
        self.trash.assert_not_called()

    def test_browser_extension_never_becomes_temporary_after_type_change(self):
        from local72 import LocalActions
        job,folder=self.create()
        self.row["repoType"]="extension"
        self.agent.settings["cleanup48"]=False
        self.assertFalse(self.run_sweep())
        self.assertNotIn("temporary72",self.s.local["r"])
        self.row["repoType"]="mod"
        self.agent.settings["cleanup48"]=True
        clean.receipt(self.s,self.row,[job],"v1")
        self.assertFalse(self.run_sweep())
        self.s.cleanup_list=lambda snapshot:LocalActions.cleanup_list(self.s,snapshot)
        clean.synchronize(self.s,self.snap)
        self.assertEqual(job["cleanupAt"],0)
        self.assertIsNone(self.s.cleanup_list(self.snap)[0]["deadline"])
        self.assertTrue(folder.exists())
        self.trash.assert_not_called()

    def test_offline_extension_reclassification_cannot_restore_an_old_receipt(self):
        job,folder=self.create()
        self.row["browserExtension72"]=True
        self.assertFalse(self.run_sweep())
        self.row.pop("browserExtension72")
        self.row["id"]="nouveau"
        self.s.local["nouveau"]={"temporary72":{job["id"]:dict(version="v1",identity=job["output72"],
                                                            root=self.s.data["root"])}}
        self.assertFalse(self.run_sweep())
        self.assertTrue(folder.exists())
        self.trash.assert_not_called()

    def test_transfer_marker_ignores_later_repo_changes_and_does_not_archive(self):
        job,folder=self.create("exemple.zip",archive=True)
        job["command"]["browserExtension72"]=True
        self.agent.update(job,state="done")
        self.assertIsNone(clean.deadline(job))
        next_job=dict(job,command=dict(job["command"],tag="v2",browserExtension72=False),
                      browserExtension72=False,completedAt=self.now)
        self.agent.archive_previous(next_job)
        self.assertTrue(folder.exists())
        self.assertFalse(self.run_sweep())
        self.trash.assert_not_called()

    def test_nested_manifest_with_valid_proof_protects_the_whole_archive(self):
        job,folder=self.create("exemple.zip",archive=True)
        inner=folder/"version"/"navigateur"
        inner.mkdir(parents=True)
        (inner/"Manifest.json").write_text('{"manifest_version":3}')
        self.agent.update(job,proof=windows.archive.fingerprint(folder))
        self.assertTrue(self.agent.valid_folder(job))
        self.assertFalse(self.run_sweep())
        self.assertTrue(inner.exists())
        self.trash.assert_not_called()

    def test_individual_delay_and_pin(self):
        j,folder=self.create(age=86400000)
        self.snap["prefs"]={"install72":{"cleanupHours":168}}
        self.assertFalse(self.run_sweep())
        self.row["install72"]={"cleanupHours":0}
        self.assertFalse(self.run_sweep())
        self.row["install72"]["cleanupHours"]=24
        clean.control(self.s,"pin",j["id"])
        self.assertFalse(self.run_sweep())
        clean.control(self.s,"unpin",j["id"])
        with patch.object(clean.time,"time",return_value=self.now/1000):
            clean.control(self.s,"snooze",j["id"])
        self.assertFalse(self.run_sweep())
        self.now+=86400000
        self.assertTrue(self.run_sweep())
        self.assertIn("recycledAt72",j)

    def test_mobile_delay_idempotent_after_reconnect_then_keep(self):
        from local72 import LocalActions
        self.s.cleanup_list=lambda snapshot:LocalActions.cleanup_list(self.s,snapshot)
        j,folder=self.create(age=1000)
        k,_=self.create(name="second.dll",age=1000)
        clean.synchronize(self.s,self.snap)
        at=j["completedAt"]+clean.DELAY
        self.assertEqual(k["cleanupAt"],at)
        self.agent.retention_requests=[dict(id="a",target=k["id"],value="delay")]
        with patch.object(clean.time,"time",return_value=self.now/1000):
            clean.review(self.s)
            self.agent.retention_ack=set()
            clean.review(self.s)
        self.assertEqual(j["cleanupAt"],at+86400000)
        self.assertEqual(k["cleanupAt"],j["cleanupAt"])
        self.assertEqual(self.agent.retention_ack,{"a"})
        self.agent.retention_requests=[dict(id="b",target=k["id"],value="keep")]
        clean.review(self.s)
        self.assertEqual((j["cleanupAt"],k["cleanupAt"]),(0,0))
        self.assertTrue(folder.exists())
        self.trash.assert_not_called()
