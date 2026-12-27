"""Auto-mise à jour simulée sans requêtes, pip, registre ou lancement de programme."""
import base64
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import Receiver as rt
import runtime65 as qt


class Updater(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.app=self.root/"Receiver.pyw"
        self.original=rt.local_bundle()
        self.app.write_bytes(self.original)
        self.sha="a"*40
        self.entry={"author":{"login":rt.repo.split("/")[0]},"sha":self.sha,
                    "commit":{"verification":{"verified":True}}}
        self.files={name:Path(rt.__file__).with_name(name).read_bytes() for name in (*rt.MODULES,rt.QT_LOCK)}
        key=f"VERSION={rt.VERSION}".encode()
        self.files["Receiver.py"]=self.files["Receiver.py"].replace(key,f"VERSION={rt.VERSION+1}".encode())
        def read(url):
            if "/commits?" in url:return [self.entry]
            name,ref=url.split("/contents/")[1].split("?ref=")
            self.assertEqual(ref,self.sha)
            return dict(type="file",path=name,encoding="base64",content=base64.b64encode(self.files[name]))
        for ctx in (patch.multiple(rt,root=self.root,script=self.app,log=lambda m:None,read_url=read),
                    patch.object(qt,"run",side_effect=AssertionError("Lancement externe"))):
            ctx.start()
            self.addCleanup(ctx.stop)

    def test_signed_staging_and_protected_backup(self):
        with patch.object(qt,"prepare") as prep:
            self.assertIn("prête",rt.update())
            prep.assert_called_once_with(self.root,self.files[rt.QT_LOCK])
            self.assertIn("déjà",rt.update())
        with zipfile.ZipFile(self.app) as package:
            self.assertIsNone(package.testzip())
            self.assertEqual(package.read("Receiver.py"),self.files["Receiver.py"])
        self.assertEqual((self.root/"Receiver.previous").read_bytes(),self.original)

    def test_reject_foreign_unverified_and_invalid_packages(self):
        with patch.object(qt,"prepare") as prep:
            for field,value in (("sha","short"),("author",{"login":"other"}),("commit",{"verification":{"verified":False}})):
                with patch.dict(self.entry,{field:value}):self.assertIsNone(rt.update())
            with patch.dict(self.files,{"art65.py":b"invalid code"}):
                with self.assertRaises(SyntaxError):rt.update()
            prep.assert_not_called()
        self.assertEqual(self.app.read_bytes(),self.original)

    def test_qt_failed_install_keeps_client(self):
        with patch.object(qt,"probe",return_value=False),patch.object(qt,"run",return_value=False) as install:
            with self.assertRaises(ValueError):rt.update()
            args=install.call_args.args[0]
            for flag in ("--require-hashes","--only-binary=:all:","--target","--no-deps"):
                self.assertIn(flag,args)
        self.assertEqual(list(self.root.iterdir()),[self.app])
        self.assertEqual(self.app.read_bytes(),self.original)

    def test_manifest_is_data(self):
        raw=self.files[rt.QT_LOCK]
        for data in (raw+b"\nextra",raw.replace(b"shiboken6",b"unknown"),raw.replace(b"sha256:",b"sha1:"),
                     raw.replace(b"==",b"==2",1),b"-e ."):
            with patch.dict(self.files,{rt.QT_LOCK:data}):
                with self.assertRaises(ValueError):rt.update()
        self.assertEqual(self.app.read_bytes(),self.original)

class LocalRuntime(unittest.TestCase):
    @unittest.skipUnless(os.name=="nt","Dépendances Qt Windows hors écran")
    def test_current_qt(self):
        version,_=qt.lock(Path(rt.__file__).with_name(rt.QT_LOCK).read_bytes())
        self.assertTrue(qt.probe(version))
