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
SCRIPTS = {".cmd", ".bat", ".exe", ".ps1", ".psm1", ".vbs", ".vbe", ".msi", ".com", ".sh", ".py", ".pyw"}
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
DOC = re.compile(
    r"(?i)(?:(?:docs?|guides?)/)?"
    r"(?:readme|install(?:ation)?|setup|upgrad(?:e|ing)|migration|mise[-_]a[-_]jour|"
    r"(?:install(?:ation)?|update|upgrade)[-_]guide|guide[-_](?:install(?:ation)?|migration)|"
    r"(?:install(?:ation)?|migration|upgrade)/(?:index|readme))"
    r"(?:[._-](?:en|fr)(?:[-_](?:us|gb|fr|ca))?)?\.(?:md|txt|rst)")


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
                    checksum=asset.get("digest")
                    if isinstance(checksum,str) and re.fullmatch(r"(?i)sha256:[0-9a-f]{64}",checksum):
                        result.setdefault("digests",{})[filename]=checksum[7:].lower()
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


_WIKI_TOPIC = re.compile(
    r"(?i)(?:^|[-_ ])(?:install(?:ation|ing)?|setup|upgrad(?:e|ing)|updat(?:e|ing)|"
    r"migration|requirements?|dependencies|pr[ée]requis|d[ée]pendances?|mise[-_ ]à[-_ ]jour)(?:[-_ ]|$)")


def supplement(doc, repo, reader=read_public):
    """Wiki public facultatif. Aucune URL du document n’est ouverte telle quelle."""
    project = windows.validate_repo(repo.casefold())
    if ".." in project:
        raise ValueError("Dépôt incorrect.")
    if doc.get("wikiComplete") is True:
        return dict(doc)
    pages = {}
    pending = {"Home"}
    complete = True
    requested = set()
    link = re.compile(r"(?i)https://github\.com/" + re.escape(project)
                      + r"/wiki/([\w.-]{1,90})(?=[#\s)>\"']|$)")

    def gather(text, relative=False):
        names = link.findall(text)
        if relative:
            names += re.findall(r"\]\((?:\./)?([\w.-]{1,90})(?:#[\w-]*)?\)",text)
            names += re.findall(r"\[\[(?:[^\]\n|]{1,90}\|)?([\w. -]{1,90})\]\]",text)
        for value in names:
            key = value.removesuffix(".md").replace(" ","-")
            if ".." not in key and _WIKI_TOPIC.search(key) and key not in requested:
                pending.add(key)

    for text in [*doc.get("docs",{}).values(),doc.get("release","")]:
        gather(text[:240000])
    remaining = 120000
    while pending and len(requested)<5:
        name = "Home" if "Home" in pending else min(pending)
        pending.remove(name)
        requested.add(name)
        try:
            text = reader("https://raw.githubusercontent.com/wiki/" + project + "/" +
                          quote(name,safe="") + ".md", min(60000,remaining))
        except (OSError,ValueError):
            complete = False
            continue
        if not isinstance(text,str) or len(text)>min(60000,remaining) or (not text and name!="Home"):
            complete = False
            continue
        if text:
            pages["Wiki / "+name] = text
            remaining -= len(text)
            if name=="Home":
                gather(text,relative=True)
    return dict(doc,wiki=pages,wikiComplete=complete and not pending)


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
_MANUAL_DIR = re.compile(r"(?i)(?:manual[\s_-]*install(?:ation)?|installation[\s_-]*manuelle)")
_WRAPPER = re.compile(r"(?i)(?:release|dist|package|windows|win(?:32|64)|x64|installation|larp(?:morebetter)?|lmb)")


def _wrapper(part):
    return bool(_MANUAL_DIR.fullmatch(part) or _WRAPPER.fullmatch(part))


def classify(path):
    """Décoder uniquement la racine du paquet et conserver les sous-arbres métier."""
    pieces = _parts(path)
    if len(pieces) < 2:
        return None
    dirs = [part.casefold() for part in pieces[:-1]]
    project = False
    for skip in range(len(dirs)):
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
            # Au plus un nom de projet, avant ou après les emballages
            # reconnus. Ne jamais aplatir deux répertoires métier inconnus.
            if not _wrapper(method):
                if project:
                    break
                project = True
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
# Ordres explicites qui ne placent pas « d'abord » juste après le verbe.
_MARKERS["step"] += (
    r"|\b(?:first[,:]? |au pr[ée]alable[,:]? |d.abord[,:]? )"
    r"(?:install\w*|updat\w*|upgrad\w*|pass\w*|appliqu\w*|mett\w* à jour)\b.{0,42}\bv?\d"
    r"|\b(?:go through|upgrade via|update via|pass\w* (?:obligatoirement )?par|"
    r"mett\w* (?:d.abord|au pr[ée]alable) à jour)\s+(?:(?:la |the |vers |à |version |release ){0,3})v?\d"
    r"|\b(?:install\w*|updat\w*|upgrad\w*|pass\w*|appliqu\w*|mett\w* à jour)"
    r"\b.{0,35}\bv?\d+(?:\.\d+)*\b.{0,15}\b(?:then|puis|ensuite|before|avant)\b")
_MARKERS["migration"] += (
    r"|\b(?:cannot|can.t|must not|do not|don.t|never|avoid|impossible de|ne pas|n[’'])"
    r".{0,18}(?:install\w*|cop\w*|extract\w*|extra\w*|updat\w*|upgrad\w*)"
    r".{0,42}\b(?:over|on top of|par[- ]dessus|sur (?:la |l[’'])?(?:version |ancienne)|direct\w*)\b")
_MARKERS["asi"] += r"|\bne (?:remplac\w*|copi\w*|[ée]cras\w*) que\b.{0,34}\basi\b"
_MARKERS["reset"] += (
    r"|\b(?:reset|réinitialise[rz]?|efface[rz]?|wipe|erase|clear)\s+"
    r"(?:(?:the|your|all|old|existing|saved|player|les?|vos|des|mes|anciens?)\s+){0,4}"
    r"(?:profiles?|progress\w*|saves?|savegames?|profil\w*|sauvegardes?|\.data)\b")
