import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import migration7 as m


class MigrationTests(unittest.TestCase):
    def test_exact_selection(self):
        refs = {"demo/app"+str(n):n!=15 for n in range(16)}
        origin = [{"repo":"demo/app0"}]
        with self.assertRaises(ValueError):
            m.selection(refs,origin,15,14)
        self.assertEqual(len(m.selection(refs,origin,15,14,True)),15)
        self.assertEqual(len(m.selection(refs,origin,16,15)),16)
        self.assertEqual(len(refs),16)

    def test_counters(self):
        data = dict(start=1000,end=50000,initial={"demo/app":[]})
        def entry(n,kind="🟢 Version stable",title="Test",at=2):
            return [n,at,title,kind+"\nv1\nhttps://github.com/demo/app/releases/tag/v1"]
        history = m.releases6([entry(0,at=0),entry(1),entry(1),entry(2),entry(3,title="[Simulation]"),
                               entry(4,"🟢 Version stable · Fichiers mis à jour")],data)
        self.assertEqual(len(history),2)
        known={"1":dict(repo="demo/app",tag="v1"),"2":dict(repo="demo/app",tag="v2")}
        proof={"events":[dict(**known["1"],notice="a",accepted=1,failed=0)],"overflow":False}
        counts=m.reconcile(known,history,proof)
        self.assertEqual((counts["absent6"],counts["absent7"],counts["double6"],counts["double7"]),(1,1,1,0))

    @unittest.skipUnless(sys.platform=="win32","DPAPI Windows")
    def test_protected(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(m.windows,"ROOT",Path(folder)):
            profile=dict(repo="demo/atlas")
            m.save(profile)
            self.assertNotIn(b"demo/atlas",(Path(folder)/"comparison.dpapi").read_bytes())
            self.assertEqual(m.load(),profile)
