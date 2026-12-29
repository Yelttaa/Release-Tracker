"""Dossiers permanents indépendants. Ni installation dans un navigateur, ni lancement."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re

import modengine72 as engine
from modengine72 import _check, _current, _disjoint, _hash, _key, _rel, _repo, _safe, _stamp


def _unique(items):
    if len(dict(items)) != len(items):
        raise ValueError("Clé en double.")
    return dict(items)


def _list(obj, name):
    value = obj.get(name, [])
    _check(isinstance(value, list) and len(value) <= 2000, "integrity", "Liste du manifeste invalide.")
    return value


def _values(obj, name):
    values = _list(obj, name)
    _check(all(isinstance(v, str) and 0 < len(v) <= 2048 and v.isprintable() for v in values),
           "integrity", "Permission ou domaine invalide.")
    return set(values)


def _manifest(path):
    before = _stamp(path)
    _check(before[2] <= 1024**2, "integrity", "Manifeste trop volumineux.")
    try:
        with path.open("rb") as stream:
            _check(os.path.samestat(path.lstat(), os.fstat(stream.fileno())))
            raw = stream.read(before[2] + 1)
        obj = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique)
    except (ValueError, RecursionError) as error:
        raise engine.Blocked("integrity", "Manifeste d’extension illisible.") from error
    _check(_stamp(path) == before and isinstance(obj, dict) and obj.get("manifest_version") in (2, 3)
           and isinstance(obj.get("name"), str) and 0 < len(obj["name"]) <= 255
           and isinstance(obj.get("version"), str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.+-]{0,89}", obj["version"]),
           "integrity", "Nom, version ou format du manifeste invalide.")
    permissions, optional, hosts, optional_hosts = set(), set(), set(), set()
    for key, perms, domains in (("permissions", permissions, hosts),
                                ("optional_permissions", optional, optional_hosts)):
        for value in _values(obj, key):
            (domains if "://" in value or value == "<all_urls>" else perms).add(value)
    hosts.update(_values(obj, "host_permissions"))
    optional_hosts.update(_values(obj, "optional_host_permissions"))
    for key in ("content_scripts", "web_accessible_resources"):
        for entry in _list(obj, key):
            if key == "web_accessible_resources" and isinstance(entry, str):
                continue  # Manifeste v2.
            _check(isinstance(entry, dict), "integrity", "Règles de domaine invalides.")
            hosts.update(_values(entry, "matches"))
    external = obj.get("externally_connectable", {})
    _check(isinstance(external, dict), "integrity", "Accès externe invalide.")
    hosts.update(_values(external, "matches"))
    _check(sum(map(len, (permissions, optional, hosts, optional_hosts))) <= 3000,
           "integrity", "Liste de permissions trop volumineuse.")
    return dict(version=obj["version"], name=obj["name"], manifestVersion=obj["manifest_version"],
                permissions=sorted(permissions), hosts=sorted(hosts), optional=sorted(optional),
                optionalHosts=sorted(optional_hosts), identifier=_hash([obj.get("key"),
                obj.get("browser_specific_settings"), obj.get("applications")]))


def inspect(source):
    """Localiser l'unique extension d'un dossier extrait sans sélectionner de variante."""
    root = _safe(source)
    _check(root.is_dir(), "source", "Choisis le dossier de l’extension décompressée.")
    if _safe(root / "manifest.json").is_file():
        return dict(root=str(root), **_manifest(root / "manifest.json"))
    records, _, _ = engine._scan(root)
    manifest = _find_manifest(root, records)
    return dict(root=str(manifest.parent), **_manifest(manifest))


def _find_manifest(source, records):
    found = [k for k in records if Path(k).name.casefold() == "manifest.json"]
    _check(len(found) == 1, "source", "Choisis exactement une variante avec son propre manifest.json.")
    return _safe(source / found[0])


def _folder(path, forbidden):
    target = _safe(path)
    _rel(target.name)
    _check(target != Path.home() and not Path.home().is_relative_to(target)
           and (not target.exists() or target.is_dir()), "path", "Choisis un dossier permanent dédié.")
    deny = [Path(p) for p in forbidden if p]
    deny += [Path(os.environ[k]) for k in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData")
             if os.environ.get(k)]
    deny += [engine.windows.HERE, engine.windows.ROOT]
    for protected in deny:
        _disjoint(target, _safe(protected))
    for folder in (target, *target.parents):
        if folder in (folder.parent, Path.home()):
            break
        _check(folder.name.casefold() not in ("user data", "profiles", "browserextensions") and
               not any((folder / f).exists() for f in ("Local State", "extensions.json", "Secure Preferences", "cookies.sqlite")),
               "path", "Les profils de navigateur restent hors de portée.")
        _check(not any((folder / "bin").glob("*-bundle.json")), "path",
               "Dossier de jeu interdit pour une installation indépendante.")
    return target


def _personal(name):
    if _key(name) == "manifest.json":
        return False
    if _key(name).startswith("_locales/") and Path(name).name.casefold() == "messages.json":
        return False
    return bool(engine.personal_role(name))


class _Permanent(engine.Manager):
    """Le répertoire explicitement sélectionné est la seule cible autorisée."""
    def __init__(self, path, storage):
        super().__init__(path, storage, game_open=lambda: False)

    def _target(self, rel):
        _check(self._identity() == self.identity, "changed", "Le dossier permanent a changé.")
        return _safe(self.root / _rel(rel))

    @staticmethod
    def _personal(rel):
        return _personal(rel)


def _difference(old, new):
    def compare(field, optional):
        previous, current = set(old.get(field, [])), set(new.get(field, []))
        was, requested = set(old.get(optional, [])), set(new.get(optional, []))
        # Le passage d'une permission facultative à obligatoire est une élévation.
        return sorted((current - previous) | (requested - was - previous)), sorted((was | previous) - current - requested)
    ap, rp = compare("permissions", "optional")
    ah, rh = compare("hosts", "optionalHosts")
    return dict(addedPermissions=ap, removedPermissions=rp, addedHosts=ah, removedHosts=rh)


def plan(repo, tag, source, proof, destination, storage, *, forbidden=(), kind="extension", previous=None):
    """Plan local sans création du dossier. Une signature ne vaut que pour cette copie."""
    repo = _repo(repo)
    _check(kind in ("extension", "software"), "unsupported", "Type de projet non pris en charge.")
    _check(isinstance(tag, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.+-]{0,89}", tag),
           "version", "Version incorrecte.")
    storage, source = _safe(storage), _safe(source)
    forbidden = [str(p) for p in forbidden if p]
    target = _folder(destination, [*forbidden, source, storage])
    _disjoint(source, storage)
    records, _, actual = engine._scan(source, proof=proof)
    _check(isinstance(proof, dict) or actual == proof, "integrity", "Le téléchargement a changé.")
    root = source
    old, new = {}, {}
    prior = None
    conflict = []
    if kind == "extension":
        manifest = _find_manifest(source, records)
        root = manifest.parent
        new = _manifest(manifest)
        _check(new["version"].casefold().removeprefix("v") == tag.casefold().removeprefix("v"),
               "version", "La version du manifeste ne correspond pas à la publication.")
        if _safe(target / "manifest.json").exists():
            old = _manifest(target / "manifest.json")
        elif previous:
            prior = _folder(previous, [*forbidden, source, target, storage])
            old = _manifest(prior / "manifest.json")
        if old and old["identifier"] != new["identifier"]:
            conflict.append("Identité déclarée de l’extension différente. Vérifie le paquet.")
    manager = _Permanent(target, storage) if target.exists() else None
    state = manager._load() if manager else {"installed": {}}
    existing = state["installed"].get(repo)
    if any(key != repo for key in state["installed"]):
        conflict.append("Cette destination est déjà associée à un autre dépôt.")
    if existing and existing.get("kind") != kind:
        conflict.append("Le type de cette installation a changé.")
    owned = (existing or {}).get("owned", {})
    changes, names = [], set()
    for source_name, (digest, size) in sorted(records.items()):
        src = _safe(source / source_name) if source.is_dir() else source
        if not src.is_relative_to(root):
            continue
        rel = _rel(src.relative_to(root).as_posix()) if source.is_dir() else source.name
        _check(_key(rel) not in names, "conflict", "Plusieurs fichiers visent la même destination.")
        names.add(_key(rel))
        path = _safe(target / rel)
        before = _current(path)
        if Path(rel).suffix.casefold() in engine.ARCHIVE or (
                kind == "extension" and Path(rel).suffix.casefold() in engine.SCRIPT - {".js"}):
            action = "conflict"
            conflict.append(rel + " · fichier annexe non autorisé dans cette copie.")
        elif before and _personal(rel):
            action = "keep"
        elif rel in owned and owned[rel] != before:
            action = "conflict"
            conflict.append(rel + " · composant absent ou modifié localement.")
        elif before and rel not in owned:
            # Même contenu ne signifie pas que cette installation possède le fichier.
            # Le revendiquer ici permettrait à une mise à jour ultérieure de le retirer.
            action = "conflict"
            conflict.append(rel + " · origine inconnue. Préfère une migration dans un dossier vide.")
        elif before == digest:
            action = "same"
        else:
            action = "replace" if before else "copy"
        changes.append(dict(source=source_name, destination=rel, sha256=digest, before=before, action=action, size=size))
    for rel, digest in owned.items():
        if _key(rel) in names or _personal(rel):
            continue
        before = _current(_safe(target / rel))
        if before != digest:
            conflict.append(rel + " · ancien composant modifié, retrait bloqué.")
        changes.append(dict(source=None, destination=rel, sha256=None, before=before, action="remove", size=0))
    request = dict(repo=repo, tag=tag, source=str(source), destination=str(target), storage=str(storage),
                   forbidden=forbidden, proof=proof, kind=kind, previous=str(prior) if prior else None)
    info = dict(repo=repo, tag=tag, kind=kind, version=new.get("version", tag),
                currentVersion=old.get("version", (existing or {}).get("version")), destination=str(target),
                sourceRoot=str(root), migrateFrom=str(prior) if prior else None, requiresApproval=True,
                files=changes, conflicts=conflict, ready=not conflict, _request=request, proof=actual,
                bytes=sum(f["size"] for f in changes if f["action"] in ("copy", "replace")),
                reload=kind == "extension", **_difference(old, new))
    # Un lot multifichier est réassemblé dans un dossier de travail aléatoire.
    # L'autorisation porte sur les empreintes, la racine et les décisions exactes.
    public_plan = {k:v for k,v in info.items() if k not in ("_request", "sourceRoot")}
    info["signature"] = _hash([manager.identity if manager else None, str(storage), public_plan])
    return info


def _status(manager, repo):
    result = manager.status(repo)
    kind = manager._load()["installed"][repo]["kind"]
    result.update(reload=kind == "extension", kind=kind, destination=str(manager.root))
    return result


def install(item, *, approved):
    _check(isinstance(approved, str) and approved == item.get("signature"),
           "unapproved", "Valide cette copie sur le PC.")
    fresh = plan(**item["_request"])
    _check(fresh == item, "changed", "Les fichiers ou les permissions ont changé.")
    _check(not fresh["conflicts"], "conflict", "Résous les conflits avant de poursuivre.")
    req = fresh["_request"]
    target, source = _safe(req["destination"]), _safe(req["source"])
    created = not target.exists()
    if created:
        if target.parent.parent != target.parent:
            engine._mkdir(target.parent)
        _safe(target).mkdir(exist_ok=False)
    manager = _Permanent(target, _safe(req["storage"]))
    repo = fresh["repo"]
    with manager._lock():
        # Le dossier nouvellement créé apporte une nouvelle identité à vérifier.
        current = plan(**req)
        _check(not current["conflicts"] and all(v == fresh[k] for k, v in current.items()
                                                if k != "signature" or not created),
               "changed", "Le dossier de destination a changé.")
        state = manager._load()
        owned, steps = {}, []
        for f in fresh["files"]:
            dest, digest = f["destination"], f["sha256"]
            if f["action"] == "keep":
                continue
            if digest:
                owned[dest] = digest
            if f["action"] == "same":
                continue
            src = (_safe(source / f["source"]) if source.is_dir() else source) if digest else None
            steps.append((dest, f["before"], digest, src))
        _check(owned, "source", "Aucun composant à installer.")
        new = dict(version=fresh["tag"], signature=approved, kind=fresh["kind"], configs=[], owned=owned)
        # Un logiciel peut publier les mêmes octets sous deux étiquettes.
        # La confirmation porte aussi sur le tag, sans réécrire le composant.
        if steps or state["installed"].get(repo, {}).get("version") != fresh["tag"]:
            manager._commit(state, repo, new, steps, [])
        return _status(manager, repo)


def _existing(repo, destination, storage, forbidden):
    repo = _repo(repo)
    target = _folder(destination, [*forbidden, storage])
    manager = _Permanent(target, _safe(storage))
    manager.recover()
    _check(repo in manager._load()["installed"], "missing", "Aucune installation gérée à cet emplacement.")
    return manager, repo


def restore(repo, destination, storage, *, forbidden=()):
    manager, repo = _existing(repo, destination, storage, forbidden)
    manager.restore(repo)
    return _status(manager, repo)


def verify(repo, destination, storage, *, forbidden=()):
    manager, repo = _existing(repo, destination, storage, forbidden)
    return _status(manager, repo)


def recover(destination, storage, *, forbidden=()):
    target = _folder(destination, [*forbidden, storage])
    return _Permanent(target, _safe(storage)).recover()
