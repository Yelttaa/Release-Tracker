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
sys.path.insert(0,str(u.windows.HERE/"tools"))
from transition72 import stage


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
        self.candidate(u.VERSION,u.VERSION+1)
        self.entry=dict(committer=dict(login="web-flow"),author=dict(login=u.rt.repo.split("/")[0]),commit=dict(verification=dict(verified=True)),sha="a"*40)
        stub=patch.object(u.runtime65,"prepare",return_value=None)
        self.prepare=stub.start()
        self.addCleanup(stub.stop)

    def candidate(self,old,new):
        path="mobile/updater71.py"
        self.files[path]=self.files[path].replace(f"VERSION={old}".encode(),f"VERSION={new}".encode())
        self.info=dict(build=new,files={k:u.digest(v) for k,v in self.files.items()})

    def test_display_version_uses_running_build(self):
        for build,expected in [(70103,"7.1.3"),(71000,"7.10.0"),(71234,"7.12.34")]:
            with self.subTest(build=build),patch.object(u,"VERSION",build):
                self.assertEqual(u.display_version(),expected)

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
        self.assertEqual(active.name,f"build-{u.VERSION+1}")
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

    def test_process_fails_before_health_signal(self):
        import subprocess
        with patch.object(u.runtime65,"run",return_value=True):
            u.prepare(self.root,self.fake)
        def early_exit(root):
            return subprocess.Popen([sys.executable,"-I","-B","-c","raise SystemExit(7)"],
                                    creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        self.assertFalse(u.supervise(self.root,early_exit))
        self.assertEqual(u.read_config(self.root)["blocked"],u.VERSION+1)
        self.assertIsNone(u.select(self.root))

    def test_fallback_immediate_to_previous(self):
        with patch.object(u.runtime65,"run",return_value=True):
            u.prepare(self.root,self.fake)
        old=u.select(self.root)
        u.healthy(self.root)
        self.candidate(u.VERSION+1,u.VERSION+2)
        with patch.object(u.runtime65,"run",return_value=True):
            u.prepare(self.root,self.fake)
        launches=[]
        def start(path):
            launches.append(path.name)
            if path!=old:raise OSError()
        self.assertTrue(u.supervise(self.root,start))
        self.assertEqual(launches,[f"build-{u.VERSION+2}",f"build-{u.VERSION+1}"])
        self.assertEqual(u.select(self.root),old)

    def test_foreign_committer_refused(self):
        self.entry["committer"]["login"]="other"
        with self.assertRaises(ValueError):u.prepare(self.root,self.fake)

    def test_tampering_rejected_before_select(self):
        with patch.object(u.runtime65,"run",return_value=True):
            u.prepare(self.root,self.fake)
        (self.root/f"build-{u.VERSION+1}/mobile/windows.py").write_text("pass")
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

    def test_only_the_known_legacy_manifest_can_be_a_local_fallback(self):
        old=json.loads((u.windows.HERE/"release71.json").read_bytes())
        payload=json.dumps(sorted(old["files"].items()),separators=(",",":")).encode()
        self.assertEqual(u.digest(payload),u.LEGACY_715)
        with self.assertRaises(ValueError):u.validate(old)
        with self.assertRaises(ValueError):u.package(self.root,old)
        old["files"]["mobile/windows.py"]="0"*64
        with self.assertRaises(ValueError):u.package(self.root,old,fallback=True)

    def test_transition_signed_staging_failure_restores_legacy(self):
        self.transition(70105,u.LEGACY_FILES,"LEGACY_715")

    def test_transition_from_previous_stable_without_activating(self):
        self.transition(70200,u.FILES_720,"LEGACY_720")

    def transition(self,build,files,pin_name):
        previous=self.root/"old"
        previous.mkdir()
        dest=self.root/"next"
        former={"build":build,"files":{}}
        src=previous/f"build-{build}"
        for path in files:
            target=src/path
            target.parent.mkdir(parents=True,exist_ok=True)
            data=b"ancienne version de test"
            target.write_bytes(data)
            former["files"][path]=u.digest(data)
        pin=u.digest(json.dumps(sorted(former["files"].items()),separators=(",",":")).encode())
        u.save(previous,{"active":former})
        unchanged=(previous/"update.dpapi").read_bytes()
        self.candidate(u.VERSION+1,u.VERSION)
        with patch.object(u,pin_name,pin),patch.object(u.runtime65,"run",return_value=True):
            self.entry["commit"]["verification"]["verified"]=False
            with self.assertRaises(ValueError):stage(previous,dest,self.fake)
            self.assertFalse(dest.exists())
            self.entry["commit"]["verification"]["verified"]=True
            stage(previous,dest,self.fake)
            with self.assertRaises(ValueError):stage(previous,dest,self.fake)
            home=dest/"application/mobile/.local/updates71"
            self.assertFalse((home.parent/"pc").exists())
            self.assertEqual(u.read_config(home)["pending"],self.info)
            launches=[]
            def start(folder):
                launches.append(folder.name)
                if folder.name!=f"build-{build}":raise OSError()
            self.assertTrue(u.supervise(home,start))
            self.assertEqual(launches,["build-"+str(u.VERSION),f"build-{build}"])
            self.assertEqual(u.read_config(home)["blocked"],u.VERSION)
            self.assertEqual(u.select(home),home/f"build-{build}")
            self.assertEqual((previous/"update.dpapi").read_bytes(),unchanged)
            (home/f"build-{build}/mobile/windows.py").write_bytes(b"modification")
            with self.assertRaises(ValueError):u.select(home)
