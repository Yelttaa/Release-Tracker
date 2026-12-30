"""Rapprochement local en lecture seule. Aucune commande, notification ou écriture V6/V7."""
from pathlib import Path
import hashlib
import io
import json
import re
import sqlite3
import time
import sys
import zipfile

import windows
import Receiver as legacy
from contextlib import closing

TAG=re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.+-]{0,89}")
require=windows.require


def local_file(p):
    p=windows.archive.safe_path(p)
    require(p.is_file() and p.stat().st_size<=96*1024**2)
    return p.read_bytes()


def requested_at(command):
    # Seul l'ancien format déduisait la date de demande de l'expiration.
    if "requestedAt" in command:return command["requestedAt"]
    if command.get("expires"):return command["expires"]-21600000


def recover(catalogue,profile,jobs):
    prefs=profile.get("preferences",{})
    history=list(profile.get("completed",{}).items())+prefs.get("transfers",[])
    results={}
    for source in catalogue:
        name=windows.validate_repo(source["repo"].lower())
        options=[]
        earliest={}
        for url,item in history:
            if len(item)<10 or not legacy.valid_link(url,True):continue
            repo,tag=windows.archive.identify(url)
            if repo.lower()!=name or not TAG.fullmatch(tag):continue
            if item[1].startswith(("Extraction terminée","Déjà extrait","Terminé")) and item[3] and item[4]>0:
                options.append((int(item[0]*1000),tag,bool(item[8] and item[9]),"windows"))
        for job in jobs:
            c=job["command"]
            if c["repo"]!=name or job["state"]!="done":continue
            if (job.get("verified") and job.get("bytes")==c.get("total") and TAG.fullmatch(c["tag"])
                    and (job.get("fileHash") or (c.get("zipOnly") or job.get("retained")) and job.get("archiveHash"))):
                options.append((job.get("completedAt") or 0,c["tag"],False,"mobile"))
                continue
            if not (job.get("verified") and job.get("extracted") and job.get("count") and
                    job.get("proof") and job.get("bytes")==c.get("total") and TAG.fullmatch(c["tag"])):continue
            options.append((job.get("completedAt") or job.get("extractionAt",0),c["tag"],True,"mobile"))
            requested=requested_at(c)
            if requested:
                # Un transfert ne peut pas précéder sa demande. Ne pas en déduire une heure de fin.
                earliest[c["tag"]]=max(earliest.get(c["tag"],0),requested)
        versions={x[1] for x in options}
        # Sans horodatage V7 historique, ne pas inventer l'ordre de versions concurrentes.
        latest=max(options) if options and (len(versions)==1 or all(x[0] for x in options)) else None
        untimed={x[1] for x in options if not x[0]}
        if not latest and len(untimed)==1:
            tag=next(iter(untimed))
            if earliest.get(tag,0)>max(x[0] for x in options):
                latest=next(x for x in options if x[1]==tag and not x[0])
        if latest and any(x[0]==latest[0] and x[1]!=latest[1] for x in options):latest=None
        # Une reprise importe les déclarations, sans parcourir le dossier du jeu.
        known=prefs.get("installed",{}).get(name)
        installed=(known[1] if isinstance(known,(list,tuple)) and len(known)==2
                   and isinstance(known[1],str) and TAG.fullmatch(known[1]) else None)
        results[name]=dict(downloaded=latest[1] if latest else None,at=latest[0] if latest else None,
            dateSource=("extraction" if latest and latest[3]=="mobile" and any(
                j["command"]["repo"]==name and j["command"]["tag"]==latest[1] and
                j.get("extractionAt")==latest[0] for j in jobs) else "journal"),
            extracted=bool(latest and latest[2]),installed=installed,ambiguous=bool(options and not latest),
            category=prefs.get("categories",{}).get(name))
    return results


def extraction_dates(base,jobs):
    reader=windows.Agent.__new__(windows.Agent)
    reader.root=base
    reader.settings={}
    for job in jobs:
        if job.get("completedAt") or job["state"]!="done":continue
        try:
            path=reader.folder(job)
            stamp=int(path.stat().st_birthtime*1000)
            requested=requested_at(job["command"])
            if path.is_dir() and requested is not None and requested<=stamp<=time.time()*1000:
                job["extractionAt"]=stamp
        except (ValueError,KeyError,OSError,AttributeError):
            continue


