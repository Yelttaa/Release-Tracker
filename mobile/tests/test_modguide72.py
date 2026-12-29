"""Guides et publications de synthèse. Aucun accès à GitHub ou aux profils."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import modguide72 as guide


def analyze(text, names=("outil.asi",), *, assets=(), release="", **flags):
    record = dict(docs={"README.md": text}, release=release, files=list(assets),
                  complete=True, default=False)
    record.update(flags)
    return guide.analyze(record, names)


class Guide(unittest.TestCase):
    def setUp(self):
        guard = patch.object(guide, "build_opener", side_effect=AssertionError("Réseau interdit"))
        guard.start()
        self.addCleanup(guard.stop)

    def test_exact_destinations_in_french_and_english(self):
        for text, method in [
            ("Copier le module dans bin/plugins.", "plugins"),
            ("Copy outil.asi into `bin\\plugins\\`.", "plugins"),
            ("Drop the file into the bin/scripts folder.", "scripts"),
            ("Copiez le module dans le dossier mods.", "mods"),
            ("Placer l’archive dans « mods »", "mods"),
            ("Move files to the MODS directory", "mods"),
            ("outil.asi → bin\\plugins\\", "plugins"),
        ]:
            with self.subTest(text=text):
                result = analyze(text)
                self.assertEqual(result["method"], method)
                self.assertTrue(result["safe"])
                self.assertEqual(result["destination"], guide.DEST[method])

    def test_generic_noun_not_a_path(self):
        for text in ("Install mods with this tool.", "These mods are installed automatically.",
                     "Installation of mods is easier.", "Updated all mods.",
                     "A tool for installing mods", "Mods & plugins"):
            with self.subTest(text=text):
                result = analyze(text)
                self.assertEqual(result["method"], "manual")
                self.assertFalse(result["safe"])
        self.assertEqual(analyze("Install mods into bin/plugins")["method"], "plugins")

    def test_bare_folders_never_gain_an_unconfirmed_prefix(self):
        examples = (("Copy .asi into plugins folder", "plugins"),
                    ("Copy scripts folder into game root", "scripts"),
                    ("scripts folder into game root", "scripts"),
                    ("Copier dans le dossier plugins", "plugins"))
        for text, value in examples:
            with self.subTest(text=text):
                result = analyze(text)
                self.assertEqual(result["folderHints"], [value])
                self.assertIn(value, result["explanation"])
                self.assertEqual(result["method"], "manual")
                self.assertFalse(result["safe"])
                self.assertNotIn("bin/", result["explanation"])
                self.assertEqual(guide.rules_for(["outil.asi"], result["method"]), [])
        self.assertEqual(analyze("Copy .ini into mods folder", names=["prefs.ini"])["destination"], "mods")
        proof = analyze("Copy .asi into plugins folder", names=["bin/plugins/outil.asi"])
        self.assertEqual(proof["reason"], "archive")
        self.assertEqual(proof["method"], "plugins")
        self.assertFalse(proof["safe"])

    def test_build_scripts_are_not_installers(self):
        install = "## Installation\nCopy exemple.asi into bin/plugins."
        original = analyze(install)
        for guide_text in ("## Build from source\nRun build.cmd\n" + install,
                           "## Build\n### Requirements\nRun build.cmd\n" + install,
                           install + "\n## Compilation\nExécuter compiler.bat",
                           install + "\nRun build.cmd to compile the project.",
                           "For developers, run make.bat.\n" + install):
            with self.subTest(text=guide_text):
                info = analyze(guide_text)
                self.assertEqual(info["method"], "plugins")
                self.assertTrue(info["safe"])
                self.assertEqual(info["guideHash"], original["guideHash"])
        build = install + "\n## Build\nRun tool.cmd"
        actual = analyze(build, names=["tool.cmd", "exemple.asi"])
        self.assertEqual(actual["documentedScripts"], [])
        self.assertEqual(actual["method"], "script")
        self.assertFalse(actual["safe"])
        self.assertEqual(analyze(install + "\nRun setup.cmd")["method"], "script")

    def test_nonstandard_paths_not_guessed(self):
        for text in (r"Copy to C:\App\mods", "Place files in mods/MonDossier/",
                     r"Copy into ..\bin\plugins", "Extract all to /bin/scripts",
                     r"Copier dans App\bin\plugins", "Copier dans mods / configuration",
                     "Copy into %HOME%/mods", "Install files into bin/scripts/extra",
                     "Copy to the custom mods folder"):
            with self.subTest(text=text):
                result = analyze(text)
                self.assertFalse(result["safe"])
                self.assertEqual(result["method"], "manual")
                self.assertEqual(result["destination"], "")
                self.assertEqual(guide.rules_for(["outil.asi"], result["method"]), [])
        self.assertFalse(analyze("Install from https://example.invalid/bin/plugins")["safe"])
        self.assertFalse(analyze("Copy to mods.\nCopy the library to C:/autre")["safe"])

    def test_archive_shape_and_exclusions(self):
        self.assertEqual(guide.classify("mods/bin/plugins/a.dll"), ("mods", "bin/plugins/a.dll"))
        self.assertEqual(guide.classify("bin/plugins/mods/file.ini"), ("plugins", "mods/file.ini"))
        self.assertEqual(guide.classify("pack/bin/scripts/page.cfg"), ("scripts", "page.cfg"))
        names = ["pack/mods/Projet/ressource.dat", "pack/bin/plugins/outil.asi",
                 "pack/bin/scripts/outil.dll", "pack/optional/plugin.dll", "pack/README.md"]
        result = analyze("Copier dans mods et bin/scripts.", names)
        self.assertEqual(result["method"], "multi")
        self.assertFalse(result["safe"])
        rules = guide.rules_for(names, "multi")
        self.assertEqual([r.get("destination") for r in rules],
                         ["mods/Projet", "bin/plugins", "bin/scripts", None, None])
        self.assertTrue(rules[-1]["exclude"] and rules[-2]["exclude"])
        self.assertEqual(guide.rules_for(["Projet/support.dat"], "mods")[0]["destination"], "mods/Projet")
        for mode in ("script", "manual", "auto", "download", "custom", "untrusted"):
            self.assertEqual(guide.rules_for(names, mode), [])

    def test_scripts_local_remote_and_mentioned(self):
        result = analyze("Run setup.cmd then copy files to mods", ["pack/setup.cmd", "outil.asi"])
        self.assertEqual(result["scripts"], ["pack/setup.cmd"])
        self.assertEqual(result["documentedScripts"], ["pack/setup.cmd"])
        self.assertFalse(result["safe"])
        self.assertEqual(result["method"], "script")
        self.assertEqual(analyze("Run unlisted.cmd", ["listed.cmd"])["documentedScripts"], [])
        self.assertEqual(analyze("Install using activate.bat")["method"], "script")
        first = analyze("Copy files to mods", assets=["outil.asi"])
        second = analyze("Copy files to mods", assets=["outil.asi", "init.bat"])
        self.assertEqual(second["method"], "script")
        self.assertEqual(second["scripts"], [])
        self.assertEqual(second["scriptAssets"], ["init.bat"])
        self.assertNotEqual(first["guideHash"], second["guideHash"])

    def test_safety_gates(self):
        step = "Copier dans bin/scripts"
        for info in (analyze(step, default=True), analyze(step, complete=False),
                     analyze(step, names=[]), analyze(step, names=["pack/bin/scripts/fichier.dll"]),
                     analyze(step, names=["optional/file.asi"]), analyze(step, names=["a.exe"]),
                     analyze(step, assets=["a.zip", "b.zip"]), analyze(step + "\nRun powershell."),
                     analyze(step + "\nAvant de lancer le jeu, sauvegarder les réglages."),
                     analyze(step + "\nRequires module X."), analyze(step + "\nNe pas remplacer le fichier.")):
            self.assertFalse(info["safe"])
            self.assertNotEqual(info["confidence"], "high")
        self.assertEqual(analyze("Bibliothèque autonome.", ["library.dll"])["method"], "download")
        self.assertFalse(analyze("Read the instructions.", ["mods/file.dll"])["safe"])
        self.assertFalse(analyze("The bin/plugins directory is an example.")["safe"])
        self.assertFalse(analyze("Copy to mods only if enabled.")["safe"])
        self.assertFalse(analyze("Standalone application. Copy to mods.", ["outil.dll"])["safe"])

    def test_guide_signature_cosmetic_and_asset_version(self):
        a = analyze("## Installation\nCopy fichier-v1.2.0.zip to mods.\n## Features\nLight theme.",
                    release="Improved appearance.", assets=["fichier-v1.2.0.zip"])
        b = analyze("## Installation\nCopy fichier-v1.3.0.zip to mods.\n## Features\nDark theme.",
                    release="Added icons.", assets=["fichier-v1.3.0.zip"])
        self.assertEqual(a["guideHash"], b["guideHash"])
        before = analyze("Copy file to mods.", release="Fixed a crash on launch.")
        after = analyze("Copy file to mods.", release="Amélioration des icônes.")
        self.assertTrue(before["safe"] and after["safe"])
        self.assertEqual(before["guideHash"], after["guideHash"])
        self.assertEqual(guide._asset_key("paquet-1.0.zip"), guide._asset_key("paquet-1.8.zip"))
        self.assertEqual(guide._asset_key("paquet-v1.zip"), guide._asset_key("paquet-v2.zip"))
        self.assertNotEqual(guide._asset_key("outil-x64.zip"), guide._asset_key("outil-x86.zip"))

    def test_change_detector_guards(self):
        def signature(release):
            return analyze("Copy files to mods", release=release)["guideHash"]
        old = signature("")
        for text in ("Requires support v2", "Copier dans bin/scripts", "Warning: do not overwrite",
                     "## Installation\nUse another directory.", "Run extra.cmd"):
            self.assertNotEqual(old, signature(text))
        self.assertNotEqual(signature("Requires library v1.2"), signature("Requires library v1.3"))
        self.assertNotEqual(signature("## Dependencies\n- Library 1.0"),
                            signature("## Dependencies\n- Library 2.0"))
        res = analyze("Copier dans mods.\n## Prérequis\n- Bibliothèque A\n## Avertissements\n- Gardez la configuration.")
        self.assertIn("- Bibliothèque A", res["dependencies"])
        self.assertIn("- Gardez la configuration.", res["warnings"])

    def test_urls_always_constructed_from_tag(self):
        called = []
        def reader(url, limit):
            called.append(url)
            if "/releases/tags/" in url:
                return json.dumps(dict(tag_name="v1.0+build", body="Publication", assets=[dict(name="mod.asi")]))
            if "/git/trees/" in url:
                return json.dumps(dict(tree=[
                    dict(type="blob", mode="100644", path="docs/install.md"),
                    dict(type="blob", mode="100644", path="../../private.md"),
                    dict(type="blob", mode="100644", path="https://example.invalid/README.md")]))
            return "Copy files to mods.\nhttps://example.invalid"
        record = guide.fetch("demo/mod", "v1.0+build", reader=reader)
        self.assertTrue(record["complete"])
        self.assertEqual(record["files"], ["mod.asi"])
        self.assertEqual(len(called), 3)
        self.assertTrue(called[-1].endswith("/v1.0%2Bbuild/docs/install.md"))
        self.assertTrue(all("example.invalid" not in request for request in called))
        for repo, tag in (("../../bad", "v1"), ("demo/mod", "../v1"), ("demo/mod", "x/y")):
            with self.assertRaises(ValueError):
                guide.fetch(repo, tag, reader)
        self.assertEqual(len(called), 3)

    def test_failed_or_truncated_sources_block_high(self):
        def offline(url, limit):
            raise OSError("déconnecté")
        for reader in (offline, lambda u, n: "{", lambda u, n: "[]"):
            self.assertFalse(guide.fetch("demo/mod", "v1", reader)["complete"])
        def long(url, limit):
            if "/releases/tags/" in url:
                return json.dumps(dict(tag_name="v1", body="x" * 60000 + "Requires another module"))
            if "/git/trees/" in url:
                return json.dumps(dict(tree=[dict(type="blob", mode="100644", path="README.md")]))
            return "Copy files to mods"
        doc = guide.fetch("demo/mod", "v1", long)
        self.assertFalse(doc["complete"])
        self.assertFalse(guide.analyze(doc, ["a.asi"])["safe"])
        result = analyze("Copy files to mods\n" + "x" * 1300 + "Warning.")
        self.assertFalse(result["complete"])
        self.assertFalse(result["safe"])

    def test_fallback_head_never_authorizes(self):
        def reader(url, size):
            if "/releases/tags/" in url: return json.dumps(dict(tag_name="v1"))
            if "/git/trees/" in url: return json.dumps(dict(tree=[dict(type="tree", path="docs")]))
            if "/HEAD/" in url: return "Copier dans mods"
            return ""
        result = guide.fetch("demo/mod", "v1", reader)
        self.assertTrue(result["default"])
        self.assertFalse(guide.analyze(result, ["a.dll"])["safe"])

    def test_names_and_inventory(self):
        for value in ("../file.dll", "mods/../other", "mods/C:/bad", "mods/file:stream", "//server/file"):
            with self.assertRaises(ValueError):
                guide.rules_for([value], "mods")
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            testfile = folder / "test.asi"
            testfile.write_bytes(b"synthetique")
            self.assertEqual(guide.entries(testfile), ["test.asi"])
            self.assertEqual(guide.entries(folder), ["test.asi"])

class ExternalProjects(unittest.TestCase):
    def test_browser_extension_mentions_plugins_without_being_a_mod(self):
        item=analyze("Browser extension for Firefox. Manage game plugins.",names=())
        self.assertEqual(item["kind"],"autre projet probable")
        self.assertEqual(item["method"],"download")
        self.assertFalse(item["safe"])
