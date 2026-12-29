"""Dossiers jetables, jamais de profil de navigateur ni d'exécution."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import extensions72 as ext
import modengine72 as engine


class PowerLoss(BaseException):
    pass


class ExtensionTests(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.base = Path(area.name)
        self.source = self.base / "version"
        self.code = self.source / "emballage" / "distribution"
        self.code.mkdir(parents=True)
        self.target = self.base / "permanent"
        self.store = self.base / "secours"
        self.repo = "demo/zenith"
        self.package(1)

    def package(self, n, **overrides):
        data = dict(name="Zénith", version=f"{n}.0", manifest_version=3, permissions=["storage"],
                    optional_permissions=["tabs"], host_permissions=["https://a.example/*"])
        data.update(overrides)
        (self.code / "manifest.json").write_text(json.dumps(data))
        (self.code / "main.js").write_bytes(f"test {n}".encode())
        (self.code / "options.json").write_text(json.dumps(dict(cfg=n)))
        (self.source / "README.md").write_text("guide")
        self.tag = f"v{n}.0"

    def plan(self, **kw):
        args = dict(repo=self.repo, tag=self.tag, source=self.source, proof=engine.az.fingerprint(self.source),
                    destination=self.target, storage=self.store)
        return ext.plan(**(args | kw))

    def apply(self, **kw):
        p = self.plan(**kw)
        return ext.install(p, approved=p["signature"])

    def verify(self):
        return ext.verify(self.repo, self.target, self.store)

    def test_find_root_and_update_are_explicit(self):
        self.assertEqual(ext.inspect(self.source)["root"], str(self.code))
        first = self.plan()
        self.assertEqual(first["version"], "1.0")
        self.assertEqual(first["sourceRoot"], str(self.code))
        self.assertFalse(self.target.exists())
        with self.assertRaises(engine.Blocked):
            ext.install(first, approved=None)
        self.assertFalse(self.target.exists())
        result = ext.install(first, approved=first["signature"])
        self.assertTrue(result["verified"] and result["reload"])
        self.assertFalse((self.target / "README.md").exists())
        self.assertTrue((self.target / "main.js").exists())
        (self.target / "options.json").write_text('{"cfg":99}')
        self.package(2, permissions=["storage", "tabs", "bookmarks"],
                     host_permissions=["https://b.example/*"],
                     content_scripts=[dict(matches=["https://c.example/*"], js=["main.js"])],
                     optional_host_permissions=["https://d.example/*"])
        changed = self.plan()
        self.assertEqual(changed["addedPermissions"], ["bookmarks", "tabs"])
        self.assertEqual(changed["addedHosts"], ["https://b.example/*", "https://c.example/*", "https://d.example/*"])
        self.assertEqual(changed["removedHosts"], ["https://a.example/*"])
        with self.assertRaises(engine.Blocked):
            ext.install(changed, approved=first["signature"])
        result = ext.install(changed, approved=changed["signature"])
        self.assertEqual(result["backups"], 1)
        self.assertEqual((self.target / "options.json").read_text(), '{"cfg":99}')
        self.assertEqual((self.target / "main.js").read_text(), "test 2")
        self.assertEqual(ext.inspect(self.target)["version"], "2.0")
        self.assertTrue(ext.restore(self.repo, self.target, self.store)["reload"])
        self.assertEqual((self.target / "options.json").read_text(), '{"cfg":99}')
        self.assertEqual((self.target / "main.js").read_text(), "test 1")
        self.assertEqual(ext.inspect(self.target)["version"], "1.0")

    def test_version_identity_and_ambiguous_manifests(self):
        with self.assertRaises(engine.Blocked):
            self.plan(tag="v2.0")
        manifest = self.code / "manifest.json"
        (self.source / "manifest.json").write_bytes(manifest.read_bytes())
        with self.assertRaises(engine.Blocked):
            self.plan()
        (self.source / "manifest.json").unlink()
        self.apply()
        self.package(2, key="autre")
        self.assertFalse(self.plan()["ready"])
        manifest.write_text('{"manifest_version":2,"version":"2.0","version":"2.0","name":"a"}')
        with self.assertRaises(engine.Blocked):
            self.plan()

    def test_manifest_v2_and_existing_installation_elsewhere(self):
        self.package(1, manifest_version=2, permissions=["https://a.example/*", "storage"], host_permissions=[])
        old = self.base / "ancien"
        self.apply(destination=old)
        self.package(2, host_permissions=["<all_urls>"])
        info = self.plan(previous=old)
        self.assertEqual(info["migrateFrom"], str(old))
        self.assertEqual(info["addedHosts"], ["<all_urls>"])
        self.apply(previous=old)
        self.assertEqual(ext.inspect(old)["version"], "1.0")
        self.assertEqual(ext.inspect(self.target)["version"], "2.0")

    def test_mismatch_and_unmanaged_existing_component_blocked(self):
        self.target.mkdir()
        (self.target / "main.js").write_text("non géré")
        self.assertFalse(self.plan()["ready"])
        with self.assertRaises(engine.Blocked):
            self.apply()
        self.assertEqual((self.target / "main.js").read_text(), "non géré")
        with self.assertRaises(engine.Blocked):
            self.plan(proof="0" * 64)

    def test_identical_unmanaged_component_is_not_adopted(self):
        self.target.mkdir()
        local = self.target / "main.js"
        local.write_bytes((self.code / "main.js").read_bytes())
        self.assertFalse(self.plan()["ready"])
        with self.assertRaises(engine.Blocked):
            self.apply()
        # La version suivante retire la ressource du paquet, pas du dossier de l’utilisateur.
        self.package(2)
        (self.code / "main.js").unlink()
        self.assertTrue(self.apply()["verified"])
        self.assertEqual(local.read_text(), "test 1")
        self.assertNotIn("main.js", ext._Permanent(self.target, self.store)._load()["installed"][self.repo]["owned"])

    def test_external_changes_and_tampering(self):
        self.apply()
        self.package(2)
        item = self.plan()
        item["files"].clear()
        with self.assertRaises(engine.Blocked):
            ext.install(item, approved=item["signature"])
        item = self.plan()
        (self.code / "main.js").write_text("inattendu")
        with self.assertRaises(engine.Blocked):
            ext.install(item, approved=item["signature"])
        (self.target / "manifest.json").write_text("{}")
        self.assertFalse(self.verify()["verified"])

    def test_unknown_destinations_and_redirects(self):
        with self.assertRaises(engine.Blocked):
            self.plan(forbidden=[self.target])
        for path in (self.source / "autre", self.base / "User Data" / "X", self.store / "X"):
            with self.assertRaises(engine.Blocked):
                self.plan(destination=path)
        self.target.mkdir()
        test = self.target / "main.js"
        linked = engine.az.linked
        with patch.object(engine.az, "linked", side_effect=lambda p: p == test or linked(p)):
            with self.assertRaises(engine.Blocked):
                self.apply()
        self.assertFalse(test.exists())

    def test_interruption_and_recovery(self):
        self.apply()
        self.package(2)
        original = ext._Permanent._replace
        for error in (OSError("interruption"), PowerLoss()):
            def fault(manager, *args):
                original(manager, *args)
                raise error
            with patch.object(ext._Permanent, "_replace", new=fault):
                with self.assertRaises(type(error)):
                    self.apply()
            ext.recover(self.target, self.store)
            self.assertTrue(self.verify()["verified"])
            self.assertEqual(self.verify()["version"], "v1.0")
            self.assertEqual(ext.inspect(self.target)["version"], "1.0")
            self.assertEqual((self.target / "main.js").read_text(), "test 1")

    def test_script_never_executed_and_independent_software_copy(self):
        exe = self.code / "logiciel.exe"
        exe.write_bytes(b"fichier de test inerte")
        self.assertFalse(self.plan()["ready"])
        with patch("subprocess.Popen", side_effect=AssertionError), patch("os.system", side_effect=AssertionError):
            info = self.apply(kind="software", source=exe, proof=engine._digest(exe))
        self.assertFalse(info["reload"])
        self.assertEqual((self.target / exe.name).read_bytes(), exe.read_bytes())

    def test_identical_software_payload_requires_approval_to_change_tag(self):
        exe = self.code / "logiciel.exe"
        exe.write_bytes(b"fichier de test inerte")
        args = dict(kind="software", source=exe, proof=engine._digest(exe))
        first = self.plan(**args)
        self.apply(**args)
        original_time = (self.target / exe.name).stat().st_mtime_ns
        args["tag"] = "v2.0"
        with self.assertRaises(engine.Blocked):
            ext.install(self.plan(**args), approved=first["signature"])
        self.assertEqual(self.verify()["version"], "v1.0")
        self.assertEqual(self.apply(**args)["version"], "v2.0")
        self.assertEqual(self.apply(**args)["backups"], 1)
        self.assertEqual(ext.restore(self.repo, self.target, self.store)["version"], "v1.0")
        self.assertEqual((self.target / exe.name).stat().st_mtime_ns, original_time)
