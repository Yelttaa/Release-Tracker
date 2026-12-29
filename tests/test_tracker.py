"""Offline regression tests. No network calls, real repositories or secrets."""
import contextlib
import hashlib
import hmac
import io
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet
from tools import tracker as t


def release(n, beta=False, asset=1):
    return {"id": n, "tag_name": f"v{n}", "published_at": f"2026-01-0{n}T00:00:00Z",
            "draft": False, "prerelease": beta, "html_url": f"https://github.com/x/a/releases/tag/v{n}",
            "name": "Fix crash on launch", "body": "Improved performance",
            "assets": [{"id": asset, "size": 42, "name": "example.zip", "state": "uploaded",
                        "browser_download_url": "https://github.com/x/a/releases/download/v1/example.zip"}]}


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.state, self.sent = {}, []

    def send(self, *args):
        self.sent.append(args)

    def scan(self, *rows, source="x/a", send=None, legacy=None):
        t.scan(self.state, source, "Example", rows, 1767312000, send or self.send, legacy)

    def test_seed_and_new_sources(self):
        self.scan(release(1))
        self.scan(release(1), source="y/b")
        self.scan(release(1))
        self.assertFalse(self.sent)
        self.scan(release(3), release(2), release(1))
        self.scan(release(3), release(2), release(1))
        self.assertEqual(len(self.sent), 2)
        self.assertIn("v1 → v2", self.sent[0][1])
        self.assertIn("v2 → v3", self.sent[1][1])
        self.assertEqual(self.sent[1][-1], 4)
        self.assertEqual(len(self.state["history"]), 2)

    def test_first_publication_and_drafts(self):
        self.scan()
        self.scan(dict(release(3), draft=True))
        self.assertFalse(self.sent)
        self.scan(release(3))
        self.assertEqual(len(self.sent), 1)

    def test_promotion_and_replaced_archive(self):
        self.scan(release(1))
        self.scan(release(1), release(2, True))
        self.scan(release(1), release(2))
        self.scan(release(1), release(2, asset=2))
        self.scan(release(1), dict(release(2, asset=2), body="Text edited"))
        self.assertEqual(len(self.sent), 3)
        for out, event in zip(self.sent, ["Préversion", "Passage en stable", "Fichiers mis à jour"]):
            self.assertIn(event, out[1])

    def test_archive_ambiguity_and_host(self):
        row = release(1)
        self.assertTrue(t.archive_url(row).endswith(".zip"))
        row["assets"] *= 2
        self.assertIsNone(t.archive_url(row))
        row["assets"].pop()
        row["assets"][0]["browser_download_url"] = "https://example.org/a.zip"
        self.assertIsNone(t.archive_url(row))

    def test_retry_after_delivery_failure(self):
        self.scan(release(1))
        def flaky(*args):
            if self.sent:
                raise TimeoutError()
            self.send(*args)
        with self.assertRaises(TimeoutError):
            self.scan(release(2), release(3), send=flaky)
        self.scan(release(2), release(3))
        self.assertEqual(len(self.sent), 2)
        self.assertIn("v2 → v3", self.sent[1][1])

    def test_one_outage_notice_and_recovery(self):
        self.scan(release(1))
        for _ in range(5):
            t.unavailable(self.state, "x/a", "Example", self.send)
        self.assertEqual(len(self.sent), 1)
        self.scan(release(1))
        self.scan(release(1))
        self.assertEqual(len(self.sent), 2)
        self.assertIn("rétabli", self.sent[1][0])

    def test_migration_and_late_release(self):
        key = hmac.digest(b"example", b"x/a", "sha256")
        def mark(x):
            return hmac.new(key, x.encode(), hashlib.sha256).hexdigest()
        data = {mark("source/x/a"): {"start": "2026-01-02T00:00:00Z", "seen": [mark("x/a/2")]}}
        rows = [release(1), release(2), release(3)]
        legacy = t.legacy_entry(data, ["x/a"], "example", "x/a", rows)
        self.scan(*rows, legacy=legacy)
        self.assertEqual(len(self.sent), 1)
        self.assertIn("v2 → v3", self.sent[0][1])

    def test_encrypted_recovery(self):
        self.scan(release(1))
        self.state["schema"]=2
        cipher = Fernet(Fernet.generate_key())
        encrypted = cipher.encrypt(json.dumps(self.state).encode())
        self.assertNotIn(b"x/a", encrypted)
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr(t.FILE.name, encrypted)
        info = {"artifacts": [{"id": 8, "expired": False, "name": t.BACKUP}]}
        with patch.object(t, "get", side_effect=[info, stream.getvalue()]):
            recovered, _, backup = t.restore(cipher, "z/c")
        self.assertTrue(backup)
        self.assertEqual(recovered, self.state)

    def test_removed_and_republished(self):
        self.scan(release(1))
        self.scan()
        self.scan()
        self.assertFalse(self.sent)
        self.scan()
        self.scan()
        self.assertEqual(len(self.sent),1)
        self.scan(release(1))
        self.assertIn("rétablie",self.sent[-1][1])

    def test_private_list_and_priorities(self):
        raw = "*https://github.com/x/a/ x/a y/b"
        self.assertEqual(t.watch_list(raw), (["x/a","y/b"],{"x/a"}))
        with patch.dict(os.environ, {"WATCH_LIST":raw}):
            for source in ("x/a","y/b"):
                self.scan(release(1),source=source)
                self.scan(release(1),release(2),source=source)
            self.assertEqual([x[-1] for x in self.sent],[4,3])
            self.assertIn("ZIP",self.sent[0][1])
            self.assertIn("plantages",self.sent[0][1])

    def test_desktop_archive(self):
        url=t.archive_url(release(1))
        topic=os.urandom(18).hex()
        data=t.desktop_action(topic,url,True)
        self.assertTrue(data["body"].startswith("zip1|"))
        self.assertNotIn(topic,data["url"])

    def test_gap(self):
        with patch.object(t,"push") as p, patch.object(t,"get",return_value={
                "workflow_runs":[{"updated_at":"2026-01-02T00:00:00Z"}]}):
            for delta in [899,901,1800,2699,2700,2999]:
                t.check_gap(self.state,1767312000+delta,"x/y")
                if delta<2700: p.assert_not_called()
            p.assert_called_once()

    def test_daily_and_history(self):
        with patch.object(t, "push") as p:
            t.report(self.state, 1767312000, True)
            self.assertFalse(p.called)
            t.remember(self.state, 1767312001, "Example")
            t.report(self.state, 1767312100, True)
            t.report(self.state, 1767312200, True)
            p.assert_called_once()
            self.assertIn("Example", p.call_args.args[1])

    def test_schedule_receipt(self):
        with patch.object(t, "push") as p, patch.dict(os.environ, {
            "GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_RUN_ID": "42"
        }):
            t.confirm_schedule(self.state, 3, "u/r")
            self.assertFalse(p.called)
            os.environ["GITHUB_EVENT_NAME"] = "schedule"
            t.confirm_schedule(self.state, 3, "u/r")
            t.confirm_schedule(self.state, 3, "u/r")
            p.assert_called_once()
            self.assertEqual(p.call_args.args[2], "https://github.com/u/r/actions/runs/42")

    def test_multiple_runs_and_private_logs(self):
        config = {"GITHUB_EVENT_NAME": "workflow_dispatch", "GH_TOKEN": os.urandom(16).hex(), "NTFY_TOPIC": os.urandom(16).hex(), "WATCH_LIST": "x/a",
                  "GITHUB_REPOSITORY": "x/watch", "MODE": "Check", "STATE_KEY": os.urandom(32).hex(),
                  "DISPLAY_NAMES": "x/a=Alias", "DAILY_DIGEST": "false"}
        response = {"x/watch": {"pushed_at": "2026-01-01T00:00:00Z"},
                    "x/a/releases?per_page=100": [release(1)],
                    "x/watch/actions/artifacts?name=" + t.BACKUP + "&per_page=30": {"artifacts": []}}
        with tempfile.TemporaryDirectory() as d:
            config["GITHUB_OUTPUT"] = str(Path(d) / "output")
            path = Path(d) / "checkpoints.json"
            logs = io.StringIO()
            with patch.dict(os.environ, config), patch.object(t, "FILE", path), \
                 patch.object(t, "get", side_effect=lambda url: response[url]), \
                 patch.object(t.time, "time", return_value=1767312000), \
                 contextlib.redirect_stdout(logs), patch.object(t, "push") as p:
                t.run()
                first = path.read_bytes()
                t.run()
                self.assertEqual(first, path.read_bytes())
                os.environ["WATCH_LIST"] = "x/a y/b"
                response["y/b/releases?per_page=100"] = [release(1)]
                response["x/a/releases?per_page=100"].append(release(3))
                t.run()
                t.run()
                p.assert_called_once()
                self.assertEqual(p.call_args.args[0], "Alias")
                self.assertIn("v1 → v3", p.call_args.args[1])
                for name in ("Alias", "x/a", "y/b", config["NTFY_TOPIC"]):
                    self.assertNotIn(name, logs.getvalue())
                    self.assertNotIn(name.encode(), path.read_bytes())



