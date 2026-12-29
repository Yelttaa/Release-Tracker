"""Inventaire local, sans télémétrie, sans exécution et sans écriture dans le jeu.

Le cache accélère l'affichage. Une adoption relit toujours les sources et les
destinations, puis publie l'inventaire entier en une opération atomique.
"""
from collections import defaultdict
from copy import deepcopy
import ctypes
import json
import os
from pathlib import Path
import re
import time
import uuid

import modengine72 as engine
import modguide72 as guide
from modengine72 import _check, _key, _rel, _safe, _stamp, _digest, _hash, _repo

MODULES = {".asi", ".dll", ".luau", ".lua"}
VERSION = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.+-]{0,89}")
MAX_FILES = 100000
MAX_INDEX = 48 * 1024**2


def _file_version(path):
    """Lecture de la ressource VS_FIXEDFILEINFO, sans charger le plugin."""
    if os.name != "nt":
        return None
    from ctypes import wintypes as w
    library = ctypes.WinDLL("version")
    size = library.GetFileVersionInfoSizeW
    size.argtypes = [w.LPCWSTR, w.LPDWORD]
    size.restype = w.DWORD
    length = size(str(path), None)
    if not 0 < length <= 4 * 1024**2:
        return None
    get = library.GetFileVersionInfoW
    get.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID]
    query = library.VerQueryValueW
    query.argtypes = [w.LPCVOID, w.LPCWSTR, ctypes.POINTER(w.LPVOID), ctypes.POINTER(w.UINT)]
    data = ctypes.create_string_buffer(length)
    buf, n = w.LPVOID(), w.UINT()
    if (get(str(path), 0, length, data) and query(data, "\\", ctypes.byref(buf), ctypes.byref(n))
            and n.value >= 52 and buf.value and
            ctypes.addressof(data) <= buf.value <= ctypes.addressof(data) + length - 52):
        fixed = ctypes.cast(buf, ctypes.POINTER(w.DWORD))
        if fixed[0] == 0xFEEF04BD:
            return ".".join(str(v) for i in (2, 3) for v in (fixed[i] >> 16, fixed[i] & 65535))
    return None


def _metadata(path, size):
    # Les numéros cités dans les commentaires des scripts ne sont pas des versions.
    ext = path.suffix.casefold()
    if ext in {".asi", ".dll", ".exe"}:
        return _file_version(path), []
    if ext not in {".luau", ".lua"} and path.name.casefold() not in {"manifest.json", "package.json"}:
        return None, []
    if size > 2 * 1024**2:
        return None, []
    with path.open("rb") as stream:
        _check(os.path.samestat(path.lstat(), os.fstat(stream.fileno())))
        raw = stream.read(size + 1).decode("utf-8-sig", "replace")
    if ext == ".json":
        try:
            obj = json.loads(raw)
        except (ValueError, RecursionError):
            return None, []
        if isinstance(obj, dict):
            version, deps = obj.get("version"), obj.get("dependencies")
            return (version if isinstance(version, str) and VERSION.fullmatch(version) else None,
                    sorted(k for k in deps if len(k) <= 120)[:100] if isinstance(deps, dict) else [])
    # N'interpréter ni les scripts ni les chemins déclarés par require.
    deps = re.findall(r"""(?m)^[^-\n]{0,150}\brequire\s*\(\s*['"]([\w./-]{1,120})['"]\s*\)""", raw)
    return None, sorted(set(deps))[:100]


def _read_cache(path):
    try:
        if _safe(path).is_file() and _stamp(path)[2] <= MAX_INDEX:
            data = json.loads(path.read_bytes())
            if isinstance(data, dict) and isinstance(data.get("files"), dict) and data.get("sum") == _hash(data["files"]):
                return data["files"]
    except (OSError, ValueError, RecursionError):
        pass
    return {}


def _store_cache(path, files):
    raw = engine._json(dict(files=files, sum=_hash(files)))
    if len(raw) > MAX_INDEX:
        return
    tmp = _safe(path.parent / (uuid.uuid4().hex + ".tmp"))
    with tmp.open("xb") as stream:
        stream.write(raw)
    if _safe(path).exists():
        _stamp(path)
    os.replace(_safe(tmp), _safe(path))


