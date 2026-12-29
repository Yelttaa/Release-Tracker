# Installation intelligente des mods en 7.3

Cette branche prépare une version de développement. Un déploiement distinct du relais et du client est nécessaire pour activer le mode. La version installée continue de fonctionner indépendamment de cette branche.

## Utilisation

Le réglage **Installation intelligente automatique des mods** est désactivé par défaut. Il se trouve dans les réglages d’installation sur le PC et le téléphone. Les appareils synchronisent ce choix. Le PC garde les chemins locaux, les inventaires et les sauvegardes. Une méthode manuelle, un choix de téléchargement seul ou un conflit restent prioritaires.

L’activation ne doit jamais provoquer l’installation rétroactive de tout le catalogue. Le PC peut étudier les publications présentes et reconnaître des copies déjà installées. Une nouvelle publication ou un nouvel ajout explicite peut déclencher une commande après confirmation de la source par le PC. Si le PC est éteint, le relais garde la commande jusqu’à la reconnexion, sous réserve de sa validité. Un dépôt retiré, une autorisation révoquée ou une publication remplacée invalident le traitement.

La fiche affiche le statut, la version, la méthode, les destinations reconnues et le dernier succès connu. **Voir le plan d’installation** affiche un résumé sur le téléphone. Windows permet de consulter les fichiers, leurs destinations, les conflits et les éléments ignorés.

## Analyse et vérifications

1. L’agent vérifie le dépôt public et retrouve le tag, la publication et le fichier chez GitHub. Les codes sources, les variantes ambiguës et les préversions sans autorisation restent exclus des décisions automatiques.
2. Les documents du tag, les notes originales, les versions intermédiaires et les pages pertinentes du Wiki sont examinés. Une page annexe ne peut pas suffire à autoriser une copie.
3. Les études de catalogue en arrière-plan sont limitées à deux dossiers par passage. Elles acceptent un paquet ZIP ou un composant ASI ou DLL non ambigu, jusqu’à 64 Mio en réception, 256 Mio décompressés et 90 secondes de traitement contrôlé. Les empreintes sont conservées sous DPAPI. Les programmes du ZIP sont lus comme données sans être lancés. Les transferts demandés conservent leurs contrôles et leurs propres limites.
4. Les sources et destinations sont rapprochées par chemin relatif, structure et empreinte. Les fichiers inconnus, partagés, modifiés, personnels et les sauvegardes sont protégés. La présence d’un téléchargement ne prouve aucune installation. La reconnaissance d’une version existante ne date pas une installation fictive.
5. Un avis facultatif de Workers AI reçoit des catégories de fichiers et des indices normalisés. Aucun texte brut du profil, nom de fichier, chemin local ni clé n’est transmis au modèle. Le relais limite les tentatives à quatre par jour UTC, privilégie les traductions et met les réponses validées en cache pendant 30 jours. Ce plafond local ne mesure pas l’activité des autres services du compte. L’avis ne donne aucun droit d’écriture.
6. Le PC recalcule le plan avant la copie, contrôle les preuves, attend la fermeture du jeu et sauvegarde les fichiers remplacés. Un changement de structure entraîne une nouvelle analyse. Une réinstallation complète ou une suppression nécessite une vérification manuelle. Le moteur ne lance aucun installateur.

## En cas de blocage

Utiliser la fiche Windows pour relire les instructions originales ou corriger des règles. Vérifier la racine en présence de plusieurs installations. Un prérequis, une incompatibilité ou une variante non confirmés doivent rester en attente. Un logiciel ou une extension de navigateur conserve un dossier permanent distinct de la racine du jeu. Une mémoire de protection exclut les extensions du nettoyage des téléchargements.

Pour interrompre les prochaines opérations, désactiver l’option générale et vérifier les commandes en attente. Pour revenir sur une installation suivie, fermer le jeu puis utiliser **Restaurer la version précédente** sur le PC. Les modifications imprévues apparues depuis la sauvegarde interrompent la restauration. Les profils et configurations personnelles doivent rester intacts.

## Vérification hors production

Exécuter depuis la racine `python -B -m unittest discover -s tests`, puis dans `mobile` lancer `npm run verify` avec les dépendances de développement et les navigateurs de test. Le scénario `tests/smart_client73.test.mjs` relie le relais en mémoire au vrai client Python, sans jeton de production ni accès au réseau. Il vérifie la réception après reconnexion, le choix du ZIP, l’installation fictive, la synchronisation et l’absence de double notification.