class DownloadTests(unittest.TestCase):
    def setUp(self):
        import Receiver as app
        self.app=app
        self.link=release(1)["assets"][0]["browser_download_url"]
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        # Windows runners may expose TEMP as an 8.3 alias. Use the actual
        # sandbox path before passing it to the strict archive checks.
        self.directory=Path(self.tmp.name).resolve()
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as archive: archive.writestr("demo.txt","ok")
        self.raw=buf.getvalue()
        self.digest="sha256:"+hashlib.sha256(self.raw).hexdigest()

    def manager(self):
        from transfers65 import Manager
        app=self.app
        cfg=patch.multiple(app,root=self.directory,folder=self.directory,preferences={"extract":False},
                           completed={},protect=lambda b,*a:b,download_topic=None,last_file=None)
        cfg.start()
        self.addCleanup(cfg.stop)
        return Manager(app,app.threading.Event())

    def run_download(self,digest,data=None):
        stream=io.BytesIO(self.raw if data is None else data)
        app=self.app
        manager=self.manager()
        manager.add(self.link,True)
        with patch.object(app,"metadata",return_value=(len(self.raw),digest)),patch.object(app,"build_opener") as client, \
             patch.object(app,"open_archive") as launch,patch.object(manager.stop,"wait"):
            def response(*args,**kwargs):
                reply=io.BytesIO(stream.getvalue())
                reply.status=200
                return reply
            client.return_value.open.side_effect=response
            manager.run_job(self.link,manager.items[self.link])
            if manager.snapshot():
                launch.assert_not_called()
                return client.called,manager.items[self.link]["integrity"]
            entry=app.completed[self.link]
            if entry[2]:
                launch.assert_called_once()
                self.assertEqual(Path(launch.call_args.args[0]).read_bytes(),self.raw)
            else:launch.assert_not_called()
            return client.called,entry[1]

    def test_reuse(self):
        self.assertTrue(self.run_download(self.digest)[0])
        self.assertFalse(self.run_download(self.digest)[0])
        self.assertEqual(len(list(self.directory.rglob("*.zip"))),1)

    def test_mismatch_and_truncation(self):
        self.assertIn("incorrecte",self.run_download("sha256:"+"0"*64)[1])
        self.assertIn("réseau",self.run_download(self.digest,self.raw[:-1])[1])
        self.assertFalse(any(self.directory.rglob("*.zip")))
        self.assertEqual(len(list(self.directory.rglob("*.zip.refuse"))),1)
        self.assertEqual(len(list(self.directory.rglob("*.part"))),1)

    def test_no_digest(self):
        self.assertIn("sans empreinte",self.run_download(None)[1])

    def test_queue(self):
        manager=self.manager()
        with patch.object(self.app,"manager",manager),patch.object(manager,"persist"):
            for i in range(100):
                url=self.link.replace("example.zip",str(i)+".zip")
                self.assertIn("ajouté",self.app.enqueue(url))
                self.assertIn("déjà",self.app.enqueue(url))
            self.assertEqual(len(manager.snapshot()),100)
            self.assertIn("pleine",self.app.enqueue(self.link))

    def test_metadata(self):
        files=release(1)["assets"]
        files[0]["digest"]=self.digest
        with patch.object(self.app,"read_url",return_value={"assets":files}):
            self.assertEqual(self.app.metadata(self.link),(42,self.digest))
            with self.assertRaises(self.app.DownloadError): self.app.metadata(self.link+"x")



