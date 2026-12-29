from pathlib import Path
import base64
import os
import json
import io
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import updater71 as u
sys.path.insert(0,str(u.windows.HERE/"tools"))
from transition72 import stage,verify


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
        for path in self.files:
            if not path.endswith(".png"):self.files[path]=self.files[path].replace(b"\r\n",b"\n")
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

    def test_transition_isolates_the_retired_channel(self):
        self.transition(70105,u.LEGACY_FILES,"LEGACY_715")

    def test_transition_from_previous_stable_without_activating(self):
        self.transition(70200,u.FILES_720,"LEGACY_720")

    def transition(self,build,files,pin_name):
        previous=self.root/"old"
        previous.mkdir()
        dest=self.root/"next"
        former={"build":build,"files":{}}
        original_name=f"build-{build}"
        src=previous/original_name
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
            self.info["files"]["mobile/windows.py"]="0"*64
            with self.assertRaises(ValueError):stage(previous,dest,self.fake)
            self.assertFalse(dest.exists())
            self.info["files"]["mobile/windows.py"]=u.digest(self.files["mobile/windows.py"])
            stage(previous,dest,self.fake)
            self.assertEqual(verify(dest),self.entry["sha"])
            with self.assertRaises(ValueError):stage(previous,dest,self.fake)
            home=dest/"application/mobile/.local/updates71"
            self.assertFalse((home.parent/"pc").exists())
            self.assertEqual(u.read_config(home)["pending"],self.info)
            launches=[]
            def start(folder):
                launches.append(folder.name)
                if folder.name!=f"build-{build}":raise OSError()
            self.assertFalse((home/original_name).exists())
            self.assertFalse(u.supervise(home,start))
            self.assertEqual(launches,["build-"+str(u.VERSION)])
            self.assertEqual(u.read_config(home)["blocked"],u.VERSION)
            self.assertIsNone(u.select(home))
            self.assertEqual(u.select(dest/"retour"),dest/"retour"/original_name)
            self.assertEqual((previous/"update.dpapi").read_bytes(),unchanged)
            (dest/"retour"/original_name/"mobile/windows.py").write_bytes(b"modification")
            with self.assertRaises(ValueError):u.select(dest/"retour")

    def test_existing_stable_launcher_does_not_run_an_unverified_copy(self):
        profile=self.root/"pc"
        profile.mkdir()
        (profile/"profile71.dpapi").write_bytes(b"profil de test")
        from unittest.mock import Mock
        instance=Mock(primary=True)
        with patch.object(u.windows,"ROOT",profile),patch.object(u,"home_dir",return_value=self.root), \
                patch.object(u.rt,"Instance",return_value=instance),patch.object(sys,"argv",["test"]), \
                patch.object(u,"supervise",return_value=False):
            with self.assertRaises(ValueError):u.launch()
            (self.root/"update.dpapi").write_bytes(b"test")
            with self.assertRaises(ValueError):u.launch()

    def test_transition_integration_real_stable_blobs(self):
        # L'historique Git est facultatif pour les tests des archives sources.
        # Le contenu de chaque fichier est de toute façon contrôlé par le pin de secours.
        git=shutil.which("git")
        if not git:self.skipTest("Git indisponible")
        stable="20c85ebb6ece95de998593eebc9c67a26b75758d"
        base=u.windows.HERE.parent
        command=[git,"-C",str(base)]
        if subprocess.run([*command,"cat-file","-e",stable+"^{commit}"],capture_output=True,timeout=10).returncode:
            self.skipTest("Historique local 7.2 indisponible")
        former=json.loads((base/"mobile/release72.json").read_bytes())
        requests="".join(stable+":"+name+"\n" for name in u.FILES_720)
        raw=subprocess.check_output([*command,"cat-file","--batch"],input=requests.encode(),timeout=30)
        previous=self.root/"old"
        old=previous/"build-70200"
        with io.BytesIO(raw) as stream:
            for name in u.FILES_720:
                _,kind,size=stream.readline().split()
                self.assertEqual(kind,b"blob")
                data=stream.read(int(size))
                self.assertEqual(stream.read(1),b"\n")
                self.assertEqual(u.digest(data),former["files"][name])
                (old/name).parent.mkdir(parents=True,exist_ok=True)
                (old/name).write_bytes(data)
        u.package(previous,former,fallback=True)
        u.save(previous,{"active":former})
        unchanged=(previous/"update.dpapi").read_bytes()
        self.candidate(u.VERSION+1,u.VERSION)
        dest=self.root/"new"
        with patch.object(u.rt,"read_url",side_effect=AssertionError("Réseau interdit")):
            stage(previous,dest,self.fake)
            self.assertEqual(verify(dest),self.entry["sha"])
            app=dest/"application"
            home=app/"mobile/.local/updates71"
            self.assertFalse(any(app.rglob("modengine72.py")))
            self.assertFalse(any(app.rglob("profile71.dpapi")))
            extra=app/"mobile/foreign.py"
            extra.write_bytes(b"pass")
            with self.assertRaises(ValueError):verify(dest)
            extra.unlink()
            candidate=u.select(home)
            self.assertEqual(candidate,home/f"build-{u.VERSION}")
            u.healthy(home)
            self.assertEqual(u.select(home),candidate)
            self.assertIn("Aucun changement",u.restore(home))
            self.assertEqual(u.select(home),candidate)
            self.candidate(u.VERSION,u.VERSION+1)
            self.assertIn("prête",u.prepare(home,self.fake))
            # Une fin prématurée du premier lancement de la corrective
            # rétablit la 7.3 validée, jamais un programme de la branche 7.2.
            self.assertEqual(u.select(home),home/f"build-{u.VERSION+1}")
            self.assertEqual(u.select(home),candidate)
            self.assertEqual((previous/"update.dpapi").read_bytes(),unchanged)
            self.assertEqual(u.package(previous,former,fallback=True),old)
            self.assertEqual(u.package(dest/"retour",former,fallback=True),dest/"retour"/old.name)
