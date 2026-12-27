"""Aperçu de démonstration Windows. Aucun profil de production."""
from pathlib import Path
import sys
import importlib
import traceback
import os

HERE=Path(__file__).resolve().parent
os.chdir(HERE)
import desk71
from PySide6.QtCore import QTimer, QLockFile, Qt, QRect

def run():
    lock=QLockFile(str(HERE/".local/preview71.lock"))
    if not lock.tryLock(0):return
    app=desk71.application()
    client=desk71.Demo()
    screen=next((s for s in app.screens() if s!=app.primaryScreen()),app.primaryScreen())
    rect=screen.availableGeometry()
    def signature():
        return tuple(path.stat().st_mtime_ns for path in
            (HERE/"desk71.py",HERE.parent/"desktop65.py",HERE.parent/"model65.py",HERE.parent/"art65.py"))
    path=HERE/".local/qt-state.txt"
    win=None
    last=None
    def reload():
        nonlocal win,last
        try:
            now=signature()
            if now==last:return
            last=now
            if win:
                for name in ("model65","art65","desktop65","desk71"):
                    importlib.reload(sys.modules[name])
            new=desk71.Unified(client)
            if win:
                new.setGeometry(win.geometry())
                new.navigate(win.page)
            else:
                new.setGeometry(QRect(rect.left()+30,rect.top()+64,max(900,rect.width()-555),min(rect.height()-128,900)))
            new.show()
            new.refresh()
            if win:
                win.sync_timer.stop();win.shutdown();win.deleteLater()
            win=new
            path.write_text(f"Qt 7.1 {now[0]} {new.geometry().x()} {new.width()}",encoding="utf8")
        except Exception as e:
            frames=traceback.extract_tb(e.__traceback__)
            path.write_text(type(e).__name__+" "+str([(Path(f.filename).name,f.lineno) for f in frames]),encoding="utf8")
    timer=QTimer()
    timer.timeout.connect(reload)
    timer.start(1250)
    reload()
    if win:app.exec()
    lock.unlock()

if __name__=="__main__":
    try:run()
    except Exception as e:
        (HERE/".local/qt-state.txt").write_text(type(e).__name__,encoding="utf8")
