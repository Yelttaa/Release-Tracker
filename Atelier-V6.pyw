"""Lancer l’atelier uniquement dans un clone de développement de confiance."""
from pathlib import Path
import queue
import subprocess
import sys
import threading

root=Path(__file__).resolve().parent
pythonw=root/".venv"/"Scripts"/"pythonw.exe"
if pythonw.is_file() and Path(sys.executable).resolve()!=pythonw.resolve():
    subprocess.Popen([str(pythonw),"-B","-I",str(Path(__file__).resolve())],cwd=root)
    sys.exit(0)

sys.path.insert(0,str(root))
import Receiver as rt

owner=rt.Instance(True)
if not owner.primary:
    owner.close()
    sys.exit(0)
try:
    rt.taskbar_identity(True)
    from desktop65 import application
    from atelier65 import Atelier
    app=application()
    panel=None
    stop=threading.Event()
    requests=queue.Queue()
    tray=threading.Thread(target=rt.tray,args=(stop,requests,True),daemon=True)
    tray.start()
    controller=Atelier(sys.modules["__main__"])
    app.exec()
    stop.set()
    tray.join(2)
finally:
    owner.close()
