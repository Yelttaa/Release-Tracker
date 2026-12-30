"""Passage du relais à SQLite avec messages fictifs et vrais transferts locaux."""
import io
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError
import uuid

from test_transfers import Transport, makezip, windows
import cleanup72


class Delivery(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.repo="demo/atlas"
        self.api=Transport(makezip())
        self.api.send=Mock()
        self.api.resolve=Mock(wraps=self.api.resolve)
        self.restart()

    def restart(self):
        if hasattr(self,"agent"):
            self.join()
            self.agent.db.close()
        self.agent=windows.Agent(self.root,self.api,[{"repo":self.repo}],settings={"parallel":1})
        self.addCleanup(self.agent.db.close)
        self.poll()
        first=self.api.send.call_args.kwargs
        self.assertTrue(first["discovery73"])
        self.assertNotIn("ack",first)
        self.assertEqual(first["reports"],[])

    def poll(self,**reply):
        self.api.send.return_value={"sources":[dict(repo=self.repo,active=True,star=True,pending=[])],**reply}
        self.agent.poll()
        return self.api.send.call_args.kwargs

    def join(self):
        for task in self.agent.workers.values():
            task.join(5)
            self.assertFalse(task.is_alive())

    def command(self,index=1,age=90*24):
        now=int(time.time()*1000)
        return dict(id=str(uuid.uuid4()),repo=self.repo,kind="download",tag=f"v{index}",
                    target=f"gh-{index}",release=f"gh-{index}",file="exemple.zip",asset=index,
                    total=len(self.api.data),requestedAt=now-age*3600000,expires=now+300000)

    def test_waiting_time_never_counts_towards_cleanup(self):
        for index,hours in enumerate((6,24,48,7*24,30*24,90*24),1):
            with self.subTest(hours=hours):
                cmd=self.command(index,hours)
                self.poll(command=cmd)
                job=self.agent.jobs[cmd["id"]]
                self.assertIsNone(cleanup72.deadline(job))
                start=int(time.time()*1000)
                self.poll(ackDownload73=cmd["id"])
                self.join()
                self.assertEqual(job["state"],"done")
                self.assertTrue(job["extracted"] and job["verified"] and job["removed"])
                self.assertGreaterEqual(job["completedAt"],start)
                self.assertEqual(cleanup72.deadline(job),job["completedAt"]+48*3600000)
                self.assertEqual(self.api.resolve.call_args.args[0]["tag"],cmd["tag"])
                self.assertEqual(self.api.requests,[0]*index)

    def test_lost_confirmation_restart_and_renewed_delivery_only_start_once(self):
        c=self.command()
        self.poll(command=c)
        self.api.send.side_effect=TimeoutError()
        with self.assertRaises(TimeoutError):self.poll()
        self.api.send.side_effect=None
        self.assertFalse(self.api.requests)
        self.restart()
        request=self.poll(ackDownload73=c["id"])
        self.assertTrue(request["accepted"])
        self.assertEqual(request["ack"],c["id"])
        self.join()
        self.restart()
        self.poll(command=dict(c,expires=c["expires"]+90000))
        self.poll()
        self.join()
        self.assertEqual(self.api.requests,[0])
        self.assertEqual(self.agent.jobs[c["id"]]["state"],"done")
        self.assertEqual(self.agent.db.execute("SELECT COUNT(*) FROM operations").fetchone()[0],1)

    def test_sleep_after_delivery_renews_envelope_without_negative_ack(self):
        c=self.command()
        self.poll(command=dict(c,expires=int(time.time()*1000)-1))
        self.assertNotIn(c["id"],self.agent.jobs)
        self.assertNotIn("ack",self.poll(command=c))
        self.assertTrue(self.poll(ackDownload73=c["id"])["accepted"])
        self.join()
        self.assertEqual(self.api.requests,[0])

    def test_wait_for_capacity_before_reauthorizing_a_second_request(self):
        a,b=self.command(),self.command(2)
        self.agent.accept(a)
        self.agent.accept(b)
        self.restart()
        with patch.object(windows.threading,"Thread") as thread:
            thread.return_value.is_alive.return_value=True
            self.poll(ackDownload73=a["id"])
            self.assertNotIn("ack",self.poll())
            thread.return_value.is_alive.return_value=False
            self.assertEqual(self.poll()["ack"],b["id"])
            self.assertEqual(self.agent.jobs[b["id"]]["state"],"cancelled")
            self.agent.workers.clear()
        self.api.resolve.assert_not_called()

    def test_unconfirmed_or_revoked_order_stays_cancelled(self):
        c=self.command()
        self.poll(command=c)
        self.restart()
        self.assertEqual(self.poll()["ack"],c["id"])
        self.assertEqual(self.agent.jobs[c["id"]]["state"],"cancelled")
        self.restart()
        self.poll(command=c)
        self.poll(ackDownload73=c["id"])
        self.join()
        self.api.resolve.assert_not_called()
        self.assertEqual(self.agent.jobs[c["id"]]["state"],"cancelled")

    def test_suspended_trust_and_fifo_on_restart(self):
        a,b=self.command(),self.command(2)
        self.agent.accept(a)
        self.agent.accept(b)
        self.restart()
        self.poll(pendingAck73=a["id"])
        self.api.resolve.assert_not_called()
        self.assertEqual(self.poll(ackDownload73=a["id"])["ack"],a["id"])
        self.join()
        self.assertEqual(self.api.requests,[0])
        self.assertEqual(self.poll(ackDownload73=b["id"])["ack"],b["id"])
        self.join()
        self.assertEqual([call.args[0]["tag"] for call in self.api.resolve.call_args_list],["v1","v2"])

    def test_capacity_keeps_waiting_orders_on_relay_without_blocking_controls(self):
        c=self.command()
        request=self.poll(command=c)
        self.assertNotIn("holdDownloads73",request)
        cancel=dict(c,id=str(uuid.uuid4()),target=c["id"],kind="cancel")
        request=self.poll(ackDownload73=c["id"],command=cancel)
        self.assertTrue(request["holdDownloads73"])
        self.assertEqual(request["ack"],c["id"])
        self.assertEqual(self.agent.jobs[c["id"]]["state"],"cancelled")
        request=self.poll()
        self.assertEqual(request["ack"],cancel["id"])
        self.assertNotIn("holdDownloads73",request)
        self.api.resolve.assert_not_called()

    def test_direct_asset_cleanup_starts_after_final_verification(self):
        c=dict(self.command(),file="exemple.asi",total=3,openFolder=False)
        self.api=Transport(b"abc")
        self.api.send=Mock()
        self.agent.api=self.api
        self.agent.can_open=True
        self.poll(command=c)
        job=self.agent.jobs[c["id"]]
        verification=[]
        valid=self.agent.valid_file
        def verify(item):
            verification.append(item.get("completedAt"))
            return valid(item)
        with patch.object(self.agent,"valid_file",side_effect=verify),patch.object(self.agent,"show_completed") as opened:
            self.poll(ackDownload73=c["id"])
            self.join()
            opened.assert_not_called()
        self.assertEqual(verification,[None])
        self.assertTrue(job["verified"])
        self.assertFalse(job["extracted"])
        self.assertEqual(cleanup72.deadline(job),job["completedAt"]+48*3600000)

    def test_replay_does_not_substitute_an_asset_or_reuse_an_old_lease(self):
        c=self.command()
        with self.assertRaises(ValueError):
            self.agent.accept(dict(c,expires=c["requestedAt"]+21600000))
        self.agent.accept(c)
        for field in (dict(asset=2),dict(file="autre.zip"),dict(tag="v2"),dict(total=7)):
            with self.assertRaises(ValueError):self.agent.accept(dict(c,**field))
        self.assertEqual(self.agent.jobs[c["id"]]["command"],c)
        self.api.resolve.assert_not_called()

    def test_github_source_removed_or_replaced(self):
        c=self.command()
        transport=windows.Transport("https://example.invalid","")
        a=dict(name=c["file"],id=c["asset"],size=c["total"],state="uploaded")
        release=dict(id=1,tag_name=c["tag"],draft=False,assets=[a])
        for change in (dict(tag_name="v2"),dict(draft=True),dict(assets=[]),
                       dict(assets=[dict(a,id=2)]),dict(assets=[dict(a,name="new.zip")]),
                       dict(assets=[dict(a,size=100000)])):
            with patch.object(windows,"build_opener") as opener:
                opener.return_value.open.return_value=io.BytesIO(json.dumps(dict(release,**change)).encode())
                with self.assertRaises(windows.Unavailable):transport.resolve(c)

    def test_unavailable_reports_distinct_from_network_or_rate_limit(self):
        def http(status):return HTTPError("https://example.invalid",status,"",{},None)
        for index,(exc,missing) in enumerate(((http(404),True),(http(410),True),(windows.Unavailable(),True),
                (http(403),False),(http(429),False),(http(503),False),(URLError("hors ligne"),False)),1):
            self.api.resolve.side_effect=exc
            c=self.command(index)
            self.poll(command=c)
            self.poll(ackDownload73=c["id"])
            self.join()
            report=next(row for row in self.poll()["reports"] if row["id"]==c["id"])
            self.assertEqual(report["state"],"error")
            self.assertEqual(report.get("issue"),"unavailable" if missing else None)
            self.assertNotIn("completedAt",report)
            self.assertNotIn("example.invalid",str(report))
        self.assertFalse(self.api.requests)
