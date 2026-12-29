# Release Tracker 7.2 Unified · Développement

La version stable reste la 7.1.5. La branche 7.2 introduit les installations gérées sur Windows et les demandes depuis l’iPhone. Lire le [guide des installations et du retour arrière](docs/INSTALLATIONS.md) avant tout essai. Cette branche ne doit pas remplacer directement le paquet stable.

Release Tracker suit les publications GitHub depuis Windows et une application web installable sur iPhone. Les deux interfaces partagent le même catalogue. Le relais Cloudflare contrôle les dépôts toutes les 30 minutes, y compris lorsque le PC est éteint.

## Utilisation

- **Dépôts** permet de rechercher un projet, gérer le suivi et les favoris, ajuster les préférences et distinguer les versions téléchargées, déclarées et vérifiées.
- **Publications et alertes** donne accès aux notes originales et à leur traduction française lorsqu’elle est disponible. Les notifications peuvent être détaillées, compactes ou confidentielles.
- **Téléchargements** prend en charge les fichiers ASI, DLL, INI, JSON, XML, Lua, Luau, PAK, TXT, ZIP, RAR et 7Z publiés avec une version. Les archives de code source générées par GitHub sont exclues. Une commande distante reste en attente si le PC est déconnecté, dans la limite de sa durée de validité.
- **Installations** permet d’examiner l’inventaire local, d’adopter une installation vérifiée et de vérifier les destinations avant copie. Le type du dépôt sépare les mods, les extensions de navigateur et les autres projets.
- **Paramètres** affiche la version active et permet de régler les transferts et le comportement de l’application.

Windows vérifie les téléchargements. Un fichier individuel garde son nom dans un dossier « Nom - version ». L’extraction des archives dépend du format, des outils disponibles et des préférences. Choisir un dossier de réception distinct de tout dossier de jeu. Aucun fichier téléchargé ne doit être exécuté automatiquement.

## Documentation

- [Installation, vérification et maintenance](docs/README.md)
- [Types de dépôt, choix des fichiers et validation isolée en 7.2](docs/INSTALLATIONS-V72.md)
- [Relais privé, association et notifications sur iPhone](docs/DEPLOIEMENT.md)
- [Synchronisation, installation Windows et retour arrière](docs/UNIFIED.md)

## Organisation du dépôt

| Chemin | Contenu |
| --- | --- |
| [docs/](docs/) | Guides d’installation, d’exploitation et de récupération |
| [tests/](tests/) | Tests de compatibilité Windows, archives et notifications |
| [tools/](tools/) | Recette hors réseau, contrôle Windows et outillage de compatibilité |
| [mobile/](mobile/) | Relais, catalogue partagé, client Unified et manifeste de mise à jour |
| [mobile/public/](mobile/public/) | Ressources déployées de la PWA |
| [mobile/tests/](mobile/tests/) | Tests Python, Node.js, Worker local et parcours Playwright |
| [mobile/tools/](mobile/tools/) | Génération des ressources et laboratoire isolé |
| [mobile/demos/](mobile/demos/) | Serveur local, données fictives et aperçu Qt |

Les modules Windows à la racine et sous `mobile/` conservent leurs chemins pour les lanceurs déjà installés. Le [manifeste stable](mobile/release71.json) et le [manifeste de développement](mobile/release72.json) définissent les fichiers des deux paquets Windows. Le [guide de maintenance](docs/README.md) explique cette contrainte.

## Développement

Sous Windows x64, utiliser Python compatible avec les dépendances Qt épinglées, Node.js 24.14 ou plus récent et Chrome. Depuis la racine du dépôt, dans PowerShell, créer un environnement dédié.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --require-hashes -r requirements-windows.txt
python -m pip install -r tools/requirements-dev.txt
python -I -B -X utf8 tools/recette65.py --all
Set-Location mobile
npm ci
npx playwright install chromium webkit
npm run verify
```

Pour une démonstration isolée, depuis `mobile/`, lancer `npm run dev -- --unified` puis ouvrir [l’aperçu local](http://127.0.0.1:4778/) dans un profil de navigateur réservé aux essais. Dans un second terminal au même emplacement, avec l’environnement Python activé, lancer `python -B demos/preview71.py`. Les deux vues partagent les mêmes données fictives.

Conserver hors de Git les profils, journaux, sauvegardes, URL privées, identifiants et codes d’association.
