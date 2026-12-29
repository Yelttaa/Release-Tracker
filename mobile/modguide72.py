"""Analyse locale de guides non fiables. Aucune instruction n'est exécutée."""
import hashlib
from functools import lru_cache
import json
from pathlib import Path, PurePosixPath
import os
import re
from urllib.parse import quote
from urllib.request import build_opener, Request
from urllib.error import HTTPError

import windows
import archives65 as az

DEST = {"mods": "mods", "plugins": "bin/plugins", "scripts": "bin/scripts"}
CONFIG = {".ini", ".json", ".xml", ".cfg", ".toml"}
SIMPLE = {".asi", ".dll", ".ini", ".json", ".xml", ".lua", ".luau"}
SCRIPTS = {".cmd", ".bat", ".exe"}
IGNORE = {".md", ".txt", ".pdf", ".rst", ".url", ".html"}
TAGS = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_+.-]{0,89}")
INSTRUCTION = re.compile(r"(?i)\b(copy|move|place|extract|drop|install\w*|put|drag|copi\w+|plac\w+|d[ée]pos\w+|extra\w+|gliss\w+|dossier|folder|directory|setup|destination|rename|renomm\w+|overwrite|replac\w*|remplac\w*|merg\w+|fusionn\w+)\b")
DEPS = re.compile(r"(?i)\b(requir\w*|dependenc\w*|depends on|needs?|prerequisites?|pr[ée]requis|n[ée]cess\w+|obligatoires?|d[ée]pendance\w*|d[ée]pend de|must install|mandatory)\b")
WARN = re.compile(r"(?i)\b(warnings?|attention|important|avertissement\w*|incompatib\w*|conflicts?|conflits?|do not|don't|don’t|never|not supported|must not|before installing|avant de|ne pas|pas dans|jamais|unsupported|remove|delete|backup|back up|sauvegard\w*|supprim\w*|uninstall\w*|intermediate|interm[ée]diaire|instead of|au lieu de|only if|seulement si)\b")
MANUAL = re.compile(r"(?i)\b(run|execute|launch|double.click|ex[ée]cut\w+|lanc\w+|chmod|regedit|powershell|terminal|cmd|rename|renomm\w+|merge|fusionn\w+|edit|modifie[rz]?|enable|disable|activ\w+|d[ée]sactiv\w+|overwrite|replac\w*|remplac\w*|symlink|junction|reboot|red[ée]marr\w+)\b")
SHELL = re.compile(r"(?i)(?:^|[^\w])[\w .()-]{1,90}\.(?:bat|cmd)\b")
OPTIONAL = re.compile(r"(?i)(?:^|/)(?:optional|extras?|optionnel|variants?|alternatives?|examples?|docs?|documentation)(?:[ /._-]|$)")
METHOD = re.compile(r"(?i)(?<![\w.-])(bin/+plugins|bin/+scripts|mods)(?![\w-]|\.\w)")
TO = re.compile(r"(?i)\b(?:to|into|in|under|dans|vers|sous|à|au)\s+(?:(?:the|le|la|your|votre|ton|dossier|répertoire|folder|directory)\s+)*$")
SECTION = re.compile(r"(?i)^(?:how to install|install(?:ation)?(?: instructions| guide)?|instructions? d.installation|setup|mise à jour|upgrading|update instructions|requirements?|dependencies|prerequisites?|pr[ée]requis|d[ée]pendances?|warnings?|important|avertissements?|incompatibilit[ée]s?)\s*:?$")
VERSIONED = re.compile(r"(?i)(?P<sep>^|[_. -])(?:v\d+|\d+(?:\.\d+)+)(?:\.\d+)*(?:[-_.]?(?:alpha|beta|rc)\d*)?(?=$|[_. -])")
COPY = re.compile(r"(?i)\b(copy|move|place|extract|drop|install|put|drag|copi(?:e|ez|er)|place[rz]?|installe[rz]?|d[ée]pose[rz]?|extrai\w+|glisse[rz]?)\b|→|->|=>")
OPTION = re.compile(r"(?i)\b(optional|only if|unless|if you|si vous|si tu|optionnel\w*|preserve|keep|conserve[rz]?|choisir|choose|instead|skip|sauf si)\b")
COSMETIC = re.compile(r"(?i)^[\s*+•-]*(?:fixed|improved|corrected|correction|am[ée]lioration)\b")
BARE_FOLDER = re.compile(r"(?i)(?<![\w./\\-])(plugins|scripts)\s+(?:folder|directory)\b|\b(?:dossier|répertoire)\s+(plugins|scripts)\b")
GAME_ROOT = re.compile(r"(?i)\b(?:game(?:'s)?\s+root|root(?: directory)?\s+of\s+(?:the\s+)?game|racine\s+du\s+jeu)\b")
BUILD_TITLE = re.compile(r"(?i)^(?:how to |for )?(?:build(?:ing)?|compil(?:e|ing|ation|er)|development|developers?|développement|développeurs?|contributing)(?:\s+(?:from source|instructions|setup|guide|the project|on windows|du projet))?$")
BUILD_LINE = re.compile(r"(?i)\b(?:to (?:build|compile)|build(?:ing)? from source|to rebuild|for developers|pour compiler|pour les développeurs|compilation)\b")
DOC = re.compile(r"(?i)(?:(?:docs?|guides?)/)?(?:readme|install(?:ation)?|setup|upgrad(?:e|ing)|migration|(?:install(?:ation)?|update)[-_]guide)(?:[._-](?:en|fr))?\.(?:md|txt|rst)")


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def read_public(url, limit):
    # URL construite localement, pas de lien suivi, aucune identité PC ou GitHub.
    req = Request(url, headers={"User-Agent": "Release-Tracker-Install", "Accept": "application/vnd.github+json"})
    try:
        with build_opener(windows.NoRedirect()).open(req, timeout=6) as response:
            raw = response.read(limit+1)
            if len(raw)>limit: raise ValueError("Document trop grand")
            return raw.decode("utf-8-sig")
    except HTTPError as error:
        error.close()
        if error.code == 404: return ""
        raise


