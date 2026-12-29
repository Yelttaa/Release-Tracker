"""Vérification locale des exigences de copie. Aucun fichier du jeu n'est utilisé."""
from pathlib import Path
import hashlib
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import modguide72 as guide


def environment(**patch):
    return dict(dict(game="1.2.3.4",runner="1.4.0",lmb="0.9.0",loader=True,
                components={"runner_core.dll":True,"hook.dll":True,"helper.asi":True},
                enabled={"helper.asi":True}),**patch)


def example(*payload, luau=False):
    prerequisite = ("Runner 1.2.0 or newer, with its Luau runtime (plugins/helper.asi) enabled."
                    if luau else "Runner with its hook.dll (it is in the Runner package). Tested with Runner 0.9.0.")
    guide_text = f"""## Requirements
- Test Title v1.2.3.4, played on PC with a runner that loads Runner.
- {prerequisite}
- Your own copy of the game.
## Install
Easy way:
1. Close the game and extract the whole zip anywhere.
2. Double-click install.cmd. It copies the {len(payload)} files below, nothing else.
On update it keeps your settings.
By hand:
1. Close the game.
2. Find your Runner folder: the one that contains runner_core.dll and plugins/
   (LMB: the bin folder).
3. Copy the plugins and scripts folders from this zip into it, so you get:
"""+"\n".join(payload)
    record = dict(tag="v2.0.0",complete=True,files=["example.zip"],docs={"README.md":guide_text},
                  release="To update: close the game, extract the zip and run install.cmd, "
                          "or copy plugins/demo.asi by hand (see README). Needs Test Title v1.2.3.4 with Runner.")
    names = ["pack/"+n for n in payload]+["pack/install.cmd","pack/setup.ps1","pack/src/build.bat"]
    return record,names


def review(record,names,runtime=None,**options):
    return guide.analyze(record,names,repo_type="mod",smart=True,runtime=runtime,**options)


def copied(info):
    return [r["source"] for r in info["proposedRules"] if r.get("destination")]


class PackagedNotes(unittest.TestCase):
    sample="""Example Pack 1.3.0 - beta 1
===========================
A test version. You need Example Pack v1.2.0 installed. This replaces one file.

Install
1. Close the game and its launcher.
2. Find Demo.asi in your install. It is in the mods folder, or in the plugins folder if you use Runner.
   Only replace the one you find. Do not put a second copy in the other folder.
3. Move the old file out of that folder, to your desktop for example, so you can go back.
4. Copy Demo.asi from this zip to the same place.

Go back
Close the game, delete the new Demo.asi and put the old one back.
"""

    def setUp(self):
        area=tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.root=Path(area.name).resolve()
        self.readme=self.root/"README.txt"
        (self.root/"Demo.asi").write_bytes(b"fixture")

    def manifest(self,notes):
        self.readme.write_bytes(notes)
        return {"README.txt":(hashlib.sha256(notes).hexdigest(),len(notes)),
                "Demo.asi":(hashlib.sha256(b"fixture").hexdigest(),7)}

    def test_only_authenticated_text_is_opened(self):
        original=self.sample.replace("\n","\r\n")
        records=self.manifest(original.encode())
        opened=[]
        opener=Path.open
        def watch(path,*args,**kwargs):
            opened.append((path,args))
            return opener(path,*args,**kwargs)
        with patch.object(Path,"open",watch):
            info=guide.supplemental73(self.root,records)
        self.assertEqual(opened,[(self.readme,("rb",))])
        self.assertEqual(info,dict(file="Demo.asi",previous="1.2.0",notes=original))

    def test_ambiguity_missing_proof_executable_and_tampering(self):
        records=self.manifest(self.sample.encode())
        item=records["README.txt"]
        for variant in (None,{},{"README.txt":item},{"Demo.asi":records["Demo.asi"]},
                        dict(records,**{"Readme.txt":item}),dict(records,**{"copy/README.txt":item}),
                        dict(records,**{"../README.txt":item}),dict(records,**{"alt.asi":item}),
                        dict(records,**{"run.bat":item}),dict(records,**{"README.txt":("a"*64,item[1])}),
                        dict(records,**{"README.txt":(item[0],item[1]-1)})):
            self.assertEqual(guide.supplemental73(self.root,variant),{})
        self.readme.write_bytes(self.sample.replace("1.2.0","1.1.0").encode())
        self.assertEqual(guide.supplemental73(self.root,records),{})
        oversized=self.manifest(b"x"*65537)
        with patch.object(Path,"open",side_effect=AssertionError("Lecture hors limite")):
            self.assertEqual(guide.supplemental73(self.root,oversized),{})

    def test_different_file_missing_base_or_additional_step(self):
        for line in (self.sample.replace("Demo.asi","Demo2.asi",1),self.sample.replace("1.2.0","1.3.0"),
                     self.sample.replace("Example Pack v1.2.0","another package"),
                     self.sample.replace("Do not put a second copy","Put a second copy"),
                     self.sample+"\nRun prepare.cmd.",self.sample+"\nCopy another file.",
                     self.sample.replace("Install","<script>"),self.sample.replace("Demo.asi","Demo.\u202easi")):
            self.assertEqual(guide.supplemental73(self.root,self.manifest(line.encode())),{})
        self.assertEqual(guide.supplemental73(self.root,self.manifest(b"\xff"+self.sample.encode())),{})


