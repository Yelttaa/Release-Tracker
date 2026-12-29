"""Transactions sur données synthétiques, sans réseau ni chargement de code."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import inventory72 as inventory
import modengine72 as engine
import modguide72 as guide


class Rehearsal(unittest.TestCase):
    repo = "demo/atelier"

    def setUp(self):
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        base = Path(area.name)
        self.game = base / "game"
        self.game.mkdir()
        self.source = base / "archive"
        self.source.mkdir()
        self.pc = engine.Manager(self.game, base / "journal", game_open=lambda: False)

    def write(self, name, data=b"example", *, parent=None):
        path = (parent or self.source) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def build(self, version="v1", repo=None, source=None):
        root = source or self.source
        doc = dict(docs={"README.md":"Copy the plugin into bin/plugins."},
                   release="", complete=True, files=["example.zip"])
        info = guide.analyze(doc, guide.entries(root), repo_type="mod", smart=True)
        plan = self.pc.plan(repo or self.repo, version, root, info["proposedRules"],
                            proof=engine._scan(root)[2], ignored_installers=info["ignoredInstallers"],
                            guide=info["guideHash"])
        return plan, info

    def install(self, version="v1", repo=None, source=None):
        plan, info = self.build(version, repo, source)
        return self.pc.install(plan, approved=plan["signature"], autonomous=info)

    def test_initial_copy_is_independent_and_recovery_required(self):
        payload = self.write("module.asi")
        plan, info = self.build()
        original = engine.Manager._replace
        operations = []

        def guarded(trial, *args):
            self.assertNotEqual(trial.root, self.game)
            self.assertFalse(trial.storage.is_relative_to(self.pc.storage))
            if args[3]:
                self.assertFalse(args[3].is_relative_to(self.source))
            operations.append(args[2])
            return original(trial, *args)

        with patch.object(engine.Manager, "_replace", guarded):
            result = self.pc.rehearse(plan)
        for key in ("initial", "verified", "restored", "backupVerified"):
            self.assertIs(result[key], True)
        self.assertEqual(operations, [engine._digest(payload), None])
        self.assertNotEqual(result["before"], result["after"])
        self.assertFalse(list(self.game.iterdir()))
        self.assertFalse(self.pc.storage.exists())
        self.assertNotIn(str(self.game), json.dumps(result))
        with patch.object(engine.Manager, "recover", return_value=False):
            with self.assertRaises(engine.Blocked):
                self.pc.install(plan, approved=plan["signature"], autonomous=info)
        self.assertFalse(list(self.game.iterdir()))
        self.assertFalse(self.pc._load()["installed"])

    def test_final_preflight_checks_after_rehearsal_and_before_commit(self):
        plugin = self.write("module.asi", b"tested")
        plan, info = self.build()
        for outcome in (False, None, "yes", 1):
            with patch.object(self.pc, "rehearse", wraps=self.pc.rehearse) as rehearsal:
                def check():
                    rehearsal.assert_called_once()
                    self.assertFalse(list(self.game.iterdir()))
                    return outcome
                with self.assertRaises(engine.Blocked) as blocked:
                    self.pc.install(plan, approved=plan["signature"], autonomous=info, preflight=check)
                self.assertEqual(blocked.exception.code, "changed")
                self.assertFalse(self.pc._load()["installed"])
        def mutate():
            plugin.write_bytes(b"changed")
            return True
        with self.assertRaises(engine.Blocked):
            self.pc.install(plan, approved=plan["signature"], autonomous=info, preflight=mutate)
        self.assertFalse(list(self.game.iterdir()))
        plugin.write_bytes(b"tested")
        result = self.pc.install(plan, approved=plan["signature"], autonomous=info, preflight=lambda: True)
        self.assertTrue(result["verified"])

    def test_replacement_backup_restoration_and_personal_data(self):
        self.write("module.asi", b"one")
        self.write("options.ini", b"template")
        personal = self.write("bin/plugins/options.ini", b"mine", parent=self.game)
        first = self.install()
        self.assertTrue(first["rehearsal"]["initial"])
        personal_sha = self.pc._load()["installed"][self.repo]["protected73"]["bin/plugins/options.ini"]
        self.assertEqual(self.pc._blob(personal_sha).read_bytes(), b"mine")
        path = self.game / "bin/plugins/module.asi"
        self.write("module.asi", b"two")
        self.write("options.ini", b"new template")
        plan, info = self.build("v2")
        state = self.pc._load()
        receipt = self.pc.rehearse(plan)
        self.assertEqual(receipt["preserved"], 1)
        self.assertEqual(self.pc._load(), state)
        self.assertEqual(path.read_bytes(), b"one")
        self.assertEqual(personal.read_bytes(), b"mine")
        with patch.object(engine.Manager, "restore", side_effect=engine.Blocked("backup","test")):
            with self.assertRaises(engine.Blocked):
                self.pc.install(plan, approved=plan["signature"], autonomous=info)
        self.assertEqual(self.pc._load(), state)
        self.assertEqual(path.read_bytes(), b"one")
        second = self.install("v2")
        self.assertEqual(second["rehearsal"], receipt)
        self.assertEqual(path.read_bytes(), b"two")
        self.assertEqual(personal.read_bytes(), b"mine")
        self.assertTrue(self.pc.restore(self.repo)["verified"])
        self.assertEqual(path.read_bytes(), b"one")
        self.assertEqual(personal.read_bytes(), b"mine")

    def test_compatibility_and_source_rechecked_before_writes(self):
        payload = self.write("module.asi")
        plan, info = self.build()
        receipt = self.pc.rehearse(plan)
        wrong = dict(info, dependencies=["unknown"])
        with self.assertRaises(engine.Blocked):
            self.pc.install(plan, approved=plan["signature"], autonomous=wrong)

        def mutate(_):
            payload.write_bytes(b"changed")
            return receipt

        with patch.object(self.pc, "rehearse", side_effect=mutate):
            with self.assertRaises(engine.Blocked):
                self.pc.install(plan, approved=plan["signature"], autonomous=info)
        self.assertFalse(list(self.game.iterdir()))

    def test_identical_library_is_not_rewritten_or_removed(self):
        second = self.source.parent / "second"
        repo = "demo/second"
        self.write("one.asi")
        self.write("common.dll", b"common")
        self.install()
        library = self.game / "bin/plugins/common.dll"
        stamp = engine._stamp(library)
        self.write("two.asi", parent=second)
        self.write("common.dll", b"common", parent=second)
        received = self.install(repo=repo, source=second)
        self.assertEqual(received["rehearsal"]["shared"], 1)
        self.assertEqual(stamp, engine._stamp(library))
        self.write("two.asi", b"updated", parent=second)
        self.assertTrue(self.install("v2", repo, second)["verified"])
        self.assertTrue(self.pc.restore(repo)["verified"])
        self.assertEqual(stamp, engine._stamp(library))
        self.write("common.dll", b"incompatible")
        plan, info = self.build("v3")
        self.assertTrue(plan["conflicts"])
        with self.assertRaises(engine.Blocked):
            self.pc.install(plan, approved=plan["signature"], autonomous=info)
        self.assertEqual(stamp, engine._stamp(library))
        self.assertEqual(library.read_bytes(), b"common")

    def test_common_library_proven_before_first_adoption_is_read_only(self):
        library = self.write("bin/plugins/common.dll", b"shared", parent=self.game)
        stamp = engine._stamp(library)
        refs = []
        for module in ("one", "two"):
            src = self.source / module
            self.write("plugins/common.dll", b"shared", parent=src)
            self.write("plugins/" + module + ".asi", parent=src)
            refs.append(dict(repo="demo/" + module, tag="v1", source=str(src),
                             proof=engine._scan(src)[2]))
        report = inventory.scan(self.pc, refs)
        self.assertFalse(inventory.certain(report))
        self.assertTrue(report["files"][0]["compatibleShared"])
        first = self.install(repo=refs[0]["repo"], source=self.source / "one")
        self.assertEqual(first["rehearsal"]["shared"], 1)
        self.assertEqual(engine._stamp(library), stamp)
        self.write("plugins/common.dll", b"changed", parent=self.source / "two")
        with self.assertRaises(engine.Blocked):
            self.install(repo=refs[1]["repo"], source=self.source / "two")
        self.assertEqual(engine._stamp(library), stamp)

    def test_adoption_two_owners_byte_identical_then_unrelated_update(self):
        refs = []
        for module in ("one", "two"):
            root = self.source / module
            for name in (module + ".asi", "common.dll"):
                self.write("plugins/" + name, name.encode(), parent=root)
                self.write("bin/plugins/" + name, name.encode(), parent=self.game)
            refs.append(dict(repo="demo/"+module, tag="v1", source=str(root), proof=engine._scan(root)[2]))
        report = inventory.scan(self.pc, refs, full=True)
        expected = ["demo/one", "demo/two"]
        self.assertEqual(inventory.certain(report), expected)
        inventory.adopt(self.pc, report, expected, autonomous=True)
        report = inventory.scan(self.pc, [])
        common = next(f for f in report["files"] if f["name"] == "common.dll")
        self.assertEqual(common["owners"], expected)
        self.assertTrue(common["compatibleShared"])
        self.assertTrue(all(match["state"] == "verified" for match in report["matches"].values()))
        self.write("plugins/one.asi", b"updated", parent=self.source/"one")
        self.assertTrue(self.install("v2",expected[0],self.source/"one")["verified"])
        self.assertTrue(self.pc.verify(expected[1])["verified"])
        self.assertTrue(self.pc.restore(expected[0])["verified"])

    def test_only_exact_source_exclusions_with_guide_hash_allow_adoption(self):
        self.write("plugins/unit.asi")
        self.write("bin/plugins/unit.asi", parent=self.game)
        route = dict(source="plugins", destination="bin/plugins")
        extra = ["src/code.cpp", "src/header.H", "src/library.def", "notice.txt"]
        for name in extra:
            self.write(name)
        exclusions = [dict(source=name, exclude=True) for name in extra]
        ref = dict(repo=self.repo, tag="v1", source=str(self.source), proof=engine._scan(self.source)[2],
                   rules=[route, *exclusions], ignoredInstallers=[], guide="b"*64)
        def certain(**changes):
            return inventory.certain(inventory.scan(self.pc, [dict(ref, **changes)]))
        self.assertEqual(certain(), [self.repo])
        self.assertFalse(certain(guide=True))
        self.assertFalse(certain(guide="partial"))
        self.assertFalse(certain(rules=[route, dict(source="src", exclude=True)]))
        self.assertFalse(certain(rules=[route, *exclusions[1:]]))
        self.assertFalse(certain(rules=[*ref["rules"], dict(source=extra[0], destination="mods")]))
        for component in ("extra.dll", "addon.asi", "embedded.zip"):
            synthetic = self.write(component)
            self.assertFalse(certain(proof=engine._scan(self.source)[2],
                                     rules=[*ref["rules"], dict(source=component,exclude=True)]))
            synthetic.unlink()

    def test_config_ignored_only_explicitly_excluded_installer_is_ignored(self):
        self.write("plugins/unit.asi")
        self.write("plugins/profile.ini")
        self.write("setup.cmd", b"never execute")
        self.write("bin/plugins/unit.asi", parent=self.game)
        custom = self.write("bin/plugins/profile.ini", b"custom", parent=self.game)
        ref = dict(repo=self.repo, tag="v1", source=str(self.source), proof=engine._scan(self.source)[2],
                   rules=[dict(source="plugins", destination="bin/plugins"), dict(source="setup.cmd",exclude=True)])
        self.assertFalse(inventory.certain(inventory.scan(self.pc,[ref])))
        approved = dict(ref,guide="a"*64)
        self.assertFalse(inventory.certain(inventory.scan(self.pc,[dict(approved,ignoredInstallers=[])])))
        current = inventory.scan(self.pc,[approved])
        self.assertEqual(inventory.certain(current), [self.repo])
        inventory.adopt(self.pc,current,[self.repo],autonomous=True)
        self.assertEqual(custom.read_bytes(), b"custom")
        self.assertNotIn("bin/plugins/profile.ini", self.pc._load()["installed"][self.repo]["owned"])
