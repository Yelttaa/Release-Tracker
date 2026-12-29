"""Scénarios d'inventaire dans des dossiers synthétiques privés."""
from pathlib import Path
import os
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import inventory72 as inv
import modengine72 as engine
import modguide72 as guide


class InventoryTests(unittest.TestCase):
    repo = "demo/orbite"

    def setUp(self):
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.base = Path(area.name)
        self.root, self.source = self.base / "racine", self.base / "paquet"
        self.root.mkdir()
        self.source.mkdir()
        self.pc = engine.Manager(self.root, self.base / "coffre", game_open=lambda: False)

    def put(self, rel, data=b"alpha", src=False):
        p = (self.source if src else self.root) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        return p

    def ref(self, rel=None, tag="v1", repo=None):
        path = self.source / rel if rel else self.source
        return dict(repo=repo or self.repo, tag=tag, source=str(path), proof=engine._scan(path)[2])

    def library_pair(self):
        for name, content in (("unit.dll", b"v1"), ("unit.ini", b"active=1")):
            self.put("release/" + name, content, src=True)
            self.put("mods/" + name, content)
        for name in ("INSTALL.txt", "LICENSE.txt", "README.md"):
            self.put("release/" + name, b"guide", src=True)
        return dict(self.ref(), pairedLibrary73=True, guide="a"*64,
                    rules=[dict(source="release", destination="mods")])

    def test_library_pair_never_owns_or_backups_the_settings(self):
        ref = self.library_pair()
        report = inv.scan(self.pc, [ref])
        self.assertEqual(inv.certain(report), [self.repo])
        self.assertEqual(report["matches"][self.repo]["files"], ["mods/unit.dll"])
        receipt = inv.adopt(self.pc, report, [self.repo], autonomous=True)
        self.assertTrue(receipt[self.repo]["verified"])
        data = self.pc._load()
        self.assertEqual(list(data["installed"][self.repo]["owned"]), ["mods/unit.dll"])
        self.assertEqual([x[0] for x in data["backups"][self.repo][0]["files"]], ["mods/unit.dll"])
        self.put("mods/unit.ini", b"personal")
        self.assertTrue(self.pc.verify(self.repo)["verified"])

    def test_library_pair_exact_metadata_and_unambiguous_root_required(self):
        ref = self.library_pair()
        proof = {f.relative_to(self.source).as_posix():engine._digest(f)
                 for f in self.source.rglob("*") if f.is_file()}
        signed = dict(ref, proof=proof, catalogue73=True, source=None)
        def certain(*refs):
            return inv.certain(inv.scan(self.pc, refs))
        self.assertEqual(certain(signed), [self.repo])
        for changes in (dict(pairedLibrary73=1), dict(guide=True), dict(guide="partial"), dict(rules=[]),
                        dict(rules=[dict(source="release/unit.dll", destination="mods")]),
                        dict(proof=dict(proof, **{"release/setup.exe":"c"*64}))):
            self.assertFalse(certain(dict(signed, **changes)))
        self.assertFalse(certain(signed, ref))
        self.assertFalse(certain(signed, dict(signed,tag="v2")))
        unresolved = dict(repo="demo/other", tag="v1", file="unit.dll", proof="f"*64)
        self.assertFalse(certain(signed, unresolved))
        self.assertFalse(inv.certain(inv.scan(self.pc, [ref], declared={self.repo:"v2"})))
        for name in ("unit.ini", "unit.dll"):
            duplicate = self.put("mods/other/" + name, b"ambiguous")
            self.assertFalse(certain(ref))
            duplicate.unlink()
        self.pc.game_files.add("mods/unit.ini")
        self.assertFalse(certain(ref))
        self.pc.game_files.clear()
        self.put("release/hidden.dll", b"different", src=True)
        self.assertFalse(certain(dict(ref,proof=proof)))
        self.assertFalse(certain(signed,dict(signed,repo="test/other")))

    def test_library_pair_settings_checked_during_and_after_scan(self):
        ref = self.library_pair()
        report = inv.scan(self.pc, [ref])
        personal = self.put("mods/unit.ini", b"mine")
        self.assertFalse(inv.certain(inv.scan(self.pc, [ref])))
        with self.assertRaises(engine.Blocked):
            inv.adopt(self.pc, report, [self.repo], autonomous=True)
        personal.write_bytes(b"active=1")
        original = self.pc._stash
        def mutate(*args):
            original(*args)
            personal.write_bytes(b"mine")
        with patch.object(self.pc, "_stash", side_effect=mutate), self.assertRaises(engine.Blocked):
            inv.adopt(self.pc, report, [self.repo], autonomous=True)
        self.assertFalse(self.pc._load()["installed"])
        self.assertEqual(personal.read_bytes(), b"mine")

    def test_scoped_incremental_scan_and_metadata(self):
        self.put("bin/plugins/module.asi")
        self.put("bin/scripts/lib/a.luau", b'local m = require("module/lib")\n-- v0.2.0')
        self.put("bin/scripts/.data/sauvegarde", b"user")
        self.put("mods/q/manifest.json", b'{"version":"1.0","dependencies":{"util":"2"}}')
        self.put("mods/q/options.ini", b"choix=2")
        self.put("hors-zone/test.dll")
        with patch.object(inv, "_digest", wraps=inv._digest) as dig:
            dest = inv.scan(self.pc, [])
            self.assertEqual(dig.call_count, 5)
            self.assertEqual(dest["hashed"], 5)
            files = {f["path"]: f for f in dest["files"]}
            self.assertEqual(files["mods/q/manifest.json"]["version"], "1.0")
            self.assertEqual(files["mods/q/options.ini"]["role"], "configuration")
            self.assertEqual(files["bin/scripts/.data/sauvegarde"]["role"], "progress")
            self.assertEqual(files["bin/scripts/lib/a.luau"]["dependencies"], ["module/lib"])
            self.assertIsNone(files["bin/scripts/lib/a.luau"]["version"])
            self.assertNotIn("hors-zone/test.dll", files)
            self.assertIn("bin/scripts/lib", dest["directories"])
            self.assertEqual(inv.scan(self.pc, [])["cached"], 5)
            self.assertEqual(dig.call_count, 5)
            self.put("mods/q/options.ini", b"nouvelle valeur")
            self.assertEqual(inv.scan(self.pc, [])["cached"], 4)
            self.assertEqual(inv.scan(self.pc, [], full=True)["hashed"], 5)

    def test_adopt_then_upgrade_and_restore(self):
        src = self.put("module.asi", src=True)
        old = self.put("bin/plugins/module.asi")
        now = old.stat().st_mtime_ns
        args = dict(repo=self.repo, version="v1", rules=[dict(source="module.asi", destination="bin/plugins")],
                    source=src, proof=engine._digest(src))
        plan = self.pc.plan(**args)
        self.assertEqual(plan["files"][0]["action"], "adopt")
        with self.assertRaises(engine.Blocked):
            self.pc.install(plan, approved=plan["signature"])
        report = inv.scan(self.pc, [self.ref(src.name)])
        match = report["matches"][self.repo]
        self.assertTrue(match["adoptable"])
        self.assertEqual(match["rules"], args["rules"])
        result = inv.adopt(self.pc, report, [self.repo])[self.repo]
        self.assertEqual(result["backups"], 1)
        self.assertTrue(result["verified"])
        self.assertIsNone(result["signature"])
        self.assertEqual(old.stat().st_mtime_ns, now)
        self.assertEqual(self.pc._blob(args["proof"]).read_bytes(), old.read_bytes())
        self.assertFalse(inv.scan(self.pc, [])["matches"][self.repo]["adoptable"])
        src.write_bytes(b"beta")
        args.update(version="v2", proof=engine._digest(src))
        newer = self.pc.plan(**args)
        self.pc.install(newer, approved=newer["signature"])
        self.assertEqual(old.read_bytes(), b"beta")
        self.assertEqual(self.pc.restore(self.repo)["version"], "v1")
        self.assertEqual(old.read_bytes(), b"alpha")

    def test_moved_direct_file_and_ambiguous_versions(self):
        dest = self.put("mods/outil.asi")
        ref = dict(repo=self.repo, tag="v1", file=dest.name, source=None, proof=engine._digest(dest))
        result = inv.scan(self.pc, [ref])
        self.assertEqual(result["matches"][self.repo]["files"], ["mods/outil.asi"])
        result = inv.scan(self.pc, [ref, dict(ref, tag="v2")])
        match = result["matches"][self.repo]
        self.assertIsNone(match["tag"])
        self.assertEqual(match["ambiguous"], ["v1", "v2"])
        with self.assertRaises(engine.Blocked):
            inv.adopt(self.pc, result, [self.repo])
        dest.write_bytes(b"modification")
        match = inv.scan(self.pc, [ref])["matches"][self.repo]
        self.assertEqual(match["state"], "unknown")
        match = inv.scan(self.pc, [ref], declared={self.repo:"v0"})["matches"][self.repo]
        self.assertEqual(match["state"], "declared")

    def test_existing_copy_elsewhere_blocks_adoption_even_after_apparent_match(self):
        self.put("plugins/module.asi",src=True)
        self.put("bin/plugins/module.asi")
        ref=self.ref()
        report=inv.scan(self.pc,[ref])
        self.assertTrue(report["matches"][self.repo]["adoptable"])
        extra=self.put("mods/ancien/MODULE.asi",b"autre")
        with self.assertRaises(engine.Blocked):
            inv.adopt(self.pc,report,[self.repo])
        for data in (b"autre",b"alpha"):
            extra.write_bytes(data)
            current=inv.scan(self.pc,[ref],full=True)["matches"][self.repo]
            self.assertEqual(current["state"],"probable")
            self.assertEqual(current["locations"],["mods/ancien/MODULE.asi"])
            self.assertFalse(current["adoptable"])
        self.assertFalse(self.pc._load()["installed"])

    def test_overlap_with_another_mod_or_game(self):
        self.put("mods/common.dll")
        self.put("common.dll", src=True)
        self.put("install.cmd", b"jamais execute", src=True)
        ref = self.ref()
        report = inv.scan(self.pc, [ref, dict(ref, repo="demo/lune")])
        self.assertTrue(report["files"][0]["shared"])
        self.assertTrue(report["files"][0]["compatibleShared"])
        self.assertEqual(report["matches"][self.repo]["state"], "probable")
        self.assertFalse(report["matches"][self.repo]["adoptable"])
        self.assertFalse(inv.certain(report))
        with self.assertRaises(engine.Blocked):
            inv.adopt(self.pc, report, [self.repo])
        self.assertFalse(inv.scan(self.pc, [ref])["matches"][self.repo]["adoptable"])
        self.pc.game_files.add("mods/common.dll")
        self.assertEqual(inv.scan(self.pc, [self.ref("common.dll")])["matches"][self.repo]["state"], "conflict")

    def test_archive_multiple_destinations_and_personal_data(self):
        self.put("paquet/plugins/module.asi", src=True)
        self.put("paquet/scripts/lib/add.luau", src=True)
        self.put("paquet/plugins/module.txt", src=True)
        self.put("bin/plugins/module.asi")
        personal = self.put("bin/plugins/module.txt", b"mes preferences")
        ref = self.ref()
        self.assertEqual(inv.scan(self.pc, [ref])["matches"][self.repo]["state"], "partial")
        self.put("bin/scripts/lib/add.luau")
        report = inv.scan(self.pc, [ref])
        result = inv.adopt(self.pc, report, [self.repo])
        self.assertEqual(result[self.repo]["files"], 2)
        self.assertEqual(personal.read_bytes(), b"mes preferences")

    def test_adoption_is_all_or_nothing_and_rehashes(self):
        refs = []
        for i in ("a", "b"):
            self.put("bin/plugins/" + i + ".asi")
            self.put(i + ".asi", src=True)
            refs.append(self.ref(i + ".asi", repo="demo/" + i))
        report = inv.scan(self.pc, refs)
        selected = ["demo/a", "demo/b"]
        second = self.root / "bin/plugins/b.asi"
        before = second.stat()
        second.write_bytes(b"gamma")
        os.utime(second, ns=(before.st_atime_ns, before.st_mtime_ns))
        with self.assertRaises(engine.Blocked):
            inv.adopt(self.pc, report, selected)
        self.assertFalse(self.pc._load()["installed"])
        second.write_bytes(b"alpha")
        with patch.object(self.pc, "_stash", side_effect=OSError("test")):
            with self.assertRaises(OSError):
                inv.adopt(self.pc, report, selected)
        self.assertFalse(self.pc._load()["installed"])
        self.assertEqual(set(inv.adopt(self.pc, report, selected)), set(selected))

    def test_hardlink_and_invalid_reference(self):
        dest = self.put("mods/outil.asi")
        os.link(dest, self.base / "link")
        ref = dict(repo=self.repo, source=str(dest), tag="v1", proof="0"*64)
        report = inv.scan(self.pc, [ref])
        self.assertEqual(report["files"], [])
        self.assertEqual(report["skipped"], 2)
        self.assertFalse(report["matches"][self.repo]["adoptable"])

    def test_multifile_manifest_and_progress(self):
        mod = self.put("orbite.luau", src=True)
        cfg = self.put("config.txt", src=True)
        self.put("autre.cmd", src=True)
        progress = self.put(".data/slot1", src=True)
        protected = self.put("bin/scripts/.data/slot1", b"sauvegarde")
        personal = self.put("bin/scripts/config.txt", b"options")
        proof = {f.relative_to(self.source).as_posix():engine._digest(f) for f in [mod, cfg, progress]}
        args = dict(repo=self.repo, version="v1", source=self.source, proof=proof,
                    rules=[dict(source=".", destination="bin/scripts")])
        plan = self.pc.plan(**args)
        self.assertEqual(len(plan["files"]), 3)
        self.assertFalse(plan["scripts"])
        self.pc.install(plan, approved=plan["signature"])
        self.assertEqual(protected.read_bytes(), b"sauvegarde")
        self.assertEqual(personal.read_bytes(), b"options")
        mod.write_bytes(b"fichier remplace")
        with self.assertRaises(engine.Blocked):
            self.pc.plan(**args)
        with self.assertRaises(engine.Blocked):
            self.pc.plan(**dict(args, proof={"../x": "0"*64}))

    def test_change_mid_read_never_verifies(self):
        plugin = self.put("bin/plugins/module.asi")
        proof = engine._digest(plugin)
        ref = dict(repo=self.repo, file=plugin.name, tag="v1", proof=proof)
        original = engine.hashlib.file_digest
        def mutate(stream, *args):
            output = original(stream, *args)
            plugin.write_bytes(b"remplacement concurrent")
            return output
        with patch.object(engine.hashlib, "file_digest", side_effect=mutate):
            result = inv.scan(self.pc, [ref])
        self.assertEqual(result["skipped"], 1)
        self.assertFalse(result["matches"][self.repo]["adoptable"])
        self.assertFalse(self.pc._load()["installed"])

    def test_shared_library_keeps_blocking_when_reference_disappears(self):
        src = self.put("partage.dll", src=True)
        target = self.put("mods/partage.dll")
        other = "demo/autre"
        ref = self.ref("partage.dll")
        inv.adopt(self.pc, inv.scan(self.pc, [ref]), [self.repo])
        report = inv.scan(self.pc, [dict(ref,repo=other)])
        self.assertTrue(report["files"][0]["shared"])
        self.assertTrue(inv.scan(self.pc, [])["files"][0]["shared"])
        src.write_bytes(b"nouvelle version")
        plan = self.pc.plan(self.repo, "v2", src, [dict(source=".", destination="mods")])
        self.assertTrue(plan["conflicts"])
        with self.assertRaises(engine.Blocked):
            self.pc.install(plan, approved=plan["signature"])
        self.assertEqual(target.read_bytes(), b"alpha")

    def test_asi_only_keeps_components_and_ownership(self):
        src = self.put("plugin.asi", src=True)
        self.put("script.luau", src=True)
        self.put("settings.ini", src=True)
        rules = [dict(source=".", destination="mods")]
        first = self.pc.plan(self.repo, "v1", self.source, rules)
        self.pc.install(first, approved=first["signature"])
        config = self.put("mods/settings.ini", b"choix 55")
        src.write_bytes(b"nouvelle version")
        update = self.pc.plan(self.repo, "v2", src, rules, keep_other=True)
        self.assertNotIn("remove", [f["action"] for f in update["files"]])
        self.pc.install(update, approved=update["signature"])
        self.assertEqual(set(self.pc._load()["installed"][self.repo]["owned"]),
                         {"mods/plugin.asi", "mods/settings.ini", "mods/script.luau"})
        self.assertEqual((self.root / "mods/script.luau").read_bytes(), b"alpha")
        self.assertEqual(config.read_bytes(), b"choix 55")
        self.pc.restore(self.repo)
        self.assertEqual((self.root / "mods/plugin.asi").read_bytes(), b"alpha")

    def clean_release(self):
        self.put("plugin.asi", src=True)
        stale = self.put("ancien.dll", src=True)
        self.put("settings.ini", b"[app]\nx=0", src=True)
        rules = [dict(source=".", destination="bin/plugins")]
        first = self.pc.plan(self.repo, "v1", self.source, rules)
        self.pc.install(first, approved=first["signature"])
        self.put("bin/plugins/settings.ini", b"[app]\nx=42")
        self.put("bin/plugins/voisin.dll", b"distinct")
        self.put("bin/scripts/.data/sauvegarde", b"personnel")
        self.put("plugin.asi", b"nouvelle version", src=True)
        self.put("nouveau.dll", b"nouveau", src=True)
        stale.unlink()
        owned = self.pc._load()["installed"][self.repo]["owned"]
        info = guide.analyze({"complete":True, "release":"Please perform a clean install.",
                              "docs":{"README.md":"Copy all files into bin/plugins."}},
                             ["plugin.asi", "nouveau.dll", "settings.ini"], repo_type="mod", owned=owned)
        plan = self.pc.plan(self.repo, "v2", self.source, rules, guide=info["guideHash"])
        info["reinstall"] = guide.reinstall_plan(info, plan, owned)
        return plan, info

    def test_reinstall_authorization_and_reversible_preservation(self):
        plan, info = self.clean_release()
        preview = self.pc.reinstall_plan(plan, info)
        self.assertTrue(preview["eligible"], info["update"])
        self.assertNotEqual(preview["consent"], plan["signature"])
        with self.assertRaises(engine.Blocked):
            self.pc.reinstall(plan, info, approved=plan["signature"])
        result = self.pc.reinstall(plan, info, approved=preview["consent"])
        self.assertTrue(result["verified"])
        self.assertIsNone(result["signature"])
        self.assertEqual(result["version"], "v2")
        plugins = self.root / "bin/plugins"
        self.assertFalse((plugins / "ancien.dll").exists())
        self.assertTrue((plugins / "nouveau.dll").exists())
        cfg = plugins / "settings.ini"
        self.assertEqual(cfg.read_bytes(), b"[app]\nx=42")
        self.assertEqual(self.pc._blob(engine._digest(cfg)).read_bytes(), cfg.read_bytes())
        with self.assertRaises(engine.Blocked):
            self.pc.reinstall(plan, info, approved=preview["consent"])
        self.assertTrue(self.pc.restore(self.repo)["verified"])
        self.assertTrue((plugins / "ancien.dll").exists())
        self.assertFalse((plugins / "nouveau.dll").exists())
        self.assertEqual((plugins / "voisin.dll").read_bytes(), b"distinct")
        self.assertEqual((self.root / "bin/scripts/.data/sauvegarde").read_bytes(), b"personnel")
        self.assertEqual(cfg.read_bytes(), b"[app]\nx=42")

    def test_reinstall_blocks_unsafe_steps_and_late_changes(self):
        plan, info = self.clean_release()
        for code in ("reset", "remove", "step", "dependency", "script", "config", "migration", "destination"):
            altered = dict(info, update=dict(info["update"], codes=["clean",code]))
            self.assertFalse(self.pc.reinstall_plan(plan, altered)["eligible"])
        for forbidden in (dict(complete=False), dict(scripts=["test.cmd"]), dict(dependencies=["test"])):
            self.assertFalse(self.pc.reinstall_plan(plan, info | forbidden)["eligible"])
        consent = self.pc.reinstall_plan(plan, info)["consent"]
        cfg = self.put("bin/plugins/settings.ini", b"x=500")
        with self.assertRaises(engine.Blocked):
            self.pc.reinstall(plan, info, approved=consent)
        self.assertEqual(cfg.read_bytes(), b"x=500")
        self.assertEqual((self.root / "bin/plugins/plugin.asi").read_bytes(), b"alpha")

    def test_reinstall_automatic_recovery(self):
        plan, info = self.clean_release()
        consent = self.pc.reinstall_plan(plan, info)["consent"]
        real = self.pc._replace
        def fail_first(*args):
            real(*args)
            if args[0].endswith("plugin.asi") and args[3] and Path(args[3]).parent == self.source:
                raise OSError("interruption fictive")
        with patch.object(self.pc, "_replace", side_effect=fail_first), self.assertRaises(OSError):
            self.pc.reinstall(plan, info, approved=consent)
        self.assertEqual(self.pc.status(self.repo)["version"], "v1")
        self.assertEqual((self.root / "bin/plugins/plugin.asi").read_bytes(), b"alpha")
        self.assertEqual((self.root / "bin/plugins/settings.ini").read_bytes(), b"[app]\nx=42")
        self.assertFalse((self.root / "bin/plugins/nouveau.dll").exists())

    def test_bundle_rechecks_extracted_archives_and_rejects_duplicate_targets(self):
        import local72
        agent = SimpleNamespace(folder=lambda j: j["folder"], valid_folder=lambda j: True)
        service = SimpleNamespace(client=SimpleNamespace(agent=agent), home=self.base / "assemblage")
        service.home.mkdir()
        def job(folder):
            return dict(command={"file":"archive.zip"}, folder=folder, extracted=True,
                        proof=engine.az.fingerprint(folder))
        p = self.put("a/plugins/mod.asi", src=True)
        q = self.put("b/scripts/lib/outil.luau", src=True)
        jobs = [job(self.source / "a"), job(self.source / "b")]
        bundle, hashes = local72.bundle(service, dict(id="r"), jobs)
        self.addCleanup(service.staging["r"].cleanup)
        self.assertEqual(hashes, {"plugins/mod.asi":engine._digest(p), "scripts/lib/outil.luau":engine._digest(q)})
        rules = engine.suggest_rules(bundle)
        plan = self.pc.plan(self.repo, "v1", bundle, rules, proof=hashes)
        self.pc.install(plan, approved=plan["signature"])
        self.assertEqual((self.root / "bin/scripts/lib/outil.luau").read_bytes(), q.read_bytes())
        self.put("b/PLUGINS/MOD.ASI", src=True)
        with self.assertRaises(engine.Blocked):
            local72.bundle(service, dict(id="r"), jobs)
        jobs[1] = job(self.source / "b")
        with self.assertRaises(engine.Blocked):
            local72.bundle(service, dict(id="r"), jobs)
