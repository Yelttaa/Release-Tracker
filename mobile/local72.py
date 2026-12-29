"""Décisions locales du PC. Le relais ne reçoit aucune adresse de fichier."""
from copy import deepcopy
from hashlib import sha256
from http.client import HTTPException
from pathlib import Path
from urllib.parse import quote, urlsplit
import os
import re
import json
import struct
import tempfile
import time
import zipfile
import zlib

import windows
import cleanup72 as cleanup
import modengine72 as engine
import modguide72 as guide
import inventory72

az=windows.archive


def detect_roots(parents=None):
    """Reconnaissance locale limitée aux bibliothèques de jeux et à leurs enfants directs."""
    if parents is None:
        if os.name!="nt":return []
        import ctypes
        drives=[Path(f"{letter}:/") for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                if ctypes.windll.kernel32.GetDriveTypeW(letter+":\\")==3]
        parents=[Path.home(),Path.home()/"Games",Path.home()/"Jeux"]
        parents.extend(base/s for base in drives for s in ("","Games","Jeux"))
    names=re.compile(r"(?i)(?:larp[ _-]*more[ _-]*better|lmb)(?:[ _-]+v?(\d+(?:\.\d+){1,3}))?")
    found={}
    for parent in parents:
        try:
            for entry in (parent if parent.is_absolute() and parent.parent==parent else az.safe_path(parent)).iterdir():
                match=names.fullmatch(entry.name)
                if not match:continue
                try:
                    root=az.safe_path(entry)
                    if not root.is_dir():continue
                    for rel in ("lmb.toml","larp-launcher.exe"):az.stamp(az.safe_path(root/rel))
                    if not az.safe_path(root/"bin").is_dir():continue
                    for rel in ("bin/plugins","bin/scripts","mods"):
                        child=az.safe_path(root/rel)
                        if child.exists() and not child.is_dir():raise ValueError()
                    found[root]=dict(path=str(root),version=match[1])
                except (OSError,ValueError):continue
        except (OSError,ValueError):continue
    return list(found.values())


def classify(doc, names, source=None):
    """Une extension plausible exclut toujours une installation comme mod."""
    for n in names:
        if Path(n).name.casefold()!="manifest.json":continue
        if not source:return "unknown"
        try:
            file=az.safe_path(source/n)
            if not file.is_relative_to(source) or az.stamp(file)[2]>512000:return "unknown"
            manifest=json.loads(file.read_bytes())
            if isinstance(manifest,dict) and manifest.get("manifest_version") in (2,3):
                return "extension"
        except (ValueError,OSError,RecursionError):pass
        return "unknown"
    text="\n".join([*doc.get("docs",{}).values(),doc.get("release","")])
    if re.search(r"(?i)\b(browser extension|chrome web store|extension (?:pour )?(?:navigateur|chrome|firefox)|addons\.mozilla\.org)\b",text):
        return "extension"
    ext={Path(n).suffix.lower() for n in names}
    if ext & {".asi",".luau"}:return "mod"
    if re.search(r"(?i)(?:bin[/\\](?:scripts|plugins)|\b(?:luau|asi) (?:script|plugin)\b|\.asi\b|\bmods[/\\]\w+)",text):return "mod"
    if ext and ext<={".exe",".msi",".txt",".md"} and ext&{".exe",".msi"}:return "windows"
    if ext and ext<={".ps1",".bat",".cmd",".sh",".py",".txt",".md"} and ext&engine.SCRIPT:return "tools"
    return "unknown"


def auto_asset(row,release):
    """Recouper localement le choix distant avec le nom et les variantes GitHub."""
    hint=row.get("smartAsset") or {}
    if hint.get("tag")!=release.get("tag") or not hint.get("asset"):return None
    matches=[a for a in release.get("archives",[]) if a.get("file")==hint.get("file")
             and a.get("asset")==hint.get("asset")]
    if len(matches)!=1:return None
    name=matches[0]["file"]
    if not name.lower().endswith((".zip",".7z",".rar",".asi",".dll")):return None
    if re.search(r"(?i)(?:^|[_. -])(sources?|src|sdk|symbols|debug|linux|macos|installer|build-assets)(?:[_. -]|$)",name):return None
    return dict(selected=[name],ready=True,changed=False,missing=[],ambiguous=[])


def _read_stable(path,limit=1024**2):
    stamp=engine._stamp(path)
    check(stamp[2]<=limit,"size")
    data=path.read_bytes()
    check(engine._stamp(path)==stamp and len(data)==stamp[2],"changed")
    return data


def _metadata(path):
    data=json.loads(_read_stable(path).decode("utf-8-sig"))
    check(isinstance(data,dict))
    return data


def _host(root):
    import tomllib
    meta=tomllib.loads(_read_stable(root/"lmb.toml").decode("utf-8-sig"))["meta"]
    ver=_metadata(root/"bin/version.json")["version"]
    session=_metadata(root/"logs/session.json")
    check(re.fullmatch(r"\d+(?:\.\d+){1,3}",ver) and meta["last_version"]==session["build"]==ver
          and session["sha256"]==engine._digest(root/"bin/larp.exe")
          and session["exit_code"]==0 and session["pending"] is False
          and session["mods_active"] is True and session["clean_launch"] is False
          and session["custom_binary_bypass"] is False)
    return ver,engine._safe(Path(meta["game_dir"]))


def _launcher_env(root):
    """Ne pas inférer un réglage de l'absence du fichier de configuration."""
    import tomllib
    config=tomllib.loads(_read_stable(root/"lmb.toml").decode("utf-8-sig"))
    overrides=config.get("overrides",{})
    check(isinstance(overrides,dict) and not any(
        k.upper() in {"LARP_MODS_DIR","LARP_WEATHER_FIX"} for k in overrides))
    check("LARP_MODS_DIR" not in os.environ and os.getenv("LARP_WEATHER_FIX","0")=="0")
    check(config.get("mods",{}).get("clean_launch",False) is False)
    if engine._safe(root/"env.ini").exists():
        lines=_read_stable(root/"env.ini").decode("utf-8-sig").splitlines()
        values=[line.strip() for line in lines if re.search(r"(?i)LARP_WEATHER_FIX",line)]
        check(len(values)==1 and re.fullmatch(r"LARP_WEATHER_FIX\s*=\s*0",values[0])
              and not any("LARP_MODS_DIR" in line.upper() for line in lines))
    else:
        # Le lanceur moderne produit lui-même la variable. Recouper la valeur
        # actuelle, la dernière session terminée et le journal de CETTE session.
        check(config["graphics"]["weather_fix"] is False and not engine._safe(root/"options.ini").exists())
        session=root/"logs/session.json"
        play=root/"logs/play.log"
        start=_metadata(session)["start"]
        log=_read_stable(play,8*1024**2).decode("utf-8-sig")
        check(type(start) is int and start<=play.stat().st_mtime<=session.stat().st_mtime+1
              and (root/"bin/larp.exe").stat().st_mtime<=start
              and (root/"larp-launcher.exe").stat().st_mtime<=start)
        settings=[s for s in log.splitlines() if re.search(r"(?i)LARP_(WEATHER_FIX|MODS_DIR)",s)]
        check(len(settings)==1 and re.fullmatch(r"settings\s+lmb\.toml:\s+LARP_WEATHER_FIX=0",settings[0]))
    return {"LARP_WEATHER_FIX":"0"}


_INCOMPLETE=(OSError,ValueError,TypeError,KeyError,AttributeError,RecursionError)