def _walk(manager, cache, out):
    index = {}
    seen = set()
    def visit(folder):
        _check(len(seen) < MAX_FILES, "size", "Trop de fichiers à inventorier.")
        for path in sorted(_safe(folder).iterdir()):
            try:
                _safe(path)
                rel = _rel(path.relative_to(manager.root).as_posix())
                token = _key(rel)
                _check(token not in seen, "conflict", "Noms de fichiers ambigus.")
                seen.add(token)
                if path.is_dir():
                    out["directories"].append(rel)
                    visit(path)
                    continue
                stamp = _stamp(path)
                cached = cache.get(rel)
                if (isinstance(cached, dict) and cached.get("stamp") == stamp and
                        isinstance(cached.get("sha256"), str) and engine.SHA.fullmatch(cached["sha256"]) and
                        isinstance(cached.get("dependencies"), list)):
                    record = cached
                    out["cached"] += 1
                else:
                    digest = _digest(path)
                    version, deps = _metadata(path, stamp[2])
                    _check(_stamp(path) == stamp, "changed", "Fichier modifié pendant l’analyse.")
                    record = dict(stamp=stamp, sha256=digest, version=version, dependencies=deps)
                    out["hashed"] += 1
                index[rel] = record
                ext = path.suffix.casefold()
                role = engine.personal_role(rel) or ("module" if ext in MODULES else "resource")
                out["files"].append(dict(path=rel, name=path.name, extension=ext, size=stamp[2], role=role,
                                         sha256=record["sha256"], version=record.get("version"),
                                         dependencies=record["dependencies"], owners=[], candidates=[]))
            except engine.Blocked as exc:
                if exc.code in ("conflict", "size"):
                    raise
                out["skipped"] += 1
            except OSError:
                out["skipped"] += 1
            _check(len(seen) <= MAX_FILES, "size", "Trop de fichiers à inventorier.")
    for sub in engine.DEFAULTS:
        folder = _safe(manager.root / sub)
        if folder.is_dir():
            out["directories"].append(sub)
            visit(folder)
    return index


def _payload(ref, manager):
    """Accepter seulement des transferts attestés, jamais une liste de noms seule."""
    proof = ref["proof"]
    if ref.get("catalogue73") is True and not ref.get("source"):
        # Table locale issue d'un paquet GitHub entièrement contrôlé, conservée
        # sous DPAPI. La destination est intégralement rehachée lors du rattachement.
        _check(isinstance(proof,dict) and 0<len(proof)<=engine.az.COUNT,"integrity")
        known={}
        seen=set()
        for name,sha in proof.items():
            rel=_rel(name)
            _check(_key(rel) not in seen and isinstance(sha,str) and engine.SHA.fullmatch(sha),"integrity")
            seen.add(_key(rel))
            known[rel]=sha
        return known
    if not ref.get("source"):
        name = _rel(ref["file"])
        _check(isinstance(proof, str) and engine.SHA.fullmatch(proof)
               and Path(name).suffix.casefold() in MODULES, "integrity")
        return {name: proof}
    path = _safe(ref["source"])
    engine._disjoint(path, manager.root)
    engine._disjoint(path, manager.home)
    records, _, actual = engine._scan(path, proof=proof)
    _check(isinstance(proof, dict) or proof == actual, "integrity", "Référence de téléchargement altérée.")
    return {name: data[0] for name, data in records.items()}


def _destinations(name, rules):
    if rules:
        parents = [name, *(p.as_posix() for p in Path(name).parents)]
        if any(r.get("exclude") and r["source"] in parents for r in rules):
            return []
        for prefix in parents:
            matches = [r for r in rules if r.get("source", ".") == prefix and r.get("destination")]
            if matches:
                suffix = name if prefix == "." else Path(name).name if name == prefix else name[len(prefix)+1:]
                return [_rel(r["destination"] + "/" + suffix) for r in matches]
        return []
    if shape := guide.classify(name):
        return [guide.DEST[shape[0]] + "/" + shape[1]]
    return [None]


