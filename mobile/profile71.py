"""Migration réversible. L'historique brut et les chemins restent chiffrés sur le PC."""
import io
import re
from pathlib import Path
import tempfile
import uuid
import zipfile

import windows
from prepare71 import TAG,legacy,local_file
from unified71 import read_private,save_private

require=windows.require
safe=windows.archive.safe_path


def restore_copy(source,destination):
    """Récupération vers un répertoire neuf uniquement. Aucun lancement ni réactivation."""
    raw=windows.protect(local_file(Path(source)),True)
    base=safe(Path(destination))
    require(not base.exists() and base.parent.is_dir())
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        files=z.infolist()
        require(0<len(files)<=512 and sum(f.file_size for f in files)<512*1024**2)
        require(len(files)==len({f.filename.casefold() for f in files}))
        for item in files:
            parts=item.filename.split("/")
            require(len(parts)==2 and parts[0] in ("windows","mobile") and not item.is_dir())
            require(windows.archive.component(parts[1])==parts[1])
            require(item.file_size<=96*1024**2)
        require(z.testzip() is None)
        with tempfile.TemporaryDirectory(dir=base.parent) as tmp:
            stage=Path(tmp)/"copie"
            for item in files:
                path=safe(stage/item.filename)
                require(path.is_relative_to(stage))
                path.parent.mkdir(parents=True,exist_ok=True)
                payload=z.read(item)
                with path.open("xb") as f:f.write(payload)
                require(local_file(path)==payload)
            require(not base.exists())
            stage.rename(base)
    return len(files)


def legacy_sources(profile):
    """Retenir exclusivement les dossiers d’extraction du journal V6."""
    result={}
    entries=list(profile.get("completed",{}).items())+profile.get("preferences",{}).get("transfers",[])
    for url,item in entries:
        try:
            if len(item)<10 or not item[7] or not item[8] or not item[9]:continue
            if not legacy.valid_link(url,True) or not item[1].startswith(("Extraction terminée","Déjà extrait","Terminé")):continue
            name,tag=windows.archive.identify(url)
            if not TAG.fullmatch(tag) or not re.fullmatch("[0-9a-f]{64}",item[8]):continue
            row=[tag,item[7],item[8],item[9]]
            rows=result.setdefault(name.lower(),[])
            if row not in rows:rows.append(row)
        except (ValueError,TypeError,IndexError):
            continue
    return result


def desktop_settings(profile,base):
    # La copie de référence conserve aussi les clés futures et les paramètres propres à ntfy.
    prefs=profile["preferences"]
    state={k:v for k,v in prefs.items() if k not in ("transfers","inbox","received","read")}
    state["references71"]=legacy_sources(profile)
    state["archive71"]={}
    state["locations71"]={}
    state["selected71"]={}
    for name,rule in prefs.get("archive_rules",{}).items():
        state["archive71"][name]={"open":rule.get("open_folder",True),"keepZip":not rule.get("delete_zip",True),
                                 "keepVersions":rule.get("keep_versions",True)}
    for name,folder in prefs.get("folders",{}).items():
        try:
            path=safe(Path(folder))
            legacy.check_directory(path)
            target=safe(path/"ReleaseTracker")
            require(not target.exists() or target.is_dir())
            for p in (base,windows.HERE,*prefs.get("installations",{}).values()):
                require(not target.is_relative_to(Path(p)) and not Path(p).is_relative_to(target))
            ident=uuid.uuid4().hex
            state["selected71"][name]=ident
            state["locations71"][ident]=str(target)
        except (ValueError,OSError,TypeError):
            state.setdefault("reviewDestinations71",[]).append(name)
    return state


def current_sources(snap,refs):
    # Aucun ajout depuis le seul téléphone ne donne le droit de commander le PC.
    rows=[r for r in snap["repos"] if r["active"]]
    require(len(rows)<=windows.MAX_ACTIVE and len(rows)==len(refs))
    current={windows.validate_repo(r["repo"].lower()):r["star"] for r in rows}
    require(current==refs)
    return [dict(repo=k,star=v) for k,v in current.items()]


