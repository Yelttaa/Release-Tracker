"""Canal stable Windows, hors de la file des téléchargements de dépôts."""
import base64
import hashlib
import json
import subprocess
from pathlib import Path
import re
import sys
import tempfile
import threading
import time
from urllib.error import HTTPError

import windows
import Receiver as rt
import runtime65

require=windows.require
safe=windows.archive.safe_path
VERSION=70302
MANIFEST="mobile/release73.json"
LEGACY_FILES=(*rt.MODULES,rt.QT_LOCK,*("mobile/"+name for name in (
    "windows.py","unified71.py","desk71.py","dashboard71.py","inspect_ui71.py","installation71.py",
    "summary7.py","transfer7.py","updater71.py","controls71.py","public/192.png")))
FILES_720=(*LEGACY_FILES, "mobile/modengine72.py", "mobile/modguide72.py",
       "mobile/modservice72.py", "mobile/modui72.py","mobile/cleanup72.py","mobile/local72.py",
       "mobile/inventory72.py","mobile/extensions72.py","mobile/operations72.py","mobile/translation72.py")
# Le nouveau canal ne distribue aucun module du moteur de copie.
FILES=(*(p for p in LEGACY_FILES if p!="mobile/installation71.py"),
       "mobile/cleanup72.py","mobile/suivi73.py","mobile/translation72.py")
mutex=threading.Lock()


def display_version():
    """Version du paquet en cours d'exécution, y compris après un retour arrière."""
    major,rest=divmod(VERSION,10000)
    minor,patch=divmod(rest,100)
    return f"{major}.{minor}.{patch}"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def manifest(source):
    # Le canal GitHub fournit les octets Git (LF), même si Windows a extrait le fichier en CRLF.
    def raw(name):
        data=(source/name).read_bytes()
        return data if name.endswith(".png") else data.replace(b"\r\n",b"\n")
    return {"build":VERSION,"files":{name:digest(raw(name)) for name in FILES}}


def validate(item):
    require(type(item) is dict and set(item)=={"build","files"} and type(item["files"]) is dict)
    require(type(item.get("build")) is int and VERSION<=item["build"]<80000)
    require(set(item["files"])==set(FILES))
    require(all(type(v) is str and re.fullmatch("[0-9a-f]{64}",v) for v in item["files"].values()))


def read_config(home):
    from unified71 import read_private
    return read_private(home/"update.dpapi",{})


def save(home,state):
    from unified71 import save_private
    save_private(home/"update.dpapi",state)


# Empreinte de la liste canonique (chemin, SHA-256) de la dernière 7.1.
# Réservées au secours local. Le canal distant reste strictement en 7.3.
LEGACY_720="ee9b8e490547a4435a736ec776995feaba7ee2255a997568b212c20a6b614be1"
LEGACY_715="5425ef22bf1903259a40f56b7e681a40be9fe3fa7ee52863509b53d42ecaab04"


def package(home,item,*,fallback=False):
    if fallback and item.get("build") in (70105,70200):
        paths,expected=(LEGACY_FILES,LEGACY_715) if item["build"]==70105 else (FILES_720,LEGACY_720)
        require(type(item["build"]) is int and set(item["files"])==set(paths))
        signed=json.dumps(sorted(item["files"].items()),separators=(",",":")).encode()
        require(digest(signed)==expected)
    else:
        validate(item)
        paths=FILES
    root=safe(home/("build-"+str(item["build"])))
    require(root.is_dir())
    for name in paths:
        file=safe(root/name)
        require(file.is_file() and file.stat().st_size<=1000000 and digest(file.read_bytes())==item["files"][name])
    # Empêcher l'import d'un module local étranger au paquet.
    expected={root/name for name in paths}
    require(set(root.rglob("*"))==expected|{root/"mobile",root/"mobile/public"})
    return root