def _session_files73(root,name,entry,game,profile):
    """Empreinte de l'hôte contrôlé. Refaire le relevé avant une attestation."""
    base=root/"bin"
    files=[root/"lmb.toml",base/"version.json",base/"larp.exe",base/(name+"-bundle.json"),
           base/(name+".ini"),base/"profiles"/(entry["target_build"]+".json"),game/profile["executable"]]
    required=files[:2]+files[3:6]+[base/entry["core_library"],base/entry["entry_proxy"]]
    for path in (root/"env.ini",root/"options.ini",root/"larp-launcher.exe"):
        if engine._safe(path).exists():files.append(path)
    for directory in (base,base/"plugins",base/"plugins"/".disabled",base/"plugins"/"disabled"):
        if engine._safe(directory).exists():
            files.extend(p for p in directory.iterdir() if p.suffix.lower() in {".dll",".asi"})
    check(len(files)<=2048)
    evidence=[]
    for p in sorted(files):
        stamp=engine._stamp(p)
        if os.name=="nt":
            st=p.stat()
            stamp.append(st.st_birthtime_ns if hasattr(st,"st_birthtime_ns") else st.st_ctime_ns)
        digest=engine._digest(p) if p in required or p.suffix.lower()==".ini" else None
        evidence.append((engine._key(str(p)),stamp,digest))
    home=root.stat()
    return (engine._hash([engine._key(str(root)),home.st_dev,home.st_ino,evidence]),
            max(max(s[3:]) for _,s,_ in evidence))


def _session_log73(root,name,entry,profile,latest):
    session=root/"logs/session.json"
    meta=_metadata(session)
    start=meta["start"]
    check(type(start) is int and 0<start<=time.time() and latest<=start*10**9)
    end=engine._stamp(session)[3]
    check(start*10**9<=end and end<=(time.time()+1)*10**9)
    base=root/"bin"
    path=engine._safe(base/(name+".log"))
    if not path.exists():return None
    log=_read_stable(path,8*1024**2).decode("utf-8-sig")
    check(start*10**9<=engine._stamp(path)[3]<=end+10**9)
    starts=list(re.finditer(r"(?m)^\[INFO\] [\w .-]{1,70} started; version=([\w.-]+); root=(.+?)\r?$",log))
    check(bool(starts))
    header=starts[-1]
    check(header[1].removeprefix("v")==entry["version"].removeprefix("v") and Path(header[2])==base)
    lines=log[header.end():].splitlines()
    matches=[i for i,line in enumerate(lines) if line.startswith("[INFO] matched target image: ")]
    check(len(matches)==1 and lines[matches[0]].startswith(
        f"[INFO] matched target image: build='{entry['target_build']}' executable='{profile['executable']}'"))
    return "\n".join(lines[matches[0]+1:])


def _image_build73(image,stamp,expected):
    """Le profil authentifié et l'en-tête PE du jeu doivent désigner le même build."""
    if isinstance(expected,str):
        check(re.fullmatch(r"0[xX][0-9a-fA-F]{1,8}|[0-9]{1,10}",expected))
        expected=int(expected,16 if expected.lower().startswith("0x") else 10)
    check(type(expected) is int and 0<expected<0xffffffff and stamp[2]>=64)
    with image.open("rb") as stream:
        check(os.path.samestat(image.lstat(),os.fstat(stream.fileno())))
        dos=stream.read(64)
        check(len(dos)==64 and dos[:2]==b"MZ")
        offset=int.from_bytes(dos[60:64],"little")
        check(64<=offset<=stamp[2]-24)
        stream.seek(offset)
        header=stream.read(24)
        check(len(header)==24 and header[:4]==b"PE\0\0")
        sections=int.from_bytes(header[6:8],"little")
        optional=int.from_bytes(header[20:22],"little")
        check(0<sections<=96 and offset+24+optional+sections*40<=stamp[2])
        check(int.from_bytes(header[8:12],"little")==expected)
    check(engine._stamp(image)==stamp)
    return expected


def _environment(root,name,entry,hashes,game):
    """Le profil officiel doit décrire les octets du jeu, pas seulement le nom de l'exécutable."""
    base=root/"bin"
    build=entry["target_build"]
    check(re.fullmatch(r"\d+(?:\.\d+){1,3}",build))
    def matches(rel):
        return rel in hashes and engine._digest(base/rel)==hashes[rel]
    rel=f"profiles/{build}.json"
    blob=_read_stable(base/rel)
    check(sha256(blob).hexdigest()==hashes.get(rel))
    profile=json.loads(blob.decode("utf-8-sig"))
    executable=profile["executable"]
    check(profile["build"]==build and re.fullmatch(r"[\w .-]+\.exe",executable,re.I))
    image=game/executable
    image_stamp=engine._stamp(image)
    check(engine._digest(image)==profile["sha256"])
    core,proxy=entry["core_library"],entry["entry_proxy"]
    check(re.fullmatch(r"[\w.-]+\.dll",proxy,re.I) and matches(proxy))
    proof={core.lower():True,proxy.lower():True}
    active={}
    context={}
    try:context["gameBuild"]=_image_build73(image,image_stamp,profile["coff_timestamp"])
    except _INCOMPLETE:pass
    check(engine._stamp(image)==image_stamp)
    try:
        identity,latest=_session_files73(root,name,entry,game,profile)
        session=_metadata(root/"logs/session.json")
        if "start" in session:
            context["_session73"]=engine._hash([identity,session])
            log=_session_log73(root,name,entry,profile,latest) or ""
        else:
            # Compatibilité des anciens lanceurs, jamais une attestation de session.
            log=_read_stable(base/(name+".log"),8*1024**2).decode("utf8")
            last=log.rsplit("matched target image: ",1)
            check(len(last)==2 and last[1].startswith(f"build='{build}' executable='{executable}'"))
            log=last[1]
    except _INCOMPLETE:log=""
    ini=name+".ini"
    try:
        # Le guide utilise le fichier de réglages pour repérer le dossier.
        # Un réglage personnel est accepté uniquement s'il ne peut couper le chargeur.
        settings=_read_stable(base/ini).decode("utf-8-sig")
        allowed={"tick_hz","game_tick","log_level","enable_luau_watch","hide_cursor",
                 "auto_skip_intro","enable_overlay","frame_gen_compat","max_storage_bytes","skip_intro_videos"}
        lines=[s.strip() for s in settings.splitlines() if s.strip() and not s.lstrip().startswith(("#",";"))]
        keys=[s.split("=",1)[0].strip().lower() for s in lines if not s.startswith("[")]
        proof[ini]=matches(ini) or bool(ini in hashes and set(keys)<=allowed and
            all(s.lower() in {"["+name+"]","[luau]"} or re.fullmatch(r"[\w]+\s*=\s*[^=]+",s)
                for s in lines) and len(set(keys))==len(keys) and "tick_hz" in keys)
    except _INCOMPLETE:proof[ini]=False
    kit=bool(proof.get(ini))
    for lib in entry.get("compat_libraries",[])+entry.get("bundled_plugins",[]):
        if not re.fullmatch(r"(?:plugins/[\w.-]+\.asi|[\w.-]+\.dll)",lib,re.I):
            kit=False
            continue
        key=Path(lib).name.lower()
        try:
            proof[key]=engine._safe(base/lib).exists() and matches(lib)
            present=proof[key]
            if key.endswith(".asi"):
                inactive=[p for sub in ("disabled",".disabled")
                          if (p:=engine._safe(base/"plugins"/sub/key)).exists()]
                if inactive:
                    # Désactivé volontairement, le composant est bien livré mais inutilisable.
                    present=(len(inactive)==1 and not (base/lib).exists() and
                             engine._digest(inactive[0])==hashes.get(lib))
                # L'activation est une propriété de l'arborescence et des
                # réglages actuels. Le journal seul n'atteste pas un nouveau binaire.
                active[key]=bool(proof[key] and proof.get(ini) and not inactive and
                    f"loaded plugin '{key}'" in log.lower() and
                    not re.search(rf"(?i)(?:disabled|unloaded|failed).{{0,64}}{re.escape(key)}",log))
            kit=kit and present
        except _INCOMPLETE:proof[key]=kit=False
    try:
        receipt=_metadata(base/("."+name+"-install-manifest.json"))["file_hashes"]
        state=_metadata(base/(name+"-install-state.json"))
        managed=(state.get("version")==entry["version"] and
                 all(receipt.get(f)==hashes[f] for f in (core,proxy,name+"-bundle.json")))
    except _INCOMPLETE:managed=False
    try:env=_launcher_env(root)
    except _INCOMPLETE:env={}
    enabled=bool(kit and context.get("_session73") and re.search(r"(?im)^\[INFO\] .*?\boverlay active\b",log)
                 and re.search(r"(?im)^\[INFO\] luau [\w ]+ active: ",log))
    return dict(game=build,loader=True,components=proof,enabled=active,managed=managed,env=env,
                kitVerified=kit,kitEnabled=enabled,**context,
                hostClosed=not engine.game_running(root,image))