def db_snapshot(base):
    dbpath=windows.archive.safe_path(base/"jobs.sqlite")
    with closing(sqlite3.connect(dbpath.as_uri()+"?mode=ro",uri=True)) as db:
        memory=sqlite3.connect(":memory:")
        try:
            db.backup(memory)
            require(memory.execute("PRAGMA quick_check").fetchone()==("ok",))
            jobs=[json.loads(raw) for (raw,) in memory.execute("SELECT job FROM operations WHERE job IS NOT NULL")]
            return jobs,memory.serialize()
        finally:
            memory.close()
            # L'original est ouvert en lecture seule.


def backup(base,destination,db,proof):
    require(not destination.exists())
    content=io.BytesIO()
    with zipfile.ZipFile(content,"w",zipfile.ZIP_DEFLATED) as z:
        for folder,label in ((legacy.root,"windows"),(base,"mobile")):
            for item in folder.iterdir():
                if item.suffix.lower() not in {".dat",".bin",".dpapi",".json",".pyw",".ini",".zip",".ico"}:continue
                if not item.is_file() or windows.archive.linked(item):continue
                z.writestr(label+"/"+item.name,local_file(item))
        z.writestr("mobile/jobs.sqlite",db)
        z.writestr("mobile/observations.json",json.dumps(proof))
    raw=content.getvalue()
    sealed=windows.protect(raw)
    with windows.archive.safe_path(destination).open("xb") as f:f.write(sealed)
    verified=windows.protect(local_file(destination),True)
    require(hashlib.sha256(verified).digest()==hashlib.sha256(raw).digest())
    with zipfile.ZipFile(io.BytesIO(verified)) as z:
        require(z.testzip() is None)
        return len(z.namelist())


def inspect(base,output,*,validated=None):
    # Ce binaire ne propose aucun mode de restauration ou de déploiement.
    base=windows.archive.safe_path(base.resolve())
    require(base!=windows.ROOT and not base.is_relative_to(legacy.root))
    ident=json.loads(windows.protect(local_file(base/"identity.bin"),True))
    profile=json.loads(windows.protect(local_file(legacy.root/"Desktop.dat"),True))
    comparison=json.loads(windows.protect(local_file(base/"comparison.dpapi"),True))
    origin=windows.trusted_origin(ident["origin"])
    api=windows.Transport(origin,ident["credential"])
    proof=api.send(op="evidence",summaries=True)
    require(comparison["active"] and (not proof["closed"] or proof.get("finished")) and comparison["plan"]==proof["plan"])
    active=[r for r in proof["sources"] if r["active"]]
    require(len(active)==len({r["repo"] for r in active}) and len(active)<=windows.MAX_ACTIVE)
    jobs,db=db_snapshot(base)
    require(all(j["state"] in windows.END for j in jobs))
    extraction_dates(base,jobs)
    stats=recover(active,profile,jobs)
    output=windows.archive.safe_path(output)
    output.mkdir(exist_ok=True,parents=True)
    stamp=time.strftime("%Y%m%d-%H%M%S")
    n=backup(base,output/("profils-"+stamp+".dpapi"),db,proof)
    report=dict(sources=len(active),favoris=sum(r["star"] for r in active),publications=sum(r["amount"] for r in active),
                operations=len(jobs),archives_sauvegardees=n,
                telechargees=sum(bool(x["downloaded"]) for x in stats.values()),
                extraites=sum(x["extracted"] for x in stats.values()),installees=sum(bool(x["installed"]) for x in stats.values()),
                ambigues=sum(x["ambiguous"] for x in stats.values()))
    with windows.archive.safe_path(output/("validation-"+stamp+".dpapi")).open("xb") as f:
        f.write(windows.protect(json.dumps(stats).encode()))
    if validated is not None:validated.update(stats)
    return report


if __name__=="__main__":
    try:
        require(len(sys.argv)==3 and sys.argv[1]=="--inspect")
        print(inspect(Path(sys.argv[2]),windows.HERE/".local"/"backups"))
    except Exception as e:
        sys.exit("Préparation interrompue sans modification des profils. "+type(e).__name__)
