from pathlib import Path
import tempfile
import sys
import unittest
import sqlite3

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import prepare71 as m


class OldVersions(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name)
        self.repo="demo/atlas"
        self.catalog=[dict(repo=self.repo,summaries=[dict(tag="v1.0")])]
        self.job=dict(state="done",verified=True,extracted=True,bytes=100,count=3,proof="ok",
                      command=dict(repo=self.repo,tag="v1.0",total=100))

    def test_extract_is_not_install_and_no_path_leaks(self):
        record=m.recover(self.catalog,{},[self.job])[self.repo]
        self.assertEqual(record["downloaded"],"v1.0")
        self.assertFalse(record["installed"])
        self.assertNotIn(str(self.root),str(record))
        self.job["state"]="cancelled"
        self.assertFalse(m.recover(self.catalog,{},[self.job])[self.repo]["downloaded"])

    def test_only_saved_declaration_survives_without_inspecting_the_game(self):
        profile={"preferences":{"installations":{self.repo:str(self.root)}}}
        (self.root/"version.txt").write_text("1.0")
        self.assertIsNone(m.recover(self.catalog,profile,[])[self.repo]["installed"])
        profile["preferences"]["installed"]={self.repo:[str(self.root),"v1.1"]}
        self.assertEqual(m.recover(self.catalog,profile,[])[self.repo]["installed"],"v1.1")

    def test_previous_direct_transfer_keeps_its_version_after_recycling(self):
        job=dict(self.job,fileHash="a"*64,extracted=False,recycled=True)
        record=m.recover(self.catalog,{},[job])[self.repo]
        self.assertEqual(record["downloaded"],"v1.0")
        self.assertIsNone(record["installed"])

    def test_conflicting_order_without_dates_is_not_guessed(self):
        url="https://github.com/demo/atlas/releases/download/v2.0/demo.zip"
        state={"completed":{url:[1,"Extraction terminée","","ok",20,"",20,"","known",10]}}
        self.assertTrue(m.recover(self.catalog,state,[self.job])[self.repo]["ambiguous"])
        self.job["command"]["expires"]=21602000
        found=m.recover(self.catalog,state,[self.job])[self.repo]
        self.assertEqual(found["downloaded"],"v1.0")
        self.assertFalse(found["at"])
        self.job["command"].update(requestedAt=500,expires=90*86400000)
        self.assertTrue(m.recover(self.catalog,state,[self.job])[self.repo]["ambiguous"])
        self.job["completedAt"]=2000
        self.assertEqual(m.recover(self.catalog,state,[self.job])[self.repo]["downloaded"],"v1.0")

    def test_multiple_old_releases_ordered_by_extraction_not_tag(self):
        older=dict(self.job,command=dict(self.job["command"],tag="v2.0"),extractionAt=5000)
        later=dict(self.job,extractionAt=9000)
        result=m.recover(self.catalog,{},[later,older])[self.repo]
        self.assertEqual(result["downloaded"],"v1.0")
        self.assertEqual(result["dateSource"],"extraction")
        self.assertFalse(result["installed"])

    def test_extraction_time_is_specific_to_a_repository(self):
        other=dict(self.job,command=dict(self.job["command"],repo="demo/autre"),extractionAt=5000)
        record=m.recover(self.catalog,{},[dict(self.job,completedAt=5000),other])[self.repo]
        self.assertEqual(record["dateSource"],"journal")

    def test_consistent_snapshot_and_integrity(self):
        db=sqlite3.connect(self.root/"jobs.sqlite")
        db.execute("CREATE TABLE operations(job TEXT)")
        db.close()
        jobs,raw=m.db_snapshot(self.root)
        self.assertEqual(jobs,[])
        self.assertTrue(raw.startswith(b"SQLite format"))
