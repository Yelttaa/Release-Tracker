"""Passage commande, vérification, exécution locale et compte rendu sans réseau."""
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import Mock, patch
import test_modservice72 as fixture
import local72
import modservice72 as mod


class Smart(unittest.TestCase):
    def setUp(self):
        x=self.x=fixture.Service()
        self.addCleanup(x.doCleanups)
        x.setUp()
        x.api.snapshot["prefs"]["install72"]={"smartInstall":True}
        x.service.next_discovery=float("inf")
        x.mock(mod.guide,"build_opener",side_effect=AssertionError("Accès réseau inattendu"))

    def receive(self,n,*,proof=True):
        self.x.version(n,auto=True)
        job=list(self.x.agent.jobs.values())[-1]
        job["command"]["install72"]["smartInstall"]=True
        if proof:job["githubSha256"]=job["fileHash"]
        return job

    def test_diagnosis_is_not_authority_and_only_closed_codes_leave_pc(self):
        x=self.x
        self.receive(2)
        view=x.action("analyze","demo")
        self.assertEqual([view[k] for k in ("mode73","asset73","destination73","replacement73","play73")],
                         ["auto","verified","verified","none","unknown"])
        self.assertEqual(view["compat73"],"unknown")
        self.assertFalse(x.file.exists())
        for key in mod.REPORT73:
            self.assertNotIn(key,mod.public({key:"local/private"}))
        for key in ("compat73","deps73","play73"):
            result={**view,"smartEligible":True,key:"conflict"}
            mod.assess73(result,selected=True,unique=True,verified=True,play=result["play73"],limit="auto")
            self.assertEqual(result["mode73"],"manual")
            self.assertFalse(result["smartEligible"])

    def test_assisted_never_copies_and_recovery_occurs_outside_root(self):
        x=self.x
        self.receive(2)
        x.service.review()
        self.assertEqual(x.file.read_text(),"v2")
        x.api.snapshot["prefs"]["install72"]["modeLimit73"]="assisted"
        self.receive(3)
        x.service.review()
        record=x.service.summary(x.row)
        self.assertEqual(record.get("mode73"),"assisted",x.api.sent)
        self.assertEqual(record["preparation73"],"saved")
        saved=record["assistance"]["receipt"]
        self.assertEqual(saved["backedUp"],1)
        self.assertEqual(x.file.read_text(),"v2")
        self.assertNotIn("module.asi",json.dumps(x.api.sent))
        again=x.action("prepare73","demo",binding=record["binding73"])
        self.assertEqual(saved,again["assistance"]["receipt"])
        verify=lambda:x.action("check73","demo",receipt=saved["id"])
        self.assertEqual(verify()["preparation73"],"partial")
        x.file.write_text("v3")
        checked=verify()
        self.assertEqual(checked["preparation73"],"checked")
        self.assertNotEqual(checked["state"],"verified")
        consent=checked["assistance"]["check"]["consent"]
        backup=x.action("recover73","demo",receipt=saved["id"],consent=consent)
        self.assertFalse(Path(backup["folder"]).is_relative_to(x.root))
        self.assertEqual((Path(backup["folder"])/"bin/plugins/module.asi").read_text(),"v2")
        self.assertEqual(x.file.read_text(),"v3")
        x.file.write_text("autre")
        with self.assertRaises(ValueError):x.action("recover73","demo",receipt=saved["id"],consent=consent)

    def test_assisted_background_recheck_and_authorization_remain_separate(self):
        x=self.x
        x.api.snapshot["prefs"]["install72"]["modeLimit73"]="assisted"
        self.receive(2)
        x.service.review()
        self.assertFalse(x.file.exists())
        self.assertEqual(x.api.sent[-1]["value"]["preparation73"],"saved")
        x.file.parent.mkdir(parents=True,exist_ok=True)
        x.file.write_text("v2")
        with patch.object(x.service,"runtime",return_value={"_session73":"session","hostClosed":True}), \
                patch.object(local72,"observation73",return_value="loaded"):
            x.service.refresh_observations73(x.api.snapshot)
            result=x.api.sent[-1]["value"]
            self.assertEqual((result["preparation73"],result["play73"]),("checked","loaded"))
            self.assertEqual(result["mode73"],"assisted")
            self.assertFalse(result["smartEligible"])
            count=len(x.api.sent)
            with patch.object(mod.engine.Manager,"check_assisted",side_effect=AssertionError("Inutile")):
                x.service.refresh_observations73(x.api.snapshot)
            self.assertEqual(len(x.api.sent),count)
            self.assertFalse(x.service.manager({}).verify(x.row["repo"])["verified"])
            x.file.write_text("données modifiées")
            x.service.refresh_observations73(x.api.snapshot)
            self.assertEqual(x.api.sent[-1]["value"]["play73"],"unknown")
            self.assertEqual(x.api.sent[-1]["value"]["preparation73"],"partial")

    def test_manual_keeps_archive_and_cannot_elevate_a_previous_transfer(self):
        x=self.x
        job=self.receive(2)
        cmd=job["command"]
        cmd.update(id=job["id"])
        archive={**cmd,"file":"sample.7z","install72":dict(cmd["install72"])}
        limits={"restrictions73":{job["id"]:"manual"}}
        self.assertTrue(mod.windows.restrict73(archive,limits))
        self.assertTrue(archive["zipOnly"] and archive["keepZip"])
        self.assertFalse(archive["install72"]["autoInstall"])
        self.assertFalse(mod.windows.restrict73(archive,{"modeLimit73":"auto"}))
        self.assertEqual(archive["install72"]["modeLimit73"],"manual")
        x.api.snapshot.update(limits)
        with patch.object(x.service,"describe",side_effect=AssertionError("Préparation interdite")):
            x.service.review()
        self.assertEqual(x.api.sent[-1]["value"]["mode73"],"manual")
        self.assertFalse(x.file.exists())
        self.assertNotIn("assisted73",x.service.local["demo"])

    def test_assisted_ceiling_persists_despite_reactivation(self):
        x=self.x
        job=self.receive(2)
        job["command"]["install72"].update(modeLimit73="assisted",autoInstall=False)
        x.service.review()
        self.assertFalse(x.file.exists())
        self.assertEqual(x.api.sent[-1]["value"]["preparation73"],"saved")
        snap=x.api.snapshot
        with self.assertRaises(ValueError):x.service.process(snap,x.row,"install",request="remote")
        self.assertFalse(x.file.exists())

    def test_restriction_during_rehearsal_cancels_the_copy(self):
        x=self.x
        job=self.receive(2)
        original=mod.engine.Manager.rehearse
        def intervene(manager,plan):
            proof=original(manager,plan)
            x.api.snapshot["restrictions73"]={job["id"]:"assisted"}
            return proof
        with patch.object(mod.engine.Manager,"rehearse",intervene):
            x.service.review()
        self.assertFalse(x.file.exists())
        self.assertEqual(x.api.sent[-1]["value"].get("reason"),"changed")

    def test_positive_play_needs_explicit_local_confirmation_for_same_session(self):
        x=self.x
        self.receive(2)
        x.service.review()
        with patch.object(x.service,"runtime",return_value={"_session73":"session"}), \
                patch.object(local72,"observation73",return_value="loaded") as seen, \
                patch.object(local72,"confirm_test73",return_value="tested") as confirm:
            view=x.action("verify","demo")
            self.assertEqual(view["play73"],"loaded")
            params=dict(tag=view["tag"],session=view["session73"],proof=view["owned73"])
            with self.assertRaises(ValueError):x.service.process(x.api.snapshot,x.row,"confirm-test73",request="abc",**params)
            with self.assertRaises(ValueError):x.action("confirm-test73","demo",**dict(params,session="ancienne"))
            confirm.assert_not_called()
            seen.return_value="tested"
            self.assertEqual(x.action("confirm-test73","demo",**params)["play73"],"tested")
            confirm.assert_called_once()
            self.assertNotIn("session",json.dumps(x.api.sent))
            x.file.write_text("modifié")
            with self.assertRaises(ValueError):x.action("confirm-test73","demo",**params)

    def test_future_layout_and_added_dependency_do_not_copy(self):
        x=self.x
        self.receive(2)
        x.service.review()
        x.doc.return_value={"docs":{"README.md":"Copy the file into bin/plugins.\nRequires Engine 99.0 or later."},"complete":True}
        self.receive(3)
        x.service.review()
        self.assertEqual(x.file.read_text(),"v2")
        self.assertFalse(x.api.sent[-1]["value"].get("smartEligible"))
        x.doc.return_value={"docs":{"README.md":"Copy the file into bin/plugins."},"complete":True}
        x.version(4,auto=True,tree={"bin/plugins/moved/module.asi":"v4","custom/user.ini":"data"})
        job=list(x.agent.jobs.values())[-1]
        job.update(githubSha256="a"*64,archiveHash="a"*64)
        job["command"]["install72"]["smartInstall"]=True
        x.service.review()
        self.assertEqual(x.file.read_text(),"v2")
        self.assertFalse((x.file.parent/"moved").exists())
        self.assertFalse(x.api.sent[-1]["value"].get("smartEligible"))

    def test_from_empty_to_verified_and_repeat(self):
        x=self.x
        self.receive(2)
        with patch.object(x.service,"failure",side_effect=lambda row,exc,*a:(_ for _ in ()).throw(exc)):
            x.service.review()
        self.assertTrue(x.file.exists(),x.api.sent)
        self.assertEqual(x.file.read_text(),"v2")
        self.assertNotIn("approval",x.service.local["demo"])
        self.assertEqual(x.service.summary(x.row)["lastInstall73"]["tag"],"v2")
        self.assertEqual(x.api.sent[-1]["value"]["state"],"verified")
        self.assertNotIn("module.asi",json.dumps(x.api.sent))
        total=len(x.api.sent)
        x.service.review()
        self.assertEqual(len(x.api.sent),total)
        self.receive(3)
        x.service.review()
        self.assertEqual(x.file.read_text(),"v3",x.api.sent)
        self.assertEqual(x.action("restore","demo")["version"],"v2")
        self.assertEqual(x.file.read_text(),"v2")

    def test_game_then_resume(self):
        x=self.x
        x.game.return_value=True
        self.receive(2)
        x.service.review()
        self.assertFalse(x.file.exists())
        self.assertIn("deferred",x.service.local["demo"])
        x.game.return_value=False
        x.service.review()
        self.assertEqual(x.file.read_text(),"v2")

    def test_revocation_while_game_open(self):
        x=self.x
        self.receive(2)
        x.game.return_value=True
        x.service.review()
        x.api.snapshot["prefs"]["install72"]["smartInstall"]=False
        x.game.return_value=False
        x.service.review()
        self.assertFalse(x.file.exists())

    def test_smart_defer_has_no_profile_read_and_rejects_replaced_transfer(self):
        x=self.x
        job=self.receive(2)
        x.game.return_value=True
        with patch.object(x.service,"describe",side_effect=AssertionError("Lecture prématurée")):
            x.service.review()
            x.service.review()
        self.assertIn("study73",x.service.local["demo"]["deferred"])
        job["githubSha256"]="0"*64
        x.game.return_value=False
        x.service.review()
        self.assertFalse(x.file.exists())
        self.assertNotIn("deferred",x.service.local["demo"])

    def guarded_archive(self):
        from test_requirements73 import example,environment
        record,names=example("plugins/demo.asi")
        record["release"]+="\nBack up your game saves first."
        x=self.x
        x.version(2,tree={n:"fixture" for n in names},auto=True)
        j=list(x.agent.jobs.values())[-1]
        j["command"]["install72"]["smartInstall"]=True
        j.update(archiveHash="a"*64,githubSha256="a"*64)
        x.row["releases"][0]["tag"]=record["tag"]
        x.row["tag"]=x.row["downloaded"]=j["command"]["tag"]=record["tag"]
        x.doc.return_value=record
        x.mock(x.service,"runtime",return_value=environment(hostClosed=True))

    def test_profile_verified_twice_and_before_commit(self):
        self.guarded_archive()
        x=self.x
        with patch.object(local72,"backup_profiles",return_value="b"*64) as protect:
            x.service.review()
        self.assertEqual(protect.call_count,2,x.api.sent)
        self.assertEqual(protect.call_args.kwargs["expected"],"b"*64)
        self.assertEqual((x.file.parent/"demo.asi").read_bytes(),b"fixture")
        self.assertNotIn("b"*64,json.dumps(x.api.sent))

    def test_backup_changed_while_rehearsing(self):
        self.guarded_archive()
        x=self.x
        with patch.object(local72,"backup_profiles",side_effect=["b"*64,OSError()]) as protect:
            x.service.review()
        self.assertEqual(protect.call_count,2,x.api.sent)
        self.assertFalse((x.file.parent/"demo.asi").exists())
        self.assertEqual(x.api.sent[-1]["value"]["reason"],"backup")

    def test_missing_github_digest_and_modified_bytes(self):
        x=self.x
        self.receive(2,proof=False)
        x.service.review()
        self.assertFalse(x.file.exists())
        self.receive(3)["githubSha256"]="0"*64
        x.service.review()
        self.assertFalse(x.file.exists())

    def test_existing_back_catalogue_is_analysed_without_installing(self):
        x=self.x
        x.row["releases"][0].update(id="gh-1",file="module.asi",size=2/1048576)
        x.doc.return_value.update(releaseId=1,files=["module.asi"],published={"module.asi":[1,2]},
                                  wikiComplete=True)
        sample=dict(tag="v1",file="module.asi",kind="mod",suggestedExternal=None,
                    files={"module.asi":next(iter(x.agent.jobs.values()))["fileHash"]})
        with patch.object(local72,"study_release",return_value=sample) as download, \
                patch.object(local72,"detect_roots",return_value=[]), patch.object(x.api,"send"):
            x.service.discover(x.api.snapshot)
            self.assertFalse(x.file.exists())
            self.assertFalse(x.service.local["demo"].get("approval"))
            self.assertEqual(download.call_count,1)
            x.service.local["demo"].pop("catalogue73")
            x.service.discover(x.api.snapshot)
            self.assertEqual(download.call_count,1)
        rows={"demo":x.row}
        report=x.service.scan_mods(rows,True,quiet=True)
        self.assertNotIn(x.row["repo"],local72.inventory72.certain(report))
        x.file.parent.mkdir(parents=True)
        x.file.write_bytes(b"v1")
        report=x.service.scan_mods(rows,True,quiet=True)
        self.assertIn(x.row["repo"],local72.inventory72.certain(report))
        self.receive(2)
        x.doc.return_value=dict(complete=True,docs={"README.md":"Copy module into bin/plugins."})
        x.service.review()
        self.assertEqual(x.file.read_text(),"v2",x.api.sent)
        self.assertEqual(x.action("restore","demo")["version"],"v1")

    def test_duplicate_tag_and_downgrade(self):
        self.assertTrue(mod.forward_version("v1.9","v1.10"))
        self.assertFalse(mod.forward_version("v1.10","v1.9"))
        self.assertFalse(mod.forward_version("v2.0","v2.0-beta1"))
        self.assertFalse(mod.forward_version("legacy","v2"))
        x=self.x
        self.receive(2)
        x.row["releases"].append(dict(id="other",tag="v2",at=0))
        x.service.review()
        self.assertFalse(x.file.exists())

    def test_batch_registration_silent_and_bound_to_local_hashes(self):
        x=self.x
        x.row["releases"][0].update(id="gh-1",file="module.asi",size=2/1048576)
        x.doc.return_value.update(releaseId=1,files=["module.asi"],published={"module.asi":[1,2]},
                                  wikiComplete=True)
        tag="v1"
        x.file.parent.mkdir(parents=True)
        x.file.write_bytes(tag.encode())
        sample=dict(tag=tag,file="module.asi",kind="mod",suggestedExternal=None,
                    files={"module.asi":next(iter(x.agent.jobs.values()))["fileHash"]})
        real=x.api.send
        def fake(op,**kw):
            if op in ("classify73","desktop-files"):return dict(ok=True)
            return real(op,**kw)
        with patch.object(local72,"study_release",return_value=sample), \
                patch.object(local72,"detect_roots",return_value=[]), patch.object(x.api,"send",side_effect=fake) as send:
            x.service.next_discovery=0
            x.service.review()
            send.assert_any_call(op="desktop-files",target="demo",before=None,previous=None,tag=tag)
            self.assertFalse(x.api.sent)
            self.assertEqual(x.file.read_bytes(),tag.encode())
            self.assertTrue(x.service.summary(x.row)["verified"])
            self.assertNotIn("lastInstall73",x.service.summary(x.row))

    def test_retained_structure_and_manifest_do_not_grant_copy(self):
        x=self.x
        x.version(2,tree={"plugins/module.asi":"v2","manifest.json":"{}"},auto=True)
        j=list(x.agent.jobs.values())[-1]
        j["command"]["install72"]["smartInstall"]=True
        j.update(archiveHash="a"*64,githubSha256="a"*64)
        x.service.review()
        self.assertFalse(x.file.exists())
        self.assertEqual(x.api.sent[-1]["value"]["reason"],"manual")

    def test_discovery_limited_and_cached(self):
        x=self.x
        x.row["releases"][0]["id"]="gh-1"
        x.row["repoType"]="unknown"
        x.doc.return_value.update(releaseId=1,files=["example.asi"])
        with patch.object(mod.guide,"supplement",side_effect=lambda doc,n:dict(doc,wikiComplete=True)), \
                patch.object(local72,"detect_roots",return_value=[]), patch.object(x.api,"send") as send:
            x.service.discover(x.api.snapshot)
            send.assert_called_once_with(op="classify73",target="demo",repoType="mod",tag="v1")
            x.service.discover(x.api.snapshot)
            self.assertEqual(send.call_count,1)
            self.assertFalse(x.file.exists())

    def test_extension_and_no_reclassification_of_manual_choice(self):
        x=self.x
        x.row["repoTypeManual"]=True
        x.row["releases"][0]["id"]="gh-1"
        x.doc.return_value.update(releaseId=1,files=["extension.zip"],docs={"README.md":"Browser extension"})
        with patch.object(mod.guide,"supplement",side_effect=lambda doc,n:dict(doc,wikiComplete=True)), \
                patch.object(local72,"detect_roots",return_value=[]), patch.object(x.api,"send") as send:
            x.service.discover(x.api.snapshot)
            send.assert_called_once_with(op="classify73",target="demo",repoType="extension",tag="v1")
            self.assertTrue(mod.cleanup72.excluded(x.service,x.row))
            self.assertFalse(x.file.exists())


