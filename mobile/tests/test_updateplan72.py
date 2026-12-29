"""Cas de mise à jour sur archives fictives, sans accès au PC actif ni à GitHub."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import modguide72 as g


def analyze(files, notes="", instructions="", **options):
    doc = dict(tag="v3", release=notes, docs={"INSTALL.md":instructions}, complete=True)
    return g.analyze(doc, files, repo_type="mod", **options)


def routes(result):
    return {r["source"]: r.get("destination") for r in result["proposedRules"]}


class Updates(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(g, "build_opener", side_effect=AssertionError("Réseau interdit")))

    def test_multi_folder_preserves_resources_and_real_names(self):
        expected = {
            "Bundle-v2/PLUGINS/Tool.ASI": "bin/plugins",
            "Bundle-v2/PLUGINS/Tool.ini": "bin/plugins",
            "Bundle-v2/PLUGINS/resources/fonts/f.ttf": "bin/plugins/resources/fonts",
            "Bundle-v2/Scripts/Tool.luau": "bin/scripts",
            "Bundle-v2/Scripts/package/lib/helpers.luau": "bin/scripts/package/lib",
            "Bundle-v2/Scripts/package/media/asset.png": "bin/scripts/package/media",
            "Bundle-v2/Scripts/.data/profile.json": None,
            "Bundle-v2/Scripts/package/data/save.data": None,
            "Bundle-v2/MODS/Tool/textures/model.png": "mods/Tool/textures",
            "Bundle-v2/MODS/Tool/config/preferences.json": "mods/Tool/config",
            "Bundle-v2/MODS/Tool/README.txt": None,
        }
        info=analyze(expected, "Merge into the existing folders.")
        self.assertEqual(routes(info), expected)
        self.assertEqual(info["method"],"multi")
        self.assertEqual(info["update"]["kind"], "merge")
        self.assertFalse(info["safe"])

    def test_structure_no_duplicate_destination(self):
        for name,method in [("pack/plugins/a.asi","plugins"),("pack/scripts/a.luau","scripts"),
                            ("pack/bin/plugins/a.asi","plugins"), ("plugins/plugins/a.asi","plugins"),
                            ("mods/mods/a.dll","mods"),("bin/bin/scripts/a.luau","scripts"),
                            ("bin/Plugins/bin/Plugins/a.asi","plugins")]:
            with self.subTest(path=name):
                self.assertEqual(routes(analyze([name]))[name],g.DEST[method])
        self.assertIsNone(g.classify("resources/plugins/plugin.asi"))
        self.assertIsNone(g.classify("data/scripts/a.lua"))
        conflict = analyze(["one/plugins/x.asi", "two/plugins/X.asi"])
        self.assertTrue(conflict["update"]["blockAuto"])
        self.assertIn("structure", [k for k,v in g._REASONS.items() if v in conflict["update"]["alerts"]])

    def test_single_file_sidecars_and_ambiguous_pairs(self):
        self.assertEqual(routes(analyze(["unit.luau"])), {"unit.luau":"bin/scripts"})
        self.assertEqual(routes(analyze(["plug.asi"])), {"plug.asi":"bin/plugins"})
        self.assertEqual(routes(analyze(["saved_outfits.asi"])), {"saved_outfits.asi":"bin/plugins"})
        self.assertEqual(routes(analyze(["main.asi","main.ini","main.txt","other.txt","main.data"])),
                         {"main.asi":"bin/plugins","main.ini":"bin/plugins","main.txt":"bin/plugins",
                          "other.txt":None,"main.data":None})
        info=analyze(["a.asi","a.ini","b.luau","b.xml","unknown.json"])
        self.assertEqual(routes(info), {"a.asi":"bin/plugins","a.ini":"bin/plugins",
                                       "b.luau":"bin/scripts","b.xml":"bin/scripts","unknown.json":None})
        self.assertTrue(info["update"]["blockAuto"])
        self.assertFalse(routes(analyze(["unknown.dll"])))
        self.assertFalse(routes(analyze(["world.pak"])))

    def test_lua_requires_guide(self):
        for files in (["addon.lua"],["scripts/addon.lua"]):
            result = analyze(files)
            self.assertTrue(result["update"]["blockCopy"])
            self.assertFalse(result["safe"])
            self.assertFalse(any(routes(result).values()))
        ok = analyze(["addon.lua"], instructions="Copy addon.lua into bin/scripts.")
        self.assertTrue(ok["luaConfirmed"])
        self.assertEqual(routes(ok)["addon.lua"], "bin/scripts")
        denied = analyze(["addon.lua"], instructions="Never copy addon.lua into bin/scripts.")
        self.assertFalse(denied["luaConfirmed"])
        self.assertTrue(denied["update"]["blockCopy"])
        extra = analyze(["addon.lua","unknown.lua"], instructions="Copy addon.lua into bin/scripts.")
        self.assertTrue(extra["update"]["blockCopy"])
        all_files = analyze(["first.lua","second.lua"], instructions="Copy all .lua files into bin/scripts.")
        self.assertTrue(all_files["luaConfirmed"])

    def test_text_role_and_confirmed_mod_hints(self):
        names = ["core.asi", "preset.txt", "notes.txt", "README.txt"]
        info = analyze(names, instructions="Copy core.asi and preset.txt into bin/plugins.")
        self.assertEqual(routes(info), {"core.asi":"bin/plugins","preset.txt":"bin/plugins",
                                        "notes.txt":None,"README.txt":None})
        hinted = analyze(["core.asi"], instructions="Copy the .asi file into the plugins folder.")
        self.assertEqual(routes(hinted), {"core.asi":"bin/plugins"})
        self.assertFalse(hinted["safe"])
        self.assertFalse(routes(analyze(["unit.luau"],instructions="Copy into the plugins folder.")))

    def test_large_guide_retains_excerpt_but_no_automatic_approval(self):
        doc = "Copy the .asi to bin/plugins.\n" + "\n"*4100 + "Full reinstall required."
        result = analyze(["unit.asi"], instructions=doc)
        self.assertFalse(result["complete"])
        self.assertFalse(result["safe"])
        self.assertIn("Full reinstall required.", result["guide"])
        older = dict(tag="v2", complete=True, docs={"README.md":doc})
        result = analyze(["unit.asi"], "Copy into bin/plugins.", intermediate=[older])
        self.assertIn("missing", result["update"]["codes"])
        self.assertTrue(result["update"]["blockCopy"])

    def test_previous_verified_directories_and_contradictions(self):
        paths={"mods/existing/component.dll":"sha"}
        result=analyze(["component.dll"],owned=paths)
        self.assertEqual(routes(result)["component.dll"],"mods/existing")
        changed=analyze(["component.dll"], instructions="Copy into bin/plugins.",owned=paths)
        self.assertTrue(changed["update"]["blockAuto"])
        self.assertFalse(changed["safe"])
        changed=analyze(["scripts/a.luau"],instructions="Copy into bin/plugins.")
        self.assertTrue(changed["update"]["blockAuto"])
        self.assertNotIn("bin/plugins",routes(changed).values())

    def test_non_mod_never_receives_a_mod_folder(self):
        for kind in ("extension","windows","tools","other","watch","unknown"):
            info=g.analyze(dict(complete=True,release="Copy into bin/plugins."),
                           ["scripts/tool.luau","game.asi"],repo_type=kind)
            self.assertEqual((info["method"],info["proposedRules"],info["safe"]),("download",[],False))

    def test_signal_evidence_bilingual(self):
        for notes,key in [
                ("A clean reinstall is required.", "clean"),
                ("Réinstallation complète obligatoire.", "clean"),
                ("Extract on top of the existing installation.", "replace"),
                ("Remplacez uniquement le fichier ASI.", "asi"),
                ("Only replace the .asi file.", "asi"),
                ("Fusionner avec les dossiers existants.", "merge"),
                ("Delete the previous version.", "remove"),
                ("Supprimer les anciens fichiers.", "remove"),
                ("Reset your settings.", "reset"),
                ("Réinitialiser les paramètres.", "reset"),
                ("New mandatory dependency.", "dependency"),
                ("Nouvelle dépendance obligatoire.", "dependency"),
                ("Update SDK to 2.0.", "dependency"),
                ("Mettez à jour SDK avant l’installation.", "dependency"),
                ("New installation folder.", "destination"),
                ("Enregistrer dans le nouveau dossier.", "destination"),
                ("Back up your progress.", "backup"),
                ("Sauvegarde de progression nécessaire.", "backup"),
                ("Not compatible with earlier versions.", "migration"),
                ("Incompatible avec 1.0.", "migration"),
                ("Run Install.bat.", "script"),
                ("Exécuter le programme setup.exe.", "script"),
                ("Migrate your profile first.", "migration"),
                ("Install v2.1 before updating.", "step"),
                ("Installez d’abord la version 2.0.", "step"),
                ("Étape intermédiaire obligatoire.", "step"),
                ("Update your settings.", "config")]:
            with self.subTest(notes=notes):
                decision=analyze(["unit.asi"],notes)["update"]
                self.assertIn(key, [item["reason"] for item in decision["evidence"]])
                self.assertTrue(any(item["source"]=="Notes de publication" and item["excerpt"]==notes
                                    for item in decision["evidence"]))
                if key in ("clean","step","reset","script","remove","migration"):
                    self.assertTrue(decision["blockCopy"])

    def test_clean_install_alone_is_not_a_third_party_dependency(self):
        for line in ("A clean install is required.", "Fresh install mandatory!",
                     "Réinstallation complète obligatoire.", "Reinstall required."):
            result = analyze(["tool.asi"], line, "Copy all files into bin/plugins.")
            self.assertEqual(result["update"]["codes"], ["clean", "replace"])
            self.assertFalse(result["dependencies"])
            self.assertTrue(result["update"]["blockCopy"])
        for line in ("A clean install is required with another dependency.",
                     "Réinstallation complète obligatoire. Installer un prérequis."):
            result = analyze(["tool.asi"], line)
            self.assertTrue(result["dependencies"])

    def test_uninstallation_section_is_not_an_order(self):
        result=analyze(["bin/plugins/module.asi"],instructions="## Installation\nCopy to bin/plugins.\n"
                       "## Uninstall\nDelete the previous module.asi.")
        self.assertFalse(result["update"]["blockCopy"])
        self.assertNotEqual(result["update"]["kind"],"clean")
        result=analyze(["unit.asi"],"No clean installation required.")
        self.assertNotEqual(result["update"]["kind"],"clean")
        self.assertFalse(result["safe"])
        result=analyze(["unit.asi"],"A fresh install is required. To uninstall, delete the files.")
        self.assertEqual(result["update"]["kind"],"clean")
        self.assertTrue(result["update"]["requiresConsent"])
        for line in ("To uninstall, remove the files. A clean install is required.",
                     "## Uninstall\nRemove the old file.\n**Update**\nReinstall the mod.",
                     "## Désinstallation\nPour retirer le module, suivre le guide.\nRéinstallez le module."):
            result = analyze(["unit.asi"], instructions=line)
            self.assertEqual(result["update"]["kind"], "clean")
            self.assertTrue(result["update"]["blockCopy"])

    def test_explicit_restrictions_and_extraneous_instructions_stop_automation(self):
        for line in ("Never copy to bin/plugins.", "Avoid copying into bin/plugins.",
                     "Only replace the .asi then rename the folder.", "Only replace the .asi then reboot."):
            with self.subTest(line=line):
                result = analyze(["unit.asi"], line, "Copy into bin/plugins.")
                self.assertFalse(result["safe"])
                self.assertNotEqual(result["update"]["kind"], "replace")

    def test_asi_only(self):
        update=analyze(["tool.asi","tool.ini","manual.txt"], "Replace only the .asi.", "Copy into bin/plugins.")
        self.assertEqual(routes(update),{"tool.asi":"bin/plugins","tool.ini":None,"manual.txt":None})
        self.assertEqual(update["update"]["kind"],"replace")
        self.assertTrue(update["update"]["asiOnly"])
        self.assertTrue(update["safe"])
        self.assertFalse(analyze(["tool.asi","other.asi"], "Replace only the .asi.")["safe"])

    def test_installer_present_and_explicit(self):
        for ext in ("cmd","bat","exe"):
            name="Setup."+ext
            info=analyze(["pack/"+name, "Remove.cmd","plug.asi"],"Run "+name)
            self.assertEqual(info["recommendedInstaller"], "pack/"+name)
            self.assertEqual(info["update"]["kind"],"script")
            self.assertTrue(info["update"]["blockCopy"])
            self.assertFalse(info["safe"])
        self.assertIsNone(analyze(["setup.cmd"],"Never run setup.cmd.")["recommendedInstaller"])
        self.assertIsNone(analyze(["other.exe"],"Run setup.exe.")["recommendedInstaller"])
        self.assertIsNone(analyze(["setup.exe"],"Copy setup.exe to a folder.\nRun old-setup.exe.")["recommendedInstaller"])
        self.assertIsNone(analyze(["setup.cmd","other/setup.cmd"],"Run setup.cmd.")["recommendedInstaller"])

    def test_skipped_versions_oldest_first(self):
        releases=[dict(at=i,tag="v"+str(i)) for i in [3,1,4,2]]
        called=[]
        def get(tag):
            called.append(tag)
            return dict(tag=tag,complete=True,release="Install v2 first." if tag=="v2" else "Added a new button.")
        records=g.intermediate_guides({"releases":releases},"v4","v1",get)
        self.assertEqual(called,["v2","v3"])
        result=analyze(["unit.asi"],"Copy into bin/plugins.",intermediate=records)
        self.assertTrue(result["update"]["blockCopy"])
        self.assertFalse(result["safe"])
        self.assertEqual([x["tag"] for x in result["update"]["evidence"] if x["reason"]=="step"],["v2"])
        self.assertNotEqual(result["guideHash"],analyze(["unit.asi"],"Copy into bin/plugins.")["guideHash"])

    def test_version_unavailable_or_missing(self):
        items=dict(releases=[dict(at=i,tag="v"+str(i)) for i in [1,2,3]])
        for load in [lambda tag:None,lambda tag:{"tag":"another","complete":True},lambda tag:{"complete":False}]:
            missing=g.intermediate_guides(items,"v3","v1",load)
            result=analyze(["unit.asi"],"Copy into bin/plugins.",intermediate=missing)
            self.assertTrue(result["update"]["blockCopy"])
            self.assertFalse(result["safe"])
        self.assertFalse(g.intermediate_guides(items,"v3","v2",lambda _:self.fail()))
        self.assertTrue(g.intermediate_guides(items,"v3","v0",lambda _:self.fail()))

    def test_reinstall_plan_only_inventory_files(self):
        guide=analyze(["module.asi"],"Réinstallation complète nécessaire. Requires SDK 2.")
        previous=["bin/plugins/old.asi","bin/plugins/module.asi","bin/plugins/settings.ini",
                  "bin/scripts/.data/state.dat","bin/scripts/player.data"]
        plan=dict(files=[dict(action=act,destination=name) for act,name in [
            ("replace","bin/plugins/module.asi"),("replace","bin/plugins/other.dll"),
            ("copy","bin/plugins/new.asi"),("keep","bin/plugins/settings.ini")]])
        result=g.reinstall_plan(guide,plan,previous)
        self.assertEqual(result["remove"],["bin/plugins/old.asi"])
        self.assertEqual(result["replace"],["bin/plugins/module.asi"])
        self.assertEqual(result["protected"],["bin/plugins/other.dll"])
        self.assertEqual(result["add"],["bin/plugins/new.asi"])
        self.assertNotIn("bin/plugins/settings.ini",result["remove"])
        self.assertEqual(set(result["progress"]),set(previous[3:]))
        self.assertTrue(result["dependencies"])
        self.assertTrue(result["requiresConsent"])
        plan["files"].append(dict(action="remove",destination="bin/plugins/old.asi"))
        self.assertEqual(g.reinstall_plan(guide,plan,previous)["remove"],result["remove"])
        plan["files"][-1]["action"]="conflict"
        self.assertFalse(g.reinstall_plan(guide,plan,previous)["remove"])

    def test_multifile_selection_never_includes_optional_or_variants(self):
        old=["Tool-v1.0.2.zip","assets-1.0.2.zip","optional.asi","Tool-v1.0.2-x64.zip","ignore.json"]
        choices=[dict(file=f,role=r) for f,r in zip(old,["primary","required","optional","variant","ignore"])]
        choices[0]["destination"]="bin/plugins"
        policy=g.asset_rules(old,choices,"v1.0.2")
        new=[n.replace("1.0.2","2.0.0") for n in old]
        good=g.resolve_assets(new,policy,"v2.0.0")
        self.assertTrue(good["ready"])
        self.assertEqual(good["selected"],[new[1],new[0]])
        self.assertEqual(good["destinations"],{new[0]:"bin/plugins"})
        for changed in [new[1:],new[:1]+new[2:],new+["untrusted.dll"],
                        [n.replace("x64","x86") for n in new]]:
            resolved=g.resolve_assets(changed,policy,"v2.0.0")
            self.assertFalse(resolved["selected"])
            self.assertTrue(resolved["changed"])
        with self.assertRaises(ValueError):
            g.asset_rules(old,choices[:-1],"v1.0.2")
        choices[0]["destination"]="../escape"
        with self.assertRaises(ValueError):
            g.asset_rules(old,choices,"v1.0.2")

    def test_multifile_never_guesses_an_embedded_version(self):
        old=["Module-1.0.10.zip","extra-1.0.1.4.zip"]
        roles=[dict(file=old[0],role="primary"),dict(file=old[1],role="required")]
        policy=g.asset_rules(old,roles,"v1.0.1")
        self.assertTrue(g.resolve_assets(old,policy,"v2.0.0")["ready"])
        self.assertFalse(g.resolve_assets(["Module-2.0.00.zip","extra-2.0.0.4.zip"],policy,"v2.0.0")["ready"])
        self.assertEqual(g._retag("a-1.0-b1.0.zip","v1.0","v2.0"),"a-1.0-b1.0.zip")
        self.assertEqual(g._retag("a-alpha.zip","valpha","vbeta"),"a-alpha.zip")
        self.assertEqual(g._retag("a+1.0(x64).zip","v1.0","v2.0"),"a+1.0(x64).zip")

    def test_asset_signature_version_only_and_replaced_variant(self):
        def signed(tag,primary):
            names=["pack-" + tag + ".zip","other-" + tag + ".zip"]
            selection=dict(ready=True,selected=[names[primary]])
            return g.analyze(dict(files=names,complete=True,release="Copy to bin/plugins."),
                             ["tool.asi"],repo_type="mod",selection=selection)
        first = signed("v1",0)
        self.assertTrue(first["safe"])
        self.assertEqual(first["guideHash"],signed("v2",0)["guideHash"])
        self.assertNotEqual(first["guideHash"],signed("v1",1)["guideHash"])
        self.assertTrue(analyze(["unit.asi"],selection={"ready":True,"selected":["new.bin"]})["update"]["blockCopy"])

    def test_asset_destination_and_dangerous_roles_refused(self):
        for item in [{"file":"Run.cmd","role":"primary"}, {"file":"inst.exe","role":"primary"},
                     {"file":"safe.asi","role":"primary","destination":"D:/other"},
                     {"file":"safe.asi","role":"primary","destination":"../outside"}]:
            with self.assertRaises(ValueError):
                g.asset_rules([item["file"]], [item])
