"""Dépendances Qt Windows x64, isolées du Python et des profils existants."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import archives65 as az


def lock(data):
    lines=data.decode("ascii").splitlines()
    if len(lines)!=2:raise ValueError("Liste Qt inattendue")
    versions=[]
    for name,line in zip(("PySide6-Essentials","shiboken6"),lines):
        match=re.fullmatch(name+r"==([0-9]+\.[0-9]+\.[0-9]+) --hash=sha256:[0-9a-f]{64}",line)
        if not match:raise ValueError("Dépendance Qt non validée")
        versions.append(match[1])
    if versions[0]!=versions[1]:raise ValueError("Versions Qt incompatibles")
    return versions[0],("\n".join(lines)+"\n").encode("ascii")


def target(root,data):
    version,raw=lock(data)
    return az.safe_path(root/("Qt-"+version+"-"+hashlib.sha256(raw).hexdigest()[:16]))


def configure(root,data):
    path=target(root,data)
    if path.is_dir():sys.path.insert(0,str(path))


def run(args,timeout):
    env={k:v for k,v in os.environ.items() if k.upper() in {
        "SYSTEMROOT","WINDIR","COMSPEC","TEMP","TMP","PROGRAMFILES","PROGRAMDATA","SYSTEMDRIVE","PROCESSOR_ARCHITECTURE"}}
    env.update(PIP_CONFIG_FILE=os.devnull,QT_QPA_PLATFORM="offscreen",
               PATH=str(Path(os.environ["SystemRoot"])/"System32"))
    result=subprocess.run([sys.executable,"-I","-B",*args],env=env,timeout=timeout,
        stdin=subprocess.DEVNULL,stderr=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    return result.returncode==0


def probe(version,path=None):
    code="""import sys
from pathlib import Path
dest=sys.argv[2]
if dest:sys.path.insert(0,dest)
import PySide6,shiboken6
from PySide6 import QtCore,QtGui,QtWidgets,QtSvg
if PySide6.__version__!=sys.argv[1] or shiboken6.__version__!=sys.argv[1]:sys.exit(1)
if dest and any(not Path(m.__file__).resolve().is_relative_to(Path(dest).resolve())
                for m in [PySide6,shiboken6,QtCore,QtWidgets,QtGui,QtSvg]):sys.exit(2)
if not (Path(PySide6.__file__).parent/'plugins'/'platforms'/'qwindows.dll').is_file():sys.exit(3)
app=QtWidgets.QApplication([])
sys.exit(0 if app.platformName()=='offscreen' else 4)"""
    return run(["-S","-c",code,version,str(path)],30) if path else run(["-c",code,version,""],30)


def prepare(root,data,wheels=None):
    version,raw=lock(data)
    dest=target(root,raw)
    if dest.exists():
        if not probe(version,dest):raise ValueError("Installation Qt locale invalide")
        return dest
    if wheels is None and probe(version):return None
    with tempfile.TemporaryDirectory(prefix=".qt-",dir=root) as folder:
        stage=Path(folder)/"qt"
        manifest=Path(folder)/"requirements.txt"
        manifest.write_bytes(raw)
        source=["--no-index","--find-links",str(wheels)] if wheels is not None else ["--index-url","https://pypi.org/simple"]
        if not run(["-m","pip","--isolated","--disable-pip-version-check","--no-input","install",
                    "--no-compile","--no-deps","--only-binary=:all:","--require-hashes","--target",str(stage),
                    *source,"-r",str(manifest)],300) or not probe(version,stage):
            raise ValueError("Installation ou contrôle de Qt impossible")
        if az.safe_path(dest).exists():raise FileExistsError()
        stage.rename(dest)
    if not probe(version,dest):raise ValueError("Qt ne fonctionne pas après déplacement")
    return dest
