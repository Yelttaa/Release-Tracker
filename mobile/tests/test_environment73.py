"""Scénarios locaux isolés. Les exécutables factices ne contiennent que du texte."""
from pathlib import Path
import hashlib
import os
import time
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import local72 as local


class Evidence(unittest.TestCase):
    def setUp(self):
        tree=tempfile.TemporaryDirectory()
        self.addCleanup(tree.cleanup)
        self.root=Path(tree.name)/"host"
        self.vault=self.root.parent/"private"
        self.closed=patch.object(local.engine,"game_running",return_value=False)
        self.closed.start()
        self.addCleanup(self.closed.stop)

    def put(self,name,value):
        path=self.root/name
        path.parent.mkdir(parents=True,exist_ok=True)
        if isinstance(value,dict):value=json.dumps(value)
        path.write_text(value,encoding="utf-8")
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def sample(self):
        game=self.root/"title"
        self.put("lmb.toml",'[meta]\nlast_version="1.0"\ngame_dir="'+game.as_posix()+'"')
        self.put("bin/version.json",dict(version="1.0"))
        self.put("logs/session.json",dict(build="1.0",pending=False,mods_active=True,clean_launch=False,
                 custom_binary_bypass=False,exit_code=0,sha256=self.put("bin/larp.exe","host")))
        self.put("bin/runner.log","matched target image: build='1.2.3.4' executable='game.exe'\n"
                 "loaded plugin 'sample.asi'\n")
        package={"runner-bundle.json":dict(version="1.1",core_library="runner.dll",
                    entry_proxy="loader.dll",target_build="1.2.3.4",bundled_plugins=["plugins/sample.asi"]),
                 "runner.dll":"runtime","loader.dll":"loader","plugins/sample.asi":"data",
                 "runner.ini":"tick_hz = 60","profiles/1.2.3.4.json":dict(build="1.2.3.4",
                    executable="game.exe",sha256=self.put("title/game.exe","title"))}
        return [{"dir/"+k:self.put("bin/"+k,v) for k,v in package.items()}]

    def test_require_the_named_artifacts_and_active_configuration(self):
        refs=self.sample()
        run=local.runtime_evidence(self.root,refs)
        self.assertEqual((run["lmb"],run["runner"],run["game"]),("1.0","1.1","1.2.3.4"))
        self.assertTrue(run["enabled"]["sample.asi"])
        self.assertFalse(run["managed"])
        self.assertNotIn("game",local.runtime_evidence(self.root))
        self.put("bin/runner.ini","tick_hz = 50\nhide_cursor = true")
        self.assertTrue(local.runtime_evidence(self.root,refs)["enabled"]["sample.asi"])
        self.put("bin/plugins/disabled/sample.asi","duplicate")
        self.assertFalse(local.runtime_evidence(self.root,refs)["enabled"]["sample.asi"])
        (self.root/"bin/plugins/disabled/sample.asi").unlink()
        self.put("bin/runner.ini","disable_plugins = true")
        self.assertFalse(local.runtime_evidence(self.root,refs)["enabled"]["sample.asi"])
        self.put("bin/runner.dll","new")
        self.assertNotIn("runner",local.runtime_evidence(self.root,refs))

    def test_mismatch_and_old_log_never_prove_the_game(self):
        refs=self.sample()
        self.put("bin/runner.log","loaded plugin 'sample.asi'")
        self.assertFalse(local.runtime_evidence(self.root,refs)["enabled"]["sample.asi"])
        self.put("title/game.exe","other build")
        self.assertNotIn("game",local.runtime_evidence(self.root,refs))
        self.put("bin/larp.exe","another host")
        self.assertNotIn("lmb",local.runtime_evidence(self.root,refs))

    def test_conflicting_environment(self):
        refs=self.sample()
        with patch.dict("os.environ",{},clear=True):
            self.put("env.ini","LARP_WEATHER_FIX = 0\n")
            self.assertEqual(local.runtime_evidence(self.root,refs)["env"],{"LARP_WEATHER_FIX":"0"})
            self.put("env.ini","LARP_WEATHER_FIX = 0\nLARP_WEATHER_FIX=1\n")
            self.assertFalse(local.runtime_evidence(self.root,refs)["env"])

    def test_reference_is_bound_to_matching_version_and_repo(self):
        self.sample()
        name="runner-runner-bundle-1.1-windows-x64.zip"
        row=dict(repo="demo/runner")
        doc=dict(published={name:[5,500]})
        study=local.bundle_study(self.root,row,dict(tag="v1.1"),doc)
        self.assertEqual(study["smartAsset"]["asset"],5)
        self.assertNotIn("smartAsset",row)
        self.assertIsNone(local.bundle_study(self.root,row,dict(tag="v1.2"),doc))
        self.assertIsNone(local.bundle_study(self.root,dict(repo="demo/another"),dict(tag="v1.1"),doc))

    def test_preset_needs_live_setting_and_matching_session(self):
        self.sample()
        now=int(time.time())
        self.put("larp-launcher.exe","app")
        self.put("logs/session.json",dict(start=now))
        for path in ("bin/larp.exe","larp-launcher.exe"):os.utime(self.root/path,(now-10,now-10))
        self.put("lmb.toml","[graphics]\nweather_fix = false")
        self.put("logs/play.log","settings   lmb.toml: LARP_WEATHER_FIX=0\n")
        with patch.dict("os.environ",{},clear=True):
            self.assertEqual(local._launcher_env(self.root),{"LARP_WEATHER_FIX":"0"})
            os.utime(self.root/"logs/play.log",(now-20,now-20))
            with self.assertRaises(ValueError):local._launcher_env(self.root)
            self.put("logs/play.log","settings   lmb.toml: LARP_WEATHER_FIX=0\n")
            self.put("lmb.toml","[graphics]\nweather_fix = true")
            with self.assertRaises(ValueError):local._launcher_env(self.root)
            self.put("lmb.toml","[graphics]\nweather_fix = false\n[overrides]\nLARP_WEATHER_FIX = 1")
            with self.assertRaises(ValueError):local._launcher_env(self.root)

    def saves(self):
        title="data/01234567/"
        self.put("logs/play.log","title 01234567, storage "+str(self.root/title/"storage")+" (30 MB)\n")
        self.put(title+"saves/slot.dat","slot")
        self.put(title+"storage/user.dat","profile")
        self.put("bin/plugins/local.ini","mine")
        self.put("bin/scripts/.hidden/state.data","progress")
        return self.put("bin/scripts/a.lua","script")

    @patch.object(local.windows,"protect",side_effect=lambda data,decrypt=False:data[::-1])
    def test_restore_proof_covers_hidden_files_and_detects_changes(self,protect):
        sha=self.saves()
        key=local.backup_profiles(self.root,self.vault)
        self.assertEqual(key,local.backup_profiles(self.root,self.vault,key))
        self.assertEqual(len(list(self.vault.glob("*.dpapi"))),6)
        self.put("bin/scripts/.hidden/state.data","changed")
        with self.assertRaises(ValueError):local.backup_profiles(self.root,self.vault,key)
        self.put("bin/scripts/.hidden/state.data","progress")
        (self.vault/(sha+".dpapi")).write_bytes(b"partial")
        with self.assertRaises(ValueError):local.backup_profiles(self.root,self.vault,key)

    def test_no_backup_on_ambiguous_path(self):
        self.saves()
        self.put("logs/play.log","title 01234567, storage ../storage (1 MB)\n")
        with self.assertRaises(ValueError):local.backup_profiles(self.root,self.vault)
        with self.assertRaises(ValueError):local.backup_profiles(self.root,self.root/"backup")
        self.assertFalse(self.vault.exists())

    def test_win_variant_only_when_duplicate_hash_and_linux_library_are_proved(self):
        release=dict(id="gh-4",tag="1.0",archives=[{}, {}, {}])
        doc=dict(published={"sample.zip":[1,10],"alternative.zip":[2,20],"demo.dll":[3,30],
                            "SHA256SUMS.txt":[4,100]})
        files=[{"demo.dll":"f"*64,"demo.ini":"b"*64},
               {"libdemo.so":"a"*64,"mod.toml":"b"*64},{"demo.dll":"f"*64}]
        def classify():
            with patch.object(local,"study_release",side_effect=[dict(kind="mod",files=v) for v in files]):
                return local.windows_variant(None,self.root,{},release,doc)
        self.assertEqual(classify()[1],dict(release="gh-4",primary=1,other=2,duplicate=3,sizes=[10,20,30]))
        files[2]["demo.dll"]="e"*64
        self.assertIsNone(classify())
        files[2]["demo.dll"]="f"*64
        files[0]["run.cmd"]="c"*64
        self.assertIsNone(classify())
