"""Aperçu de démonstration Windows. Aucun profil de production."""
from pathlib import Path
import sys
import importlib
import traceback
import os
import ctypes as c
from ctypes import wintypes as w

HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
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
    def bounds(widget):
        area=w.RECT()
        if widget and sys.platform=="win32" and c.windll.user32.GetWindowRect(w.HWND(int(widget.winId())),c.byref(area)):
            return area.left,area.top,area.right-area.left,area.bottom-area.top
        return None

    def signature():
        return tuple(path.stat().st_mtime_ns for path in
            (HERE/"desk71.py",HERE/"modui72.py",HERE/"modengine72.py",HERE/"modguide72.py",
             HERE/"modservice72.py",HERE/"cleanup72.py",HERE.parent/"desktop65.py",HERE.parent/"model65.py",HERE.parent/"art65.py"))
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
                for name in ("model65","art65","desktop65","modguide72","modengine72","cleanup72","modservice72","modui72","desk71"):
                    if name in sys.modules:importlib.reload(sys.modules[name])
                if hasattr(client,"installations72"):del client.installations72
            frame=bounds(win)
            new=desk71.Unified(client)
            if win:
                new.resize(win.size())
                new.move(win.frameGeometry().topLeft())
                new.navigate(win.page)
            else:
                new.setGeometry(QRect(rect.left()+30,rect.top()+64,max(900,rect.width()-555),min(rect.height()-128,900)))
            new.show()
            if sys.platform=="win32":
                if not frame and rect.width()>=2000:
                    frame=(rect.left()+34,rect.top()+142,rect.width()-600,min(910,rect.height()-170))
                if frame:
                    c.windll.user32.SetWindowPos(w.HWND(int(new.winId())),None,*frame,0x14)
            new.refresh()
            if win:
                win.sync_timer.stop();win.shutdown();win.deleteLater()
            win=new
            path.write_text(f"Qt 7.2 {now[0]} {new.geometry().x()} {new.width()}",encoding="utf8")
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
