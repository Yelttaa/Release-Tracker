"""Synthetic archives only. No installation, Explorer, notification or network access."""
import hashlib
import io
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock,patch
import zipfile

import archives65 as az
import model65
import Receiver as rt
from tools import tracker
from transfers65 import Manager,destination_name


def package(rows=None,method=zipfile.ZIP_DEFLATED):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",compression=method) as z:
        for name,value in rows or [("demo/",""),("demo/data/empty/",""),("demo/version.txt","1.0"),
                                  ("demo/data/preferences.json","{}"),("demo/test.exe","inert")]:
            z.writestr(name,value)
    return buf.getvalue()


class Archives(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.dest=self.root/"transfers"
        self.topic=os.urandom(18).hex()
        self.url="https://github.com/x/a/releases/download/v1/example.zip"
        self.raw=package()
        self.sha=lambda:"sha256:"+hashlib.sha256(self.raw).hexdigest()
        self.client=Mock()
        self.client.return_value.open.side_effect=self.response
        profile=self.root/"profile"
        profile.mkdir()
        self.patches=patch.multiple(rt,root=profile,folder=self.dest,preferences={},completed={},manager=None,
            download_topic=self.topic,protect=lambda b,*a:b,open_directory=Mock(),open_archive=Mock(),notify=Mock(),
            metadata=Mock(side_effect=lambda u:(len(self.raw),self.sha())),build_opener=self.client,
            log=Mock(),last_file=None,save_desktop_settings=Mock())
        self.patches.start()
        self.addCleanup(self.patches.stop)
        self.manager=rt.manager=Manager(rt,threading.Event())

    def response(self,*args,**kwargs):
        stream=io.BytesIO(self.raw)
        stream.status=200
        return stream

    def transfer(self):
        if self.url not in self.manager.items:self.manager.add(self.url)
        item=self.manager.items[self.url]
        self.manager.run_job(self.url,item)
        return rt.completed.get(self.url)

    def test_signed_mobile_and_desktop_share_job(self):
        signed=tracker.desktop_action(self.topic,self.url,True)
        inbox=rt.Receiver(self.topic)
        event=dict(id="demo",topic=inbox.channel,time=int(time.time()),event="message",message=signed["body"])
        inbox.receive(event,Mock())
        self.assertIn(self.url,self.manager.items)
        self.assertIn("déjà",rt.enqueue(self.url,False))
        record=self.transfer()
        self.assertIn("Extraction terminée",record[1])
        directory=Path(record[7])
        self.assertEqual(directory,self.dest/"a"/"v1")
        self.assertEqual((directory/"data/preferences.json").read_text(),"{}")
        self.assertTrue((directory/"data/empty").is_dir())
        self.assertEqual(record[9],3)
        self.assertFalse(list(self.dest.rglob("*.zip")))
        rt.open_directory.assert_called_once_with(directory)
        rt.open_archive.assert_not_called()
        msg=rt.notify.call_args.args[1]
        self.assertIn("3 fichiers extraits",msg)
        self.assertIn("ZIP supprimée",msg)
        self.assertEqual(self.transfer()[7],record[7])
        self.assertEqual(self.client.return_value.open.call_count,1)
        rt.notify.assert_called_once()

    def test_nested_zip_is_a_payload_file(self):
        inner=package([("readme.txt","preserve")])
        self.raw=package([("bundle/readme.txt","example"),("bundle/data/content.zip",inner)])
        record=self.transfer()
        folder=Path(record[7])
        self.assertFalse(record[10])
        self.assertFalse(list(folder.parent.glob("*.zip")))
        self.assertEqual((folder/"data"/"content.zip").read_bytes(),inner)
        self.assertEqual(az.fingerprint(folder),record[8])
        self.assertEqual(record[9],2)
        rt.notify.assert_called_once()
        self.assertIn("ZIP supprimée",rt.notify.call_args.args[1])
        self.assertEqual(self.transfer()[7],record[7])
        rt.notify.assert_called_once()

    def test_per_repo_and_personal_data(self):
        custom=self.root/"custom"
        rt.preferences.update(folders={"x/a":str(custom)},archive_rules={"x/a":{
            "delete_zip":False,"open_folder":False,"notify":False}})
        folder=custom/"a"/"v1"
        folder.mkdir(parents=True)
        private=folder/"version.txt"
        private.write_text("personal")
        record=self.transfer()
        self.assertNotEqual(Path(record[7]),folder)
        self.assertEqual(private.read_text(),"personal")
        self.assertEqual(Path(record[2]).read_bytes(),self.raw)
        rt.open_directory.assert_not_called()
        rt.notify.assert_not_called()

    def test_existing_unowned_archive_never_removed(self):
        dest=self.dest/"a"
        dest.mkdir(parents=True)
        path=dest/(destination_name(self.url)+"-"+self.sha()[7:19]+".zip")
        path.write_bytes(self.raw)
        record=self.transfer()
        self.assertIn("conservé",record[1])
        self.assertEqual(path.read_bytes(),self.raw)
        self.client.return_value.open.assert_not_called()
        self.assertNotIn("supprimée",rt.notify.call_args.args[1])

    def test_corruption_and_bad_hash_keep_zip(self):
        for raw in (b"broken",package([("file","alpha")],0).replace(b"alpha",b"bravo")):
            self.raw=raw
            record=self.transfer()
            self.assertFalse(record[7])
            self.assertEqual(Path(record[10]).read_bytes(),raw)
        self.raw=package()
        rt.metadata.side_effect=lambda u:(len(self.raw),"sha256:"+"0"*64)
        record=self.transfer()
        self.assertIn("SHA-256",record[1])
        self.assertTrue(Path(record[10]).name.endswith(".zip.refuse"))
        self.assertEqual(Path(record[10]).read_bytes(),self.raw)
        self.assertFalse(record[7])
        rt.open_directory.assert_not_called()
        rt.notify.assert_not_called()

    def test_no_space_at_unpack(self):
        with patch.object(az,"free_space",side_effect=az.Unsafe("Espace disque insuffisant")):
            record=self.transfer()
        self.assertIn("insuffisant",record[1])
        self.assertTrue(Path(record[10]).is_file())
        self.assertFalse((self.dest/"a"/"v1").exists())

    def test_pause_mid_extraction_then_resume(self):
        original=az.stream
        def pause(*args,**kwargs):
            if len(args)>3:self.manager.stop.set()
            return original(*args,**kwargs)
        with patch.object(az,"stream",side_effect=pause):
            self.assertIsNone(self.transfer())
        self.assertEqual(len(list(self.dest.rglob("*.zip"))),1)
        self.assertFalse(list(self.dest.rglob(".rt-*")))
        self.manager=Manager(rt,threading.Event())
        record=self.transfer()
        self.assertEqual(record[9],3)
        self.assertEqual(self.client.return_value.open.call_count,1)

    def test_paths_symlinks_duplicates_and_large_expansion(self):
        symlink=zipfile.ZipInfo("shortcut")
        symlink.external_attr=0o120777<<16
        entries=[[(p,"x")] for p in ("../escape","a/../outside","a\\..\\escape","aux.txt",
                                      "/absolute","file.txt:ads","C:/temp","x. ","desktop.ini")]
        entries.extend([[(symlink,"outside")],[("A.txt","1"),("a.txt","2")],[("a","x"),("a/b","x")],
                        [("large",b"A"*(2*1024**2))]])
        for rows in entries:
            with self.subTest(path=str(rows[0][0])):
                path=self.root/"test.zip"
                path.write_bytes(package(rows))
                with self.assertRaises(az.Unsafe):az.inspect(path,lambda:None)

    def test_manifest_verification_and_limits(self):
        with patch.object(az,"LIMIT",5):
            self.assertFalse(self.transfer()[7])
        with patch.object(az,"fingerprint",return_value="mismatch"):
            record=self.transfer()
            self.assertFalse(record[7])
            self.assertTrue(Path(record[10]).exists())
            self.assertFalse((self.dest/"a"/"v1").exists())
        rt.open_directory.assert_not_called()

    def test_associated_installation_is_forbidden(self):
        rt.preferences["installations"]={"x/a":str(self.dest)}
        record=self.transfer()
        self.assertFalse(record[7])
        self.assertFalse(self.dest.exists())
        self.client.return_value.open.assert_not_called()

    def test_assisted_update_after_zip_removal(self):
        record=self.transfer()
        original=self.root/"installed"
        original.mkdir()
        (original/"version.txt").write_text("0.8")
        args=(original,Path(record[7]),"v1",record[3],record[8])
        plan=az.use_verified(rt,rt.preview_files,*args)
        self.assertIn(["version.txt","Conflit"],plan)
        (Path(record[7])/"version.txt").write_text("modified")
        with self.assertRaises(az.Unsafe):az.use_verified(rt,rt.preview_files,*args)
        self.assertEqual((original/"version.txt").read_text(),"0.8")

    def test_previous_versions_protected(self):
        rt.preferences["keep_versions"]=False
        first=Path(self.transfer()[7])
        self.url=self.url.replace("/v1/","/v2/")
        second=Path(self.transfer()[7])
        self.assertTrue((first.parent/"_Archives"/"v1").is_dir())
        (second/"personal.txt").write_text("local")
        self.url=self.url.replace("/v2/","/v3/")
        self.transfer()
        self.assertTrue((second/"personal.txt").is_file())

    def test_interruption_after_publication_is_idempotent(self):
        from transfers65 import Suspended
        with patch.object(az,"delete_owned",side_effect=Suspended()):
            self.assertIsNone(self.transfer())
        self.assertTrue((self.dest/"a"/"v1").is_dir())
        self.assertEqual(len(list(self.dest.rglob("*.zip"))),1)
        self.manager=Manager(rt,threading.Event())
        entry=self.transfer()
        self.assertEqual(Path(entry[7]),self.dest/"a"/"v1")
        self.assertEqual(len(list((self.dest/"a").iterdir())),1)
        self.assertEqual(self.client.return_value.open.call_count,1)

    def test_downloading_older_version_does_not_move_newer_release(self):
        rt.preferences["keep_versions"]=False
        self.url=self.url.replace("/v1/","/v5/")
        latest=Path(self.transfer()[7])
        self.url=self.url.replace("/v5/","/v2/")
        older=Path(self.transfer()[7])
        self.assertTrue(latest.is_dir() and older.is_dir())

    def test_large_transfer_and_no_published_digest(self):
        data=os.urandom(8*1024**2)
        self.raw=package([("contents.bin",data)],zipfile.ZIP_STORED)
        rt.metadata.side_effect=lambda url:(len(self.raw),None)
        entry=self.transfer()
        self.assertEqual(entry[5],"CRC vérifié")
        self.assertEqual((Path(entry[7])/"contents.bin").read_bytes(),data)
        self.assertEqual(entry[6],len(self.raw))

    def test_replaced_zip_does_not_get_deleted(self):
        path=self.root/"RT-test.zip"
        path.write_bytes(self.raw)
        folder=self.root/"extracted"
        folder.mkdir()
        job=dict(owned=az.stamp(path),archive=str(path),integrity="CRC vérifié")
        path.write_bytes(b"personal")
        self.assertFalse(az.delete_owned(rt,path,job,self.sha(),folder,az.fingerprint(folder),lambda:None))
        self.assertEqual(path.read_bytes(),b"personal")

    def test_cancel_during_extraction_keeps_archive(self):
        original=az.stream
        def cancel(*args,**kwargs):
            if len(args)>3:self.manager.control(self.url,"cancel")
            return original(*args,**kwargs)
        with patch.object(az,"stream",side_effect=cancel):
            entry=self.transfer()
        self.assertIn("Annulé",entry[1])
        self.assertTrue(Path(entry[10]).is_file())
        self.assertFalse(entry[7])
        rt.open_directory.assert_not_called()
        rt.notify.assert_not_called()

    def test_incomplete_queue_is_read_only(self):
        self.manager.add(self.url)
        path=self.manager.path
        raw=path.read_bytes()[:-1]+b',"bad":{}}'
        path.write_bytes(raw)
        fresh=Manager(rt,threading.Event())
        fresh.start()
        self.assertTrue(fresh.readonly)
        self.assertFalse(fresh.threads or fresh.snapshot())
        self.assertIn("indisponible",fresh.add(self.url))
        self.assertEqual(path.read_bytes(),raw)

    def test_replaced_partial_is_never_removed(self):
        self.manager.add(self.url)
        job=self.manager.items[self.url]
        path=self.manager.part(job)
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"first")
        job["partial_id"]=self.manager.part_id(job)
        path.rename(path.with_suffix(".original"))
        path.write_bytes(b"personal")
        self.manager.control(self.url,"cancel")
        self.assertEqual(path.read_bytes(),b"personal")

    def test_network_interruption_preserves_partial(self):
        stream=io.BytesIO(self.raw[:30])
        stream.status=200
        self.client.return_value.open.side_effect=[stream,ConnectionError(),ConnectionError()]
        with patch.object(self.manager.stop,"wait"):
            self.assertIsNone(self.transfer())
        self.manager=Manager(rt,threading.Event())
        job=self.manager.items[self.url]
        self.assertTrue(job["pause"])
        self.assertEqual(self.manager.part(job).read_bytes(),self.raw[:30])
        self.manager.control(self.url,"resume")
        response=io.BytesIO(self.raw[30:])
        response.status=206
        response.headers={"Content-Range":f"bytes 30-{len(self.raw)-1}/{len(self.raw)}"}
        self.client.return_value.open.side_effect=[response]
        self.assertEqual(self.transfer()[9],3)
        self.assertEqual(self.client.return_value.open.call_args.args[0].get_header("Range"),"bytes=30-")

    def test_archive_options_compatible_export(self):
        public=model65.portable({"folders":{"x/a":"private"},"delete_zip":False})
        self.assertNotIn("folders",public)
        self.assertFalse(model65.validate(public,rt)["delete_zip"])
        for field in model65.ARCHIVE_KEYS:public.pop(field)
        self.assertTrue(model65.validate(public,rt)["extract"])
        self.assertTrue(all(az.options({},"x/a").values()))