def runtime_evidence(root,references=()):
    if not root:return {}
    root=engine._safe(Path(root))
    result={}
    try:
        result["lmb"],game=_host(root)
        result["host"]="lmb"
    except _INCOMPLETE:game=None
    if game:
        # La présence d'un réglage natif suffit à signaler le conflit, même
        # désactivé. Son absence ne prouve pas qu'un autre hôte ne l'offre pas.
        try:
            import tomllib
            controls=tomllib.loads(_read_stable(root/"lmb.toml").decode("utf-8-sig"))["controls"]
            if type(controls["first_person"]) is bool and "pad_first_person" in controls:
                result["nativeConflict"]=True
        except _INCOMPLETE:pass
        try:
            modules=[]
            for sub in ("bin","bin/plugins"):
                for path in engine._safe(root/sub).iterdir():
                    if path.suffix.casefold() in {".asi",".dll"}:
                        engine._stamp(path)
                        modules.append(path.name.casefold())
            result["installedModules"]=sorted(modules)
        except _INCOMPLETE:pass
    try:
        mf=_metadata(root/"release-manifest.json")
        if (mf["files"]["larp-launcher.exe"]["sha256"]==engine._digest(root/"larp-launcher.exe")
                and re.fullmatch(r"\d+(?:\.\d+){1,3}",mf["version"])):result["launcher"]=mf["version"]
    except _INCOMPLETE:pass
    base=engine._safe(root/"bin")
    refs=list(references)
    bundles=list(base.glob("*-bundle.json"))
    if len(bundles)!=1:return result
    path=bundles[0]
    name=path.name[:-len("-bundle.json")].lower()
    if name in {"lmb","host","game","launcher","loader","managed","backup","enabled","components","env","_session73"}:return result
    try:
        check(re.fullmatch(r"[a-z0-9_-]{1,60}",name))
        blob=_read_stable(path)
        entry=json.loads(blob.decode("utf-8-sig"))
        core=entry["core_library"]
        ver=entry["version"].removeprefix("v")
        check(re.fullmatch(r"[\w.-]+\.dll",core,re.I) and re.fullmatch(r"\d+(?:\.\d+){1,3}",ver))
        bundle_sha,core_sha=sha256(blob).hexdigest(),engine._digest(base/core)
        for ref in refs:
            if not isinstance(ref,dict):continue
            entries=[key for key,v in ref.items() if Path(key).name==path.name and v==bundle_sha]
            if len(entries)!=1:continue
            prefix=entries[0][:-len(path.name)]
            hashes={k[len(prefix):]:v for k,v in ref.items() if k.startswith(prefix)}
            if hashes.get(core)!=core_sha:continue
            result[name]=ver
            if game:result.update(_environment(root,name,entry,hashes,game))
            return result
        # Un ancien reçu local peut indiquer la version, jamais attester le profil GitHub.
        receipt=_metadata(base/("."+name+"-install-manifest.json"))["file_hashes"]
        if receipt[core]==core_sha and receipt[path.name]==bundle_sha:result[name]=ver
    except _INCOMPLETE:pass
    return result


def _observed_modules73(root,owned,start):
    """L'inventaire passé par le gestionnaire doit toujours correspondre au disque."""
    check(isinstance(owned,dict) and 0<len(owned)<=az.COUNT)
    evidence={}
    scripts=set()
    plugins=set()
    for path,digest in owned.items():
        rel=engine._rel(path)
        key=engine._key(rel)
        check(engine.SHA.fullmatch(digest) and key not in evidence and
              key.startswith(("bin/plugins/","bin/scripts/","mods/")))
        file=engine._safe(root/rel)
        stamp=engine._stamp(file)
        # Le gestionnaire laisse évoluer les réglages personnels. Relier la
        # session à leur état réel sans les assimiler à un binaire modifié.
        actual=engine._digest(file)
        check(stamp==engine._stamp(file),"changed")
        check(actual==digest or file.suffix.casefold() in engine.CONFIG,"conflict")
        check(stamp[3]<=start*10**9)
        if os.name=="nt":
            stat=file.stat()
            check((stat.st_birthtime_ns if hasattr(stat,"st_birthtime_ns") else stat.st_ctime_ns)<=start*10**9)
        evidence[key]=[actual,stamp]
        if key.endswith(".asi"):
            check(Path(key).parent==Path("bin/plugins"))
            plugins.add(Path(key).name)
        elif key.endswith((".luau",".lua")):
            check(key.startswith("bin/scripts/"))
            scripts.add(key)
    check(plugins or scripts)
    return engine._hash(evidence),plugins,scripts


def _observed_load73(root,log,plugins,scripts):
    # Une mention par un autre module, une texture et un bilan global « zéro
    # erreur » ne constituent pas une preuve de chargement individuel.
    seen=set()
    for line in log.splitlines():
        loaded=re.fullmatch(r"\[INFO\] loaded (plugin|script) '([^']{1,512})'",line,re.I)
        if loaded:
            item=engine._key(loaded[2].replace("\\","/"))
            if loaded[1].lower()=="plugin" and item in plugins:
                seen.add(item)
            elif loaded[1].lower()=="script":
                candidates=set()
                for base in (root,root/"bin",root/"bin/scripts"):
                    path=base/item
                    if path.is_relative_to(root):
                        key=engine._key(path.relative_to(root).as_posix())
                        if key in scripts:candidates.add(key)
                if len(candidates)==1:seen.update(candidates)
        elif re.match(r"^\[(?:WARN|ERROR|FATAL|INFO)\] ",line,re.I) and re.search(
                r"(?i)\b(?:failed|error|fatal|conflict|panic|disabled|unloaded|incompatible|rejected)\b",line):
            names={engine._key(Path(s.replace("\\","/")).name)
                   for s in re.findall(r"(?i)['\"]([^'\"]{1,512}\.(?:asi|lua|luau))['\"]",line)}
            names.update(engine._key(s) for s in re.findall(r"(?i)(?<![\w.-])[\w.-]{1,255}\.(?:asi|lua|luau)\b",line))
            if names&plugins or any(Path(s).name in names for s in scripts):return "conflict"
    return "loaded" if seen==plugins|scripts else "unknown"


