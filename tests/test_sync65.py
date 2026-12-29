"""Contrats GitHub, ntfy et Windows. Tous les échanges restent en mémoire."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock,patch
import zipfile

import Receiver as rt
from tools import tracker as monitor
from test_tracker import release


class Sync(unittest.TestCase):
    def setUp(self):
        stack=contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.root=Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.path=self.root/"state"
        self.topic=os.urandom(18).hex()
        self.names=["demo/item"+str(i) for i in range(15)]
        raw=" ".join(("*" if i<14 else "")+n for i,n in enumerate(self.names))
        env=dict(WATCH_LIST=raw,NTFY_TOPIC=self.topic,STATE_KEY=os.urandom(32).hex(),GH_TOKEN=os.urandom(24).hex(),
                 GITHUB_REPOSITORY="demo/monitor",GITHUB_OUTPUT=str(self.root/"out"),MODE="Check",
                 DAILY_DIGEST="false",ACCEPT_ADDITIONS="true",DISPLAY_NAMES="",GITHUB_EVENT_NAME="workflow_dispatch")
        stack.enter_context(patch.dict(os.environ,env,clear=False))
        self.now=int(time.time())
        self.rows={s:[release(1)] for s in self.names}
        self.msg=[]
        self.packets={}
        self.logs=stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        stack.enter_context(patch.multiple(monitor,FILE=self.path,get=self.get))
        stack.enter_context(patch.object(monitor.http,"open",side_effect=self.http))
        stack.enter_context(patch.multiple(rt,root=self.root,preferences={},completed={},journal=self.root/"log",
                                           last_link=None,manager=None,log=Mock()))
        stack.enter_context(patch.object(rt,"build_opener",return_value=Mock(open=self.http)))
        self.cipher=monitor.Fernet(monitor.base64.urlsafe_b64encode(bytes.fromhex(env["STATE_KEY"])))

    def get(self,url,**kwargs):
        if "/actions/artifacts?" in url:return {"artifacts":[]}
        if "/actions/workflows/" in url:return {"workflow_runs":[]}
        return self.rows[url.split("/releases?")[0]]

    def http(self,request,timeout):
        if isinstance(request,str):
            channel=request.split("/")[3]
            return io.BytesIO(b"".join(self.packets.get(channel,[])))
        channel=request.full_url.split("/")[-1]
        if channel:
            record=dict(topic=channel,event="message",message=request.data.decode())
            self.packets.setdefault(channel,[]).append(json.dumps(record).encode()+b"\n")
        else:self.msg.append(json.loads(request.data))
        return io.BytesIO(b'{"id":"ok"}')

    def check(self,delta=0):
        with patch.object(time,"time",return_value=self.now+delta):
            monitor.run()

    def advance(self):
        row=release(2)
        row["published_at"]=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(self.now+1))
        row["html_url"]=row["html_url"].replace("x/a",self.names[0])
        asset=row["assets"][0]
        asset["browser_download_url"]=asset["browser_download_url"].replace("x/a",self.names[0]).replace("v1","v2")
        self.rows[self.names[0]].append(row)
        return row

    def test_test_mode_never_consumes_releases(self):
        self.check()
        first=self.path.read_bytes()
        self.advance()
        with patch.dict(os.environ,{"MODE":"Test"}),patch.object(monitor,"scan") as scan:
            self.check(2)
            scan.assert_not_called()
        self.assertIn("[TEST V6.5]",self.msg[0]["title"])
        self.assertEqual(self.path.read_bytes(),first)
        self.check(3)
        self.check(4)
        self.assertEqual(len(self.msg),2)
        self.assertIn("v1 → v2",self.msg[1]["message"])

    def test_partial_outage_keeps_confirmed_deliveries(self):
        self.check()
        self.advance()
        previous=self.rows.pop(self.names[-1])
        with self.assertRaises(SystemExit):self.check(2)
        self.rows[self.names[-1]]=previous
        self.check(3)
        self.assertEqual(len(self.msg),1)
        self.assertNotIn(self.names[0],self.logs.getvalue())
        self.assertNotIn(self.topic,self.logs.getvalue())

    def test_bad_cache_requires_authenticated_backup(self):
        self.check()
        archive=io.BytesIO()
        with zipfile.ZipFile(archive,"w") as z:z.writestr(self.path.name,self.path.read_bytes())
        meta={"artifacts":[dict(expired=False,name=monitor.BACKUP,id=44)]}
        for data in (b"",b"broken",b"{}",b"{invalid"):
            with self.assertRaises(ValueError):monitor.restore(self.cipher,"demo/monitor",data)
            with patch.object(monitor,"get",side_effect=[meta,archive.getvalue()]):
                state,_,restored=monitor.restore(self.cipher,"demo/monitor",data)
                self.assertTrue(restored)
                self.assertEqual(len(state["sources"]),15)

    def test_ignore_removes_only_matching_pending_notice(self):
        state={}
        monitor.scan(state,"x/a","Demo",[release(1)],self.now,self.fail)
        url=release(1)["html_url"]
        state["notifications"]={"x/a":{"reminder":[self.now,"v1",url]}}
        state["deferred"]={"x/a":[["one","old",url],["two","health"]]}
        cmd="ignore2:"+hashlib.sha256(b"v1").hexdigest()
        self.assertTrue(monitor.notification_edit(state,"x/a",cmd,self.now))
        send=Mock()
        monitor.schedule_notifications(state,"x/a",self.now,send)
        send.assert_called_once_with("two","health")

    def test_modes_and_history(self):
        data=[dict(display_title="Release Tracker / "+k) for k in ("Status","Simulate","Test","Check","History")]
        self.assertEqual(monitor.monitoring_runs(data),[data[3]])
        event=dict(topic=self.topic,event="message",time=self.now,title="[TEST V6.5] Demo",
                   message=release(1)["html_url"],id="test")
        self.assertEqual(rt.merge([],[None,event,dict(event,title="Demo",id=[])],self.topic),[])

    def test_full_queue_and_retry(self):
        url=release(1)["assets"][0]["browser_download_url"]
        body=monitor.desktop_action(self.topic,url,True)["body"]
        pc=rt.Receiver(self.topic,True)
        event=dict(topic=pc.channel,event="message",time=pc.start,id="mobile",message=body)
        with patch.object(rt,"enqueue",return_value="File pleine"),patch.object(rt,"save_desktop_settings") as save:
            save.side_effect=OSError()
            with self.assertRaises(OSError):pc.receive(event,self.fail)
            self.assertFalse(pc.seen or pc.cursor or rt.preferences)
            save.side_effect=None
            pc.receive(event,self.fail)
            pc.receive(event,self.fail)
            self.assertEqual(len(rt.preferences["inbox"]),1)
            self.assertEqual(pc.cursor,event["id"])

    @unittest.skipUnless(os.name=="nt","DPAPI et préférences signées sous Windows")
    def test_monitor_phone_windows_roundtrip(self):
        self.check()
        row=self.advance()
        self.check(2)
        self.assertEqual(len(self.msg),1)
        packet=self.msg[0]
        self.assertEqual(packet["priority"],4)
        self.assertNotIn("click",packet)
        self.assertIn(row["html_url"],packet["message"])
        actions=packet["actions"]
        self.assertEqual([a["label"] for a in actions],["🖥️ Ouvrir sur PC","📥 ZIP sur PC"])
        pc=rt.Receiver(self.topic,True)
        launch=Mock()
        with patch.object(rt,"enqueue",return_value="ZIP ajouté à la file") as queue:
            for i,action in enumerate([actions[0],actions[0],actions[1]]):
                self.assertFalse(action["clear"])
                event=dict(topic=action["url"].split("/")[-1],time=pc.start,id=str(i),
                           event="message",message=action["body"])
                pc.receive(event,launch)
                pc.receive(event,launch)
            queue.assert_called_once_with(row["assets"][0]["browser_download_url"])
            self.assertEqual(launch.call_count,2)
            launch.assert_called_with(row["html_url"])
            rt.load_desktop_settings()
            rt.Receiver(self.topic,True).receive(event,launch)
            self.assertEqual(queue.call_count,1)
        _,rows,_=rt.dashboard_data(self.topic)
        self.assertEqual((len(rows),sum(r[1] for r in rows)),(15,14))
        self.assertEqual(rows[0][3]["tag"],"v2")
        with patch.object(rt,"sync_now",return_value="ok"):
            rt.submit_batch(self.topic,[[rows[0][0],False,True,{}]],"star2")
        self.check(3)
        _,rows,pending=rt.dashboard_data(self.topic)
        self.assertFalse(rows[0][1] or pending)
        for channel,packets in self.packets.items():
            for data in packets:
                self.assertNotIn(self.names[0].encode(),data)
                self.assertNotIn(self.topic.encode(),data)
        for path in self.root.iterdir():
            self.assertNotIn(self.topic.encode(),path.read_bytes())
            self.assertNotIn(self.names[0].encode(),path.read_bytes())
