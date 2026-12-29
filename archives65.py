"""Vérification et extraction dans un espace neuf, sans lancement de programme."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile
from urllib.parse import unquote
import zipfile
import zlib

LIMIT=4*1024**3
COUNT=10000
RESERVE=64*1024**2
BLOCK=262144
DEFAULTS=dict(extract=True,delete_zip=True,open_folder=True,notify=True,keep_versions=True)
DEVICE=re.compile(r"(?i)(?:con|prn|aux|nul|conin\$|conout\$|com[\d¹²³]|lpt[\d¹²³]) *(?:\..*)?")


class Unsafe(ValueError):
    pass


def options(settings,key):
    policy=settings.get("archive_rules",{}).get(key,{})
    return {k:policy.get(k,settings.get(k,v)) is True for k,v in DEFAULTS.items()}


def identify(url):
    name="/".join(url.split("/")[3:5])
    tag=unquote(url.split("/releases/download/",1)[1].rsplit("/",1)[0])
    return name,tag


def component(name):
    if (not name or name.endswith(("."," ")) or len(name)>140 or DEVICE.fullmatch(name)
        or re.search(r'[<>:"/\\|?*\x00-\x1f\u202a-\u202e\u2066-\u2069]',name)
        or name.casefold() in {"desktop.ini","autorun.inf"}):
        raise Unsafe("Nom de fichier interdit sous Windows")
    return name


def slug(value):
    simple=re.sub(r"[^\w .()+-]","-",value).strip(" .")[:80]
    if simple!=value or DEVICE.fullmatch(simple):
        simple="RT-"+simple+"-"+hashlib.sha256(value.encode()).hexdigest()[:10]
    return component(simple)


def linked(path):
    if path.is_symlink():return True
    try:return bool(getattr(path.lstat(),"st_file_attributes",0)&1024)
    except FileNotFoundError:return False


def safe_path(path):
    if not path.is_absolute() or path.parent==path or path.drive.startswith("\\\\"):
        raise Unsafe("Dossier local requis")
    if any(linked(p) for p in (path,*path.parents)) or path.resolve()!=path:
        raise Unsafe("Lien ou jonction refusé")
    return path


def location(rt,root,url):
    name,tag=identify(url)
    root=safe_path(Path(root))
    repo=root/slug(name.split("/")[-1])
    target=safe_path(repo/slug(tag))
    for value in [rt.script.parent,rt.legacy_root,*rt.preferences.get("installations",{}).values()]:
        folder=Path(value).resolve()
        if root.is_relative_to(folder) or repo.is_relative_to(folder) or folder.is_relative_to(repo):
            raise Unsafe("Destination réservée à une installation")
    return repo,target


def stamp(path):
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or linked(path):
        raise Unsafe("Archive remplacée ou liée")
    return [info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns]


def plan(archive,*,preserve_layout=False):
    if len(archive.infolist())>COUNT:raise Unsafe("Trop d’éléments dans le ZIP")
    files=[]
    paths=set()
    total=0
    for info in archive.infolist():
        if info.orig_filename!=info.filename or info.flag_bits&1 or info.external_attr&0x400:
            raise Unsafe("Entrée chiffrée ou suspecte")
        mode=stat.S_IFMT(info.external_attr>>16)
        if mode not in (0,stat.S_IFDIR if info.is_dir() else stat.S_IFREG):
            raise Unsafe("Lien ou fichier spécial refusé")
        if info.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED):
            raise Unsafe("Compression non prise en charge")
        parts=tuple(component(x) for x in info.filename.removesuffix("/").split("/"))
        if len(parts)>32 or len(info.filename)>800:raise Unsafe("Chemin trop long")
        key=tuple(s.casefold() for s in parts)
        if key in paths:raise Unsafe("Doublon dans l’archive")
        paths.add(key)
        total+=info.file_size
        if total>LIMIT or info.file_size>max(1048576,info.compress_size*250):
            raise Unsafe("Volume décompressé excessif")
        if info.is_dir() and info.file_size:raise Unsafe("Dossier ZIP invalide")
        files.append((parts,info))
    regular={tuple(s.casefold() for s in p) for p,i in files if not i.is_dir()}
    if not regular:raise Unsafe("Archive sans fichier")
    if any(p[:n] in regular for p in paths for n in range(1,len(p))):
        raise Unsafe("Conflit entre fichier et dossier")
    # Flatten exactly one common wrapper, including archives with a directory record.
    wrapper=not preserve_layout and len({p[0] for p,i in files})==1 and all(i.is_dir() or len(p)>1 for p,i in files)
    entries=[(Path(*p[int(wrapper):]),i) for p,i in files if len(p)>int(wrapper)]
    return entries,total


def free_space(parent,amount):
    if shutil.disk_usage(parent).free<amount+RESERVE:
        raise Unsafe("Espace disque insuffisant")


def stream(archive,info,tick,output=None,progress=None):
    seen=crc=0
    digest=hashlib.sha256()
    with archive.open(info) as source:
        while True:
            tick()
            data=source.read(BLOCK)
            if not data:break
            seen+=len(data)
            if seen>info.file_size:raise Unsafe("Taille décompressée incohérente")
            crc=zlib.crc32(data,crc)
            digest.update(data)
            if output is not None:output.write(data)
            if progress:progress(len(data))
    if seen!=info.file_size or crc!=info.CRC:raise Unsafe("CRC du fichier incorrect")
    return digest.hexdigest()


def inspect(path,tick):
    try:
        # Refuse oversized central directories before allocating a ZipInfo per entry.
        with path.open("rb") as fp:
            end=zipfile._EndRecData(fp)
            if not end:raise Unsafe("Archive ZIP corrompue")
            if end[zipfile._ECD_ENTRIES_TOTAL]>COUNT or end[zipfile._ECD_SIZE]>16*1024**2:
                raise Unsafe("Index du ZIP trop volumineux")
        with zipfile.ZipFile(path) as archive:
            entries,total=plan(archive)
            for _,info in entries:
                if not info.is_dir():stream(archive,info,tick)
    except (zipfile.BadZipFile,RuntimeError,NotImplementedError,zlib.error,EOFError) as err:
        raise Unsafe("Archive corrompue ou compression incompatible") from err


def manifest(entries):
    data=json.dumps(sorted(entries),ensure_ascii=True,separators=(",",":"))
    return hashlib.sha256(data.encode()).hexdigest()


def fingerprint(root,tick=lambda:None):
    safe_path(root)
    rows=[]
    def failed(err):raise err
    total=0
    for directory,dirs,files in os.walk(root,onerror=failed):
        for name in dirs+files:
            tick()
            path=Path(directory)/name
            if linked(path):raise Unsafe("Lien dans le dossier extrait")
            if len(rows)>COUNT*3:raise Unsafe("Dossier modifié")
            relative=path.relative_to(root).as_posix()
            if name in dirs:
                rows.append((relative+"/",""))
                continue
            info=stamp(path)
            total+=info[2]
            if total>LIMIT:raise Unsafe("Dossier modifié")
            sha=hashlib.sha256()
            with path.open("rb") as file:
                for block in iter(lambda:file.read(BLOCK),b""):
                    tick()
                    sha.update(block)
            if stamp(path)!=info:raise Unsafe("Fichier modifié pendant le contrôle")
            rows.append((relative,sha.hexdigest()))
    return manifest(rows)


def extract(rt,path,digest,target,job,tick,before_publish):
    if job.get("integrity") not in ("CRC et SHA-256","CRC vérifié"):raise Unsafe("Intégrité non confirmée")
    start=stamp(path)
    if rt.file_hash(path)!=digest:raise Unsafe("Archive modifiée après vérification")
    safe_path(target)
    if target.exists():raise Unsafe("Destination déjà occupée")
    with zipfile.ZipFile(path) as archive:
        entries,total=plan(archive,preserve_layout=job.get("preserveLayout") is True)
        free_space(target.parent,total+len(entries)*4096)
        job.update(state="Extraction en cours",unpacked=0,expanded=total)
        def advance(n):job["unpacked"]+=n
        with tempfile.TemporaryDirectory(prefix=".rt-",dir=target.parent) as tmp:
            stage=Path(tmp)/"contenu"
            stage.mkdir()
            rows=set()
            count=0
            for rel,info in entries:
                tick()
                dest=stage/rel
                folder=dest if info.is_dir() else dest.parent
                folder.mkdir(parents=True,exist_ok=True)
                safe_path(folder)
                for parent in (rel if info.is_dir() else rel.parent).parents:
                    if parent.parts:rows.add((parent.as_posix()+"/",""))
                if folder!=stage:rows.add((folder.relative_to(stage).as_posix()+"/",""))
                if info.is_dir():continue
                with dest.open("xb") as file:
                    value=stream(archive,info,tick,file,advance)
                if os.name=="nt":
                    Path(str(dest)+":Zone.Identifier").write_text("[ZoneTransfer]\nZoneId=3\n")
                rows.add((rel.as_posix(),value))
                count+=1
            job["state"]="Validation des fichiers"
            proof=manifest(rows)
            if job["unpacked"]!=total or fingerprint(stage,tick)!=proof:
                raise Unsafe("Échec du contrôle des fichiers extraits")
            if stamp(path)!=start or rt.file_hash(path)!=digest:raise Unsafe("ZIP remplacé pendant l’extraction")
            tick()
            if safe_path(target).exists():raise Unsafe("Un dossier existe déjà")
            before_publish(target,proof,count,digest)
            tick()
            if safe_path(target).exists():raise Unsafe("Conflit de destination")
            stage.rename(target)  # On Windows rename never replaces an existing destination.
            return proof,count


def previous(rt,url,target,digest,tick,published=None):
    if published and published[3]==digest:
        folder=Path(published[0])
        if folder.parent==target.parent and folder.is_dir() and fingerprint(folder,tick)==published[1]:
            return folder,published[1],published[2]
    entry=rt.completed.get(url,[])
    if len(entry)<10 or not entry[7] or not digest or entry[3]!=digest:return
    folder=Path(entry[7])
    if folder.parent!=target.parent or not folder.is_dir():return
    if fingerprint(folder,tick)==entry[8]:return folder,entry[8],entry[9]


def destination(target,path):
    if not target.exists():return target
    # More than one ZIP can be published under one tag. Never merge their contents.
    candidate=target.with_name(slug(target.name+" - "+path.stem[-24:]))
    if candidate.exists() or linked(candidate):raise Unsafe("Conflit de destination")
    return candidate


def delete_owned(rt,path,job,digest,target,proof,tick):
    if not job.get("owned") or job.get("archive")!=str(path):return False
    if job.get("integrity") not in ("CRC et SHA-256","CRC vérifié") or not path.name.startswith("RT-"):return False
    if fingerprint(target,tick)!=proof:return False
    safe_path(path)
    if stamp(path)!=job["owned"] or rt.file_hash(path)!=digest:return False
    tick()
    if stamp(path)!=job["owned"]:return False
    path.unlink()
    return True


def confirmation(url,size,count,removed,downloaded):
    name,tag=identify(url)
    lines=["✅ Téléchargement et extraction terminés" if downloaded else "✅ Extraction terminée",
           "",f"📦 {name.split('/')[-1]}",f"🔖 Version · {tag}"]
    amount=f"{size/1048576:.1f} Mo".replace(".",",") if size>=1048576 else f"{size} octets"
    lines.append(("💾 Taille téléchargée · " if downloaded else "💾 Taille du ZIP · ")+amount)
    lines.extend([f"📂 {count} fichier extrait" if count==1 else f"📂 {count} fichiers extraits"])
    if removed:lines.append("🗑️ Archive ZIP supprimée")
    return "\n".join(lines)


def use_verified(rt,operation,source,path,tag,digest,proof,**kwargs):
    """Reuse the existing installation checks after ZIP cleanup, only on explicit request."""
    if not proof:return operation(source,path,tag,digest,**kwargs)
    if fingerprint(path)!=proof:raise Unsafe("Le dossier extrait a été modifié")
    with tempfile.TemporaryDirectory(prefix="RT-verification-") as work:
        candidate=Path(work)/"copie.zip"
        files=[f for f in path.rglob("*") if f.is_file()]
        free_space(Path(work),sum(f.stat().st_size for f in files))
        with zipfile.ZipFile(candidate,"x") as archive:
            for file in files:
                safe_path(file)
                archive.write(file,file.relative_to(path).as_posix())
        if fingerprint(path)!=proof:raise Unsafe("Contenu modifié pendant la comparaison")
        return operation(source,candidate,tag,rt.file_hash(candidate),**kwargs)


def retire(rt,url,target,tick):
    """Move intact, owned versions out of this repository, never delete personal data."""
    name,tag=identify(url)
    for old,entry in rt.completed.copy().items():
        if old==url or len(entry)<10 or not entry[7] or not entry[8]:continue
        other,version=identify(old)
        if other.lower()!=name.lower() or rt.compare_versions(version,tag)!="Mise à jour disponible":continue
        path=Path(entry[7])
        if path.parent!=target.parent or path==target or not path.is_dir():continue
        # A folder associated after extraction belongs to the user.
        if any(Path(p).resolve().is_relative_to(path) or path.is_relative_to(Path(p).resolve())
               for p in rt.preferences.get("installations",{}).values()):continue
        if fingerprint(path,tick)!=entry[8]:continue
        destination=path.parent/"_Archives"/path.name
        safe_path(destination)
        if destination.exists() or destination.is_relative_to(path):continue
        destination.parent.mkdir(exist_ok=True)
        path.rename(destination)
        entry[7]=str(destination)
        for link,record in rt.preferences.get("transfers",[]):
            if link==old and len(record)>7 and record[7]==str(path):record[7]=str(destination)