def _plugin_errors73(root,plugins,start,end):
    """Un journal propre au module peut invalider, jamais prouver seul, un chargement."""
    for plugin in sorted(plugins):
        path=engine._safe((root/"bin/plugins"/plugin).with_suffix(".log"))
        if not path.exists():continue
        stamp=engine._stamp(path)
        if not start*10**9<=stamp[3]<=end+10**9:continue
        text=_read_stable(path,2*1024**2).decode("utf-8-sig")
        if re.search(r"(?im)^(?:\[?(?:error|fatal)\]?(?:\s|:)|[\w .-]{1,80}: (?:"
                     r"failed to (?:initialize|load|attach)|initialization failed|"
                     r"unsupported (?:host|build)|incompatible (?:build|host|runtime))\b)",text):
            return True
    return False


def _observation73(root,vault,repo,tag,owned,runtime,confirm):
    """Le registre ne contient que des empreintes et un état. Jamais de texte de journal."""
    from unified71 import save_private
    root,vault=engine._safe(Path(root)),engine._safe(Path(vault))
    engine._disjoint(root,vault)
    check(isinstance(repo,str) and repo and isinstance(tag,str) and tag and runtime.get("hostClosed") is True
          and runtime.get("loader") is True and runtime.get("_session73"))
    session=root/"logs/session.json"
    first=engine._stamp(session)
    meta=_metadata(session)
    start=meta["start"]
    check(type(start) is int and 0<start<=time.time() and meta.get("launch_id"))
    host,game=_host(root)
    check(host==runtime.get("lmb"))
    base=root/"bin"
    bundle,=list(engine._safe(base).glob("*-bundle.json"))
    name=bundle.name[:-len("-bundle.json")].lower()
    entry=_metadata(bundle)
    build=entry["target_build"]
    check(re.fullmatch(r"\d+(?:\.\d+){1,3}",build) and build==runtime.get("game")
          and runtime.get(name)==entry["version"].removeprefix("v"))
    profile=_metadata(base/"profiles"/(build+".json"))
    check(re.fullmatch(r"[\w .-]+\.exe",profile["executable"],re.I))
    context,latest=_session_files73(root,name,entry,game,profile)
    check(engine._hash([context,meta])==runtime["_session73"] and latest<=start*10**9)
    files,plugins,scripts=_observed_modules73(root,owned,start)
    signature=engine._hash([context,repo.casefold(),tag,files,profile["sha256"]])
    current=engine._hash(meta)
    path=engine._safe(vault/("observation-"+engine._hash(repo.casefold())+".dpapi"))
    previous={}
    if path.exists():
        try:
            record=json.loads(windows.protect(_read_stable(path,16384),True))
            if isinstance(record,dict) and record.get("signature")==signature:previous=record
        except _INCOMPLETE:pass
    log=_session_log73(root,name,entry,profile,latest)
    failed=_plugin_errors73(root,plugins,start,first[3])
    check(engine._stamp(session)==first)
    if log is None and not failed:
        # Après rotation, une preuve chiffrée reste consultable pour la même
        # session exclusivement. Aucune nouvelle validation sans le journal.
        if not confirm and previous.get("session")==current and previous.get("status") in ("loaded","tested","conflict"):
            return previous["status"]
        return "unknown"
    status="conflict" if failed else _observed_load73(root,log,plugins,scripts)
    log_hash=engine._hash(log)
    if status=="loaded":
        if previous.get("status")=="tested" and (
                previous.get("session")!=current or previous.get("log")==log_hash):
            status="tested"
        elif confirm and previous.get("status")=="loaded" and previous.get("session")==current and previous.get("log")==log_hash:
            status="tested"
    record=dict(signature=signature,session=current,status=status,log=log_hash)
    if record!=previous and (status!="unknown" or previous):
        engine._mkdir(vault)
        save_private(path,record)
        check(json.loads(windows.protect(_read_stable(path,16384),True))==record)
    return status


def observation73(root,vault,repo,tag,owned,runtime):
    try:return _observation73(root,vault,repo,tag,owned,runtime,False)
    except engine.Blocked as exc:return "conflict" if exc.code=="conflict" else "unknown"
    except _INCOMPLETE:return "unknown"


def confirm_test73(root,vault,repo,tag,owned,runtime):
    """Réservé au clic de confirmation explicite sur le PC après un essai en jeu."""
    try:return _observation73(root,vault,repo,tag,owned,runtime,True)
    except engine.Blocked as exc:return "conflict" if exc.code=="conflict" else "unknown"
    except _INCOMPLETE:return "unknown"


def _profile_sources(root):
    text=_read_stable(root/"logs/play.log",8*1024**2).decode("utf-8-sig")
    titles=set(re.findall(r"(?m)^title\s+([A-Fa-f0-9]{8}),\s+storage\s+(.+?)\s+\(\d+ MB\)",text))
    check(len(titles)==1,"backup")
    title,storage=titles.pop()
    data=root/"data"/title
    check(Path(storage)==data/"storage","backup")
    files={}
    def fail(_):raise ValueError()
    for folder in (data/"saves",data/"storage",root/"bin/scripts",root/"bin/plugins"):
        check(engine._safe(folder).is_dir(),"backup")
        before=len(files)
        for current,dirs,names in os.walk(folder,onerror=fail,followlinks=False):
            for sub in dirs:engine._safe(Path(current)/sub)
            for filename in names:
                path=Path(current)/filename
                if folder.name=="plugins" and path.suffix.lower() not in {
                        ".json",".dat",".data",".save",".sav",".ini",".cfg",".xml",".toml",".txt",".yaml",".yml"}:continue
                files[path.relative_to(root).as_posix()]=engine._stamp(path)
                check(len(files)<=10000,"size")
        if folder.name=="saves":check(len(files)>before,"backup")
    check(sum(v[2] for v in files.values())<=512*1024**2,"size")
    return files


def backup_profiles(root,vault,expected=None):
    """Instantané chiffré et relu. En phase de validation, ne recréer aucun objet manquant."""
    root,vault=engine._safe(Path(root)),engine._safe(Path(vault))
    engine._disjoint(root,vault)
    check(not engine.game_running(root),"game")
    files=_profile_sources(root)
    if expected is None:vault.mkdir(parents=True,exist_ok=True)
    def verify(path,blob):
        if expected is None and not engine._safe(path).exists():
            with path.open("xb") as stream:
                stream.write(windows.protect(blob))
                stream.flush()
                os.fsync(stream.fileno())
        try:
            check(windows.protect(_read_stable(path,len(blob)+65536),True)==blob,"backup")
        except OSError:
            raise engine.Blocked("backup","Copie de sécurité absente ou illisible.") from None
    manifest={}
    for rel in sorted(files):
        blob=_read_stable(root/rel,64*1024**2)
        digest=sha256(blob).hexdigest()
        verify(vault/(digest+".dpapi"),blob)
        manifest[rel]=digest
    payload=json.dumps(manifest,sort_keys=True).encode()
    key=sha256(payload).hexdigest()
    check(expected is None or expected==key,"changed")
    verify(vault/("index-"+key+".dpapi"),payload)
    check(_profile_sources(root)==files and not engine.game_running(root),"changed")
    return key


def verified_payload(job):
    digest=job.get("githubSha256")
    return bool(isinstance(digest,str) and engine.SHA.fullmatch(digest)
                and job.get("verified") and job.get("state")=="done" and not job.get("recycled")
                and (job.get("extracted") and job.get("proof") and job.get("archiveHash")==digest
                     or not job.get("extracted") and job.get("fileHash")==digest))