def fetch(repo, tag, reader=read_public):
    """Privilégier les fichiers du tag. HEAD n'autorise jamais une copie automatique."""
    repo = windows.validate_repo(repo.lower())
    if ".." in repo or not TAGS.fullmatch(tag) or ".." in tag: raise ValueError("Référence invalide")
    ref = quote(tag, safe="")
    api = "https://api.github.com/repos/"+repo
    raw = "https://raw.githubusercontent.com/"+repo+"/"
    result = {"docs": {}, "release": "", "default": False, "complete": True, "files": [], "tag": tag}

    def query(url, size=240000):
        try:
            text = reader(url, size)
            if not isinstance(text, str) or len(text) > size:
                raise ValueError("Document invalide")
            return text
        except (OSError, ValueError):
            result["complete"] = False
            return ""

    def document(url, size):
        try:
            data = json.loads(query(url, size) or "{}")
            if isinstance(data, dict): return data
        except (ValueError, RecursionError):
            pass
        result["complete"] = False
        return {}

    body = document(api+"/releases/tags/"+ref, 900000)
    if body.get("tag_name")==tag:
        result["releaseId"] = body.get("id")
        result["withdrawn"] = body.get("draft") is True
        result["published"] = {}
        note = body.get("body") or ""
        if not isinstance(note, str) or len(note)>60000: result["complete"] = False
        if isinstance(note, str): result["release"] = note[:60000]
        assets = body.get("assets", [])
        if not isinstance(assets,list) or len(assets)>1000:
            result["complete"] = False
        else:
            for asset in assets:
                filename = asset.get("name") if isinstance(asset,dict) else None
                if isinstance(filename,str) and 0 < len(filename) <= 255 and "/" not in filename and "\\" not in filename:
                    result["files"].append(filename)
                    result["published"][filename]=[asset.get("id"),asset.get("size")]
                else: result["complete"] = False
    else: result["complete"] = False
    tree = document(api+"/git/trees/"+ref+"?recursive=1", 2500000)
    names = []
    items = tree.get("tree")
    if not isinstance(items,list): items = []
    for e in items:
        if not isinstance(e,dict) or not isinstance(e.get("path"),str):
            result["complete"] = False
        elif DOC.fullmatch(e["path"]):
            if e.get("type")=="blob" and e.get("mode") in ("100644","100755"):
                names.append(e["path"])
            else: result["complete"] = False
    if tree.get("truncated") or len(names)>8 or not items: result["complete"] = False
    remaining = 240000 - len(result["release"])
    for name in sorted(names)[:8] if names else ["README.md","INSTALL.md","docs/installation.md"]:
        text = query(raw+ref+"/"+name)
        if len(text)>remaining:
            result["complete"] = False
            result["docs"][name] = text[:remaining]
            break
        remaining -= len(text)
        if text: result["docs"][name] = text
        elif name in names: result["complete"] = False
    if not result["docs"]:
        current = query(raw+"HEAD/README.md")
        if current:
            result["docs"]["HEAD/README.md"] = current
            result["default"] = True
    return result


def entries(source):
    source = az.safe_path(Path(source))
    if source.is_file():
        az.stamp(source)
        az.component(source.name)
        return [source.name]
    if not source.is_dir(): raise ValueError("Source absente")
    names=[]
    count=0
    def failed(err): raise err
    for here, folders, files in os.walk(source,onerror=failed):
        count += len(folders) + len(files)
        if count > 3 * az.COUNT: raise ValueError("Arborescence trop volumineuse")
        for name in folders+files:
            path=Path(here)/az.component(name)
            if az.linked(path): raise ValueError("Lien refusé")
        for name in files:
            path=Path(here)/name
            az.stamp(path)
            names.append(path.relative_to(source).as_posix())
            if len(names)>az.COUNT: raise ValueError("Inventaire trop grand")
    return sorted(names)


def _parts(path):
    if not isinstance(path, str) or not path:
        raise ValueError("Nom de fichier invalide")
    parts = path.replace("\\", "/").split("/")
    if len(parts) > 34:
        raise ValueError("Chemin trop profond")
    return [az.component(part) for part in parts]


RESOURCES = {"lib", "libs", "assets", "config", "configs", "textures", "data",
             ".data", "media", "resources", "locales", "saves", "profiles"}


def classify(path):
    """Décoder uniquement la racine du paquet et conserver les sous-arbres métier."""
    pieces = _parts(path)
    if len(pieces) < 2:
        return None
    dirs = [part.casefold() for part in pieces[:-1]]
    for skip in range(len(dirs)):
        if skip>1 and dirs[skip-1] not in {"release","dist","package","windows","x64"}:
            break
        if dirs[skip] in RESOURCES:
            break
        start = skip
        if dirs[start] == "bin":
            while start < len(dirs) and dirs[start] == "bin":
                start += 1
            if start == len(dirs) or dirs[start] not in ("plugins", "scripts"):
                return None
        method = dirs[start]
        if method not in DEST:
            continue
        stop = start + 1
        # Un préfixe dupliqué est une erreur de conditionnement fréquente.
        while stop < len(dirs):
            if dirs[stop] == method:
                stop += 1
            elif method != "mods" and dirs[stop:stop+2] == ["bin", method]:
                stop += 2
            else:
                break
        return method, "/".join(pieces[stop:])
    return None


def _destinations(line):
    """Les guides ne peuvent désigner qu'un préréglage, jamais produire un chemin."""
    plain = re.sub(r'[`*\[\]"“”«»]', " ", line).replace("\\", "/")
    plain = re.sub(r"\s+", " ", plain)
    found = set()
    uncertain = bool(re.search(r"(?i)(?:^|[\s(])(?:[a-z]:/|//|\.\./|%[a-z0-9_]+%/)", plain))
    for hit in METHOD.finditer(plain):
        key = hit[0].lower().split("/")[-1]
        left, right = plain[:hit.start()], plain[hit.end():]
        # « Install mods » n’indique aucune destination. Un nom de dossier
        # explicite, une flèche ou une préposition est nécessaire.
        directed = bool(TO.search(left) or re.search(r"(?:→|->|=>|:)\s*$", left))
        folder = bool(re.match(r"(?i)\s+(?:folder|directory|dossier|répertoire)\b", right))
        if key == "mods" and not (directed or folder or right.startswith("/") or left.endswith("/")):
            continue
        if (left.endswith("/") or (folder and not directed)
                or re.match(r"(?i)\s*/\s*(?!(?:folder|directory|dossier|répertoire)\b)[^\s,.;:)]", right)
                or ".." in plain or re.search(r"(?i)[a-z]:/|//|[<>|$%]", plain.replace("->", "").replace("=>", ""))):
            uncertain = True
            continue
        found.add(key)
    return found, uncertain


def _asset_key(name):
    """Neutraliser la version du paquet, jamais la version d'un prérequis."""
    suffix = PurePosixPath(name).suffix.lower()
    if suffix not in SIMPLE | {".zip", ".rar", ".7z", ".txt", ".pak"}:
        return name
    return VERSIONED.sub(lambda m: m["sep"] + "{version}", name[:-len(suffix)]) + suffix


def _relevant_lines(contents):
    """Séparer la compilation du code source de l'installation d'une publication."""
    build_level = 0
    for index, raw in enumerate(contents.splitlines()):
        if index >= 4000:
            break
        line = raw[:1200].strip()
        if not line:
            continue
        heading = line.strip("#* _:").strip()
        level = len(line) - len(line.lstrip("#"))
        if (level and level <= build_level) or heading.casefold().startswith(("install", "how to install")):
            build_level = 0
        if BUILD_TITLE.fullmatch(heading):
            build_level = level or 6
            continue
        if build_level:
            continue
        if BUILD_LINE.search(line) and not re.search(r"(?i)\binstall\w*\b", line):
            continue
        yield line


