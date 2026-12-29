from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import Mock,patch
import json
import io
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import windows

class Trust(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.api=Mock()
        self.api.public_id.return_value=5
        self.agent=windows.Agent(Path(tmp.name),self.api,[dict(repo="demo/atlas")])
        self.addCleanup(self.agent.db.close)
        self.mark="5"*64
        self.row=dict(repo="demo/azur",star=False,active=True,addedBy=self.mark,pending=[])
        self.data=dict(paired=[self.mark],sources=[self.row])

    def test_explicit_setting_revoked_or_suspended(self):
        agent=self.agent
        self.assertFalse(agent.reconcile_sources(self.data))
        self.api.public_id.assert_not_called()
        agent.settings["trusted71"]=self.mark
        self.assertTrue(agent.reconcile_sources(self.data))
        self.assertIn("demo/azur",agent.automatic)
        self.assertNotIn("demo/azur",agent.approved)
        self.assertFalse(agent.reconcile_sources(self.data))
        self.api.public_id.assert_called_once_with("demo/azur")
        self.assertTrue(agent.reconcile_sources(dict(self.data,paired=[])))
        self.assertFalse(agent.automatic)
        self.row["active"]=False
        self.assertFalse(agent.reconcile_sources(self.data))
        self.row["active"]=True
        self.row["addedBy"]="6"*64
        self.assertFalse(agent.reconcile_sources(self.data))

    def test_automatic_access_never_opens_remote_url(self):
        agent=self.agent
        agent.settings["trusted71"]=self.mark
        agent.reconcile_sources(self.data)
        with self.assertRaises(ValueError):
            agent.accept(dict(id=str(windows.uuid.uuid4()),repo=self.row["repo"],kind="open",expires=10**14))
        self.api.resolve.assert_not_called()

    def test_idle_sync_does_not_rewrite_the_catalogue(self):
        rows=[dict(self.row,repo=f"demo/p{i}") for i in range(18)]
        db=self.agent.db
        self.agent.refresh_profile(rows)
        writes=db.total_changes
        self.agent.refresh_profile(rows)
        self.assertEqual(db.total_changes,writes)
        rows[1]["star"]=True
        self.agent.refresh_profile(rows)
        self.assertEqual(db.total_changes,writes+1)
        self.assertEqual(db.execute("SELECT star FROM sources WHERE name='demo/p1'").fetchone(),(1,))

    def test_public_id_rejects_mismatch_and_disabled(self):
        api=windows.Transport("https://example.invalid","")
        row=dict(id=42,full_name="Demo/Azur",html_url="https://github.com/Demo/Azur",private=False,
                 disabled=False,visibility="public")
        def check(**params):
            data=io.BytesIO(json.dumps(dict(row,**params)).encode())
            data.status=200
            data.geturl=lambda:"https://api.github.com/repos/demo/azur"
            with patch.object(windows,"build_opener") as opener:
                opener.return_value.open.return_value=data
                return api.public_id("demo/azur")
        self.assertEqual(check(),42)
        for override in [dict(private=True),dict(visibility="internal"),dict(disabled=True),
                         dict(full_name="Demo/Other"),dict(html_url="https://example.invalid/Demo/Azur"),dict(id=True)]:
            with self.assertRaises(ValueError):check(**override)

    def test_invalid_source_never_granted(self):
        self.agent.settings["trusted71"]=self.mark
        self.api.public_id.side_effect=ValueError
        self.assertFalse(self.agent.reconcile_sources(self.data))
        self.assertFalse(self.agent.automatic)
        self.row["repo"]="https://example.invalid/"
        with self.assertRaises(ValueError):self.agent.reconcile_sources(self.data)

    def test_startup_reconstructs_trust_before_serving_offline_requests(self):
        agent=self.agent
        agent.settings["trusted71"]=self.mark
        self.api.send.return_value=self.data
        self.api.public_id.side_effect=[OSError("indisponible"),5]
        self.assertEqual(agent.poll(),.25)
        first=self.api.send.call_args.kwargs
        self.assertTrue(first["discovery73"])
        self.assertEqual(first["reports"],[])
        self.assertFalse(agent.automatic)
        self.assertEqual(agent.poll(),.25)
        self.assertEqual(self.api.send.call_args.kwargs["pendingTrust73"],["demo/azur"])
        agent.poll()
        last=self.api.send.call_args.kwargs
        self.assertNotIn("discovery73",last)
        self.assertNotIn("pendingTrust73",last)
        self.assertTrue(any(r.get("downloadOnly") and r["repo"]=="demo/azur" for r in last["sources"]))

    def test_command_must_still_be_valid_when_acknowledged(self):
        ident=str(windows.uuid.uuid4())
        cmd=dict(kind="download",id=ident,asset=1,repo="demo/atlas",release="gh-1",
                 file="module.asi",total=3,tag="v1",expires=10**14)
        self.api.send.side_effect=[self.data,dict(self.data,command=cmd),{}]
        self.agent.poll()
        self.agent.poll()
        self.assertFalse(self.agent.workers)
        self.assertEqual(self.agent.jobs[ident]["state"],"queued")
        self.agent.poll()
        self.assertEqual(self.agent.jobs[ident]["state"],"cancelled")
        self.api.resolve.assert_not_called()
