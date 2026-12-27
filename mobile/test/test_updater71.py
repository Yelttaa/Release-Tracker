from pathlib import Path
import base64
import os
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import updater71 as u


class Update(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        if os.name!="nt":
            stub=patch.object(u.windows,"protect",side_effect=lambda x,*args:x)
            stub.start()
            self.addCleanup(stub.stop)
        self.files={p:(u.windows.HERE.parent/p).read_bytes() for p in u.FILES}
        self.files["mobile/updater71.py"]=self.files["mobile/updater71.py"].replace(b"VERSION=70100",b"VERSION=70101")
        self.info=dict(build=70101,files={k:u.digest(v) for k,v in self.files.items()})
        self.entry=dict(author=dict(login=u.rt.repo.split("/")[0]),commit=dict(verification=dict(verified=True)),sha="a"*40)
        stub=patch.object(u.runtime65,"prepare",return_value=None)
        self.prepare=stub.start()
        self.addCleanup(stub.stop)

    def fake(self,url,limit=None):
        self.assertTrue(url.startswith(u.rt.api_url+"/"))
        if "/commits?" in url:
            self.assertIn("sha=main&path="+u.MANIFEST,url)
            return [self.entry]
        name,ref=url.split("/contents/")[1].split("?ref=")
        self.assertEqual(ref,self.entry["sha"])
        data=json.dumps(self.info).encode() if name==u.MANIFEST else self.files[name]
        return dict(path=name,type="file",encoding="base64",size=len(data),content=base64.b64encode(data).decode())

    def test_higher_build_offscreen_and_rollback(self):
        self.assertIn("prête",u.prepare(self.root,self.fake))
        self.prepare.assert_called_once()
        active=u.select(self.root)
        self.assertEqual(active.name,"build-70101")
        u.healthy(self.root)
        self.assertEqual(u.select(self.root),active)
        u.restore(self.root)
        self.assertIsNone(u.select(self.root))
        self.assertIn("Aucune",u.prepare(self.root,self.fake))
        self.assertTrue(active.exists())

    def test_failed_first_launch_reverts(self):
        with patch.object(u.runtime65,"run",return_value=True):
            u.prepare(self.root,self.fake)
        self.assertTrue(u.select(self.root))
        self.assertIsNone(u.select(self.root))

    def test_tampering_rejected_before_select(self):
        with patch.object(u.runtime65,"run",return_value=True):
            u.prepare(self.root,self.fake)
        (self.root/"build-70101/mobile/windows.py").write_text("pass")
        with self.assertRaises(ValueError):u.select(self.root)

    def test_signature_owner_and_hash(self):
        self.entry["commit"]["verification"]["verified"]=False
        with self.assertRaises(ValueError):u.prepare(self.root,self.fake)
        self.entry["commit"]["verification"]["verified"]=True
        self.entry["author"]["login"]="other"
        with self.assertRaises(ValueError):u.prepare(self.root,self.fake)
        self.entry["author"]["login"]=u.rt.repo.split("/")[0]
        self.files["mobile/windows.py"]+=b"\n"
        with self.assertRaises(ValueError):u.prepare(self.root,self.fake)
        self.assertFalse(u.read_config(self.root))

    def test_incomplete_release_never_selected(self):
        with patch.object(u.runtime65,"run",return_value=False):
            with self.assertRaises(ValueError):u.prepare(self.root,self.fake)
        self.assertIsNone(u.select(self.root))
        self.info["files"]["../extra.py"]="a"*64
        with self.assertRaises(ValueError):u.prepare(self.root,self.fake)