def _library_pair(manager, ref, payload):
    """Exception étroite pour un paquet Windows identifié par le guide local."""
    if (ref.get("pairedLibrary73") is not True or not isinstance(ref.get("guide"), str)
            or not engine.SHA.fullmatch(ref["guide"]) or not ref.get("rules")):
        return None
    names = [name for name in payload if Path(name).name.casefold() not in {
        "readme.md", "license.txt", "install.txt"}]
    if len(names) != 2 or len({Path(n).parent for n in payload}) != 1:
        return None
    dll, ini = sorted(names, key=lambda n: Path(n).suffix.casefold())
    if (Path(dll).suffix.casefold() != ".dll" or Path(ini).suffix.casefold() != ".ini"
            or _key(Path(dll).stem) != _key(Path(ini).stem)):
        return None
    targets = {"mods/" + Path(name).name: payload[name] for name in (dll, ini)}
    for name in (dll, ini):
        target = "mods/" + Path(name).name
        if _key(target) in manager.game_files or _destinations(name, ref["rules"]) != [target]:
            return None
    # Un manifeste sélectif du dossier de téléchargement pourrait omettre
    # un second binaire. Contrôler aussi le contenu complet s'il est disponible.
    if ref.get("source") and isinstance(ref.get("proof"), dict):
        records, _, _ = engine._scan(_safe(ref["source"]))
        if {name: data[0] for name, data in records.items()} != payload:
            return None
    return targets


def _references(manager, refs, out):
    groups = {}
    for ref in refs:
        repo, tag = _repo(ref["repo"]), ref["tag"]
        _check(isinstance(tag, str) and VERSION.fullmatch(tag), "version", "Version incorrecte.")
        first = (repo, tag) not in groups
        group = groups.setdefault((repo, tag), dict(items={}, manual=False, failed=False))
        group.pop("pair", None)
        try:
            payload = _payload(ref, manager)
            if first and (pair := _library_pair(manager, ref, payload)):
                group["pair"] = pair
        except (ValueError, OSError, KeyError, TypeError):
            group["failed"] = True
            out["skipped"] += 1
            continue
        guide_hash = isinstance(ref.get("guide"), str) and engine.SHA.fullmatch(ref["guide"])
        exclusions = set()
        if guide_hash:
            rules = ref.get("rules") or []
            exclusions = {r["source"] for r in rules
                          if set(r) == {"source", "exclude"} and r["exclude"] is True}
            exclusions.difference_update(r.get("source") for r in rules if r.get("destination"))
        for name, digest in payload.items():
            ext = Path(name).suffix.casefold()
            # Une exclusion s'applique à ce fichier précis et à cette archive
            # attestée. Un répertoire exclu ou une ancienne règle ne suffit pas.
            if name in exclusions and (ext in {".h", ".cpp", ".def", ".txt"} or
                    (ext in engine.SCRIPT and ("ignoredInstallers" not in ref or name in ref["ignoredInstallers"]))):
                continue
            if ext in engine.SCRIPT | engine.ARCHIVE or (ext == ".lua" and not ref.get("guide")):
                group["manual"] = True
                continue
            if engine._documentation(name):
                continue
            targets = _destinations(name, ref.get("rules"))
            if not targets and not engine.personal_role(name) and not guide._document(name):
                # Une ancienne règle d'un autre paquet peut omettre un composant.
                # Une adoption manuelle reste possible après examen du comparatif.
                out["_incomplete"].add((repo,tag))
            for dest in targets:
                group["items"][(name, dest, digest)] = engine.personal_role(name) or (dest and engine.personal_role(dest))
    return groups