_ONLY_CLEAN = re.compile(
    r"(?i)(?:"
    r"(?:a |an )?(?:(?:clean|fresh|complete|full) )?re-?install(?:ation)?"
    r"|(?:a )?(?:clean|fresh|complete|full) install(?:ation)?"
    r"|(?:une )?(?:r[ée]-?installation(?: (?:compl[eè]te|propre|à neuf))?|installation (?:compl[eè]te|propre|à neuf))"
    r") (?:is |est )?(?:required|mandatory|needed|obligatoire|requise|n[ée]cessaire)[.!]?")


def _instructions(docs, assets):
    steps, deps, warnings, policy, evidence = [], [], [], [], set()
    nonstandard, manual, truncated, actionable = False, False, False, False
    hints = set()
    replacements = {a: _asset_key(a) for a in assets[:40] if _asset_key(a) != a}
    for document, contents in docs.items():
        section = ""
        lines = contents.splitlines()
        if len(lines)>4000 or any(len(line) > 1200 for line in lines):
            truncated = True
        for line in _relevant_lines(contents):
            clean = re.sub(r"(?i)https?://\S+", "", line)
            heading = clean.strip("#* _:")
            title = bool(SECTION.fullmatch(heading))
            if title:
                section = ("deps" if DEPS.search(heading) else "warning" if WARN.search(heading)
                           else "install")
            elif re.match(r"^#{1,6}\s|(?i:^(?:changelog|what.s new|features|fixes|nouveautés|corrections)\s*:?)$", clean):
                section = ""
            # « A clean install is required » n'identifie aucun prérequis tiers.
            # La phrase entière doit correspondre. Au moindre ajout, garder l'alerte.
            clean_only = _ONLY_CLEAN.fullmatch(" ".join(clean.strip("#* _:-").split()))
            dependency = not clean_only and (section == "deps" or DEPS.search(clean))
            warning = section == "warning" or WARN.search(clean)
            special = MANUAL.search(clean) or OPTION.search(clean)
            operation = COPY.search(clean)
            if (COSMETIC.search(clean) and not (dependency or warning or operation or SHELL.search(clean)
                                                or METHOD.search(clean))):
                continue
            instruction = clean_only or section == "install" or operation or INSTRUCTION.search(clean) or SHELL.search(clean)
            if not (instruction or special or dependency or warning):
                continue
            if dependency:
                deps.append(line)
            if warning:
                warnings.append(line)
            if special:
                manual = True
            if instruction or special:
                steps.append(line)
                if not warning and not dependency:
                    bare = BARE_FOLDER.findall(clean.replace(chr(96), "").replace('"', ""))
                    hints.update((left or right).lower() for left, right in bare)
                    if bare and GAME_ROOT.search(clean):
                        nonstandard = True
                    methods, invalid = _destinations(clean)
                    evidence.update(methods)
                    actionable |= bool(methods and operation)
                    nonstandard |= invalid
            normalized = " ".join(line.split())
            for name, neutral in replacements.items():
                normalized = normalized.replace(name, neutral)
            policy.append((document, normalized))
    return steps, deps, warnings, policy, evidence, nonstandard, manual, truncated, actionable, sorted(hints)