def runtime_references(agent):
    """Ne hacher que les paquets contenant les métadonnées du moteur."""
    with agent.lock:
        jobs=[deepcopy(j) for j in agent.jobs.values() if j.get("extracted") and verified_payload(j)]
    for job in reversed(jobs):
        try:
            base=az.safe_path(agent.folder(job))
            if not base.is_dir() or not any(base.rglob("*-bundle.json")):continue
            records,_,actual=engine._scan(base)
            slug=job["command"]["repo"].split("/")[-1].casefold()
            if actual==job["proof"] and any(Path(k).name.casefold()==slug+"-bundle.json" for k in records):
                yield {k:v[0] for k,v in records.items()}
        except (ValueError,OSError):continue


def abstract_plan(info):
    """Vocabulaire fermé. Ne jamais transmettre de texte, identifiant ou nom de fichier."""
    signals=set(info.get("update",{}).get("codes",())) & {
        "clean","remove","reset","breaking","dependency","intermediate","conflict","replace","merge"}
    if info.get("scripts") or info.get("scriptAssets"):signals.add("installer")
    if info.get("configurations"):signals.add("preserve")
    if info.get("dependencies"):signals.add("dependency")
    if info.get("ignoredInstallers"):signals.add("manual")
    if info.get("method") in guide.DEST:signals.add(info["method"])
    # Un seul état agrégé. Les noms de prérequis, leur version et les
    # observations du PC ne doivent jamais quitter le client.
    needs=info.get("requirements73")
    if isinstance(needs,dict):
        missing,verified=needs.get("missing"),needs.get("verified")
        if isinstance(missing,list) and missing:
            signals.update(("dependency","prereqs_missing"))
        elif missing==[] and isinstance(verified,list) and verified:
            signals.update(("dependency","prereqs_verified"))
    plan=info.get("plan")
    if isinstance(plan,dict):
        if plan.get("conflicts"):signals.add("conflict")
        old,current=plan.get("previousMethod"),plan.get("method")
        previous=old.get("structure") if isinstance(old,dict) else None
        layout=current.get("structure") if isinstance(current,dict) else None
        changes=plan.get("changes")
        if isinstance(changes,list) and "structure" in changes:
            signals.add("layout_changed")
        elif isinstance(previous,list) and previous and isinstance(layout,list) and layout:
            signals.add("layout_stable" if previous==layout else "layout_changed")
    groups=[]
    seen=set()
    if not isinstance(info.get("files"),list):return None
    for item in info.get("files",[]):
        path=Path(item)
        parts=[x.casefold() for x in path.parts[:-1]]
        structure=next((x for x in reversed(parts) if x in
                       {"plugins","scripts","mods","bin","lib","resources","assets","config"}),
                       "nested" if parts else "root")
        for part in parts:
            if re.fullmatch(r"manual[ _-]*install(?:ation)?",part):signals.add("manual")
        ext=path.suffix.lower()
        if ext in engine.SCRIPT:kind="installer"
        elif ext in {".asi",".dll",".lua",".luau",".pak"}:kind=ext[1:]
        elif ext in {".ini",".toml",".xml",".json",".cfg"}:kind="config"
        elif ext in {".dat",".data",".sav"}:kind="data"
        elif ext in {".png",".jpg",".dds",".ogg",".wav"}:kind="resource"
        else:kind="unknown"
        if (structure,kind) in seen:continue
        if len(groups)>=8:return None
        seen.add((structure,kind))
        groups.append(dict(id=len(groups),structure=structure,kind=kind))
    if not groups or len(signals)>12:return None
    return dict(groups=groups,signals=sorted(signals))


def advisory(api,info):
    value=abstract_plan(info)
    if not value:return []
    try:
        reply=api.send(op="advice73",value=value)
        if reply.get("available") is not True or reply.get("advisoryOnly") is not True:return []
        rows=reply["plan"]
        if not isinstance(rows,list) or len(rows)!=len(value["groups"]):return []
        for i,row in enumerate(rows):
            if not isinstance(row,dict) or set(row)!={"id","target","reason"}:return []
            if type(row["id"]) is not int or row["id"]!=i:return []
            if row["target"] not in ("plugins","scripts","mods","preserve","manual"):return []
            if row["reason"] not in ("structure","guide","type","preserve","ambiguity","dependency","installer","conflict"):return []
        return rows
    except (OSError,ValueError,TypeError,KeyError,AttributeError):return []


def extension_destination(source,parents=None):
    """Retrouver une extension permanente uniquement par son manifeste homologué."""
    import extensions72
    try:incoming=extensions72.inspect(source)
    except (OSError,ValueError):return None
    matches=[]
    # Un nom localisé générique n'identifie pas une extension de façon unique.
    localized=incoming["name"].startswith("__MSG_")
    for base in parents if parents is not None else [Path(os.environ.get("SystemDrive","C:")+"/")]:
        try:
            for folder in (base if base.is_absolute() and base.parent==base else az.safe_path(base)).iterdir():
                try:
                    if not folder.is_dir() or not az.safe_path(folder/"manifest.json").is_file():continue
                    old=extensions72.inspect(folder)
                    if old["name"]!=incoming["name"]:continue
                    if localized and engine._digest(Path(incoming["root"])/"manifest.json")!=engine._digest(folder/"manifest.json"):continue
                    matches.append(str(folder))
                except (ValueError,OSError):pass
        except (ValueError,OSError):pass
    return matches[0] if len(matches)==1 else None


def check(ok,code="unapproved"):
    if not ok:raise engine.Blocked(code,"Vérification requise sur le PC.")


def asset_names(release):
    return [a["file"] for a in release.get("archives") or [release] if a.get("file")]


def selection(row,release):
    policy=row.get("assetPolicy")
    if not policy:return auto_asset(row,release)
    # Une règle distante ne peut jamais définir une destination Windows.
    choices=[dict(file=i["file"],role=i["role"]) for i in policy["items"]]
    return guide.resolve_assets(asset_names(release),dict(tag=policy["tag"],items=choices),tag=release["tag"])


STUDY_DOWNLOAD=64*1024**2
STUDY_EXPANDED=256*1024**2