def _analyse(manager, refs, declared, out):
    stored = manager._load()
    state = stored["installed"]
    files = {f["path"]: f for f in out["files"]}
    by_digest = defaultdict(list)
    modules = defaultdict(set)
    for path, f in files.items():
        by_digest[f["sha256"]].append(path)
        if f["role"] == "module":
            modules[_key(f["name"])].add(path)
    owners = defaultdict(dict)
    for repo,item in state.items():
        for path, digest in item["owned"].items():
            owners[_key(path)][repo] = (path, digest)
    groups = _references(manager, refs, out)
    candidates = defaultdict(list)
    claims = defaultdict(lambda:defaultdict(set))
    for (repo, tag), group in groups.items():
        paths, missing, rules, ambiguous = [], [], [], False
        alternatives = set()
        for (src, dest, digest), personal in group["items"].items():
            # Deux archives peuvent cibler la même DLL avec des contenus différents.
            # La présence d'un seul des deux hachages ne rend pas la DLL exclusive.
            if not personal:
                if dest:
                    claims[_key(dest)][repo].add(digest)
                elif "/" not in src and (prefix := {".asi":"bin/plugins",".luau":"bin/scripts"}.get(
                        Path(src).suffix.casefold())):
                    claims[_key(prefix+"/"+src)][repo].add(digest)
            names = [p for p in by_digest[digest] if _key(Path(p).name) == _key(Path(src).name)]
            exact = [p for p in names if not dest or _key(p) == _key(dest)]
            if not personal and names:
                # Une autre copie, même d'empreinte différente, peut correspondre
                # à une autre version. Le nom seul ne donne jamais la propriété.
                alternatives.update(modules.get(_key(Path(src).name), ()))
            if len(exact) != 1:
                if not personal:
                    missing.append(src)
                    ambiguous |= bool(names)
                continue
            path = exact[0]
            if not personal:
                claims[_key(path)][repo].add(digest)
                if path in paths:
                    ambiguous = True
                paths.append(path)
                if repo not in files[path]["candidates"]:
                    files[path]["candidates"].append(repo)
            rules.append(dict(source=src, destination=Path(path).parent.as_posix()))
        others = sorted(alternatives.difference(paths))
        candidates[repo].append(dict(tag=tag, files=sorted(set(paths)), rules=rules, missing=missing,
                                     manual=group["manual"], failed=group["failed"], uncertain=ambiguous or bool(others),
                                     locations=others))
    guarded = set(stored.get("shared", ()))
    for path, f in files.items():
        key = _key(path)
        f["owners"] = sorted(owners[key])
        interested = set(owners[key]) | set(claims[key])
        f["shared"] = len(interested) > 1 or key in guarded
        # Tous les projets connus doivent accepter les octets effectivement
        # installés. Un seul nom de bibliothèque ne prouve aucune compatibilité.
        f["compatibleShared"] = bool(f["shared"] and f["extension"] == ".dll"
            and key not in manager.game_files and (len(interested) > 1 or
                stored.get("sharedProof73",{}).get(key) == f["sha256"])
            and all(value == (path, f["sha256"]) for value in owners[key].values())
            and all(f["sha256"] in candidates for candidates in claims[key].values()))
        f["unknown"] = not (f["owners"] or f["candidates"])
        f["obsolete"] = False
    for repo in sorted(set(candidates) | set(declared) | set(state)):
        match = dict(state="unknown", tag=None, files=[], rules=[], ambiguous=[], adoptable=False,
                     reason="Aucune empreinte de publication correspondante.", missing=[])
        out["matches"][repo] = match
        if repo in state:
            item = state[repo]
            personal = manager._personal_paths(item)
            paths = [p for p in item["owned"] if p not in personal]
            missing = [p for p in paths if p not in files]
            conflict = any(p in files and (files[p]["shared"] and not files[p]["compatibleShared"]
                                           or files[p]["sha256"] != item["owned"][p])
                           for p in paths)
            if conflict:
                match.update(state="conflict", reason="Composant géré modifié ou partagé.")
            elif missing:
                match.update(state="partial", reason="Des fichiers gérés sont absents.")
            elif paths:
                match.update(state="verified", tag=item["version"], reason="Empreintes de l’inventaire vérifiées.")
            match.update(files=paths, missing=missing)
            continue
        items = candidates[repo]
        for item in items:
            paths = item["files"]
            item["primary"] = any(files[p]["extension"] in MODULES and not files[p]["shared"] for p in paths)
            # Une DLL commune identique n'est pas un conflit, mais ne prouve
            # jamais à elle seule qu'une version du dépôt est déjà présente.
            item["conflict"] = any(_key(p) in manager.game_files or
                                   (files[p]["shared"] or files[p]["owners"]) and
                                   not files[p]["compatibleShared"] for p in paths)
        complete = [i for i in items if i["primary"] and not any(
            i[k] for k in ("uncertain", "conflict", "missing", "manual", "failed"))]
        hits = [i for i in items if i["files"] or i["uncertain"]]
        if not hits:
            if declared.get(repo):
                match.update(state="declared", tag=declared[repo], reason="Version déclarée sur ce profil.")
            continue
        best = complete[0] if complete else max(hits, key=lambda i: (i["primary"], len(i["files"])))
        match.update(files=best["files"], rules=best["rules"], missing=best["missing"])
        if best["conflict"]:
            match.update(state="conflict", reason="Fichier partagé, protégé ou déjà géré par un autre dépôt.")
        elif len(complete) > 1:
            match.update(state="probable", ambiguous=sorted(i["tag"] for i in complete),
                         reason="Plusieurs versions correspondent aux mêmes fichiers ou coexistent.")
        elif best["files"] and all(files[p]["compatibleShared"] for p in best["files"]):
            match.update(state="probable", reason="Bibliothèque commune identique. Le mod reste à identifier.")
            if best["locations"]:
                match["locations"] = best["locations"]
                match["reason"] += " Autre emplacement possible à vérifier."
        elif best["uncertain"] or best["manual"] or not best["primary"]:
            match.update(state="probable", reason="Méthode ou destination à confirmer sur le PC.")
            if best["locations"]:
                match["locations"] = best["locations"]
                match["reason"] = "Autre emplacement possible. Vérifie les chemins avant l’adoption."
        elif best["missing"] or best["failed"]:
            match.update(state="partial", reason="Certains fichiers ou certaines preuves manquent.")
        elif len(complete) == 1:
            match.update(state="verified", tag=best["tag"], adoptable=True,
                         reason="Tous les composants requis correspondent par empreinte.")
            if len(hits) == 1 and (pair := groups[repo, best["tag"]].get("pair")):
                # La configuration sert uniquement de témoin de la variante.
                # Ne jamais l'ajouter aux fichiers possédés ou restaurables.
                # Un autre dépôt avec le même nom et une destination inconnue
                # reste ambigu même si son hachage ne correspond pas au disque.
                names = {_key(Path(p).name) for p in pair}
                destinations = {_key(p) for p in pair}
                if not any(_key(Path(src).name) in names and (not dest or _key(dest) in destinations)
                           for (other, _), group in groups.items() if other != repo
                           for src, dest, _ in group["items"]):
                    out.setdefault("_paired73", {})[repo] = pair
            for old in hits:
                for path in set(old["files"]) - set(best["files"]):
                    if not files[path]["shared"]:
                        files[path]["obsolete"] = True


