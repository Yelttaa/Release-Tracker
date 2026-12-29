"""Vérification locale en lecture seule. Seul un tag est transmis au relais."""
from pathlib import Path
import hashlib
import re
import os

import windows
import Receiver as legacy

az=windows.archive
require=windows.require
TAG=re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.+-]{0,89}")


def directory(path,profile):
    path=az.safe_path(Path(path))
    legacy.check_directory(path)
    for forbidden in (profile,windows.HERE,legacy.legacy_root):
        root=Path(forbidden).resolve()
        require(not root.is_relative_to(path) and not path.is_relative_to(root))
    return path


def legacy_sources(profile):
    """Retenir exclusivement les dossiers d’extraction du journal V6."""
    result={}
    entries=list(profile.get("completed",{}).items())+profile.get("preferences",{}).get("transfers",[])
    for url,item in entries:
        try:
            if len(item)<10 or not item[7] or not item[8] or not item[9]:continue
            if not legacy.valid_link(url,True) or not item[1].startswith(("Extraction terminée","Déjà extrait","Terminé")):continue
            name,tag=az.identify(url)
            if not TAG.fullmatch(tag) or not re.fullmatch("[0-9a-f]{64}",item[8]):continue
            row=[tag,item[7],item[8],item[9]]
            rows=result.setdefault(name.lower(),[])
            if row not in rows:rows.append(row)
        except (ValueError,TypeError,IndexError):
            continue
    return result


def sources(agent,settings,name):
    name=windows.validate_repo(name.lower())
    result=list(settings.get("references71",{}).get(name,[]))
    with agent.lock:
        for j in agent.jobs.values():
            c=j["command"]
            if c["repo"]!=name or j.get("recycled") or j["state"]!="done" or not j.get("extracted") or not j.get("verified"):continue
            if not j.get("proof") or not j.get("count") or j.get("bytes")!=c["total"]:continue
            result.append([c["tag"],str(agent.folder(j)),j["proof"],j["count"]])
    return result


def matches(installed,extracted,proof,count):
    """Recalculer le manifeste attendu avec les seuls chemins relatifs de la référence."""
    installed=az.safe_path(Path(installed))
    extracted=az.safe_path(Path(extracted))
    require(installed.is_dir() and extracted.is_dir())
    require(not installed.is_relative_to(extracted) and not extracted.is_relative_to(installed))
    require(type(count) is int and 0<count<=az.COUNT and re.fullmatch("[0-9a-f]{64}",proof))
    require(az.fingerprint(extracted)==proof)
    entries=[]
    checked=[]
    total=0
    def fail(err):raise err
    for parent,folders,files in os.walk(extracted,onerror=fail):
        for name in folders+files:
            src=Path(parent)/name
            relative=src.relative_to(extracted)
            az.safe_path(src)
            dest=az.safe_path(installed/relative)
            require(len(entries)<az.COUNT*3)
            if name in folders:
                if not dest.is_dir():return False
                entries.append((relative.as_posix()+"/",""))
                continue
            if not dest.is_file():return False
            initial=az.stamp(dest)
            if initial[2]!=az.stamp(src)[2]:return False
            total+=initial[2]
            require(total<=az.LIMIT)
            with dest.open("rb") as stream:
                digest=hashlib.file_digest(stream,"sha256").hexdigest()
            require(az.stamp(dest)==initial)
            checked.append((dest,initial))
            entries.append((relative.as_posix(),digest))
    require(len(checked)==count and total>0)
    require(all(az.stamp(az.safe_path(p))==stamp for p,stamp in checked))
    return az.manifest(entries)==proof


def identify(path,refs):
    matches_found=set()
    examined=0
    for tag,folder,proof,count in refs:
        if not TAG.fullmatch(tag):continue
        try:
            if matches(path,folder,proof,count):matches_found.add(tag)
            examined+=1
        except (ValueError,OSError):
            continue
    if len(matches_found)>1:return None,"ambigu"
    if matches_found:return matches_found.pop(),"identique"
    return None,"différent" if examined else "indisponible"
