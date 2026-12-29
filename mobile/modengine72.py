"""Copie locale 7.2. Les documents et les réglages distants ne sont jamais des autorisations.

Un plan et ses chemins restent exclusivement sur le PC. Seul le code Windows
fournit les racines, destinations permises et empreintes d'approbation locales.
Le journal précède la première écriture dans la cible. Une seule écriture
atomique de l'inventaire valide l'ensemble de la transaction.
"""
from __future__ import annotations

import configparser
from contextlib import contextmanager
from copy import deepcopy
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
import unicodedata
import uuid

import windows

az = windows.archive
DEFAULTS = ("mods", "bin/plugins", "bin/scripts")
COMPONENTS = {".asi", ".dll", ".luau", ".lua", ".pak"}
CONFIG = {".ini", ".json", ".xml", ".cfg", ".toml"}
ARCHIVE = {".zip", ".rar", ".7z"}
SCRIPT = {".cmd", ".bat", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf",
          ".exe", ".msi", ".com", ".hta", ".lnk", ".reg", ".url", ".scr", ".cpl",
          ".pif", ".scf", ".msp", ".py", ".pyw", ".sh", ".jar"}
SHA = re.compile("[0-9a-f]{64}")
MAX_CONFIG = 512 * 1024
PLAYER_DATA = re.compile(
    r"(?i)(?:^|[/._ -])(?:saves?|sauvegardes?|progress(?:ion)?|players?|profiles?|profils?|"
    r"presets?|preferences?|choix|choices?|names?|users?|userdata|outfits?|tenues?|captures?|"
    r"savegames?|savedgames?|savefiles?|playerdata|userprofiles?|checkpoints?|personnages?|"
    r"screenshots?|photos?|settings|réglages?|options?|personal|personnel|custom)(?:$|[/._ -])")


def personal_role(name):
    """Les ressources statiques d'un paquet ne rendent pas les données locales remplaçables."""
    path = Path(name)
    suffix = path.suffix.casefold()
    if any(p.casefold().endswith(".data") for p in path.parts) or suffix in {
        ".data", ".save", ".sav", ".db", ".sqlite", ".sqlite3", ".bak", ".log", ".state",
        ".db-wal", ".db-shm", ".sqlite-wal", ".sqlite-shm", ".sqlite3-wal", ".sqlite3-shm", ".savegame"
    }:
        return "progress"
    if suffix in CONFIG or suffix in {".txt", ".conf", ".yml", ".yaml", ".properties", ".prefs", ".config"}:
        return "configuration"
    if suffix in {".lua", ".luau"} and re.search(
            r"(?i)(?:^|[/._ -])(?:configs?|configuration|cfg|paramètres?)(?:$|[/._ -])", path.as_posix()):
        return "configuration"
    if suffix not in {".asi", ".dll", ".js", ".exe"} and PLAYER_DATA.search(path.as_posix()):
        return "personal"
    return None


class Blocked(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _check(ok, code="path", message="Chemin ou fichier non autorisé."):
    if not ok:
        raise Blocked(code, message)


def _key(value):
    return unicodedata.normalize("NFC", value).casefold()


def _rel(value, *, dot=False):
    _check(isinstance(value, str))
    if dot and value == ".":
        return "."
    parts = value.replace("\\", "/").split("/")
    _check(len(parts) <= 34)
    for part in parts:
        _check(part not in ("", ".", "..") and not re.search(r"~\d+(?:\.|$)", part))
        try:
            az.component(part)
        except az.Unsafe as error:
            raise Blocked("path", "Nom non autorisé sous Windows.") from error
    return "/".join(parts)


def _safe(value):
    path = Path(value)
    _check(path.is_absolute() and ".." not in path.parts and not path.drive.startswith("\\\\"))
    if os.name == "nt":
        _check(all(":" not in part and not part.endswith((".", " ")) for part in path.parts[1:]))
    try:
        return az.safe_path(path)
    except (OSError, ValueError, RuntimeError) as error:
        raise Blocked("path", "Lien, jonction ou redirection refusés.") from error


def _disjoint(a, b):
    _check(not (a.is_relative_to(b) or b.is_relative_to(a)),
           "path", "Sépare les téléchargements, les sauvegardes et la racine d’installation.")


def _stamp(path):
    try:
        stamp = az.stamp(_safe(path))
    except az.Unsafe as error:
        raise Blocked("path", "Lien physique ou fichier spécial refusé.") from error
    _check(stamp[2] <= az.LIMIT, "size", "Fichier trop volumineux.")
    return stamp


def _digest(path):
    first = _stamp(path)
    with path.open("rb") as stream:
        _check(os.path.samestat(path.lstat(), os.fstat(stream.fileno())))
        value = hashlib.file_digest(stream, "sha256").hexdigest()
    _check(_stamp(path) == first, "changed", "Fichier modifié pendant la lecture.")
    return value


def _current(path):
    return _digest(path) if _safe(path).exists() else None


def _json(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), sort_keys=True,
                      allow_nan=False).encode("ascii")


def _hash(value):
    return hashlib.sha256(_json(value)).hexdigest()


def _mkdir(path):
    path = _safe(path)
    if not path.exists():
        if not path.parent.exists():
            _mkdir(path.parent)
        _safe(path).mkdir()
    _check(_safe(path).is_dir())


def _copy(src, target, digest):
    first = _stamp(src)
    _check(not _safe(target).exists())
    created = None
    try:
        with src.open("rb") as reader, _safe(target).open("xb") as writer:
            created = os.fstat(writer.fileno())
            _check(os.path.samestat(src.lstat(), os.fstat(reader.fileno())))
            shutil.copyfileobj(reader, writer, az.BLOCK)
            writer.flush()
            os.fsync(writer.fileno())
        _check(_stamp(src) == first and _digest(target) == digest, "integrity",
               "Empreinte de la copie incorrecte.")
    except Exception:
        if created and _safe(target).exists() and os.path.samestat(target.lstat(), created):
            _stamp(target)
            _safe(target).unlink()
        raise


def _repo(name):
    _check(isinstance(name, str) and windows.IDENT.fullmatch(name.lower()), "repo", "Dépôt incorrect.")
    return name.lower()


def _scan(source, *, proof=None):
    """Un manifeste sélectif ne donne accès qu'aux fichiers vérifiés de la sélection."""
    records, directories, seen = {}, [], set()
    total = 0

    def add(path, rel):
        nonlocal total
        _check(len(records) < az.COUNT, "size", "Trop de fichiers.")
        size = _stamp(path)[2]
        total += size
        _check(total <= az.LIMIT, "size", "Volume des fichiers excessif.")
        records[rel] = (_digest(path), size)

    if isinstance(proof, dict):
        _check(source.is_dir() and 0 < len(proof) <= az.COUNT,
               "integrity", "Manifeste de sélection invalide.")
        for name, expected in proof.items():
            rel = _rel(name)
            _check(name == rel and _key(rel) not in seen and isinstance(expected, str) and SHA.fullmatch(expected),
                   "integrity", "Entrée du manifeste incorrecte.")
            seen.add(_key(rel))
            add(_safe(source / rel), rel)
            _check(records[rel][0] == expected, "integrity", "Fichier de la sélection modifié.")
        directories = sorted({p.as_posix() for rel in records for p in Path(rel).parents
                              if p.as_posix() != "."})
        entries = [(name, value[0]) for name, value in records.items()]
        return records, directories, az.manifest(entries + [(name + "/", "") for name in directories])
    if source.is_file():
        add(source, _rel(source.name))
        return records, directories, records[source.name][0]

    def failed(error):
        raise error

    _check(source.is_dir(), "source", "Dossier de téléchargement introuvable.")
    for base, folders, files in os.walk(source, onerror=failed):
        for name in sorted(folders + files):
            path = _safe(Path(base) / name)
            rel = _rel(path.relative_to(source).as_posix())
            _check(len(seen) < az.COUNT * 3 and _key(rel) not in seen,
                   "conflict", "Chemins en double ou arborescence excessive.")
            seen.add(_key(rel))
            if path.is_dir():
                directories.append(rel)
            else:
                add(path, rel)
    _check(records, "source", "Répertoire de téléchargement vide.")
    entries = [(name, value[0]) for name, value in records.items()]
    return records, sorted(directories), az.manifest(entries + [(name + "/", "") for name in directories])


