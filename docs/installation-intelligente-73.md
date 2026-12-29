# Installation intelligente des mods en 7.3

Cette branche prépare une version de développement. Un déploiement distinct du relais et du client est nécessaire pour activer le mode. La version installée continue de fonctionner indépendamment de cette branche.

## Utilisation

L’installation intelligente des mods est désactivée par défaut. Elle se trouve dans les réglages d’installation sur le PC et le téléphone. Les appareils synchronisent ce choix. Le PC garde les chemins locaux, les inventaires et les sauvegardes. Une méthode manuelle, un choix de téléchargement seul ou un conflit restent prioritaires.

| Mode maximal | Opérations permises |
| --- | --- |
| Automatique | Windows peut appliquer une copie sûre après contrôle du guide, des sources, de l’environnement et essai de restauration. En cas de doute, il réduit le mode pour cette version. |
| Assisté | Les fichiers compatibles sont préparés. Le PC inventorie et sauvegarde les cibles identifiables. Une intervention locale reste nécessaire avant toute modification du jeu. |
| Manuel | Téléchargement seul. Les archives restent intactes. |

Un transfert en cours conserve le niveau le plus restrictif reçu. Revenir à Automatique ne donne aucun droit supplémentaire à une commande déjà limitée. Une réduction ne revient pas sur les opérations déjà terminées.

L’activation ne doit jamais provoquer l’installation rétroactive de tout le catalogue. Le PC peut étudier les publications présentes et reconnaître des copies déjà installées. Une nouvelle publication ou un nouvel ajout explicite peut déclencher une commande après confirmation de la source par le PC. Si le PC est éteint, le relais garde la commande jusqu’à la reconnexion, sous réserve de sa validité. Un dépôt retiré, une autorisation révoquée ou une publication remplacée invalident le traitement.

La fiche affiche le statut, la version, la méthode, les destinations reconnues et le dernier succès connu. **Voir le plan d’installation** affiche un résumé sur le téléphone. Windows permet de consulter les fichiers, leurs destinations, les conflits et les éléments ignorés.

## Analyse et vérifications

1. L’agent vérifie le dépôt public et retrouve le tag, la publication et le fichier chez GitHub. Les codes sources, les variantes ambiguës et les préversions sans autorisation restent exclus des décisions automatiques.
2. Les documents du tag, les notes originales, les versions intermédiaires et les pages pertinentes du Wiki sont examinés. Une page annexe ne peut pas suffire à autoriser une copie.
3. Le catalogue est étudié à raison de deux dépôts par passage. Les limites par paquet sont de 64 Mio en réception, 256 Mio décompressés et 90 secondes de traitement contrôlé. Les empreintes sont conservées sous DPAPI. Les programmes du ZIP sont lus comme données sans être lancés. Les transferts demandés conservent leurs contrôles et leurs propres limites.
4. Les sources et destinations sont rapprochées par chemin relatif, structure et empreinte. Les fichiers inconnus, partagés, modifiés, personnels et les sauvegardes sont protégés. La présence d’un téléchargement ne prouve aucune installation. La reconnaissance d’une version existante ne date pas une installation fictive.
5. Un avis facultatif de Workers AI reçoit des catégories de fichiers et des indices normalisés. Aucun texte brut du profil, nom de fichier, chemin local ni clé n’est transmis au modèle. Le relais limite les tentatives à quatre par jour UTC, privilégie les traductions et met les réponses validées en cache pendant 30 jours. Ce plafond local ne mesure pas l’activité des autres services du compte. L’avis ne donne aucun droit d’écriture.
6. Après fermeture du jeu, le PC vérifie le transfert et reconstitue le plan. Le mode intelligent essaie la copie et son annulation dans un dossier temporaire indépendant. Il compare les empreintes des fichiers obtenus, vérifie les sauvegardes, restaure la version antérieure ou teste le journal de reprise de la première installation. Il contrôle ensuite les preuves locales et recalcule le plan avant toute écriture dans la destination. Une réinstallation complète ou une suppression nécessite une vérification manuelle. Le moteur ne lance aucun installateur.

## Ce que les contrôles établissent

Le dossier, le profil du titre, les manifestes, les composants du paquet GitHub et la dernière session doivent concorder pour attester les prérequis correspondants. Les versions exactes, listes de versions et minima sont traités séparément. Une simulation réussie prouve la possibilité de copier et de restaurer les fichiers. Elle ne démontre ni le démarrage du jeu ni le fonctionnement du mod en cours de partie.

