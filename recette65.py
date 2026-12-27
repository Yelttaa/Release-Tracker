"""Tests hors réseau du moniteur et du client avec identifiants jetables."""
import os
from pathlib import Path
import sys
import tempfile
import unittest


def offline(event,args):
    if event in {"socket.connect","socket.getaddrinfo","socket.sendto","os.startfile",
                 "winreg.SetValue","winreg.DeleteValue"}:
        raise RuntimeError("Accès externe interdit pendant la recette")


def main():
    here=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="RT65-") as home:
        keep={"SYSTEMROOT","WINDIR","COMSPEC","SYSTEMDRIVE","TEMP","TMP","PATH","LANG",
              "PROGRAMFILES","PROGRAMDATA","PROCESSOR_ARCHITECTURE","TZ"}
        for key in list(os.environ):
            if key.upper() not in keep:del os.environ[key]
        os.environ.update(HOME=home,USERPROFILE=home,APPDATA=home,LOCALAPPDATA=home,
                          QT_QPA_PLATFORM="offscreen",PYTHONIOENCODING="utf-8")
        previous=Path.cwd()
        os.chdir(home)
        try:
            sys.path.insert(0,str(here))
            sys.addaudithook(offline)
            tests=unittest.defaultTestLoader.loadTestsFromNames(
                ["test_sync65","test_tracker","test_notes","test_runtime65","test_audit"])
            # Report counts and test identifiers only. No payloads or stack traces.
            result=unittest.TestResult()
            tests.run(result)
            for test,_ in result.failures+result.errors:print("Échec",test.id())
            print(f"{result.testsRun} tests exécutés, {len(result.skipped)} ignorés.")
            if not result.wasSuccessful() or result.testsRun==0 or (os.name=="nt" and result.skipped):
                raise SystemExit(1)
        finally:
            os.chdir(previous)


if __name__=="__main__":main()