_MARKERS = {name: re.compile(pattern, re.I) for name, pattern in _MARKERS.items()}
_SUBSET = re.compile(
    r"(?i)\b(?:(?:only|just|uniquement|seulement)\s+(?:copy|replace|overwrite|remplac\w*|copi\w*)"
    r"|(?:copy|replace|overwrite|remplac\w*|copi\w*)\b.{0,48}\b(?:only|uniquement|seulement)"
    r"|ne (?:copi\w*|remplac\w*) que)\b")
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
    if "asi" not in matches and _SUBSET.search(plain):
        matches.append("uncertain")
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
    # Des dates ou des tags répétés empêchent de connaître l’ordre des
    # versions avec certitude. Ne pas décider selon l’ordre de la réponse.
    span = [*starts, *steps, *ends]
    if (len(steps)>12 or len({p["at"] for p in span})!=len(span)
            or any(not isinstance(p["tag"], str) for p in span)
            or len({p["tag"] for p in span})!=len(span)):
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
                        if reason=="asi" and doc is not record and "asi" not in seen:
                            # Une restriction propre à une version sautée doit
                            # être relue, sans retirer les fichiers du paquet actuel.
                            reason="uncertain"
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
    if (parts.suffix in {".data",".sav",".save",".log",".state",".db",".sqlite",".sqlite3",".bak"}
            or any(p.endswith(".data") for p in parts.parts)
            or set(parts.parts[:-1]).intersection(
            {".data", "saves", "savegames", "savedgames", "profiles", "progress", "progression",
             "screenshots", "userdata", "sauvegardes", "profils"})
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
    return (leaf in {"readme","license","licence","changelog","install","credits"} or
            PurePosixPath(name).suffix.casefold() in IGNORE - {".txt"} or
            bool(re.fullmatch(r"(?:readme|license|licence|install|changelog|lisez[-_ ]?moi|credits|sha(?:1|256|512)sums?|checksums?)(?:[._ -].*)?\.txt", leaf)))


def _mapping(names, method, evidence, owned, lua, asi_only, use_extensions, text_files=(), *, anchors=None):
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
        if ext == ".lua" and not lua and _role(path)!="progress":
            alerts.add("lua")
        if (_document(path) or OPTIONAL.search(path) or ext in SCRIPTS or ext == ".lua" and not lua
                or _role(path) == "progress" or asi_only and ext != ".asi"):
            rules.append(dict(source=path, exclude=True))
            continue
        shape = classify(path)
        prior = links.get(item.name.casefold(), set())
        if len(prior)>1 and not (shape and anchors is not None and
                (PurePosixPath(DEST[shape[0]]) / PurePosixPath(shape[1]).parent).as_posix() in prior):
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
        elif anchors is not None and ext not in {".asi",".luau",".lua"} and any(p in anchors for p in item.parents):
            nearest = next(anchors[p] for p in item.parents if p in anchors)
            if len(nearest)!=1 or not (item.parent==PurePosixPath(".") or
                    any(p.casefold() in RESOURCES for p in item.parts[:-1]) or item.parent in anchors):
                alerts.add("partial")
                rules.append(dict(source=path, exclude=True))
                continue
            parent = (PurePosixPath(DEST[next(iter(nearest))])/item.parent).as_posix()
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
    return family or bool(lua and len(set(actual))==len(actual) and all(n in lua for n in actual)), text_files


_INSTALLER_FILE = re.compile(r"(?i)\.(?:exe|bat|cmd|ps1|psm1|msi|vbs|vbe|pyw?|sh)\b")
_MANUAL_TEXT = re.compile(r"(?i)\b(?:manual(?:ly)?(?:[\s_-]+install(?:ation)?)?|install manually|manuelle?ment|installation manuelle)\b")
_REQUIRED = re.compile(r"(?i)\b(?:must|required|mandatory|only|indispensable|obligatoire|requis\w*|uniquement|impérativement|nécessaire|before|after|then|avant|après|puis)\b")
_KEEP_CONFIG = re.compile(
    r"(?i)(?:keep|retain|preserve|conservez?|garde[rz]?)\s+"
    r"(?:(?:the|your|existing|current|old|la|le|les|votre|vos|tes|mes|anciens?)\s+)*"
    r"(?:configs?|configurations?|settings?|réglages?|paramètres?|fichiers? (?:de )?configuration)"
    r"(?: (?:files?|personnels?|existantes?|actuel(?:le)?s?))?[.!]?")


def _manual_route(names, scripts, docs, steps):
    """Un installateur annexe n'est jamais une source de fichiers ni de commandes."""
    roots = {tuple(p.casefold() for p in path[:i+1])
             for name in names for path in [name.split("/")]
             for i, part in enumerate(path[:-1]) if _MANUAL_DIR.fullmatch(part)}
    if len(roots) != 1 or not scripts:
        return False
    root = next(iter(roots))
    for name in names:
        if _document(name) or OPTIONAL.search(name):
            continue
        inside = tuple(name.casefold().split("/")[:len(root)]) == root
        if inside == (name in scripts):
            return False
    text = "\n".join(docs.values())
    if not (_MANUAL_TEXT.search(text) and any(
            (COPY.search(line) or "merge" in _signals(line))
            and (_destinations(line)[0] or re.search(r"(?i)\b(?:scripts|plugins|mods|bin)\b",line))
            for line in steps)):
        return False
    conditional = bool(re.search(r"(?i)\bmanual fresh install\b", text) and
                       re.search(r"(?i)\bchoose one installation method\b",text))
    if conditional:
        # Le choix réservé aux premières installations permet le comparatif
        # manuel, mais ne permet jamais une mise à jour sans intervention.
        return True
    for line in text.splitlines():
        if not (_INSTALLER_FILE.search(line) or "script" in _signals(line)
                or re.search(r"(?i)\b(?:installer|installateur)\b",line)):
            continue
        if (_REQUIRED.search(line) or WARN.search(line) or DEPS.search(line)
                or not re.search(r"(?i)\b(?:optional|optionnel\w*|alternativ\w*|or|ou|automatic|automatique|option [a-z1-9])\b", line)):
            return False
    return True


def _archive_alternative(names, scripts, docs):
    """Alternative « à la main » dans plugins / scripts à côté des outils de compilation."""
    if not scripts or any(classify(n) for n in scripts):
        return False
    text = "\n".join(docs.values())
    option = re.compile(r"(?i)\b(?:by hand|manually|manual install(?:ation)?|à la main|manuellement|installation manuelle)\b")
    if not any(option.fullmatch(line.strip(" #*:-")) or
               (option.search(line) and COPY.search(line) and not re.search(
                   r"(?i)\b(?:uninstall|delete|remove|retir\w*|supprim\w*|d[ée]sinstall\w*)\b",line))
               for line in text.splitlines()):
        return False
    if re.search(r"(?i)\b(?:do not|don.t|never|ne pas|jamais)\b.{0,70}"
                 r"\b(?:by hand|manually|à la main|manuellement)\b", text):
        return False
    if re.search(r"(?i)\b(?:installer|installateur|\.cmd|\.bat|\.exe)\b.{0,30}\b(?:mandatory|required|obligatoire|requis)\b", text):
        return False
    if any(_REQUIRED.search(re.sub(r"(?i)\bit only\b", "", line))
           or re.search(r"(?i)\b(?:first|d'abord|prior|préalable)\b",line)
           for line in text.splitlines() if _INSTALLER_FILE.search(line) or "script" in _signals(line)):
        return False
    methods = set()
    for line in text.splitlines():
        if not (COPY.search(line) or re.search(r"(?i)\b(?:merge|fusionn\w*)\b",line)):
            continue
        if not _NEGATION.search(line):
            methods.update(i.casefold() for i in re.findall(r"(?i)\b(?:plugins|scripts|mods)\b",line))
    payload = {n:classify(n) for n in names if PurePosixPath(n).suffix.lower() in SIMPLE-CONFIG}
    return bool(payload and all(shape and shape[0] in methods for shape in payload.values()))


def _conditional_manual(names, scripts, text):
    """Montrer les fichiers d'une variante manuelle sans la valider pour les mises à jour."""
    if not scripts or any(classify(n) for n in scripts):
        return False
    if not re.search(r"(?i)\b(?:the same mod.{0,45}copy.{0,35}by hand|"
                     r"for a new installation.{0,55}copy.{0,30}(?:plugins|scripts|mods)\b)", text):
        return False
    if re.search(r"(?i)\b(?:do not|don.t|never|ne pas|jamais)\b.{0,50}"
                 r"\b(?:copy|merge|copi\w+|fusionn\w+)\b", text):
        return False
    components = [n for n in names if PurePosixPath(n).suffix.casefold() in SIMPLE-CONFIG]
    return bool(components and all(classify(n) for n in components))


def _smart_layout(names, ignored):
    """Retirer un emballage commun avant une racine explicite, jamais un sous-arbre métier."""
    layout, problems = {}, set()
    payload = [n for n in names if n not in ignored and not _document(n) and not OPTIONAL.search(n)]
    common = list(PurePosixPath(payload[0]).parts[:-1]) if payload else []
    for n in payload:
        parts = PurePosixPath(n).parts[:-1]
        while common and tuple(common) != parts[:len(common)]:
            common.pop()
    cut = 0
    for i, part in enumerate(common):
        label = part.casefold()
        if label in RESOURCES:
            break
        if label in DEST or label == "bin":
            cut = i
            break
    for n in names:
        if n in ignored or _document(n) or OPTIONAL.search(n):
            layout[n] = n
            continue
        parts = n.split("/")[cut:]
        while len(parts)>1 and _wrapper(parts[0]):
            parts.pop(0)
        path = "/".join(parts)
        shape = classify(path)
        if shape:
            method, rest = shape
            # Ne jamais déduire une autre racine une fois dans lib, assets, etc.
            if any(part.casefold() in DEST or part.casefold()=="bin"
                   for part in rest.split("/")[:-1]):
                problems.add("structure")
            path = DEST[method] + "/" + rest
        elif any(part.casefold() in set(DEST) | {"bin"} for part in parts[:-1]):
            problems.add("structure")
        layout[n] = path
    if len({v.casefold() for v in layout.values()}) != len(names):
        problems.add("structure")
        return {n:n for n in names}, problems
    return layout, problems


def _smart_rules(names, method, evidence, owned, lua, asi, text_files, ignored):
    layout, issues = _smart_layout(names, ignored)
    original = {target:source for source,target in layout.items()}
    stems = {PurePosixPath(n).stem.casefold() for n in original if PurePosixPath(n).suffix.casefold() in SIMPLE-CONFIG}
    optional = set()
    for path in original:
        item = PurePosixPath(path)
        if (item.suffix.casefold() in {".c",".h",".cpp",".hpp",".def",".cs",".rs",".pdb"}
                or (item.suffix.casefold()==".txt" and not classify(path)
                    and item.name.casefold() not in text_files and item.stem.casefold() not in stems
                    and not set(p.casefold() for p in item.parts[:-1]).intersection(RESOURCES))):
            optional.add(path)
    # Une ressource sans préfixe suit le composant de sa propre branche.
    # L'absence d'ancre unique est une ambiguïté, y compris pour une DLL.
    anchors = {}
    for path in original:
        item = PurePosixPath(path)
        ext = item.suffix.casefold()
        if (ext not in {".asi",".luau",".lua"} or (ext==".lua" and not lua)
                or OPTIONAL.search(path) or _role(path)=="progress"):
            continue
        shape = classify(path)
        default = "plugins" if ext==".asi" else "scripts"
        key = shape[0] if shape else next(iter(evidence)) if len(evidence)==1 else default
        if key!=default and key not in evidence:
            issues.add("conflict")
        for parent in item.parents:
            anchors.setdefault(parent,set()).add(key)
    rules, alerts = _mapping([n for n in original if n not in optional], method, evidence, owned,
                             lua, asi, True, text_files, anchors=anchors)
    issues.update(alerts)
    targets = set()
    for rule in rules:
        virtual = rule["source"]
        rule["source"] = name = original[virtual]
        if rule.get("exclude") and (asi or _document(name) or OPTIONAL.search(name) or
                _role(name)=="progress" or name in ignored or PurePosixPath(name).suffix.casefold() in SCRIPTS):
            continue
        item = PurePosixPath(virtual)
        if not rule.get("destination"):
            issues.add("partial")
            continue
        target = (rule["destination"]+"/"+item.name).casefold()
        if target in targets:
            issues.add("structure")
        targets.add(target)
    rules.extend(dict(source=original[n],exclude=True) for n in optional)
    anchored = any(classify(layout[r["source"]]) for r in rules if r.get("destination")
                   and PurePosixPath(r["source"]).suffix.casefold() in (SIMPLE-CONFIG)|{".pak"})
    return sorted(rules, key=lambda rule:rule["source"]), issues, anchored


_DEPENDENCY = re.compile(
    r"(?i)(?:requires?|needs?|prerequisite|requis|nécessite|dépendance)\s*:?\s+"
    r"([a-z][\w.-]{0,50})\s+(?:(>=|at least|au moins)\s*)?v?(\d+(?:\.\d+){1,3})"
    r"(?:\s*(\+|or newer|or later|ou plus))?\.?")


def _verified_requirement(line, runtime):
    """Seules les versions numériques attestées localement sont comparables."""
    hit = _DEPENDENCY.fullmatch(line.strip(" #*-\x60"))
    if not hit or not isinstance(runtime,dict):
        return False
    version = _version_tuple(runtime.get(hit[1].casefold()))
    requested = _version_tuple(hit[3])
    if not version or not requested:
        return False
    if hit[2] or hit[4]:
        return version>=requested
    return version==requested


_GAMEPLAY = re.compile(
    r"(?i)\b(?:gameplay|missions?|quests?|careers?|rides?|vehicles?|cars?|drivers?|passengers?|"
    r"players?|clothes|weapons?|outfits?|locked doors?|autosaves?|when you load|after a load|"
    r"carrière|véhicules?|joueurs?|tenues?|passagers?|quêtes?|personnages?)\b")
_TECHNICAL = re.compile(
    r"(?i)\b(?:install\w*|re-?install\w*|réinstall\w*|updates?|upgrad\w*|patch(?:es)?|plugins?|"
    r"compatib\w*|incompatib\w*|breaking|dependency|dependencies|prerequisites?|framework|runtime|"
    r"loader|versions?|scripts?|modules?|folders?|directory|fichiers?|dossiers?|files?|archive|"
    r"backup|back up|preserv\w*|keep your|sauvegardez|conserve[rz]?|migrat\w*|minimum|config\w*|"
    r"must|mandatory|required|obligatoire|attention|warning|delete|remove|copy|copie[rz]?|"
    r"supprim\w*|effac\w*|manually|manual|you need|requires?|nécessit\w*|v?\d+\.\d+)\b"
    r"|\.(?:asi|dll|luau?|zip|ini|json|save|data|sav|cfg|txt|xml|toml|exe|cmd|bat|ps1)\b")
_RESET_ORDER = re.compile(
    r"(?i)\b(?:reset|réinitialis\w*|efface[rz]?|wipe|erase|clear)\s+"
    r"(?:(?:the|your|all|old|existing|saved|player|les?|vos|des|mes|anciens?)\s+){0,4}"
    r"(?:preferences?|settings?|profiles?|progress\w*|saves?|profil\w*|préférences?|réglages?|paramètres?)\b")
_GUARD = re.compile(
    r"(?i)\b(?:clean install\w*|fresh install\w*|re-?install\w*|réinstall\w*|upgrade\w*|"
    r"breaking changes?|incompatib\w*|back ?up|save your|sauvegarde[rz]|preserv\w*|"
    r"keep (?:your|existing|the) (?:files?|saves?|profiles?|settings?|progress\w*)|"
    r"must|mandatory|required|obligatoire|attention|warning|manually|before install\w*|"
    r"dependenc\w*|prerequisites?|prérequis|config\w*|replace|overwrite|reset your|"
    r"supprim\w*|effac\w*|renomm\w*|do not install|ne pas installer)\b")


def _procedures(body):
    """Écarter le contexte hors installation, sans modifier l'original consultable."""
    lines = body.splitlines()
    if len(lines)>4000 or any(len(line)>1200 for line in lines):
        return body  # la limite existante doit rester visible pour l'analyse
    kept = []
    heading = ""
    for raw in lines:
        line = raw.strip()
        if re.match(r"^#{1,6}\s",line):
            heading = line.strip("#* :").casefold()
        critical = _GUARD.search(line) or _RESET_ORDER.search(line)
        if re.fullmatch(r"(?i)build it yourself|compiler soi-même", heading) and not critical:
            if not any(k in {"clean","remove","reset","step","migration","backup"} for k in _signals(line)):
                continue
        # Un lien vers un document ne décrit pas lui-même une procédure.
        if (not critical and len(re.findall(r"\[[^\]]+\]\([^)]+\)",line))>1
                and not re.sub(r"\[[^\]]+\]\([^)]+\)|[ ·|•]","",line).strip()
                and not re.search(r"(?i)\b(?:delete|remove|copy|run|reset|install|requires?)\b",line)):
            continue
        if re.search(r"(?i)\b(?:branch naming|document responsibilities|documentation validation)\b",heading):
            if not _TECHNICAL.search(line) or re.search(r"(?i)\b(?:branch(?:es)?|refs|workflows?|git)\b",line):
                if not re.search(r"(?i)\b(?:install\w*|upgrade|config\w*|backup|re-?install\w*|"
                                 r"required|requires?|must|modules?|plugins?|scripts?|saves?|profiles?)\b"
                                 r"|\.(?:asi|dll|ini|lua|luau|json|data|sav)\b",line):
                    continue
        if re.fullmatch(r"(?:rollback|roll back|retour arrière|restauration)",heading):
            # Un nettoyage de retour arrière n'est pas une étape de mise à jour.
            if not re.search(r"(?i)\b(?:mandatory|required|must|upgrade|update|obligatoire|requis)\b",line):
                raw = re.sub(r"(?i)\bfor a (?:fresh|clean) install,\s*(?:remove|delete) only unchanged files[^.!?]*[.!?]?", "", raw)
        prose = line
        if not critical and _GAMEPLAY.search(line):
            # « réinitialiser son profil demande une confirmation » décrit une
            # interaction de jeu et ne demande pas l'ajout d'une dépendance.
            clauses = re.split(r"(?<=[.!?])\s+",raw)
            raw = " ".join(c for c in clauses if not (
                re.search(r"(?i)\bresets? require[sd]? (?:a )?(?:fresh )?confirmation\b",c)
                and not _TECHNICAL.search(re.sub(r"(?i)\brequires?\b","",c))))
            prose = raw
        if (_GAMEPLAY.search(line+" "+heading) and not _TECHNICAL.search(prose)
                and not critical
                and not re.search(r"(?i)\b(?:install\w*|update|upgrad\w*|requirements?|prérequis|warnings?)\b",heading)):
            continue
        kept.append(raw)
    return "\n".join(kept)


def _procedure_record(record):
    docs=record.get("docs",{})
    release=record.get("release") or ""
    complete=bool(record.get("complete")) and len(release)<=60000 and sum(map(len,docs.values()))+len(release)<=240000
    return dict(record, docs={name:_procedures(body) for name,body in docs.items()},
                release=_procedures(release), complete=complete)


def _published_folder(record, names, scripts):
    """Une procédure du tag peut désigner explicitement un sous-arbre d'un paquet mixte."""
    if scripts:
        return None
    methods = set()
    for line in record.get("release","").splitlines():
        if not COPY.search(line) or _NEGATION.search(line):
            continue
        methods.update(key.casefold() for key in re.findall(
            r"(?i)\b(?:copy|merge|copi\w+|fusionn\w+)\b.{0,60}?\b(plugins|scripts|mods)\b"
            r"[\x60*\"']*\s+(?:folder|directory|dossier|répertoire)\b",line))
    if len(methods)!=1:
        return None
    key = methods.pop()
    included = {n for n in names if (shape:=classify(n)) and shape[0]==key}
    if (not any(PurePosixPath(n).suffix.casefold() in SIMPLE-CONFIG for n in included)
            or any(PurePosixPath(n).suffix.casefold() in SIMPLE-CONFIG for n in set(names)-included)):
        return None
    return included


_NUMBER = r"\d{1,5}(?:\.\d{1,5}){1,3}"
_GAME_VERSION = re.compile(
    rf"(?i)\b(?:game (?:version|build)|version du jeu)\s+v?({_NUMBER})\b"
    rf"|\bv?({_NUMBER})\s*,\s*played on PC\b"
    rf"|\bneeds?\s+[\w -]{{1,35}}?\s+v?({_NUMBER})\s+with\b"
    rf"|\bwindows\s*·\s*[\w -]{{1,40}}?\s+v?({_NUMBER})\s*·")
_RUNNER = re.compile(r"(?i)\b(?:runner|host)\s+that loads\s+([a-z][\w-]{0,40})\b")
_FULL_RUNNER = re.compile(rf"(?i)\bfull\s+([a-z][\w-]{{0,40}})\s+v?({_NUMBER})\s+runner\b")
_MIN_RUNNER = re.compile(rf"(?i)\brequires\s+([a-z][\w-]{{0,40}})\s+v?({_NUMBER})\s+or (?:later|newer)\b")
_LOADER_VERSION = re.compile(rf"(?i)\b([a-z][\w-]{{0,40}})\s+loader\b.{{0,64}}?\bv?({_NUMBER})\+\s+minimum\b")
_VERSION_CHOICES = re.compile(rf"(?i)\bneeds?\s+[\w -]{{1,35}}?\s+v?({_NUMBER})\s+and\s+([a-z][\w-]{{0,40}})"
                              rf"\s+v?({_NUMBER})\s+or\s+v?({_NUMBER})(?:[.]|$)")
_STOCK_HOST = re.compile(r"(?i)\bgame \(build (\d{5,12})\) and stock ([a-z][\w-]{0,40})\b")
_FIRST_RUN = re.compile(rf"(?i)\binstall ([a-z][\w-]{{0,40}}) v?({_NUMBER}) or (?:newer|later) and start the game once\b")
_FAMILY = re.compile(rf"(?i)\bv?({_NUMBER})(?:, running under| on) ([a-z][\w-]{{0,40}}) or one of its forks\b")
_MENU_HOST = re.compile(r"(?im)^[ \t-]*([a-z][\w-]{0,40}) with its menu, installed separately\.")
_INCOMPATIBLE_MODULE = re.compile(r"(?i)\b(?:do not|don['’]t) run it together with ([\w-]{1,60})\b")
_EXCLUSIVE_BUILD = re.compile(rf"(?i)\bgame (?:version|build) v?({_NUMBER}) only\b")
_UNSUPPORTED_HOST = re.compile(rf"(?im)(?:^|[.!?] )[ \t-]*([a-z][\w-]{{0,40}}) is not supported in v?({_NUMBER})\b")
_MANUAL_BLOCK = re.compile(r"(?ims)^\s*(?:by hand|manual installation|à la main|installation manuelle)\s*:\s*"
                           r"(.+?)(?=^#{1,6}\s|\Z)")
_EXPLICIT_FILES = re.compile(r"(?i)\b((?:plugins|scripts|mods)/(?:[\w.-]+/)*[\w.-]+\.(?:asi|dll|ini|txt|luau|lua|json|xml))\b")
_HARD_OPERATION = re.compile(
    r"(?i)\b(?:must|mandatory|indispensable|obligatoire|do not copy|never copy|must not|do not install|"
    r"never install|ne pas (?:installer|copier)|incompatible with|incompatib\w* avec|"
    r"not compatible with|conflicts? with|before upgrading|only if|only via|installateur requis|"
    r"installer required|required installer|fresh install only|cannot be installed|no manual installation|"
    r"not supported|unsupported|install only|obsolete|incompatible builds?|upgrade your|"
    r"(?:please |then )?(?:delete|remove|disable) (?:all|your|any|each|existing)|"
    r"ne fonctionne pas|uniquement sur|obsolète|supprim\w* (?:les|vos|tous)|"
    r"use [\w -]{1,32} instead|install [\w .-]{1,42} first|check [\w.-]+\.exe|"
    r"(?:also|then|additionally) (?:copy|install|move|run|execute)|execute|invoke|symlink|"
    r"(?:run|launch|call|start|double.click)\s+(?:the )?[^.\n]{1,90}\.(?:ps1|exe|msi|vbs|sh|com|py)|"
    r"disable (?:other|the|your)|uninstall (?:the|other|your)|new dependency|additional dependency)\b")


def _plain_proof(text):
    line = re.sub(r"\[([^\]\n]+)\]\([^)]+\)",r"\1",text)
    return re.sub(r"[\x60*]","",line).replace("\\","/")


def _version_tuple(value):
    if not isinstance(value,str) or not re.fullmatch(_NUMBER,value):
        return None
    return tuple(int(v) for v in value.split(".")) + (0,)*(3-value.count("."))


def supplemental73(src,records):
    """Lire le guide d'un correctif ASI, sans autoriser ni effectuer la copie.

    Seul le manifeste fourni par _scan détermine les noms. Une destination
    « mods ou plugins » reste une instruction pour l'utilisateur, jamais un
    chemin calculé par le programme.
    """
    if not isinstance(records,dict) or not 2<=len(records)<=az.COUNT:
        return {}
    try:
        files=set()
        module=readme=None
        for rel,entry in records.items():
            path="/".join(_parts(rel))
            key=path.casefold()
            if (path!=rel or key in files or not isinstance(entry,tuple) or len(entry)!=2
                    or not isinstance(entry[0],str) or not re.fullmatch(r"[a-f0-9]{64}",entry[0])
                    or type(entry[1]) is not int or not 0<=entry[1]<=az.LIMIT):
                return {}
            files.add(key)
            if key=="readme.txt":
                readme=path
            elif key.endswith(".asi"):
                if module or "/" in key or not entry[1]:
                    return {}
                module=path
            elif "/" not in key or not key.endswith(".txt") or key.endswith("/readme.txt"):
                return {}
        if not readme or not module:
            return {}
        expected,size=records[readme]
        if not 0<size<=65536:
            return {}
        root=az.safe_path(Path(src))
        path=az.safe_path(root/readme)
        stamp=az.stamp(path)
        if stamp[2]!=size or az.stamp(az.safe_path(root/module))[2]!=records[module][1]:
            return {}
        with path.open("rb") as stream:
            stat=os.fstat(stream.fileno())
            if (stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns)!=tuple(stamp):
                return {}
            raw=stream.read(size)
        if az.stamp(az.safe_path(path))!=stamp or len(raw)!=size or hashlib.sha256(raw).hexdigest()!=expected:
            return {}
        source=raw.decode("utf-8-sig")
    except (OSError,ValueError,TypeError,RuntimeError):
        return {}
    if re.search(r"[<>\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069]",source):
        return {}
    text=source.replace("\r\n","\n").strip()
    header=re.match(
        rf"(?i)\A([\w .'-]{{1,90}}) v?({_NUMBER}) - beta \d{{1,4}}\n={{3,}}\n"
        rf"A test version\. You need \1 v?({_NUMBER}) installed\. This replaces one file\.(?:\n|$)",text)
    if not header or _version_tuple(header[3])>=_version_tuple(header[2]):
        return {}
    body=text[header.end():]
    name=re.escape(module)
    section=re.search(
        rf"(?im)^Install\n1\. Close the game and its launcher\.\n"
        rf"2\. Find {name} in your install\. It is in the mods folder, or in the plugins folder if you use [\w-]{{1,40}}\.\n"
        r"[ \t]+Only replace the one you find\. Do not put a second copy in the other folder\.\n"
        r"3\. Move the old file out of that folder, to your desktop for example, so you can go back\.\n"
        rf"4\. Copy {name} from this zip to the same place\.(?:\n\n|\Z)",body)
    if not section:
        return {}
    other=body[:section.start()]+body[section.end():]
    other=re.sub(rf"(?i)Go back\nClose the game, delete the new {name} and put the old one back\.\Z","",other)
    if re.search(r"(?i)\b(?:upgrade|update|install\w*|requires?|needs?|copy|put a copy|move|replace|"
                 r"delete|remove|execute|run|extract|rename|launch|mandatory|plugins?|mods|"
                 r"compatib\w*|incompatib\w*|powershell|setup|cmd|overwrite)\b"
                 r"|\.(?:asi|dll|ini|bat|cmd|ps1|exe|vbs|msi|zip)\b|://",other):
        return {}
    return dict(file=module,previous=header[3],notes=source)


def _module_present(runtime,name,*,running=False):
    """Une absence de journal ou de fichier isolé ne prouve pas une absence de module."""
    key=name.strip().casefold()
    active=runtime.get("enabled")
    if isinstance(active,dict) and any(active.get(key+ext) is True for ext in (".asi",".dll")):
        return True
    installed=runtime.get("installedModules")
    if not running and isinstance(installed,(list,tuple)) and any(
            isinstance(n,str) and n.casefold() in {key+".asi",key+".dll"} for n in installed):
        return True
    states=runtime.get("conflictingModules")
    value=states.get(key) if isinstance(states,dict) else None
    return value if type(value) is bool else None


def _proof_text(record):
    # Une liste de fichiers ou de prérequis s'arrête à la fin de son document,
    # même si le document suivant ne commence pas par un titre Markdown.
    return _plain_proof("\n## ---\n".join([*record.get("docs",{}).values(),record.get("release","")]))


def _checksum_conflict(record):
    """Un SHA explicitement attribué à une archive doit concorder avec GitHub.

    Les sommes de fichiers extraits ou de sources sont distinctes. Le moteur
    vérifie aussi l'archive téléchargée contre le SHA de l'asset avant copie.
    """
    digests=record.get("digests",{})
    if not isinstance(digests,dict):
        return True
    announced={}
    for name,value in re.findall(r"(?im)^\s*SHA-?256 of ([^/\n]{1,255}\.zip)\s*:\s*([0-9a-f]{64})\b",
                                 _plain_proof(record.get("release",""))):
        if (name not in record.get("files",()) or announced.setdefault(name,value.lower())!=value.lower()
                or name in digests and digests[name]!=value.lower()):
            return True
    return False


def _host_profile(record,names,runtime,selection):
    """Profil Windows documenté pour une DLL et son INI au premier niveau de mods.

    Il faut à la fois un chemin explicite, une variante ZIP sélectionnée et
    un réglage de l'hôte vérifié. Aucun chemin ou ordre lu dans un guide
    n'est transmis au système. Une valeur attendue ne sera jamais écrite.
    """
    if len(record.get("docs",{}))!=1 or not names or not record.get("complete"):
        return None
    docs=record["docs"]
    text=_plain_proof(next(iter(docs.values())))
    parts=re.split(r"(?im)^##[ \t]+Install[ \t]*$",text)
    if len(parts)!=2 or _HARD_OPERATION.search(re.split(r"(?im)^## Build\s*$",text,maxsplit=1)[0]):
        return None
    header,tail=parts
    installation,*other=re.split(r"(?m)^## ",tail,maxsplit=1)
    generic,*hosts=re.split(r"(?m)^### ",installation)
    specific=[section for section in hosts if re.match(
        r"(?i)^Under (?:lmb|larp[-_ ]more[-_ ]better)[ \t]*\n",section)]
    if len(specific)!=1:
        return None
    if any(not re.match(r"(?i)^Under [\w -]+ \((?:Linux|untested[^)\n]*)\)[ \t]*\n",section)
           for section in hosts if section!=specific[0]):
        return None
    # Refuser tout avertissement d'installation extérieur aux voies
    # explicitement réservées à d'autres plateformes ou à la compilation.
    rest=header+"\n"+(re.split(r"(?im)^## Build\s*$",other[0],maxsplit=1)[0] if other else "")
    if re.search(r"(?i)\b(?:install\w*|mandatory|require\w*|disable|conflict\w*|remove|copy|back up|"
                 r"backup|warning|important|critical|prereq\w*|build \d+|known issue|incompatib\w*)\b",rest):
        return None
    steps=" ".join(generic.split()).split("To uninstall,",1)
    common=re.fullmatch(
        r"(?i)1\. (Copy ([\w.-]+)\.dll and \2\.ini into [\w-]+'s mods folder\.) That is the "
        r"folder beside bin, [\w.-]+\.cmd and options\.ini \(create it if it isn't there\)\. "
        r"[\w-]+ loads every DLL in it at start\. 2\. Start the game as usual\.",steps[0].strip())
    if not common or len(steps)>1 and re.search(
            r"(?i)\b(?:install\w*|also|upgrade|update|before|copy|run|move|mandatory|replace)\b",steps[1]):
        return None
    section=" ".join(specific[0].split("\n",1)[1].split())
    option=re.fullmatch(
        r"The mods folder is the usual one, beside bin and options\.ini\. Turn off its built-in "
        r"([\w ]{1,32}) fix: [\w '\-.,()]{1,180}\. ([a-z0-9_]+)_fix = off in options\.ini "
        r"[\w '\-.,()]{1,200}this line in env\.ini, beside options\.ini \(create the file if it isn't there\): "
        r"([A-Z0-9_]+_FIX) = 0",section)
    if (not option or option[1].casefold().replace(" ","_")!=option[2]
            or not option[3].endswith("_"+option[2].upper()+"_FIX")
            or re.search(r"(?i)\b(?:install\w*|disable|turn on|copy|replace|delete|move|run|execute|reboot|enable|"
                         r"before|after installing|additionally|also|extract|require\w*|download|backup|other mods?)\b",section)):
        return None
    paths=[PurePosixPath(n) for n in names]
    allowed={common[2].casefold()+suffix for suffix in (".dll",".ini")}
    if (len({p.parent for p in paths})!=1 or len(paths[0].parts)>2
            or sorted(p.name.casefold() for p in paths if not _document(p.as_posix()))!=sorted(allowed)
            or any(p.name.casefold() not in allowed|{"install.txt","license.txt","readme.md"} for p in paths)
            or any(classify(n) or OPTIONAL.search(n) for n in names)):
        return None
    rules=[dict(source=n,destination=DEST["mods"]) if PurePosixPath(n).name.casefold() in allowed
           else dict(source=n,exclude=True) for n in names]
    runtime=runtime if isinstance(runtime,dict) else {}
    env=runtime.get("env")
    selected=selection.get("selected") if isinstance(selection,dict) and selection.get("ready") is True else []
    checks=dict(game=bool(_version_tuple(runtime.get("game"))),host=bool(_version_tuple(runtime.get("lmb"))),
                env=isinstance(env,dict) and env.get(option[3])=="0",
                variant=bool(selected and len(selected)==1 and selected[0] in record.get("files",[])
                             and selected[0].lower().endswith(".zip")))
    proof=dict(kind="environment",verified=sorted(k for k,v in checks.items() if v),
               missing=sorted(k for k,v in checks.items() if not v),backup=False)
    return common[1],rules,proof


def _requirements(record, names, runtime):
    """Reconnaître des prérequis attestables. Aucune preuve ne vient d'une consigne distante."""
    runtime = runtime if isinstance(runtime,dict) else {}
    text = _proof_text(record)
    runner, full = _RUNNER.search(text), _FULL_RUNNER.search(text)
    minimum, loader = _MIN_RUNNER.search(text), _LOADER_VERSION.search(text)
    alternatives = _VERSION_CHOICES.search(text)
    release=_plain_proof(record.get("release",""))
    stock,first_run=_STOCK_HOST.search(release),_FIRST_RUN.search(release)
    family,menu=_FAMILY.search(release),_MENU_HOST.search(release)
    game = {next(x for x in found if x) for found in _GAME_VERSION.findall(text)}
    checked, missing, conflicts = set(),set(),set()
    def need(key, valid, *, contradicted=False):
        (checked if valid else missing).add(key)
        if not valid and contradicted:
            conflicts.add(key)
    kind = None
    if stock and first_run:
        kind = "stock"
    elif family and menu:
        kind = "menu"
        game.update(value for value,_ in _FAMILY.findall(text))
    elif runner and _MANUAL_BLOCK.search(text):
        kind = "folders"
    elif full and re.search(r"(?i)\bmerge .{0,30}scripts folder into the game root",text):
        kind = "merge"
    elif minimum and re.search(r"(?i)\bwith its own installer\b",text):
        kind = "single"
    elif loader and re.search(r"(?i)\bsupported title build\b",text):
        kind = "host"
    elif alternatives:
        kind = "alternatives"
        game.add(alternatives[1])
    if not kind:
        return None
    engine_name = (alternatives[2] if kind=="alternatives" else
                   {"folders":runner,"merge":full,"single":minimum,"host":loader,
                    "stock":first_run,"menu":menu}[kind][1]).casefold()
    engine_ver = _version_tuple(runtime.get(engine_name))
    need("loader",runtime.get("loader") is True)
    need("engine",bool(engine_ver) and engine_name not in {"game","launcher","components","lmb","env","enabled"})
    # Une version de pilote « testée avec » n'est ni un minimum ni une limite haute.
    # En revanche, tout numéro de jeu explicite doit coïncider exactement.
    if kind=="stock":
        # Le numéro d'image n'est pas la version commerciale. Une autre
        # distribution non mentionnée n'est pas une incompatibilité avérée.
        actual=runtime.get("gameBuild")
        need("numericBuild",type(actual) in {int,str} and str(actual)==stock[1])
        need("stockHost",runtime.get("host")==stock[2].casefold() and runtime.get("stockHost") is True)
        need("initialRun",runtime.get("initialRun") is True)
        need("minimum",bool(engine_ver) and engine_ver>=_version_tuple(first_run[2]),
             contradicted=bool(engine_ver) and engine_ver<_version_tuple(first_run[2]))
        for component in re.findall(r"(?i)\bfolder that contains ([\w.-]+\.dll)\b",release):
            proof=runtime.get("components")
            need("hostFiles",isinstance(proof,dict) and proof.get(component.casefold()) is True)
        if re.search(r"(?i)\bmove older .{1,60} files out of your mods folders, or disable them\b",release):
            need("migration",False)
    elif kind=="host":
        need("testedTag",bool(record.get("tag")) and runtime.get("testedTag")==record["tag"])
        need("game",bool(_version_tuple(runtime.get("game"))) and (not game or game=={runtime["game"]}))
        if re.search(r"(?i)\bdoes not already ship a native\b",text):
            need("nativeConflict",runtime.get("nativeConflict") is False,
                 contradicted=runtime.get("nativeConflict") is True)
    else:
        actual=runtime.get("game")
        exclusive=bool(_EXCLUSIVE_BUILD.search(text) or
                       re.search(r"(?i)\bon any other build it turns\s+itself off\b",text))
        need("game",bool(_version_tuple(actual)) and game=={actual},
             contradicted=bool(_version_tuple(actual)) and len(game)==1 and exclusive and actual not in game)
    for engine,version in _MIN_RUNNER.findall(text)+_LOADER_VERSION.findall(text):
        need("minimum",engine.casefold()==engine_name and bool(engine_ver) and engine_ver>=_version_tuple(version),
             contradicted=engine.casefold()==engine_name and bool(engine_ver) and engine_ver<_version_tuple(version))
    for engine, version in _FULL_RUNNER.findall(text):
        need("exact",engine.casefold()==engine_name and engine_ver==_version_tuple(version))
    if kind=="single":
        need("managed",runtime.get("managed") is True)
        if re.search(r"(?i)\bmenu kit and the script runner\b",text):
            need("kit",runtime.get("kitVerified") is True)
            need("kitEnabled",runtime.get("kitEnabled") is True)
    if kind=="menu":
        need("host",bool(_version_tuple(runtime.get("lmb"))) and runtime.get("host","lmb")=="lmb"
             and family[2].casefold()=="larp")
        need("menu",runtime.get("kitVerified") is True)
        need("kitEnabled",runtime.get("kitEnabled") is True)
        for excluded,version in _UNSUPPORTED_HOST.findall(text):
            tag=str(record.get("tag","")).lstrip("vV")
            if (runtime.get("host")==excluded.casefold() and _version_tuple(tag)
                    and (tag==version or tag.startswith(version+"."))):
                need("host",False,contradicted=True)
        for mod in _INCOMPATIBLE_MODULE.findall(text):
            present=_module_present(runtime,mod,running=True)
            need("incompatibleModule",present is False,contradicted=present is True)
        if re.search(r"(?i)\bgo through the setup\b",text):
            need("userSetup",False)
    if kind=="alternatives":
        need("versionList",engine_ver in (_version_tuple(alternatives[3]),_version_tuple(alternatives[4])))
        for name in re.findall(r"(?i)\bremove ([\w -]{1,60}) if you have it\b",text):
            present=_module_present(runtime,name)
            need("removal",present is False,contradicted=present is True)
    if kind=="merge":
        need("hostClosed",runtime.get("hostClosed") is True)
    backup = bool(re.search(r"(?i)\b(?:back up|backup|sauvegarde[rz]?)\b.{0,85}\b(?:scripts|save\w*|profile\w*|progress\w*)\b",text))
    if backup:
        need("backup",runtime.get("backup") is True or (kind!="merge" and runtime.get("saveBackup") is True
             and not re.search(r"(?i)\b(?:back up|backup)\b.{0,100}\b(?:scripts|profiles?|hidden)\b",text)))
    if kind=="folders":
        for value in _RUNNER.findall(text):
            need("engine",value.casefold()==engine_name)
        need("host",bool(_version_tuple(runtime.get("lmb"))))
        proof = runtime.get("components",{})
        enabled = runtime.get("enabled",{})
        if not isinstance(proof,dict) or not isinstance(enabled,dict):
            need("component",False)
            proof,enabled={},{}
        requires = re.findall(r"(?ims)^#{1,6}\s*(?:requirements?|prérequis)\s*$"
                              r"(.+?)(?=^#{1,6}\s|\Z)", text)
        need("requirements",bool(requires))
        for body in requires:
            for name in re.findall(r"(?i)\b([\w.-]+\.(?:dll|asi|ini))\b",body):
                need("component",proof.get(name.casefold()) is True)
            for name in re.findall(r"(?i)\b([\w.-]+\.asi)\)?\s+enabled\b",body):
                need("enabled",enabled.get(name.casefold()) is True)
            for version in re.findall(rf"(?i)\b{re.escape(engine_name)}\s+v?({_NUMBER})\s+or (?:newer|later)\b",body):
                need("minimum",bool(engine_ver) and engine_ver>=_version_tuple(version),
                     contradicted=bool(engine_ver) and engine_ver<_version_tuple(version))
        route = _MANUAL_BLOCK.search(text)[1]
        for name in re.findall(r"(?i)\b([\w.-]+\.(?:dll|ini))\b",route):
            need("hostFiles",proof.get(name.casefold()) is True)
        for name in re.findall(r"(?i)\band its ([\w.-]+\.dll)\b",text):
            need("component",proof.get(name.casefold()) is True)
        need("root",bool(re.search(r"(?i)\blmb\s*:\s*(?:the\s+)?bin\s+(?:directory|folder)\b",route)))
    return dict(kind=kind,verified=sorted(checked-missing),missing=sorted(missing),backup=backup,
                conflicts=sorted(conflicts))


def _diagnosis(record, runtime, proof, dependencies, complete, intermediate):
    """Les compatibilités et les dépendances sont deux constats distincts.

    Ni une copie réussie, ni la présence d'un dossier, ni une recommandation
    distante ne constituent une preuve d'exécution ou de compatibilité.
    """
    runtime=runtime if isinstance(runtime,dict) else {}
    if (not complete or record.get("default") or record.get("withdrawn") or record.get("missing")
            or record.get("wikiComplete") is False
            or any(not item.get("complete") or item.get("withdrawn") for item in intermediate)):
        return "unknown","unknown"
    if not proof:
        # Pour une consigne simple, ne retenir comme contradiction que
        # l'échec d'un minimum explicite, jamais une version non mentionnée.
        eligible=bool(dependencies)
        for line in dependencies:
            hit=_DEPENDENCY.fullmatch(line.strip(" #*-\x60"))
            if hit and (hit[2] or hit[4]):
                current=_version_tuple(runtime.get(hit[1].casefold()))
                minimum=_version_tuple(hit[3])
                if current and minimum and current<minimum:
                    return "unknown","conflict"
            eligible &= _verified_requirement(line,runtime)
        if dependencies:
            return "unknown","verified" if eligible else "unknown"
        # Un guide absent ne documente même pas l'absence de prérequis.
        text=_proof_text(record)
        return "unknown","none" if text.strip() and not DEPS.search(text) else "unknown"
    missing=set(proof["missing"])
    verified=set(proof["verified"])
    conflicts=set(proof.get("conflicts",()))
    # Une liste de versions sans mention exclusive ne préjuge pas du
    # fonctionnement d'une version plus récente ou non répertoriée.
    compatibility={"game","host","numericBuild","stockHost","engine","minimum","exact",
                   "versionList","nativeConflict","incompatibleModule","removal","testedTag","env"}
    required={"engine","loader","minimum","exact","versionList","hostFiles","component","enabled",
              "kit","menu","kitEnabled","managed","env","requirements"}
    if "kit" in verified:
        # Le contenu du kit est attesté. La méthode d'installation du moteur
        # reste un contrôle distinct et continue à interdire la copie.
        required.discard("managed")
    compatible="unknown" if missing & compatibility else "documented"
    satisfied="unknown" if missing & required else "verified"
    if proof["kind"] not in {"stock","menu","alternatives"} and "procedure" in missing:
        # Une consigne inconnue peut porter sur un prérequis supplémentaire.
        satisfied="unknown"
    if record.get("wiki") or intermediate:
        compatible=satisfied="unknown"
    if conflicts & compatibility:
        compatible="conflict"
    if conflicts & required:
        satisfied="conflict"
    return compatible,satisfied


def _manual_files(text, names, proposed, ignored):
    """Confronter la liste de copie de l'auteur à chaque fichier, y compris les réglages."""
    blocks = _MANUAL_BLOCK.findall(text)
    if len(blocks)!=1 or not re.search(r"(?i)\bcopy the .{0,55}folders? from this zip\b",blocks[0]):
        return []
    counts = re.findall(r"(?i)\bcopies the (?:(\d{1,4}) )?files? below, nothing else\b",text)
    expected = [n.casefold() for n in _EXPLICIT_FILES.findall(blocks[0])]
    if (len(counts)!=1 or len(expected)!=int(counts[0] or 1) or len(set(expected))!=len(expected)
            or not any(name.endswith(".asi") for name in expected)):
        return []
    if re.search(r"(?i)\b(?:run|execute|edit|rename|reboot|enable|disable|install|"
                 r"delete|remove|move|reset|update|also copy|then copy)\b",blocks[0]):
        return []
    result = []
    sources = []
    by_name = {r["source"]:r.get("destination") for r in proposed}
    for name in names:
        shape = classify(name)
        if not shape:
            if (name not in ignored and not _document(name) and
                    PurePosixPath(name).suffix.casefold() not in {".txt",".h",".c",".hpp",".cpp",".def",".rs"}):
                return []
            if by_name.get(name):
                return []
            result.append(dict(source=name,exclude=True))
            continue
        method,rest = shape
        rel = (method+"/"+rest).casefold()
        ext=PurePosixPath(rel).suffix
        if (rel not in expected or ext not in {".asi",".luau",".txt",".ini"} or
                any(part.endswith(".data") for part in rel.split("/"))):
            return []
        dest=(PurePosixPath(DEST[method])/PurePosixPath(rest).parent).as_posix()
        # Le mot « profils » dans un nom de composant n'autorise jamais la
        # copie de sauvegardes. Seul un modèle homonyme du module et listé
        # explicitement dans le guide est accepté. Le moteur le conserve sur place.
        if by_name.get(name)!=dest and not (ext==".txt" and rel[:-4]+".asi" in expected
                                           and by_name.get(name) is None):
            return []
        sources.append(rel)
        result.append(dict(source=name,destination=dest))
    return result if sorted(sources)==sorted(expected) else []


def _extra_constraints(record, text, requirements, citations):
    """Ne pas confondre une voie alternative documentée avec une levée de restriction."""
    known = requirements["kind"]
    body = text
    if known=="merge":
        body = re.sub(r"(?i)see the upgrade and rollback instructions before upgrading a customized copy\.", "",body)
    if known=="host":
        body=re.sub(r"(?i)\bbyte prechecks safely disable the plugin\b","",body)
    if known=="single":
        body=re.sub(r"(?i)\band install it first, with its own installer:", "",body)
    if _HARD_OPERATION.search(body) or re.search(
            r"(?i)\b(?:[a-z]:[/\\]|regedit|run as admin|change permissions|chmod|visit a website|"
            r"paste.{0,30}terminal|do not merge|remove old|disable other|manually edit)\b",body):
        return True
    for line in body.splitlines():
        if (re.search(r"(?i)\bback up\b",line) and (not requirements["backup"] or not re.search(
                r"(?i)\bback up (?:your )?(?:entire )?(?:game )?(?:saves?|scripts|profiles?)\b",line))):
            return True
        if re.match(r"(?i)^[\s#\-0-9.:>]*(?:delete|remove|upgrade|update|move|enable|disable|"
                    r"execute|launch|call|changer|effacer|déplacer|supprimer|désactiver)\b",line):
            return True
        if re.search(r"(?i)\brun\s+[\w.-]+",line) and known!="folders":
            if known=="host" and re.search(r"(?i)\brun (?:native code inside the host|cargo build)\b",line):
                continue
            if known=="merge" and re.search(r"(?i)\brun (?:Get-FileHash|this command from the repository root)\b",line):
                continue
            if known=="single" and re.search(r"(?i)\bdoes not run without\b",line):
                continue
            return True
        if known!="environment" and re.match(r"(?i)^[\s#\-0-9.:>]*(?:copy|copie[rz]?)\b",line) and not (
                known=="folders" and re.search(r"(?i)\bcopy the .{0,55}folders? from this zip\b",line)):
            return True
    if known in {"host","merge","single"}:
        # Une dépendance de compilation n’est pas un prérequis du binaire.
        # Tout autre prérequis doit avoir une preuve identifiée ci-dessus.
        engine,minimum=_MIN_RUNNER.search(text).groups() if known=="single" else ("","")
        for doc in [*record.get("docs",{}).values(),record.get("release","")]:
            content=re.sub(r"(?ims)^#{1,6}\s*Build(?: from source)?[ \t]*\n.*?(?=^#{1,6}\s|\Z)","",_plain_proof(doc))
            for line in content.splitlines():
                if not DEPS.search(line):
                    continue
                if known=="host" and re.fullmatch(r"(?i)#+ compatibility & requirements",line):
                    continue
                if known=="merge" and (re.fullmatch(
                         r"(?i)(?:\d+\. download [\w.-]+\.zip and SHA256SUMS\.txt from the release assets\. "
                         r"The automatic source archives are for development\. )?No installer is required\.",line.strip()) or
                         re.fullmatch(rf"(?i)Windows · [\w -]{{1,40}} v?{_NUMBER} · Full [\w-]+ v?{_NUMBER} "
                                      r"runner required separately",line.strip())):
                    continue
                if known=="single" and (re.fullmatch(rf"(?i)#+ requires {re.escape(engine)}",line)
                        or re.fullmatch(
                        rf"(?i)requires {re.escape(engine)} {re.escape(minimum)} or (?:later|newer), "
                        rf"installed with its own installer\. game build {_NUMBER} only\.", line.strip())
                        or re.fullmatch(
                        rf"(?i)\d+\. required: install {re.escape(engine)} {re.escape(minimum)} or (?:later|newer), "
                        r"with its own installer\.(?: It goes in the folder of [\w \-.,']+)?",line.strip())):
                    continue
                return True
    if known=="folders":
        name = _RUNNER.search(text)[1]
        text=re.sub(rf"(?i)(needs version {_NUMBER} or)\n[ \t]+(newer of this mod\b)",r"\1 \2",text)
        # La voie de copie doit être autonome. Le code de compilation et
        # l'outil d'installation peuvent rester dans l'archive pour lecture.
        # Tout autre ordre de copie ou d'exécution dans le guide est suspect.
        for doc in record.get("docs",{}).values():
            plain=_plain_proof(doc)
            for block in _MANUAL_BLOCK.findall(plain):
                plain=plain.replace(block,"\n")
            for line in plain.splitlines():
                if (re.search(r"(?i)\bcopy\b",line) and not re.fullmatch(
                        r"(?i)[\s-]*your own copy of the game\.",line)):
                    return True
                if re.search(r"(?i)\b(?:run|double.click)\b",line) and not re.search(
                        r"(?i)\b(?:close the game, run(?: [\w.-]+\.cmd, pick your install.*)?$|"
                        r"double.click [\w.-]+\.cmd\b|run src/[\w.-]+\.bat, which produces\b)",line):
                    return True
                if re.search(r"(?i)\b(?:setup|command|cmd|powershell|\.ps1|\.bat)\b.{0,50}\b(?:before|first|run|execute)\b",line):
                    return True
        for line in text.splitlines():
            if not re.search(r"(?i)\b(?:needs?|requires?|required|prerequisite|dependency|"
                             r"necessary|requis\w*|dépendance\w*|nécessit\w+)\b",line):
                continue
            lower = line.strip()
            if re.search(r"(?i)\bneeds version\s+("+_NUMBER+r") or newer of this mod\b",lower):
                requested=re.search(r"(?i)\bneeds version\s+("+_NUMBER+r") or newer of this mod\b",lower)[1]
                version=_version_tuple(str(record.get("tag","")).lstrip("vV"))
                if (version and version>=_version_tuple(requested) and len(re.findall(
                        r"(?i)\b(?:needs?|requires?|required|prerequisite|dependency)\b",lower))==1):
                    continue
            if re.search(rf"(?i)\bneeds (?:[\w -]{{1,32}}) v?{_NUMBER} with {re.escape(name)}"
                         r"(?: and its [\w.-]+\.dll)?[.]?$",lower) and len(re.findall(
                         r"(?i)\b(?:needs?|requires?|required|prerequisite|dependency)\b",lower))==1:
                continue
            return True
        for line in _plain_proof(record.get("release","")).splitlines():
            if re.search(r"(?i)\bcopy\b",line) and not (
                    len(re.findall(r"(?i)\bcopy\b",line))==1 and
                    re.search(r"(?i)\bor copy (?:plugins/[\w.-]+\.asi by hand|the plugins folder|the files by hand)\b",line)):
                return True
        for section in re.findall(r"(?ims)^#{1,6}\s*(?:requirements?|prérequis)\s*$"
                                  r"(.+?)(?=^#{1,6}\s|\Z)",text):
            for line in section.splitlines():
                val = line.strip(" *-")
                if not val:
                    continue
                if (re.fullmatch(rf"(?i)[\w -]{{1,35}} v?{_NUMBER}, played on PC with a runner that loads "
                                 rf"{re.escape(name)}(?: \([\w ,.]+\))?[.]?",val)
                        or re.fullmatch(rf"(?i){re.escape(name)} with its [\w.-]+\.dll(?: \(it is in the "
                                        rf"{re.escape(name)} package\))?[.]?(?: Tested with {re.escape(name)} "
                                        rf"{_NUMBER}[,.]?)?",val)
                        or re.fullmatch(rf"(?i){re.escape(name)} {_NUMBER} or newer, with its "
                                        r"Luau runtime \((?:plugins/)?[\w.-]+\.asi\) enabled\.",val)
                        or re.fullmatch(rf"(?i)(?:{_NUMBER} )?and {_NUMBER}\.(?: The Luau runtime is not needed\.)?",val)
                        or re.fullmatch(r"(?i)(?:The Luau runtime is not needed|Your own copy of the game|"
                                        r"A keyboard, to type names)\.",val)
                        or re.fullmatch(r"(?i)(?:feedback )?welcome\.",val)
                        or re.match(r"(?i)^tested in game on\b|^haven't tested\b",val)):
                    continue
                return True
    for entry in citations:
        code = entry["reason"]
        clause = _plain_proof(entry["excerpt"])
        if code in {"merge","replace","asi","dependency"}:
            continue
        if code=="backup" and requirements["backup"]:
            continue
        if code=="uncertain" and re.fullmatch(r"(?i)the luau runtime is not needed\.",clause):
            continue
        if known=="single" and code=="uncertain" and re.match(
                rf"(?i)^this mod does not run without [\w-]+, version {_NUMBER} or later\.",clause):
            continue
        if known=="merge" and code=="uncertain" and re.fullmatch(r"(?i)no installer is required\.",clause):
            continue
        if known=="host" and (
                code=="uncertain" and "byte prechecks safely disable the plugin" in clause.lower()
                or code=="config" and re.fullmatch(r"(?i)#+ option \d+: edit the ini \(all ports\)",clause)):
            continue
        if code=="uncertain" and COSMETIC.match(clause) and not re.search(
                r"(?i)\b(?:install\w*|upgrade|replace|delete|reset|move|rename|run)\b",clause):
            continue
        if code=="config" and re.fullmatch(r"(?i)on update it keeps your settings[.]?",clause):
            continue
        if code=="destination" and re.search(r"(?i)\binstead of fixed positions\b",clause) and not COPY.search(clause):
            continue
        if code=="remove" and re.fullmatch(
                r"(?i)if you want [\w ]{1,75}, close the game and delete plugins/[\w.-]+\.txt[.]?",clause):
            continue
        return True
    return False


def _validated_route(record, names, proposed, ignored, requirements, citations, owned):
    """Ne sélectionner que des destinations calculées localement, jamais le texte d'un chemin."""
    text = _proof_text(record)
    if _extra_constraints(record,text,requirements,citations):
        return [],False
    notes = _plain_proof(record.get("release",""))
    instructions = re.sub(r"(?im)^\s*>.*\bclone the source\b.*\bbuild\b.*$", "", notes)
    if requirements["kind"]=="merge":
        instructions=re.sub(r"(?i)\brun Get-FileHash -Algorithm SHA256 -LiteralPath "
                            r"'[./\w-]+\.zip' in PowerShell\.", "", instructions)
    if re.search(r"(?i)\b(?:install [\w .-]{1,42} first|setup|powershell|execute|launch|rename (?:the |your )?(?:file|folder|directory|\S+\.\w+)|"
                 r"move|chmod|delete existing|uninstall first|install first|requires? a new|symlink|reboot|enable|disable)\b",
                 instructions):
        return [],False
    active=[r for r in proposed if r.get("destination")]
    kind=requirements["kind"]
    if kind!="folders":
        if ignored or not active:
            return [],False
        if kind=="environment":
            relevant=re.sub(r"(?i)\bthere is no need to update if you don't use [\w -]{1,32}\.","",notes)
            if (_TECHNICAL.search(relevant) or DEPS.search(relevant) or WARN.search(relevant)
                    or MANUAL.search(relevant) or INSTRUCTION.search(relevant) or citations):
                return [],False
            return proposed,False
        if kind in {"single","host"}:
            if not all(r["destination"]=="bin/plugins" and PurePosixPath(r["source"]).suffix.lower()
                       in {".asi",".ini"} and _mentions(r["source"],notes) for r in active):
                return [],False
            if sum(r["source"].lower().endswith(".asi") for r in active)!=1:
                return [],False
            if not re.search(r"(?i)\b(?:copy|extract)\b.{0,135}\binto\b.{0,60}\bplugins\b",notes):
                return [],False
            return proposed,False
        if kind=="merge":
            if (owned or not re.search(r"(?i)\bmerge .{0,30}scripts folder into the game root",notes)
                    or not re.search(r"(?i)\bkeep scripts/\.data\b",notes)
                    or not re.search(r"(?i)\bonly matching\b",notes)):
                return [],False
            for rule in active:
                shape=classify(rule["source"])
                if not shape or shape[0]!="scripts" or _role(rule["source"])=="progress":
                    return [],False
            return proposed,False
        return [],False
    if any(n.casefold().endswith((".exe",".msi",".sh",".py",".vbs")) for n in ignored):
        return [],False
    tools={PurePosixPath(n).name.casefold() for n in ignored}
    for line in notes.splitlines():
        if re.search(r"(?i)\b(?:run|execute|launch|invoke)\b",line):
            called=re.findall(r"(?i)\brun\s+([\w.-]+\.(?:bat|cmd))\b",line)
            if (len(called)!=1 or called[0].casefold() not in tools or
                    len(re.findall(r"(?i)\brun\b",line))!=1 or
                    not re.search(r"(?i)\bto (?:install|update)\b",line)):
                return [],False
    routes = _manual_files(text,names,proposed,ignored)
    if not routes:
        return [],False
    # Pour une mise à jour limitée à un ASI, la voie documentée est plus
    # restrictive que l'installation initiale. Garder les autres fichiers gérés.
    only = re.findall(r"(?i)\bto update\b.{0,135}?\bor copy (plugins/[\w.-]+\.asi) by hand\b",notes)
    if only and owned:
        if len(only)!=1:
            return [],False
        allowed = "bin/"+only[0].casefold()
        destinations = {(r["destination"]+"/"+PurePosixPath(r["source"]).name).casefold()
                        for r in routes if r.get("destination")}
        programs = {n for n in destinations if n.endswith((".asi",".luau"))}
        if allowed not in programs or not programs.issubset({p.casefold() for p in _owned_paths(owned)}):
            return [],False
        for rule in routes:
            if rule.get("destination") and (rule["destination"]+"/"+PurePosixPath(rule["source"]).name).casefold()!=allowed:
                rule.pop("destination")
                rule["exclude"]=True
        return routes,True
    return routes,False


def _intermediate_copy(record, names, prior, owned, selection, runtime):
    """Prouver que chaque étape sautée se réduit à la même mise à jour ASI.

    On ne déduit jamais la compatibilité des numéros de version. On relit
    indépendamment les consignes de chaque tag avec les fichiers effectivement
    disponibles dans le paquet cible. Les composants laissés sur place doivent
    être identiques à leur version gérée. Le moteur recontrôle leur présence
    et leurs empreintes au moment de la simulation et de la copie.
    """
    if not (isinstance(owned,dict) and owned and isinstance(runtime,dict) and 0<len(prior)<=12):
        return None
    if any(entry["reason"] in {"missing","migration","step","clean","reset","remove"}
           for entry in _find_steps(record,prior)):
        return None
    proof=runtime.get("payloadProof")
    if not isinstance(proof,dict) or set(proof)!=set(names):
        return None
    if any(not isinstance(sha,str) or not re.fullmatch(r"[a-f0-9]{64}",sha)
           for sha in [*proof.values(),*owned.values()]):
        return None
    existing={k.casefold():v for k,v in owned.items() if isinstance(k,str)}
    if len(existing)!=len(owned):
        return None
    target=analyze(record,names,repo_type="mod",owned=owned,selection=selection,smart=True,runtime=runtime)
    if (not target["smartEligible"] or not target["update"]["asiOnly"]
            or target.get("requirements73",{}).get("kind")!="folders"):
        return None
    copied=[r for r in target["proposedRules"] if r.get("destination")]
    if len(copied)!=1 or not copied[0]["source"].casefold().endswith(".asi"):
        return None
    module=copied[0]["source"]
    programs=set()
    for path in names:
        shape=classify(path)
        if not shape or PurePosixPath(path).suffix.casefold() not in {".asi",".luau"}:
            continue
        rel=(DEST[shape[0]]+"/"+shape[1]).casefold()
        if rel in programs or rel not in existing or path!=module and existing[rel]!=proof[path]:
            return None
        programs.add(rel)
    if not programs or programs!={k for k in existing if PurePosixPath(k).suffix.casefold() in SIMPLE-CONFIG}:
        return None
    tags=set()
    policy=[]
    # Une étape ancienne requérant une manipulation, une migration ou un
    # installateur n'est jamais couverte par l'autorisation de la dernière.
    for step in [*prior,record]:
        tag=step.get("tag")
        notes=_plain_proof(step.get("release") or "")
        if (not isinstance(tag,str) or not TAGS.fullmatch(tag) or ".." in tag or tag in tags
                or step.get("complete") is not True or step.get("default") or step.get("withdrawn")
                or step.get("missing") or step.get("wiki") or step.get("wikiComplete") is False
                or not re.search(r"(?i)\bto update\b.{0,135}\bor copy (?:plugins/[\w.-]+\.asi|the files) by hand\b",notes)
                or re.search(r"(?i)\b(?:intermediate|migration|before updating|install first|"
                             r"previous release|previous version|in order|mandatory|first update|"
                             r"version intermédiaire|étape obligatoire|avant de mettre à jour)\b",notes)):
            return None
        tags.add(tag)
        info=analyze(step,names,repo_type="mod",smart=True,runtime=runtime,
                     selection=selection if step is record else None)
        if (not info["smartEligible"] or info.get("requirements73",{}).get("kind")!="folders"
                or info["update"]["blockAuto"] or info["update"]["codes"]):
            return None
        # La voie de mise à jour est parfois plus restrictive que
        # l'installation initiale et doit cibler le même composant.
        only=re.findall(r"(?i)\bor copy (plugins/[\w.-]+\.asi) by hand\b",notes)
        if only and (len(only)!=1 or "bin/"+only[0].casefold() not in programs
                     or PurePosixPath(only[0]).name.casefold()!=PurePosixPath(module).name.casefold()):
            return None
        policy.append((tag,info["guideHash"],info["proposedRules"]))
    if any(rules!=policy[-1][2] for _,_,rules in policy):
        return None
    target["requirements73"]["verifiedSteps"]=len(prior)
    target["instructionHash"]=digest([target["instructionHash"],policy,sorted(existing.items()),sorted(proof.items())])
    target["guideHash"]=smart_hash(target)
    return target


def analyze(record, names=(), *, repo_type=None, intermediate=(), owned=(), selection=None, smart=False,
            runtime=None):
    names = sorted("/".join(_parts(n)) for n in names)
    assets = sorted(set(record.get("files", ())))
    smart_requested = smart is True
    smart = smart_requested and repo_type in (None,"mod")
    original = dict(record.get("docs",{}))
    if record.get("release"):
        original["Notes de publication"] = record["release"]
    profile=None
    if smart:
        intermediate=list(intermediate)
        if intermediate and owned:
            verified=_intermediate_copy(record,names,intermediate,owned,selection,runtime)
            if verified:
                return verified
        record = _procedure_record(record)
        intermediate = [_procedure_record(prior) for prior in intermediate]
        profile=_host_profile(record,names,runtime,selection)
        if profile:
            record=dict(record,docs={next(iter(record["docs"])):profile[0]})
    docs = dict(record.get("docs", {}))
    if record.get("release"):
        docs["Notes de publication"] = record["release"]
    text = "\n".join(docs.values())
    steps, deps, warnings, policy, evidence, nonstandard, manual, truncated, actionable, hints = _instructions(docs, assets)
    citations = _find_steps(record, intermediate)
    signals = {c["reason"] for c in citations}
    alerts = set()
    if smart:
        if _checksum_conflict(record):
            alerts.add("conflict")
        if profile:
            evidence.add("mods")
        if record.get("wikiComplete") is False:
            alerts.add("missing")
        if wiki := record.get("wiki"):
            # Un Wiki n’est pas épinglé à la version. Il peut invalider une
            # consigne du tag, mais jamais autoriser à lui seul une destination.
            _, wd, ww, wp, wt, wi, wm, cut, _, wh = _instructions(wiki,assets)
            for citation in _find_steps({"docs":wiki,"tag":record.get("tag","")},()):
                if citation["reason"] not in signals and citation["reason"] not in {"merge","replace"}:
                    alerts.add("uncertain")
                    citations.append(citation)
            if (wt-evidence) or wi or set(wh)-set(hints):
                alerts.add("conflict")
            if wm and not manual:
                alerts.add("uncertain")
            truncated |= cut or len(text)+sum(len(s) for s in wiki.values())>240000
            deps.extend(d for d in wd if d not in deps)
            warnings.extend(w for w in ww if w not in warnings)
            policy.extend(wp)
            docs.update(wiki)
            original.update(wiki)
        # La lecture d'un guide ne suffit jamais à conférer des droits de copie.
        if record.get("withdrawn") or record.get("missing"):
            alerts.add("missing")
        if any(OPTIONAL.search(n) for n in names):
            alerts.add("selection")
        if any(re.search(r"(?i)\b(?:delete|remove|supprim\w*|retir\w*|effac\w*)\b", line)
               and not _signals(line) for line in steps):
            alerts.add("uncertain")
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
    declared=tuple(deps)
    if smart and deps and runtime:
        deps = [d for d in deps if not _verified_requirement(d,runtime)]
        if not deps:
            citations = [c for c in citations if c["reason"]!="dependency" or
                         not _verified_requirement(c["excerpt"],runtime)]
            signals = {c["reason"] for c in citations}
    complete = (bool(record.get("complete")) and not truncated and len("\n".join(original.values())) <= 240000
                and len(original.get("Notes de publication","")) <= 60000 and len(assets) <= 40)
    usable = [n for n in names if PurePosixPath(n).suffix.lower() not in IGNORE and not OPTIONAL.search(n)]
    scripts = [n for n in names if PurePosixPath(n).suffix.lower() in SCRIPTS]
    script_assets = [n for n in assets if PurePosixPath(n).suffix.lower() in SCRIPTS]
    ignored = []
    tagged_docs = {key:value for key,value in docs.items() if key not in record.get("wiki",{})}
    alternative = smart and _archive_alternative(names,scripts,tagged_docs)
    conditional = smart and _conditional_manual(names,scripts,text)
    if (smart and (alternative or conditional or _manual_route(names, scripts, tagged_docs, steps))
            and not any("script" in _signals(line) for prior in intermediate
                        for body in [prior.get("release",""), *prior.get("docs",{}).values()]
                        for line in _relevant_lines(body))):
        ignored, scripts = scripts, []
        citations = [c for c in citations if c["reason"]!="script"]
        signals.discard("script")
        if conditional or re.search(r"(?i)\bmanual fresh install\b", text):
            alerts.add("uncertain")
    instructions = "\n".join(steps)
    documented = [n for n in scripts if _mentions(n, instructions)]
    configs = [n for n in usable if PurePosixPath(n).suffix.lower() in CONFIG]
    structured = {shape[0] for n in usable if (shape := classify(n))}
    separate = bool(smart and script_assets and names and not scripts and _MANUAL_TEXT.search(text)
                    and any(re.search(r"(?i)\bmanual(?:[-_ ]?install(?:ation)?)?\.(?:zip|7z|rar)$",s.replace("_"," "))
                            for s in assets))
    if separate:
        alerts.add("selection")
    scripted = bool(scripts or ((script_assets and not separate) or SHELL.search(instructions))
                    and not ignored or "script" in signals)
    manual_subset = _published_folder(record,names,scripts) if smart and scripted else None
    if manual_subset:
        # Le comparatif du paquet reste utile lorsque le guide général décrit
        # aussi un lanceur. Ne jamais lever l'interdiction de copie dans ce cas.
        scripted = False
        alerts.update(("script","uncertain"))
    kind = "indéterminé"
    independent = re.search(r"(?i)\b(library|framework|software development kit|developer toolkit|standalone application|bibliothèque|command.line tool)\b", text)
    if (re.search(r"(?i)\b(mods?|modding|plugins?|modification|game|jeu|asi loader)\b", text)
            or structured or any(n.lower().endswith(".asi") for n in [*names, *assets])):
        kind = "mod probable"
    elif independent:
        kind = "autre projet probable"
    browser_tool = bool(re.search(r"(?i)\b(browser extension|extension (?:de|pour) navigateur)\b",text)
                        and re.search(r"(?i)\b(firefox|chrome|safari|chromium|manifest\.json)\b",text))
    if smart and any(PurePosixPath(n).name.casefold()=="manifest.json" and not classify(n) for n in names):
        browser_tool = True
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
    anchored = False
    if method not in ("download","script"):
        if profile:
            proposed,issues,anchored=profile[1],set(),True
        elif smart:
            proposed, issues, anchored = _smart_rules(sorted(manual_subset) if manual_subset else names,
                                                       method, evidence, owned, lua, "asi" in signals,
                                                       text_files, ignored)
            if manual_subset:
                proposed.extend(dict(source=n,exclude=True) for n in names if n not in manual_subset)
                proposed.sort(key=lambda r:r["source"])
        else:
            proposed, issues = _mapping(names, method, evidence, owned, lua, "asi" in signals,
                                        repo_type=="mod", text_files)
        alerts.update(issues)
        if (repo_type=="mod" or smart) and (not nonstandard or smart):
            targets = {key for key, prefix in DEST.items() for rule in proposed
                       if rule.get("destination")==prefix or rule.get("destination","").startswith(prefix+"/")}
            if targets and (method=="manual" or smart and method=="multi") and (smart or not (set(hints)-targets)):
                method = next(iter(targets)) if len(targets)==1 else "multi"
                confidence,reason = "medium","structure"
                explanation = "Règles proposées selon les composants et l’arborescence. À valider sur le PC."
        if method=="manual":
            proposed = []
    if (method=="manual" and not hints and re.search(
            r"(?i)\b(?:plugins?|scripts?)\s+(?:directory|folder)\b",text)):
        explanation+=" Un dossier est cité, mais sa racine doit être confirmée sur le PC."
    if smart:
        # L'ordre de conserver les réglages est satisfait par l'invariant du moteur.
        # Toute autre manipulation reste bloquante, même sur une ligne voisine.
        def extra_action(line):
            if _KEEP_CONFIG.fullmatch(line.strip("#*- ")):
                return False
            if ignored and (_INSTALLER_FILE.search(line) or "script" in _signals(line)):
                return bool(re.search(r"(?i)\b(?:edit|rename|reboot|enable|disable|modify|chmod|regedit)\b",line))
            plain = re.sub(r"(?i)\b(?:overwrit\w*|remplac\w*|replac\w*|merg\w*|fusionn\w+)\b","",line)
            return bool(MANUAL.search(plain) or OPTION.search(plain))
        manual = any(extra_action(line) for line in steps)
        if manual or nonstandard:
            alerts.add("uncertain")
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
    eligible = False
    requirements = None
    if smart:
        destinations = {k for rule in proposed for k,dst in DEST.items()
                        if rule.get("destination")==dst or rule.get("destination","").startswith(dst+"/")}
        components = [rule["source"] for rule in proposed if rule.get("destination") and
                      PurePosixPath(rule["source"]).suffix.casefold() in {".asi",".luau",".lua",".dll",".pak"}]
        explicit = bool(actionable or re.search(r"(?i)\b(?:larp(?:morebetter)?|lmb|asi loader)\b",text)
                        or (any(COPY.search(line) or "merge" in _signals(line) for line in steps)
                            and (hints or ignored or structured)))
        anchored |= any(PurePosixPath(n).suffix.casefold()==".asi" for n in components)
        if ("asi" in signals and (len(components)!=1 or any(
                PurePosixPath(n).suffix.casefold() not in CONFIG | {".asi"} and
                not _document(n) and _role(n)!="progress" for n in usable))):
            alerts.add("selection")
        if (evidence and destinations!=evidence or set(hints)-destinations):
            alerts.add("conflict")
        eligible = bool(method in (*DEST,"multi") and components and complete and not record.get("default")
                        and not (alerts or deps or warnings or manual or independent or scripted)
                        and not signals - {"merge","replace","asi"} and text.strip()
                        and (explicit or ("asi" in signals and anchored))
                        and (kind=="mod probable" or repo_type=="mod")
                        and (anchored or actionable)
                        and (len(payloads)<=1 or confirmed))
        if complete and not record.get("default") and method in (*DEST,"multi") and not browser_tool:
            requirements = profile[2] if profile else _requirements(record,names,runtime)
        if requirements:
            routes, asi_only = _validated_route(record,names,proposed,ignored,requirements,citations,owned)
            if not routes:
                requirements["missing"].append("procedure")
            if intermediate:
                requirements["missing"].append("history")
            if (not requirements["missing"] and not (alerts-{"uncertain"})
                    and not (record.get("wiki") or script_assets or scripted or independent)
                    and not (len(payloads)>1 and not confirmed)
                    and (not selection or confirmed) and not record.get("withdrawn")):
                proposed=routes
                policy.append(("requirements73",requirements))
                # Conserver le texte d'origine et les indices dans le diagnostic
                # local. Une opération désormais prouvée n'est plus un blocage.
                requirements["resolved"]=sorted(signals)
                citations=[c for c in citations if c["reason"] in ("replace","merge","asi")]
                if asi_only:
                    alerts.add("asi")
                alerts.discard("uncertain")
                deps,warnings=[],[]
                eligible=True
            else:
                alerts.add("uncertain")
                eligible=False
        if eligible:
            confidence, reason, kind = "high","structure","mod probable"
            explanation = ("Le guide et les composants locaux concordent. Les fichiers personnels sont conservés."
                           + (" Installation manuelle documentée, installateur écarté." if ignored else ""))
        elif confidence=="high":
            confidence="medium"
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
                guide="\n\n".join(f"{n}\n{v}" for n, v in original.items())[:240000],
                guideHash=signature, files=list(names), proposedRules=proposed, luaConfirmed=lua)
    result["compat73"],result["deps73"]=_diagnosis(record,runtime,requirements,declared,complete,intermediate)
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
    if smart:
        if requirements:
            result["requirements73"]=requirements
        result.update(smartEligible=eligible and result["safe"], ignoredInstallers=ignored)
        # Lier le résultat de l'analyse à ses règles exactes. Une suggestion ou
        # un ajustement manuel fabriqué ensuite reste soumis au contrôle du PC.
        result["instructionHash"] = result["guideHash"]
        result["guideHash"] = smart_hash(result)
    elif smart_requested:
        result.update(smartEligible=False, ignoredInstallers=[])
    return result


def smart_hash(info):
    return digest([info.get("instructionHash"),"7.3",info.get("proposedRules"),info.get("ignoredInstallers"),
                   info.get("smartEligible"),info.get("luaConfirmed")])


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
