"""Préparation assistée sur des fichiers synthétiques, sans exécutable ni réseau."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import modengine72 as engine


class AssistedTransactions(unittest.TestCase):
    repo = "demo/orbite"
    module = "bin/plugins/module.asi"
    settings = "bin/plugins/module.ini"

    def setUp(self):
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.base = Path(area.name)
        self.game = self.base / "jeu"
        self.game.mkdir()
        self.pc = engine.Manager(self.game, self.base / "historique", game_open=lambda: False)
        self.put(self.module, b"old")
        self.put(self.settings, b"mine")

    def put(self, rel, data):
        file = self.game / rel
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
        return file

    def snapshot(self):
        return {p.relative_to(self.game).as_posix():p.read_bytes()
                for p in self.game.rglob("*") if p.is_file()}

    def test_compare_then_recover_only_to_an_independent_copy(self):
        self.put("mods/old.dll", b"earlier")
        self.put("mods/unchanged.dll", b"same")
        before = self.snapshot()
        names = [*before, "mods/new.dll", "mods/absent.dll"]
        receipt = self.pc.prepare_assisted(self.repo, "v2", names)
        self.assertTrue(receipt["verified"])
        self.assertEqual(receipt["files"], 6)
        self.assertEqual(receipt["backedUp"], 4)
        self.assertEqual(receipt["bytes"], sum(map(len, before.values())))
        self.assertNotIn(str(self.game), json.dumps(receipt))
        self.assertNotIn(self.settings, json.dumps(receipt))
        self.assertEqual(before, self.snapshot())
        self.put(self.module, b"new")
        self.put(self.settings, b"defaults")
        self.put("mods/new.dll", b"added")
        (self.game / "mods/old.dll").unlink()
        after = self.snapshot()
        current = engine.Manager(self.game, self.pc.storage, game_open=lambda: False)
        result = current.check_assisted(json.loads(json.dumps(receipt)))
        self.assertTrue(result["verified"])
        self.assertEqual([result[k] for k in ("unchanged","changed","added","missing","absent")], [1,2,1,1,1])
        self.assertEqual([v["path"] for v in result["details"] if v["personal"]], [self.settings])
        restored = current.restore_assisted(receipt, approved=result["consent"])
        self.assertTrue(restored["verified"])
        folder = Path(restored["folder"])
        self.assertTrue(folder.is_relative_to(self.pc.home))
        self.assertEqual(before, {p.relative_to(folder).as_posix():p.read_bytes()
                                  for p in folder.rglob("*") if p.is_file()})
        self.assertEqual(self.snapshot(), after)
        self.assertFalse(self.pc._load()["installed"])
        self.assertFalse(self.pc._load()["backups"])

    def test_empty_baseline_never_confirms_installation_or_grants_recovery(self):
        receipt = self.pc.prepare_assisted(self.repo, "v1", ["mods/new.dll"])
        self.assertEqual(receipt["backedUp"], 0)
        self.put("mods/new.dll", b"new")
        status = self.pc.check_assisted(receipt)
        self.assertEqual(status["added"], 1)
        self.assertIsNone(status["consent"])
        with self.assertRaises(engine.Blocked):
            self.pc.restore_assisted(receipt, approved=None)
        self.assertFalse(self.pc.status(self.repo)["verified"])

    def test_invalid_or_protected_targets_and_links(self):
        self.pc.game_files.add("mods/base.dll")
        for paths in ([], self.module, [self.module]*2, [self.settings,self.settings.upper()],
                      ["mods/base.dll"], ["bin"], ["mods"], ["mods/../other"], ["mods/test:stream"],
                      ["mods/A","mods/a/b"], [self.module + "/test"], ["outside/file.asi"]):
            with self.subTest(paths=paths), self.assertRaises(engine.Blocked):
                self.pc.prepare_assisted(self.repo, "v1", paths)
        link = self.game / "bin/plugins/duplicate.ini"
        os.link(self.game / self.settings, link)
        with self.assertRaises(engine.Blocked):
            self.pc.prepare_assisted(self.repo, "v1", [self.settings])

    def test_stale_or_altered_consent_and_different_profile(self):
        receipt = self.pc.prepare_assisted(self.repo, "v2", [self.module,self.settings])
        approval = self.pc.check_assisted(receipt)["consent"]
        self.put(self.settings, b"changed")
        with self.assertRaises(engine.Blocked):
            self.pc.restore_assisted(receipt, approved=approval)
        for changes in (dict(id="missing"),dict(tag="v3"),dict(repo="demo/else"),dict(proof="0"*64)):
            with self.assertRaises(engine.Blocked):
                self.pc.check_assisted(dict(receipt, **changes))
        other = self.base / "other"
        other.mkdir()
        with self.assertRaises(engine.Blocked):
            engine.Manager(other,self.pc.storage,game_open=lambda:False).check_assisted(receipt)
        profile = self.base / "profile"
        shutil.copytree(self.pc.storage, profile)
        with self.assertRaises(engine.Blocked):
            engine.Manager(self.game,profile,game_open=lambda:False).check_assisted(receipt)
        self.assertFalse(list(self.pc.home.glob("copie-*")))

    def test_fails_if_personal_file_changes_during_backup(self):
        stash = self.pc._stash
        def change(src, digest):
            stash(src,digest)
            self.put(self.settings, b"edited")
        with patch.object(self.pc, "_stash", side_effect=change), self.assertRaises(engine.Blocked):
            self.pc.prepare_assisted(self.repo,"v2",[self.settings])
        self.assertNotIn("assisted73", self.pc._load())
        self.assertEqual((self.game / self.settings).read_bytes(), b"edited")

    def test_backup_survives_normal_pruning_and_corruption_is_detected(self):
        receipt = self.pc.prepare_assisted(self.repo,"v2",[self.module])
        sha = engine._digest(self.game / self.module)
        self.pc._prune(self.pc._load(), [dict(files=[[self.module,sha,None]], prior={})])
        self.assertTrue(self.pc.check_assisted(receipt)["verified"])
        self.pc._blob(sha).write_bytes(b"bad")
        with self.assertRaises(engine.Blocked):
            self.pc.check_assisted(receipt)
        with self.assertRaises(engine.Blocked):
            self.pc.restore_assisted(receipt,approved="tampered")
        self.assertEqual((self.game / self.module).read_bytes(), b"old")

    def test_unknown_game_status_blocks_before_writes(self):
        self.pc.game_open = lambda: None
        with self.assertRaises(engine.Blocked):
            self.pc.prepare_assisted(self.repo,"v2",[self.module])
        self.assertFalse(self.pc.home.exists())
