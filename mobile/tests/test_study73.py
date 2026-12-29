"""Études de paquets entièrement en mémoire, sans réseau ni session utilisateur."""
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import local72
import windows


def archive(entries):
    data=io.BytesIO()
    with ZipFile(data,"w") as stream:
        for name,content in entries:
            stream.writestr(name,content)
    return data.getvalue()


class Study(unittest.TestCase):
    def setUp(self):
        private=tempfile.TemporaryDirectory()
        self.addCleanup(private.cleanup)
        self.home=Path(private.name)
        self.row=dict(repo="demo/atelier",active=True,approved=True)
        self.api=windows.Transport("https://relay.invalid","fixture")
        self.url="https://github.com/Demo/Atelier/releases/download/v2/"
        self.requests=[]
        self.load("example.asi",b"fixture")
        for target in ("build_opener","protect"):
            p=patch.object(windows,target,side_effect=(lambda *_:self) if target=="build_opener"
                           else AssertionError("Accès au profil interdit"))
            self.addCleanup(p.stop)
            p.start()
        no_scan=patch.object(local72,"extension_destination",side_effect=AssertionError("Accès externe interdit"))
        self.addCleanup(no_scan.stop)
        no_scan.start()

    def load(self,name,body):
        self.body=body
        self.release=dict(id="gh-12",tag="v2",file=name,size=len(body)/1048576)
        self.doc=dict(tag="v2",releaseId=12,complete=True,files=[name],published={name:[13,len(body)]})
        self.meta=dict(id=12,tag_name="v2",draft=False,html_url="https://github.com/Demo/Atelier/releases/tag/v2",
                       assets=[dict(id=13,name=name,size=len(body),digest="sha256:"+sha256(body).hexdigest())])

    def open(self,request,timeout):
        url=request.full_url
        self.requests.append(url)
        self.assertIsNone(request.get_header("Authorization"))
        if url=="https://api.github.com/repos/demo/atelier/releases/12":
            stream=io.BytesIO(json.dumps(self.meta).encode())
        elif url==self.url+self.release["file"]:
            stream=io.BytesIO(self.body)
        else:
            raise AssertionError("URL étrangère au paquet")
        stream.status=200
        stream.geturl=lambda:url
        return stream

    def study(self):
        before=deepcopy((self.row,self.release,self.doc))
        try:
            return local72.study_release(self.api,self.home,self.row,self.release,self.doc)
        finally:
            self.assertEqual((self.row,self.release,self.doc),before)
            self.assertEqual(list(self.home.iterdir()),[])

    def test_single_file_missing_projected_asset_and_canonical_case(self):
        self.assertEqual(self.study(),dict(file="example.asi",tag="v2",
                         files={"example.asi":sha256(self.body).hexdigest()},kind="mod",suggestedExternal=None))
        self.assertEqual(len(self.requests),2)

    def test_archive_preserves_prefix_and_scripts_only_as_hashes(self):
        payload=[("scripts/module.luau",b"text"),("scripts/lib/a.luau",b"test"),
                 ("scripts/installer.cmd",b"not executable"),("scripts/config.ini",b"test")]
        self.load("example.zip",archive(payload))
        def verify(doc,names,stage):
            self.assertTrue(stage.is_relative_to(self.home))
            self.assertFalse(any(stage.rglob("*")))
            self.assertEqual(set(names),{n for n,_ in payload})
            return "mod"
        with patch.object(local72,"classify",side_effect=verify):
            result=self.study()
        self.assertEqual(result["files"],{n:sha256(data).hexdigest() for n,data in payload})
        self.assertEqual(result["kind"],"mod")

    def test_manifest_in_private_folder_only(self):
        manifest=json.dumps(dict(manifest_version=3,name="Exemple",version="2")).encode()
        self.load("extension.zip",archive([("package/manifest.json",manifest),("package/module.js",b"fixture")]))
        def locate(stage):
            self.assertTrue(stage.is_relative_to(self.home))
            self.assertEqual((stage/"package/manifest.json").read_bytes(),manifest)
            self.assertFalse((stage/"package/module.js").exists())
            return "suggestion locale"
        with patch.object(local72,"extension_destination",side_effect=locate):
            result=self.study()
        self.assertEqual(result["kind"],"extension")
        self.assertEqual(result["suggestedExternal"],"suggestion locale")
        self.assertNotIn(str(self.home),json.dumps(result))

    def test_multiple_candidates_unless_a_single_valid_selection(self):
        self.load("example.zip",archive([("plugins/a.asi",b"fixture")]))
        self.doc["published"]["source.zip"]=[14,512]
        self.doc["files"].append("source.zip")
        self.assertIsNone(self.study())
        self.release["archives"]=[dict(file="example.zip",asset=13,size=self.release["size"]),
                                  dict(file="source.zip",asset=14,size=512/1048576)]
        self.assertIsNone(self.study())
        self.assertFalse(self.requests)
        self.row["smartAsset"]=dict(tag="v2",file="example.zip",asset=13)
        self.assertEqual(self.study()["file"],"example.zip")
        self.row["repoType"]="extension"
        self.assertIsNone(self.study())
        self.row["repoType"]="mod"
        self.row["smartAsset"]["asset"]=99
        self.assertIsNone(self.study())
        self.assertEqual(len(self.requests),2)

    def test_equivalent_browser_archives_are_never_selected(self):
        self.load("browser-firefox.zip",b"fixture")
        self.doc["published"]["browser-chrome.zip"]=[14,512]
        self.release["archives"]=[dict(file="browser-firefox.zip",asset=13,size=self.release["size"]),
                                  dict(file="browser-chrome.zip",asset=14,size=512/1048576)]
        self.row["smartAsset"]=dict(tag="v2",file="browser-firefox.zip",asset=13)
        self.assertIsNone(self.study())
        self.assertFalse(self.requests)
        self.load("pack-a.zip",archive([("manifest.json",b'{"manifest_version":3}')]))
        self.doc["published"]["pack-b.zip"]=[14,512]
        self.release["archives"]=[dict(file="pack-a.zip",asset=13,size=self.release["size"]),
                                  dict(file="pack-b.zip",asset=14,size=512/1048576)]
        self.row["smartAsset"]=dict(tag="v2",file="pack-a.zip",asset=13)
        self.assertIsNone(self.study())

    def test_invalid_selection_stops_before_network(self):
        for name in ("source.zip","installer.cmd","start.ps1","a.exe","../a.zip","a.rar","a.7z","a.lua","a.txt"):
            self.load(name,b"fixture")
            self.assertIsNone(self.study())
        self.load("unit.asi",b"ok")
        for data,key,value in [(self.doc,"tag","v3"),(self.doc,"releaseId",43),(self.doc,"complete",False),
                               (self.release,"withdrawn",True),(self.release,"size",0),(self.release,"asset",5),
                               (self.release,"ambiguousAssets",True),(self.row,"active",False)]:
            with self.subTest(key=key), patch.dict(data,{key:value}):
                self.assertIsNone(self.study())
        with patch.object(local72,"STUDY_DOWNLOAD",1):
            self.assertIsNone(self.study())
        self.assertFalse(self.requests)

    def test_github_disagreement_corruption_limits_and_redirections(self):
        for target,key,value in [(self.meta,"draft",True),(self.meta,"tag_name","v3"),
                                 (self.meta["assets"][0],"name","other.asi"),
                                 (self.meta["assets"][0],"state","deleted"),
                                 (self.meta["assets"][0],"size",2),(self.meta["assets"][0],"digest",None)]:
            with self.subTest(key=key),patch.dict(target,{key:value}):
                self.assertIsNone(self.study())
        for address in ("https://other.invalid/example.asi",self.url+"other.asi",self.url+"example.asi?key=x"):
            with patch.object(self.api,"resolve",return_value=(address,"sha256:"+"0"*64)):
                self.assertIsNone(self.study())
        self.assertFalse(any(url.startswith(self.url) for url in self.requests))
        for body in (b"partial-too-long",b"short",b"changed"):
            self.body=body
            self.assertIsNone(self.study())
        self.load("valid.zip",archive([("scripts/a.luau",b"x"*12)]))
        with patch.object(local72,"STUDY_EXPANDED",10):
            self.assertIsNone(self.study())

    def test_corrupt_link_collision_traversal_and_multiple_manifests(self):
        link=ZipInfo("links")
        link.external_attr=(stat.S_IFLNK|0o777)<<16
        bad_crc=archive([("a.asi",b"fixture")]).replace(b"fixture",b"damaged")
        for payload in (b"corrupt",bad_crc,archive([(link,b"../target")]),archive([("../payload.asi",b"a")]),
                        archive([("A.asi",b"one"),("a.asi",b"two")]),
                        archive([("a/manifest.json",b"{}"),("b/manifest.json",b"{}")])):
            self.load("example.zip",payload)
            self.assertIsNone(self.study())

    def test_transport_error_is_redacted_and_staging_closed(self):
        with patch.object(self.api,"stream",side_effect=OSError("sensitive")):
            with self.assertRaises(OSError) as exc:self.study()
            self.assertNotIn("sensitive",str(exc.exception))
        with patch.object(local72.time,"monotonic",side_effect=[0,95]):
            with self.assertRaises(OSError):self.study()