def _scan_locked(manager, references, full, declared):
    _check(manager._identity() == manager.identity, "changed")
    refs = deepcopy(list(references))
    declarations = {_repo(k):v for k, v in (declared or {}).items() if isinstance(v, str) and VERSION.fullmatch(v)}
    out = dict(files=[], directories=[], matches={}, cached=0, hashed=0, skipped=0,_incomplete=set(),
               _root=manager.identity, _references=refs, _declared=declarations)
    cache = _safe(manager.home / "scan.json")
    entries = _walk(manager, {} if full else _read_cache(cache), out)
    _analyse(manager, refs, declarations, out)
    out["_incomplete"] = sorted(out["_incomplete"])
    _check(manager._identity() == manager.identity, "changed")
    # Une référence retirée ou un téléchargement déplacé ne doit pas à lui seul
    # autoriser le remplacement futur d'une DLL partagée.
    state = manager._load()
    shared = set(state.get("shared", ()))
    shared.update(_key(f["path"]) for f in out["files"] if f["shared"])
    proofs = dict(state.get("sharedProof73", {}))
    for f in out["files"]:
        if not f["shared"]:
            continue
        key = _key(f["path"])
        if f["compatibleShared"]:
            proofs[key] = f["sha256"]
        else:
            proofs.pop(key, None)
    if shared != set(state.get("shared", ())) or proofs != state.get("sharedProof73", {}):
        state["shared"] = sorted(shared)
        state["sharedProof73"] = proofs
        manager._save(state)
    try:
        engine._mkdir(manager.home)
        _store_cache(cache, entries)
    except (OSError, ValueError):
        # Le cache est facultatif. Une erreur n'autorise jamais une copie.
        out["cacheError"] = True
    return out


def scan(manager, references, *, full=False, declared=None):
    """Les chemins de référence, même locaux, ne font jamais partie des données du relais."""
    with manager._lock():
        return _scan_locked(manager, references, full, declared)


def _confirmed_pair(report, repo, paths, files):
    pair = report.get("_paired73", {}).get(repo)
    if not pair or len(paths) != 1 or paths[0] not in pair or not paths[0].lower().endswith(".dll"):
        return False
    for target, digest in pair.items():
        f = files.get(target)
        if (not f or f["shared"] or f["owners"] or f["sha256"] != digest or not f["size"]
                or any(p != target and _key(other["name"]) == _key(f["name"]) for p, other in files.items())):
            return False
    return True


