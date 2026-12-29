"""Moteur 7.3 sur archives synthétiques, sans réseau ni chargement de code."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import inventory72 as inventory
import modengine72 as engine
import modguide72 as guide


MANUAL = "Manual installation: merge the scripts folder into bin/scripts."
PLUGINS = "Copy the module into bin/plugins."


def assess(names, text, *, notes="", **options):
    item = dict(docs={"README.md":text},release=notes,complete=True,files=["example.zip"])
    return guide.analyze(item,names,repo_type="mod",smart=True,**options)


def targets(info):
    return {r["source"]:r.get("destination") for r in info["proposedRules"]}


class Analysis(unittest.TestCase):
    def setUp(self):
        guard = patch.object(guide,"build_opener",side_effect=AssertionError("Réseau interdit"))
        guard.start()
        self.addCleanup(guard.stop)

    def test_explicit_anchor_under_nested_wrappers_preserves_resources(self):
        for root in ("pack-v2/win/portable/Manual  Installation", "LMB/manual-install",
                     "LARP/Installation", "manual_install/pack", "v2/demo/volumes/x64"):
            src = root+"/bin/ScRiPts/scripts/Projet/lib/helpers/module.luau"
            pic = root+"/bin/ScRiPts/scripts/Projet/resources/assets/icon.png"
            with self.subTest(root=root):
                result = assess([src,pic], MANUAL)
                self.assertEqual(targets(result),{src:"bin/scripts/Projet/lib/helpers",
                                                   pic:"bin/scripts/Projet/resources/assets"})
                self.assertTrue(result["smartEligible"], result["update"])

    def test_siblings_configs_and_resources(self):
        files = ["alpha.asi","alpha.ini","lib/support.dll","assets/fr/ui.png","src/tool.cpp","README.md"]
        result = assess(files, PLUGINS)
        self.assertTrue(result["smartEligible"])
        self.assertEqual(targets(result),{"alpha.asi":"bin/plugins","alpha.ini":"bin/plugins",
                         "lib/support.dll":"bin/plugins/lib","assets/fr/ui.png":"bin/plugins/assets/fr",
                         "src/tool.cpp":None,"README.md":None})
        mixed = assess(["a.asi","b.luau","lib/support.dll"],"Mod for LMB.")
        self.assertFalse(mixed["smartEligible"])
        self.assertIn("partial",mixed["update"]["codes"])

    def test_manual_installation_and_tools(self):
        body = "Manual Installation/scripts/lib/a.luau"
        manual = assess([body,"setup.cmd"],MANUAL)
        self.assertTrue(manual["smartEligible"])
        self.assertEqual(manual["ignoredInstallers"],["setup.cmd"])
        self.assertIsNone(targets(manual)["setup.cmd"])
        self.assertFalse(manual["scripts"])
        by_hand = assess(["plugins/unit.asi","setup.exe"],
                         "Run setup.exe or copy the plugins folder by hand into bin/plugins.")
        self.assertTrue(by_hand["smartEligible"])
        for warning in ("Run setup.cmd first.", "The installer is mandatory.", "Then run setup.cmd."):
            with self.subTest(warning=warning):
                result = assess([body,"setup.cmd"],MANUAL+"\n"+warning)
                self.assertFalse(result["smartEligible"])
                self.assertEqual(result["method"],"script")
        for extra in ("Manual Installation/setup.cmd","tool.exe"):
            result = assess([body,extra],"Run the installer.")
            self.assertFalse(result["smartEligible"])

    def test_manual_option_for_new_installs_is_not_an_upgrade_approval(self):
        names=["bundle/setup.cmd","bundle/scripts/main.luau","bundle/source/support.h"]
        info=assess(names,"For a new installation, copy the extracted scripts folder into bin/scripts.\n"
                          "For upgrades, run setup.cmd.")
        self.assertEqual(targets(info),{"bundle/setup.cmd":None,"bundle/source/support.h":None,
                                        "bundle/scripts/main.luau":"bin/scripts"})
        self.assertFalse(info["smartEligible"])
        rejected=assess(names,"Do not copy the scripts folder by hand. Run setup.cmd.")
        self.assertFalse(rejected["smartEligible"])
        self.assertEqual(rejected["method"],"script")
        unrelated=assess(names,"Copy the scripts folder into bin/scripts. Run setup.cmd.\nTo uninstall, remove by hand.")
        self.assertFalse(unrelated["smartEligible"])
        self.assertEqual(unrelated["method"],"script")

    def test_explicit_tag_folder_is_preview_only_when_launcher_has_its_own_guide(self):
        names=["plugins/alpha.asi","plugins/alpha.ini","plugins/resources/icon.png","extras.zip"]
        info=assess(names,"Run setup.exe to install the launcher.",notes=(
            "Copy the plugins folder into the host. Move old files and check your configuration."))
        self.assertEqual(targets(info),{"plugins/alpha.asi":"bin/plugins","plugins/alpha.ini":"bin/plugins",
                                       "plugins/resources/icon.png":"bin/plugins/resources","extras.zip":None})
        self.assertFalse(info["smartEligible"])
        self.assertTrue(info["update"]["blockCopy"])
        blocked=assess(["plugins/alpha.asi","plugins/helper.exe"],"Run setup.cmd to update.",
                       notes="Copy the plugins folder into the host.")
        self.assertEqual(blocked["method"],"script")

    def test_gameplay_and_unrelated_rollback_are_not_installation_steps(self):
        text=("## Missions\nThe player needs a key to unlock the door.\n"
              "## What's changed\nCareer reset verifies that preferences were reset with the career.\n"
              "Driver controls. Profile resets require a fresh confirmation for the player.\n"
              "## Installation\nCopy files into bin/plugins.\n"
              "## Rollback\nFor a fresh install, remove only unchanged files introduced by this package.\n"
              "## Future branch naming\nA branch migration is under review.")
        result=assess(["alpha.asi"],text)
        self.assertIn("The player needs a key",result["guide"])
        self.assertFalse(result["dependencies"])
        self.assertFalse(set(result["update"]["codes"]) & {"clean","remove","reset","migration"})
        for warning in ("Update requires a fresh install.","Please reset your player profile.",
                        "A new dependency is required to upgrade.","Back up your player's progress."):
            info=assess(["alpha.asi"],text,notes="## Gameplay\n"+warning)
            self.assertFalse(info["smartEligible"],warning)

    def test_conflicts_resources_and_extensions(self):
        for names in (["scripts/plugin.asi"], ["resources/plugins/module.asi"],
                      ["one/plugins/a.asi","two/plugins/A.asi"], ["manifest.json","plugin.asi"],
                      ["optional/variant.asi","plugin.asi"], ["plugins/extra.lua","plugins/tool.asi"]):
            with self.subTest(files=names):
                self.assertFalse(assess(names,PLUGINS)["smartEligible"])
        for name in ("../scripts/test.luau","D:\\test.asi","scripts/module.asi:info"):
            with self.assertRaises(ValueError):
                assess([name],PLUGINS)

    def test_version_evidence_and_unmet_requirements(self):
        names=["module.asi"]
        for constraint, version, ok in [
                ("Requires Example 1.2.3.", "1.2.3", True),
                ("Requires Example 1.2.3.", "1.3", False),
                ("Requires Example 1.2.3 or later.", "1.10.0", True),
                ("Requires Example 1.2.3 or later.", "1.2.2", False),
                ("Requires Example 1.2.3 and anything else.", "1.2.3", False)]:
            with self.subTest(constraint=constraint,version=version):
                result=assess(names,PLUGINS+"\n"+constraint,runtime={"example":version})
                self.assertEqual(result["smartEligible"],ok)

    def test_wiki_cannot_grant_permissions_or_redirect_reads(self):
        requests=[]
        def reader(url,limit):
            requests.append(url)
            self.assertTrue(url.startswith("https://raw.githubusercontent.com/wiki/demo/example/"))
            if url.endswith("/Home.md"):
                return "[[Installation]]\n[Upgrade](https://other.invalid/Upgrade)\n[read](../README)"
            self.assertTrue(url.endswith("/Installation.md"))
            return PLUGINS
        original=dict(complete=True,docs={"README.md":"A mod."},files=["a.zip"])
        enriched=guide.supplement(original,"demo/example",reader)
        self.assertNotIn("wiki",original)
        self.assertTrue(enriched["wikiComplete"])
        self.assertEqual(len(requests),2)
        self.assertEqual(guide.supplement(enriched,"demo/example",reader),enriched)
        self.assertEqual(len(requests),2)
        self.assertFalse(guide.analyze(enriched,["a.asi"],smart=True)["smartEligible"])
        original["docs"]["README.md"]=PLUGINS
        for value in ("Delete previous version.","Requires Example 1.0.0.","Run setup.cmd"):
            result=guide.supplement(original,"demo/example",lambda *_:value)
            self.assertFalse(guide.analyze(result,["a.asi"],smart=True)["smartEligible"])
        def disconnected(*args):
            raise OSError("Offline")
        incomplete=guide.supplement(original,"demo/example",disconnected)
        self.assertFalse(incomplete["wikiComplete"])
        self.assertFalse(guide.analyze(incomplete,["a.asi"],smart=True)["smartEligible"])

    def test_upgrade_constraints_and_historical_gaps(self):
        for note in ("First install v1.2.3.", "Passer obligatoirement par la version 2.3.",
                     "Ne pas installer par-dessus l’ancienne version.", "Delete previous version.",
                     "Clean install required.", "Reset configuration.", "Breaking changes.",
                     "Requires a new dependency.", "Only replace the library.",
                     "Ne remplacer que le fichier .asi."):
            with self.subTest(note=note):
                info=assess(["module.asi"],PLUGINS,intermediate=[dict(tag="v2",complete=True,release=note)])
                self.assertFalse(info["smartEligible"])
                self.assertTrue(any(c["tag"]=="v2" for c in info["update"]["evidence"]))
        for history in ([("v1",1),("v2",2),("v3",2)], [("v1",1),("v2",2),("v2",3),("v3",4)]):
            row={"releases":[dict(tag=tag,at=at) for tag,at in history]}
            result=guide.intermediate_guides(row,"v3","v1",lambda tag:self.fail("Historique ambigu"))
            self.assertFalse(result[0]["complete"])


class Transactions(unittest.TestCase):
    repo="demo/exemple"

    def setUp(self):
        area=tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        root=Path(area.name)
        self.game=root/"game"
        self.game.mkdir()
        self.source=root/"package"
        self.source.mkdir()
        self.pc=engine.Manager(self.game,root/"vault",game_open=lambda:False)

    def write(self, name, data=b"synth", *, game=False):
        target=(self.game if game else self.source)/name
        target.parent.mkdir(exist_ok=True,parents=True)
        target.write_bytes(data)
        return target

    def prepare(self, version="v1", text=PLUGINS, *, proof=True):
        info=assess(guide.entries(self.source),text)
        plan=self.pc.plan(self.repo,version,self.source,info["proposedRules"],
                          proof=engine._scan(self.source)[2] if proof else None,
                          ignored_installers=info["ignoredInstallers"], guide=info["guideHash"])
        return plan,info

    def commit(self,plan,info):
        return self.pc.install(plan,approved=plan["signature"],autonomous=info)

    def test_two_layouts_same_files_restore_and_protect_data(self):
        plugin="scripts/pack/lib/demo.luau"
        self.write("Manual Installation/"+plugin)
        self.write("Manual Installation/scripts/.data/save.json",b"default")
        self.write("Manual Installation/scripts/pack/options.ini",b"default")
        self.write("setup.ps1",b"ignored")
        personal=self.write("bin/scripts/pack/options.ini",b"settings",game=True)
        progress=self.write("bin/scripts/.data/save.json",b"progress",game=True)
        plan,info=self.prepare(text=MANUAL)
        self.assertTrue(self.pc.autonomous(plan,info))
        self.assertTrue(self.commit(plan,info)["verified"])
        self.assertFalse(list(self.game.rglob("*.ps1")))
        self.source=self.source/"Manual Installation"
        self.write(plugin,b"v2")
        plan,info=self.prepare("v2",MANUAL)
        self.assertIn("structure",plan["changes"])
        self.assertTrue(self.pc.autonomous(plan,info))
        self.assertEqual(self.commit(plan,info)["version"],"v2")
        self.assertEqual((self.game/"bin"/plugin).read_bytes(),b"v2")
        self.assertEqual(self.pc.restore(self.repo)["version"],"v1")
        self.assertEqual((self.game/"bin"/plugin).read_bytes(),b"synth")
        self.assertEqual(personal.read_bytes(),b"settings")
        self.assertEqual(progress.read_bytes(),b"progress")

    def test_refuse_missing_proof_changed_plan_and_open_game(self):
        src=self.write("module.asi")
        plan,info=self.prepare(proof=False)
        self.assertFalse(self.pc.autonomous(plan,info))
        with self.assertRaises(engine.Blocked):
            self.commit(plan,info)
        plan,info=self.prepare()
        self.assertTrue(self.pc.autonomous(plan,info))
        self.pc.game_open=lambda:True
        with self.assertRaises(engine.Blocked):
            self.commit(plan,info)
        self.pc.game_open=lambda:False
        src.write_bytes(b"changed")
        with self.assertRaises(engine.Blocked):
            self.commit(plan,info)
        self.assertFalse(list(self.game.iterdir()))

    def test_external_rewrite_cannot_be_substituted_for_local_rules(self):
        self.write("module.asi")
        _,info=self.prepare()
        info["proposedRules"]=[dict(source="module.asi",destination="mods")]
        plan=self.pc.plan(self.repo,"v1",self.source,info["proposedRules"],
                          proof=engine._scan(self.source)[2],guide=info["guideHash"])
        self.assertFalse(self.pc.autonomous(plan,info))
        with self.assertRaises(engine.Blocked):
            self.commit(plan,info)
        self.assertFalse(list(self.game.iterdir()))

    def test_refuse_unknown_components_conflicting_targets_and_removals(self):
        self.write("a.asi")
        second=self.write("b.asi")
        other=self.write("mods/pkg/a.asi",b"existing",game=True)
        plan,info=self.prepare()
        self.assertFalse(self.pc.autonomous(plan,info))
        other.unlink()
        self.commit(*self.prepare())
        second.unlink()
        plan,info=self.prepare("v2")
        self.assertFalse(self.pc.autonomous(plan,info))
        with self.assertRaises(engine.Blocked):
            self.commit(plan,info)
        self.assertTrue((self.game/"bin/plugins/b.asi").is_file())
        self.write("unknown.drv")
        self.write("b.asi")
        self.assertFalse(self.pc.autonomous(*self.prepare("v2")))

    def test_adopt_only_certain_unshared_files_then_recheck(self):
        src=self.write("plugins/a.asi")
        installed=self.write("bin/plugins/a.asi",game=True)
        ref=dict(repo=self.repo,tag="v1",source=str(self.source),proof=engine._scan(self.source)[2])
        report=inventory.scan(self.pc,[ref])
        self.assertEqual(inventory.certain(report),[self.repo])
        uncertain=inventory.scan(self.pc,[ref],declared={self.repo:"v2"})
        self.assertFalse(inventory.certain(uncertain))
        with self.assertRaises(engine.Blocked):
            inventory.adopt(self.pc,uncertain,[self.repo],autonomous=True)
        installed.write_bytes(b"edited")
        with self.assertRaises(engine.Blocked):
            inventory.adopt(self.pc,report,[self.repo],autonomous=True)
        installed.write_bytes(src.read_bytes())
        result=inventory.adopt(self.pc,report,inventory.certain(report),autonomous=True)
        self.assertTrue(result[self.repo]["verified"])
        self.assertEqual(result[self.repo]["backups"],1)

    def test_incompatible_versions_of_shared_component(self):
        self.write("plugins/lib.dll")
        self.write("plugins/tool.asi")
        self.write("bin/plugins/lib.dll",game=True)
        self.write("bin/plugins/tool.asi",game=True)
        ref=dict(repo=self.repo,tag="v1",source=str(self.source),proof=engine._scan(self.source)[2])
        second=self.source.parent/"second"
        second.mkdir()
        (second/"lib.dll").write_bytes(b"other")
        ref2=dict(repo="demo/second",tag="v2",source=str(second),proof=engine._scan(second)[2],
                  rules=[dict(source="lib.dll",destination="bin/plugins")])
        report=inventory.scan(self.pc,[ref,ref2])
        self.assertFalse(inventory.certain(report))
        self.assertEqual(report["matches"][self.repo]["state"],"conflict")
        self.assertFalse(inventory.certain(inventory.scan(self.pc,[ref])))

    def test_outdated_rules_cannot_hide_a_missing_component(self):
        self.write("plugins/main.asi")
        self.write("plugins/second.asi")
        self.write("bin/plugins/main.asi",game=True)
        ref=dict(repo=self.repo,tag="v1",source=str(self.source),proof=engine._scan(self.source)[2],
                 rules=[dict(source="plugins/main.asi",destination="bin/plugins")])
        report=inventory.scan(self.pc,[ref])
        self.assertFalse(inventory.certain(report))
        with self.assertRaises(engine.Blocked):
            inventory.adopt(self.pc,report,[self.repo],autonomous=True)
