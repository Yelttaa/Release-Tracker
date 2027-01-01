from pathlib import Path
import hashlib
import io
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import uuid
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import windows


def makezip(name="paquet/data.txt"):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr(name, "Données fictives")
    return buf.getvalue()


class Response(io.BytesIO):
    def __init__(self, data, status=200, span=None):
        super().__init__(data)
        self.status = status
        self.headers = {"Content-Range": span}


class Transport:
    def __init__(self, data):
        self.data = data
        self.digest = "sha256:" + hashlib.sha256(data).hexdigest()
        self.requests = []
        self.failure = None

    def resolve(self, cmd):
        return "fixture", self.digest

    def stream(self, url, offset=0):
        self.requests.append(offset)
        if self.failure:
            if not offset:
                return Response(self.data[:19])
            end = len(self.data)
            if self.failure == "wrong":
                return Response(self.data[offset:], 206, f"bytes 0-{end-1}/{end}")
            if self.failure == "reset":
                return Response(self.data)
            return Response(self.data[offset:], 206, f"bytes {offset}-{end-1}/{end}")
        return Response(self.data)


class WindowsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.api = Transport(makezip())
        self.allowed = [{"repo": "demo/atlas"}]
        self.agent = self.create()
        self.cmd = dict(repo="demo/atlas", tag="v1", kind="download", release="gh-123",
                        id=str(uuid.uuid4()), expires=(time.time()+300)*1000,
                        total=len(self.api.data), file="download.zip", asset=12)

    def create(self):
        agent = windows.Agent(self.root, self.api, self.allowed)
        self.addCleanup(agent.db.close)
        return agent

    def start(self):
        self.agent.accept(self.cmd)
        job = self.agent.jobs[self.cmd["id"]]
        self.agent.update(job, state="running")
        with patch("transfer7.time.sleep"):
            self.agent.run_job(job)
        return job

    def test_failed_sql_commit_never_reports_success(self):
        self.agent.accept(self.cmd)
        job=self.agent.jobs[self.cmd["id"]]
        self.agent.dirty.clear()
        before=dict(job)
        self.agent.db.execute("CREATE TRIGGER refuse BEFORE UPDATE ON operations BEGIN SELECT RAISE(ABORT,'test'); END")
        with self.assertRaises(windows.sqlite3.Error):
            self.agent.update(job,state="done",verified=True,completedAt=1)
        self.assertEqual(job,before)
        self.assertFalse(self.agent.dirty)

    def test_short_retention_survives_failed_open_late_open_and_restart(self):
        import cleanup72
        self.agent.can_open=True
        self.cmd.update(requestedAt=10,downloads73={"cleanupHours":0.25})
        with patch("windows.os.startfile",create=True,side_effect=OSError):
            job=self.start()
        self.assertTrue(job["verified"] and job["extracted"])
        self.assertEqual(cleanup72.deadline(job,0.25),job["completedAt"]+900000)
        folder=dict(self.cmd,kind="folder",target=job["id"],id=str(uuid.uuid4()))
        after=job["completedAt"]+50000
        with patch("windows.os.startfile",create=True),patch("windows.time.time",return_value=after/1000):
            self.assertTrue(self.agent.accept(folder))
        self.assertEqual(cleanup72.deadline(job,0.25),job["completedAt"]+900000)
        resumed=self.create()
        saved=resumed.jobs[job["id"]]
        self.assertGreaterEqual(saved["completedAt"],saved["receivedAt736"])
        self.assertNotIn("entries736",saved)
        import json
        entries=json.loads(resumed.db.execute("SELECT entries FROM contents736 WHERE id=?",(saved["id"],)).fetchone()[0])
        self.assertEqual(windows.archive.manifest(entries),saved["proof"])
        self.assertEqual(cleanup72.deadline(saved,0.25),job["completedAt"]+900000)
        with patch("windows.time.time",return_value=after/1000+60):
            resumed.opened(saved)
        self.assertEqual(cleanup72.deadline(saved,0.25),job["completedAt"]+900000)

    def test_quarter_hour_automatic_open_after_extraction(self):
        import cleanup72
        self.agent.can_open=True
        self.cmd["downloads73"]={"cleanupHours":0.25}
        def verify_before_open(path):
            job=self.agent.jobs[self.cmd["id"]]
            self.assertTrue(job["extracted"] and job["verified"])
            self.assertEqual(cleanup72.deadline(job,0.25),job["completedAt"]+900000)
        with patch("windows.os.startfile",create=True,side_effect=verify_before_open) as opener:
            job=self.start()
        opener.assert_called_once()
        self.assertGreaterEqual(job["openedAt733"],job["completedAt"])
        self.assertEqual(cleanup72.deadline(job,0.25),job["completedAt"]+900000)

    def test_archive_failure_still_opens_successful_download(self):
        self.agent.can_open=True
        self.agent.settings["keep_versions"]=False
        with patch.object(self.agent,"archive_previous",side_effect=OSError) as move, patch("windows.os.startfile",create=True) as launch:
            job=self.start()
            move.assert_called_once()
            launch.assert_called_once_with(str(self.agent.folder(job)))
            self.assertEqual(job["state"],"done")

    def test_zip_only_checked_and_reopened(self):
        self.cmd.update(zipOnly=True)
        self.agent.can_open=True
        with patch("windows.os.startfile",create=True) as launch:
            j=self.start()
            directory=self.agent.folder(j)
            launch.assert_called_once_with(str(directory))
        self.assertTrue(directory.is_dir())
        self.assertFalse(j["removed"] or j["extracted"])
        self.assertEqual(j["state"],"done")
        self.assertTrue(j["verified"])
        path=directory / "download.zip"
        self.assertEqual(path.read_bytes(),self.api.data)
        new=self.create()
        new.can_open=True
        self.assertEqual(new.checked_destination(new.jobs[j["id"]]),str(path.parent))
        path.write_bytes(b"remplacement")
        with self.assertRaises(ValueError):new.checked_destination(j)

    def test_completion_wakes_relay_only_after_commit(self):
        import unified71
        from threading import Event
        wake=Event()
        client=unified71.Client(self.agent,wake)
        self.assertFalse(wake.is_set())
        job=self.start()
        self.assertTrue(wake.is_set())
        self.assertEqual(self.create().jobs[job["id"]]["state"],"done")
        self.assertFalse(client.pending)

    def test_remote_request_cannot_write_into_game_or_change_local_preferences(self):
        self.cmd.update(install72={"autoInstall":True},installAfter=True,
                        downloads73={"deleteZip":True},openFolder=True)
        self.agent.settings["archive71"]={"demo/atlas":{"open":False,"keepZip":True}}
        self.agent.can_open=True
        with patch("windows.os.startfile",create=True) as launch:
            job=self.start()
        self.assertNotIn("install72",job["command"])
        self.assertNotIn("installAfter",job["command"])
        self.assertTrue((self.agent.folder(job)/"paquet/data.txt").is_file())
        self.assertFalse(job["removed"])
        launch.assert_not_called()
        self.assertTrue((self.root/"files/atlas - v1.zip").is_file())

    def test_zip_only_block_unsafe(self):
        self.cmd.update(zipOnly=True)
        self.api=Transport(makezip("../sortie"))
        self.agent.api=self.api
        self.cmd["total"]=len(self.api.data)
        self.assertEqual(self.start()["state"],"error")

    def test_move_only_older_verified_output(self):
        self.agent.settings["keep_versions"]=False
        first=self.start()
        self.agent.update(first,completedAt=1)
        self.cmd=dict(self.cmd,release="gh-2",tag="v2",id=str(uuid.uuid4()))
        second=self.start()
        self.assertTrue(self.agent.valid_folder(second))
        self.assertEqual(self.agent.folder(second).name,"atlas - v2")
        self.assertEqual(self.agent.folder(first).parent.name,"_Archives")
        self.assertTrue(self.agent.valid_folder(first))
        self.assertTrue(self.create().valid_folder(first))

    def test_direct_companion_never_joins_a_730_directory(self):
        self.cmd.update(file="module.asi",managed731=True)
        first=self.start()
        self.assertEqual(first["state"],"done")
        previous=self.agent.folder(first)
        del first["managed731"]  # Simule un reçu local préalable au correctif.
        self.cmd.update(id=str(uuid.uuid4()),file="options.ini",asset=13)
        second=self.start()
        self.assertEqual(second["state"],"done")
        self.assertNotEqual(self.agent.folder(second),previous)
        self.assertEqual([p.name for p in previous.iterdir()],["module.asi"])

    def test_associated_or_changed_folder_stays(self):
        self.agent.settings["keep_versions"]=False
        first=self.start()
        self.agent.update(first,completedAt=1)
        path=self.agent.folder(first)
        self.agent.settings["installations"]={"demo/atlas":str(path)}
        self.cmd=dict(self.cmd,release="gh-2",tag="v2",id=str(uuid.uuid4()))
        self.start()
        self.assertTrue(path.is_dir())
        self.agent.settings["installations"].clear()
        (path/"ajout.txt").write_text("personnel")
        self.cmd=dict(self.cmd,release="gh-3",tag="v3",id=str(uuid.uuid4()))
        self.start()
        self.assertTrue((path/"ajout.txt").exists())

    def test_never_relocate_legacy_or_protected_outputs(self):
        self.agent.settings["keep_versions"]=False
        first=self.start()
        path=self.agent.folder(first)
        self.agent.update(first,completedAt=1)
        candidate=dict(first,command=dict(self.cmd,tag="v2"),completedAt=10)
        self.assertIs(first.pop("managed731"),True)
        self.agent.archive_previous(candidate)
        self.assertTrue(path.is_dir())
        first["managed731"]=True
        first.pop("tracked73")
        self.agent.archive_previous(candidate)
        self.assertTrue(path.is_dir())
        first["tracked73"]=True
        self.agent.protected_paths73=[str(path)]
        self.agent.archive_previous(candidate)
        self.assertTrue(path.is_dir())
        self.agent.protected_paths73=[]
        self.cmd=dict(self.cmd,release="gh-2",tag="v2",id=str(uuid.uuid4()),keepOldExplicit=True)
        self.assertEqual(self.start()["state"],"done")
        self.assertTrue(path.is_dir())

    def test_after_success_archiving_error_cannot_undo_the_result(self):
        self.agent.settings["keep_versions"]=False
        with patch.object(self.agent,"archive_previous",side_effect=OSError("indisponible")):
            job=self.start()
        self.assertTrue(job["verified"])
        self.assertEqual(job["state"],"done")

    def test_private_open_lock_supersedes_remote_and_local_overrides(self):
        self.agent.can_open=True
        self.agent.settings.update(open_folder=False,archive71={"demo/atlas":{"open":True}})
        self.cmd.update(openFolder=True)
        with patch("windows.os.startfile",create=True) as launch:
            self.assertEqual(self.start()["state"],"done")
        launch.assert_not_called()

    def test_disconnect_resume_verified_boundary(self):
        self.api.failure = "break"
        job = self.start()
        self.assertEqual(self.api.requests, [0, 19])
        self.assertEqual(job["state"], "done")
        self.assertTrue(job["removed"] and self.agent.valid_folder(job))
        self.assertTrue((self.agent.folder(job)/"paquet/data.txt").is_file())
        self.assertEqual(list(self.root.rglob("*.zip")), [])

    def test_missing_digest_no_partial_merge(self):
        self.api.failure = "break"
        self.api.digest = None
        self.assertEqual(self.start()["state"], "error")
        self.assertEqual(self.api.requests, [0])
        self.assertEqual(next(self.root.rglob("*.zip")).stat().st_size, 19)

    def test_wrong_range(self):
        self.api.failure = "wrong"
        self.assert_failed()

    def test_server_ignores_range(self):
        self.api.failure = "reset"
        self.assert_failed()

    def test_corrupt(self):
        self.api.data = b"x"*len(self.api.data)
        self.api.digest = None
        self.assert_failed()

    def test_hash_mismatch(self):
        self.api.digest = "sha256:"+"0"*64
        self.assert_failed()

    def test_outside_destination(self):
        self.api = self.agent.api = Transport(makezip("../outside.txt"))
        self.cmd["total"] = len(self.api.data)
        self.assert_failed()
        self.assertFalse(list(self.root.rglob("outside.txt")))

    def test_space_unavailable(self):
        with patch.object(windows.archive, "free_space", side_effect=ValueError):
            self.assertEqual(self.start()["state"], "error")
        self.assertEqual(self.api.requests, [])

    def test_occupied_destination(self):
        self.agent.accept(self.cmd)
        folder = self.agent.folder(self.agent.jobs[self.cmd["id"]])
        folder.mkdir(parents=True)
        other = folder / "data.txt"
        other.write_text("origine")
        self.assertEqual(self.start()["state"], "error")
        self.assertEqual(other.read_text(), "origine")
        self.assertFalse(self.api.requests)

    def test_restart_explicit_retry(self):
        self.agent.accept(self.cmd)
        job = self.agent.jobs[self.cmd["id"]]
        self.agent.update(job, state="running")
        self.agent.db.close()
        self.agent = self.create()
        job = self.agent.jobs[self.cmd["id"]]
        self.assertEqual(job["state"], "error")
        retry = dict(self.cmd, id=str(uuid.uuid4()), target=job["id"], kind="retry")
        self.assertTrue(self.agent.accept(retry))
        self.assertTrue(self.agent.accept(retry))
        self.assertEqual(self.start()["state"], "done")
        self.assertEqual(self.api.requests, [0])

    def test_reject_unauthorized_and_expired(self):
        for cmd in (dict(self.cmd,repo="demo/autre"),dict(self.cmd, expires=0),dict(self.cmd,file="../test.zip")):
            with self.assertRaises(ValueError):
                self.agent.accept(cmd)
        self.assertEqual(self.agent.jobs, {})

    def test_confirmed_folder_must_match_local_source_and_release(self):
        job = self.start()
        self.assertEqual(job["state"], "done")
        cmd = dict(self.cmd, id=str(uuid.uuid4()), kind="folder", target=job["id"])
        self.agent.can_open = True
        self.agent.approved["demo/autre"] = {"repo": "demo/autre"}
        with patch.object(windows.os, "startfile", create=True) as launch:
            for changed in (dict(cmd, repo="demo/autre"), dict(cmd, release="gh-999")):
                with self.assertRaises(ValueError):
                    self.agent.accept(changed)
            launch.assert_not_called()
            self.assertTrue(self.agent.accept(cmd))
            self.assertTrue(self.agent.accept(cmd))
            launch.assert_called_once_with(str(self.agent.folder(job)))

    def test_changed_folder_is_never_opened(self):
        job = self.start()
        self.agent.can_open = True
        (self.agent.folder(job) / "ajout.txt").write_text("après vérification", encoding="utf-8")
        with patch.object(windows.os, "startfile", create=True) as launch:
            with self.assertRaises(ValueError):
                self.agent.accept(dict(self.cmd, id=str(uuid.uuid4()), kind="folder", target=job["id"]))
            launch.assert_not_called()

    def test_auto_open_once_after_persisted_success(self):
        self.agent.can_open = True
        def opened(destination):
            job = self.agent.jobs[self.cmd["id"]]
            self.assertEqual(job["state"], "done")
            self.assertTrue(job["verified"] and job["extracted"] and job["removed"])
            self.assertTrue(Path(destination).is_dir())
            self.assertFalse(list(self.root.rglob("*.zip")))
        with patch.object(windows.os, "startfile", create=True, side_effect=opened) as launch:
            job = self.start()
            self.assertEqual(job["state"], "done")
            self.assertTrue(self.agent.accept(self.cmd))
            restarted = windows.Agent(self.root, self.api, self.allowed, can_open=True)
            self.addCleanup(restarted.db.close)
            self.assertTrue(restarted.accept(self.cmd))
            launch.assert_called_once_with(str(self.agent.folder(job)))

    def test_disabled_open(self):
        with patch.object(windows.os, "startfile", create=True) as launch:
            self.assertEqual(self.start()["state"], "done")
            launch.assert_not_called()

    def test_invalid_archive_never_opens(self):
        self.agent.can_open = True
        self.api.digest = "sha256:" + "0"*64
        with patch.object(windows.os, "startfile", create=True) as launch:
            self.assert_failed()
            launch.assert_not_called()

    def test_explorer_unavailable_keeps_completed_state(self):
        self.agent.can_open = True
        with patch.object(windows.os, "startfile", create=True, side_effect=OSError) as launch:
            job = self.start()
            self.assertEqual(job["state"], "done")
            self.assertTrue(self.agent.valid_folder(job))
            launch.assert_called_once()

    def test_title_and_zip_match_canonical_repository_and_version(self):
        self.agent.delete = False
        self.api.resolve = lambda cmd: ("https://github.com/demo/Atlas/releases/download/v1/download.zip", self.api.digest)
        self.agent.can_open = True
        with patch.object(windows.os, "startfile", create=True) as launch:
            job = self.start()
            directory = self.root / "files" / "Atlas - v1"
            self.assertEqual(self.agent.folder(job), directory)
            self.assertTrue(directory.is_dir())
            self.assertEqual((self.root / "files" / "Atlas - v1.zip").read_bytes(), self.api.data)
            self.assertEqual(job["command"]["file"], "download.zip")
            launch.assert_called_once_with(str(directory))
        self.agent.db.close()
        self.agent = self.create()
        self.assertTrue(self.agent.valid_folder(self.agent.jobs[job["id"]]))

    def test_conflicting_titles_are_kept_intact(self):
        parent = self.root / "files"
        parent.mkdir()
        (parent/"atlas - v1").mkdir()
        other = parent/"atlas - v1 (2).zip"
        other.write_bytes(b"existing")
        job = self.start()
        self.assertEqual(self.agent.folder(job).name, "atlas - v1 (3)")
        self.assertTrue(self.agent.valid_folder(job))
        self.assertEqual(other.read_bytes(), b"existing")

    def test_old_transfer_uses_unchanged_folder(self):
        job = dict(id=self.cmd["id"], command=self.cmd)
        self.assertEqual(self.agent.folder(job), self.root / "files" / job["id"] / "contenu")

    def test_suspicious_version_cannot_change_target_directory(self):
        for tag in ("../escape", ".", "..", "a:b", "a\\\\b", "a\u202eb"):
            with self.assertRaises(ValueError):
                self.agent.accept(dict(self.cmd, tag=tag))
        self.assertEqual(self.agent.jobs,{})

    def test_new_attempt_keeps_interrupted_zip(self):
        self.api.failure = "wrong"
        job = self.start()
        partial = self.root / "files" / "atlas - v1.zip"
        self.assertEqual(partial.stat().st_size,19)
        self.api.failure = None
        retry = dict(self.cmd, id=str(uuid.uuid4()), target=job["id"], kind="retry")
        self.assertTrue(self.agent.accept(retry))
        self.assertEqual(self.start()["state"],"done")
        self.assertEqual(self.agent.folder(job).name, "atlas - v1 (2)")
        self.assertEqual(partial.stat().st_size,19)

    def test_exact_tag_repeat_path_and_archive_policy(self):
        self.cmd.update(tag="v2.3.4-beta1",keepZip=True)
        a=self.start()
        self.assertTrue(a["completedAt"]>0)
        self.assertEqual(Path(a["extractedPath"]).name,"atlas - v2.3.4-beta1")
        self.assertTrue(Path(a["extractedPath"]+".zip").exists())
        self.cmd.update(id=str(uuid.uuid4()),keepZip=False)
        with self.assertRaises(ValueError):self.agent.accept(self.cmd)
        self.cmd["repeat"]=True
        b=self.start()
        self.assertEqual(Path(b["extractedPath"]).name,"atlas - v2.3.4-beta1 (2)")
        self.assertTrue(self.agent.valid_folder(a))
        self.assertTrue(self.agent.valid_folder(b))
        self.assertTrue(b["removed"])

    def test_private_folder_never_in_reports(self):
        self.start()
        self.agent.sync_at=time.monotonic()+60
        sent={}
        def send(**params):
            sent.update(params)
            return {}
        self.api.send=send
        self.agent.poll()
        self.assertNotIn("extractedPath",sent["reports"][0])
        self.assertIn("completedAt",sent["reports"][0])
        self.assertNotIn("proof",sent["reports"][0])
        self.assertNotIn("command",sent["reports"][0])
        self.assertNotIn(str(self.root),str(sent))

    def test_long_pre_release_keeps_its_exact_suffix(self):
        tag="v12.34.56-"+"preview."*9+"rc.4"
        cmd=dict(self.cmd,repo="demo/"+"x"*92,tag=tag)
        name=self.agent.title(dict(command=cmd,naming=71))
        self.assertTrue(name.endswith(" - "+tag))
        self.assertLessEqual(len(name),140)

    def test_custom_path_only_from_pc_and_no_leak_after_restart(self):
        target=self.root/"custom"/"ReleaseTracker"
        target.parent.mkdir()
        # Un emplacement distinct du profil est nécessaire.
        separate=tempfile.TemporaryDirectory()
        self.addCleanup(separate.cleanup)
        target=Path(separate.name)/"ReleaseTracker"
        settings={"locations71":{"sample":str(target)},"selected71":{"demo/atlas":"sample"},
                  "archive71":{"demo/atlas":{"open":False,"keepZip":True}}}
        self.agent.settings=settings
        self.agent.can_open=True
        with patch.object(self.agent,"show_completed") as opened:
            job=self.start()
            opened.assert_not_called()
        self.assertEqual(self.agent.folder(job).parent,target)
        self.assertFalse(job["removed"])
        keep=self.agent.folder(job)
        settings["selected71"].clear()
        self.assertEqual(self.agent.folder(job),keep)
        self.assertTrue(self.agent.valid_folder(job))
        settings["installations"]={"demo/atlas":str(target)}
        with self.assertRaises(ValueError):self.agent.download_root("sample")

    def test_legacy_protected_roots_block_custom_destinations_before_any_write(self):
        separate=tempfile.TemporaryDirectory()
        self.addCleanup(separate.cleanup)
        target=Path(separate.name)/"ReleaseTracker"
        self.agent.settings.update(locations71={"x":str(target)},selected71={"demo/atlas":"x"})
        for protected in (target.parent,target,target/"reserve"):
            self.agent.protected_paths73=[str(protected)]
            with self.assertRaises(ValueError):self.agent.accept(self.cmd)
            self.assertFalse(target.exists())
        self.assertEqual(self.api.requests,[])

    def test_wait_for_exclusions_before_writing(self):
        (self.root/"retention73.dpapi").write_bytes(b"test")
        j=self.start()
        self.assertEqual(j["state"],"error")
        self.assertFalse(self.agent.folder(j).exists())
        self.assertEqual(self.api.requests,[])

    def test_network_cannot_choose_the_windows_folder(self):
        self.cmd.update(location71="sample",extractedPath="outside")
        job=self.start()
        self.assertEqual(self.agent.folder(job).parent,self.root/"files")

    def assert_failed(self):
        job = self.start()
        self.assertEqual(job["state"], "error")
        self.assertFalse(self.agent.folder(job).exists())
        self.assertEqual(len(list(self.root.rglob("*.zip"))), 1)