# Les consignes ne sont jamais interprétées comme du code ni comme une règle
# autorisée. Une preuve justifie une proposition ou interdit l'automatisation.
_LABELS = {
    "replace": "Remplacement automatique possible",
    "merge": "Fusion de dossiers",
    "config": "Configuration à vérifier",
    "clean": "Réinstallation complète nécessaire",
    "script": "Installation assistée par script",
    "manual": "Intervention manuelle obligatoire",
    "unknown": "Instructions insuffisantes",
}
_REASONS = {
    "clean": "Préparer une installation propre avec sauvegarde des fichiers existants.",
    "step": "Une version intermédiaire peut être obligatoire avant cette mise à jour.",
    "remove": "L’auteur demande de retirer des fichiers. Vérifier leur propriétaire.",
    "reset": "Une réinitialisation des réglages doit être validée sur le PC.",
    "dependency": "Vérifier la dépendance indiquée et sa version avant installation.",
    "migration": "L’auteur signale une migration ou une incompatibilité.",
    "destination": "La destination a changé. Vérifier les correspondances.",
    "backup": "Sauvegarder et conserver les données de progression.",
    "config": "Comparer les paramètres, sans écraser les valeurs personnalisées.",
    "script": "Intervention sur le PC requise. Aucun installateur ne sera lancé.",
    "merge": "Fusionner uniquement les fichiers du projet, en conservant les sous-dossiers.",
    "asi": "Remplacer uniquement le composant ASI et garder les réglages existants.",
    "replace": "Copier les fichiers autorisés après vérification de leur empreinte.",
    "uncertain": "La consigne comporte une restriction. Relire le texte original sur le PC.",
    "missing": "Une publication intermédiaire manque ou son guide est incomplet.",
    "conflict": "Les instructions, la structure ou les fichiers déjà installés indiquent des destinations différentes.",
    "lua": "La destination des fichiers Lua doit être confirmée par le guide.",
    "selection": "Le choix des fichiers ou des variantes doit être confirmé.",
    "partial": "Certains fichiers du paquet n’ont pas de destination certaine.",
    "structure": "La structure comporte des chemins dupliqués ou des destinations ambiguës.",
}
# Portées bornées pour éviter de rattacher une consigne à un autre paragraphe.
_MARKERS = {
    "clean": r"\b(?:(?:clean|fresh|full|complete|new)\s+(?:re-?)?install(?:ation)?|(?:re-?)?install\s+(?:from scratch|afresh)|start (?:fresh|from scratch)|reinstall (?:the )?(?:whole|entire|full)|(?:r[ée]-?)?installation (?:enti[eè]re|compl[eè]te|propre|à neuf)|(?:r[ée])?installe\w* (?:enti[eè]rement|compl[eè]tement|à neuf|de z[ée]ro)|repart\w* (?:de z[ée]ro|sur une base propre))\b",
    "step": r"\b(?:intermediate (?:install\w*|release|update|version)|(?:version|mise à jour|installation|[ée]tape) interm[ée]diaire|(?:install\w*|updat\w*|upgrad\w*|pass\w*|appliqu\w*) (?:first |d.abord |au pr[ée]alable ).{0,60}\d|(?:install\w*|updat\w*|upgrad\w*|pass\w*|appliqu\w*).{0,38}\bv?\d+(?:\.\d+)*\b.{0,30}(?:first|before|prior to|avant|d.abord|au pr[ée]alable)|(?:do not|don.t|cannot|must not) skip|ne (?:pas |pouvez pas )?saut\w*|passage (?:obligatoire |requis )?par v?\d)\b",
    "remove": r"\b(?:delete|remove|uninstall|purge|erase|clear out|supprim\w*|retire\w*|effac\w*|d[ée]sinstall\w*|enlev\w*|nettoy\w*)\b",
    "reset": r"\b(?:(?:reset\w*|regenerat\w*|discard|recreate|delete|remove|r[ée]initialis\w*|r[ée]g[ée]n[ée]r\w*|supprim\w*|recr[ée]\w*).{0,55}(?:cfg|config\w*|ini|param[eè]tres?|settings?|r[ée]glages?|pr[ée]f[ée]rences?|presets?)|(?:settings?|config\w*|r[ée]glages?|param[eè]tres?)\b.{0,42}(?:reset|regenerat\w*|r[ée]initialis\w*|r[ée]g[ée]n[ée]r\w*))\b",
    "dependency": r"\b(?:(?:new|additional|nouvell?e?) (?:required |mandatory )?(?:d[ée]pendanc\w*|dependenc\w*|pr[ée]requis|requirement\w*)|requires?|requires? (?:a |an )?new|(?:mettr\w* à jour|mise à jour d[eu]|mettez à jour|install\w*|update|upgrade|need\w*|requires?|n[ée]cessite\w*).{0,35}\b(?:(?-i:[A-Z][A-Z0-9_]{2,})|loader|framework|runtime|chargeur)|(?:(?-i:[A-Z][A-Z0-9_]{2,})|loader|framework|runtime|chargeur)\b.{0,35}(?:required|needed|minimum|or (?:later|newer)|requis\w*|obligatoire\w*|n[ée]cessaire\w*|[àa] jour)|(?:d[ée]pendance\w*|dependenc\w*|pr[ée]requis)\b.{0,35}(?:required|changed|mandatory|obligatoire\w*|requis\w*|chang[ée]\w*))\b",
    "migration": r"\b(?:breaking changes?|incompatib\w*|migrat\w*|migrer|migration|convertir|not (?:backward[s]? )?compatible|no longer (?:supported|compatible)|cannot (?:upgrade|update) directly|n.est plus compatible|ne .{0,20}plus pris en charge|changement\w* incompatible\w*)\b",
    "destination": r"\b(?:(?:new|different|changed|nouve\w+|autre) (?:install(?:ation)? )?(?:path|folder|directory|location|destination|chemin|r[ée]pertoire|dossier)|(?:path|folder|directory|location|destination|chemin|r[ée]pertoire|dossier).{0,25}(?:has changed|a chang[ée]|modifi[ée]e?)|instead of|au lieu de|(?:now|d[ée]sormais|maintenant) (?:goes|go|put|place|cop\w*|install\w*|in|dans)|moved? (?:it |files? )?from\b.{0,50}\bto)\b",
    "backup": r"\b(?:back ?up|sauvegard\w*|pr[ée]serv\w*|conserv\w*|keep|save)\b.{0,60}(?:progress\w*|saves?|savegames?|sauvegard\w*|\.data\b|profiles?|profils?|personnages?|outfits?|tenues?)",
    "config": r"\b(?:(?:check|edit|compare|merg\w*|review|verify|update|modifi\w*|compar\w*|fusionn\w*|v[ée]rifi\w*|mettre à jour).{0,42}(?:config\w*|settings?|r[ée]glages?|param[eè]tres?|ini|\.json)|(?:configuration|settings?|param[eè]tres?|r[ée]glages?)\b.{0,25}(?:changed|updated|chang[ée]\w*|modifi[ée]\w*))\b",
    "script": r"\b(?:run|execute|use|via|launch|double.click|ex[ée]cut\w*|utilis\w*|lanc\w*|double.cliqu\w*)\b.{0,70}(?:installateur|installer|setup|\.cmd|\.bat|\.exe)\b|\b(?:installer|installateur)\s+(?:is )?(?:required|mandatory|obligatoire|requis)\b",
    "merge": r"\b(?:merg\w*|fusionn\w*|fusion des dossiers|fusion avec)\b",
    "asi": r"\b(?:only\b.{0,20}(?:replace|overwrite|copy)|(?:replace|overwrite|copy|remplac\w*|copi\w*)\b.{0,15}(?:only|just|uniquement|seulement))\b.{0,60}\basi\b|\b(?:replace|overwrite|copy|remplac\w*|copi\w*)\b.{0,48}\basi\b.{0,12}\b(?:only|uniquement|seulement)\b",
    "replace": r"\b(?:overwrite|replace|remplac\w*|[ée]crase\w*|(?:install\w*|extract\w*|cop\w*) (?:over|on top of|par-dessus)|mettre par-dessus)\b",
}
_MARKERS = {name: re.compile(pattern, re.I) for name, pattern in _MARKERS.items()}
_NEGATION = re.compile(r"(?i)\b(?:no(?:t)?|never|don.t|doesn.t|mustn.t|without|avoid|unnecessary|pas|jamais|sans|[ée]viter|aucun\w*|inutile|facultati\w*|optionnel\w*)\b")
_REMOVE_OLD = re.compile(r"(?i)\b(?:previous|old|prior|legacy|obsolete|older|ancien(?:ne)?s?|pr[ée]c[ée]dente?s?|obsol[eè]tes?)\b|\.(?:asi|dll|lua|luau|ini|cfg|xml|json|txt|pak)\b")
_UNINSTALL = re.compile(r"(?i)^(?:uninstall(?:ation|ing)?|removal|to (?:remove|uninstall)|d[ée]sinstallation|pour (?:retirer|d[ée]sinstaller|supprimer))\b")
_LUA = re.compile(r"(?i)\blua\b(?!u)")
_INSTALLER = re.compile(r"(?i)(?:^|[ /\\])(?:uninstall|remove|unins\d*|d[ée]sinstall)\w*")


@lru_cache(maxsize=1024)
def _signals(line):
    plain = re.sub(r"https?://\S+", "", line, flags=re.I)
    plain = re.sub(r"[*_#\x60]", " ", plain)
    plain = " ".join(plain.split())
    if _ONLY_CLEAN.fullmatch(plain.strip(" -:")):
        return ("clean",)
    matches = [key for key, regex in _MARKERS.items() if regex.search(plain)]
    if "clean" in matches and re.search(
            r"(?i)\bnew install(?:ation)? (?:folder|directory|path|location)\b", plain):
        matches.remove("clean")
    if "clean" not in matches and re.search(
            r"(?i)\b(?:re-?install(?:ation)?|r[ée]-?install(?:ation|er|ez|e|es))\b", plain):
        matches.append("clean")
    if "remove" in matches and not _REMOVE_OLD.search(plain):
        matches.remove("remove")
    if not matches and COPY.search(plain) and _destinations(plain)[0]:
        matches.append("replace")
    if (_NEGATION.search(plain) and (matches or COPY.search(plain) or _destinations(plain)[0])
            and not any(k in ("migration","step") for k in matches)):
        # Deux consignes de sens opposé nécessitent une relecture. Ne pas
        # convertir « no clean install required » en ordre de réinstallation.
        return ("uncertain",)
    if COSMETIC.match(plain) and all(k in ("replace", "merge") for k in matches):
        return ()
    return tuple(matches)


