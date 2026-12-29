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

    def test_missing_github_digest_and_modified_bytes(self):
        x=self.x
        self.receive(2,proof=False)
        x.service.review()
        self.assertFalse(x.file.exists())
        self.receive(3)["githubSha256"]="0"*64
        x.service.review()
        self.assertFalse(x.file.exists())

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
