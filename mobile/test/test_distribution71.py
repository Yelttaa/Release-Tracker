import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import updater71 as u


class Distribution(unittest.TestCase):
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
              "import sys;sys.path[:0]=sys.argv[1:];import unified71,updater71,controls71,summary7,transfer7,installation71",
              str(folder/"mobile"),str(folder)],capture_output=True,timeout=25)
            self.assertEqual(result.returncode,0)