def intermediate_guides(row, tag, installed, load):
    """Lire les versions sautées dans l’ordre de publication, sans inventer de semver."""
    if not installed or installed == tag:
        return []
    releases = [p for p in row.get("releases", ()) if p.get("tag")]
    starts = [p for p in releases if p["tag"] == installed]
    ends = [p for p in releases if p["tag"] == tag]
    missing = {"tag": "", "complete": False}
    if len(starts) != 1 or len(ends) != 1:
        return [missing]
    start, end = starts[0].get("at"), ends[0].get("at")
    if type(start) is not int or type(end) is not int or start >= end:
        return [missing]
    if any(type(p.get("at")) is not int for p in releases):
        return [missing]
    steps = sorted((p for p in releases if start <= p["at"] <= end and
                    p["tag"] not in (installed, tag)), key=lambda p:p["at"])
    if len(steps) > 12:
        return [missing]
    records = []
    for p in steps:
        key = p["tag"]
        result = missing
        if (isinstance(key, str) and TAGS.fullmatch(key) and ".." not in key
                and not (p.get("missing") or p.get("withdrawn") or p.get("labOnly"))):
            try:
                doc = load(key)
            except (OSError, ValueError):
                doc = None
            if (isinstance(doc, dict) and doc.get("tag", key) == key and not doc.get("withdrawn")
                    and ("releaseId" not in doc or p.get("id") == "gh-" + str(doc["releaseId"]))):
                result = doc
        records.append(dict(result, tag=key))
    return records


def _find_steps(record, intermediate):
    """Garder la citation exacte séparée du diagnostic français. Aucun chemin issu du texte."""
    evidence, seen = [], set()
    for doc in [record, *intermediate]:
        tag = doc.get("tag", "")
        sections = [("Notes de publication", doc.get("release", "")), *doc.get("docs", {}).items()]
        if doc is not record and (not doc.get("complete") or doc.get("default")
                or not any(text for _, text in sections)
                or sum(len(text) for _, text in sections)>240000
                or any(len(text.splitlines())>4000 for _, text in sections)
                or any(len(line)>1200 for _, text in sections for line in text.splitlines())):
            evidence.append(dict(reason="missing", source="Historique", tag=tag, excerpt=""))
        for source, body in sections:
            removing = False
            for line in _relevant_lines(body):
                heading = line.strip("#* _:")
                if re.match(r"^#{1,6}\s", line) or SECTION.fullmatch(heading):
                    removing = bool(_UNINSTALL.match(heading) and not _REMOVE_OLD.search(heading))
                # Traiter les phrases séparément pour conserver une obligation
                # même si une autre phrase présente une option de désinstallation.
                for clause in re.split(r"(?<=[.!?;])\s+", line):
                    reasons = _signals(clause)
                    optional = _UNINSTALL.match(clause.strip("#* _:")) and not _REMOVE_OLD.search(clause)
                    if removing or optional:
                        # Ne pas masquer une exigence de mise à jour rangée par
                        # erreur dans la rubrique de désinstallation.
                        reasons = [k for k in reasons if k in ("clean","step","migration","uncertain")]
                    for reason in reasons:
                        if reason in seen:
                            continue
                        seen.add(reason)
                        evidence.append(dict(reason=reason, source=source, tag=tag,
                                             excerpt=clause[:1200]))
    return evidence


_ROLES = {"primary", "required", "optional", "variant", "ignore"}


def _asset_names(assets):
    names = [a["file"] if isinstance(a, dict) else a for a in assets]
    if not names or len(names)>100 or any(not isinstance(n, str) or len(_parts(n)) != 1 for n in names):
        raise ValueError("Liste de fichiers invalide.")
    if len(set(n.casefold() for n in names)) != len(names):
        raise ValueError("Noms de fichiers ambigus.")
    return names


def asset_rules(assets, choices, tag=""):
    """Valider les choix de l’utilisateur. Les destinations restent locales."""
    names = _asset_names(assets)
    if tag and not TAGS.fullmatch(tag):
        raise ValueError("Version invalide.")
    checked, seen = [], set()
    for item in choices:
        if not isinstance(item, dict):
            raise ValueError("Choix de fichier invalide.")
        name, role = item.get("file"), item.get("role")
        if name not in names or name in seen or not isinstance(role,str) or role not in _ROLES:
            raise ValueError("Rôle ou fichier invalide.")
        if role in ("primary","required") and PurePosixPath(name).suffix.casefold() not in (
                SIMPLE | {".zip",".rar",".7z",".txt",".pak"}):
            raise ValueError("Type de fichier non sélectionnable.")
        seen.add(name)
        choice = dict(file=name, role=role)
        if item.get("destination"):
            choice["destination"] = "/".join(_parts(item["destination"]))
        checked.append(choice)
    if seen != set(names) or sum(c["role"] == "primary" for c in checked) != 1:
        raise ValueError("Choisir un fichier principal et classer les autres fichiers.")
    return dict(tag=tag, items=checked)


def _retag(name, old, new):
    if not old or not new or old == new:
        return name
    # Même règle que updatedNames dans public/install72.js.
    for before, after in ((old, new), (re.sub(r"^[vV](?=\d)", "", old), re.sub(r"^[vV](?=\d)", "", new))):
        if not before or not after:
            continue
        start = name.find(before)
        if start < 0 or name.find(before, start+1) >= 0:
            continue
        left, right = name[:start], name[start+len(before):]
        if ((not left or left[-1] in "-_.+ (") and right and right[0] in "-_.+ )"
                and not re.search(r"\d\.$", left) and not re.match(r"\.\d", right)):
            return left + after + right
    return name


def resolve_assets(assets, policy, tag=""):
    """Aucun remplacement approché. Les variantes et options ne sont jamais implicites."""
    current = set(_asset_names(assets)) if assets else set()
    if tag and not TAGS.fullmatch(tag):
        raise ValueError("Version invalide.")
    items = policy["items"]
    stored = asset_rules([c["file"] for c in items], items, policy.get("tag", ""))
    missing, ambiguous, selected, matched, destinations = [], [], [], set(), {}
    for item in sorted(stored["items"], key=lambda c:c["role"]=="primary"):
        old = item["file"]
        if stored["tag"] and tag:
            expected = _retag(old, stored["tag"], tag)
            matches = current.intersection([expected]) if expected else set()
        else:
            # Sans les deux versions, aucune substitution n’est autorisée.
            matches = current.intersection([old])
        if not matches:
            missing.append(old)
            continue
        if len(matches) != 1 or matched.intersection(matches):
            ambiguous.append(old)
            continue
        name = next(iter(matches))
        matched.add(name)
        if item["role"] in ("primary", "required"):
            selected.append(name)
            if item.get("destination"):
                destinations[name] = item["destination"]
    extra = sorted(current - matched)
    changed = bool(missing or ambiguous or extra)
    return dict(ready=not changed, selected=[] if changed else selected, missing=missing,
                ambiguous=ambiguous, extra=extra, changed=changed,
                destinations={} if changed else destinations)