def _study_command(row,release,doc):
    """Reconstituer l'identité d'un asset public. Les URLs du catalogue sont ignorées."""
    repo=windows.validate_repo(row["repo"].lower())
    tag=release["tag"]
    rid=doc["releaseId"]
    check(row.get("active",True) is True and row.get("approved") is not False
          and not any(row.get(k) for k in ("downloadOnly","repoTypeConflict"))
          and not any(release.get(k) for k in ("withdrawn","labOnly","missing","ambiguousAssets"))
          and doc.get("complete") is True and not doc.get("withdrawn")
          and type(rid) is int and rid>0 and release["id"]=="gh-"+str(rid)
          and guide.TAGS.fullmatch(tag) and ".." not in tag and doc.get("tag",tag)==tag)
    published=doc["published"]
    projected=release.get("archives") or [release]
    check(isinstance(projected,list) and 0<len(projected)<=100 and isinstance(published,dict))
    choices=[]
    for item in projected:
        filename=item["file"]
        windows.asset_format(filename)
        asset,total=published[filename]
        # La projection d'une publication unique omet l'identifiant de l'asset.
        # Seule une correspondance exacte du nom et de la taille autorise le rapprochement.
        size=item["size"]
        check(type(asset) is int and asset>0 and type(total) is int and total>0
              and type(size) in (float,int) and size*1048576==total
              and (item.get("asset") is None or type(item["asset"]) is int and asset==item["asset"]))
        choices.append(dict(file=filename,asset=asset,total=total))
    check(len({c["file"].casefold() for c in choices})==len({c["asset"] for c in choices})==len(choices))
    selected=selection(row,dict(release,archives=choices))
    if selected is not None:
        check(selected.get("ready") and not selected.get("changed") and len(selected["selected"])==1)
        chosen=next(c for c in choices if c["file"]==selected["selected"][0])
    else:
        check(len(choices)==1 and not row.get("smartAsset"))
        chosen=choices[0]
        for other in published:
            if other==chosen["file"]:continue
            try:windows.asset_format(other)
            except ValueError:continue
            raise ValueError("Plusieurs fichiers publiés sans sélection explicite.")
    name=chosen["file"]
    check(sum(n.casefold()==name.casefold() for n in doc.get("files",published))==1)
    check(0<chosen["total"]<=STUDY_DOWNLOAD and windows.asset_format(name) in ("zip","asi","dll"))
    check(not re.search(r"(?i)(?:^|[_. -])(sources?|src|sdk|symbols|debug|linux|macos|installer|build-assets)(?:[_. -]|$)",name))
    archives=[n for n in published if n.casefold().endswith(".zip")]
    if len(archives)>1:
        check(row.get("repoType")!="extension" and not row.get("browserExtension72")
              and classify(doc,archives)!="extension" and not any(
              re.search(r"(?i)\b(?:chrome|firefox|chromium|safari|edge)\b",n.replace("_"," ")) for n in archives))
    return dict(chosen,kind="download",repo=repo,tag=tag,release=release["id"])


def _study_bytes(api,cmd,path,tick):
    url,reference=api.resolve(cmd)
    tick()
    check(isinstance(reference,str) and re.fullmatch("sha256:[0-9a-f]{64}",reference))
    # La casse publique du propriétaire et du projet peut différer. Le tag et
    # le nom de fichier, eux, doivent être strictement ceux de la publication.
    repo="/".join(urlsplit(url).path.split("/")[1:3])
    check(repo.isascii() and repo.lower()==cmd["repo"] and url==
          "https://github.com/"+repo+"/releases/download/"+cmd["tag"]+"/"+quote(cmd["file"],safe=".+-"))
    left=cmd["total"]
    az.free_space(path.parent,left)
    digest=sha256()
    with api.stream(url) as stream, path.open("xb") as target:
        check(stream.status==200)
        resolved=stream.geturl() if hasattr(stream,"geturl") else url
        final=urlsplit(resolved)
        check(final.scheme=="https" and final.netloc in windows.HOSTS
              and (final.netloc!="github.com" or resolved==url))
        while left:
            tick()
            block=stream.read(min(az.BLOCK,left))
            check(0<len(block)<=min(az.BLOCK,left))
            target.write(block)
            digest.update(block)
            left-=len(block)
        check(not stream.read(1))
    tick()
    check(digest.hexdigest()==reference[7:] and engine._digest(path)==reference[7:],"integrity")
    return reference[7:]


def _study_zip(path,stage,tick):
    """Extraction en flux sans installer ni publier. Seuls les manifestes doivent exister sur disque."""
    hashes={}
    with path.open("rb") as source:
        # Même borne d'index préventive que le gestionnaire de ZIP classique,
        # avant que ZipFile n'alloue un objet pour chaque entrée.
        end=zipfile._EndRecData(source)
        check(end and end[zipfile._ECD_ENTRIES_TOTAL]<=az.COUNT and end[zipfile._ECD_SIZE]<=4*1024**2)
        with zipfile.ZipFile(source) as archive:
            entries,total=az.plan(archive)
            check(total<=STUDY_EXPANDED)
            seen=set()
            for _,entry in entries:
                tick()
                if entry.is_dir():continue
                # Garder le préfixe structurel (plugins, scripts…) même quand
                # l'archive ne possède qu'un seul dossier de premier niveau.
                name=engine._rel(entry.filename)
                key=engine._key(name)
                check(key not in seen)
                seen.add(key)
                if Path(name).name.casefold()=="manifest.json":
                    check(entry.file_size<=512000)
                    dest=az.safe_path(stage/name)
                    check(dest.is_relative_to(stage))
                    engine._mkdir(dest.parent)
                    with dest.open("xb") as output:
                        hashes[name]=az.stream(archive,entry,tick,output)
                    check(engine._digest(dest)==hashes[name])
                else:
                    # Les installateurs restent dans le manifeste pour bloquer
                    # l'adoption, sans jamais être matérialisés comme exécutables.
                    hashes[name]=az.stream(archive,entry,tick)
    return hashes


def reference_rules(method):
    if not method.get("proposedRules") or method.get("scripts"):return {}
    proof=method.get("requirements73") or {}
    return dict(guide=method["guideHash"],rules=method["proposedRules"],
                pairedLibrary73=proof.get("kind")=="environment" and "variant" in proof.get("verified",[]),
                ignoredInstallers=method.get("ignoredInstallers",[]))


def study_rules(item,loc):
    if loc.get("rules") or not item.get("guide"):return dict(rules=loc.get("rules"))
    return {k:item[k] for k in ("guide","rules","ignoredInstallers","pairedLibrary73") if k in item}


def bundle_study(root,row,release,doc):
    """Ne proposer qu'un paquet de référence du moteur déjà présent. Jamais un transfert."""
    if not root or row.get("assetPolicy"):return None
    try:
        slug=windows.validate_repo(row["repo"].lower()).split("/")[-1]
        version=_metadata(Path(root)/"bin"/(slug+"-bundle.json"))["version"].removeprefix("v")
        check(re.fullmatch(r"\d+(?:\.\d+){1,3}",version) and release["tag"].removeprefix("v")==version)
        expected=f"{slug}-runner-bundle-{version}-windows-x64.zip"
        matches=[dict(tag=release["tag"],asset=val[0],file=k)
                 for k,val in doc["published"].items() if k.casefold()==expected]
        if len(matches)==1:return dict(row,smartAsset=matches[0])
    except _INCOMPLETE:pass
    return None


def _variant_assets(doc):
    return {k:v for k,v in (doc.get("published") or {}).items() if not re.fullmatch(
        r"(?i)(?:sha(?:1|256|512)(?:sums?)?|checksums?|md5sums?)(?:[-_.].*)?\.txt",k)}


def variant_candidates(release,doc):
    files=_variant_assets(doc)
    if len(files)!=3 or len(release.get("archives",[]))!=3:return False
    return sorted(Path(n).suffix.lower() for n in files)==[".dll",".zip",".zip"]


def windows_variant(api,home,row,release,doc):
    """Deux ZIP de plateformes différentes, plus une DLL également publiée seule."""
    if not variant_candidates(release,doc) or row.get("assetPolicy"):return None
    candidates={}
    for file,(asset,size) in _variant_assets(doc).items():
        hint=dict(file=file,asset=asset,tag=release["tag"])
        study=study_release(api,home,dict(row,smartAsset=hint),release,doc)
        if not study or study["kind"]=="extension":return None
        files=study["files"]
        if not all(engine.SHA.fullmatch(v) for v in files.values()):return None
        if any(Path(n).name.lower()=="manifest.json" for n in files):return None
        libs=[n for n in files if Path(n).suffix.lower() not in (".ini",".txt",".md",".license")]
        meta=[n for n in libs if Path(n).name.lower()=="mod.toml"]
        if meta:
            if len(meta)!=1 or not any(n.lower().endswith(".so") for n in libs):return None
            libs.remove(meta[0])
        if len(libs)!=1:return None
        lib=Path(libs[0])
        if file.lower().endswith(".dll") and libs==[file]:key="duplicate"
        elif lib.suffix.lower()==".dll" and lib.with_suffix(".ini").as_posix() in files:key="primary"
        elif lib.suffix.lower()==".so":key="other"
        else:return None
        candidates[key]=(asset,size,lib.name.lower(),files[libs[0]],study)
    if set(candidates)!={"primary","other","duplicate"}:return None
    first,other,raw=(candidates[k] for k in ("primary","other","duplicate"))
    if first[2:4]!=raw[2:4] or other[2]!="lib"+Path(first[2]).stem+".so":return None
    return first[4],dict(release=release["id"],primary=first[0],other=other[0],duplicate=raw[0],
                         sizes=[first[1],other[1],raw[1]])


