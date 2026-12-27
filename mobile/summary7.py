"""Résumé local de la V7. Aucun appel de traduction sur le réseau."""
import re
import notes65

REVISION = 2
# Expressions complètes uniquement. Préserver les nombres, noms de fichier et avertissements.
TERMS = (
    (r"Fixed (?:a )?crash (?:on|at) (?:startup|launch)", "Correction d’un plantage au démarrage."),
    (r"Fixed (?:a )?crash when (opening|closing) (?:the )?settings(?: menu)?",
     lambda m: "Correction d’un plantage à " + ("l’ouverture" if m[1].lower() == "opening" else "la fermeture") + " des paramètres."),
    (r"Fixed (?:an? )?(?:issue|bug) (?:with|when) saving settings",
     "Correction d’un problème lors de l’enregistrement des paramètres."),
    (r"(?:Added )?support for ((?:Windows|iOS|Android|Python) [0-9.]*[0-9])",
     lambda m: "Prise en charge de " + m[1] + "."),
    (r"Reduced (memory usage|loading times?|CPU usage) by ([0-9]+(?:[.,][0-9]+)?%)",
     lambda m: "Réduction " + ("de la mémoire utilisée" if m[1].lower().startswith("memory")
                              else "de l’utilisation du CPU" if m[1].lower().startswith("cpu")
                              else "du temps de chargement") + " de " + m[2] + "."),
    (r"(?:Do not|Don't) (delete|overwrite) ([\w.-]+\.[\w]{1,10})",
     lambda m: ("Ne supprimez pas " if m[1].lower() == "delete" else "N’écrasez pas ") + m[2] + "."),
    (r"Back up ([\w.-]+\.[\w]{1,10}) before (?:updating|upgrading)",
     lambda m: "Sauvegardez " + m[1] + " avant la mise à jour."),
    (r"Fixed (?:a )?memory leak", "Correction d’une fuite de mémoire."),
    (r"Improved (?:the )?French translation", "Amélioration de la traduction française."),
)


def normalize(tag, body):
    # Un auteur peut abréger 2.3.0 en 2.3. Ni préversion, ni correspondance de préfixe 2.30.
    text = tag.casefold().removeprefix("v")
    match = re.fullmatch(r"(\d+\.\d+)\.0", text)
    if not match:
        return body
    start = re.compile(r"^(\s*(?:#{1,6}\s+|\*\*)(?:[Vv]|[Vv]ersion )?)" +
                       re.escape(match[1]) + r"(?=\s|[:*]|$)", re.M)
    return start.sub(lambda m: m[1]+text, body)


def translate_line(line):
    for pattern, result in TERMS:
        match = re.fullmatch(pattern + r"\.?", line, re.I)
        if match:
            return result(match) if callable(result) else result
    return None


def summarize(pub):
    body = normalize(pub["tag"], pub["original"])
    # Traduire les formulations non ambiguës avant le passage par le modèle local.
    parts = []
    for line in body.splitlines():
        bullet = re.fullmatch(r"(\s*(?:[-*+•]\s+)?)(.+?)\s*", line)
        if bullet and not line.lstrip().startswith(("#", "**")):
            translated = translate_line(bullet[2].replace(chr(96), ""))
            if translated:
                parts.append(bullet[1] + translated)
                continue
        parts.append(line)
    result, _ = notes65.details(dict(tag_name=pub["tag"], body="\n".join(parts)), True)
    notes = []
    for block in result.split("\n\n"):
        heading, *lines = block.split("\n")
        if heading in notes65.SECTIONS and lines:
            notes.append([heading.split(" ", 1)[1], *(v.removeprefix("• ") for v in lines)])
    return dict(id=pub["id"], notes=notes, revision=REVISION)
