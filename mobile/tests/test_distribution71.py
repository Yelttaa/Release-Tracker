import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import updater71 as u


class Distribution(unittest.TestCase):
    def test_existing_windows_launchers_accept_exactly_these_paths(self):
        # Contrat des lanceurs déjà installés, indépendant de la liste du candidat.
        self.assertEqual(u.MANIFEST,"mobile/release73.json")
        previous=json.loads((u.windows.HERE/"release71.json").read_text(encoding="utf-8"))
        self.assertEqual(previous["build"],70105)
        self.assertCountEqual(previous["files"],u.LEGACY_FILES)
        former=json.loads((u.windows.HERE/"release72.json").read_text(encoding="utf-8"))
        self.assertEqual(former["build"],70200)
        self.assertCountEqual(former["files"],u.FILES_720)
        self.assertEqual(u.digest(json.dumps(sorted(former["files"].items()),separators=(",",":")).encode()),u.LEGACY_720)
        self.assertCountEqual(u.FILES,[*(f for f in u.LEGACY_FILES if f!="mobile/installation71.py"),
                                       "mobile/cleanup72.py","mobile/suivi73.py","mobile/translation72.py"])
        self.assertCountEqual(u.LEGACY_FILES,[
            "Receiver.py","archives65.py","art65.py","desktop65.py","migration65.py",
            "model65.py","notes65.py","runtime65.py","transfers65.py","requirements-windows.txt",
            "mobile/controls71.py","mobile/dashboard71.py","mobile/desk71.py",
            "mobile/inspect_ui71.py","mobile/installation71.py","mobile/public/192.png",
            "mobile/summary7.py","mobile/transfer7.py","mobile/unified71.py",
            "mobile/updater71.py","mobile/windows.py",
        ])

    def test_release_package_matches_manifest(self):
        base=u.windows.HERE.parent
        obj=json.loads((base/u.MANIFEST).read_text(encoding="utf-8"))
        self.assertEqual(obj,u.manifest(base))
        u.validate(obj)
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)/("build-"+str(obj["build"]))
            for file in u.FILES:
                raw=(base/file).read_bytes()
                if not file.endswith(".png"):raw=raw.replace(b"\r\n",b"\n")
                target=folder/file
                target.parent.mkdir(exist_ok=True,parents=True)
                target.write_bytes(raw)
            self.assertEqual(u.package(Path(work),obj),folder)
            self.assertEqual(u.runtime65.lock((folder/u.rt.QT_LOCK).read_bytes())[0].count("."),2)
            result=subprocess.run([sys.executable,"-I","-B","-c",
              "import sys;sys.path[:0]=sys.argv[1:];import unified71,updater71,controls71,summary7,transfer7,suivi73,cleanup72",
              str(folder/"mobile"),str(folder)],capture_output=True,timeout=25)
            self.assertEqual(result.returncode,0)
