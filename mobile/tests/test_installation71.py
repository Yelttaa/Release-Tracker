from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import profile71 as audit


class LegacyReferences(unittest.TestCase):
    def setUp(self):
        self.source=Path("ancien-dossier")
        self.proof="a"*64
        self.row=["v1.2.3-beta1",str(self.source),self.proof,2]

    def test_legacy_references_have_to_be_attested_and_deduplicated(self):
        url="https://github.com/demo/atlas/releases/download/v1.2.3-beta1/sample.zip"
        row=[1,"Extraction terminée","","ok",20,"",20,str(self.source),self.proof,2]
        profile={"completed":{url:row},"preferences":{"transfers":[[url,row]]}}
        self.assertEqual(audit.legacy_sources(profile),{"demo/atlas":[self.row]})
        row[8]=""
        self.assertEqual(audit.legacy_sources(profile),{})
