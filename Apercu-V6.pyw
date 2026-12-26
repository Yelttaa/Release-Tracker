"""Aperçu V6.5 hors ligne. Relancer réaffiche la fenêtre ouverte."""
import sys
import subprocess
from pathlib import Path

root=Path(__file__).resolve().parent
exe=root/".venv"/"Scripts"/"pythonw.exe"
if not exe.is_file():
    exe=Path(sys.executable)
subprocess.Popen([str(exe),"-B","-I",str(root/"Receiver.py"),"--preview"],cwd=root)
