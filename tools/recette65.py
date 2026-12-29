"""Tests hors réseau du moniteur et du client avec identifiants jetables."""
import os
from pathlib import Path
import sys
import tempfile
import traceback
import unittest


def offline(event,args):
    if event in {"socket.connect","socket.getaddrinfo","socket.sendto","os.startfile",
                 "winreg.SetValue","winreg.DeleteValue"}:
        raise RuntimeError("Accès externe interdit pendant la recette")


class Report(unittest.TestResult):
    def report(self,test,error):
        frames=traceback.extract_tb(error[2])
        frame=next((x for x in reversed(frames) if Path(x.filename).name.startswith("test_")),frames[-1])
        # Never include arguments, paths or the exception message.
        print(f"::error::{test.id()} - {error[0].__name__}, "
              f"{Path(frame.filename).name} L{frame.lineno} (Python {sys.version_info.minor})")

    def addError(self,test,error):
        self.report(test,error)
        super().addError(test,error)

    def addFailure(self,test,error):
        self.report(test,error)
        super().addFailure(test,error)


def main():
    root=Path(__file__).resolve().parents[1]
    tests_dir=root/"tests"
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
            sys.path[:0]=[str(root),str(tests_dir)]
            sys.addaudithook(offline)
            modules=["test_sync65","test_tracker","test_notes","test_runtime65","test_audit"]
            if "--all" in sys.argv:
                modules=[path.stem for path in sorted(tests_dir.glob("test_*.py"))]
            tests=unittest.defaultTestLoader.loadTestsFromNames(modules)
            # Report counts and test identifiers only. No payloads or stack traces.
            result=Report()
            tests.run(result)
            for test,_ in result.skipped:print(f"::warning::{test.id()} ignoré")
            print(f"{result.testsRun} tests exécutés, {len(result.skipped)} ignorés.")
            if not result.wasSuccessful() or result.testsRun==0 or (os.name=="nt" and result.skipped):
                raise SystemExit(1)
        finally:
            os.chdir(previous)


if __name__=="__main__":main()
