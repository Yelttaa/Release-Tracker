"""Reprise locale des reçus et ordonnancement avec un relais fictif."""
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import uuid

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import unified71
import windows


class Restart736(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.relay=Mock()

    def agent(self):
        agent=windows.Agent(self.root,self.relay,[{"repo":"demo/atlas"}])
        self.addCleanup(agent.db.close)
        return agent

    def interrupted(self,name="atlas.ini"):
        agent=self.agent()
        jid=str(uuid.uuid4())
        agent.accept(dict(id=jid,kind="download",repo="demo/atlas",release="gh-1",tag="v1",
                          file="atlas.zip",total=200,asset=1,expires=(time.time()+300)*1000))
        job=agent.jobs[jid]
        folder=agent.folder(job)
        (folder/"data").mkdir(parents=True)
        (folder/"data"/name).write_bytes(b"fixture")
        proof=windows.archive.fingerprint(folder)
        agent.update(job,state="extracting",proof=proof,verified=True)
        return jid,folder,proof

    def test_interrupted_extraction_recovers_inventory_only_from_original_proof(self):
        jid,folder,proof=self.interrupted()
        agent=self.agent()
        job=agent.jobs[jid]
        self.assertEqual(job["state"],"done")
        self.assertTrue(job["output72"])
        row=agent.db.execute("SELECT entries FROM contents736 WHERE id=?",(jid,)).fetchone()
        self.assertEqual(windows.archive.manifest(json.loads(row[0])),proof)
        self.assertEqual(agent.folder(job),folder)

    def test_altered_folder_never_becomes_a_new_reference(self):
        jid,folder,proof=self.interrupted()
        (folder/"data"/"atlas.ini").write_bytes(b"changed")
        agent=self.agent()
        job=agent.jobs[jid]
        self.assertEqual((job["state"],job["proof"]),("error",proof))
        self.assertNotIn("output72",job)
        self.assertIsNone(agent.db.execute("SELECT 1 FROM contents736 WHERE id=?",(jid,)).fetchone())

    def test_interrupted_extension_stays_protected(self):
        jid,_,_=self.interrupted("manifest.json")
        job=self.agent().jobs[jid]
        self.assertEqual(job["cleanupStatus"],"extension")
        self.assertNotIn("output72",job)

    def test_first_real_poll_precedes_review_and_local_action_skips_retry_delay(self):
        agent=self.agent()
        wake,stop=threading.Event(),threading.Event()
        client=unified71.Client(agent,wake)
        keep={"target":"fixture","value":"keep","id":"request"}
        self.relay.send.side_effect=[{"sources":[]},TimeoutError(),
                                     {"sources":[],"retention72":[keep]},{}]
        reviews=[]
        client.review=lambda:reviews.append((self.relay.send.call_count,agent.retention_requests))
        def step(pause):
            n=self.relay.send.call_count
            if n==3:
                client.urgent_cleanup=True
                client.recheck.set()
            if n>=4:stop.set()
        # Exécuter les revues à l'endroit exact où la boucle les lance.
        def inline(target,daemon):
            return SimpleNamespace(start=target,is_alive=lambda:False)
        with patch.object(unified71,"threading",SimpleNamespace(Thread=inline)), \
                patch.object(unified71.rt,"online",threading.Event(),create=True), \
                patch.object(wake,"wait",side_effect=step),patch.object(time,"monotonic",return_value=10):
            unified71.work(agent,stop,wake,client)
        self.assertTrue(self.relay.send.call_args_list[0].kwargs["discovery73"])
        self.assertEqual(reviews,[(3,[keep]),(4,[])])
        self.assertFalse(client.urgent_cleanup)
