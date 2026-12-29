"""Compatibilité constatée dans une session de test locale, sur des fichiers factices."""
from pathlib import Path
import hashlib
import os
import time
import json
import unittest
from unittest.mock import patch
import test_environment73 as fixture
import local72 as local


class Observation(unittest.TestCase):
    def setUp(self):
        x=self.x=fixture.Evidence()
        self.addCleanup(x.doCleanups)
        x.setUp()
        self.root=x.root
        self.refs=x.sample()
        self.owned={"bin/plugins/sample.asi":self.refs[0]["dir/plugins/sample.asi"]}
        self.tag="v1"
        self.repo="demo/project"
        self.start=int(time.time())+5
        self.protect=patch.object(local.windows,"protect",side_effect=lambda b,decrypt=False:b[::-1])
        self.protect.start()
        self.addCleanup(self.protect.stop)
        self.clock=patch.object(local.time,"time",return_value=self.start+60)
        self.clock.start()
        self.addCleanup(self.clock.stop)
        self.session()

    def session(self,body="[INFO] loaded plugin 'sample.asi'",version="1.1",sid="one",**data):
        now=self.start
        host=json.loads((self.root/"logs/session.json").read_bytes())
        host.update(start=now,launch_id=sid,pending=False,exit_code=0)
        host.update(data)
        self.x.put("logs/session.json",host)
        self.x.put("bin/runner.log",
            f"[INFO] Engine runtime started; version={version}; root={self.root/'bin'}\n"
            f"[INFO] matched target image: build='1.2.3.4' executable='game.exe'\n{body}\n")
        for file,age in (("logs/session.json",12),("bin/runner.log",9)):
            os.utime(self.root/file,(now+age,now+age))
        self.runtime=local.runtime_evidence(self.root,self.refs)
        return self.runtime

    def observe(self,confirm=False):
        fn=local.confirm_test73 if confirm else local.observation73
        return fn(self.root,self.x.vault,self.repo,self.tag,self.owned,self.runtime)

    def fake_image(self,expected,*,pe=12345678,offset=64,signature=b"PE\0\0"):
        # Métadonnées synthétiques uniquement, aucune section exécutable.
        data=bytearray(160)
        data[:2]=b"MZ"
        data[60:64]=offset.to_bytes(4,"little")
        data[64:68]=signature
        data[70:72]=(1).to_bytes(2,"little")
        data[72:76]=pe.to_bytes(4,"little")
        (self.root/"title/game.exe").write_bytes(data)
        rel="profiles/1.2.3.4.json"
        profile=dict(build="1.2.3.4",executable="game.exe",sha256=hashlib.sha256(data).hexdigest(),
                     coff_timestamp=expected)
        self.refs[0]["dir/"+rel]=self.x.put("bin/"+rel,profile)
        return local.runtime_evidence(self.root,self.refs)

    def test_numeric_build_cross_checked_and_host_stays_distinct(self):
        for value in (12345678,"12345678","0x00BC614E"):
            runtime=self.fake_image(value)
            self.assertEqual(runtime["gameBuild"],12345678)
            self.assertIs(type(runtime["gameBuild"]),int)
            self.assertEqual(runtime["host"],"lmb")
            self.assertIsNot(runtime.get("stockHost"),True)
            self.assertNotIn("gameBuild",local.runtime_evidence(self.root))
        self.refs[0]["dir/profiles/1.2.3.4.json"]="f"*64
        self.assertNotIn("gameBuild",local.runtime_evidence(self.root,self.refs))
        self.fake_image(12345678)
        with (self.root/"title/game.exe").open("ab") as stream:stream.write(b"changed")
        self.assertNotIn("gameBuild",local.runtime_evidence(self.root,self.refs))

    def test_no_build_from_unknown_or_disagreeing_headers(self):
        for value,patches in [(12345677,{}),("12345678x",{}),(True,{}),(None,{}),
                              (0,{"pe":0}),(12345678,{"signature":b"TEST"}),
                              (12345678,{"offset":2**32-1})]:
            self.assertNotIn("gameBuild",self.fake_image(value,**patches))

    def test_explicit_confirmation_and_no_raw_data_on_disk(self):
        self.assertEqual(self.observe(True),"loaded")
        self.assertEqual(self.observe(),"loaded")
        self.assertEqual(self.observe(True),"tested")
        self.assertEqual(self.observe(),"tested")
        record,=self.x.vault.glob("*.dpapi")
        clear=record.read_bytes()[::-1]
        self.assertNotIn(self.repo.encode(),clear)
        self.assertNotIn(b"sample",clear)
        self.assertNotIn(str(self.root).encode(),clear)
        (self.root/"bin/runner.log").unlink()
        self.assertEqual(self.observe(),"tested")
        self.assertEqual(self.observe(True),"unknown")
        record.write_bytes(b"damaged")
        self.assertEqual(self.observe(),"unknown")

    def test_new_session_renews_a_real_confirmation_only_on_positive_evidence(self):
        self.assertEqual(self.observe(),"loaded")
        self.assertEqual(self.observe(True),"tested")
        self.session(sid="two")
        self.assertEqual(self.observe(),"tested")
        self.session(sid="three",body="[INFO] 0 errors")
        self.assertEqual(self.observe(),"unknown")
        self.session(sid="four")
        self.assertEqual(self.observe(),"loaded")
        self.session(sid="five",body="[INFO] loaded plugin 'sample.asi'\n[WARN] failed plugin 'sample.asi'")
        self.assertEqual(self.observe(),"conflict")
        self.assertEqual(self.observe(True),"conflict")

    def test_wrong_version_missing_proof_old_session_and_false_positives(self):
        for opts in (dict(version="1.0"),dict(pending=True),dict(exit_code=1),
                     dict(body="[INFO] loaded plugin 'another-sample.asi'"),
                     dict(body="[WARN] sample.asi: loaded plugin 'sample.asi'"),
                     dict(body="[INFO] loaded plugin 'sample.asi' from elsewhere"),
                     dict(body="[INFO] loaded plugin 'sample.asi'\n[INFO] matched target image: build='3'")):
            with self.subTest(opts=opts):
                self.session(**opts)
                self.assertEqual(self.observe(),"unknown")
        self.session(pending=False,exit_code=0)
        os.utime(self.root/"bin/runner.log",(self.start-50,self.start-50))
        self.assertEqual(self.observe(),"unknown")

    def test_binding_to_files_tag_and_environment(self):
        self.assertEqual(self.observe(),"loaded")
        self.assertEqual(self.observe(True),"tested")
        self.tag="v2"
        self.assertEqual(self.observe(),"loaded")
        self.assertEqual(self.observe(True),"tested")
        self.x.put("bin/runner.ini","tick_hz = 90")
        self.assertEqual(self.observe(),"unknown")
        self.session()
        self.assertEqual(self.observe(),"loaded")
        self.owned["bin/plugins/sample.asi"]="f"*64
        self.assertEqual(self.observe(),"conflict")
        self.owned={"../escape.asi":"a"*64}
        self.assertEqual(self.observe(),"unknown")

    def test_loading_scripts_needs_every_module(self):
        self.owned={f"bin/scripts/{name}":self.x.put(f"bin/scripts/{name}","text")
                    for name in ("init.luau","lib/helper.lua")}
        first="[INFO] loaded script 'init.luau'"
        self.session(body=first)
        self.assertEqual(self.observe(),"unknown")
        self.session(body=first+"\n[INFO] loaded script 'lib/helper.lua'")
        self.assertEqual(self.observe(),"loaded")

    def test_explicit_error_and_ambiguous_relative_script(self):
        self.session(body="[INFO] loaded plugin 'sample.asi'\n[ERROR] sample.asi did not initialize")
        self.assertEqual(self.observe(),"conflict")
        self.owned={f"bin/scripts/{name}":self.x.put(f"bin/scripts/{name}","text")
                    for name in ("init.lua","scripts/init.lua")}
        self.session(body="[INFO] loaded script 'scripts/init.lua'")
        self.assertEqual(self.observe(),"unknown")

    def test_module_log_can_only_veto_with_corroborating_session_time(self):
        rel="bin/plugins/sample.log"
        self.x.put(rel,"sample: runtime initialized")
        self.session(body="[INFO] session ended")
        os.utime(self.root/rel,(self.start+4,self.start+4))
        self.assertEqual(self.observe(),"unknown")
        self.session()
        self.x.put(rel,"sample: failed to initialize")
        os.utime(self.root/rel,(self.start+4,self.start+4))
        self.assertEqual(self.observe(),"conflict")
        os.utime(self.root/rel,(self.start-50,self.start-50))
        self.assertEqual(self.observe(),"loaded")

    def test_personal_setting_is_never_rewritten_and_invalidates_the_confirmation(self):
        key="bin/plugins/demo.ini"
        self.owned[key]=self.x.put(key,"theme=amber")
        self.assertEqual(self.observe(),"loaded")
        self.assertEqual(self.observe(True),"tested")
        self.x.put(key,"theme=mint")
        self.assertEqual(self.observe(),"loaded")
        self.assertEqual((self.root/key).read_text(encoding="utf-8"),"theme=mint")

    def test_different_session_cannot_approve_previous_screen(self):
        self.assertEqual(self.observe(),"loaded")
        prior=self.runtime
        self.session(sid="two")
        self.assertNotEqual(prior["_session73"],self.runtime["_session73"])
        self.runtime=prior
        self.assertEqual(self.observe(True),"unknown")

    def test_optional_disabled_component_is_present_but_not_active(self):
        self.assertTrue(self.runtime["kitVerified"])
        self.assertFalse(self.runtime["managed"])
        self.assertEqual(self.runtime["host"],"lmb")
        self.assertIn("sample.asi",self.runtime["installedModules"])
        folder=self.root/"bin/plugins/.disabled"
        folder.mkdir()
        (self.root/"bin/plugins/sample.asi").rename(folder/"sample.asi")
        run=self.session()
        self.assertTrue(run["kitVerified"])
        self.assertFalse(run["enabled"]["sample.asi"])
        self.assertNotIn("sample.asi",run["installedModules"])
        self.x.put("bin/plugins/.disabled/sample.asi","changed")
        self.assertFalse(self.session()["kitVerified"])

    def test_native_switch_is_a_conflict_even_if_off(self):
        self.assertNotIn("nativeConflict",self.runtime)
        config=(self.root/"lmb.toml").read_text(encoding="utf-8")
        self.x.put("lmb.toml",config+'\n[controls]\nfirst_person=false\npad_first_person="off"\n')
        self.assertTrue(self.session()["nativeConflict"])

    def test_kit_present_does_not_prove_runtime_active(self):
        self.assertFalse(self.runtime["kitEnabled"])
        log="[INFO] Module loaded (overlay active)\n[INFO] luau directory watch active: 'scripts'"
        self.assertTrue(self.session(body=log)["kitEnabled"])
        self.assertFalse(self.session(body=log,version="1.0")["kitEnabled"])
