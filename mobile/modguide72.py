"""Analyse locale de guides non fiables. Aucune instruction n'est exécutée."""
import hashlib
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
SIMPLE = {".asi", ".dll", ".ini", ".json", ".xml"}
SCRIPTS = {".cmd", ".bat"}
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
DOC = re.compile(r"(?i)(?:docs?/)?(?:readme|install(?:ation)?|setup|install[-_]guide)(?:\.en)?\.(?:md|txt|rst)")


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
    result = {"docs": {}, "release": "", "default": False, "complete": True, "files": []}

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
    for name in sorted(names)[:8] if names else ["README.md","INSTALL.md","docs/installation.md"]:
        text = query(raw+ref+"/"+name)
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


def classify(path):
    """Les racines explicites priment sur un éventuel dossier enveloppe."""
    pieces = _parts(path)
    for skip in (0, 1):
        for method, name in DEST.items():
            stop = skip + len(name.split("/"))
            if len(pieces) > stop and "/".join(pieces[skip:stop]).casefold() == name:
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
    if suffix not in SIMPLE | {".zip", ".rar", ".7z"}:
        return name
    return VERSIONED.sub(lambda m: m["sep"] + "{version}", name[:-len(suffix)]) + suffix


def _relevant_lines(contents):
    """Séparer la compilation du code source de l'installation d'une publication."""
    build_level = 0
    for raw in contents.splitlines():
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


def _instructions(docs, assets):
    steps, deps, warnings, policy, evidence = [], [], [], [], set()
    nonstandard, manual, truncated, actionable = False, False, False, False
    hints = set()
    replacements = {a: _asset_key(a) for a in assets[:40] if _asset_key(a) != a}
    for document, contents in docs.items():
        section = ""
        if any(len(line) > 1200 for line in contents.splitlines()):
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
            dependency = section == "deps" or DEPS.search(clean)
            warning = section == "warning" or WARN.search(clean)
            special = MANUAL.search(clean) or OPTION.search(clean)
            operation = COPY.search(clean)
            if (COSMETIC.search(clean) and not (dependency or warning or operation or SHELL.search(clean)
                                                or METHOD.search(clean))):
                continue
            instruction = section == "install" or operation or INSTRUCTION.search(clean) or SHELL.search(clean)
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


def analyze(record, names=()):
    names = sorted("/".join(_parts(n)) for n in names)
    assets = sorted(set(record.get("files", ())))
    docs = dict(record.get("docs", {}))
    if record.get("release"):
        docs["Notes de publication"] = record["release"]
    text = "\n".join(docs.values())
    steps, deps, warnings, policy, evidence, nonstandard, manual, truncated, actionable, hints = _instructions(docs, assets)
    complete = (bool(record.get("complete")) and not truncated and len(text) <= 240000
                and len(record.get("release") or "") <= 60000 and len(assets) <= 40)
    usable = [n for n in names if PurePosixPath(n).suffix.lower() not in IGNORE and not OPTIONAL.search(n)]
    scripts = [n for n in names if PurePosixPath(n).suffix.lower() in SCRIPTS]
    script_assets = [n for n in assets if PurePosixPath(n).suffix.lower() in SCRIPTS]
    instructions = "\n".join(steps)
    documented = [n for n in scripts if re.search(
        r"(?<![\w.-])" + re.escape(PurePosixPath(n).name) + r"(?![\w.-])", instructions, re.I)]
    configs = [n for n in usable if PurePosixPath(n).suffix.lower() in CONFIG]
    structured = {shape[0] for n in usable if (shape := classify(n))}
    scripted = bool(scripts or script_assets or SHELL.search(instructions))
    kind = "indéterminé"
    independent = re.search(r"(?i)\b(library|framework|software development kit|developer toolkit|standalone application|bibliothèque|command.line tool)\b", text)
    if (re.search(r"(?i)\b(mods?|modding|plugins?|modification|game|jeu|asi loader)\b", text)
            or structured or any(n.lower().endswith(".asi") for n in [*names, *assets])):
        kind = "mod probable"
    elif independent:
        kind = "autre projet probable"
    browser_tool = bool(re.search(r"(?i)\b(browser extension|extension (?:de|pour) navigateur)\b",text)
                        and re.search(r"(?i)\b(firefox|chrome|safari|chromium|manifest\.json)\b",text))
    if browser_tool:
        kind="autre projet probable"
    all_methods = evidence | structured
    method = "manual"
    confidence, reason = "low", "ambiguous"
    explanation = "Aucune destination certaine. Vérifie le guide et les fichiers avant toute copie."
    payloads = [n for n in assets if PurePosixPath(n).suffix.lower() not in IGNORE | {".sha256", ".sha512", ".sig", ".asc"}]
    if browser_tool and not scripted:
        method, reason = "download", "manual"
        explanation = "Extension de navigateur probable. Vérifie la procédure de l’éditeur hors du dossier des mods."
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
        if (actionable and complete and not hints and not record.get("default") and usable and direct and len(payloads) <= 1
                and not (deps or warnings or manual or independent)
                and all(PurePosixPath(n).suffix.lower() in SIMPLE for n in usable)
                and not any(OPTIONAL.search(n) for n in names)):
            confidence = "high"
    elif kind == "autre projet probable":
        method, reason = "download", "manual"
        explanation = "Projet autonome ou bibliothèque possible. Installation automatique non proposée."
    if (method=="manual" and not hints and re.search(
            r"(?i)\b(?:plugins?|scripts?)\s+(?:directory|folder)\b",text)):
        explanation+=" Un dossier est cité, mais sa racine doit être confirmée sur le PC."
    if deps or warnings or manual:
        explanation += " Vérifie les prérequis, avertissements ou étapes manuelles."
        if method != "script":
            reason = "dependency" if deps else "instructions"
    if len(payloads) > 1:
        explanation += " Plusieurs fichiers publiés. Confirme la sélection."
    if record.get("default"):
        explanation += " Le guide de la branche courante peut différer de cette version."
    if not complete:
        explanation += " Sources incomplètes. Validation automatique suspendue."
    if not names:
        explanation += " Contenu local non vérifié."
    source = " · ".join(docs.keys()) or "Aucun guide disponible"
    # Signer les consignes et les fichiers, pas les paragraphes cosmétiques.
    signature = digest([bool(record.get("default")), complete, policy, method,
                        sorted(_asset_key(a) for a in payloads),
                        [_asset_key(n) if n in assets else n for n in names]])
    return dict(method=method, confidence=confidence, explanation=explanation, reason=reason,
                kind=kind, source=source, destination=DEST.get(method, ""), dependencies=deps[:50],
                warnings=warnings[:50], steps=steps[:60], configurations=configs, scripts=scripts,
                scriptAssets=script_assets, documentedScripts=documented, folderHints=hints,
                safe=confidence == "high", complete=complete,
                guide="\n\n".join(f"{n}\n{v}" for n, v in docs.items())[:240000],
                guideHash=signature, files=list(names))


def rules_for(names, method):
    """Construire les règles uniquement à partir de chemins relatifs inventoriés."""
    if method not in DEST and method != "multi":
        return []
    rules = []
    for path in names:
        n = "/".join(_parts(path))
        ext = PurePosixPath(n).suffix.lower()
        if OPTIONAL.search(n) or ext in IGNORE or ext in SCRIPTS:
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
