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
        self.addCleanup(self.agent.db.close)
        self.now=2*clean.DELAY
        self.row={"repo":"demo/orbite","id":"r","active":True,"repoType":"mod"}
        self.snap=dict(repos=[self.row],prefs={"downloads73":{"cleanupHours":48}},commands=[])
        self.client=SimpleNamespace(agent=self.agent,load=lambda:self.snap)
        self.client.preview=False
        self.s=clean.Retention(self.client)
        self.s.local["r"]={}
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
        j=dict(id=ident,tracked73=True,managed731=True,layout=2,copy=1,naming=71,command=cmd,state="queued",seq=0)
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

    def received(self):
        self.snap["prefs"]["downloads73"]["cleanupHours"]=0.25
        job,base=self.create("exemple.zip",900000,True)
        (base/"dossier").mkdir()
        (base/"dossier"/"outil.dll").write_bytes(b"def")
        entries=[]
        proof=windows.archive.fingerprint(base,entries=entries)
        self.agent.update(job,state="done",proof=proof,entries736=entries)
        self.assertNotIn("entries736",job)
        return job,base

    def test_subset_after_move_preserves_destination_and_original_deadline(self):
        job,base=self.received()
        when=clean.deadline(job,0.25)
        (base/"test.dll").rename(self.home/"test.dll")
        self.assertEqual(when,clean.deadline(job,0.25))
        self.now-=1
        self.assertFalse(self.run_sweep())
        self.now+=1
        self.assertTrue(self.run_sweep())
        self.assertEqual((self.home/"test.dll").read_bytes(),b"abc")
        self.assertEqual((self.bin/"dossier"/"outil.dll").read_bytes(),b"def")
        self.assertEqual(job["state"],"done")

    def test_partial_originals_require_per_file_receipt(self):
        job,base=self.received()
        (base/"dossier"/"outil.dll").unlink()
        with self.agent.db:self.agent.db.execute("DELETE FROM contents736 WHERE id=?",(job["id"],))
        self.assertFalse(self.run_sweep())
        self.assertEqual(job["cleanupStatus"],"unverified")
        self.trash.assert_not_called()

    def test_partial_removal_cannot_hide_modified_file_or_added_config(self):
        job,base=self.received()
        self.agent.settings["cleanupModified15"]=True
        (base/"test.dll").unlink()
        (base/"dossier"/"outil.dll").write_bytes(b"xyz")
        self.assertFalse(self.run_sweep())
        self.assertEqual(job["cleanupStatus"],"modified")
        (base/"dossier"/"outil.dll").unlink()
        (base/"mon profil.ini").write_bytes(b"")
        clean.control(self.s,"clean",job["id"])
        self.assertFalse(self.run_sweep())
        self.assertEqual(job["cleanupStatus"],"personal")
        self.assertFalse(job.get("cleanNow736"))
        self.trash.assert_not_called()

    def test_early_clean_reason_survives_next_poll_before_due(self):
        for status in ("personal","modified"):
            with self.subTest(status=status):
                job,base=self.received()
                self.now-=600000
                target=base/("prefs.ini" if status=="personal" else "test.dll")
                target.write_bytes(b"xyz")
                clean.control(self.s,"clean",job["id"])
                clean.synchronize(self.s,self.snap)
                self.assertEqual(job["cleanupAt"],0)
                self.assertFalse(self.run_sweep())
                clean.synchronize(self.s,self.snap)
                self.assertEqual(job["cleanupStatus"],status)
                self.assertEqual(job["cleanupAt"],self.now+600000)
                self.assertFalse(job.get("cleanNow736"))
                self.assertTrue(target.is_file())
                self.trash.assert_not_called()
                self.agent.jobs.clear()
                base.rename(self.home/status)
                self.now+=600000

    def test_extension_protected_even_after_manifest_disappears(self):
        job,base=self.received()
        (base/"manifest.json").write_bytes(b"{}")
        entries=[]
        proof=windows.archive.fingerprint(base,entries=entries)
        self.agent.update(job,state="done",proof=proof,entries736=entries)
        (base/"manifest.json").unlink()
        self.assertFalse(self.run_sweep())
        self.assertTrue(job["browserExtension72"])
        self.assertEqual(job["cleanupStatus"],"extension")

    def test_third_party_file_between_validation_and_move(self):
        job,base=self.received()
        verify=clean.verify_content
        def add(*args,**kwargs):
            result=verify(*args,**kwargs)
            self.assertIsNone(result)
            (base/"notes.txt").write_bytes(b"abc")
            return result
        with patch.object(clean,"verify_content",side_effect=add):
            self.assertFalse(self.run_sweep())
        self.assertTrue((base/"notes.txt").exists())
        self.trash.assert_not_called()

    def test_download_only_still_checks_public_identity_and_prior_consent(self):
        job,base=self.received()
        self.row.update(downloadOnly=True,approved=True,repoType="unknown")
        job["command"].update(publicId=13,downloads73={"cleanupHours":0})
        self.agent.automatic["demo/orbite"]=("pc",12)
        self.assertEqual(clean.plan(self.s,base,[job],self.snap)[0],"source")
        self.agent.automatic["demo/orbite"]=("pc",13)
        self.assertEqual(clean.plan(self.s,base,[job],self.snap)[0],"manual")
        self.assertFalse(self.run_sweep())
        job["command"]["downloads73"]["cleanupHours"]=0.25
        self.assertTrue(self.run_sweep())

    def test_offline_pin_beats_overdue_cleanup_even_before_poll(self):
        job,base=self.received()
        self.snap["retention72"]=[dict(target=job["id"],value="keep")]
        self.assertFalse(self.run_sweep())
        self.agent.retention_requests=[dict(id="keep",target=job["id"],value="keep")]
        clean.synchronize(self.s,self.snap)
        self.snap["retention72"]=[]
        self.assertEqual(clean.plan(self.s,base,[job],self.snap)[0],"pinned")
        self.assertFalse(self.run_sweep())

    def test_clean_now_remote_bound_to_one_transfer_even_after_retry(self):
        job,base=self.create(age=100)
        req=dict(id="clean",target=job["id"],value="clean",release="gh-1",at=self.now,
                 completion=job["completedAt"]-1000)
        self.agent.retention_requests=[req]
        clean.synchronize(self.s,self.snap)
        self.assertFalse(self.run_sweep())
        req.update(id="clean2",completion=job["completedAt"])
        clean.synchronize(self.s,self.snap)
        self.assertTrue(job["cleanNow736"])
        self.assertTrue(self.run_sweep())
        clean.synchronize(self.s,self.snap)
        self.assertFalse(self.run_sweep())
        self.trash.assert_called_once()

    def test_offline_other_location_and_cancelled_sibling_do_not_block(self):
        job,base=self.create()
        for changes in (dict(location71="disque_debranche"),dict(state="cancelled",output72=None)):
            ident=str(uuid.uuid4())
            self.agent.jobs[ident]=dict(job,id=ident,**changes)
        clean.synchronize(self.s,self.snap)
        self.assertTrue(self.run_sweep())

    def test_new_companion_after_manual_request_never_cleaned_early(self):
        job,base=self.create(age=5000)
        self.create("ami.dll",age=10)
        self.agent.retention_requests=[dict(id="clean",target=job["id"],value="clean",release="gh-1",
            at=self.now-4999,completion=job["completedAt"])]
        clean.synchronize(self.s,self.snap)
        self.assertFalse(self.run_sweep())
        self.assertFalse(job.get("cleanNow736"))

    def test_quarter_hour_from_completion_for_verified_folder(self):
        self.snap["prefs"]["downloads73"]["cleanupHours"]=0.25
        job,folder=self.create("test.zip",age=899999,archive=True)
        job["command"]["downloads73"]={"cleanupHours":0.25}
        job["openedAt733"]=0
        self.assertEqual(clean.deadline(job,0.25),self.now+1)
        self.assertEqual(self.run_sweep(),0)
        job["openedAt733"]=self.now
        clean.synchronize(self.s,self.snap)
        self.assertIs(type(job["cleanupAt"]),int)
        self.assertEqual(job["cleanupAt"],job["completedAt"]+900000)
        self.assertEqual(self.run_sweep(),0)
        self.assertTrue(folder.exists())
        self.now+=1
        self.assertEqual(self.run_sweep(),1)
        self.assertTrue(job["recycled"] and job["verified"])
        self.trash.assert_called_once()

    def test_quarter_hour_legacy_and_invalid_delays(self):
        job,folder=self.create(age=900000)
        job["command"]["downloads73"]={"cleanupHours":48}
        self.assertEqual(clean.deadline(job,0.25),self.now)
        self.assertEqual(clean.deadline(job,48),job["completedAt"]+clean.DELAY)
        for value in (0,-1,True,"0.25",0.24,0.26,1.25,8761):
            self.assertIsNone(clean.deadline(job,value))
            job["command"]["downloads73"]["cleanupHours"]=value
            self.assertIsNone(clean.deadline(job,0.25))
            job["command"]["downloads73"]["cleanupHours"]=48
        job["openedAt733"]=self.now
        self.snap["prefs"]["downloads73"]["cleanupHours"]=0.25
        with patch.object(clean.time,"time",return_value=self.now/1000):
            clean.control(self.s,"snooze",job["id"],snapshot=self.snap)
        self.assertEqual(clean.deadline(job,0.25),self.now+86400000)
        self.assertIs(type(job["snooze72"]),int)

    def test_quarter_hour_keeps_modified_and_in_use_outputs(self):
        self.snap["prefs"]["downloads73"]["cleanupHours"]=0.25
        job,folder=self.create(age=900001)
        with patch.object(clean,"available",return_value=False):
            self.assertFalse(self.run_sweep())
        (folder/"personnel.ini").write_text("profil")
        self.assertFalse(self.run_sweep())
        self.trash.assert_not_called()

    def test_empty_direct_folder_uses_full_quarter_hour_without_open(self):
        self.snap["prefs"]["downloads73"]["cleanupHours"]=0.25
        job,folder=self.create(age=899999)
        (folder/"test.asi").rename(self.home/"test.asi")
        job["openedAt733"]=0
        self.assertEqual(self.run_sweep(),0)
        job["openedAt733"]=self.now-899999
        self.assertEqual(self.run_sweep(),0)
        self.assertTrue(folder.is_dir())
        self.now+=1
        self.assertEqual(self.run_sweep(),1)
        self.assertTrue(job["recycled"])
        self.assertFalse(folder.exists())
        self.assertEqual((self.home/"test.asi").read_bytes(),b"abc")
        self.assertEqual(self.run_sweep(),0)
        self.trash.assert_called_once()

    def test_empty_zip_tree_waits_until_explorer_releases_it(self):
        self.snap["prefs"]["downloads73"]["cleanupHours"]=0.25
        job,folder=self.create("exemple.zip",age=900000,archive=True)
        (folder/"test.dll").rename(self.home/"test.dll")
        nested=folder/"bin"/"modules"
        nested.mkdir(parents=True)
        proof=job.pop("proof")
        self.assertEqual(self.run_sweep(),0)
        job["proof"]=proof
        for locked in (folder,nested):
            with self.subTest(locked=locked.name),patch.object(clean,"available",side_effect=lambda p:Path(p)!=locked):
                self.assertEqual(self.run_sweep(),0)
                self.assertTrue(nested.is_dir())
                self.assertFalse(job.get("recycling72"))
        self.assertEqual(self.run_sweep(),1)
        self.assertTrue((self.bin/"bin"/"modules").is_dir())
        self.assertTrue(job["recycled"])
        self.trash.assert_called_once()

    def test_empty_or_hidden_personal_configuration_is_not_an_empty_folder(self):
        self.snap["prefs"]["downloads73"]["cleanupHours"]=0.25
        _,folder=self.create("exemple.zip",age=900000,archive=True)
        (folder/"test.dll").rename(self.home/"test.dll")
        nested=folder/"profil"
        nested.mkdir()
        for name,content in (("personnel.ini",b""),(".reglages.json",b'{"mode":"local"}')):
            with self.subTest(name=name):
                file=nested/name
                file.write_bytes(content)
                if sys.platform=="win32" and name.startswith("."):
                    import ctypes
                    self.assertTrue(ctypes.windll.kernel32.SetFileAttributesW(str(file),2))
                self.assertEqual(self.run_sweep(),0)
                self.assertEqual(file.read_bytes(),content)
                file.rename(self.home/name)
        self.trash.assert_not_called()

    def test_late_configuration_protects_previously_empty_output(self):
        self.snap["prefs"]["downloads73"]["cleanupHours"]=0.25
        job,folder=self.create(age=900000)
        (folder/"test.asi").rename(self.home/"test.asi")
        added=folder/"reglages.ini"
        original=clean.mark
        def reserve(agent,jobs,stage):
            original(agent,jobs,stage)
            if stage=="pending":added.write_text("profil")
        with patch.object(clean,"mark",side_effect=reserve):
            self.assertEqual(self.run_sweep(),0)
        self.assertEqual(added.read_text(),"profil")
        self.assertFalse(job.get("recycling72"))
        self.trash.assert_not_called()

    def test_empty_output_requires_original_receipt_and_temporary_destination(self):
        self.snap["prefs"]["downloads73"]["cleanupHours"]=0.25
        job,folder=self.create(age=900000)
        (folder/"test.asi").rename(self.home/"test.asi")
        for key in ("fileHash","verified","output72","managed731"):
            with self.subTest(key=key):
                value=job.pop(key)
                self.assertEqual(self.run_sweep(),0)
                job[key]=value
        self.agent.settings["installations"]={"demo/orbite":str(self.home/"installation")}
        self.assertEqual(self.run_sweep(),0)
        self.agent.settings.pop("installations")
        self.row["downloads73"]={"cleanupHours":0}
        self.assertEqual(self.run_sweep(),0)
        self.row.pop("downloads73")
        folder.rename(self.home/"original")
        folder.mkdir()
        self.assertEqual(self.run_sweep(),0)
        self.assertTrue(folder.is_dir())
        self.trash.assert_not_called()

    def test_inherit_without_classification_but_never_for_permanent_paths(self):
        self.row["repoType"]="unknown"
        job,folder=self.create()
        for field in ("location71","pinned72"):
            job[field]=True
            self.assertFalse(self.run_sweep())
            job.pop(field)
        for field in ("downloadOnly","repoTypeConflict"):
            self.row[field]=True
            self.assertFalse(self.run_sweep())
            self.row.pop(field)
        self.assertEqual(self.s.cleanup_list(self.snap)[0]["deadline"],self.now)
        self.assertEqual(self.run_sweep(),1)
        self.assertFalse(folder.exists())

    def test_legacy_consent_never_allows_added_files_even_at_15_minutes(self):
        j,folder=self.create("exemple.zip",archive=True)
        settings=folder/"preferences.json"
        settings.write_bytes(b'{"custom":true}')
        self.agent.settings["cleanupModified15"]=True
        self.assertFalse(self.run_sweep())  # Jamais à 48 h
        self.snap["prefs"]["downloads73"]["cleanupHours"]=0.25
        self.agent.settings["cleanupModified15"]="true"
        self.assertFalse(self.run_sweep())
        self.agent.settings["cleanupModified15"]=True
        self.assertFalse(clean.movable(self.agent,folder,[j]))  # archivage inchangé
        j["pinned72"]=True
        self.assertFalse(self.run_sweep())
        j.pop("pinned72")
        self.agent.protected_paths73=[folder/"jeu"]
        self.assertFalse(self.run_sweep())
        self.agent.protected_paths73=[]
        self.assertEqual(self.run_sweep(),0)
        self.assertEqual(settings.read_bytes(),b'{"custom":true}')
        self.assertFalse(j.get("recycled"))
        self.trash.assert_not_called()

    def test_busy_folder_retried_after_close_with_fresh_protections(self):
        self.snap["prefs"]["downloads73"]["cleanupHours"]=0.25
        self.agent.settings["cleanupModified15"]=True
        j,folder=self.create(age=900001)
        other=folder/"test.asi"
        for busy in (folder,other):
            with patch.object(clean.time,"time",return_value=self.now/1000):
                with patch.object(clean,"available",side_effect=lambda p:Path(p)!=busy):
                    clean.review(self.s)
                    self.assertFalse(clean.retry_ready(self.client))
                    self.assertFalse(j.get("recycling72"))
                    self.assertEqual(self.client.cleanup_blocked[0][2],busy)
                self.assertTrue(clean.retry_ready(self.client))
                j["pinned72"]=True
                clean.review(self.s)
                self.assertFalse(clean.retry_ready(self.client))
                j.pop("pinned72")
                self.trash.assert_not_called()
        with patch.object(clean.time,"time",return_value=self.now/1000):
            clean.review(self.s)
        self.assertTrue(j["recycled"])
        self.assertEqual((self.bin/other.name).read_bytes(),b"abc")
        self.trash.assert_called_once()

    def test_modified_folder_requires_stable_inventory_and_local_consent_until_move(self):
        self.snap["prefs"]["downloads73"]["cleanupHours"]=0.25
        self.agent.settings["cleanupModified15"]=True
        j,folder=self.create(age=900001)
        personal=folder/"local.ini"
        personal.write_text("profil")
        real=clean.inventory
        def late_edit(path,**kwargs):
            if kwargs.get("check_use"):personal.write_text("enregistrement en cours")
            return real(path,**kwargs)
        with patch.object(clean,"inventory",side_effect=late_edit):
            self.assertFalse(self.run_sweep())
        def revoke(path,**kwargs):
            self.agent.settings["cleanupModified15"]=False
            return real(path,**kwargs)
        with patch.object(clean,"inventory",side_effect=revoke):
            self.assertFalse(self.run_sweep())
        self.assertFalse(j.get("recycling72"))
        self.trash.assert_not_called()

    def test_modified_option_preserves_extension_and_replaced_or_unverified_folder(self):
        self.snap["prefs"]["downloads73"]["cleanupHours"]=0.25
        self.agent.settings["cleanupModified15"]=True
        j,folder=self.create(age=900001)
        extra=folder/"addon.xpi"
        extra.write_bytes(b"test")
        self.assertFalse(self.run_sweep())
        extra.rename(folder/"profil.json")
        stamp=j.pop("fileHash")
        self.assertFalse(self.run_sweep())
        j["fileHash"]=stamp
        folder.rename(self.home/"old")
        folder.mkdir()
        (folder/"perso.txt").write_text("personnel")
        self.assertFalse(self.run_sweep())
        self.trash.assert_not_called()

    def test_initial_never_stays_protected_even_if_type_or_global_delay_changes(self):
        job,folder=self.create()
        job["command"]["downloads73"]={"cleanupHours":0}
        self.row["repoType"]="unknown"
        self.assertFalse(self.run_sweep())
        self.row["repoType"]="mod"
        self.row["downloads73"]={"cleanupHours":24}
        self.assertFalse(self.run_sweep())
        self.assertTrue(folder.is_dir())
        self.trash.assert_not_called()

    def test_existing_73_jobs_with_deadline_are_exempt_even_in_mixed_groups(self):
        old,folder=self.create()
        del old["managed731"]
        old["command"]["managed731"]=True
        self.agent.update(old,cleanupAt=self.now,state="done")
        clean.synchronize(self.s,self.snap)
        self.assertEqual(old["cleanupAt"],0)
        self.assertFalse(self.run_sweep())
        self.create("suivant.dll")
        self.assertFalse(self.run_sweep())
        self.assertTrue(folder.is_dir())
        self.trash.assert_not_called()

    def test_edited_after_hash_and_in_use_trees_wait(self):
        job,folder=self.create()
        for busy in (folder,folder/"test.asi"):
            with patch.object(clean,"available",side_effect=lambda p:Path(p)!=busy):
                self.assertFalse(self.run_sweep())
        original=clean.intact
        def late_change(*args):
            valid=original(*args)
            (folder/"personnel.txt").write_text("à garder")
            return valid
        with patch.object(clean,"intact",side_effect=late_change):
            self.assertFalse(self.run_sweep())
        self.assertFalse(job.get("recycling72"))
        self.trash.assert_not_called()

    def test_nested_browser_packages_are_not_temporary(self):
        self.row["repoType"]="unknown"
        job,folder=self.create("exemple.zip",archive=True)
        inner=folder/"bin"
        inner.mkdir()
        for suffix in (".XPI",".crx"):
            file=inner/("test"+suffix)
            file.write_bytes(b"abc")
            self.agent.update(job,proof=windows.archive.fingerprint(folder))
            self.assertFalse(self.run_sweep())
            file.rename(self.home/file.name)
        self.trash.assert_not_called()

    def test_exact_deadline_and_immutable_history(self):
        job,folder=self.create(age=clean.DELAY-1)
        clean.synchronize(self.s,self.snap)
        self.assertEqual(job["cleanupAt"],self.now+1)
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
        self.assertNotIn("cleanupAt",job)
        self.assertEqual(job,json.loads(row[0]))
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

    def test_only_new_transfers_and_explicit_opt_in(self):
        job,folder=self.create()
        self.snap["prefs"].clear()
        self.assertFalse(self.run_sweep())
        self.snap["prefs"]={"downloads73":{"cleanupHours":48}}
        job.pop("tracked73")
        self.assertFalse(self.run_sweep())
        self.assertTrue(folder.exists())
        self.trash.assert_not_called()

    def test_second_retention_request_during_hashing_protects_folder(self):
        job,folder=self.create()
        original=clean.intact
        def request(agent,base,group):
            ok=original(agent,base,group)
            agent.retention_ack={"old"}
            agent.retention_requests=[dict(id="new",target=job["id"],value="keep")]
            return ok
        with patch.object(clean,"intact",side_effect=request) as check:
            self.assertFalse(self.run_sweep())
            check.assert_called_once()
        self.assertTrue(folder.is_dir())
        self.assertFalse(job.get("recycling72"))
        self.trash.assert_not_called()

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
        self.snap["commands"]=[{"target":job["id"]}]
        self.assertFalse(self.run_sweep())
        self.snap["commands"]=[]
        self.row.update(local="v1",downloaded="v1",localOrigin="download")
        self.row["repoTypeConflict"]=True
        self.assertFalse(self.run_sweep())
        self.row.pop("repoTypeConflict")
        self.assertEqual(self.run_sweep(),1)
        self.assertEqual((self.row["local"],self.row["downloaded"]),("v1","v1"))
        self.assertTrue(job["recycled"])

    def test_no_permanent_fallback(self):
        job,folder=self.create()
        clean.synchronize(self.s,self.snap)
        self.trash.side_effect=None
        self.trash.return_value=False
        self.assertFalse(self.run_sweep())
        self.assertFalse(job.get("recycled"))
        self.assertTrue(folder.exists())
        self.assertFalse(job["recycling72"])
        self.assertEqual(job["cleanupAt"],self.now)

    def test_preserve_old_installation_and_game_paths(self):
        job,folder=self.create()
        self.agent.settings["installations"]={"demo/orbite":str(self.home/"installation")}
        self.assertFalse(self.run_sweep())
        self.agent.settings.clear()
        self.agent.protected_paths73=[str(folder/"jeu")]
        self.assertFalse(self.run_sweep())
        self.s.data.clear()
        self.agent.protected_paths73=[str(folder/"programme.exe")]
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
        self.agent.settings["references71"]={"demo/orbite":[["v1",str(folder)]]}
        (self.home/"application.txt").write_text(str(folder))
        self.assertEqual(self.run_sweep(),0)
        self.trash.assert_not_called()

    def test_global_retention_on_every_downloadable_type(self):
        self.snap["prefs"]["downloads73"]["cleanupHours"]=0.25
        j,folder=self.create(age=900000)
        for kind in ("mod","unknown","other","windows","tools"):
            self.row["repoType"]=kind
            self.assertEqual(clean.plan(self.s,folder,[j],self.snap),("scheduled",self.now))
            j["location71"]="permanent"
            self.assertEqual(clean.plan(self.s,folder,[j],self.snap)[0],"location")
            j.pop("location71")
        self.assertTrue(self.run_sweep())

    def test_permanent_and_protected_destinations(self):
        j,folder=self.create()
        for kind in ("extension","watch","invalid",None):
            self.row["repoType"]=kind
            self.assertFalse(self.run_sweep())
        self.row["repoType"]="mod"
        self.agent.protected_paths73=[str(folder)]
        self.assertFalse(self.run_sweep())
        self.trash.assert_not_called()

    def test_browser_extension_never_becomes_temporary_after_type_change(self):
        self.agent.settings["cleanupModified15"]=True
        self.snap["prefs"]["downloads73"]["cleanupHours"]=0.25
        job,folder=self.create()
        self.row["repoType"]="extension"
        self.agent.settings["cleanup48"]=False
        self.assertFalse(self.run_sweep())
        self.assertTrue(self.s.local["r"]["browserExtension72"])
        self.row["repoType"]="mod"
        self.agent.settings["cleanup48"]=True
        self.assertFalse(self.run_sweep())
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
        self.s.local["nouveau"]={}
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
        self.snap["prefs"]={"downloads73":{"cleanupHours":168}}
        self.assertFalse(self.run_sweep())
        self.row["downloads73"]={"cleanupHours":0}
        self.assertFalse(self.run_sweep())
        self.row["downloads73"]["cleanupHours"]=24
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
