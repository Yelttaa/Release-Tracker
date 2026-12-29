"""Compiler un exemple de publication hors réseau avec le moteur de traduction du projet."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
import notes65

def build():
    record = {
        "tag_name": "v2.5.0",
        "body": """## v2.5.0
### New
- Added support for multiple profiles.
### Fixed
- Fixed a crash on startup.
- La fenêtre conserve sa position après un changement de profil.
### Performance
- Les dossiers déjà analysés sont chargés depuis le cache local.
### Installation
- Conservez le fichier `settings.json` pendant la mise à jour.
## v2.4.0
- Ancienne note à exclure.
"""
    }
    text, _ = notes65.details(record, True)
    groups = []
    for part in text.split("\n\n"):
        header, *items = part.splitlines()
        if header in notes65.SECTIONS and items:
            groups.append([header.split(" ", 1)[1], *(line.removeprefix("• ") for line in items)])
    assert groups and "Ancienne note" not in text and "settings.json" in text
    out = dict(id="sample250", source="r0", tag=record["tag_name"], file="orbite-v2.5.0.zip",
               size=41.8, beta=False, notes=groups,
               original=record["body"].split("## v2.4.0")[0].strip())
    (HERE/"sample.json").write_text(json.dumps(out, ensure_ascii=False, indent=2)+"\n",
                                    encoding="utf-8", newline="\n")

if __name__ == "__main__":
    build()
