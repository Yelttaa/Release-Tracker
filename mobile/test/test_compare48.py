from pathlib import Path
import sys
import unittest
import hashlib
import io
import json
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import compare48 as report
from migration7 import reconcile


class ComparisonTests(unittest.TestCase):
    def test_protected_catalogue_collected_without_write(self):
        def opened(url,timeout):
            channel=url.split("/")[3]
            tag=hashlib.sha256(b"catalogue").hexdigest()[:24]
            event=dict(event="message",topic=channel,message="list1|"+tag+"|0|1|catalogue")
            return io.BytesIO(json.dumps(event).encode())
        local=SimpleNamespace(load_profile=lambda:("fixture",False),decode_list=lambda *args:(100,[]))
        with patch.dict(sys.modules,{"Receiver":local}), patch.object(report,"build_opener",return_value=SimpleNamespace(open=opened)):
            self.assertEqual(list(report.snapshots()),[(100,[])])

    def test_exact_48h_slots_and_incomplete_catalogue(self):
        data=dict(start=report.SLOT-37000,end=97*report.SLOT-37000,initial={"demo/a":[],"demo/b":[]})
        slots=report.slots(data,data["end"]+3600000)
        self.assertEqual(len(slots),96)
        batch=[["demo/a",True,True,{"checked":1840}],["demo/b",False,True,{"checked":1840}]]
        for _ in range(2):
            report.remember6(data,1840,batch)
        batch[0][3]["checked"]=3640
        report.remember6(data,3640,batch)
        status=report.cadence(data["checks6"].values(),slots)
        self.assertEqual((status["ok"],status["failed"],status["gaps"],status["extra"]),(1,1,95,0))

    def test_latency_uses_publication_and_first_acceptance(self):
        data=dict(known={"gh-1":dict(repo="demo/a",tag="v1",at=10000)},
                  history={"a":["demo/a","v1"],"b":["demo/a","v1"]},time6={"a":13000,"b":19000})
        proof={"events":[dict(id="gh-1",seen=11000,acceptedAt=12000)]}
        self.assertEqual(report.delays(data,proof),([3],[2],[-1]))
        del proof["events"][0]["acceptedAt"]
        self.assertEqual(report.delays(data,proof),([3],[],[]))

    def test_comparison_distinguishes_clipped_and_missing_texts(self):
        body="🟢 Version stable\nv1\nPublié le 01/01\n\n⚡ Performances\n• Réduction de 10 %.\n\n📦 Téléchargement\na.zip"
        self.assertEqual(report.translation(report.text6(body),"Performances Réduction de 10 %."),"same")
        self.assertEqual(report.translation("Correction","Correction du menu",True),"prefix")
        self.assertEqual(report.translation("Amélioration 20","Amélioration 30"),"different")
        self.assertEqual(report.translation("","OK"),"absent")

    def test_history_does_not_inflate_current_counts(self):
        rows=[dict(repo="demo/atlas",summaries=[dict(tag="v1",text="Correction",ready=True)])]
        hist=[("a",1,"","État\n\nCorrection"),("b",2,"","État\n\nCorrection")]
        self.assertEqual(report.earlier_texts(rows,hist,{k:["demo/atlas","v1"] for k in "ab"}),["same"])

    def test_report_contains_no_repositories_or_raw_messages(self):
        proof=dict(events=[],checks=[],overflow=False)
        data=dict(start=0,end=48*3600000,initial={"demo/atlas":[]},history={},known={},
                  observations={"one":dict(scope=0,favorites=0,versions=0,pc=0,read_errors=0,unread=0)})
        data["audit"]=reconcile({}, {}, proof)
        output=report.report(data,proof,data["end"])
        self.assertNotIn("atlas",output)
        self.assertIn("Aucune publication nouvelle",output)
        self.assertIn("96 créneaux",output)
        self.assertIn("aucun délai mesurable",output)
