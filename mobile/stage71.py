"""Préparation de la bascule après autorisation finale. N’arrête jamais un client."""
import time
import sys
import re
from pathlib import Path
import windows
from unified71 import read_private,save_private
from prepare71 import inspect,legacy
require=windows.require


def seed_items(snap,found):
    result=[]
    for r in snap["repos"]:
        k=r["repo"].lower()
        if not (r.get("approved") and r["active"] and k in found):continue
        row=found[k]
        entry=dict(id=r["id"])
        if row.get("installed"):entry["installed"]=row["installed"]
        if row.get("category") and re.fullmatch(r"[\w .+-]{1,40}",row["category"]):entry["category"]=row["category"]
        if row.get("downloaded") and not row.get("ambiguous"):
            entry.update(downloaded=row["downloaded"],at=row.get("at") or None,extracted=bool(row.get("extracted")))
            if row.get("dateSource")=="extraction":entry["dateSource"]="extraction"
        result.append(entry)
    return result


def declaration(plan):
    # Choix privé, lié à la campagne du propriétaire. Aucun changement de la V6 ou du relais actuel.
    option=read_private(windows.ROOT/"declaration71.dpapi",{})
    return bool(plan and option.get("plan")==plan and option.get("installAfter") is True)


def stage(base):
    import msvcrt
    base=windows.archive.safe_path(base.resolve())
    trial=read_private(base/"comparison.dpapi")
    require(trial and trial["active"])
    identity=read_private(base/"identity.bin")
    api=windows.Transport(identity["origin"],identity["credential"])
    proof=api.send(op="evidence")
    require(proof["plan"]==trial["plan"] and (proof.get("finished") or (not proof["closed"] and proof["end"]<=time.time()*1000)))
    from migration7 import live_catalog
    from profile71 import preserve,current_sources,legacy_payload,sync_history
    refs,meta=live_catalog()
    with windows.archive.safe_path(base/"client.lock").open("r+b") as lock:
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        backup=windows.HERE/".local"/"backups"
        found={}
        inspect(base,backup,validated=found)
        snap=api.send(op="desktop")
        require(not snap["commands"] and all(j["state"] in windows.END for j in snap["jobs"]))
        sources=current_sources(snap,refs)
        profile=read_private(legacy.root/"Desktop.dat")
        preserve(base,profile,meta)
        payload=legacy_payload(profile,snap,meta)
        # Tous les ajouts doivent aussi avoir été confirmés dans le catalogue V6 authentifié.
        for r in snap["repos"]:
            if r["active"]:r["approved"]=r["repo"].lower() in refs
        items=seed_items(snap,found)
        require(len(items)==len(sources))
        ack=api.send(op="desktop-seed",items=items,declare=declaration(trial["plan"]),
                     legacy=payload,revision=snap["revision"])
        require(ack.get("imported71") is True)
        sync_history(api,read_private(base/"legacy71.dpapi"),snap)
        save_private(base/"approved71.dpapi",sources)
        windows.ROOT.mkdir(exist_ok=True,parents=True)
        save_private(windows.ROOT/"profile71.dpapi",{"root":str(base),"plan":trial["plan"],"finished":proof.get("finished")})


if __name__=="__main__":
    try:
        require(len(sys.argv)==3 and sys.argv[1]=="--confirm-migration")
        stage(Path(sys.argv[2]))
        print("Profil rattaché. Démarrage automatique inchangé.")
    except Exception as error:
        sys.exit("Bascule interrompue. Vérifier le verrou, la campagne et le relais. "+type(error).__name__)