def _owned_paths(owned):
    for item in owned:
        rel = item.get("destination", item.get("path")) if isinstance(item, dict) else item
        if rel:
            yield "/".join(_parts(rel))


def _role(path):
    parts = PurePosixPath(path.casefold())
    if (parts.suffix in {".data",".sav",".save",".log",".state",".db",".sqlite",".bak"}
            or set(parts.parts[:-1]).intersection(
            {".data", "saves", "profiles", "progress", "screenshots", "userdata"})
            or parts.suffix not in {".asi",".dll",".luau",".lua"} and
            re.search(r"(?:^|[-_. ])(?:progress|saves?|profiles?|player|choice|names|outfits|settings-user)(?:[-_. ]|$)",parts.stem)):
        return "progress"
    if (parts.suffix in CONFIG or parts.suffix == ".txt"
            or set(parts.parts[:-1]).intersection({"config","configs","settings"})):
        return "config"
    return "program"


def reinstall_plan(info, plan, owned=()):
    """Comparatif à relire sur le PC. Jamais de suppression ou d’opération implicite."""
    previous = set(_owned_paths(owned))
    targets = set()
    add, replace, keep, protected, remove = [], [], [], [], []
    for row in plan.get("files", ()):
        name = "/".join(_parts(row["destination"]))
        targets.add(name)
        if row.get("action") in ("keep", "same") or _role(name) == "progress":
            keep.append(name)
        elif row.get("action") == "remove" and name in previous and _role(name) == "program":
            remove.append(name)
        elif row.get("action") == "copy":
            add.append(name)
        elif row.get("action") == "replace" and name in previous and _role(name) == "program":
            replace.append(name)
        else:
            protected.append(name)
    # Seuls les composants exécutables ou de données explicitement détenus,
    # absents du nouveau paquet, sont des candidats à un retrait manuel.
    for name in previous - targets:
        if (not plan.get("conflicts") and _role(name)=="program" and PurePosixPath(name).suffix.casefold() in
                {".asi",".dll",".luau",".lua",".pak"} and info["update"]["kind"]=="clean"):
            remove.append(name)
        else:
            keep.append(name)
    return dict(backup=sorted(previous), previous=sorted(previous), remove=sorted(remove),
                replace=sorted(replace), add=sorted(add), keep=sorted(keep),
                configs=sorted(n for n in previous|targets if _role(n)=="config"),
                progress=sorted(n for n in previous|targets if _role(n)=="progress"),
                dependencies=info.get("dependencies", []), protected=sorted(protected),
                requiresConsent=True)


def _document(name):
    leaf = PurePosixPath(name).name.casefold()
    return (PurePosixPath(name).suffix.casefold() in IGNORE - {".txt"} or
            bool(re.fullmatch(r"(?:readme|license|licence|install|changelog|lisez[-_ ]?moi|credits)(?:[._ -].*)?\.txt", leaf)))


def _mapping(names, method, evidence, owned, lua, asi_only, use_extensions, text_files=()):
    """Propositions locales, sans chemin venant de notes ou du téléphone."""
    alerts, rules = set(), []
    links = {}
    for rel in _owned_paths(owned):
        parent = PurePosixPath(rel).parent.as_posix()
        if any(parent==p or parent.startswith(p+"/") for p in DEST.values()):
            links.setdefault(PurePosixPath(rel).name.casefold(), set()).add(parent)
    components, sidecars = {}, {}
    for path in names:
        item = PurePosixPath(path)
        ext = item.suffix.casefold()
        if ext == ".lua" and not lua:
            alerts.add("lua")
        if (_document(path) or OPTIONAL.search(path) or ext in SCRIPTS or ext == ".lua" and not lua
                or _role(path) == "progress" or asi_only and ext != ".asi"):
            rules.append(dict(source=path, exclude=True))
            continue
        shape = classify(path)
        prior = links.get(item.name.casefold(), set())
        if len(prior)>1:
            alerts.add("conflict")
        previous = next(iter(prior)) if len(prior)==1 else ""
        if shape:
            key, rest = shape
            if evidence and key not in evidence:
                alerts.add("conflict")
            if re.search(r"(?i)(?:^|/)(bin|plugins|scripts|mods)/(?:bin/)?\1/", path):
                alerts.add("structure")
            parent = (PurePosixPath(DEST[key])/PurePosixPath(rest).parent).as_posix()
            if previous and parent.casefold()!=previous.casefold():
                alerts.add("conflict")
        elif previous:
            parent = previous
            if evidence and not any(parent==DEST[k] or parent.startswith(DEST[k]+"/") for k in evidence):
                alerts.add("conflict")
        elif ext in CONFIG | {".txt"}:
            sidecars[path] = item
            continue
        else:
            hint = {".asi":"plugins", ".lua":"scripts", ".luau":"scripts"}.get(ext) if use_extensions else None
            key = next(iter(evidence)) if len(evidence)==1 else hint
            if not key and method in DEST and ext not in (".dll",".pak"):
                key = method
            if not key:
                alerts.add("partial")
                rules.append(dict(source=path, exclude=True))
                continue
            parent = (PurePosixPath(DEST[key])/item.parent).as_posix()
        if ext in SIMPLE - CONFIG:
            components.setdefault(item.stem.casefold(), set()).add(parent)
        rules.append(dict(source=path, destination=parent))
    all_folders = set().union(*components.values())
    for path,item in sidecars.items():
        anchors = components.get(item.stem.casefold(), all_folders)
        if item.suffix.casefold()==".txt" and item.stem.casefold() not in components and item.name.casefold() not in text_files and not (
                set(p.casefold() for p in item.parts[:-1]).intersection(RESOURCES)):
            rules.append(dict(source=path, exclude=True))
            continue
        # Une configuration isolée doit rester auprès de son composant.
        if len(anchors)==1:
            base=PurePosixPath(next(iter(anchors)))
            if item.parent!=PurePosixPath(".") and base.parts[-len(item.parent.parts):]!=item.parent.parts:
                base=base/item.parent
        elif not anchors and method in DEST:
            base=PurePosixPath(DEST[method])/item.parent
        else:
            alerts.add("partial")
            rules.append(dict(source=path, exclude=True))
            continue
        rules.append(dict(source=path, destination=base.as_posix()))
    placed=set()
    for rule in rules:
        if rule.get("destination"):
            target=(PurePosixPath(rule["destination"])/PurePosixPath(rule["source"]).name).as_posix().casefold()
            if target in placed:
                alerts.add("structure")
            placed.add(target)
    return sorted(rules,key=lambda r:r["source"]), alerts


