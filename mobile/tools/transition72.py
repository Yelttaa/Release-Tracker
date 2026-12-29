"""Préparer un lanceur distinct après publication signée, sans l'activer.

Ne modifie ni le registre, ni les associations, ni les dossiers existants.
L'outil n'est pas distribué avec le client.
"""
import json
from pathlib import Path
import shutil
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import updater71 as u


def stage(previous, destination, read=u.rt.read_url):
    """Construire un dossier neuf sur le même volume que la destination."""
    previous=u.safe(Path(previous).absolute())
    destination=u.safe(Path(destination).absolute())
    u.require(destination.parent.is_dir() and not destination.exists())
    u.require(not destination.is_relative_to(previous))
    state=u.read_config(previous)
    old=state.get("active")
    u.require(old and old.get("build") in (70105,70200) and not state.get("pending") and not state.get("testing"))
    u.require(state.get("blocked",0)<u.VERSION)
    original=u.package(previous,old,fallback=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        stage=Path(tmp)/"candidate"
        app=stage/"application"
        home=app/"mobile"/".local"/"updates71"
        home.mkdir(parents=True)
        shutil.copytree(original,home/original.name)
        u.package(home,old,fallback=True)
        u.save(home,{"active":old})
        u.prepare(home,read,transition=True)
        item=u.read_config(home)["pending"]
        build=u.package(home,item)
        for name in u.FILES:
            target=app/name
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(build/name,target)
            u.require(u.digest(target.read_bytes())==item["files"][name])
        (stage/Path(u.MANIFEST).name).write_text(json.dumps(item),encoding="utf-8")
        # Le profil reste absent. L'activation et l'arrêt du client précédent
        # sont deux opérations ultérieures nécessitant un accord distinct.
        u.require(u.read_config(previous)==state and not destination.exists())
        stage.rename(destination)
    return destination


if __name__=="__main__":
    if len(sys.argv)!=4 or sys.argv[1]!="--prepare-only":
        raise SystemExit("Arguments attendus : --prepare-only <updates71 existant> <nouveau dossier>")
    try:
        stage(sys.argv[2],sys.argv[3])
    except Exception as exc:
        raise SystemExit("Préparation interrompue · "+type(exc).__name__) from None
    print("Paquet préparé. Aucune activation.")