def fetch(read,name,sha):
    obj=read(rt.api_url+"/contents/"+name+"?ref="+sha,1600000)
    require(obj["type"]=="file" and obj["path"]==name and obj["encoding"]=="base64")
    data=base64.b64decode("".join(obj["content"].split()),validate=True)
    require(0<len(data)<=1000000 and len(data)==obj["size"])
    return data


def smoke_test(root,qt,build):
    """Essayer le paquet sans charger de profil, créer de client ou lancer le suivi."""
    smoke=("import sys,pathlib;sys.path[:0]=[x for x in sys.argv[1:4] if x];"
           "import unified71,desk71,controls71,updater71;"
           "folder=pathlib.Path(sys.argv[1]);"
           "ok=all(pathlib.Path(m.__file__).parent==folder for m in "
           "(unified71,desk71,controls71,updater71));"
           "app=desk71.application();"
           "sys.exit(0 if ok and updater71.VERSION==int(sys.argv[4]) and app.platformName()=='offscreen' else 1)")
    require(runtime65.run(["-c",smoke,str(root/"mobile"),str(root),str(qt or ""),str(build)],45))


def prepare(home,read=rt.read_url,*,transition=False):
    home=safe(home)
    home.mkdir(parents=True,exist_ok=True)
    state=read_config(home)
    entries=read(rt.api_url+"/commits?sha=main&path="+MANIFEST+"&per_page=1")
    if not entries:return "Aucune version stable publiée."
    entry=entries[0]
    sha=entry["sha"]
    require(re.fullmatch("[a-f0-9]{40}",sha))
    require((entry.get("author") or {}).get("login","").casefold()==rt.repo.split("/")[0].casefold())
    require(entry["commit"]["verification"]["verified"] is True)
    signer=(entry.get("committer") or {}).get("login","").casefold()
    require(signer in (rt.repo.split("/")[0].casefold(),"web-flow"))
    item=json.loads(fetch(read,MANIFEST,sha))
    validate(item)
    if transition:
        # L'outil de préparation installe la même révision que son lanceur
        # neuf, après contrôle du commit distant et de la copie de secours.
        require(set(state)=={"active"} and state["active"]["build"] in (70105,70200) and item["build"]==VERSION)
        package(home,state["active"],fallback=True)
        # Refuser une autre révision du même numéro avant tout essai de code.
        require(item==manifest(windows.HERE.parent))
    highest=max([0 if transition else VERSION,state.get("blocked",0)]+[v["build"] for v in (state.get("active"),state.get("pending")) if v])
    if item["build"]<=highest:return "Aucune version plus récente."
    dest=safe(home/("build-"+str(item["build"])))
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=home) as tmp:
            stage=Path(tmp)/"candidate"
            for name in FILES:
                data=fetch(read,name,sha)
                require(digest(data)==item["files"][name])
                if name.endswith(".py"):compile(data,name,"exec")
                if name=="mobile/updater71.py":
                    require(int(re.search(rb"(?m)^VERSION=(\d+)\r?$",data)[1])==item["build"])
                target=stage/name
                target.parent.mkdir(parents=True,exist_ok=True)
                with target.open("xb") as stream:stream.write(data)
            stage.rename(dest)
    package(home,item)
    qt=runtime65.prepare(home,(dest/rt.QT_LOCK).read_bytes())
    smoke_test(dest,qt,item["build"])
    state["pending"]=item
    if transition:state["transitionCommit"]=sha
    save(home,state)
    return "Version vérifiée et prête pour le prochain démarrage."


def restore(home):
    with mutex:
        state=read_config(home)
        if (state.get("transitionFrom") and not state.get("previous") and not state.get("testing")
                and not state.get("pending")):
            return "Retour majeur à préparer avec le profil et le relais précédents. Aucun changement."
        if state.get("pending"):
            item=state.pop("pending")
        else:
            item=state.pop("active",None)
            if state.get("previous"):state["active"]=state.pop("previous")
        require(item)
        state["blocked"]=max(item["build"],state.get("blocked",0))
        state.pop("testing",None)
        save(home,state)
        return "Retour préparé pour le prochain lancement."


