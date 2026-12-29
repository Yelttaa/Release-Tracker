"""Moteur de copie sur dossiers éphémères, aucune sonde de processus réel."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import modengine72 as engine

MOD = "demo/azur"
OTHER = "demo/sable"
RULES = [{"source": ".", "destination": "bin/plugins"}]


class PowerLoss(BaseException):
    pass


class EngineTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        base = self.base = Path(folder.name)
        self.root, self.store, self.src = base / "cible", base / "coffre", base / "Azur - v1"
        self.root.mkdir()
        self.src.mkdir()
        self.manager = self.make()

    def make(self, **kw):
        kw.setdefault("game_open", lambda: False)
        return engine.Manager(self.root, self.store, **kw)

    @staticmethod
    def write(path, content):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def plan(self, version="v1", **kw):
        args = dict(repo=MOD, version=version, source=self.src, rules=RULES)
        args.update(kw)
        return self.manager.plan(**args)

    def install(self, version="v1", **kw):
        plan = self.plan(version, **kw)
        return self.manager.install(plan, approved=plan["signature"])

    def blocked(self, code, fn, *args, **kw):
        with self.assertRaises(engine.Blocked) as caught:
            fn(*args, **kw)
        self.assertEqual(caught.exception.code, code)

    def simulate_sharing_lock(self, change=None):
        self.write(self.src / "outil.asi", b"v1")
        self.install()
        self.write(self.src / "outil.asi", b"v2")
        target = self.root / "bin/plugins/outil.asi"
        original = os.replace
        calls = []
        def locked(src, dst):
            if Path(dst) == target:
                calls.append(True)
                if len(calls) == 1:
                    if change:
                        change(target)
                    exc = PermissionError("Lecture en cours")
                    exc.winerror = 32
                    raise exc
            return original(src, dst)
        with patch.object(engine.os, "replace", side_effect=locked):
            if change:
                self.blocked("conflict", self.install, "v2")
            else:
                self.assertTrue(self.install("v2")["verified"])
        return len(calls), target.read_bytes()

    def test_transient_sharing_lock_on_replace(self):
        self.assertEqual(self.simulate_sharing_lock(), (2, b"v2"))

    def test_no_retry_after_external_change(self):
        self.assertEqual(self.simulate_sharing_lock(lambda p: p.write_bytes(b"personnel")), (1, b"personnel"))

    def test_file_proof_and_replay(self):
        item = self.write(self.src / "outil.asi", b"v1")
        good = hashlib.sha256(b"v1").hexdigest()
        self.blocked("integrity", self.plan, source=item, proof="0" * 64)
        plan = self.plan(source=item, proof=good)
        self.assertTrue(plan["ready"])
        self.assertEqual(plan["files"][0]["destination"], "bin/plugins/outil.asi")
        self.assertFalse(self.store.exists())
        self.blocked("changed", self.manager.install, plan, approved=None)
        result = self.manager.install(plan, approved=plan["signature"])
        self.assertTrue(result["verified"])
        self.assertEqual(result["backups"], 0)
        self.assertEqual((self.root / "bin/plugins/outil.asi").read_bytes(), b"v1")
        self.assertEqual(self.install(source=item, proof=good), result)
        item.write_bytes(b"v2")
        self.blocked("integrity", self.manager.install, plan, approved=plan["signature"])

    def test_direct_dll_exact_rule_and_existing_config(self):
        plugin = self.write(self.base / "carte.dll", b"v1")
        rules = [dict(source=plugin.name, destination="bin\\plugins")]
        info = self.install(source=plugin, rules=rules, proof=hashlib.sha256(b"v1").hexdigest())
        self.assertTrue(info["verified"])
        self.assertEqual((self.root / "bin/plugins/carte.dll").read_bytes(), b"v1")
        self.blocked("conflict", self.install, repo=OTHER, source=plugin, rules=rules)
        config = self.write(self.base / "preferences.ini", b"[app]\nx=0\ny=1")
        personal = self.write(self.root / "mods/preferences.ini", b"[app]\nx=3")
        args = dict(repo=OTHER, source=config, rules=[dict(source=config.name, destination="mods")])
        plan = self.plan(**args)
        self.assertFalse(plan["conflicts"])
        self.assertEqual(plan["files"][0]["action"], "keep")
        self.assertEqual(plan["configs"][0]["options"], ["app.y"])
        self.assertFalse(self.install(**args)["verified"])
        self.assertEqual(personal.read_bytes(), b"[app]\nx=3")
        self.assertEqual(self.manager.template(OTHER, "mods/preferences.ini").read_bytes(), config.read_bytes())

    def test_direct_config_new_then_changed_by_user(self):
        config = self.write(self.base / "preferences.json", b'{"a":1}')
        self.assertTrue(self.install(source=config)["verified"])
        personal = self.write(self.root / "bin/plugins/preferences.json", b'{"a":3}')
        self.assertFalse(self.manager.verify(MOD)["verified"])
        config.write_bytes(b'{"a":1,"b":true}')
        self.assertFalse(self.install("v2", source=config)["verified"])
        self.assertEqual(personal.read_bytes(), b'{"a":3}')

    def test_zip_multi_folder_and_exclusions(self):
        path = self.base / "archive.zip"
        with zipfile.ZipFile(path, "w") as archive:
            for name in ("bin/plugins/test.dll", "mods/lang/fr.dat", "bin/scripts/outil.ini",
                         "mods/optionnel/copier.dat", "README.md"):
                archive.writestr("paquet/" + name, b"synthetique")
        engine.az.inspect(path, lambda: None)
        with zipfile.ZipFile(path) as archive:
            entries, _ = engine.az.plan(archive)
            for name, info in entries:
                self.write(self.src / name, archive.read(info))
        rules = engine.suggest_rules(self.src)
        self.assertEqual(len(rules), 3)
        rules.append(dict(source="mods/optionnel", exclude=True))
        plan = self.plan(rules=rules, proof=engine.az.fingerprint(self.src))
        self.manager.install(plan, approved=plan["signature"])
        self.assertEqual({p.relative_to(self.root).as_posix() for p in self.root.rglob("*") if p.is_file()},
                         {"bin/plugins/test.dll", "mods/lang/fr.dat", "bin/scripts/outil.ini"})

    def test_wrapper_kept_unless_recognized_mapping(self):
        self.write(self.src / "utile/data/info.dat", b"data")
        rules = engine.suggest_rules(self.src)
        self.assertEqual(self.plan(rules=rules)["files"][0]["destination"], "mods/utile/data/info.dat")
        self.write(self.src / "paquet/bin/plugins/a.asi", b"abc")
        self.assertIn({"source": "paquet/bin/plugins", "destination": "bin/plugins"},
                      engine.suggest_rules(self.src))

    def test_multiple_rules_and_custom_target(self):
        self.write(self.src / "outil.dll", b"demo")
        self.write(self.src / "sous/son.dat", b"demo")
        rules = [dict(source="outil.dll", destination="bin/plugins"),
                 dict(source="sous", destination="autre/son")]
        self.blocked("path", self.plan, rules=rules)
        self.manager = self.make(allowed=(*engine.DEFAULTS, "autre/son"))
        self.install(rules=rules)
        self.assertEqual((self.root / "autre/son/son.dat").read_bytes(), b"demo")
        self.assertTrue((self.root / "bin/plugins/outil.dll").exists())
        self.blocked("conflict", self.plan, rules=rules + rules)

    def test_protect_unknown_manual_and_foreign(self):
        self.write(self.src / "a.dll", b"a")
        dest = self.write(self.root / "bin/plugins/a.dll", b"x")
        self.assertIn("inconnue", self.plan()["conflicts"][0])
        self.blocked("conflict", self.install)
        self.assertEqual(dest.read_bytes(), b"x")
        dest.unlink()
        self.install()
        self.assertIn("autre dépôt", self.plan(repo=OTHER)["conflicts"][0])
        dest.write_bytes(b"z")
        self.assertFalse(self.manager.verify(MOD)["verified"])
        self.assertIn("manuellement", self.plan()["conflicts"][0])
        self.blocked("conflict", self.install)
        self.assertEqual(dest.read_bytes(), b"z")
        self.manager = self.make(game_files=["bin/plugins/a.dll"])
        self.assertIn("jeu", self.plan()["conflicts"][0])

    def test_configs_preserved_and_proposals(self):
        self.write(self.src / "a.dll", b"a")
        samples = {
            "json": (b'{"x":true}', b'{"x":false, "y":1}'),
            "ini": (b"[test]\nx=1", b"[test]\ny=2"),
            "xml": (b"<options><x/></options>", b"<options><y/></options>"),
            "toml": (b"x=1", b"y=2"),
            "cfg": (b"???", b"??? edited")
        }
        for ext, (old, new) in samples.items():
            self.write(self.root / f"bin/plugins/perfil.{ext}", old)
            self.write(self.src / f"perfil.{ext}", new)
        result = self.install()
        self.assertTrue(result["verified"])
        self.assertEqual(len(result["configs"]), 5)
        for proposal in result["configs"]:
            rel = proposal["destination"]
            ext = Path(rel).suffix[1:]
            self.assertEqual((self.root / rel).read_bytes(), samples[ext][0])
            self.assertEqual(self.manager.template(MOD, rel).read_bytes(), samples[ext][1])
            self.assertEqual(proposal["merge"], ext == "json")
            if ext != "cfg":
                self.assertIn("y" if ext != "ini" else "test.y", proposal["options"])
        merged = self.manager.merged_config(MOD, "bin/plugins/perfil.json")
        self.assertEqual(json.loads(merged), {"x": True, "y": 1})
        self.assertEqual((self.root / "bin/plugins/perfil.json").read_bytes(), samples["json"][0])
        self.blocked("config", self.manager.merged_config, MOD, "bin/plugins/perfil.ini")

    def test_changed_personal_config_survives_restore(self):
        self.write(self.src / "a.dll", b"v1")
        self.write(self.src / "view.ini", b"x=1")
        self.install()
        pref = self.write(self.root / "bin/plugins/view.ini", b"x=55")
        self.write(self.src / "a.dll", b"v2")
        self.write(self.src / "view.ini", b"x=2")
        self.install("v2")
        self.assertEqual(pref.read_bytes(), b"x=55")
        self.assertEqual(self.manager.restore(MOD)["version"], "v1")
        self.assertEqual(pref.read_bytes(), b"x=55")

    def test_configuration_scripts_and_player_data_stay_personal(self):
        core=self.write(self.src/"module.asi",b"v1")
        names=["config/preset.lua","profil/slot.luau","my_settings.lua","audio.prefs"]
        for name in names:self.write(self.src/name,b"standard")
        self.install()
        core.write_bytes(b"v2")
        for name in names:
            (self.root/"bin/plugins"/name).write_bytes(b"personnel")
            (self.src/name).write_bytes(b"nouveau")
        plan=self.plan("v2")
        self.assertEqual(sum(f["action"]=="keep" for f in plan["files"]),len(names))
        self.assertTrue(self.manager.install(plan,approved=plan["signature"])["verified"])
        self.manager.restore(MOD)
        for name in names:self.assertEqual((self.root/"bin/plugins"/name).read_bytes(),b"personnel")

    def test_flattened_config_role_survives_updates_and_restore(self):
        module = self.write(self.src / "module.asi", b"v1")
        for name in ("bindings.lua", "audio.luau"):
            self.write(self.src / "config" / name, b"initial")
        rules = [dict(source="module.asi", destination="bin/plugins"),
                 dict(source="config", destination="bin/scripts")]
        self.install(rules=rules)
        bindings = self.root / "bin/scripts/bindings.lua"
        audio = self.root / "bin/scripts/audio.luau"
        bindings.write_bytes(b"personnel")
        self.assertTrue(self.make().verify(MOD)["verified"])
        module.write_bytes(b"v2")
        for name in ("bindings.lua", "audio.luau"):
            (self.src / "config" / name).write_bytes(b"nouveau")
        self.write(self.src / "config/keys.lua", b"initial")
        plan = self.plan("v2", rules=rules)
        self.assertFalse(plan["conflicts"])
        self.assertEqual({f["source"] for f in plan["files"] if f["action"] == "keep"},
                         {"config/bindings.lua", "config/audio.luau"})
        self.assertTrue(self.manager.install(plan, approved=plan["signature"])["verified"])
        self.assertEqual(bindings.read_bytes(), b"personnel")
        self.assertEqual(audio.read_bytes(), b"initial")
        keys = self.root / "bin/scripts/keys.lua"
        keys.write_bytes(b"local")
        self.assertTrue(self.make().restore(MOD)["verified"])
        self.assertEqual(keys.read_bytes(), b"local")
        self.assertEqual(bindings.read_bytes(), b"personnel")
        self.assertEqual(audio.read_bytes(), b"initial")

    def test_flattened_config_omitted_from_new_method_stays_protected(self):
        module = self.write(self.src / "module.asi", b"v1")
        self.write(self.src / "config/bindings.lua", b"initial")
        rules = [dict(source="module.asi", destination="bin/plugins"),
                 dict(source="config", destination="bin/scripts")]
        self.install(rules=rules)
        module.write_bytes(b"v2")
        bindings = self.root / "bin/scripts/bindings.lua"
        normal = self.plan("v2", rules=rules[:1])
        self.assertFalse(any(f["action"] == "remove" for f in normal["files"]))
        bindings.write_bytes(b"personnel")
        self.assertTrue(self.install("v2", rules=rules[:1], keep_other=True)["verified"])
        module.write_bytes(b"v3")
        plan = self.plan("v3", rules=rules[:1], guide="guide")
        info = dict(complete=True, guideHash="guide", update=dict(kind="clean", codes=["clean"]))
        consent = self.make().reinstall_plan(plan, info)
        self.assertTrue(consent["eligible"], consent["reason"])
        self.assertTrue(self.manager.reinstall(plan, info, approved=consent["consent"])["verified"])
        self.assertEqual(bindings.read_bytes(), b"personnel")
        self.assertTrue(self.make().restore(MOD)["verified"])
        self.assertEqual(bindings.read_bytes(), b"personnel")

    def test_automatic_replacement_rechecks_competing_paths_before_write(self):
        module=self.write(self.src/"module.asi",b"v1")
        first=self.plan()
        self.assertFalse(first["replacement"])
        self.manager.install(first,approved=first["signature"])
        module.write_bytes(b"v2")
        second=self.plan("v2")
        self.assertTrue(second["replacement"])
        other=self.write(self.root/"bin/scripts/ailleurs/MODULE.asi",b"v0")
        self.blocked("changed",self.manager.install,second,approved=second["signature"])
        self.assertEqual(other.read_bytes(),b"v0")
        self.assertEqual((self.root/"bin/plugins/module.asi").read_bytes(),b"v1")
        self.assertFalse(self.plan("v2")["replacement"])

    def test_change_detector_and_script_gate(self):
        dll = self.write(self.src / "outil.dll", b"a")
        before = self.install(guide="instructions", dependencies=["A"])
        dll.write_bytes(b"b")
        simple = self.plan("v2", guide="instructions", dependencies=["A"])
        self.assertEqual(simple["signature"], before["signature"])
        self.assertTrue(simple["ready"])
        self.manager.install(simple, approved=before["signature"])
        self.write(self.src / "option.dat", b"o")
        updated = self.plan("v3", guide="différent", dependencies=["A", "B"])
        self.assertFalse(updated["ready"])
        self.assertTrue({"structure", "dépendances", "instructions"} <= set(updated["changes"]))
        self.blocked("changed", self.manager.install, updated, approved=before["signature"])
        for suffix in ("cmd", "bat", "exe"):
            self.write(self.src / ("assistant." + suffix), b"data")
        plan = self.plan("v3")
        self.assertEqual(len(plan["scripts"]), 3)
        self.assertIn("scripts", plan["changes"])
        self.blocked("conflict", self.manager.install, plan, approved=plan["signature"])
        self.assertFalse((self.root / "bin/plugins/assistant.cmd").exists())

    def test_traversal_hardlinks_and_plan_tampering(self):
        item = self.write(self.src / "x.dll", b"x")
        for value in ("mods/../test", "mods//x", "C:\\", "\\\\x\\y", "mods/CON.txt", "mods/x:stream",
                      "mods\\..\\x", "/tmp", "mods/abc.", "mods/LONGNA~1", "mods/autorun.inf"):
            self.blocked("path", self.plan, rules=[dict(source=".", destination=value)])
        self.blocked("path", self.plan, rules=[dict(source="../data", destination="mods")])
        self.blocked("rules", self.plan, rules=[dict(source=".", destination="mods", command="rejected")])
        self.blocked("path", engine.Manager, self.root, self.root / "sauvegarde")
        plan = self.plan()
        plan["files"][0]["destination"] = "../sortie.dll"
        self.blocked("changed", self.manager.install, plan, approved=plan["signature"])
        self.assertFalse((self.base / "sortie.dll").exists())
        os.link(item, self.base / "link")
        self.blocked("path", self.plan)

    def test_simulated_reparse(self):
        self.write(self.src / "x.asi", b"data")
        linked = engine.az.linked
        with patch.object(engine.az, "linked", side_effect=lambda p: p == self.root / "bin" or linked(p)):
            self.blocked("path", self.plan)

    def test_root_change_invalidates_permission(self):
        self.write(self.src / "x.asi", b"file")
        plan = self.plan()
        other = self.base / "cible2"
        other.mkdir()
        manager = engine.Manager(other, self.store, game_open=lambda: False)
        self.blocked("changed", manager.install, plan, approved=plan["signature"])
        self.assertFalse(any(other.iterdir()))

    def test_game_open_disk_full_and_busy(self):
        self.write(self.src / "x.asi", b"x")
        plan = self.plan()
        manager = self.make(game_open=lambda: True)
        self.blocked("game", manager.install, plan, approved=plan["signature"])
        self.assertFalse(self.store.exists())
        with patch.object(engine.shutil, "disk_usage", return_value=SimpleNamespace(free=0)):
            self.blocked("space", self.install)
        self.assertFalse(any(self.root.iterdir()))
        with self.manager._lock():
            self.blocked("busy", self.install)

    def test_backups_restore_one_only_and_tampering(self):
        a = self.write(self.src / "a.dll", b"aa")
        self.install()
        other = self.write(self.base / "autre.asi", b"unique")
        self.install(repo=OTHER, source=other)
        a.write_bytes(b"bb")
        result = self.install("v2")
        self.assertEqual(result["backups"], 1)
        self.assertEqual(result["previous"], "v1")
        current = self.root / "bin/plugins/a.dll"
        self.assertEqual(self.manager.restore(MOD)["version"], "v1")
        self.assertEqual(current.read_bytes(), b"aa")
        self.assertTrue(self.manager.verify(OTHER)["verified"])
        self.assertEqual(self.manager.restore(MOD)["version"], "v2")
        self.manager._blob(hashlib.sha256(b"aa").hexdigest()).write_bytes(b"alteration")
        self.blocked("integrity", self.manager.restore, MOD)
        self.assertEqual(current.read_bytes(), b"bb")

    def test_retention_and_stale_file_removal(self):
        self.manager = self.make(keep=1)
        f = self.write(self.src / "a.dll", b"aa")
        stale = self.write(self.src / "obsolete.dat", b"stale")
        self.install()
        stale.unlink()
        f.write_bytes(b"bb")
        self.install("v2")
        self.assertFalse((self.root / "bin/plugins/obsolete.dat").exists())
        f.write_bytes(b"cc")
        result = self.install("v3")
        self.assertEqual(result["backups"], 1)
        self.assertFalse(self.manager._blob(hashlib.sha256(b"aa").hexdigest()).exists())
        self.assertEqual(self.manager.restore(MOD)["version"], "v2")
        self.assertEqual((self.root / "bin/plugins/a.dll").read_bytes(), b"bb")

    def test_automatic_undo_and_crash_recovery(self):
        for file in ("a.dll", "b.dll"):
            self.write(self.src / file, b"v1")
        self.install()
        for file in ("a.dll", "b.dll"):
            self.write(self.src / file, b"v2")
        replace = self.manager._replace
        def stop_after_one(exc):
            def fault(*args):
                replace(*args)
                raise exc
            return fault
        with patch.object(self.manager, "_replace", side_effect=[OSError("interruption")]):
            with self.assertRaises(OSError):
                self.install("v2")
        self.assertTrue(self.manager.verify(MOD)["verified"])
        with patch.object(self.manager, "_replace", side_effect=stop_after_one(PowerLoss())):
            with self.assertRaises(PowerLoss):
                self.install("v2")
        self.blocked("pending", self.manager.status, MOD)
        self.assertTrue(self.make().recover())
        self.assertFalse(self.manager.recover())
        self.assertTrue(self.manager.verify(MOD)["verified"])
        for file in ("a.dll", "b.dll"):
            self.assertEqual((self.root / "bin/plugins" / file).read_bytes(), b"v1")

    def test_inventory_tamper(self):
        self.write(self.src / "x.asi", b"x")
        self.install()
        data = json.loads(self.manager.db.read_bytes())
        data["state"]["installed"][MOD]["version"] = "v999"
        self.manager.db.write_text(json.dumps(data), "utf-8")
        self.blocked("integrity", self.manager.status, MOD)

    def test_interruption_mid_copy_and_disk_error_after_first_write(self):
        for file in ("a.asi", "b.dll"):
            self.write(self.src / file, b"old")
        self.install()
        for file in ("a.asi", "b.dll"):
            self.write(self.src / file, b"new")
        real = engine._copy
        def partial(src, target, digest):
            real(src, target, digest)
            if target.parent == self.root / "bin/plugins" and target.read_bytes() == b"new":
                raise PowerLoss()
        with patch.object(engine, "_copy", side_effect=partial):
            with self.assertRaises(PowerLoss):
                self.install("v2")
        self.assertTrue(self.make().recover())
        self.assertFalse(any(self.root.rglob(".rt-*.tmp")))
        original = self.manager._replace
        def write_first(*args):
            if args[0].endswith("b.dll"):
                raise OSError("interruption fictive")
            return original(*args)
        with patch.object(self.manager, "_replace", side_effect=write_first):
            with self.assertRaises(OSError):
                self.install("v2")
        self.assertTrue(self.manager.verify(MOD)["verified"])
        self.assertEqual(self.manager.status(MOD)["version"], "v1")

    def test_recovery_does_not_overwrite_unexpected_file(self):
        self.write(self.src / "a.asi", b"v1")
        self.install()
        self.write(self.src / "a.asi", b"v2")
        with patch.object(self.manager, "_verify_item", side_effect=[None, PowerLoss()]):
            with self.assertRaises(PowerLoss):
                self.install("v2")
        path = self.write(self.root / "bin/plugins/a.asi", b"edited")
        self.blocked("conflict", self.make().recover)
        self.assertEqual(path.read_bytes(), b"edited")
        self.blocked("pending", self.manager.status, MOD)

    def test_personal_config_created_by_update_not_deleted_on_restore(self):
        self.write(self.src / "a.asi", b"v1")
        self.install()
        self.write(self.src / "a.asi", b"v2")
        self.write(self.src / "new.ini", b"old")
        self.install("v2")
        config = self.write(self.root / "bin/plugins/new.ini", b"edited")
        self.assertTrue(self.manager.restore(MOD)["verified"])
        self.assertEqual(config.read_bytes(), b"edited")

    def test_archive_not_copied_raw_and_linked_destination_rejected(self):
        self.write(self.src / "a.7z", b"data")
        self.blocked("conflict", self.install)
        self.assertFalse(any(self.root.iterdir()))
        path = self.write(self.root / "bin/plugins/b.asi", b"unchanged")
        os.link(path, self.base / "linked")
        self.write(self.src / "b.asi", b"new")
        self.blocked("path", self.plan)

    def test_ownership_collision_after_another_mod_uses_removed_file(self):
        self.write(self.src / "a.asi", b"v1")
        obsolete = self.write(self.src / "b.asi", b"v1")
        self.install()
        obsolete.unlink()
        self.install("v2")
        self.install(repo=OTHER, source=self.write(self.base / "b.asi", b"other"))
        self.blocked("conflict", self.manager.restore, MOD)
        self.assertTrue(self.manager.verify(OTHER)["verified"])

    def test_conflict_after_approval(self):
        self.write(self.src / "a.asi", b"v1")
        plan = self.plan()
        path = self.write(self.root / "bin/plugins/a.asi", b"newcomer")
        self.blocked("changed", self.manager.install, plan, approved=plan["signature"])
        self.assertEqual(path.read_bytes(), b"newcomer")