def study_release(api,home,row,release,doc):
    """Étudier un seul paquet attesté, sans créer de tâche, d'autorisation ou d'historique."""
    try:
        cmd=_study_command(row,release,doc)
        base=az.safe_path(Path(home))
        check(base.is_dir())
        deadline=time.monotonic()+90
        def tick():
            if time.monotonic()>deadline:raise TimeoutError()
        with tempfile.TemporaryDirectory(dir=base,prefix="etude-") as work:
            stage=az.safe_path(Path(work)/"contenu")
            stage.mkdir()
            path=az.safe_path(Path(work)/"reception.part")
            digest=_study_bytes(api,cmd,path,tick)
            files={cmd["file"]:digest}
            if cmd["file"].casefold().endswith(".zip"):
                stamp=az.stamp(path)
                files=_study_zip(path,stage,tick)
                check(az.stamp(path)==stamp and engine._digest(path)==digest)
            check(files and sum(Path(n).name.casefold()=="manifest.json" for n in files)<=1)
            kind=classify(doc,list(files),stage)
            if kind=="extension":
                check(sum(n.casefold().endswith(".zip") for n in doc["published"])==1)
            suggestion=extension_destination(stage) if kind=="extension" else None
            tick()
            return dict(file=cmd["file"],tag=cmd["tag"],files=files,kind=kind,suggestedExternal=suggestion)
    except (ValueError,TypeError,KeyError,AttributeError,StopIteration,OverflowError,
            RecursionError,RuntimeError,zipfile.BadZipFile,zlib.error,struct.error,EOFError):
        return None
    except (OSError,HTTPException):
        # Le mécanisme de reprise ne doit jamais journaliser une URL signée.
        raise OSError("Étude temporairement indisponible.") from None


def chosen_jobs(agent,row,release,*,archived=False):
    selected=selection(row,release)
    if selected and (not selected["ready"] or selected["changed"]):return []
    names=asset_names(release)
    if not selected and len(names)>1:return []
    wanted=selected["selected"] if selected else names
    with agent.lock:
        matches=[deepcopy(j) for j in agent.jobs.values()
                 if j["state"]=="done" and j.get("verified") and not j.get("recycling72")
                 and (archived or not (j.get("archived71") or j.get("recycled")))
                 and j["command"]["repo"]==row["repo"].lower()
                 and j["command"]["tag"]==release["tag"] and j["command"]["release"]==release["id"]]
    if not matches:return []
    by_file={}
    for job in sorted(matches,key=lambda j:j.get("completedAt") or 0):
        c=job["command"]
        if wanted and c["file"] not in wanted:continue
        remote=next((a for a in release.get("archives") or [release] if a.get("file")==c["file"]),None)
        if remote and remote.get("asset") and remote["asset"]!=c["asset"]:continue
        by_file[c["file"]]=job
    if not wanted and len(by_file)>1:return []
    return [by_file[f] for f in wanted] if wanted and set(wanted)==by_file.keys() else (
        list(by_file.values()) if not wanted else [])


def source_for(agent,job,*,history=False):
    cmd=job["command"]
    folder=agent.folder(job)
    if job.get("extracted"):
        check(job.get("proof") and agent.valid_folder(job),"integrity")
        return folder,job["proof"]
    if windows.asset_format(cmd["file"]) in windows.ARCHIVES:return None,None
    if history and not (folder/cmd["file"]).exists() and job.get("fileHash"):
        return None,job["fileHash"]
    check(agent.valid_file(job),"integrity")
    return folder/cmd["file"],job["fileHash"]


def bundle(service,row,jobs):
    """Assembler uniquement les pièces choisies et vérifiées, sans modifier la source."""
    entries=[source_for(service.client.agent,j) for j in jobs]
    if len(entries)==1:return entries[0]
    check(entries and all(p for p,_ in entries),"missing")
    if all(p.is_file() for p,_ in entries) and len({p.parent for p,_ in entries})==1:
        check(len({p.name.casefold() for p,_ in entries})==len(entries),"conflict")
        return entries[0][0].parent,{p.name:h for p,h in entries}
    # Les archives complémentaires sont vérifiées séparément. Pas de priorité
    # implicite en cas de doublon, même avec deux noms de casse différente.
    files={}
    size=0
    for p,h in entries:
        records,_,actual=engine._scan(p,proof=h)
        check(h==actual,"integrity")
        for rel,(digest,*_) in records.items():
            src=p/rel if p.is_dir() else p
            size+=src.stat().st_size
            check(size<=az.LIMIT and len(files)<az.COUNT,"space")
            check(rel.casefold() not in files,"conflict")
            files[rel.casefold()]=(rel,src,digest)
    if not hasattr(service,"staging"):service.staging={}
    work=tempfile.TemporaryDirectory(dir=service.home,prefix="selection-")
    service.staging[row["id"]]=work
    dest=Path(work.name)
    proofs={}
    for rel,src,digest in files.values():
        path=az.safe_path(dest/rel)
        check(path.is_relative_to(dest),"destination")
        engine._mkdir(path.parent)
        engine._copy(src,path,digest)
        proofs[rel]=digest
    return dest,proofs