def _under(child, location):
    return location == "." or child == location or child.startswith(location + "/")


def _documentation(name):
    leaf = Path(name).name.lower()
    return (leaf.endswith((".md", ".rst", ".pdf")) or
            bool(re.fullmatch(r"(readme|license|licence|install|changelog|lisez[-_ ]?moi)([._ -].*)?", leaf))
            and Path(leaf).suffix in ("", ".txt", ".html"))


def suggest_rules(source, destination="mods"):
    """Suggestions uniquement. Un dossier inconnu est toujours conservé."""
    records, _, _ = _scan(_safe(source))
    files = [p for p in records if not _documentation(p)]
    options = []
    for path in sorted(files):
        if any(_under(path, rule["source"]) for rule in options):
            continue
        chunks = path.split("/")
        for start in range(min(2, len(chunks)-1)):
            part = _key(chunks[start])
            length = 2 if part == "bin" and start + 2 < len(chunks) else 1
            prefix = "/".join(chunks[:start + length])
            key = _key("/".join(chunks[start:start+length]))
            dest = {"plugins":"bin/plugins", "scripts":"bin/scripts"}.get(key, key)
            if dest in DEFAULTS:
                options.append({"source": prefix, "destination": dest})
                break
    return options or [{"source": ".", "destination": _rel(destination)}]


def _config_proposal(path, new):
    # Aucun contenu ni valeur ne sort de la comparaison. L'intégralité du
    # modèle proposé reste disponible dans la sauvegarde locale.
    result = {"options": [], "merge": False}
    if max(_stamp(path)[2], _stamp(new)[2]) > MAX_CONFIG:
        return result

    def options(file):
        raw = file.read_text("utf-8-sig")
        suffix = path.suffix.casefold()
        if suffix == ".json":
            def unique(pairs):
                if len(dict(pairs)) != len(pairs):
                    raise ValueError()
                return dict(pairs)
            obj = json.loads(raw, object_pairs_hook=unique)
            if isinstance(obj, dict) and all(not isinstance(v, (list, dict)) for v in obj.values()):
                return set(obj)
        elif suffix in {".ini", ".cfg"}:
            parser = configparser.ConfigParser(interpolation=None)
            parser.read_string(raw)
            return {f"{s}.{k}" for s in parser.sections() for k in parser[s]}
        elif suffix == ".toml":
            import tomllib
            return set(tomllib.loads(raw))
        elif suffix == ".xml" and "<!" not in raw:
            from xml.etree import ElementTree
            return {node.tag for node in ElementTree.fromstring(raw)}
        return None

    try:
        previous, candidate = options(path), options(new)
        if previous is not None and candidate is not None:
            result["options"] = sorted(candidate - previous)
            result["merge"] = (bool(result["options"]) and previous <= candidate
                               and path.suffix.casefold() == ".json")
    except (ValueError, SyntaxError, configparser.Error, RecursionError):
        pass
    return result


