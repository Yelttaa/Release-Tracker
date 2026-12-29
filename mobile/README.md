# Release Tracker Unified · 7.1.5

La branche stable est `main`. Pour installer les outils et lancer la suite de tests, consulter le [guide du dépôt](../README.md).

## Composants

| Élément | Rôle |
| --- | --- |
| `worker.mjs`, `connected.mjs`, `relay.mjs` | Relais HTTPS, catalogue, autorisations, commandes et réveils planifiés |
| `public/` | Interface mobile installable et service worker |
| `unified71.py`, `desk71.py`, `windows.py` | Client Windows, interface Qt et échanges avec le relais |
| `transfer7.py`, `assets.py` | Gestion des fichiers publiés et des transferts |
| `updater71.py`, `release71.json` | Sélection et vérification des versions Windows |
| `dev.mjs`, `preview71.py`, `test/` | Démonstration isolée et tests de régression |

## Vérifications d’une version

1. Modifier le numéro dans `updater71.VERSION` et synchroniser les métadonnées npm. Régénérer le manifeste en fin de modification des fichiers Windows puis exécuter `node build-version.mjs`. Comparer les empreintes au contenu LF qui sera publié.
2. Exécuter les tests historiques, `npm run verify` puis `node test/paired71.mjs`. Le test Worker utilise un assemblage à blanc et un relais local. Les scénarios Playwright utilisent des données fictives.
3. Vérifier la liste de fichiers et la confidentialité du diff. Contrôler la signature de la révision, le rattachement de la publication, la préparation du paquet et le retour arrière avant la mise en service.
4. Après le déploiement, vérifier l’accès refusé sans association, la version des ressources publiques, le catalogue, les transferts, l’instance Windows et la cadence de 30 minutes. Ne pas effacer le stockage Safari pour actualiser la PWA.

Le [guide du relais](DEPLOIEMENT.md) décrit une installation isolée. Les commandes d’initialisation sont réservées à une installation neuve. Pour une instance existante, conserver ses secrets, son origine et sa base. Voir aussi la [procédure Windows](UNIFIED.md) et les [contrôles de maintenance](PROGRESSION-V7.md).