class LocalActions:
    def scan_mods(self,rows,full,*,quiet=False):
        manager=self.manager({})
        refs=[]
        declared={}
        for rid,row in rows.items():
            if row.get("repoType")!="mod":continue
            repo=row["repo"].lower()
            if row.get("local") and row.get("localOrigin")=="manual":declared[repo]=row["local"]
            try:self.trusted(row)
            except ValueError:continue
            loc=self.local.get(rid,{})
            if self.demo:
                tag=row.get("tag") or row["summary"].get("tag")
                if tag:
                    src,proof,_=self.source(row,tag)
                    refs.append(dict(repo=repo,tag=tag,source=str(src),proof=proof))
                continue
            agent=self.client.agent
            start=len(refs)
            for release in row["releases"]:
                if any(release.get(k) for k in ("withdrawn","labOnly","missing")):continue
                try:jobs=chosen_jobs(agent,row,release,archived=True)
                except (KeyError,ValueError):continue
                if quiet and not all(verified_payload(j) for j in jobs):continue
                group=[]
                for j in jobs:
                    try:
                        src,proof=source_for(agent,j,history=True)
                        if not proof:break
                        rules=dict(rules=loc.get("rules"))
                        if not rules["rules"] and len(jobs)==1 and verified_payload(j):
                            from unified71 import read_private
                            doc=read_private(self.home/(guide.digest([repo,release["tag"]])+".dpapi"))
                            if (doc and doc.get("complete") and not doc.get("withdrawn")
                                    and release["id"]=="gh-"+str(doc.get("releaseId"))
                                    and doc.get("published",{}).get(j["command"]["file"])==
                                        [j["command"].get("asset"),j["command"].get("total")]):
                                names=list(proof) if isinstance(proof,dict) else [j["command"]["file"]]
                                method=guide.analyze(doc,names,repo_type="mod",smart=True,selection=selection(row,release))
                                rules=reference_rules(method)
                        group.append(dict(repo=repo,tag=release["tag"],source=str(src) if src else None,
                            file=j["command"]["file"],proof=proof,**rules))
                    except (ValueError,OSError):break
                if len(group)==len(jobs):refs.extend(group)
            known={ref["tag"] for ref in refs[start:]}
            if loc.get("studies73") and not cleanup.excluded(self,row):
                refs.extend(ref for ref in self.study_refs(row,loc) if ref["tag"] not in known)
        report=inventory72.scan(manager,refs,full=full,declared=declared)
        if quiet:return report
        self.scan_result=report
        for rid,row in rows.items():
            if row.get("repoType")!="mod":continue
            match=report["matches"].get(row["repo"].lower())
            if not match:continue
            if match.get("adoptable") or match.get("state") in ("partial","probable","conflict"):
                # Ne pas annoncer une adoption avant la sauvegarde et le consentement local.
                loc=self.local.setdefault(rid,{})
                if loc.get("deferred") or loc.get("transaction"):continue
                state="ambiguous" if match.get("ambiguous") else "probable" if match.get("adoptable") else match["state"]
                self.report(row,dict(state=state,reason="files",tag=match.get("tag")))
        return {k:v for k,v in report.items() if not k.startswith("_")}

    def adopt_mods(self,rows,ids):
        report=getattr(self,"scan_result",None)
        check(report and ids,"changed")
        selected=[]
        for rid in ids:
            row=rows[rid]
            self.trusted(row)
            check(row.get("repoType")=="mod")
            name=row["repo"].lower()
            match=report["matches"].get(name,{})
            check(match.get("adoptable"),"conflict")
            check(self.demo or any(p["tag"]==match["tag"] and not any(p.get(k) for k in
                ("withdrawn","missing","labOnly")) for p in row["releases"]),"unavailable")
            selected.append(name)
        results=inventory72.adopt(self.manager({}),report,selected)
        self.scan_result=None
        for rid,name in zip(ids,selected):
            loc=self.local.setdefault(rid,{})
            loc["rules"]=deepcopy(report["matches"][name]["rules"])
            loc["allowed"]=sorted({rule["destination"] for rule in loc["rules"] if rule.get("destination")})
            loc.pop("approval",None)
            result=results[name]
            self.report(rows[rid],dict(result,state="verified",tag=result["version"],reason="verified"))
        return dict(count=len(ids))

    def cleanup_list(self,snapshot):
        if self.demo:return []
        agent=self.client.agent
        with agent.lock:
            jobs=[deepcopy(j) for j in agent.jobs.values() if j.get("output72")]
        groups={}
        for job in jobs:
            # Le même nom peut être réutilisé après passage en Corbeille. Ne pas
            # masquer l’échéance ni les commandes de la nouvelle copie active.
            past=tuple(job["output72"]) if job.get("recycled") else None
            try:groups.setdefault((agent.folder(job),past),[]).append(job)
            except (OSError,ValueError):continue
        results=[]
        for (folder,_),group in groups.items():
            j=group[0]
            hours=cleanup.job_hours(snapshot,j)
            limits=[cleanup.deadline(k,hours) for k in group]
            protected=(not agent.settings.get("cleanup48",True) or not all(limits)
                       or cleanup.protected(self,folder,group,snapshot))
            results.append(dict(id=j["id"],ids=[k["id"] for k in group],name=folder.name,at=j.get("completedAt",0),
                pinned=any(k.get("pinned72") for k in group),recycled=j.get("recycledAt72"),
                deadline=None if protected else max(limits)))
        return sorted(results,key=lambda j:j["at"],reverse=True)

    def forbidden(self,rid):
        paths=[self.home,windows.HERE]
        paths.extend(self.data.get("previousRoots",[]))
        paths.extend(self.data.get(k) for k in ("root","game"))
        for key,loc in self.local.items():
            if key!=rid:paths.append(loc.get("external"))
        if not self.demo:
            paths.extend([self.client.agent.root,Path.home()/"AppData"])
            for k in ("locations71","installations"):
                paths.extend(self.client.settings.get(k,{}).values())
        paths.extend(os.getenv(k) for k in ("SystemRoot","ProgramFiles","ProgramFiles(x86)","ProgramData"))
        return [Path(p) for p in paths if p]

    def external_action(self,row,op,params):
        """Le dossier et chaque confirmation sont locaux, jamais issus d'une commande mobile."""
        import extensions72
        rid=row["id"]
        repo=row["repo"].lower()
        kind="extension" if row["repoType"]=="extension" else "software"
        loc=self.local.setdefault(rid,{})
        forbidden=self.forbidden(rid)
        storage=self.home/"independent"
        if op=="external-root":
            target=self.home.parent/"Extension-test" if self.demo else Path(params["path"])
            check(target.is_absolute(),"destination")
            path=az.safe_path(target)
            check(path.parent!=path and path!=Path.home() and path.parent.is_dir(),"destination")
            check(not path.exists() or path.is_dir(),"destination")
            if self.demo:check(path.parent==self.home.parent and path.name=="Extension-test","destination")
            for base in forbidden:
                check(not (path.is_relative_to(base) or base.is_relative_to(path)),"destination")
            if loc.get("external")!=str(path):
                loc.setdefault("protectedPaths",[]).append(str(path))
                loc["external"]=str(path)
                loc["externalType"]=kind
                for field in ("approval","deferred","inventory","result","last"):loc.pop(field,None)
                self.views.pop(rid,None)
                self.save()
            return {}
        check(loc.get("external") and loc.get("externalType")==kind,"destination")
        dest=Path(loc["external"])
        if dest.is_dir():extensions72.recover(dest,storage,forbidden=forbidden)
        if op=="external-verify":
            result=extensions72.verify(repo,dest,storage,forbidden=forbidden)
            return self.report(row,dict(result,state="verified" if result["verified"] else "conflict",
                tag=result["version"],reason="verified" if result["verified"] else "modified"))
        if op=="external-restore":
            result=extensions72.restore(repo,dest,storage,forbidden=forbidden)
            return self.report(row,dict(result,state="restored",tag=result["version"],reason="restored"))
        check(op in ("external-preview","external-apply"))
        tag=row.get("downloaded") or (row.get("tag") if self.demo else None)
        check(tag,"missing")
        src,proof,_=self.source(row,tag)
        check(src and proof,"missing")
        previous=params.get("previous")
        if previous:
            check(kind=="extension" and not self.demo and Path(previous).is_absolute(),"destination")
            previous=az.safe_path(Path(previous))
        plan=extensions72.plan(repo,tag,src,proof,dest,storage,kind=kind,forbidden=forbidden,previous=previous)
        if op=="external-preview":return {k:v for k,v in plan.items() if not k.startswith("_")}
        check(params.get("signature")==plan["signature"],"changed")
        if plan.get("migrateFrom") and plan["migrateFrom"] not in loc.setdefault("protectedPaths",[]):
            loc["protectedPaths"].append(plan["migrateFrom"])
            self.save()
        result=extensions72.install(plan,approved=params["signature"])
        check(result["verified"],"integrity")
        return self.report(row,dict(result,state="verified",tag=tag,reason="reload" if kind=="extension" else "verified"))
