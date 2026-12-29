from pathlib import Path
import ctypes as c
import os
import struct
import tempfile
import time
import unittest
from unittest.mock import patch
import uuid
import zlib

from test_transfers import Transport, makezip, windows
from transfer7 import windows_reader


def small_rar(name=b"wrapper/file.txt",data=b"Test"):
    # RAR 4 sans compression, aucun binaire tiers.
    def header(kind,flags,body):
        block=struct.pack("<BHH",kind,flags,len(body)+7)+body
        return struct.pack("<H",zlib.crc32(block)&65535)+block
    record=struct.pack("<IIBIIBBHI",len(data),len(data),2,zlib.crc32(data),0,20,48,len(name),32)
    return (b"Rar!\x1a\x07\x00"+header(0x73,0,b"\0"*6)+header(0x74,0x8000,record+name)+
            data+header(0x7b,0,b""))


def small_7z():
    lib=windows_reader("7z")
    ptr=c.c_void_p
    def method(name,result,*args):
        f=getattr(lib,"archive_"+name)
        f.argtypes=list(args)
        f.restype=result
        return f
    archive=method("write_new",ptr)()
    entry=method("entry_new",ptr)()
    buf=c.create_string_buffer(10000)
    used=c.c_size_t()
    try:
        if method("write_set_format_7zip",c.c_int,ptr)(archive)!=0:
            raise unittest.SkipTest("Création 7z non disponible")
        assert method("write_open_memory",c.c_int,ptr,ptr,c.c_size_t,ptr)(archive,buf,len(buf),c.byref(used))==0
        method("entry_set_pathname",None,ptr,c.c_char_p)(entry,b"wrapper/file.txt")
        method("entry_set_size",None,ptr,c.c_int64)(entry,4)
        method("entry_set_filetype",None,ptr,c.c_int)(entry,0o100000)
        method("entry_set_perm",None,ptr,c.c_int)(entry,0o644)
        assert method("write_header",c.c_int,ptr,ptr)(archive,entry)==0
        assert method("write_data",c.c_ssize_t,ptr,c.c_char_p,c.c_size_t)(archive,b"Test",4)==4
        assert method("write_close",c.c_int,ptr)(archive)==0
        return buf.raw[:used.value]
    finally:
        method("entry_free",None,ptr)(entry)
        method("write_free",c.c_int,ptr)(archive)


class Assets(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.agent=windows.Agent(self.root,None,[{"repo":"demo/atlas"}],can_open=True)
        self.addCleanup(self.agent.db.close)
        self.launch=patch.object(windows.os,"startfile",create=True)
        self.open=self.launch.start()
        self.addCleanup(self.launch.stop)

    def transfer(self,name,data=b"File",asset=1,**options):
        api=Transport(data)
        self.agent.api=api
        cmd=dict(repo="demo/atlas",tag="v1",release="gh-22",asset=asset,
                 file=name,total=len(data),kind="download",id=str(uuid.uuid4()),
                 expires=(time.time()+300)*1000,**options)
        self.agent.accept(cmd)
        job=self.agent.jobs[cmd["id"]]
        self.agent.update(job,state="running")
        self.agent.run_job(job)
        return job

    def test_multiple_siblings(self):
        with patch.object(windows.archive,"inspect",side_effect=AssertionError):
            for i,ext in enumerate(("asi","DLL","ini","json","xml","lua","luau","txt","pak"),1):
                name="Sample."+ext
                job=self.transfer(name,asset=i)
                self.assertEqual(job["state"],"done")
                folder=self.agent.folder(job)
                self.assertEqual(folder.name,"atlas - v1")
                self.assertEqual((folder/name).read_bytes(),b"File")
                self.assertTrue(job["verified"] and self.agent.valid_file(job))
                self.assertFalse(job["extracted"])
                self.assertNotIn("proof",job)
                self.open.assert_called_with(str(folder))
                if os.name=="nt":
                    self.assertIn("ZoneId=3",Path(str(folder/name)+":Zone.Identifier").read_text())
        self.assertEqual(len(list(folder.iterdir())),9)
        with self.assertRaises(ValueError):self.transfer("Sample.asi")
        copy=self.transfer("Sample.asi",repeat=True)
        self.assertEqual(self.agent.folder(copy).name,"atlas - v1 (2)")
        (folder/name).write_bytes(b"Changed")
        with self.assertRaises(ValueError):self.agent.checked_destination(job)

    def test_protect_existing_sibling(self):
        j=self.transfer("data.asi")
        target=self.agent.folder(j)/"settings.ini"
        target.write_bytes(b"Personal")
        self.assertEqual(self.transfer("settings.ini",asset=2)["state"],"error")
        self.assertEqual(target.read_bytes(),b"Personal")

    def test_reject_unsafe_names(self):
        for name in ("con.dll","desktop.ini","../file.asi","file.dll.exe","A:evil.ini","test.asi\n",
                     "NUL.json","hidden\u202e.dll","dir\\data.xml","data.txt.exe","data.asi:stream",
                     "README.txt","SHA256SUMS.txt","changelog-v2.txt","checksums.txt"):
            with self.subTest(name=name),self.assertRaises(ValueError):self.transfer(name)
        self.open.assert_not_called()

    def test_broken_checksum(self):
        with patch.object(Transport,"resolve",return_value=("fixture","sha256:"+"0"*64)):
            j=self.transfer("test.ASI")
        self.assertEqual(j["state"],"error")
        self.assertFalse(self.agent.folder(j).exists())
        self.open.assert_not_called()

    def test_unsupported_system_retains_archive(self):
        with patch.object(windows,"windows_reader",return_value=None):
            j=self.transfer("Pack.rar",small_rar())
        self.assertTrue(j["retained"] and not j["extracted"])
        self.assertTrue((self.agent.folder(j)/"Pack.rar").is_file())
        self.open.assert_called_once_with(str(self.agent.folder(j)))

    def test_rar(self):
        if not windows_reader("rar"):self.skipTest("Lecteur RAR indisponible")
        self.check_archive("rar",small_rar())

    def test_seven_zip(self):
        if not windows_reader("7z"):self.skipTest("Lecteur 7Z indisponible")
        self.check_archive("7z",small_7z())

    def check_archive(self,fmt,payload):
        job=self.transfer("data."+fmt,payload)
        self.assertEqual(job["state"],"done")
        self.assertTrue(job["removed"] and job["extracted"])
        self.assertEqual((self.agent.folder(job)/"wrapper"/"file.txt").read_bytes(),b"Test")
        self.assertFalse((self.agent.folder(job)/"file.txt").exists())
        self.assertTrue(self.agent.valid_folder(job))
        self.open.assert_called_once_with(str(self.agent.folder(job)))

    def test_malformed_and_traversal(self):
        if not windows_reader("rar"):self.skipTest("Lecteur RAR indisponible")
        for idx,payload in enumerate([small_rar(b"../evil.txt"),small_rar(b"CON.ini"),b"broken",makezip()],1):
            j=self.transfer("a.rar",payload,asset=idx)
            self.assertEqual(j["state"],"error")
            self.assertFalse(self.agent.folder(j).exists())
        self.assertFalse(list(self.root.rglob("evil.txt")))
        self.open.assert_not_called()
