"""Préparer un lanceur distinct après publication signée, sans l'activer.

Ne modifie ni le registre, ni les associations, ni les dossiers existants.
L'outil n'est pas distribué avec le client.
"""
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import updater71 as u


def copy_package(source, target, files):
    """Copie en création exclusive de la seule liste autorisée dans le paquet."""
    for name,digest in files.items():
        path=u.safe(source/name)
        item=u.safe(target/name)
        item.parent.mkdir(parents=True,exist_ok=True)
        with path.open("rb") as src,item.open("xb") as dst:
            shutil.copyfileobj(src,dst)
        u.require(u.digest(item.read_bytes())==digest)


def verify(destination):
    """Vérification locale du résultat encore inactif, sans interrogation distante."""
    root=u.safe(Path(destination).absolute())
    app=u.safe(root/"application")
    home=u.safe(app/"mobile"/".local"/"updates71")
    fallback=u.safe(root/"retour")
    channel=u.safe(root/Path(u.MANIFEST).name)
    u.require(set(root.iterdir())=={app,fallback,channel})
    state=u.read_config(home)
    u.require(set(state)=={"transitionFrom","transitionCommit","pending"})
    u.require(re.fullmatch("[a-f0-9]{40}",state["transitionCommit"]))
    item=state["pending"]
    u.validate(item)
    u.require(item==json.loads(channel.read_bytes())==u.manifest(u.windows.HERE.parent))
    build=u.package(home,item)
    old=u.read_config(fallback)["active"]
    u.require(old["build"]==state["transitionFrom"] and old["build"] in (70105,70200))
    u.package(fallback,old,fallback=True)
    u.require(set(home.parent.iterdir())=={home})
    # Interdire notamment les modules étrangers à côté de l'entrée Python du lanceur.
    paths={app/name for name in u.FILES}
    expected=paths|{app/"mobile",app/"mobile/public",home.parent}
    for base in (app,app/"mobile",app/"mobile/public"):
        u.require(set(base.iterdir())=={p for p in expected if p.parent==base})
    for name in u.FILES:
        u.require(u.digest(u.safe(app/name).read_bytes())==item["files"][name])
    qt=u.runtime65.target(home,(build/u.rt.QT_LOCK).read_bytes())
    u.smoke_test(app,qt if qt.is_dir() else None,item["build"])
    return state["transitionCommit"]


def stage(previous, destination, read=u.rt.read_url):
    """Construire un dossier neuf sur le même volume que la destination."""
    previous=u.safe(Path(previous).absolute())
    destination=u.safe(Path(destination).absolute())
    u.require(destination.parent.is_dir() and not destination.exists())
    u.require(not destination.is_relative_to(previous))
    if previous.parent.name==".local" and previous.parents[1].name=="mobile":
        u.require(not destination.is_relative_to(previous.parents[2]))
    state=u.read_config(previous)
    old=state.get("active")
    u.require(old and old.get("build") in (70105,70200) and not state.get("pending") and not state.get("testing"))
    u.require(state.get("blocked",0)<u.VERSION)
    original=u.package(previous,old,fallback=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        candidate=Path(tmp)/"candidate"
        app=candidate/"application"
        home=app/"mobile"/".local"/"updates71"
        home.mkdir(parents=True)
        copy_package(original,home/original.name,old["files"])
        u.package(home,old,fallback=True)
        u.save(home,{"active":old})
        u.prepare(home,read,transition=True)
        staged=u.read_config(home)
        item=staged["pending"]
        build=u.package(home,item)
        copy_package(build,app,item["files"])
        (candidate/Path(u.MANIFEST).name).write_text(json.dumps(item),encoding="utf-8")
        # Un repli majeur exige aussi le profil et le relais de la génération
        # correspondante. Ne pas relancer l'ancien moteur depuis le profil 7.3.
        fallback=candidate/"retour"
        fallback.mkdir()
        (home/original.name).rename(fallback/original.name)
        u.save(fallback,{"active":old})
        u.save(home,{"transitionFrom":old["build"],"pending":item,
                     "transitionCommit":staged["transitionCommit"]})
        verify(candidate)
        # Recontrôler le paquet source et l'absence de mise à jour concurrente.
        u.package(previous,old,fallback=True)
        u.require(u.read_config(previous)==state and not u.safe(destination).exists())
        candidate.rename(destination)
    return destination


if __name__=="__main__":
    try:
        if len(sys.argv)==4 and sys.argv[1]=="--prepare-only":
            stage(sys.argv[2],sys.argv[3])
            print("Paquet préparé. Aucune activation.")
        elif len(sys.argv)==3 and sys.argv[1]=="--verify-only":
            print("Paquet et secours vérifiés localement. Commit stable",verify(sys.argv[2]))
        else:
            raise SystemExit("Arguments attendus : --prepare-only <updates71 existant> <nouveau dossier> "
                             "ou --verify-only <dossier préparé>")
    except Exception as exc:
        raise SystemExit("Contrôle interrompu · "+type(exc).__name__) from None