class AdditionTests(unittest.TestCase):
    def setUp(self):
        import Receiver as app
        self.app=app
        self.topic=os.urandom(16).hex()
        self.sender="sample/Project"
        self.raw="*base/one base/two"
        self.state={}
        self.channel,self.msg=app.add_message(self.topic,self.sender,True)

    def packet(self,body):
        return json.dumps(dict(topic=self.channel,event='message',message=body)).encode()+b'\n'

    def process(self,body,now=None,private=False):
        with patch.object(t.http,"open",return_value=io.BytesIO(self.packet(body))),patch.object(t,"get",return_value={"full_name":self.sender,"private":private}):
            t.apply_additions(self.state,self.raw,self.topic,now or int(t.time.time()))

    def test_validate(self):
        self.assertEqual(self.app.repo_name("https://github.com/sample/Project/"),self.sender)
        for value in ("https://example.com/sample/Project","sample/..","file://sample/Project","a/b/c","https://github.com@other.org/a/b"):
            with self.assertRaises(ValueError):self.app.repo_name(value)

    def test_same_message_and_duplicate(self):
        self.process(self.msg)
        self.process(self.msg)
        self.assertEqual(len(self.state["add_notices"]),1)
        self.process(self.app.add_message(self.topic,"SAMPLE/project",False)[1])
        self.assertEqual(t.combined(self.raw,self.state),(["base/one","base/two",self.sender],{"base/one","sample/project"}))
        self.assertEqual(len(self.state["add_notices"]),2)
        self.assertEqual(t.watch_list(self.raw)[0],["base/one","base/two"])

    def test_reject(self):
        self.process(self.msg+"1")
        self.process(self.msg,now=int(t.time.time())+22000)
        self.assertEqual(self.state,{})
        self.process(self.msg,private=True)
        self.assertNotIn("added",self.state)

    def test_remove_all_and_resume(self):
        self.process(self.msg)
        for name in ("BASE/one","base/two",self.sender):
            packet=self.app.add_message(self.topic,name,False,"remove1")[1]
            self.process(packet)
            self.process(packet)
        self.assertEqual(t.combined(self.raw,self.state),([],set()))
        self.assertEqual(len(self.state["add_notices"]),4)
        self.state["sources"]={"base/one":{"failures":3}}
        self.process(self.app.add_message(self.topic,"base/one",False,"restore1")[1])
        self.process(self.app.add_message(self.topic,self.sender,False)[1])
        self.assertEqual(t.combined(self.raw,self.state),(["base/one",self.sender],{"base/one",self.sender.lower()}))
        self.assertEqual(self.state["sources"],{})

    def test_invalid_remove(self):
        self.process(self.msg.replace("add1","remove1"))
        self.process(self.app.add_message(self.topic,"base/one",False,"remove1")[1],now=int(t.time.time())+22000)
        self.assertFalse(self.state)

    def test_desktop_list(self):
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        from cryptography.hazmat.primitives.padding import PKCS7
        def cbc(key,iv,data):
            dec=Cipher(algorithms.AES(key),modes.CBC(iv)).decryptor()
            pad=PKCS7(128).unpadder()
            return pad.update(dec.update(data)+dec.finalize())+pad.finalize()
        self.process(self.msg)
        self.process(self.app.add_message(self.topic,"base/two",False,"remove1")[1])
        now=int(t.time.time())
        packets=[]
        def record(req,timeout):
            channel=req.full_url.split("/")[-1]
            self.assertNotIn(self.sender.encode(),req.data)
            packets.append(json.dumps(dict(topic=channel,event="message",message=req.data.decode())).encode())
            return io.BytesIO(b'{"id":"ok"}')
        with patch.object(t.http,"open",side_effect=record):
            t.publish_list(self.raw,self.state,self.topic,now)
            t.publish_list(self.raw,self.state,self.topic,now+1)
            self.assertEqual(len(packets),1)
            raw=self.raw+" "+" ".join("test/"+os.urandom(40).hex() for _ in range(60))
            t.publish_list(raw,self.state,self.topic,now)
            self.assertGreater(len(packets),2)
        with tempfile.TemporaryDirectory() as d,patch.object(self.app,"root",Path(d)),patch.object(self.app,"windows_cbc",side_effect=cbc),patch.object(self.app,"build_opener") as client:
            client.return_value.open.return_value=io.BytesIO(b"\n".join(packets))
            stamp,rows=self.app.fetch_list(self.topic)
            self.assertEqual(len(rows),63)
            self.assertEqual(rows[:2],[["base/one",True,True],["base/two",False,False]])
            self.assertEqual(rows[-1],[self.sender,True,True])
            client.return_value.open.side_effect=OSError()
            self.assertEqual(self.app.fetch_list(self.topic),(stamp,rows))
            with self.assertRaises(ValueError):
                self.app.decode_list(next(Path(d).glob("*.bin")).read_bytes(),"other-topic")

    def test_preview_and_undo(self):
        rows=[["base/one",True,True]]
        edits={"base/one":["base/one",False,False,100]}
        self.assertEqual(self.app.preview_changes(rows,edits,90),[["base/one",True,False]])
        edits["base/one"][2]=True
        self.assertEqual(self.app.preview_changes(rows,edits,90),rows)
        self.assertTrue(edits)
        self.assertEqual(self.app.preview_changes(rows,edits,110),rows)
        self.assertFalse(edits)

    def test_account_probe_read_only(self):
        with tempfile.TemporaryDirectory() as d,patch.object(self.app,"dispatch_file",Path(d)/"file"),patch.object(self.app,"build_opener") as client,patch.object(self.app,"protect",side_effect=lambda x,*a:x):
            self.assertEqual(self.app.token_status("probe")[0],"bad")
            client.assert_not_called()
            self.app.dispatch_file.write_bytes(b"sample")
            response=client.return_value.open.return_value.__enter__.return_value
            response.status=200
            response.read.return_value=b'{"login":"example"}'
            self.assertEqual(self.app.token_status("probe")[0],"ok")
            request=client.return_value.open.call_args.args[0]
            self.assertEqual(request.get_method(),"GET")
            self.assertEqual(request.full_url,"https://api.github.com/user")

    def test_failed_replace_preserves_previous(self):
        with tempfile.TemporaryDirectory() as d,patch.object(self.app,"dispatch_file",Path(d)/"file"),patch.object(self.app,"dispatch_check") as check:
            self.app.dispatch_file.write_bytes(b"previous")
            candidate="github_pat_"+"x"*35
            for code,kind in [(401,"bad"),(403,"wait"),(404,"wait"),(429,"wait"),(503,"wait")]:
                check.side_effect=t.HTTPError("url",code,"failed",{},None)
                outcome=self.app.token_status("replace",candidate)
                self.assertEqual(outcome[0],kind)
                self.assertNotIn(candidate,str(outcome))
                self.assertEqual(self.app.dispatch_file.read_bytes(),b"previous")
            check.side_effect=TimeoutError()
            self.assertEqual(self.app.token_status("replace",candidate)[0],"wait")
            check.side_effect=None
            with patch.object(self.app,"protect",side_effect=OSError()):
                self.assertEqual(self.app.token_status("replace",candidate)[0],"bad")
            self.assertEqual(self.app.dispatch_file.read_bytes(),b"previous")

    def test_replace_and_retest(self):
        with tempfile.TemporaryDirectory() as d,patch.object(self.app,"dispatch_file",Path(d)/"file"),patch.object(self.app,"dispatch_check") as check,patch.object(self.app,"protect",side_effect=lambda data,*args:data[::-1]):
            candidate="github_pat_"+"x"*35
            self.assertEqual(self.app.token_status("replace","invalid")[0],"bad")
            check.assert_not_called()
            self.assertEqual(self.app.token_status("replace",candidate)[0],"ok")
            saved=self.app.dispatch_file.read_bytes()
            self.assertNotEqual(saved,candidate.encode())
            self.assertEqual(self.app.token_status("test")[0],"ok")
            check.assert_called_with(candidate)
            self.assertEqual(check.call_count,2)
            self.assertEqual(saved,self.app.dispatch_file.read_bytes())

    def test_dispatch(self):
        token="github_pat_"+"x"*30
        with patch.object(self.app,"build_opener") as client:
            response=client.return_value.open.return_value.__enter__.return_value
            for status in (200,204):
                response.status=status
                self.app.dispatch_check(token)
                req=client.return_value.open.call_args.args[0]
                self.assertEqual(req.full_url,self.app.api_url+"/actions/workflows/tracker.yml/dispatches")
                self.assertEqual(req.get_method(),"POST")
                self.assertEqual(json.loads(req.data),{"ref":"main"})
                self.assertEqual(req.get_header("Authorization"),"Bearer "+token)
            with self.assertRaises(ValueError): self.app.dispatch_check("invalid")

    def test_dispatch_fallback(self):
        with tempfile.TemporaryDirectory() as d,patch.object(self.app,"dispatch_file",Path(d)/"file"):
            self.assertIn("30 min",self.app.sync_now())
            self.app.dispatch_file.write_bytes(b"bad")
            with patch.object(self.app,"protect",side_effect=ValueError()):
                self.assertIn("relais",self.app.sync_now())

    def test_existing(self):
        self.process(self.app.add_message(self.topic,"BASE/one",False)[1])
        self.assertEqual(t.combined(self.raw,self.state),t.watch_list(self.raw))

    @unittest.skipUnless(os.name=="nt","Envoi chiffré Windows")
    def test_end_to_end(self):
        with patch.object(self.app,"read_url",return_value={"full_name":self.sender,"private":False}), \
             patch.object(self.app,"build_opener") as client,patch.object(self.app,"local_edits",return_value={}), \
             patch.object(self.app,"write_edits"),patch.object(self.app,"sync_now",return_value="ok"):
            client.return_value.open.return_value=io.BytesIO(b'{"id":"ok"}')
            self.app.submit_batch(self.topic,[["https://github.com/"+self.sender,True,True,{}]],"add1")
            request=client.return_value.open.call_args.args[0]
            self.assertTrue(request.full_url.endswith("/"+self.channel))
            self.assertNotIn(self.sender.encode(),request.data)
            self.process(request.data.decode())
        self.assertEqual(self.state["added"],["*"+self.sender])

    def test_after_backup(self):
        config={"WATCH_LIST":self.raw,"GITHUB_RUN_ID":"321","STATE_KEY":os.urandom(32).hex(),"GITHUB_REPOSITORY":"unit/watch"}
        with patch.dict(os.environ,config),tempfile.TemporaryDirectory() as d,patch.object(t,"FILE",Path(d)/"encrypted"),patch.object(t,"push") as p:
            self.process(self.msg)
            self.state.update(schema=2,sources={})
            cipher=Fernet(t.base64.urlsafe_b64encode(bytes.fromhex(config["STATE_KEY"])))
            t.FILE.write_bytes(cipher.encrypt(json.dumps(self.state).encode()))
            self.assertNotIn(self.sender.encode(),t.FILE.read_bytes())
            self.assertEqual(t.configured_sources()[0][-1],self.sender)
            t.ack_additions()
            p.assert_called_once()
            self.assertIn("ajouté",p.call_args.args[1])
            self.assertNotIn(self.sender,p.call_args.args[1])
            os.environ["GITHUB_RUN_ID"]="322"
            t.ack_additions()
            p.assert_called_once()


if __name__ == "__main__":
    unittest.main()
