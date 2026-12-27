"""Passe de tests locale et rendu, sans capture du bureau."""
from pathlib import Path
import json
import time
import subprocess
import sys
import os
import tempfile

out=Path("preview65")
out.mkdir(exist_ok=True)
pages=[int(v) for v in sys.argv[1:]] or list(range(9))
def publish(title,ready=False,tests=None):
    tmp=out/"test.tmp"
    tmp.write_text(json.dumps(dict(time=time.time(),title=title,reload=ready,tests=tests or [],page=pages[-1])),encoding="utf-8")
    tmp.replace(out/"test.json")
    print(title,flush=True)

publish("Tests hors ligne en cours…")
def isolated(args,**kwargs):
    with tempfile.TemporaryDirectory() as home:
        env=dict(os.environ,LOCALAPPDATA=home,APPDATA=home,QT_QPA_PLATFORM="offscreen",PYTHONIOENCODING="utf-8")
        return subprocess.run([sys.executable,"-B",*args],env=env,**kwargs)

result=isolated(["-m","unittest","discover","-v"],capture_output=True)
lines=result.stderr.decode("utf-8",errors="replace").splitlines()
names=[line.split(" ")[0]+"    "+("OK" if line.endswith(" ok") else "À vérifier") for line in lines if line.startswith("test_")]
if result.returncode:
    publish("Échec des tests • version précédente conservée",tests=names)
    print("\n".join(lines[-20:]))
    sys.exit(1)
publish(f"{len(names)} tests • Vérification du rendu de {len(pages)} page(s)…",tests=names)
result=isolated(["render65.py",*map(str,pages)])
if result.returncode:
    publish("Échec du rendu • version précédente conservée")
    sys.exit(1)
publish(f"{len(names)} tests réussis   •   {len(pages)} rendus Qt   •   "+time.strftime("%H:%M:%S"),True,names)