def _decision(info, citations, alerts):
    reasons = {e["reason"] for e in citations} | alerts
    destructive = bool(reasons.intersection({"clean","reset","remove","step","migration"}))
    blocking = bool(reasons.intersection({"script","conflict","structure","lua","selection","missing","uncertain"}))
    if "clean" in reasons:
        kind="clean"
    elif info["method"]=="script" or "script" in reasons:
        kind="script"
    elif destructive or blocking or reasons.intersection({"dependency","backup","destination","partial"}):
        kind="manual"
    elif "config" in reasons:
        kind="config"
    elif "merge" in reasons or info["method"]=="multi":
        kind="merge"
    elif info["safe"]:
        kind="replace"
    elif reasons.intersection({"asi","replace"}) and info["method"] in DEST:
        kind="manual"
    else:
        kind="unknown"
    no_auto = destructive or blocking or kind not in ("merge","replace") or not info["safe"]
    messages=[_REASONS[k] for k in _REASONS if k in reasons and k not in ("replace","merge","asi")]
    if not no_auto and kind=="replace":
        explanation=_REASONS["asi" if "asi" in reasons else "replace"]
    else:
        explanation=" ".join(messages) or _REASONS.get(kind,"Relire les instructions avant de valider la méthode.")
    return dict(kind=kind, label=_LABELS[kind], codes=sorted(reasons),
                explanation=explanation, asiOnly="asi" in reasons,
                evidence=citations, alerts=messages, blockAuto=no_auto,
                requiresConsent=destructive or kind=="config" or blocking,
                blockCopy=destructive or bool(reasons.intersection({"script","lua","missing","selection"})))


def _mentions(path, text):
    leaf = re.escape(PurePosixPath(path).name)
    return bool(re.search(r"(?<![\w.-])" + leaf + r"(?![\w-]|\.\w)", text, re.I))


def _documented_files(names, steps):
    """Ne pas autoriser tous les Lua si l'auteur n'en mentionne qu'un seul."""
    lua, text_files, family = set(), set(), False
    for line in steps:
        if _NEGATION.search(line) or not COPY.search(line):
            continue
        methods, uncertain = _destinations(line)
        if uncertain or not methods:
            continue
        plain = re.sub(r"https?://\S+", "", line, flags=re.I)
        # Le nom doit figurer littéralement dans la consigne de copie.
        text_files.update(n.casefold() for n in re.findall(r"(?i)(?<![\w.-])([\w.-]+\.txt)(?![\w-]|\.\w)", plain))
        if "scripts" in methods and _LUA.search(plain):
            explicit = re.findall(r"(?i)(?<![\w.-])([\w.-]+\.lua)(?![\w-]|\.\w)", plain)
            if explicit:
                lua.update(n.casefold() for n in explicit)
            elif re.search(r"(?i)(?<![\w.])\.?lua\b", plain):
                family = True
    actual = [PurePosixPath(n).name.casefold() for n in names if n.casefold().endswith(".lua")]
    return family or bool(lua and all(n in lua for n in actual)), text_files


