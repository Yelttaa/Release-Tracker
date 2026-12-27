"""Migration explicite vers un profil séparé. Le profil antérieur reste inchangé."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import archives65 as az
import runtime65


def owns(value,script):
    if not isinstance(value,str):return False
    match=re.fullmatch(r'"([^"]+)" -I "([^"]+)" --background',value)
    return bool(match and Path(match[1]).name.lower()=="pythonw.exe" and Path(match[2])==script)


def command(script,exe):
    value=f'"{exe}" -I "{script}" --background'
    if not exe.is_file() or len(value)>=260 or not owns(value,script):
        raise ValueError("Interpréteur ou chemin de démarrage incompatible")
    return value


class Startup:
    def __init__(self,rt):
        self.rt=rt

    def _local(self):
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,self.rt.RUN,0,winreg.KEY_READ) as key:
                value,kind=winreg.QueryValueEx(key,self.rt.NAME)
                if kind!=winreg.REG_SZ:raise ValueError("Entrée de démarrage inconnue")
                return value
        except FileNotFoundError:return None

    def _confirm(self,value):
        # A local read can see an entry that Windows cannot see at sign-in.
        # Query only this user's Run via the system provider. Never log the command.
        probe=r"""
$ErrorActionPreference = 'Stop'
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$key = $sid+'\'+$env:RT_RUN_KEY
$provider = [wmiclass]'root\default:StdRegProv'
if ($env:RT_RUN_ABSENT -eq '1') {
    $result = $provider.EnumValues([uint32]2147483651,$key)
    if ($result.ReturnValue -eq 0 -and $result.sNames -notcontains $env:RT_RUN_NAME) { exit 0 }
    if ($result.ReturnValue -eq 2) {
        $parent = [System.IO.Path]::GetDirectoryName($key)
        $child = [System.IO.Path]::GetFileName($key)
        $listing = $provider.EnumKey([uint32]2147483651,$parent)
        if ($listing.ReturnValue -eq 0 -and $listing.sNames -notcontains $child) { exit 20 }
        exit 21
    }
    exit 22
} else {
    $result = $provider.GetStringValue([uint32]2147483651,$key,$env:RT_RUN_NAME)
    if ($result.ReturnValue -eq 0 -and [string]::Equals($result.sValue,$env:RT_RUN_VALUE,[StringComparison]::Ordinal)) { exit 0 }
}
exit 23
"""
        system=Path(os.environ["SystemRoot"])/"System32"
        shell=system/"WindowsPowerShell"/"v1.0"/"powershell.exe"
        env={k:os.environ[k] for k in ("SystemRoot","WINDIR","TEMP","TMP","USERPROFILE",
            "PROGRAMDATA","PROGRAMFILES","SYSTEMDRIVE","COMSPEC","LOCALAPPDATA","APPDATA") if k in os.environ}
        env.update(PATH=os.pathsep.join(map(str,(system,system/"Wbem",shell.parent))),
                   PSModulePath=str(shell.parent/"Modules"),
                   RT_RUN_KEY=self.rt.RUN,RT_RUN_NAME=self.rt.NAME,
                   RT_RUN_ABSENT=str(int(value is None)),RT_RUN_VALUE=value or "")
        try:
            # Use the local provider directly, without loading the CIM cmdlets.
            result=subprocess.run([str(shell),"-NoLogo","-NoProfile","-NonInteractive","-Command",probe],
                env=env,cwd=system,timeout=30,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),
                stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            raise OSError("Vérification du démarrage trop longue") from None
        if result.returncode==20 and value is None:
            # A fresh user profile may not yet have a Run key. Require the
            # parent listing above AND a missing key in the local view.
            import winreg
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER,self.rt.RUN,0,winreg.KEY_READ):pass
            except FileNotFoundError:return
        if result.returncode:
            error=OSError("Entrée de démarrage non confirmée par Windows")
            error.provider_status=result.returncode
            raise error

    def read(self):
        value=self._local()
        self._confirm(value)
        return value

    def _replace(self,expected,desired):
        if self._local()!=expected:raise ValueError("Le démarrage a changé pendant l’opération")
        import winreg
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,self.rt.RUN,0,winreg.KEY_SET_VALUE) as key:
            if desired is None:winreg.DeleteValue(key,self.rt.NAME)
            else:winreg.SetValueEx(key,self.rt.NAME,0,winreg.REG_SZ,desired)

    def change(self,expected,desired):
        if self.read()!=expected:raise ValueError("Le démarrage a changé pendant l’opération")
        if expected==desired:return
        self._replace(expected,desired)
        try:
            if self.read()!=desired:raise OSError("Le démarrage a changé pendant l’opération")
        except (OSError,ValueError):
            # Never undo another application's intervening change.
            if self._local()==desired:
                self._replace(desired,expected)
                if self.read()!=expected:raise OSError("Rétablissement du démarrage non confirmé")
            raise


def set_startup(rt,enabled,registry):
    before=registry.read()
    active=owns(before,rt.script)
    if enabled is None:return active
    if before is not None and not active:raise ValueError("Entrée de démarrage déjà utilisée")
    value=command(rt.script,Path(sys.executable).with_name("pythonw.exe")) if enabled else None
    registry.change(before,value)
    return enabled


def write_new(path,content):
    with path.open("xb") as file:
        file.write(content)
        file.flush()
        os.fsync(file.fileno())
    if path.read_bytes()!=content:raise OSError("Écriture incomplète")


def validate_package(path):
    # Load the actual zipapp in isolated mode. The check exits before creating a tray or a listener.
    result=subprocess.run([sys.executable,"-I","-B",str(path),"--verify-bundle"],
        stdin=subprocess.DEVNULL,stderr=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
        timeout=30,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    if result.returncode:raise ValueError("Le paquet Windows ne démarre pas")


def receipt(rt):
    path=az.safe_path(rt.root/"Activation.dat")
    data=json.loads(rt.protect(path.read_bytes(),True))
    if data.get("schema")!=1:raise ValueError()
    before=data["previous"]
    if before is not None and not owns(before,rt.legacy_root/"Receiver.pyw"):raise ValueError()
    return data


def install(rt,topic,extra,registry):
    if not rt.valid(topic):raise ValueError()
    base=az.safe_path(rt.legacy_root)
    root=az.safe_path(rt.root)
    old=base/"Receiver.pyw"
    before=registry.read()
    if before is not None and not owns(before,old):
        raise ValueError("Le démarrage est déjà attribué à une autre installation")
    if before is not None and not az.safe_path(old).is_file():raise ValueError("Ancien programme introuvable")
    new=command(rt.script,Path(sys.executable).with_name("pythonw.exe"))
    if root.exists() and any(root.iterdir()):
        # A previous interruption may have published the directory just before changing Run.
        saved=receipt(rt)
        if saved["previous"]!=before or rt.load_profile()[0]!=topic:raise ValueError("Profil V6 déjà présent")
        if saved.get("package")!=rt.file_hash(rt.script):
            raise ValueError("Paquet différent du paquet préparé")
        validate_package(rt.script)
        registry.change(before,new if saved["autorun"] else None)
        return
    root.parent.mkdir(parents=True,exist_ok=True)
    enabled=before is not None or not old.exists()
    with tempfile.TemporaryDirectory(prefix=".rt-v6-",dir=root.parent) as temp:
        stage=Path(temp)/"V6"
        stage.mkdir()
        package=stage/rt.script.name
        write_new(package,rt.local_bundle())
        runtime65.prepare(stage,Path(__file__).with_name(rt.QT_LOCK).read_bytes())
        validate_package(package)
        write_new(stage/rt.settings.name,rt.protect(json.dumps([topic,extra]).encode()))
        names=["History.dat","Dispatch.dat",rt.edits_file(topic).name,"no-update"]
        for name in names:
            source=az.safe_path(base/name)
            if not source.exists():continue
            if name=="no-update":
                write_new(stage/name,b"")
                continue
            data=source.read_bytes()
            # Do not silently drop an unreadable DPAPI file.
            content=rt.protect(data,True)
            if name=="History.dat":rt.decode_history(content)
            elif name=="Dispatch.dat":
                if not content.decode("ascii").strip():raise ValueError("Jeton vide")
            elif not isinstance(json.loads(content),dict):raise ValueError("Modifications illisibles")
            write_new(stage/name,data)
        info=dict(schema=1,previous=before,autorun=enabled,package=rt.file_hash(package))
        write_new(stage/"Activation.dat",rt.protect(json.dumps(info).encode()))
        if root.exists():root.rmdir()  # Only an empty, unactivated V6 directory.
        stage.rename(root)
    registry.change(before,new if enabled else None)


def rollback(rt,registry):
    saved=receipt(rt)
    before=registry.read()
    original=saved["previous"]
    if before==original:return
    if before is not None and not owns(before,rt.script):raise ValueError("Démarrage modifié depuis l’installation")
    if original is not None:
        if not az.safe_path(rt.legacy_root/"Receiver.pyw").is_file():raise FileNotFoundError()
        if not Path(original.split('"')[1]).is_file():raise FileNotFoundError()
    registry.change(before,original)
