"""Test du démarrage réduit. Seule la VM GitHub jetable teste le vrai registre Run."""
import json
import os
from pathlib import Path
import traceback
import secrets
import subprocess
import sys
import tempfile
from types import SimpleNamespace


# The temporary launcher loads the packaged desktop. No listener, production
# mutex, real tray icon, scheduled checks or calls to Receiver.main().
PROBE = """import json, os, sys, threading
from pathlib import Path
base=Path(__file__).resolve().parent
def failed(kind,value,tb):
    while tb.tb_next:tb=tb.tb_next
    (base/'failure').write_text(kind.__name__+' L'+str(tb.tb_lineno),encoding='ascii')
sys.excepthook=failed
os.environ.update(LOCALAPPDATA=str(base),APPDATA=str(base),USERPROFILE=str(base),
                  QT_QPA_PLATFORM='offscreen')
sys.path.insert(0,str(base/'Receiver.pyw'))
def offline(event,args):
    if event in ('socket.connect','socket.getaddrinfo','os.startfile',
                 'winreg.SetValue','winreg.DeleteValue','subprocess.Popen'):
        raise RuntimeError()
sys.addaudithook(offline)
import Receiver as rt
assert rt.auto and sys.flags.isolated and rt.root.parent.resolve()==base
topic,_=rt.load_profile()
rt.load_desktop_settings()
assert topic and rt.preferences['background']
scope='RT65.Validation.'+base.name
rt.instance=rt.Instance(False,scope,False)
other=rt.Instance(False,scope,False)
assert rt.instance.primary and not other.primary
other.close()
tray=rt.tray
finished=threading.Event()
def hidden(stop,requests,preview):
    tray(stop,requests,preview,hidden=True)
    finished.set()
rt.tray=hidden
stop=threading.Event()
timer=threading.Timer(1.2,stop.set)
timer.start()
rt.desktop(stop,topic)
rt.instance.close()
assert finished.is_set() and 'PySide6.QtWidgets' not in sys.modules
(base/'ok').write_text(str(rt.VERSION),encoding='ascii')
"""


def replay(home,rt,migration,mode):
    exe=Path(sys.executable).with_name("pythonw.exe")
    probe=home/"Session de test.pyw"
    probe.write_text(PROBE,encoding="utf-8")
    bundle=home/"Receiver.pyw"
    bundle.write_bytes(rt.local_bundle())
    profile=home/rt.root.name
    profile.mkdir()
    topic=secrets.token_hex(18)
    (profile/"Receiver.dat").write_bytes(rt.protect(json.dumps([topic,False]).encode()))
    (profile/"Desktop.dat").write_bytes(rt.protect(json.dumps(
        dict(preferences=dict(background=True),completed={})).encode()))
    expected=migration.command(probe,exe)
    if mode=="--registre-temporaire":
        verify_registry(probe,expected,migration)
    if mode=="--session-github":
        verify_runner(probe,expected,rt,migration)
    # Launch only our own known command, never text obtained from the registry.
    env={k:os.environ[k] for k in ("SystemRoot","WINDIR","COMSPEC","TEMP","TMP") if k in os.environ}
    env.update(LOCALAPPDATA=str(home),APPDATA=str(home),USERPROFILE=str(home),
               QT_QPA_PLATFORM="offscreen",PATH=str(Path(os.environ["SystemRoot"])/"System32"))
    result=subprocess.run(expected,executable=str(exe),cwd=home,env=env,timeout=25,
                   stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                   creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        if (home/"failure").exists():
            print("::error::Session - "+(home/"failure").read_text(encoding="ascii"))
        raise RuntimeError()
    if (home/"ok").read_text(encoding="ascii")!=str(rt.VERSION):raise RuntimeError()


def verify_registry(probe,expected,migration):
    import winreg
    # An unregistered scratch location. Never touch Run, RunOnce or Startup.
    path="Software\\RT65.Validation."+secrets.token_hex(16)
    identity=SimpleNamespace(NAME="SessionTest",RUN=path,script=probe)
    registry=migration.Startup(identity)
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,path,0,winreg.KEY_WRITE):
        pass
    try:
        migration.set_startup(identity,True,registry)
        if registry.read()!=expected:raise RuntimeError()
        migration.set_startup(identity,False,registry)
        if registry.read() is not None:raise RuntimeError()
    finally:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER,path)


def verify_runner(probe,expected,rt,migration):
    """Only for the disposable, GitHub-hosted Windows job. No local opt-in."""
    constraints={"GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted",
                 "GITHUB_REPOSITORY":"Yelttaa/Release-Tracker","GITHUB_REF":"refs/heads/v6",
                 "RUNNER_OS":"Windows","GITHUB_JOB":"controle","GITHUB_EVENT_NAME":"push"}
    if any(os.getenv(k)!=v for k,v in constraints.items()):
        raise RuntimeError("Réservé au serveur de test Windows jetable")
    if not probe.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()):
        raise ValueError()
    identity=SimpleNamespace(NAME="RT65Validation"+secrets.token_hex(12),RUN=rt.RUN,script=probe)
    registry=migration.Startup(identity)
    if registry._local() is not None:raise FileExistsError()
    check="""
$ErrorActionPreference='Stop'
$rows=@(Get-CimInstance -ClassName Win32_StartupCommand -Filter ("Name='"+$env:RT_TEST_NAME+"'"))
if ($rows.Count -ne 1 -or -not $rows[0].Command.Contains($env:RT_TEST_SCRIPT)) { exit 1 }
"""
    try:
        migration.set_startup(identity,True,registry)
        if registry.read()!=expected:raise RuntimeError()
        env=dict(os.environ,RT_TEST_NAME=identity.NAME,RT_TEST_SCRIPT=str(probe))
        subprocess.run(["pwsh","-NoProfile","-NonInteractive","-Command",check],
                       env=env,timeout=45,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    finally:
        if registry._local()==expected:registry.change(expected,None)
    if registry._local() is not None:raise RuntimeError()
    print("Inscription unique reconnue par Windows, puis retirée et vérifiée.")


if __name__=="__main__":
    if os.name!="nt" or sys.argv[1:] not in ([],["--registre-temporaire"],["--session-github"]):
        raise SystemExit("Recette Windows uniquement.")
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import Receiver, migration65
    try:
        with tempfile.TemporaryDirectory(prefix="RT65 session ") as folder:
            replay(Path(folder).resolve(),Receiver,migration65,sys.argv[1] if len(sys.argv)>1 else "")
    except Exception as error:
        if hasattr(error,"provider_status"):
            print(f"::error::Contrôle du fournisseur Windows - code {error.provider_status}")
        for frame in traceback.extract_tb(error.__traceback__):
            print(f"::error::{type(error).__name__} - {Path(frame.filename).name} L{frame.lineno}")
        raise SystemExit(1) from None
    print("Commande Windows, profil fictif, démarrage réduit et instance unique vérifiés.")