def certain(report):
    """Sous-ensemble vérifiable sans choix de l'utilisateur. Aucune écriture."""
    if report.get("skipped")!=0 or not report.get("_root"):
        return []
    files = {f["path"]:f for f in report["files"]}
    selected = []
    for repo, item in sorted(report["matches"].items()):
        if (not item.get("adoptable") or item.get("state")!="verified" or
                any(item.get(k) for k in ("missing","ambiguous","locations")) or
                (repo,item["tag"]) in report.get("_incomplete",()) or
                report.get("_declared",{}).get(repo,item["tag"])!=item["tag"]):
            continue
        paths = item["files"]
        if (not paths or any(f["obsolete"] and repo in f["candidates"] for f in files.values()) or
                any(p not in files or repo not in files[p]["candidates"] or
                    (files[p]["shared"] or files[p]["owners"]) and not files[p]["compatibleShared"] or
                    engine.personal_role(p) or
                    not any(Path(p).is_relative_to(root) for root in engine.DEFAULTS) for p in paths)):
            continue
        # Une DLL isolée ou un manifeste seul ne démontre pas à qui appartient le mod.
        if not any((p.casefold().startswith("bin/plugins/") and p.casefold().endswith(".asi"))
                   or (p.casefold().startswith("bin/scripts/") and p.casefold().endswith((".luau",".lua")))
                   or (p.casefold().startswith("mods/") and p.casefold().endswith((".asi",".luau")))
                   for p in paths) and not _confirmed_pair(report, repo, paths, files):
            continue
        selected.append(repo)
    return selected


def adopt(manager, report, selected, *, autonomous=False):
    """Appel PC après accord. Aucune modification du jeu, même en cas d'échec."""
    repos = [_repo(key) for key in selected]
    _check(repos and len(set(repos)) == len(repos) and report["_root"] == manager.identity,
           "unapproved", "Choisis des correspondances vérifiées sur cette racine.")
    if autonomous:
        _check(set(repos)<=set(certain(report)), "unapproved", "Correspondances à confirmer sur le PC.")
    manager._closed()
    with manager._lock():
        fresh = _scan_locked(manager, report["_references"], True, report["_declared"])
        if autonomous:
            _check(set(repos)<=set(certain(fresh)), "changed", "Les correspondances ont changé.")
        state = manager._load()
        hashes = {f["path"]:f["sha256"] for f in fresh["files"]}
        original = {f["path"]:f["sha256"] for f in report["files"]}
        paths = set()
        shareable = {f["path"] for f in fresh["files"] if f["compatibleShared"]}
        for key in repos:
            match = fresh["matches"].get(key)
            _check(match and match["adoptable"] and match == report["matches"].get(key),
                   "changed", "Correspondance incertaine ou modifiée. Relance l’analyse.")
            for p in match["files"]:
                _check(hashes[p] == original.get(p) and (p not in paths or p in shareable), "changed")
                paths.add(p)
        manager._space([], [(manager._target(p), hashes[p]) for p in paths])
        for key in repos:
            match = fresh["matches"][key]
            owned = {p:hashes[p] for p in match["files"]}
            size = 0
            for p, digest in owned.items():
                source = manager._target(p)
                size += _stamp(source)[2]
                manager._stash(source, digest)
            item = dict(version=match["tag"], signature=None, method=None, configs=[],
                        owned=owned, adopted=True, rules=match["rules"])
            state["installed"][key] = item
            state["backups"].setdefault(key, []).append(
                dict(prior=item, files=[[p,h,h] for p,h in owned.items()], bytes=size, at=int(time.time()),
                     repo=key, operation=uuid.uuid4().hex, adoption=True))
        for key in repos:
            manager._verify_item(state["installed"][key])
            if autonomous and (pair := fresh.get("_paired73", {}).get(key)):
                _check(pair == report.get("_paired73", {}).get(key)
                       and all(engine._current(manager._target(p)) == digest for p, digest in pair.items()),
                       "changed", "La bibliothèque ou ses réglages ont changé pendant le rattachement.")
        manager._closed()
        manager._save(state)
        return {key:manager.status(key) for key in repos}
