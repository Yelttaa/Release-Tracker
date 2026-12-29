"""Contrôles du service complet sur des fichiers temporaires et un relais isolé."""
from pathlib import Path
import json
import unittest
from unittest.mock import patch
import test_modservice72 as helpers
import unified71


class Operations(unittest.TestCase):
    def setUp(self):
        c=self.case=helpers.Service()
        self.addCleanup(c.doCleanups)
        c.setUp()

    def test_scanner_requires_consent_and_handles_moved_download(self):
        c=self.case
        c.file.parent.mkdir(parents=True,exist_ok=True)
        job=next(iter(c.agent.jobs.values()))
        (c.agent.folder(job)/"module.asi").rename(c.file)
        report=c.action("scan",full=True)
        self.assertTrue(report["matches"][c.row["repo"]]["adoptable"])
        self.assertEqual(c.file.read_text(),"v1")
        self.assertFalse(c.service.local["demo"].get("approval"))
        self.assertEqual(c.action("adopt",ids=["demo"])["count"],1)
        self.assertTrue(c.action("verify","demo")["verified"])

    def test_changing_type_revokes_future_approval(self):
        c=self.case
        c.approve()
        c.row["repoType"]="windows"
        c.service.review()
        self.assertNotIn("approval",c.service.local["demo"])
        with self.assertRaises(ValueError):c.action("install","demo")
        self.assertFalse(c.file.exists())

    def test_migration_of_extension_keeps_original(self):
        c=self.case
        c.row["repoType"]="extension"
        old=c.root.parent/"origin"
        old.mkdir()
        def manifest(v,perms):
            return json.dumps(dict(name="Orbite",manifest_version=3,version=str(v),permissions=perms))
        (old/"manifest.json").write_text(manifest(1,[]))
        c.version(2,tree={"manifest.json":manifest(2,["storage"])})
        dest=c.root.parent/"permanent"
        c.action("external-root","demo",path=dest)
        plan=c.action("external-preview","demo",previous=str(old))
        self.assertIn("storage",plan["addedPermissions"])
        self.assertEqual(Path(plan["migrateFrom"]),old)
        self.assertFalse(dest.exists())
        c.action("external-apply","demo",signature=plan["signature"],previous=str(old))
        self.assertEqual((old/"manifest.json").read_text(),manifest(1,[]))
        self.assertTrue((dest/"manifest.json").is_file())
        self.assertIn(str(old),c.service.local["demo"]["protectedPaths"])

    def test_short_windows_file_lock(self):
        target=self.case.root/"prefs.dpapi"
        error=PermissionError()
        error.winerror=5
        replace=Path.replace
        attempts=[]
        def locked(path,to):
            attempts.append(path)
            if len(attempts)==1:raise error
            return replace(path,to)
        with patch.object(Path,"replace",locked):
            unified71.save_private(target,{"v":123})
        self.assertEqual(unified71.read_private(target),{"v":123})
        self.assertEqual(len(attempts),2)
