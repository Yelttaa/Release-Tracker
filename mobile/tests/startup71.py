"""Vérification manuelle de session Windows, hors de la vraie clé de démarrage."""
import json
import os
import sys
import time
import subprocess
import tempfile
import threading
import uuid
from pathlib import Path
import ctypes
import winreg

mobile=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(mobile),str(mobile/"tools"/"lab")]
import unified71 as app
import windows
from lab71 import Lab,lab,sources
from unittest.mock import patch


def measure():
    class Memory(ctypes.Structure):
        _fields_=[("size",ctypes.c_ulong),("faults",ctypes.c_ulong)]+[
            (n,ctypes.c_size_t) for n in ("peak","working","pa","pb","pc","pd","pf","maxpf","private")]
    counters=Memory()
    counters.size=ctypes.sizeof(counters)
    assert ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1),ctypes.byref(counters),counters.size)
    return round(counters.working/1048576,2),round(counters.private/1048576,2)


def probe():
    scratch=Path(os.environ["RT71_TEST_DIR"])
    assert scratch.is_relative_to(Path(tempfile.gettempdir())) and scratch.name.startswith("rt71-start-")
    windows.ROOT=scratch
    api=Lab()
    assert app.read_private(scratch/"identity.bin")["origin"]==api.origin
    original=app.rt.tray
    def observe(stop,requests,**kwargs):
        def monitor():
            try:
                assert app.rt.online.wait(15)
                assert app.rt.tray_image
                assert ctypes.windll.user32.FindWindowW("ReleaseTrackerWindow71","Release Tracker")
                assert not any(n.startswith("PySide6.") for n in sys.modules)
                assert requests.empty()
                base=time.perf_counter(),time.process_time()
                time.sleep(65)
                elapsed=time.perf_counter()-base[0]
                cpu=(time.process_time()-base[1])*100/elapsed
                memory,private=measure()
                assert requests.empty()
                summary={"secondes":round(elapsed,2),"memoire_Mio":memory,"privee_Mio":private,
                         "cpu_coeur":round(cpu,3),"cpu_total":round(cpu/(os.cpu_count() or 1),3)}
                (scratch/"result.json").write_text(json.dumps(summary))
            finally:stop.set()
        threading.Thread(target=monitor,daemon=True).start()
        original(stop,requests,hidden=True,**kwargs)
    with patch.object(app.rt,"tray",observe):
        app.run()


def check():
    import iphone71
    api=Lab()
    status=api.send(op="status")
    assert status["tracked"]==3 and not status["devices"] and not status["queue"]
    with tempfile.TemporaryDirectory(prefix="rt71-start-") as work:
        scratch=Path(work)
        path="Software\\RT71Test-"+uuid.uuid4().hex
        try:
            with patch.object(app.rt,"RUN",path):
                app.register()
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER,path) as key:
                    recorded=winreg.QueryValueEx(key,"ReleaseTrackerUnified71")
                args=app.startup_args()
                assert recorded==(subprocess.list2cmdline(args),winreg.REG_SZ)
                assert Path(args[0]).is_file() and Path(args[2]).is_file() and args[-1]=="--background"
            with patch.object(iphone71,"RUN_ONCE",path):
                iphone71.schedule_once()
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER,path) as key:
                    cmd,kind=winreg.QueryValueEx(key,"ReleaseTracker71LabOnce")
                    assert cmd.endswith("--once") and "iphone71.py" in cmd and kind==winreg.REG_SZ
                iphone71.schedule_once(False)
        finally:
            try:winreg.DeleteKey(winreg.HKEY_CURRENT_USER,path)
            except FileNotFoundError:pass
        print("Registre temporaire Windows • commande vérifiée puis clé de test retirée")
        app.save_private(scratch/"identity.bin",app.read_private(lab/"identity.bin"))
        app.save_private(scratch/"approved71.dpapi",[dict(repo=r["repo"],star=r["star"]) for r in sources()])
        env={**os.environ,"RT71_TEST_DIR":str(scratch),"QT_QPA_PLATFORM":"offscreen","PYTHONDONTWRITEBYTECODE":"1"}
        # Même interpréteur et arguments, avec une sonde qui fournit uniquement le profil de test.
        args[2]=str(Path(__file__).resolve())
        def launch():
            return subprocess.Popen(args,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
        initial=launch()
        for i in range(50):
            if (scratch/"client.lock").exists():break
            time.sleep(.15)
        assert (scratch/"client.lock").exists()
        other=launch()
        assert other.wait(8)==0 and initial.poll() is None
        assert initial.wait(95)==0
        print("Session sans fenêtre, icône native chargée, relais de test joignable, second lancement refusé")
        print(json.loads((scratch/"result.json").read_text()))


if __name__=="__main__":
    if sys.argv[1:]==["--background"]:probe()
    elif not sys.argv[1:]:check()
