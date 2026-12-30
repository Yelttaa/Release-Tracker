# Release Tracker 7.3 Unified

Version stable **7.3.3**. Consulter le [guide de la file de téléchargements](docs/UNIFIED.md#synchronisation).

Depuis la 7.2, utiliser le [lanceur de transition](docs/TRANSITION-73.md) et vérifier les [sauvegardes](docs/SAUVEGARDE-73.md) avant l’activation. Les mises à jour correctives de la série 7.3 utilisent ensuite le canal signé.

Release Tracker suit les publications GitHub toutes les 30 minutes depuis Cloudflare. Windows et la PWA iPhone partagent dépôts, favoris, catégories, notifications Web Push, traductions, historiques, statistiques et file de téléchargements. Le relais fonctionne aussi quand le PC est éteint.

## Télécharger et suivre les versions

1. Choisir une publication et un ou plusieurs fichiers sur Windows ou sur l’iPhone. Le téléchargement automatique des nouveautés peut aussi être activé par dépôt. Les demandes n’expirent plus pendant l’arrêt du PC. Voir [la file d’attente et les conditions d’autorisation](docs/UNIFIED.md#synchronisation).
2. Le PC vérifie les fichiers reçus. Il garde leurs noms dans un dossier **Nom du dépôt - version**. Il préserve les sous-dossiers des ZIP, RAR et 7Z lors de l’extraction. L’ouverture du dossier et la conservation des archives respectent les préférences.
3. Une fois le fichier direct vérifié ou l’extraction terminée et vérifiée, le relais renseigne **Téléchargée** et **Installée** et peut envoyer la confirmation à l’iPhone. **Installée** est une déclaration dans le catalogue. Le logiciel n’exécute aucun fichier et ne place rien dans le jeu. Pour une sélection multiple, la déclaration attend la réussite de tout le lot.
4. Si nécessaire, ouvrir la fiche pour corriger la version installée, choisir une ancienne publication, saisir un libellé personnalisé ou effacer la déclaration. La version **Disponible** provient de GitHub.

Les formats pris en charge sont ASI, DLL, INI, JSON, XML, Lua, Luau, PAK, TXT, ZIP, RAR et 7Z. Les archives de code source générées par GitHub sont exclues. Une archive volontairement conservée sans extraction ou un format sans lecteur disponible actualise uniquement la version téléchargée. Un transfert échoué ou interrompu ne valide aucune version.

Le nettoyage facultatif propose **15 minutes**, **48 heures** ou **Conserver**. À 15 minutes, le décompte commence quand Windows accepte l’ouverture du dossier après vérification et extraction éventuelle. Les dossiers temporaires, même vides, vont à la Corbeille. Le PC réessaie si le dossier est occupé. Dans les paramètres Windows, **À 15 min, inclure les dossiers modifiés** permet d’y envoyer aussi les fichiers ajoutés ou modifiés, y compris les configurations qui se trouvent dans ces dossiers. Cette option est désactivée par défaut. Les dossiers personnalisés et les extensions restent exclus. Les versions déclarées et l’historique sont conservés.

## Documentation

- [Maintenance et tests](docs/README.md)
- [Contrôles de migration et retour arrière](docs/TRANSITION-73.md)
- [Relais privé, association et notifications sur iPhone](docs/DEPLOIEMENT.md)
- [Synchronisation, sauvegarde et mise à jour de Windows](docs/UNIFIED.md)
- [Traductions et résumés](docs/TRADUCTIONS-V72.md)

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

Le [manifeste Windows 7.3](mobile/release73.json) énumère les fichiers du client. Les manifestes 7.1 et 7.2 conservent leurs listes historiques pour vérifier une copie de secours. Les outils et les tests restent hors du paquet.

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