def analyze(record, names=(), *, repo_type=None, intermediate=(), owned=(), selection=None):
    names = sorted("/".join(_parts(n)) for n in names)
    assets = sorted(set(record.get("files", ())))
    docs = dict(record.get("docs", {}))
    if record.get("release"):
        docs["Notes de publication"] = record["release"]
    text = "\n".join(docs.values())
    steps, deps, warnings, policy, evidence, nonstandard, manual, truncated, actionable, hints = _instructions(docs, assets)
    citations = _find_steps(record, intermediate)
    signals = {c["reason"] for c in citations}
    alerts = set()
    if "missing" in signals:
        truncated = True
    for prior in intermediate:
        prior_docs = dict(prior.get("docs", {}))
        if prior.get("release"):
            prior_docs["Notes de publication"] = prior["release"]
        _, d, w, _, targets, invalid, special, incomplete, _, _ = _instructions(prior_docs, prior.get("files", []))
        if invalid or (targets and targets != evidence):
            alerts.add("conflict")
        if special and not manual:
            alerts.add("uncertain")
        if incomplete:
            alerts.add("missing")
        deps.extend(item for item in d if item not in deps)
        warnings.extend(item for item in w if item not in warnings)
    complete = (bool(record.get("complete")) and not truncated and len(text) <= 240000
                and len(record.get("release") or "") <= 60000 and len(assets) <= 40)
    usable = [n for n in names if PurePosixPath(n).suffix.lower() not in IGNORE and not OPTIONAL.search(n)]
    scripts = [n for n in names if PurePosixPath(n).suffix.lower() in SCRIPTS]
    script_assets = [n for n in assets if PurePosixPath(n).suffix.lower() in SCRIPTS]
    instructions = "\n".join(steps)
    documented = [n for n in scripts if _mentions(n, instructions)]
    configs = [n for n in usable if PurePosixPath(n).suffix.lower() in CONFIG]
    structured = {shape[0] for n in usable if (shape := classify(n))}
    scripted = bool(scripts or script_assets or SHELL.search(instructions) or "script" in signals)
    kind = "indéterminé"
    independent = re.search(r"(?i)\b(library|framework|software development kit|developer toolkit|standalone application|bibliothèque|command.line tool)\b", text)
    if (re.search(r"(?i)\b(mods?|modding|plugins?|modification|game|jeu|asi loader)\b", text)
            or structured or any(n.lower().endswith(".asi") for n in [*names, *assets])):
        kind = "mod probable"
    elif independent:
        kind = "autre projet probable"
    browser_tool = bool(re.search(r"(?i)\b(browser extension|extension (?:de|pour) navigateur)\b",text)
                        and re.search(r"(?i)\b(firefox|chrome|safari|chromium|manifest\.json)\b",text))
    if browser_tool or repo_type not in (None,"mod"):
        kind="autre projet probable"
    all_methods = evidence | structured
    method = "manual"
    confidence, reason = "low", "ambiguous"
    explanation = "Aucune destination certaine. Vérifie le guide et les fichiers avant toute copie."
    payloads = [n for n in assets if not _document(n) and not re.fullmatch(
                 r"(?i)(?:sha(?:1|256|512)(?:sums?)?|checksums?|md5sums?)(?:[-_.].*)?\.txt", n)
                 and PurePosixPath(n).suffix.lower() not in {".sha256", ".sha512", ".sig", ".asc"}]
    confirmed = bool(selection and selection.get("ready") and selection.get("selected")
                     and set(selection["selected"]) <= set(payloads))
    if repo_type not in (None,"mod") or browser_tool:
        method, reason = "download", "manual"
        explanation = ("Extension de navigateur probable. Vérifie la procédure de l’éditeur hors du dossier des mods."
                       if browser_tool or repo_type=="extension" else
                       "Aucune destination de mod pour ce projet. Confirme son type et sa méthode sur le PC.")
    elif scripted:
        method, reason = "script", "script"
        confidence = "medium" if documented else "low"
        if documented:
            explanation = "Script cité par le guide et présent dans le téléchargement."
        elif script_assets and not scripts:
            explanation = "Script publié séparément. Vérifie sa nécessité dans les instructions sur le PC."
        else:
            explanation = "Script à contrôler sur le PC. Vérifie sa présence et sa mention dans les instructions."
    elif hints and (nonstandard or set(hints) - all_methods):
        explanation = ("Dossier mentionné dans les instructions • " + ", ".join(hints) +
                       ". Le chemin complet doit être confirmé sur le PC.")
    elif nonstandard:
        explanation = "Chemin particulier dans les instructions. Confirme localement le dossier et la structure à conserver."
    elif len(all_methods) > 1:
        method, confidence, reason = "multi", "medium", "structure"
        explanation = "Plusieurs destinations ou instructions contradictoires. Examine chaque correspondance."
    elif len(all_methods) == 1:
        method = next(iter(all_methods))
        confidence = "medium"
        reason = "guide" if evidence else "archive"
        explanation = ("Le guide indique " if evidence else "Structure détectée dans le téléchargement : ") + DEST[method] + "."
        direct = all("/" not in name or name.lower().startswith(DEST[method] + "/") for name in usable)
        if (actionable and complete and not hints and not record.get("default") and usable and direct
                and (len(payloads) <= 1 or confirmed)
                and not (deps or warnings or manual or independent)
                and all(PurePosixPath(n).suffix.lower() in SIMPLE for n in usable)
                and not any(OPTIONAL.search(n) for n in names)):
            confidence = "high"
    elif kind == "autre projet probable":
        method, reason = "download", "manual"
        explanation = "Projet autonome ou bibliothèque possible. Installation automatique non proposée."
    lua, text_files = _documented_files(names, steps)
    proposed = []
    if method not in ("download","script"):
        proposed, issues = _mapping(names, method, evidence, owned, lua, "asi" in signals,
                                    repo_type=="mod", text_files)
        alerts.update(issues)
        if repo_type=="mod" and not nonstandard:
            targets = {key for key, prefix in DEST.items() for rule in proposed
                       if rule.get("destination")==prefix or rule.get("destination","").startswith(prefix+"/")}
            if targets and method=="manual" and not (set(hints)-targets):
                method = next(iter(targets)) if len(targets)==1 else "multi"
                confidence,reason = "medium","structure"
                explanation = "Règles proposées selon les composants et l’arborescence. À valider sur le PC."
        if method=="manual":
            proposed = []
    if (method=="manual" and not hints and re.search(
            r"(?i)\b(?:plugins?|scripts?)\s+(?:directory|folder)\b",text)):
        explanation+=" Un dossier est cité, mais sa racine doit être confirmée sur le PC."
    if deps or warnings or manual:
        explanation += " Vérifie les prérequis, avertissements ou étapes manuelles."
        if method != "script":
            reason = "dependency" if deps else "instructions"
    if selection is not None and not confirmed:
        alerts.add("selection")
    if len(payloads) > 1 and not confirmed:
        explanation += " Plusieurs fichiers publiés. Confirme la sélection."
        alerts.add("selection")
    if record.get("default"):
        explanation += " Le guide de la branche courante peut différer de cette version."
    if not complete:
        explanation += " Sources incomplètes. Validation automatique suspendue."
    if not names:
        explanation += " Contenu local non vérifié."
    if (repo_type=="mod" and method in DEST and "asi" in signals and complete and not record.get("default")
            and not (alerts or deps or warnings or hints or nonstandard) and not signals - {"asi","replace"}
            and len([n for n in usable if n.casefold().endswith(".asi")])==1
            and all(PurePosixPath(n).suffix.casefold() in CONFIG | {".asi"} for n in usable)
            and not any(OPTIONAL.search(n) for n in names)
            and all(not OPTION.search(line) and (not MANUAL.search(line) or
                "asi" in _signals(line) and not MANUAL.search(
                    re.sub(r"(?i)\b(?:replace|overwrite|remplac\w*)\b", "", line))) for line in steps)):
        confidence="high"
    source = " · ".join(docs.keys()) or "Aucun guide disponible"
    # Signer les consignes et les fichiers, pas les paragraphes cosmétiques.
    signature = digest([bool(record.get("default")), complete, policy, method,
                        sorted(_asset_key(a) for a in payloads),
                        [_asset_key(n) if n in assets else n for n in names]])
    result = dict(method=method, confidence=confidence, explanation=explanation, reason=reason,
                kind=kind, source=source, destination=DEST.get(method, ""), dependencies=deps[:50],
                warnings=warnings[:50], steps=steps[:60], configurations=configs, scripts=scripts,
                scriptAssets=script_assets, documentedScripts=documented, folderHints=hints,
                safe=confidence == "high", complete=complete,
                guide="\n\n".join(f"{n}\n{v}" for n, v in docs.items())[:240000],
                guideHash=signature, files=list(names), proposedRules=proposed, luaConfirmed=lua)
    recommended = [s for s in documented if not _INSTALLER.search(s) and
                   any(not _NEGATION.search(line) and "script" in _signals(line) and
                       _mentions(s, line) for line in steps)]
    result["recommendedInstaller"] = recommended[0] if len(recommended)==1 else None
    update = result["update"] = _decision(result, citations, alerts)
    result["warnings"] = list(dict.fromkeys(update["alerts"]+warnings))[:50]
    if update["alerts"]:
        result["explanation"] += " " + update["explanation"]
    if update["blockAuto"]:
        result["safe"] = False
        if result["confidence"]=="high":
            result["confidence"]="medium"
    if update["alerts"] or selection:
        # Le choix d'une variante est important, le numéro du paquet évolue.
        chosen = [_asset_key(n) for n in selection["selected"]] if confirmed else []
        result["guideHash"] = digest([signature, update["alerts"], chosen,
            [(e["reason"],e["excerpt"]) for e in citations if e["reason"] not in ("replace","merge")]])
    return result


def rules_for(names, method, *, lua_confirmed=False):
    """Construire les règles uniquement à partir de chemins relatifs inventoriés."""
    if method not in DEST and method != "multi":
        return []
    rules = []
    for path in names:
        n = "/".join(_parts(path))
        ext = PurePosixPath(n).suffix.lower()
        if (OPTIONAL.search(n) or ext in IGNORE or ext in SCRIPTS or _role(n)=="progress"
                or ext==".lua" and not lua_confirmed):
            rules.append(dict(source=n, exclude=True))
            continue
        shape = classify(n)
        if not shape and method not in DEST:
            continue
        if shape:
            key, rel = shape
            if method in DEST:
                key = method
        else:
            key, rel = method, n
        folder = (PurePosixPath(DEST[key]) / PurePosixPath(rel).parent).as_posix()
        rules.append(dict(source=n, destination=folder))
    return rules