def select(home):
    state=read_config(home)
    if state.get("testing"):
        # Le nouveau programme n'a pas atteint l'initialisation du client.
        restore(home)
        state=read_config(home)
    if state.get("pending"):
        package(home,state["pending"])
        state["previous"]=state.get("active")
        state["active"]=state.pop("pending")
        state["testing"]=True
        save(home,state)
    if state.get("active"):return package(home,state["active"],fallback=True)


def healthy(home):
    state=read_config(home)
    if state.pop("testing",None):save(home,state)


def home_dir():
    return windows.ROOT.parent/"updates71"


def check():
    if not (windows.ROOT/"profile71.dpapi").is_file():return "Canal de test isolé."
    if not mutex.acquire(False):return "Vérification en cours."
    try:
        try:return prepare(home_dir())
        except HTTPError as exc:
            exc.close()
            return "Accès au canal stable indisponible."
        except Exception:return "Vérification interrompue. Version actuelle conservée."
    finally:mutex.release()


def daily(stop,settings):
    while not stop.wait(10):
        if settings.get("auto_update",True):check()
        if stop.wait(86400):return


def supervise(home,start):
    """Le parent ne quitte qu'après le signal de santé, ou la reprise du dernier paquet valide."""
    for attempt in range(2):
        try:
            root=select(home)
            if not root:return False
            process=start(root)
            if not read_config(home).get("testing"):return True
            limit=time.monotonic()+45
            while time.monotonic()<limit:
                if not read_config(home).get("testing"):return True
                if process.poll() is not None:break
                time.sleep(.2)
            if not read_config(home).get("testing"):return True
            # Un programme vivant, même lent, conserve son verrou. Ne jamais le doubler ni le tuer.
            if process.poll() is None:return True
        except (ValueError,OSError,KeyError,TypeError):
            if not any(read_config(home).get(k) for k in ("active","pending")):return False
        restore(home)
    return False


def launch():
    # Le lanceur d’origine reste disponible pour la récupération.
    if not (windows.ROOT/"profile71.dpapi").is_file():return False
    if sys.argv[1:] not in ([],["--background"]):return False
    def start(root):
        require(root.name not in ("build-70105","build-70200"))
        qt=runtime65.target(home_dir(),(root/rt.QT_LOCK).read_bytes())
        argv=[sys.executable,"-I","-B","-c",
              "import sys,pathlib;sys.path[:0]=[x for x in sys.argv[1:4] if x];"
              "import windows;windows.ROOT=pathlib.Path(sys.argv[4]);"
              "windows.launcher=sys.argv[5];sys.argv=sys.argv[5:];import unified71;unified71.run()",
              str(root/"mobile"),str(root),str(qt) if qt.is_dir() else "",str(windows.ROOT),
              str(windows.HERE/"unified71.py"),*sys.argv[1:]]
        return subprocess.Popen(argv,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    gate=rt.Instance(False,scope="ReleaseTrackerPC.71.Launch",show=False)
    try:
        # Un second clic sur un client actif doit seulement réafficher sa fenêtre.
        existing=rt.Instance(False,scope="ReleaseTrackerPC.71",show="--background" not in sys.argv)
        try:
            if not existing.primary or not gate.primary:return True
        finally:existing.close()
        # Une erreur du lanceur stable ne doit pas provoquer l'exécution directe
        # de sa copie intégrée, qui contournerait le blocage d'un paquet rejeté.
        require(safe(home_dir()/"update.dpapi").is_file())
        require(supervise(home_dir(),start))
        return True
    finally:gate.close()


if __name__=="__main__" and sys.argv[1:]==["--manifest"]:
    print(json.dumps(manifest(windows.HERE.parent),indent=2))