class ProofTests(unittest.TestCase):
    def test_exact_engine_not_documented_does_not_prove_conflict(self):
        record=dict(tag="v1",complete=True,files=["example.zip"],docs={},
                release="Windows · Test Title 1.2.3.4 · Full Runner 1.3.0 runner required separately\n"
                "Back up your entire scripts folder including all profiles and saves.\n"
                "Merge the extracted scripts folder into the game root. Only matching files.\n"
                "Keep scripts/.data and your profiles.")
        files=["scripts/demo.luau"]
        info=review(record,files,environment(hostClosed=True))
        self.assertEqual((info["compat73"],info["deps73"]),("unknown","unknown"))
        self.assertFalse(info["smartEligible"])
        info=review(record,files,environment(hostClosed=True,backup=True,runner="1.3.0"))
        self.assertEqual((info["compat73"],info["deps73"]),("documented","verified"))
        self.assertTrue(info["smartEligible"])

    def test_engine_list_and_obsolete_module_are_independent(self):
        rec=dict(tag="v2.1",complete=True,files=["demo.asi"],docs={},
             release="Put demo.asi in the plugins folder. Remove Legacy if you have it.\n"
                     "Needs Test Title 1.2.3.4 and Runner 1.0.0 or 1.1.0.")
        unknown=review(rec,["demo.asi"],environment(installedModules=[]))
        self.assertEqual(unknown["compat73"],"unknown")
        self.assertEqual(unknown["deps73"],"unknown")
        self.assertIn("removal",unknown["requirements73"]["missing"])
        present=review(rec,["demo.asi"],environment(installedModules=["LEGACY.asi"],runner="1.0.0"))
        self.assertEqual((present["compat73"],present["deps73"]),("conflict","verified"))
        self.assertFalse(present["smartEligible"])
        clear=review(rec,["demo.asi"],environment(conflictingModules={"legacy":False},runner="1.0.0"))
        self.assertNotIn("removal",clear["requirements73"]["missing"])
        self.assertEqual(clear["compat73"],"documented")
        self.assertFalse(clear["smartEligible"])

    def test_runtime_conflict_is_not_an_unmet_loader_requirement(self):
        rec=dict(tag="v2.0",complete=True,files=["demo.zip"],
            docs={"README.md":"A supported title build on a host that does not already ship a native toggle.\n"
                               "Runner loader (v1.5.0+ recommended; v1.2.0+ minimum)."},
            release="Extract demo.asi and demo.ini into the host plugins directory.")
        names=["demo.asi","demo.ini"]
        for runtime,expected in [(environment(),("unknown","verified")),
                (environment(rehearsed=True,nativeConflict=False),("unknown","verified")),
                (environment(testedTag="v1",nativeConflict=False),("unknown","verified")),
                (environment(testedTag="v2.0",nativeConflict=True),("conflict","verified")),
                (environment(runner="1.1.99"),("conflict","conflict"))]:
            info=review(rec,names,runtime)
            self.assertEqual((info["compat73"],info["deps73"]),expected)
            self.assertFalse(info["smartEligible"])

    def test_verified_bundle_does_not_override_installer_receipt_or_game_build(self):
        rec=dict(tag="v1",complete=True,files=["demo.zip"],
            docs={"README.md":"The plugin uses the menu kit and the script runner it installs."},
            release="Requires Runner 1.0.1 or later, installed with its own installer. Game build 1.2.3.4 only.\n"
                    "Install: close the game and copy demo.asi into Runner's plugins folder, over the old one.")
        for patch,compat,deps in [
                (dict(kitVerified=True),"documented","unknown"),
                (dict(kitVerified=True,kitEnabled=True),"documented","verified"),
                (dict(kitVerified=True,kitEnabled=True,managed=True,game="1.2.3.5"),"conflict","verified"),
                (dict(kitVerified=True,kitEnabled=True,managed=True,runner="1.0.0"),"conflict","conflict"),
                (dict(managed=True,kitEnabled=True),"documented","unknown")]:
            result=review(rec,["demo.asi"],environment(**patch))
            self.assertEqual((result["compat73"],result["deps73"]),(compat,deps))
            self.assertFalse(result["smartEligible"])

    def test_documented_migration_never_assumes_game_build_number(self):
        rec=dict(tag="v8",complete=True,files=["demo.zip"],docs={},
            release="You supply the game (build 12345678) and stock Platform.\n"
                "New players: install Runner 1.0.0 or newer and start the game once. "
                "Then copy the plugins folder into the folder that contains runner_core.dll.\n"
                "Move older Demo files out of your mods folders, or disable them.\n"
                "Copy the ZIP's plugins folder into the folder that contains runner_core.dll.")
        names=["plugins/demo.asi","plugins/options.ini"]
        info=review(rec,names,environment())
        self.assertEqual((info["compat73"],info["deps73"]),("unknown","verified"))
        self.assertTrue({"migration","stockHost","numericBuild","initialRun"}.issubset(info["requirements73"]["missing"]))
        prior=review(rec,names,environment(gameBuild=12345678,host="platform",stockHost=True,initialRun=True))
        self.assertEqual(prior["compat73"],"documented")
        self.assertFalse(prior["smartEligible"])

    def test_manual_setup_and_incompatible_module(self):
        rec=dict(tag="v2",complete=True,files=["demo.zip"],docs={},
            release="## Requirements\n- Test Title 1.2.3.4 on Larp or one of its forks.\n"
                    "- Runner with its menu, installed separately. Tested with 1.3.0.\n"
                    "- Don't run it together with ClashingPlugin.\n## Install\n"
                    "Delete any old demo.asi and demo.ini from the plugins folder.\n"
                    "Copy demo.asi and demo.ini into bin/plugins.\n"
                    "Start the game and go through the setup.")
        for fields,expected in [
                (dict(installedModules=["ClashingPlugin.asi"]),"unknown"),
                (dict(enabled={"clashingplugin.asi":True}),"conflict"),
                (dict(conflictingModules={"clashingplugin":False}),"documented")]:
            info=review(rec,["plugins/demo.asi","plugins/demo.ini"],
                        environment(kitEnabled=True,kitVerified=True,**fields))
            self.assertEqual(info["compat73"],expected)
            self.assertEqual(info["deps73"],"verified")
            self.assertIn("userSetup",info["requirements73"]["missing"])
            self.assertFalse(info["smartEligible"])
        excluded=dict(rec,tag="v2.0.4",release=rec["release"]+"\nOtherHost is not supported in 2.0.")
        observed=environment(host="otherhost",kitVerified=True,kitEnabled=True,conflictingModules={"clashingplugin":False})
        for tag,status in [("v2.0.4","conflict"),("v2.1.0","unknown")]:
            next_tag=dict(excluded,tag=tag)
            info=review(next_tag,["plugins/demo.asi","plugins/demo.ini"],observed)
            self.assertEqual(info["compat73"],status)

    def test_simple_requirements_have_no_implicit_game_claim(self):
        for sentence,expected in [("","none"),("Needs Runner 1.2.0 or later.","verified"),
                ("Requires Runner 2.0.0 or newer.","conflict"),("Requires Runner 1.2.0.","unknown")]:
            rec=dict(tag="v1",complete=True,files=["demo.zip"],docs={},
                     release="Copy demo.asi into bin/plugins.\n"+sentence)
            result=review(rec,["demo.asi"],environment())
            self.assertEqual((result["compat73"],result["deps73"]),("unknown",expected))
            if expected=="conflict":self.assertFalse(result["smartEligible"])
        rec["complete"]=False
        self.assertEqual(review(rec,["demo.asi"],environment())["deps73"],"unknown")

    def test_explicit_folder_copy_and_backup(self):
        record,names=example("plugins/demo.asi","plugins/demo.txt")
        record["release"] += "\nBack up your game saves first."
        info=review(record,names,environment())
        self.assertIn("backup",info["requirements73"]["missing"])
        self.assertFalse(info["smartEligible"])
        for key in ("backup","saveBackup"):
            result=review(record,names,environment(**{key:True}))
            self.assertTrue(result["smartEligible"],result["requirements73"])
            self.assertEqual(copied(result),names[:2])
            self.assertCountEqual(result["ignoredInstallers"],names[2:])
            self.assertIsNone(result["recommendedInstaller"])
        record["release"]+="\nBack up your scripts and profiles."
        self.assertFalse(review(record,names,environment(saveBackup=True))["smartEligible"])

    def test_host_proof_is_local_and_complete(self):
        rec,names=example("plugins/demo.asi")
        self.assertTrue(review(rec,names,environment())["smartEligible"])
        for patch in ({"loader":False},{"loader":1},{"runner":"1.0-broken"},{"lmb":None},
                      {"game":"1.2.3.5"},{"components":{"hook.dll":True}},
                      {"components":{"runner_core.dll":True}},{"components":"invalid"}):
            with self.subTest(patch=patch):
                self.assertFalse(review(rec,names,environment(**patch))["smartEligible"])
        self.assertFalse(review(rec,names)["smartEligible"])

    def test_luau_component_minimum_and_update_of_only_the_asi(self):
        payload=["plugins/demo.asi","scripts/demo.luau","scripts/lib/support.luau"]
        record,names=example(*payload,luau=True)
        first=review(record,names,environment())
        self.assertTrue(first["smartEligible"],first["requirements73"])
        self.assertCountEqual(copied(first),names[:3])
        for patch in ({"enabled":{}},{"enabled":{"helper.asi":1}},{"runner":"1.1.99"}):
            self.assertFalse(review(record,names,environment(**patch))["smartEligible"])
        prior={"bin/"+n:"a"*64 for n in payload}
        changed=review(record,names,environment(),owned=prior)
        self.assertTrue(changed["smartEligible"],changed["requirements73"])
        self.assertTrue(changed["update"]["asiOnly"])
        self.assertEqual(copied(changed),[names[0]])
        del prior["bin/scripts/demo.luau"]
        self.assertFalse(review(record,names,environment(),owned=prior)["smartEligible"])

    def test_intermediate_manual_steps_require_equal_component_proofs(self):
        payload=["plugins/demo.asi","scripts/demo.luau","scripts/lib/support.luau"]
        record,names=example(*payload,luau=True)
        interim=dict(record,tag="v1.5.0",release=record["release"].replace("plugins/demo.asi","the files"))
        proof={n:"a"*64 for n in names}
        proof[names[0]]="b"*64
        owned={"bin/"+n:"a"*64 for n in payload}

        def verify(prior,runtime,known=owned):
            return review(record,names,runtime,owned=known,intermediate=iter(prior))

        valid=environment(payloadProof=proof)
        updated=verify([interim],valid)
        self.assertTrue(updated["smartEligible"],updated["update"])
        self.assertEqual(updated["requirements73"]["verifiedSteps"],1)
        self.assertEqual(copied(updated),names[:1])
        self.assertTrue(updated["update"]["asiOnly"])
        chain=verify([dict(interim,tag="v1.3.0"),interim],valid)
        self.assertTrue(chain["smartEligible"])
        self.assertNotEqual(updated["guideHash"],chain["guideHash"])
        for runtime in (environment(),environment(payloadProof={}),
                        environment(payloadProof={**proof,names[1]:"c"*64})):
            self.assertFalse(verify([interim],runtime)["smartEligible"])
        self.assertFalse(verify([interim],valid,{**owned,"bin/plugins/extra.dll":"c"*64})["smartEligible"])

        warnings=("Install this intermediate version first.","Clean install required.",
                  "Skip the launcher and run custom.exe.","Delete plugins/old.asi.",
                  "Remove all files from the previous release.","Move the old folder.",
                  "Back up your game saves first.","Requires another tool.",
                  "Needs Test Title v1.2.3.5 with Runner.")
        cases=[dict(interim,release=interim["release"]+"\n"+warning) for warning in warnings]
        cases.extend([dict(interim,default=True),dict(interim,complete=False),dict(interim,tag=record["tag"]),
                      dict(interim,withdrawn=True),dict(interim,wikiComplete=False),
                      dict(interim,docs={"README.md":interim["docs"]["README.md"].replace("support.luau","alt.luau")}),
                      dict(interim,files=["example.zip","alternative.zip"])])
        for index,prior in enumerate(cases):
            with self.subTest(case=index):
                self.assertFalse(verify([prior],valid)["smartEligible"])

    def test_unrecognized_dangers_do_not_get_cleared(self):
        for note in ("Run fix.exe.","Requires Another 2.3.","Incompatible with Another.",
                     "Do not copy this build.","Remove obsolete files.","Move your previous folder.",
                     "Install launcher first.","Run install.cmd and execute setup.cmd.",
                     "To update run install.cmd and run second.cmd.","Delete plugins/old.asi.",
                     "Requires Runner 1.2.0 or newer and an extra library."):
            rec,names=example("plugins/demo.asi")
            rec["release"]+="\n"+note
            with self.subTest(note=note):
                self.assertFalse(review(rec,names,environment())["smartEligible"])

    def test_unlisted_files_truncated_guides_and_variant_selection(self):
        rec,names=example("plugins/demo.asi")
        for extra in ("plugins/different.asi","plugins/.data/backup.txt","plugins/tool.cmd",
                      "plugins/asset.asi.bak","other.dll","installer.exe"):
            with self.subTest(extra=extra):
                self.assertFalse(review(rec,names+["pack/"+extra],environment())["smartEligible"])
        for fields in ({"withdrawn":True},{"missing":True},{"complete":False},{"wikiComplete":False},
                       {"wiki":{"Install":"Requires Other."}},{"files":["main.zip","alt.zip"]},
                       {"default":True},{"files":["example.zip","setup.bat"]}):
            self.assertFalse(review(dict(rec,**fields),names,environment())["smartEligible"])
        self.assertFalse(review(rec,names,environment(),intermediate=[rec])["smartEligible"])

    def test_already_managed_runner_and_exact_game(self):
        record=dict(tag="v1",complete=True,files=["example.zip"],docs={},
                release="Requires Runner 1.0.1 or later, installed with its own installer. Game build 1.2.3.4 only.\n"
                        "Install: close the game and copy demo.asi into Runner's plugins folder, over the old one.")
        files=["demo.asi"]
        self.assertTrue(review(record,files,environment(managed=True))["smartEligible"])
        for patch in ({"managed":False},{"managed":True,"game":"1.0.0.0"},
                      {"managed":True,"runner":"1.0.0"},{"managed":True,"loader":False}):
            self.assertFalse(review(record,files,environment(**patch))["smartEligible"])
        for extra in ("Run helper.exe.","Requires Other 2 or later.","This also needs a loader.","Remove old files first."):
            changed=dict(record,release=record["release"]+"\n"+extra)
            self.assertFalse(review(changed,files,environment(managed=True))["smartEligible"],extra)
            changed=dict(record,docs={"GUIDE.md":extra})
            self.assertFalse(review(changed,files,environment(managed=True))["smartEligible"],extra)

    def test_support_proof_is_bound_to_release(self):
        record=dict(tag="v1.3",complete=True,files=["example.zip"],
                    docs={"README.md":"A supported title build on a compatible platform.\n"
                                       "Runner loader (v1.2.0+ recommended; v0.9.10+ minimum)."},
                    release="Extract demo.asi and demo.ini into the host plugins directory.")
        names=["demo.asi","demo.ini"]
        for tested in ("v1.2",None,True):
            info=review(record,names,environment(testedTag=tested))
            self.assertFalse(info["smartEligible"])
            self.assertIn("testedTag",info["requirements73"]["missing"])
        record["docs"]["README.md"]+="\nOnly on a host that does not already ship a native shortcut."
        info=review(record,names,environment(testedTag="v1.3"))
        self.assertIn("nativeConflict",info["requirements73"]["missing"])
        self.assertFalse(info["smartEligible"])

    def test_exact_engine_is_not_a_minimum_and_backup_is_not_implicit(self):
        record=dict(tag="v1.3",complete=True,files=["example.zip"],docs={},
                release="Windows · Test Title 1.2.3.4 · Full Runner 1.3.0 runner required separately\n"
                "Back up your entire scripts folder including all profiles and saves.\n"
                "Merge the extracted scripts folder into the game root. Only matching files.\n"
                "Keep scripts/.data and your profiles.")
        files=["scripts/demo.luau"]
        missing=review(record,files,environment())["requirements73"]["missing"]
        self.assertTrue({"exact","backup","hostClosed"}.issubset(missing))
        local=environment(hostClosed=True,backup=True)
        self.assertFalse(review(record,files,local)["smartEligible"])
        local.update(runner="1.3.0")
        valid=review(record,files,local)
        self.assertTrue(valid["smartEligible"],valid["update"])
        self.assertFalse(review(record,files,local,owned={"bin/scripts/demo.luau":"a"*64})["smartEligible"])

    def test_digest_in_release_notes_must_match_archive(self):
        record,names=example("plugins/demo.asi")
        record["release"]+="\nSHA-256 of example.zip: "+"A"*64
        record["digests"]={"example.zip":"a"*64}
        self.assertTrue(review(record,names,environment())["smartEligible"])
        record["digests"]["example.zip"]="b"*64
        mismatch=review(record,names,environment())
        self.assertIn("conflict",mismatch["update"]["codes"])
        self.assertFalse(mismatch["smartEligible"])

    def test_written_dependency_in_guide_is_not_overridden_by_valid_release(self):
        for warning in ("Run fix.exe.","Also copy other.dll to the system folder.",
                        "Requires a second engine.","Install another library first.",
                        "Loader 9.0.0 or later is required.","Never install on any other build."):
            record,names=example("plugins/demo.asi")
            record["docs"]["README.md"]+="\n## Notices\n"+warning
            with self.subTest(warning=warning):
                self.assertFalse(review(record,names,environment())["smartEligible"])

    def test_dll_and_configuration_require_durable_host_option_and_selected_zip(self):
        docs="""## Install
1. Copy Demo.dll and Demo.ini into runner's mods folder. That is the
folder beside bin, start.cmd and options.ini (create it if it isn't there). runner loads
every DLL in it at start.
2. Start the game as usual.
### Under LMB
The mods folder is the usual one, beside bin and options.ini. Turn off its built-in
image fix: it affects this plug-in. image_fix = off in options.ini does it, but
presets turn it back on, so the sure way is this line in env.ini, beside options.ini (create
the file if it isn't there):
HOST_IMAGE_FIX = 0
### Under Starter (Linux)
Use the Linux launcher.
## Build
Run the build tool."""
        record=dict(tag="v1",complete=True,files=["example.zip","linux.zip","Demo.dll"],docs={"README.md":docs})
        names=["pack/Demo.dll","pack/Demo.ini","pack/LICENSE.txt","pack/INSTALL.txt","pack/README.md"]
        selected=dict(selected=["example.zip"],ready=True)
        for env in ({},{"HOST_IMAGE_FIX":"1"},{"HOST_IMAGE_FIX":False},{"image_fix":"off"}):
            candidate=review(record,names,environment(env=env),selection=selected)
            self.assertFalse(candidate["smartEligible"])
            self.assertIn("env",candidate["requirements73"]["missing"])
            self.assertEqual(candidate["method"],"mods")
        runtime=environment(env={"HOST_IMAGE_FIX":"0"})
        self.assertFalse(review(record,names,runtime)["smartEligible"])
        confirmed=review(record,names,runtime,selection=selected)
        self.assertTrue(confirmed["smartEligible"],confirmed["update"])
        self.assertIn("HOST_IMAGE_FIX",confirmed["guide"])
        self.assertCountEqual(copied(confirmed),names[:2])
        self.assertEqual({r.get("destination") for r in confirmed["proposedRules"]},{None,"mods"})
        self.assertFalse(review(record,names+["pack/tool.cmd"],runtime,selection=selected)["smartEligible"])
        self.assertFalse(review(dict(record,release="Install the prerequisites first."),names,runtime,
                                selection=selected)["smartEligible"])
        self.assertFalse(review(record,names,runtime,
                                selection=dict(selected=["Demo.dll"],ready=True))["smartEligible"])


if __name__=="__main__":
    unittest.main()