def legacy_payload(profile,snap,metadata):
    prefs=profile["preferences"]
    sources={r["repo"].lower():r["id"] for r in snap["repos"] if r["active"]}
    rules=[]
    for name,key in sources.items():
        rule=metadata.get(name,{}).get("rule",{})
        archive=prefs.get("archive_rules",{}).get(name,{})
        row=dict(id=key)
        days=metadata.get(name,{}).get("days") or {}
        if days:row["days"]={date:days[date] for date in sorted(days)[-30:]}
        if "extract" in archive:row["zipOnly"]=not archive["extract"]
        if "notify" in archive:row["transferAlert"]=bool(archive["notify"])
        if "translate" in rule:row["translate"]=bool(rule["translate"])
        if "muted" in rule:row["mute"]=bool(rule["muted"])
        if rule.get("ignore") and TAG.fullmatch(rule["ignore"]):row["ignore"]=rule["ignore"]
        if rule.get("start",0)!=rule.get("end",0):row["silentHours"]=[rule.get("start",0),rule.get("end",0)]
        rules.append(row)
    events={}
    for url,item in list(profile.get("completed",{}).items())+prefs.get("transfers",[]):
        if len(item)<7 or not item[3] or not legacy.valid_link(url,True) or not item[1].startswith(("Terminé","Extraction terminée","Déjà extrait")):continue
        name,tag=windows.archive.identify(url)
        if name.lower() not in sources or not TAG.fullmatch(tag) or not item[4]:continue
        stamp=int(item[0]*1000)
        events[(url,stamp)]=dict(source=sources[name.lower()],at=stamp,tag=tag,total=item[4])
    return dict(prefs=dict(zipOnly=not prefs.get("extract",True),keepZip=not prefs.get("delete_zip",True),
                           confirmTransfer=bool(prefs.get("notify",True)),notifyFailure=bool(prefs.get("notify_failure",False))),
                rules=rules,transfers=sorted(events.values(),key=lambda x:x["at"],reverse=True)[:200])


def history_events(record,snap):
    """Exporter uniquement des événements structurés, jamais le titre ou le corps ntfy."""
    sources={r["repo"].lower():r["id"] for r in snap["repos"]}
    seen={}
    def row(stamp,kind,name=None,tag=None):
        source=sources.get(name)
        if not source or not tag or not TAG.fullmatch(tag):tag=None
        at=int(stamp*1000)
        index=(at,kind,source,tag)
        pos=seen.get(index,0)
        seen[index]=pos+1
        return dict(at=at,kind=kind,source=source,tag=tag,ordinal=pos)
    for _,stamp,title,body in record.get("alerts",[]):
        kind={"Dépôt inaccessible":"down","Suivi rétabli":"up","Rappel de mise à jour":"reminder"}.get(title)
        m=re.search(r"https://github[.]com/([a-z0-9_.-]+/[a-z0-9_.-]+)/releases/tag/([a-z0-9_.+-]{1,90})(?:\s|$)",body,re.I)
        if body.startswith("Version retirée"):kind="withdrawn"
        yield row(stamp,kind or ("release" if m else "other"),m[1].lower() if m else None,m[2] if m else None)
    profile=record["desktop"]
    unique=set()
    for url,item in list(profile.get("completed",{}).items())+profile.get("preferences",{}).get("transfers",[]):
        if len(item)<2 or not legacy.valid_link(url,True) or (url,item[0]) in unique:continue
        unique.add((url,item[0]))
        name,tag=windows.archive.identify(url)
        complete=item[1].startswith(("Terminé","Extraction terminée","Déjà extrait"))
        yield row(item[0],"transfer" if complete else "failed",name.lower(),tag)


def sync_history(api,record,snap):
    events=list(history_events(record,snap))
    for pos in range(0,len(events),100):
        batch=events[pos:pos+100]
        require(api.send(op="desktop-import-history",events=batch).get("received")==len(batch))
    return len(events)


def preserve(base,profile,meta):
    record={"desktop":profile,"metadata":meta,"alerts":legacy.history(strict=True) if legacy.history_path.exists() else []}
    filename=base/"legacy71.dpapi"
    if not filename.exists():save_private(filename,record)
    require(read_private(filename)["desktop"]==profile)
    dest=base/"settings71.dpapi"
    if not dest.exists():save_private(dest,desktop_settings(profile,base))
    require(isinstance(read_private(dest),dict))


if __name__=="__main__":
    import sys
    try:
        require(len(sys.argv)==3 and sys.argv[1]=="--restore-copy")
        home=safe(windows.HERE/".local/backups")
        source=safe(Path(sys.argv[2]).absolute())
        require(source.parent==home and source.name.startswith("profils-") and source.suffix==".dpapi")
        dest=home/("recuperation-"+uuid.uuid4().hex)
        count=restore_copy(source,dest)
        print("Copie privée restaurée dans",dest.name,"·",count,"éléments. Ne pas partager.")
    except Exception:
        sys.exit("Restauration refusée. Vérifier la sauvegarde et la session Windows d’origine.")
