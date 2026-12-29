"""Vrais fichiers temporaires, instantanés synthétiques et API sans réseau."""
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
import uuid

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import windows
import unified71
import modservice72 as mod


class Relay:
    def __init__(self,row):
        self.sent=[]
        self.offline=False
        self.snapshot=dict(repos=[row],prefs={},jobs=[],commands=[],installRequests=[])

    def send(self,op,**body):
        if op=="desktop":return deepcopy(self.snapshot)
        if op=="poll":
            self.poll=body
            return dict(installRequests=self.snapshot["installRequests"])
        if self.offline:raise OSError("Hors ligne")
        assert op=="install-state"
        self.sent.append(deepcopy(body))
        self.snapshot["repos"][0]["installState"]=body["value"]
        return {"ok":True}


class Service(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=windows.HERE.parent,prefix=".test-rt72-")
        self.addCleanup(tmp.cleanup)
        home=Path(tmp.name)
        if os.name!="nt":
            self.mock(windows,"protect",side_effect=lambda b,*a:b)
        self.root=home/"Laboratoire-1.0"
        self.root.mkdir()
        self.row=dict(id="demo",repo="exemple/orbite",repoType="mod",active=True,approved=True,releases=[])
        self.api=Relay(self.row)
        self.agent=windows.Agent(home/"client",self.api,[dict(repo=self.row["repo"])])
        self.addCleanup(self.agent.db.close)
        self.client=unified71.Client(self.agent,threading.Event())
        self.action=self.client.mod_action
        self.service=mod.service(self.client)
        self.game=self.mock(mod.engine,"game_running",return_value=False)
        self.doc=self.mock(mod.guide,"fetch",return_value={"docs":{"README.md":"Copy the file into bin/plugins."},"complete":True})
        self.action("root",path=self.root)
        self.file=self.root/"bin/plugins/module.asi"
        self.version(1)

    def mock(self,*a,**kw):
        p=patch.object(*a,**kw)
        self.addCleanup(p.stop)
        return p.start()

    def version(self,num,*,auto=False,tree=None):
        tag="v"+str(num)
        jid=str(uuid.uuid4())
        p=dict(tag=tag,id="ref"+str(num),at=num)
        self.row["releases"].insert(0,p)
        self.row.update(tag=tag,downloaded=tag)
        name="module.asi" if tree is None else "module.zip"
        cmd=dict(repo=self.row["repo"],tag=tag,release=p["id"],file=name,asset=num,total=len(tag),auto72=auto,
                 install72={"autoInstall":auto})
        job=dict(id=jid,command=cmd,state="done",verified=True,extracted=bool(tree),completedAt=num)
        folder=self.agent.folder(job)
        folder.mkdir(parents=True)
        if tree:
            for rel,body in tree.items():
                dest=folder/rel
                dest.parent.mkdir(exist_ok=True,parents=True)
                dest.write_text(body)
            job["proof"]=windows.archive.fingerprint(folder)
        else:
            (folder/name).write_text(tag)
            job["fileHash"]=self.agent.file_hash(folder/name)
        self.agent.jobs[jid]=job
        self.service.seen.extend(i for i in self.agent.jobs if not auto and i not in self.service.seen)
        return folder

    def approve(self):
        view=self.action("analyze","demo")
        sig=view["plan"]["signature"]
        self.comparison=view["comparison"]
        self.assertEqual(self.action("approve","demo",signature=sig)["approvedMethod"],view["method"])
        return sig

    def install(self):
        sig=self.approve()
        return self.action("install","demo",signature=sig,comparison=self.comparison)

    def request(self,kind):
        req=dict(kind=kind,id=str(uuid.uuid4()),target="demo",tag=self.row["tag"],method="plugins")
        self.agent.install_requests=self.api.snapshot["installRequests"]=[req]
        return req["id"]

    def test_explicit_approval_and_rollback(self):
        sig=self.approve()
        self.assertFalse(self.file.exists())
        self.assertTrue(self.action("install","demo",signature=sig,comparison=self.comparison)["verified"])
        self.version(2)
        comparison=self.action("analyze","demo")["comparison"]
        self.assertEqual(self.action("install","demo",signature=sig,comparison=comparison)["version"],"v2")
        self.assertEqual(self.action("restore","demo")["version"],"v1")
        self.assertEqual(self.file.read_text(),"v1")
        self.assertNotIn(str(self.root),json.dumps(self.api.sent))
        self.assertNotIn("module.asi",json.dumps(self.api.sent))
        self.assertNotIn(comparison,json.dumps(self.api.sent))

    def test_automatic_copy_preapproved_only(self):
        self.install()
        self.row["install72"]=dict(autoDownload=True,autoInstall=True)
        self.version(2,auto=True)
        def unexpected(row,exc,*args):
            raise exc
        with patch.object(self.service,"failure",side_effect=unexpected):
            self.service.review()
        self.assertEqual(self.file.read_text(),"v2",self.api.sent[-1]["value"])
        self.assertEqual(self.action("view","demo")["backups"],1)
        self.service.review()
        self.assertEqual(self.action("view","demo")["backups"],1)

    def test_translation_during_review_does_not_cancel_approved_update(self):
        self.install()
        self.row["install72"]=dict(autoDownload=True,autoInstall=True)
        self.version(2,auto=True)
        def translate(*args):
            self.row["releases"][0].update(read=True,aiStatus="ready",aiState="ready",notes="Correction")
            return self.doc.return_value
        self.doc.side_effect=translate
        self.service.review()
        self.assertEqual(self.file.read_text(),"v2",self.api.sent[-1]["value"])

    def test_asset_change_during_translation_blocks_approved_update(self):
        self.install()
        self.row["install72"]=dict(autoDownload=True,autoInstall=True)
        self.version(2,auto=True)
        def change(*args):
            self.row["releases"][0].update(aiStatus="ready",archives=[dict(file="module.asi",asset=999)])
            return self.doc.return_value
        self.doc.side_effect=change
        self.service.review()
        self.assertEqual(self.file.read_text(),"v1")
        self.assertEqual(self.api.sent[-1]["value"]["reason"],"changed")

    def test_auto_install_needs_an_installed_component_even_after_approval(self):
        self.approve()
        self.row["install72"]=dict(autoDownload=True,autoInstall=True)
        self.version(2,auto=True)
        self.service.review()
        self.assertFalse(self.file.exists())
        self.assertEqual(self.api.sent[-1]["value"]["state"],"manual")
        self.assertTrue(self.install()["verified"])

    def test_auto_install_never_reuses_a_manual_second_download(self):
        self.install()
        self.row["install72"]=dict(autoDownload=True,autoInstall=True)
        self.version(2,auto=True)
        first=list(self.agent.jobs.values())[-1]
        second=deepcopy(first)
        second.update(id=str(uuid.uuid4()),completedAt=first["completedAt"]+1)
        second["command"].update(auto72=False,repeat=True)
        folder=self.agent.folder(second)
        folder.mkdir(parents=True)
        (folder/"module.asi").write_text("vX")
        second["fileHash"]=self.agent.file_hash(folder/"module.asi")
        self.agent.jobs[second["id"]]=second
        self.service.review()
        self.assertEqual(self.file.read_text(),"v1")
        self.assertEqual(self.action("view","demo")["backups"],0)

    def test_no_retroactive_installation_for_download_only_command(self):
        self.install()
        self.row["install72"]=dict(autoDownload=True,autoInstall=True)
        self.version(2,auto=True)
        list(self.agent.jobs.values())[-1]["command"]["install72"]["autoInstall"]=False
        self.service.review()
        self.assertEqual(self.file.read_text(),"v1")
        self.assertEqual(self.api.sent[-1]["value"]["state"],"manual")

    def test_incomplete_group_keeps_approval_until_last_transfer(self):
        self.install()
        approval=deepcopy(self.service.local["demo"]["approval"])
        self.row["install72"]=dict(autoDownload=True,autoInstall=True)
        self.version(2,auto=True)
        self.row["releases"][0]["archives"]=[dict(file="module.asi",asset=2),dict(file="second.dll",asset=3)]
        self.row["assetPolicy"]=dict(tag="v2",items=[dict(file="module.asi",role="primary"),
                                                   dict(file="second.dll",role="required")])
        self.service.review()
        self.assertEqual(self.service.local["demo"]["approval"],approval)
        self.assertEqual(self.file.read_text(),"v1")

    def test_auto_install_deferred_cannot_change_payload(self):
        self.install()
        self.row["install72"]=dict(autoDownload=True,autoInstall=True)
        folder=self.version(2,auto=True)
        self.game.return_value=True
        self.service.review()
        self.assertIn("deferred",self.service.local["demo"])
        dest=folder/"module.asi"
        dest.write_text("vX")
        list(self.agent.jobs.values())[-1]["fileHash"]=self.agent.file_hash(dest)
        self.game.return_value=False
        self.service.review()
        self.assertEqual(self.file.read_text(),"v1")

    def test_existing_unmanaged_copy_blocks_automatic_replacement(self):
        self.install()
        self.row["install72"]=dict(autoDownload=True,autoInstall=True)
        self.version(2,auto=True)
        other=self.root/"mods"/"ancien"/"module.asi"
        other.parent.mkdir(parents=True)
        other.write_text("externe")
        self.service.review()
        self.assertEqual(self.file.read_text(),"v1")
        self.assertEqual(other.read_text(),"externe")
        result=self.action("analyze","demo")
        self.assertEqual(result["plan"]["locations"],["mods/ancien/module.asi"])
        self.assertFalse(result["plan"]["replacement"])
        self.assertTrue(result["update"]["blockAuto"])
        self.assertNotIn("ancien",json.dumps(self.api.sent))

    def test_adopted_destination_and_approval_enable_safe_replacement(self):
        self.file=self.root/"bin/plugins/sous/module.asi"
        self.file.parent.mkdir(parents=True)
        self.file.write_text("v1")
        self.action("scan",full=True)
        self.action("adopt",ids=["demo"])
        self.approve()
        self.row["install72"]=dict(autoDownload=True,autoInstall=True)
        self.version(2,auto=True)
        self.service.review()
        self.assertEqual(self.file.read_text(),"v2",self.action("analyze","demo"))
        self.assertFalse((self.root/"bin/plugins/module.asi").exists())
        self.assertEqual(self.action("restore","demo")["version"],"v1")

    def test_extension_history_survives_restart_and_revokes_automatic_installation(self):
        self.install()
        self.row["install72"]=dict(autoDownload=True,autoInstall=True)
        self.row["repoType"]="extension"
        self.service.review()
        self.row["repoType"]="mod"
        self.version(2,auto=True)
        service=mod.Service(self.client)
        service.review()
        self.assertEqual(self.file.read_text(),"v1")
        self.assertNotIn("approval",service.local["demo"])
        self.assertIn(self.row["repo"],service.data["neverCleanup72"])

    def test_manual_download_never_silently_installs(self):
        self.install()
        self.row["install72"]=dict(autoDownload=True,autoInstall=True)
        self.version(2)
        self.service.seen.pop()
        self.service.review()
        self.assertEqual(self.file.read_text(),"v1")
        self.assertEqual(self.api.sent[-1]["value"]["state"],"ready")

    def test_script_display_and_change_without_execution(self):
        self.doc.return_value["docs"]["README.md"]="Run setup.cmd"
        self.version(2,tree={"setup.cmd":"REM source"})
        result=self.action("analyze","demo")
        self.assertTrue(result["scripts"][0]["documented"])
        self.assertFalse(result["plan"])
        self.version(3,tree={"setup.cmd":"REM autre"})
        self.assertTrue(self.action("analyze","demo")["scripts"][0]["changed"])
        with self.assertRaises(ValueError):self.action("install","demo",signature="ignored")

    def test_game_wait_and_resume_after_restart(self):
        self.game.return_value=True
        self.assertEqual(self.install()["state"],"game")
        self.assertFalse(self.file.exists())
        self.game.return_value=False
        mod.Service(self.client).review()
        self.assertEqual(self.file.read_text(),"v1")

    def test_offline_delivery_and_request_deduplication(self):
        self.approve()
        req=self.request("install")
        self.api.offline=True
        self.service.review()
        self.assertTrue(self.file.exists())
        self.api.offline=False
        service=mod.Service(self.client)
        service.review()
        service.review()
        self.assertEqual(len([s for s in self.api.sent if s.get("request")==req]),1)
        self.assertEqual(self.api.sent[-1]["value"]["state"],"verified")

    def test_phone_cannot_choose_paths_approve_or_run(self):
        for kind in ("open","root","approve","rules","install"):
            self.request(kind)
            self.service.review()
            self.assertEqual(self.api.sent[-1]["value"]["state"],"error")
            self.assertFalse(self.file.exists())

    def test_reject_withdrawn_or_tampered(self):
        sig=self.approve()
        self.row["releases"][0]["withdrawn"]=True
        with self.assertRaises(ValueError):self.action("install","demo",signature=sig,comparison=self.comparison)
        folder=self.version(2)
        (folder/"module.asi").write_text("autre")
        with self.assertRaises(ValueError):self.action("install","demo",signature=sig,comparison=self.comparison)
        self.assertFalse(self.file.exists())

    def test_dependency_changes_stop_automation(self):
        self.install()
        self.row["install72"]=dict(autoInstall=True,autoDownload=True)
        self.doc.return_value["docs"]["README.md"]+="\nRequires an additional library."
        self.version(2,auto=True)
        self.service.review()
        self.assertEqual(self.api.sent[-1]["value"]["state"],"changed")
        self.assertEqual(self.file.read_text(),"v1")

    def test_custom_destinations_preserved_on_root_change_not_consent(self):
        sibling=self.root.parent/"Laboratoire-1.1"
        (sibling/"mods").mkdir(parents=True)
        self.assertIn(str(sibling),self.action("view")["candidates"])
        rules=[dict(source="module.asi",destination="ailleurs")]
        self.assertTrue(self.action("preview","demo",rules=rules)["plan"]["ready"])
        self.action("rules","demo",rules=rules)
        sig=self.approve()
        self.action("root",path=sibling)
        with self.assertRaises(ValueError):self.action("install","demo",signature=sig,comparison=self.comparison)
        self.assertFalse((sibling/"ailleurs").exists())
        self.assertEqual(self.action("analyze","demo")["rules"],rules)
        with self.assertRaises(ValueError):self.action("root",path=self.agent.root)

    def test_revoke_or_deactivate(self):
        self.approve()
        self.action("revoke","demo")
        self.request("install")
        self.service.review()
        self.assertFalse(self.file.exists())
        self.row["active"]=False
        with self.assertRaises(ValueError):self.action("analyze","demo")

    def test_older_versions_not_applied_in_sequence(self):
        self.install()
        self.row["install72"]=dict(autoInstall=True,autoDownload=True)
        self.version(2,auto=True)
        self.version(3,auto=True)
        self.service.review()
        self.assertEqual(self.file.read_text(),"v3")
        self.assertEqual(self.action("view","demo")["previous"],"v1")

    def test_poll_advertises_the_new_client(self):
        import time
        self.agent.sync_at=time.monotonic()+3600
        self.request("verify")
        self.agent.poll()
        self.assertTrue(self.api.poll["install72"])
        self.assertEqual(self.agent.install_requests[0]["kind"],"verify")

    def test_real_js_relay_to_windows_and_back_without_network(self):
        import subprocess
        process=subprocess.Popen(["node","tests/bridge72.mjs"],cwd=windows.HERE,
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding="utf-8",
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        def close():
            process.stdin.close()
            try:process.wait(timeout=4)
            except subprocess.TimeoutExpired:process.kill(); process.wait()
            process.stdout.close()
        self.addCleanup(close)
        def send(**params):
            process.stdin.write(json.dumps(params)+"\n")
            process.stdin.flush()
            return json.loads(process.stdout.readline())
        self.api.send=send
        row=self.client.load()["repos"][0]
        self.assertEqual(row["downloaded"],"v1")
        job=next(iter(self.agent.jobs.values()))
        job["command"]["release"]=row["releases"][0]["id"]
        rid=row["id"]
        plan=self.action("analyze",rid)["plan"]
        self.action("approve",rid,signature=plan["signature"])
        send(op="phone",value={"kind":"install","tag":"v1","method":"plugins"})
        self.agent.install_requests=send(op="poll",install72=True)["installRequests"]
        self.game.return_value=True
        self.service.review()
        self.assertEqual(send(op="screen")["repos"][0]["installState"]["state"],"game")
        self.game.return_value=False
        self.service.review()
        self.assertEqual(self.file.read_text(),"v1")
        mobile=send(op="screen")
        self.assertEqual(mobile["repos"][0]["verifiedTag"],"v1")
        self.assertEqual(mobile.get("installRequests",[]),[])
        self.assertEqual(self.client.load()["repos"][0]["installState"]["state"],"verified")
        self.assertNotIn(str(self.root),json.dumps(mobile))

    def test_change_between_preview_and_local_click(self):
        sig=self.approve()
        self.version(2)
        # Le plan en mémoire peut avoir été changé par la revue périodique
        # pendant que l’utilisateur regarde encore le premier comparatif.
        refreshed=self.action("analyze","demo")
        self.assertEqual(refreshed["plan"]["signature"],sig)
        self.assertNotEqual(refreshed["comparison"],self.comparison)
        with self.assertRaises(ValueError):self.action("install","demo",signature=sig,comparison=self.comparison)
        with self.assertRaises(ValueError):self.action("install","demo",signature=sig)
        self.assertFalse(self.file.exists())

    def test_same_tag_new_bytes_invalidate_manual_comparison(self):
        sig=self.approve()
        job=next(iter(self.agent.jobs.values()))
        path=self.agent.folder(job)/"module.asi"
        path.write_text("vX")
        job["fileHash"]=self.agent.file_hash(path)
        refreshed=self.action("analyze","demo")
        self.assertEqual(refreshed["plan"]["signature"],sig)
        self.assertNotEqual(refreshed["comparison"],self.comparison)
        with self.assertRaises(ValueError):self.action("install","demo",signature=sig,comparison=self.comparison)
        self.assertFalse(self.file.exists())

    def test_asset_withdrawal_after_download(self):
        sig=self.approve()
        self.doc.return_value.update(releaseId=17,published={"other.dll":[9,90]})
        with self.assertRaises(ValueError):self.action("install","demo",signature=sig,comparison=self.comparison)
        self.assertFalse(self.file.exists())

    def test_game_path_stays_private_and_is_never_run(self):
        game=self.root.parent/"application.exe"
        game.write_text("test")
        with self.assertRaises(ValueError):self.action("game",path=self.root)
        self.action("game",path=game)
        self.assertEqual(self.action("view")["game"],str(game))
        self.install()
        self.game.assert_called_with(self.root,game)
        self.assertNotIn(game.name,json.dumps(self.api.sent))
        self.action("game",path="")
        self.assertFalse(self.action("view")["game"])

    def test_backup_floor_and_user_config_review(self):
        self.row["install72"]=dict(backup=False)
        for i in (1,2,3):
            if i>1:self.version(i)
            self.install()
        self.assertEqual(self.action("view","demo")["backups"],1)
        self.assertEqual(self.action("restore","demo")["version"],"v2")

    def test_waiting_does_not_spam_notifications_or_refetch_guide(self):
        self.approve()
        self.game.return_value=True
        self.request("install")
        self.service.review()
        before=(len(self.api.sent),self.doc.call_count)
        self.service.review()
        self.service.review()
        self.assertEqual(before,(len(self.api.sent),self.doc.call_count))
        self.game.return_value=False
        self.service.review()
        self.assertTrue(self.file.is_file())

    def test_expired_before_copy_does_not_apply(self):
        from urllib.error import HTTPError
        self.approve()
        self.request("install")
        send=self.api.send
        def expire(**body):
            if body.get("value",{}).get("state")=="installing":
                raise HTTPError("https://example.invalid",409,"Expiration",{},None)
            return send(**body)
        self.api.send=expire
        self.service.review()
        self.assertFalse(self.file.exists())

    def test_windows_lock_retries_are_bounded(self):
        locked=PermissionError("Verrou temporaire")
        locked.winerror=5
        with patch.object(mod.time,"sleep"),patch.object(Path,"replace",side_effect=[locked,None]) as save:
            self.service.save()
            self.assertEqual(save.call_count,2)
        with patch.object(mod.time,"sleep"),patch.object(Path,"replace",side_effect=locked) as save:
            with self.assertRaises(PermissionError):self.service.save()
            self.assertEqual(save.call_count,5)
