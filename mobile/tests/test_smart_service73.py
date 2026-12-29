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
