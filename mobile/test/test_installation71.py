from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import threading
import os

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import installation71 as audit
import unified71
import stage71


class Installation(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.base=self.root/"test"
        self.base.mkdir()
        self.installed=self.root/"installation"
        self.source=self.root/"extrait"
        for path in (self.source,self.installed):
            (path/"sub").mkdir(parents=True)
            (path/"sub"/"item.dat").write_bytes(b"abc")
            (path/"config.json").write_bytes(b"{}")
        self.proof=audit.az.fingerprint(self.source)
        self.row=["v1.2.3-beta1",str(self.source),self.proof,2]
        self.file=self.installed/"sub"/"item.dat"

    def check(self,*items):
        return audit.identify(self.installed,items or [self.row])

    def test_strict_files_with_unrelated_personal_content(self):
        private=self.installed/"personnel"
        private.write_bytes(b"private")
        self.assertEqual(self.check(),(self.row[0],"identique"))
        self.assertEqual(private.read_bytes(),b"private")

    def test_changed_same_size_and_missing(self):
        self.file.write_bytes(b"adc")
        self.assertEqual(self.check(),(None,"différent"))
        self.file.unlink()
        self.assertIsNone(self.check()[0])

    def test_invalid_source_or_self_comparison(self):
        (self.source/"config.json").write_text("different")
        self.assertEqual(self.check(),(None,"indisponible"))
        row=["v3",str(self.installed),audit.az.fingerprint(self.installed),2]
        self.assertIsNone(self.check(row)[0])

    def test_tags_for_identical_files_are_ambiguous(self):
        self.assertEqual(self.check(self.row,["v2",*self.row[1:]]),(None,"ambigu"))
        self.assertEqual(self.check(self.row,self.row)[0],self.row[0])

    def test_deny_hardlinks_and_unsafe_directories(self):
        os.link(self.file,self.root/"duplicate")
        self.assertIsNone(self.check()[0])
        with self.assertRaises(ValueError):audit.directory(self.base,self.base)
        with self.assertRaises(ValueError):audit.directory(self.root,self.base)

    def test_legacy_references_have_to_be_attested_and_deduplicated(self):
        url="https://github.com/demo/atlas/releases/download/v1.2.3-beta1/sample.zip"
        row=[1,"Extraction terminée","","ok",20,"",20,str(self.source),self.proof,2]
        profile={"completed":{url:row},"preferences":{"transfers":[[url,row]]}}
        self.assertEqual(audit.legacy_sources(profile),{"demo/atlas":[self.row]})
        row[8]=""
        self.assertEqual(audit.legacy_sources(profile),{})

    def test_report_contains_only_public_version_and_concurrency_markers(self):
        sent=[]
        api=SimpleNamespace(send=lambda **body:sent.append(body))
        agent=SimpleNamespace(root=self.base,api=api,lock=threading.Lock(),jobs={})
        client=unified71.Client(agent,threading.Event())
        client.settings=dict(installations={"demo/atlas":str(self.installed)},references71={"demo/atlas":[self.row]})
        client.verify({"repo":"demo/atlas","id":"r1"})
        self.assertEqual(sent,[dict(op="desktop-files",target="r1",tag=self.row[0],before=None,previous=None)])
        self.file.unlink()
        client.verify({"repo":"demo/atlas","id":"r1","verifiedTag":self.row[0],"verifiedAt":123})
        self.assertIsNone(sent[-1]["tag"])
        self.assertNotIn(str(self.root),str(sent))

    def test_opt_in_is_private_and_per_profile(self):
        with patch.object(stage71,"read_private",return_value={"plan":"test","installAfter":True}):
            self.assertTrue(stage71.declaration("test"))
            self.assertFalse(stage71.declaration("other"))
        with patch.object(stage71,"read_private",return_value={}):
            self.assertFalse(stage71.declaration("test"))