class PublicOnly(unittest.TestCase):
    def test_abstract_only_and_rejects_paths_in_response(self):
        api=Mock()
        info=dict(files=["sensitive/plugins/hidden.asi"],guide="private",method="plugins",update={"codes":["merge","private"]})
        plan=[dict(id=0,target="plugins",reason="structure")]
        api.send.return_value=dict(available=True,advisoryOnly=True,plan=plan)
        self.assertEqual(local72.advisory(api,info),plan)
        api.send.assert_called_once_with(op="advice73",value=dict(groups=[dict(id=0,structure="plugins",kind="asi")],
                                                                  signals=["merge","plugins"]))
        plan[0]["target"]="../../escape"
        self.assertFalse(local72.advisory(api,info))
        api.send.side_effect=OSError("hors ligne")
        self.assertFalse(local72.advisory(api,info))

    def test_single_root_detection_and_manifest_priority(self):
        with tempfile.TemporaryDirectory() as work:
            base=Path(work)
            root=base/"LMB-1.0"
            (root/"bin").mkdir(parents=True)
            self.assertEqual(local72.detect_roots([base]),[])
            (root/"lmb.toml").write_text("")
            (root/"larp-launcher.exe").write_bytes(b"fixture")
            self.assertEqual(local72.detect_roots([base]),[dict(path=str(root),version="1.0")])
            (root/"manifest.json").write_text('{"manifest_version":3}')
            self.assertEqual(local72.classify({},["a.asi","manifest.json"],root),"extension")
            self.assertEqual(local72.classify({},["a.asi","manifest.json"]),"unknown")
            self.assertEqual(local72.classify({},["package.exe"]),"windows")
            self.assertEqual(local72.classify({},["run.cmd"]),"tools")