def game_running(root, game=None):
    """Repère les processus de la racine ou du jeu associé sans ouvrir leur contenu."""
    if game is not None:
        game=_safe(game)
        _check(game.is_file() and game.suffix.lower()==".exe","game","Jeu associé introuvable.")
    if os.name != "nt":
        raise Blocked("game", "Vérification des processus indisponible.")
    from ctypes import wintypes as w
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    enum = ctypes.WinDLL("psapi").EnumProcesses
    enum.argtypes = [ctypes.POINTER(w.DWORD), w.DWORD, ctypes.POINTER(w.DWORD)]
    kernel.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    kernel.OpenProcess.restype = w.HANDLE
    kernel.CloseHandle.argtypes = [w.HANDLE]
    query = kernel.QueryFullProcessImageNameW
    query.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
    pids = (w.DWORD * 32768)()
    used = w.DWORD()
    _check(enum(pids, ctypes.sizeof(pids), ctypes.byref(used)) and used.value < ctypes.sizeof(pids),
           "game", "Liste des processus indisponible.")
    for pid in pids[:used.value // ctypes.sizeof(w.DWORD)]:
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            continue
        try:
            image = ctypes.create_unicode_buffer(32768)
            size = w.DWORD(len(image))
            if query(handle, 0, image, ctypes.byref(size)):
                path=Path(image.value)
                if path.is_relative_to(root) or path==game:return True
        finally:
            kernel.CloseHandle(handle)
    return False


class Manager:
    def __init__(self, root, storage, *, allowed=DEFAULTS, game_open=None, game_files=(), keep=3):
        self.root, self.storage = _safe(root), _safe(storage)
        _disjoint(self.root, self.storage)
        _check(self.root.is_dir() and (not self.storage.exists() or self.storage.is_dir()))
        _check(not isinstance(allowed, str) and not isinstance(game_files, str), "settings",
               "Les destinations autorisées doivent être validées sur ce PC.")
        self.allowed = tuple(sorted({_rel(name) for name in allowed}))
        _check(self.allowed and type(keep) is int and 1 <= keep <= 100, "settings",
               "Destination ou nombre de sauvegardes incorrect.")
        self.keep = keep
        self.game_files = {_key(_rel(name)) for name in game_files}
        self.game_open = game_open if game_open is not None else lambda: game_running(self.root)
        self.identity = self._identity()
        self.home = _safe(self.storage / self.identity)
        self.db = self.home / "inventory.json"

    def _identity(self):
        info = _safe(self.root).stat()
        return _hash([_key(str(self.root)), info.st_dev, info.st_ino])

    def _target(self, rel):
        name = _rel(rel)
        _check(any(Path(name).is_relative_to(place) for place in self.allowed),
               "path", "Cette destination doit être autorisée sur Windows.")
        _check(self.identity == self._identity(), "changed", "La racine sélectionnée a changé.")
        return _safe(self.root / name)

    def _closed(self):
        _check(self.game_open() is False, "game", "Installation différée, jeu ouvert ou état inconnu.")

    @staticmethod
    def _personal(rel):
        return bool(personal_role(rel))

    def _personal_paths(self, item):
        """Une règle peut aplatir config/ et faire disparaître le seul indice du rôle."""
        paths = {rel for rel in item.get("owned", {}) if self._personal(rel)}
        paths.update(item.get("personalPaths", ()))
        for src, dest in (item.get("method") or {}).get("destinations", ()):
            if self._personal(src):
                paths.add(dest)
        return paths

    def _retain_personal(self, previous, new):
        # Un modèle conservé peut disparaître des règles de la version suivante.
        extra = (self._personal_paths(previous) & new["owned"].keys()) - self._personal_paths(new)
        if extra:
            new["personalPaths"] = sorted(extra)

    @contextmanager
    def _lock(self):
        _mkdir(self.home)
        path = _safe(self.home / "operation.lock")
        if path.exists():
            _stamp(path)
        with path.open("a+b") as f:
            _stamp(path)
            f.seek(0)
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise Blocked("busy", "Une installation est déjà en cours.") from exc
            yield

    def _load(self, *, recovery=False):
        if not _safe(self.db).exists():
            return {"root": self.identity, "installed": {}, "backups": {}}
        _check(_stamp(self.db)[2] < 64 * 1024**2, "integrity", "Inventaire trop volumineux.")
        try:
            entry = json.loads(self.db.read_bytes())
            state = entry["state"]
            _check(entry["sha256"] == _hash(state) and state["root"] == self.identity,
                   "integrity", "Inventaire local altéré.")
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise Blocked("integrity", "Inventaire local endommagé.") from exc
        _check(recovery or not state.get("pending"), "pending", "Récupération requise avant toute installation.")
        return state

    def _save(self, state):
        data = _json({"state": state, "sha256": _hash(state)})
        _check(len(data) < 64 * 1024**2, "size", "Inventaire trop volumineux.")
        tmp = _safe(self.home / (uuid.uuid4().hex + ".tmp"))
        with tmp.open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if _safe(self.db).exists():
            _stamp(self.db)
        os.replace(_safe(tmp), _safe(self.db))

    def status(self, repo):
        key = _repo(repo)
        state = self._load()
        item = state["installed"].get(key, {})
        receipts = state["backups"].get(key, [])
        owned = item.get("owned", {})
        personal = self._personal_paths(item)
        matched = False
        verified = True
        size = 0
        for rel, expected in owned.items():
            dest = self._target(rel)
            actual = _current(dest)
            matched |= actual == expected
            if actual != expected and not (actual and rel in personal):
                verified = False
            else:
                size += _stamp(dest)[2]
        blobs = {c["sha256"] for c in item.get("configs", [])}
        blobs.update(item.get("protected73", {}).values())
        for record in receipts:
            blobs.update(before for _, before, _ in record["files"] if before)
            blobs.update(digest for _, digest in record.get("preserved", []))
            blobs.update(c["sha256"] for c in record["prior"].get("configs", []))
            blobs.update(record["prior"].get("protected73", {}).values())
        allocated = sum(_stamp(self._blob(d))[2] for d in blobs if self._blob(d).exists())
        return dict(version=item.get("version"), verified=verified and matched, files=len(owned), bytes=size,
                    backups=len(receipts), previous=receipts[-1]["prior"]["version"] if receipts else None,
                    signature=item.get("signature"), backupBytes=allocated,
                    configs=item.get("configs", []))

    def verify(self, repo):
        return self.status(repo)

    def _other_locations(self, files):
        """Les homonymes signalent un doute, jamais une preuve d'appartenance."""
        wanted = {}
        for item in files:
            path = Path(item["destination"])
            if (item["source"] and item["action"] != "keep" and path.suffix.casefold() in COMPONENTS
                    and not self._personal(path) and not self._personal(item["source"])):
                wanted.setdefault(_key(path.name), set()).add(_key(path.as_posix()))
        if not wanted:
            return []
        candidates = set()
        # Seuls les emplacements de modules autorisés sont parcourus. Pas de
        # lecture du contenu, de suivi des jonctions ni de scan de la racine.
        bases = []
        for rel in sorted(self.allowed, key=lambda x: (len(Path(x).parts), x)):
            path = self.root / rel
            if not any(path.is_relative_to(base) for base in bases):
                bases.append(path)
        visited = 0
        pending = list(bases)
        while pending:
            folder = pending.pop()
            try:
                if not _safe(folder).is_dir():
                    continue
                with os.scandir(folder) as entries:
                    for entry in entries:
                        visited += 1
                        if visited > 100000:
                            return ["Inventaire des emplacements incomplet."]
                        path = Path(entry.path)
                        if entry.is_symlink() or entry.is_dir(follow_symlinks=False):
                            pending.append(_safe(path))
                        elif (expected := wanted.get(_key(entry.name))):
                            rel = _rel(path.relative_to(self.root).as_posix())
                            if _key(rel) not in expected:
                                candidates.add(rel)
                                if len(candidates) >= 50:
                                    return sorted(candidates)
            except (OSError, Blocked):
                return ["Un emplacement n’a pas pu être vérifié."]
        return sorted(candidates)

    def plan(self, repo, version, source, rules, *, proof=None, guide="", dependencies=(), keep_other=False,
             ignored_installers=()):
        """Aucune écriture ici. La signature approuve une méthode, jamais une commande."""
        key = _repo(repo)
        _check(type(keep_other) is bool, "rules", "Politique de conservation invalide.")
        _check(isinstance(version, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.+-]{0,89}", version),
               "version", "Version incorrecte.")
        base = _safe(source)
        _disjoint(base, self.root)
        _disjoint(base, self.storage)
        state = self._load()
        previous = state["installed"].get(key, {})
        manifest, folders, actual = _scan(base, proof=proof)
        _check(isinstance(proof, dict) or proof is None or actual == proof, "integrity", "Le téléchargement a changé.")
        _check(isinstance(rules, (list, tuple)) and 0 < len(rules) <= az.COUNT,
               "rules", "Vérifie les règles de copie.")
        mappings, excluded = {}, set()
        directory_set = set(folders)
        for rule in rules:
            _check(isinstance(rule, dict) and set(rule) <= {"source", "destination", "exclude"},
                   "rules", "Règle de copie invalide.")
            src = _rel(rule.get("source", "."), dot=True)
            if rule.get("exclude") is True:
                excluded.add(src)
                continue
            dst = _rel(rule.get("destination"))
            _check(any(Path(dst).is_relative_to(place) for place in self.allowed),
                   "path", "Destination non autorisée.")
            _check(src == "." or src in manifest or src in directory_set,
                   "changed", "Source de la règle absente. Réexaminer la méthode.")
            mappings.setdefault(src, []).append(dst)
        _check(mappings, "rules", "Aucune règle de copie active.")
        _check(isinstance(ignored_installers,(list,tuple)) and all(
            name in excluded and name in manifest and name not in mappings and
            Path(name).suffix.casefold() in SCRIPT for name in ignored_installers),
            "rules", "L’installateur annexe doit être exclu de toute copie.")
        owners = {}
        for mod, item in state["installed"].items():
            for dest, sha in item["owned"].items():
                owners.setdefault(_key(dest), {})[mod] = (dest, sha)
        shared = set(state.get("shared", ()))
        proofs = state.get("sharedProof73", {})
        owned = previous.get("owned", {})
        personal = self._personal_paths(previous)
        targets = set()
        total = 0
        scripts, configs, files, conflicts, skipped = [], [], [], [], []
        for name, (digest, size) in sorted(manifest.items()):
            extension = Path(name).suffix.casefold()
            if extension in SCRIPT and name not in ignored_installers:
                scripts.append(name)
            parents = [name, *(p.as_posix() for p in Path(name).parents)]
            s = next((p for p in parents if p in mappings), None)
            if not s or excluded.intersection(parents) or _documentation(name):
                skipped.append(name)
                continue
            if extension in SCRIPT or extension in ARCHIVE:
                conflicts.append(f"{name} · intervention manuelle requise, aucune exécution.")
                continue
            if base.is_file():
                _check(extension in CONFIG | {".asi", ".dll", ".luau"} or extension == ".lua" and guide,
                       "source", "Format individuel non pris en charge ou guide requis.")
            src = base / name if base.is_dir() else base
            # Une correspondance explicite a priorité sur celle du dossier parent.
            for d in mappings[s]:
                _check(len(files) < az.COUNT, "size", "Trop de destinations.")
                total += size
                _check(total <= az.LIMIT, "size", "Volume des copies excessif.")
                suffix = name if s == "." else name[len(s)+1:] if s != name else Path(name).name
                rel = _rel(d + "/" + suffix)
                path = self._target(rel)
                token = _key(rel)
                _check(token not in targets and not any(_key(p.as_posix()) in targets
                                                        for p in Path(rel).parents),
                       "conflict", "Plusieurs fichiers visent la même destination.")
                targets.add(token)
                if path.exists() and not path.is_file():
                    raise Blocked("conflict", f"{rel} · un dossier occupe la destination.")
                _check(not any(p.exists() and not p.is_dir() for p in path.parents),
                       "conflict", f"{rel} · un fichier bloque la création du dossier.")
                was = _current(path)
                holders = owners.get(token, {})
                owner = key in holders
                common = token in shared or any(mod != key for mod in holders)
                reason = ""
                if token in self.game_files:
                    reason = "fichier du jeu protégé"
                elif common:
                    # Autoriser une référence supplémentaire, jamais une écriture.
                    # Une ancienne alerte de partage sans preuve reste bloquante.
                    if (extension == ".dll" and was == digest and not self._personal(rel)
                            and (token not in shared or proofs.get(token) == digest)
                            and all(v == (rel, digest) for v in holders.values())):
                        action = "same"
                    else:
                        reason = "composant partagé absent, modifié ou incompatible"
                elif owner and rel not in owned:
                    reason = "casse ou orthographe de la destination modifiée"
                elif was is not None and (rel in personal or self._personal(rel) or self._personal(name)):
                    action = "keep"
                    if was != digest and extension in CONFIG:
                        configs.append(dict(destination=rel, sha256=digest, **_config_proposal(path, src)))
                elif owner and was != owned[rel]:
                    reason = "fichier modifié ou retiré manuellement"
                elif was == digest and not owner:
                    action = "adopt"
                elif was and not owner:
                    reason = "fichier d’origine inconnue"
                else:
                    action = "same" if was == digest else "replace" if was else "copy"
                if reason:
                    conflicts.append(f"{rel} · {reason}. Choisir une autre destination ou exclure ce fichier.")
                    action = "conflict"
                files.append(dict(source=name, destination=rel, action=action, sha256=digest,
                                  before=was, size=size))
                if common:
                    files[-1]["shared"] = True
        # Une ancienne ressource n'est retirée qu'après nouvelle validation de la
        # structure et uniquement si le contenu correspond encore à notre inventaire.
        for rel, digest in owned.items():
            if _key(rel) in targets:
                continue
            if rel in personal:
                # L'absence d'un modèle dans la nouvelle archive ne retire pas la configuration du joueur.
                if keep_other:
                    was = _current(self._target(rel))
                    if was and _key(rel) not in self.game_files:
                        files.append(dict(source=None, destination=rel, action="keep", sha256=was, before=was, size=0))
                continue
            was = _current(self._target(rel))
            token = _key(rel)
            if token in shared or len(owners.get(token, {})) > 1:
                # Si une version retire sa référence, ne pas retirer la DLL
                # commune du disque ni toucher aux propriétaires restants.
                if not (was == digest and token not in self.game_files and rel.lower().endswith(".dll")
                        and all(v == (rel, digest) for v in owners[token].values())
                        and (token not in shared or proofs.get(token) == digest)):
                    conflicts.append(f"{rel} · composant partagé incompatible.")
                elif keep_other:
                    files.append(dict(source=None, destination=rel, action="same", sha256=digest,
                                      before=was, size=0, shared=True))
            elif was != digest or token in self.game_files:
                conflicts.append(f"{rel} · ancien fichier modifié ou protégé, retrait suspendu.")
            elif keep_other:
                files.append(dict(source=None, destination=rel, action="same", sha256=digest, before=was, size=0))
            else:
                files.append(dict(source=None, destination=rel, action="remove", sha256=None,
                                  before=was, size=0))
        _check(not any(_key(parent.as_posix()) in targets for f in files
                       for parent in Path(f["destination"]).parents),
               "conflict", "Un fichier occuperait un dossier de destination.")
        if not any(f["source"] for f in files):
            conflicts.append("Aucun fichier à installer avec ces règles.")
        if any(f.get("shared") for f in files) and not any(
                f["source"] and not f.get("shared") and f["action"] in ("copy", "replace", "same")
                and Path(f["destination"]).suffix.casefold() in COMPONENTS
                and not self._personal(f["destination"]) for f in files):
            conflicts.append("Un fichier d’un autre dépôt ne suffit pas à identifier ce mod.")
        method = {
            "instructions": _hash(guide), "dépendances": _hash(dependencies),
            "structure": sorted(manifest) + [name + "/" for name in folders],
            "scripts": {s: manifest[s][0] for s in scripts},
            "destinations": [[f["source"], f["destination"]] for f in files if f["source"]],
            "règles": _hash(rules)
        }
        if keep_other:
            method["conservation"] = sorted(f["destination"] for f in files if f["source"] is None)
        old = previous.get("method")
        changes = sorted(k for k in old.keys() | method.keys() if old.get(k) != method.get(k)) if old else []
        signature = _hash([self.identity, key, method])
        adoption = any(f["action"] == "adopt" for f in files)
        locations = self._other_locations(files)
        # Une autorisation de méthode seule ne prouve ni l’installation initiale,
        # ni la propriété de chaque composant à remplacer.
        replacement = bool(previous.get("version") and previous["version"] != version
                           and not (locations or conflicts or changes or adoption or scripts)
                           and any(f["action"] == "replace" and
                                   Path(f["destination"]).suffix.casefold() in COMPONENTS for f in files)
                           and all(f["action"] == "keep" or (
                               f["action"] in ("replace", "same")
                               and owned.get(f["destination"]) == f["before"]) for f in files))
        return dict(repo=key, version=version, files=files, scripts=scripts, skipped=skipped, configs=configs,
                    conflicts=conflicts, changes=changes, locations=locations, replacement=replacement,
                    ready=not conflicts and not changes and not adoption and not locations,
                    adoption=adoption,
                    signature=signature, method=method, previousMethod=old, proof=actual,
                    bytes=sum(f["size"] for f in files if f["action"] in ("copy", "replace")),
                    _request=dict(repo=key, version=version, source=str(base), rules=rules,
                                  proof=dict(proof) if isinstance(proof, dict) else proof,
                                  guide=guide, dependencies=dependencies, keep_other=keep_other,
                                  ignored_installers=tuple(ignored_installers)))

    def _blob(self, digest):
        _check(SHA.fullmatch(digest))
        return _safe(self.home / "objects" / digest)

    def _stash(self, source, digest):
        dest = self._blob(digest)
        if not dest.exists():
            _mkdir(dest.parent)
            tmp = _safe(dest.parent / (uuid.uuid4().hex + ".tmp"))
            _copy(source, tmp, digest)
            os.replace(_safe(tmp), self._blob(digest))
        _check(_digest(dest) == digest, "integrity", "Sauvegarde non conforme.")

    def template(self, repo, destination):
        """Chemin privé du modèle proposé, jamais de remplacement de la configuration."""
        for item in self._load()["installed"].get(_repo(repo), {}).get("configs", []):
            if item["destination"] == _rel(destination):
                path = self._blob(item["sha256"])
                _check(_current(path) == item["sha256"], "integrity", "Modèle incomplet.")
                return path
        raise Blocked("config", "Pas de configuration à comparer.")

    def merged_config(self, repo, destination):
        """Aperçu local, sans écriture. Seules les clés absentes du JSON plat sont ajoutées."""
        current = self._target(destination)
        candidate = self.template(repo, destination)
        if not _config_proposal(current, candidate)["merge"]:
            raise Blocked("config", "Comparer les deux fichiers manuellement.")
        personal = json.loads(current.read_text("utf-8-sig"))
        defaults = json.loads(candidate.read_text("utf-8-sig"))
        _check(all(type(value) is type(defaults[key]) for key, value in personal.items()),
               "config", "Le format d’une valeur a changé.")
        return json.dumps(defaults | personal, indent=2, ensure_ascii=False, allow_nan=False)

    def autonomous(self, plan, info):
        """Décision locale, pour ce seul transfert. Une proposition distante ne suffit jamais."""
        if not isinstance(plan,dict) or not isinstance(info,dict):
            return False
        request = plan.get("_request", {})
        update = info.get("update", {})
        if not (info.get("smartEligible") is True and info.get("kind")=="mod probable"
                and info.get("mode73","auto")=="auto"
                and "conflict" not in (info.get("play73"),info.get("compat73"),info.get("deps73"))
                and info.get("safe") is True and info.get("confidence")=="high"
                and info.get("complete") is True and not info.get("ignored")
                and not info.get("scripts") and not info.get("scriptAssets")
                and not info.get("dependencies") and not info.get("warnings")
                and update.get("kind") in {"merge","replace"}
                and update.get("blockAuto") is False and update.get("blockCopy") is False
                and not set(update.get("codes",()))-{"asi","replace","merge"}
                and request.get("proof") and request.get("guide")==info.get("guideHash")
                and not request.get("dependencies")
                and request.get("keep_other")==bool(update.get("asiOnly"))
                and request.get("rules")==info.get("proposedRules")
                and request.get("ignored_installers")==tuple(info.get("ignoredInstallers",()))
                and (not info.get("tag") or plan.get("version")==info["tag"])
                and plan.get("files") and plan.get("adoption") is False
                and all(plan.get(k)==[] for k in ("scripts","locations","conflicts"))):
            return False
        # Le plan est toujours reconstruit avec les empreintes des fichiers présents.
        # Les différences d'emballage sont admises, les suppressions ne le sont pas.
        import modguide72 as guide
        if not info.get("instructionHash") or guide.smart_hash(info)!=request["guide"]:
            return False
        excluded = {rule["source"] for rule in request["rules"] if rule.get("exclude")}
        if (excluded!=set(plan.get("skipped",())) or
                sorted(excluded | {f["source"] for f in plan["files"] if f["source"]})!=info.get("files")):
            return False
        primary = False
        for item in plan["files"]:
            destination = Path(item["destination"])
            source = item["source"]
            if (not any(destination.is_relative_to(base) for base in DEFAULTS)
                    or item["action"] not in {"copy","same","replace","keep"}):
                return False
            if not source:
                if not request["keep_other"] or item["action"] not in {"same","keep"}:
                    return False
                continue
            if destination.name!=Path(source).name:
                return False
            ext = destination.suffix.casefold()
            if (ext in SCRIPT | ARCHIVE or ext==".lua" and not info.get("luaConfirmed")
                    or ext not in COMPONENTS | CONFIG | {
                        ".txt",".cfg",".conf",".yaml",".yml",".properties",".jsonc",
                        ".png",".jpg",".jpeg",".dds",".bmp",".webp",".ttf",".otf",
                        ".wav",".ogg",".mp3",".dat",".bin",".ytd",".ydr",".ymap",".yft",".meta"}):
                return False
            if (personal_role(source)=="progress" or personal_role(destination)=="progress" or
                    item["action"]=="replace" and (self._personal(source) or self._personal(destination))):
                return False
            if shape := guide.classify(source):
                if _key(item["destination"])!=_key(guide.DEST[shape[0]]+"/"+shape[1]):
                    return False
            if item.get("shared") and (item["action"] != "same" or item["before"] != item["sha256"]):
                return False
            if ext in COMPONENTS and not item.get("shared") and not self._personal(source) and not self._personal(destination):
                primary = True
        return primary

    def rehearse(self, plan):
        """Essayer le plan et son retour arrière sur des copies indépendantes.

        Aucune autorisation n'est issue du résultat. Le moteur de copie ne reçoit
        que des chemins reconstruits sous la racine temporaire.
        """
        fresh = self.plan(**plan["_request"])
        _check(fresh == plan, "changed", "Le plan a changé avant l’essai.")
        _check(not (fresh["conflicts"] or fresh["adoption"] or fresh["locations"] or fresh["scripts"]),
               "conflict", "Le plan présente encore des conflits ou des ambiguïtés.")
        state = self._load()
        repo = fresh["repo"]
        previous = state["installed"].get(repo)
        paths = {f["destination"] for f in fresh["files"]} | set((previous or {}).get("owned", {}))
        before = {name: _current(self._target(name)) for name in sorted(paths)}
        expected = dict(before)
        for item in fresh["files"]:
            name = item["destination"]
            _check(before[name] == item["before"], "changed")
            if item["action"] != "keep":
                expected[name] = item["sha256"]
            if item.get("shared") or self._personal(name) and before[name]:
                _check(before[name] == expected[name], "conflict",
                       "Le plan modifierait un fichier personnel ou partagé.")
        request = fresh["_request"]
        base = _safe(request["source"])
        records, folders, proof = _scan(base, proof=request["proof"])
        _check(proof == fresh["proof"], "changed")
        # Aucune jonction ni lien physique. Les modèles antérieurs nécessaires
        # à la relecture de l'inventaire sont dupliqués eux aussi.
        models = {c["sha256"] for c in (previous or {}).get("configs", [])}
        models.update((previous or {}).get("protected73", {}).values())
        volume = sum(size for _, size in records.values())
        volume += sum(_stamp(self._target(name))[2] for name, digest in before.items() if digest)
        volume += sum(_stamp(self._blob(d))[2] for d in models)
        parent = _safe(Path(tempfile.gettempdir()))
        _check(not any(parent.is_relative_to(p) for p in (self.root, self.storage, base)))
        _check(shutil.disk_usage(parent).free >= volume + az.RESERVE, "space",
               "Espace insuffisant pour l’essai d’installation.")
        with tempfile.TemporaryDirectory(prefix="rt-check-", dir=parent) as work:
            isolated = _safe(work)
            for path in (self.root, self.storage, base):
                _disjoint(isolated, path)
            game, payload = isolated / "target", isolated / "package"
            _mkdir(game)
            _mkdir(payload)
            trial = Manager(game, isolated / "receipts", allowed=self.allowed, game_open=lambda: False,
                            game_files=self.game_files, keep=self.keep)
            for directory in folders:
                _mkdir(payload / directory)
            for name, (digest, _) in records.items():
                _copy(_safe(base / name) if base.is_dir() else base, payload / name, digest)
            for name, digest in before.items():
                if digest:
                    dest = trial._target(name)
                    _mkdir(dest.parent)
                    _copy(self._target(name), dest, digest)
            _mkdir(trial.home)
            for digest in models:
                trial._stash(self._blob(digest), digest)
            # Ne réutiliser ni le magasin d'objets ni les sauvegardes réelles.
            seed = dict(root=trial.identity, installed=deepcopy(state["installed"]), backups={},
                        shared=state.get("shared", []), sharedProof73=state.get("sharedProof73", {}))
            trial._save(seed)
            source = payload if base.is_dir() else payload / base.name
            test = trial.plan(**dict(request, source=str(source)))
            for key, value in fresh.items():
                if key not in ("signature", "_request"):
                    _check(test[key] == value, "changed", "L’essai ne reproduit pas le plan initial.")

            def verify_tree(snapshot):
                actual = {}
                def failed(error):
                    raise error
                for directory, subdirs, names in os.walk(game, onerror=failed):
                    for child in subdirs:
                        _safe(Path(directory) / child)
                    for name in names:
                        path = _safe(Path(directory) / name)
                        actual[path.relative_to(game).as_posix()] = _digest(path)
                _check(actual == {p:h for p,h in snapshot.items() if h}, "integrity",
                       "Les fichiers contrôlés ne correspondent pas aux empreintes attendues.")

            verify_tree(before)
            result, receipt = trial._apply(test, capture=True, protect=True)
            _check(result["verified"] and result["version"] == fresh["version"] and receipt, "integrity",
                   "L’installation d’essai n’a pas pu être vérifiée.")
            verify_tree(expected)
            hashes = {b for _, b, _ in receipt["files"] if b}
            hashes.update(d for _, d in receipt["preserved"])
            for digest in hashes:
                _check(_current(trial._blob(digest)) == digest, "backup", "Sauvegarde d’essai incomplète.")
            if previous:
                restored = trial.restore(repo)
                _check(restored["verified"] and restored["version"] == previous["version"], "backup")
            else:
                # Sans version précédente, tester le vrai journal de reprise
                # d'une première installation interrompue après la dernière copie.
                trial._save(dict(seed, pending=receipt))
                _check(trial.recover(), "backup", "Le retour à l’état initial a échoué.")
            verify_tree(before)
            _check(trial._load()["installed"] == seed["installed"], "backup",
                   "L’inventaire d’origine n’a pas été restauré.")
        _check(state == self._load() and fresh == self.plan(**request)
               and all(_current(self._target(name)) == sha for name,sha in before.items()), "changed",
               "Les fichiers ou le plan ont changé pendant l’essai.")
        return dict(verified=True, backupVerified=True, restored=True, initial=previous is None,
                    files=len(fresh["files"]), bytes=fresh["bytes"], before=_hash(before), after=_hash(expected),
                    preserved=len(receipt["preserved"]), shared=sum(bool(f.get("shared")) for f in fresh["files"]))

    def install(self, plan, *, approved, autonomous=None, preflight=None):
        _check(isinstance(approved, str) and approved == plan.get("signature"),
               "changed", "La méthode doit être validée sur ce PC.")
        self._closed()
        with self._lock():
            # Le plan vient de l'interface et n'est jamais exécuté tel quel.
            fresh = self.plan(**plan["_request"])
            _check(fresh == plan, "changed", "Le plan a changé. Vérifie les fichiers à nouveau.")
            if autonomous is not None:
                _check(self.autonomous(fresh,autonomous), "unapproved",
                       "Les preuves actuelles ne permettent pas cette installation automatique.")
            _check(not fresh["conflicts"], "conflict", "Résous les conflits avant l’installation.")
            _check(not fresh["adoption"], "unapproved", "Analyse puis adopte les fichiers identiques sur ce PC.")
            report = None
            if autonomous is not None:
                report = self.rehearse(fresh)
                _check(all(report.get(k) is True for k in ("verified", "restored", "backupVerified")),
                       "backup", "Essai d’installation ou de restauration non confirmé.")
            if preflight is not None:
                _check(preflight() is True, "changed", "Les prérequis ou la sauvegarde ne sont plus confirmés.")
            if autonomous is not None or preflight is not None:
                self._closed()
                _check(fresh == self.plan(**fresh["_request"])
                       and (autonomous is None or self.autonomous(fresh, autonomous)),
                       "changed", "Le plan a changé pendant l’essai.")
            result, _ = self._apply(fresh, protect=autonomous is not None)
            if report:
                result["rehearsal"] = report
            return result

    def _apply(self, fresh, *, capture=False, protect=False):
        """Chaîne de copie commune. L'essai ne rappelle jamais install()."""
        state, repo = self._load(), fresh["repo"]
        base = _safe(fresh["_request"]["source"])
        def source(name):
            return _safe(base / _rel(name)) if base.is_dir() else base
        new = dict(version=fresh["version"], signature=fresh["signature"], method=fresh["method"],
                   configs=fresh["configs"], owned={})
        owned = state["installed"].get(repo, {}).get("owned", {})
        steps, templates, preserved = [], [], []
        for item in fresh["files"]:
            rel, digest = item["destination"], item["sha256"]
            action = item["action"]
            if action == "keep":
                if protect:
                    preserved.append((rel, item["before"]))
                if rel in owned:
                    new["owned"][rel] = owned[rel]
                if digest != item["before"]:
                    templates.append((source(item["source"]), digest))
                continue
            if digest:
                new["owned"][rel] = digest
            if action == "same":
                continue
            steps.append((rel, item["before"], digest, source(item["source"]) if digest else None))
        self._retain_personal(state["installed"].get(repo, {}), new)
        if preserved:
            # La première installation n'a pas d'ancienne version. Relier tout
            # de même les copies personnelles au registre privé et à sa rétention.
            new["protected73"] = dict(preserved)
        if not capture and not steps and state["installed"].get(repo) == new:
            return self.status(repo), None
        receipt = self._commit(state, repo, new, steps, templates, preserved=preserved)
        return self.status(repo), receipt

    def _assisted_snapshot(self, paths):
        snapshot = {}
        keys = set()
        for value in paths:
            rel = _rel(value)
            key = _key(rel)
            path = self._target(rel)
            _check(key not in keys and key not in self.game_files
                   and all(key != _key(place) for place in self.allowed)
                   and not path.is_dir() and not any(p.is_file() for p in path.parents),
                   "path", "Choisis des fichiers distincts dans une destination autorisée.")
            keys.add(key)
            snapshot[rel] = _current(path)
        _check(not any(_key(parent.as_posix()) in keys for rel in snapshot for parent in Path(rel).parents),
               "conflict", "Un fichier occuperait un dossier attendu.")
        return snapshot

    @staticmethod
    def _assisted_receipt(record):
        return dict(verified=True, id=record["id"], root=record["root"], repo=record["repo"],
                    tag=record["tag"], files=len(record["before"]), bytes=record["bytes"],
                    backedUp=sum(bool(v) for v in record["before"].values()), proof=_hash(record))

    def prepare_assisted(self, repo, tag, paths):
        """Sauvegarder seulement les fichiers prévus, sans installer ni lancer de programme."""
        key = _repo(repo)
        _check(isinstance(tag, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.+-]{0,89}", tag),
               "version", "Version incorrecte.")
        _check(isinstance(paths, (tuple, list)) and 0 < len(paths) <= az.COUNT,
               "rules", "Un inventaire précis est nécessaire avant une installation assistée.")
        self._closed()
        with self._lock():
            state = self._load()
            before = self._assisted_snapshot(paths)
            targets = [(self._target(rel), digest) for rel, digest in before.items() if digest]
            size = self._space([], targets)
            for path, digest in targets:
                self._stash(path, digest)
            _check(all(_current(self._blob(d)) == d for d in set(before.values()) if d),
                   "backup", "Sauvegarde préparatoire incomplète.")
            record = dict(id=uuid.uuid4().hex, root=self.identity, repo=key, tag=tag, before=before,
                          profile=_hash(_key(str(self.storage))), bytes=size, at=int(time.time()))
            _check(before == self._assisted_snapshot(before), "changed", "Les fichiers ont changé.")
            self._closed()
            state.setdefault("assisted73", {})[record["id"]] = record
            self._save(state)
            _check(self._load()["assisted73"].get(record["id"]) == record, "backup",
                   "La sauvegarde n’a pas pu être relue.")
            return self._assisted_receipt(record)

    def _assisted_result(self, receipt, expected=None):
        _check(isinstance(receipt, dict) and isinstance(receipt.get("id"), str)
               and receipt.get("root") == self.identity, "backup", "Reçu de sauvegarde incorrect.")
        record = self._load().get("assisted73", {}).get(receipt["id"])
        _check(record and record.get("root") == self.identity
               and record.get("profile") == _hash(_key(str(self.storage)))
               and self._assisted_receipt(record) == receipt,
               "backup", "Sauvegarde inconnue ou reçu altéré.")
        before = record["before"]
        _check(all(_current(self._blob(d)) == d for d in set(before.values()) if d),
               "backup", "Copie de sauvegarde absente ou altérée.")
        after = self._assisted_snapshot(before)
        counts = dict(changed=0, added=0, missing=0, unchanged=0, absent=0)
        if expected is not None:
            _check(isinstance(expected,dict) and expected.keys()<=before.keys()
                   and all(isinstance(d,str) and SHA.fullmatch(d) for d in expected.values()),
                   "integrity","La liste de contrôle ne correspond pas à la préparation.")
            counts["matched"]=sum(after[rel]==digest for rel,digest in expected.items())
        details = []
        for rel, old in before.items():
            new = after[rel]
            if old == new:
                status = "unchanged" if old else "absent"
            else:
                status = "added" if not old else "missing" if not new else "changed"
            counts[status] += 1
            details.append(dict(path=rel, state=status, personal=self._personal(rel)))
        _check(after == self._assisted_snapshot(after), "changed", "Les fichiers sont en cours de modification.")
        # Le constat ne certifie ni la compatibilité ni la version installée.
        return dict(verified=True, **counts, details=details,
                    consent=_hash(["assisted-copy", receipt, after]) if receipt["backedUp"] else None), before

    def check_assisted(self, receipt, *, expected=None):
        """Comparer aux sauvegardes. Les détails et le consentement restent sur ce PC."""
        self._closed()
        with self._lock():
            result, _ = self._assisted_result(receipt,expected)
            self._closed()
            return result

    def restore_assisted(self, receipt, *, approved):
        """Récupération sur copie distincte. Ne jamais écraser ou retirer les fichiers du jeu."""
        self._closed()
        with self._lock():
            result, before = self._assisted_result(receipt)
            _check(approved and result["consent"] == approved, "unapproved",
                   "Vérifie à nouveau les changements avant de récupérer la copie.")
            _check(shutil.disk_usage(self.home).free >= receipt["bytes"] + az.RESERVE,
                   "space", "Espace disque insuffisant pour la récupération.")
            folder = _safe(self.home / ("copie-" + uuid.uuid4().hex))
            _check(not folder.exists(), "conflict")
            with tempfile.TemporaryDirectory(prefix="copie-", dir=self.home) as stage:
                temp = _safe(Path(stage) / "contenu")
                for rel, digest in before.items():
                    if digest:
                        target = _safe(temp / _rel(rel))
                        _mkdir(target.parent)
                        _copy(self._blob(digest), target, digest)
                self._closed()
                os.rename(_safe(temp), _safe(folder))
            _check(all(_current(folder / rel) == digest for rel, digest in before.items()), "integrity",
                   "La copie récupérée est incomplète.")
            return dict(verified=True, folder=str(folder), files=receipt["backedUp"], bytes=receipt["bytes"])

    def reinstall_plan(self, plan, info):
        """Consentement local lié à une transition précise et aux données à conserver."""
        def refuse(reason):
            return dict(eligible=False, consent=None, reason=reason)
        decision = info.get("update") or {}
        codes = set(decision.get("codes", ()))
        if (decision.get("kind") != "clean" or "clean" not in codes or codes - {"clean", "replace", "merge"}
                or not info.get("complete") or info.get("dependencies") or info.get("scripts")
                or info.get("scriptAssets") or info.get("reinstall", {}).get("protected")):
            return refuse("Des instructions particulières nécessitent une intervention manuelle.")
        if (not plan or plan["scripts"] or plan["conflicts"] or plan["adoption"] or plan["locations"]
                or plan["_request"]["dependencies"] or plan["_request"]["keep_other"]
                or not info.get("guideHash") or info["guideHash"] != plan["_request"]["guide"]):
            return refuse("Vérifie les sources, les dépendances et la propriété des fichiers.")
        state = self._load()
        prior = state["installed"].get(plan["repo"])
        if not prior or not prior["owned"] or prior["version"] == plan["version"]:
            return refuse("Il faut une ancienne installation gérée et une nouvelle version.")
        protected = self.game_files | set(state.get("shared", ()))
        personal = self._personal_paths(prior)
        fingerprints = {}
        for rel, expected in prior["owned"].items():
            actual = _current(self._target(rel))
            if not actual or _key(rel) in protected or (rel not in personal and actual != expected):
                return refuse("Un ancien fichier est absent, partagé, protégé ou modifié.")
            fingerprints[rel] = actual
        modules = False
        for row in plan["files"]:
            rel, action = row["destination"], row["action"]
            if (action not in {"copy", "replace", "remove", "keep", "same"} or _key(rel) in protected
                    or _current(self._target(rel)) != row["before"]):
                return refuse("La destination ou les fichiers ont changé.")
            if rel in personal or self._personal(rel) or (row["source"] and self._personal(row["source"])):
                if action != "keep":
                    return refuse("Une configuration ou une progression nécessite une décision.")
                fingerprints[rel] = row["before"]
                continue
            if Path(rel).suffix.casefold() not in {".asi", ".dll", ".luau", ".lua", ".pak"}:
                return refuse("Seuls les composants identifiés peuvent être réinstallés.")
            if action != "copy" and prior["owned"].get(rel) != row["before"]:
                return refuse("La propriété de ce composant est incertaine.")
            if action != "remove":
                modules = True
        if not modules:
            return refuse("Il manque le module principal.")
        consent = _hash(["reinstall", self.identity, prior, fingerprints, plan["repo"], plan["version"],
                         plan["proof"], plan["signature"], plan["files"], decision])
        return dict(eligible=True, consent=consent, reason="Accord ponctuel obligatoire sur ce PC.")

    def reinstall(self, plan, info, *, approved):
        """Ne jamais réutiliser l'approbation durable d'une méthode de copie."""
        self._closed()
        with self._lock():
            fresh = self.plan(**plan["_request"])
            _check(plan == fresh, "changed", "Le plan de réinstallation a changé.")
            confirmation = self.reinstall_plan(fresh, info)
            _check(confirmation["eligible"] and approved == confirmation["consent"],
                   "unapproved", "Valide le plan complet de cette version sur le PC.")
            repo = fresh["repo"]
            state = self._load()
            prior = state["installed"][repo]
            preserved = self._personal_paths(prior) & prior["owned"].keys()
            new = dict(version=fresh["version"], signature=None, method=fresh["method"],
                       configs=fresh["configs"], owned={rel:prior["owned"][rel] for rel in preserved})
            base = _safe(fresh["_request"]["source"])
            steps, templates = [], []
            for item in fresh["files"]:
                rel, digest = item["destination"], item["sha256"]
                action = item["action"]
                src = _safe(base / _rel(item["source"])) if base.is_dir() and item["source"] else base
                if action == "keep":
                    preserved.add(rel)
                    if digest != item["before"]:
                        templates.append((src, digest))
                    continue
                if digest:
                    new["owned"][rel] = digest
                if action == "same":
                    preserved.add(rel)
                else:
                    steps.append((rel, item["before"], digest, src if digest else None))
            self._retain_personal(prior, new)
            saved = [[rel, _digest(self._target(rel))] for rel in sorted(preserved)]
            _check(self.reinstall_plan(fresh, info)["consent"] == approved, "changed",
                   "Des données ont changé depuis l’accord.")
            self._commit(state, repo, new, steps, templates, preserved=saved)
            return self.status(repo)

    def restore(self, repo):
        key = _repo(repo)
        self._closed()
        with self._lock():
            state = self._load()
            receipts = state["backups"].get(key, [])
            _check(receipts, "backup", "Aucune version précédente à restaurer.")
            record = receipts[-1]
            prior = record["prior"]
            personal = self._personal_paths(state["installed"][key])
            holders = {}
            for name, item in state["installed"].items():
                if name != key:
                    for p, sha in item["owned"].items():
                        holders.setdefault(_key(p), set()).add((p, sha))
            shared = set(state.get("shared", ()))
            others = shared | holders.keys()
            for rel, digest in prior["owned"].items():
                token = _key(rel)
                if token in others:
                    _check(rel.casefold().endswith(".dll") and _current(self._target(rel)) == digest
                           and holders.get(token, set()) <= {(rel, digest)}
                           and (token not in shared or state.get("sharedProof73", {}).get(token) == digest),
                           "conflict", "Un autre dépôt utilise une version différente de ce fichier.")
            steps = []
            for rel, before, after in record["files"]:
                actual = _current(self._target(rel))
                if _key(rel) in others and before == after == actual:
                    continue
                if actual != after and before is None and rel in personal:
                    # Ce modèle a été personnalisé après sa création. Ne jamais le retirer.
                    continue
                _check(_key(rel) not in self.game_files | others and actual == after,
                       "conflict", "Fichier modifié depuis l’installation. Restauration suspendue.")
                steps.append((rel, after, before, self._blob(before) if before else None))
            self._commit(state, key, prior, steps, [])
            return self.status(key)

    def _space(self, steps, templates):
        backup = sum(_stamp(self._target(rel))[2] for rel, before, _, _ in steps if before)
        backup += sum(_stamp(src)[2] for src, _ in templates)
        staging = sum(_stamp(src)[2] + 4096 for _, _, _, src in steps if src is not None)
        staging += max((_stamp(self._target(rel))[2] for rel, before, _, _ in steps if before), default=0)
        same = self.root.stat().st_dev == self.home.stat().st_dev
        _check(shutil.disk_usage(self.home).free >= backup + (staging if same else 0) + az.RESERVE
               and shutil.disk_usage(self.root).free >= staging + az.RESERVE,
               "space", "Espace disque insuffisant pour la copie et sa sauvegarde.")
        return backup

    def _commit(self, state, repo, new, steps, templates, *, preserved=()):
        prior = state["installed"].get(repo)
        snapshots = [*templates, *((self._target(rel), digest) for rel, digest in preserved)]
        size = self._space(steps, snapshots)
        if prior:
            self._verify_item(prior)
        for src, digest in snapshots:
            self._stash(src, digest)
        for rel, before, after, src in steps:
            if after:
                _check(_current(src) == after, "integrity", "Source de copie incomplète.")
            if before:
                self._stash(self._target(rel), before)
        receipt = dict(prior=prior, files=[[r, b, a] for r, b, a, _ in steps], preserved=list(preserved),
                       bytes=size, at=int(time.time()), repo=repo, operation=uuid.uuid4().hex)
        self._closed()
        state["pending"] = receipt
        self._save(state)
        try:
            last = time.monotonic()
            for rel, before, after, src in steps:
                if time.monotonic() - last >= 1:
                    self._closed()
                    last = time.monotonic()
                self._replace(rel, before, after, src, receipt["operation"])
            self._verify_item(new)
            for rel, digest in preserved:
                _check(_current(self._target(rel)) == digest, "changed",
                       "Fichier personnalisé modifié pendant la réinstallation.")
            history = state["backups"].setdefault(repo, [])
            obsolete = []
            if prior:
                history.append(receipt)
                obsolete = history[:-self.keep]
                del history[:-self.keep]
            state["installed"][repo] = new
            state.pop("pending")
            self._save(state)
        except Exception as error:
            if not (isinstance(error, Blocked) and error.code == "game"):
                self._undo(self._load(recovery=True))
            raise
        self._prune(state, obsolete)
        return receipt

    def _verify_item(self, item):
        personal = self._personal_paths(item)
        for rel, digest in item["owned"].items():
            actual = _current(self._target(rel))
            _check(actual == digest or (actual and rel in personal),
                   "integrity", "Fichier installé non conforme.")
        for entry in item.get("configs", []):
            _check(_current(self._blob(entry["sha256"])) == entry["sha256"],
                   "integrity", "Copie de configuration non conforme.")
        for digest in set(item.get("protected73", {}).values()):
            _check(_current(self._blob(digest)) == digest, "backup", "Sauvegarde personnelle non conforme.")

    def _stage(self, rel, operation, digest):
        # Nom déterministe par opération, sens et fichier pour retrouver un
        # temporaire complet en cas de coupure juste avant le renommage.
        code = _hash([rel, operation, digest])[:24]
        return _safe(self._target(rel).parent / (".rt-" + code + ".tmp"))

    def _replace(self, rel, before, after, src, operation):
        path = self._target(rel)
        _check(_key(rel) not in self.game_files and _current(path) == before,
               "conflict", "Fichier modifié depuis la prévisualisation.")
        if after is None:
            _check(before is not None)
            self._target(rel).unlink()
        else:
            _mkdir(path.parent)
            tmp = self._stage(rel, operation, after)
            if tmp.exists():
                _check(_current(tmp) == after, "integrity", "Copie temporaire incomplète.")
            else:
                _copy(src, tmp, after)
            _check(_current(self._target(rel)) == before, "conflict", "Destination modifiée.")
            if before is None:
                # Exclusivité même si un fichier apparaît entre le contrôle et la copie.
                if os.name == "nt":
                    os.rename(_safe(tmp), self._target(rel))
                else:
                    os.link(_safe(tmp), self._target(rel))
                    _safe(tmp).unlink()
            else:
                # Un autre lecteur Windows peut retenir brièvement le fichier.
                # Ne retenter que les conflits de partage et de verrouillage.
                for delay in (0.03, 0.08, 0.16, None):
                    try:
                        os.replace(_safe(tmp), self._target(rel))
                        break
                    except OSError as exc:
                        if delay is None or getattr(exc, "winerror", None) not in (32, 33):
                            raise
                        time.sleep(delay)
                        self._closed()
                        _check(_current(tmp) == after, "integrity", "Copie temporaire modifiée.")
                        _check(_current(self._target(rel)) == before, "conflict", "Destination modifiée.")
        _check(_current(self._target(rel)) == after, "integrity", "Copie ou retrait non vérifiés.")

    def _undo(self, state):
        pending = state.get("pending")
        if not pending:
            return False
        conflict = False
        for rel, before, after in reversed(pending["files"]):
            operation = pending["operation"]
            if after:
                tmp = self._stage(rel, operation, after)
                if _current(tmp) == after:
                    _safe(tmp).unlink()
            current = _current(self._target(rel))
            if current == before:
                continue
            if current != after:
                conflict = True
                continue
            self._replace(rel, after, before, self._blob(before) if before else None, operation)
        _check(not conflict, "conflict", "Récupération partielle. Un fichier a changé.")
        state.pop("pending")
        self._save(state)
        return True

    def recover(self):
        if not self._load(recovery=True).get("pending"):
            return False
        self._closed()
        with self._lock():
            return self._undo(self._load(recovery=True))

    def _prune(self, state, obsolete):
        # Déduplication de contenu. Aucun balayage ni suppression récursive :
        # seuls les objets explicitement expirés et sans autre référence sont éligibles.
        def templates(item):
            return {c["sha256"] for c in item.get("configs", [])} | set(item.get("protected73", {}).values())

        def blobs(receipt):
            return ({b for _, b, _ in receipt["files"] if b} | templates(receipt["prior"]) |
                    {digest for _, digest in receipt.get("preserved", [])})

        live = set()
        for record in state.get("assisted73", {}).values():
            live.update(digest for digest in record["before"].values() if digest)
        for item in state["installed"].values():
            live.update(templates(item))
        for history in state["backups"].values():
            for record in history:
                live.update(blobs(record))
        for record in obsolete:
            for digest in blobs(record) - live:
                try:
                    path = self._blob(digest)
                    if _current(path) == digest:
                        _safe(path).unlink()
                except (OSError, ValueError):
                    pass