Lorsqu'un guide exige une sauvegarde, le client retrouve les données du titre à partir de la session locale. Il protège les sauvegardes, le stockage, les scripts, les profils et les formats connus de réglages des plugins. Le répertoire privé `profiles73` contient des objets dédupliqués et un index chiffrés par DPAPI dans la session Windows du joueur. Les objets sont relus et comparés après écriture et avant application du plan. En cas d'absence, de divergence ou de lien inattendu, l'opération est suspendue. Conserver ce répertoire avec le profil Windows et ses clés de protection.

L'inventaire peut reconnaître une ancienne version malgré des préférences personnalisées. Il sépare les composants de programme des réglages. Pour une bibliothèque isolée, le rattachement exige en particulier le guide, la variante Windows et une paire DLL et INI homonyme, unique et conforme aux deux empreintes. L'INI ne devient jamais un fichier à remplacer. Un lot de deux ZIP et une DLL exige une comparaison des plateformes et de la DLL publiée séparément. La simple présence des trois fichiers ne déclenche aucun choix.

Quand plusieurs dépôts utilisent une même bibliothèque, des octets identiques permettent de la conserver sur place. Une mise à jour incompatible, une origine incertaine ou un chemin protégé empêchent son remplacement. Le rattachement exige un composant propre au dépôt. Le client étudie au plus deux références antérieures pertinentes par décision, en plus de l'historique déjà disponible. Un saut de version ne peut être retenu que si les instructions intermédiaires sont elles aussi compatibles avec les fichiers conservés.

## Vérifications et installation assistée

Sur Windows, ouvrir **Détail des vérifications**. La sélection du fichier, la destination, les remplacements, les dépendances, les exigences documentées et l’essai en jeu sont évalués séparément. Une version absente du guide reste à confirmer. Un minimum non atteint ou une exclusion qui correspond au profil peut établir un conflit. Ces indicateurs sont consultables sur le téléphone pour la version analysée. Ils ne constituent jamais une autorisation de copie.

Pour une intervention externe, fermer le jeu et contrôler le plan, les instructions de la version et la liste des fichiers sauvegardés. Utiliser **Préparer et sauvegarder** si la préparation n’a pas encore eu lieu. Un installateur opaque peut toucher d’autres fichiers. Si sa portée reste inconnue, attendre la confirmation de l’auteur. Release Tracker ne lance aucun installateur. Le bouton **Contrôler après installation** compare les cibles avec les empreintes des fichiers préparés. **Récupérer une copie séparée** restitue les originaux dans un nouveau dossier privé, sans écraser la cible. Les réglages personnalisés ne doivent pas être remplacés en bloc.

Après un essai, fermer normalement le jeu et choisir **Vérifier les fichiers**. Une trace positive doit correspondre aux composants présents et à la session. Si le chargement est confirmé, **J’ai testé en jeu** permet de confirmer personnellement que les fonctions attendues marchent. Un chargement, une empreinte conforme ou un journal sans message d’erreur ne suffisent jamais à confirmer le fonctionnement. Si le format du journal est inconnu, la preuve reste en attente.

Le registre local chiffré avec DPAPI conserve des empreintes et le statut. Une modification du mod, des composants surveillés ou de l’environnement impose de réexaminer les preuves. Une nouvelle session doit confirmer à nouveau le chargement. Les journaux, chemins, fichiers personnels et signatures de session ne sont pas transmis au téléphone.

## En cas de blocage

Utiliser la fiche Windows pour relire les instructions originales ou corriger des règles. Vérifier la racine en présence de plusieurs installations. Un prérequis, une incompatibilité ou une variante non confirmés doivent rester en attente. Un logiciel ou une extension de navigateur conserve un dossier permanent distinct de la racine du jeu. Une mémoire de protection exclut les extensions du nettoyage des téléchargements.

Pour interrompre les prochaines opérations, désactiver l’option générale et vérifier les commandes en attente. Pour revenir sur une installation suivie, fermer le jeu puis utiliser **Restaurer la version précédente** sur le PC. Les modifications imprévues apparues depuis la sauvegarde interrompent la restauration. Les profils et configurations personnelles doivent rester intacts.

## Vérification hors production

Exécuter depuis la racine `python -B -m unittest discover -s tests`, puis dans `mobile` lancer `npm run verify` avec les dépendances de développement et les navigateurs de test. Le scénario `tests/smart_client73.test.mjs` relie le relais en mémoire au vrai client Python, sans jeton de production ni accès au réseau. Il vérifie la réception après reconnexion, le choix du ZIP, l’installation fictive, la synchronisation et l’absence de double notification.
