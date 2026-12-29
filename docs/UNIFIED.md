# Release Tracker Unified sur Windows et iPhone

La PWA et l’interface Qt consultent le même catalogue. Le relais Cloudflare contrôle les publications toutes les 30 minutes sans dépendre de Windows. Le PC reste responsable des téléchargements, des contrôles d’intégrité et de l’ouverture des dossiers. Il n’exécute aucun fichier extrait. La commande **Synchroniser** relit le catalogue sans redemander les publications à GitHub.

## Environnement de démonstration

Depuis le dossier `mobile` de la branche `main`, utiliser le Python de l’environnement virtuel avec PySide6 et Node compatible avec `package.json`. Installer les dépendances avec `npm ci`. Lancer `npm run dev -- --unified`, ouvrir l’aperçu local sur la boucle locale au port 4778 dans un profil de navigateur réservé à la démonstration, puis lancer `pythonw -B demos/preview71.py`. Le serveur refuse les origines étrangères. Les deux vues partagent la base fictive de démonstration. La fenêtre Qt de développement surveille les fichiers Python et la fenêtre mobile réagit aux changements de ses ressources. Le serveur de développement doit être relancé pour les changements du backend Node. Aucun navigateur n’est requis par le client Windows une fois installé.

Les tests hors écran s’exécutent depuis ce même dossier avec `npm test`, `npm run test:pc`, `npm run test:worker`, `npm run test:ui`, `npm run test:gestures`, `npm run test:iphone` et `npm run test:paired`. Définir `PYTHON71` pour indiquer le chemin de l’interpréteur équipé de Qt si nécessaire. Le dernier test pilote une PWA et une fenêtre Qt invisible couplées à une base temporaire. Ne jamais utiliser un profil réel dans les tests de capture.

## Synchronisation

- L’appareil mobile utilise l’association révocable existante. Le PC utilise son identité protégée par Windows. Les commandes de téléchargement sont réservées aux sources autorisées sur le PC. Après un ajout sur le téléphone, ouvrir la fiche Windows et autoriser explicitement ce dépôt.
- La lecture reprend à la réouverture de la PWA. Pour modifier des données sans réseau, activer le cache local dans les réglages sur un appareil privé. La copie de consultation expire après 24 heures. Les champs modifiés hors ligne restent dans un journal local distinct jusqu’à la synchronisation, au changement d’association, à une révocation constatée ou à la déconnexion. Synchroniser avant de déconnecter l’appareil pour conserver les modifications. Les changements de champs acceptés sont comparés à la valeur de départ et rejoués après reconnexion. En cas de conflit, utiliser **Synchroniser** pour choisir. Les commandes de transfert ne sont pas rejouées automatiquement après une réponse perdue. Vérifier la file avant de réessayer.
- Avec Internet et le PC éteint, le relais garde les commandes pendant six heures. Révoquer un appareil supprime ses commandes en attente. Un PC éteint ne réalise aucune extraction.
- La version de référence est la version installée, à défaut la dernière version téléchargée. Un tag non comparable n’est pas classé arbitrairement. Les préversions sont facultatives. La liste des versions dépend des publications retenues par le relais et ne reconstitue pas tout l’historique GitHub.
- **Marquer comme installée après extraction** est désactivé par défaut. Un choix par dépôt peut remplacer le réglage commun. Cette préférence déclare une version dans le catalogue. Elle ne modifie aucun fichier d’installation. La fiche permet de sélectionner une autre version, de la saisir précisément ou de l’effacer.
- Les nouveaux dossiers suivent le modèle `NomDuDepot - v1.2.3-beta1`. Une nouvelle copie explicite reçoit un suffixe numérique si nécessaire. Le client ne réécrit pas les anciens dossiers. Un dossier modifié après extraction ne passe plus le contrôle de réouverture à distance.

## Importation d’un ancien profil

Ces étapes sont réservées à une installation antérieure à Unified. Pour une installation déjà unifiée, passer directement à la [distribution Windows](#distribution-windows).

### Vérification avant importation

Depuis Windows, `python -B prepare71.py --inspect <profil-PC-V7>` utilise le catalogue privé existant en lecture et une copie SQLite cohérente. Le dossier donné doit être le profil PC de V7 Mobile, jamais un dossier d’installation de jeu. Le résultat imprimé est agrégé. Les fichiers de sauvegarde et de validation sont protégés par DPAPI dans `.local/backups`. La sauvegarde contient les fichiers de profil reconnus, la base des opérations et les observations disponibles du relais. Les anciennes archives, les dossiers extraits, les jeux et le profil de production restent en place. Conserver la session Windows d’origine pour le déchiffrement.

Le rapprochement privilégie les opérations vérifiées et leur tag exact. Les anciennes heures d’extraction sont identifiées comme telles quand seule la date de création du dossier existe. Si la seule heure disponible est celle du rapport reçu par le relais, la fiche indique « Confirmation du transfert ». Un tag certain peut être repris sans date. Le programme limite la lecture des métadonnées aux dossiers d’installation explicitement associés. Une archive ou son nom ne prouve jamais l’installation. Une discordance de manifestes exige une vérification manuelle. Aucune saisie existante n’est remplacée par une inférence.

### Migration après autorisation explicite du propriétaire

1. Vérifier le bilan disponible et les opérations en attente des deux systèmes. La comparaison peut être clôturée avant son échéance par l’opération PC authentifiée `finish`. Elle préserve la sélection courante et les observations. La commande historique `restore` modifie le catalogue et ne doit pas servir à clôturer la comparaison. Conserver le dossier V6, les anciennes sauvegardes et l’état initial du démarrage automatique. Ne fusionner aucune branche dans le cadre de cette procédure.
2. Prévoir une fenêtre sans commande en cours. Relever en privé la révision Cloudflare précédente et l’état des abonnements. Vérifier que le compte reste gratuit. Arrêter uniquement l’ancien agent V7 après accord. La V6 et ntfy restent indépendants.
3. Refaire la sauvegarde protégée avec `prepare71.py --inspect`. Sauvegarder séparément les dossiers d’extraction si une copie des fichiers eux-mêmes est souhaitée. Le profil de travail V7 reste le propriétaire des anciens chemins.
4. Après validation de la cible, déployer le Worker compilé sur le même relais en conservant les secrets, la classe Durable Object, le nom de l’instance, le domaine HTTPS et la planification. Au premier passage du nouveau modèle, une copie des données de catalogue antérieures est conservée dans la seconde ligne SQLite. Les sessions, clés et commandes ne sont pas dupliquées. Vérifier qu’un accès non authentifié reste refusé.
5. Avec le PC toujours associé, lancer `python -B stage71.py --confirm-migration <profil-PC-V7>`. La préparation vérifie le verrou du client, la fin de la campagne, les favoris et le périmètre, effectue une nouvelle sauvegarde puis envoie seulement les champs admis. L’import repose sur la sélection courante commune à la V6 et à la V7, y compris les ajouts postérieurs au début de la comparaison. Les seules sources recevant une autorisation de téléchargement pendant cette opération sont celles de la sélection concordante validée sur Windows. Le fichier local de liaison permet de réutiliser les anciens téléchargements. Un conflit de périmètre doit être examiné avant de recommencer.
6. Lancer `pythonw -B unified71.py`. Contrôler le catalogue, les versions, les alertes et le bon fonctionnement du dossier de téléchargement. Les chemins et les empreintes des fichiers restent exclusivement sur Windows. Pour un ajout au démarrage explicitement autorisé, `python -B unified71.py --register` inscrit uniquement la valeur dédiée à Unified dans le registre de l’utilisateur. Vérifier cette entrée et l’absence de lancement concurrent de l’ancien agent V7.
7. Sur l’iPhone, rouvrir l’icône existante en ligne. Conserver l’association et les autorisations de notifications. En cas de nouvelle installation, ouvrir le domaine HTTPS du relais dans Safari, choisir **Partager → Sur l’écran d’accueil**, lancer l’icône et associer l’appareil avec un QR temporaire. Activer Web Push depuis la PWA.
8. Tester un favori dans les deux sens, un téléchargement, un passage hors ligne et une alerte sur l’iPhone fermé. Vérifier le lancement Windows après un vrai redémarrage autorisé et l’icône près de l’horloge. Toute désactivation de la V6 ou de ntfy nécessite son propre accord.

## Retour arrière

En cas de divergence, suspendre les nouvelles commandes et attendre la fin des écritures. Conserver une copie chiffrée du profil et de la file. Choisir **Version précédente** dans les paramètres Windows puis relancer Unified. Rétablir au besoin le déploiement Cloudflare précédent en conservant les liaisons et les données. Vérifier la connexion du client, les préférences et la file avant de reprendre les transferts. Les anciens déclencheurs GitHub et ntfy restent désactivés. Un retour à la génération antérieure à Unified nécessiterait de restaurer séparément ses automatisations.

## Limites de validation

Les fenêtres de démonstration utilisent des données fictives. Les opérations du PC et les bannières y sont simulées. Les contrôles réels du profil n’effectuent aucune migration, aucune modification de jeu et aucune notification. Le budget des requêtes dépend du nombre d’appareils ouverts et de la durée des transferts. Les tests de SQLite locaux ne démontrent pas à eux seuls le respect du plafond CPU en production. Vérifier les mesures Cloudflare avant la bascule avec les [limites Workers](https://developers.cloudflare.com/workers/platform/limits/) et les [limites Durable Objects](https://developers.cloudflare.com/durable-objects/platform/pricing/).

## Installation déclarée ou vérifiée

Dans la fiche Windows, **Associer un dossier** désigne le répertoire où les fichiers du dépôt sont installés. Sélectionner la racine qui correspond au contenu du dossier extrait. Le bouton **Comparer** relance le contrôle et **Dissocier** retire le lien sans supprimer de fichier. La démonstration et la recette guidée n’ouvrent aucun dossier personnel.

Le client examine les références d’extractions conservées dans les journaux actuels et importés. Il contrôle l’intégrité du dossier extrait puis retrouve uniquement les chemins attendus dans le dossier associé. La comparaison vérifie les tailles, les condensats et le manifeste complet. Les fichiers personnels supplémentaires ne sont pas parcourus. Si les fichiers attendus manquent, ont été modifiés ou désignent plusieurs tags différents, le logiciel s’abstient de certifier la version. Les liens, les jonctions, les fichiers liés en dur et les emplacements confondus sont refusés. Une correspondance atteste les fichiers connus à l’instant affiché. Elle ne prouve ni le chargement dans un jeu ni le fonctionnement du logiciel.

L’association, le lancement du client et la fin d’un transfert déclenchent un contrôle lorsque des références sont disponibles. La révision associée au contrôle protège la dernière déclaration si un autre appareil intervient. Les choix explicites et les résultats de comparaison restent distingués. Le relais reçoit les tags, les identifiants internes et les dates nécessaires. Aucun chemin d’installation et aucune empreinte de fichier ne sont transmis.

**Marquer comme installée** reprend le tag téléchargé ou ouvre le sélecteur. **Modifier la version installée** permet de choisir une autre publication ou de saisir le tag. Sur les nouveaux profils, la déclaration après extraction reste facultative. Un choix explicite peut être préparé localement sous DPAPI pour une campagne précise. Il sera appliqué à l’initialisation du profil Unified, sans réinterprétation rétroactive des extractions. Le réglage d’un dépôt est prioritaire.

Le dossier de téléchargement est configurable depuis le menu du dépôt sur Windows. Les nouvelles archives vont dans le sous-dossier ReleaseTracker de l’emplacement choisi. Les anciens emplacements restent associés aux transferts existants. Choisir un répertoire distinct de toute installation personnelle. Depuis une fiche ouverte, la consultation automatique du relais vise environ 3,5 secondes. La livraison effective dépend du réseau et de l’état de l’application.

## Recette iPhone isolée

Lancer `pythonw -B tools/lab/iphone71.py` avec le profil de recette déjà configuré. Le premier QR sert à ouvrir l’adresse HTTPS dans Safari. Choisir **Partager → Sur l’écran d’accueil** puis ouvrir **Test RT 7.1**. Le second QR est généré à la demande sur le PC. Il est valable deux minutes et utilisable une seule fois. Si Safari s’ouvre au lieu de l’app installée, copier le code dans la PWA de test. Ne transmettre ni le code ni une capture. Cliquer sur **Ouvrir le client de test Windows** et le garder ouvert pendant les transferts. Fermer cette fenêtre pour arrêter uniquement l’agent de recette.

Comparer une version vérifiée et une déclaration manuelle, puis essayer un favori dans les deux sens. Choisir un dépôt fictif sans transfert, télécharger et vérifier l’état. Le client de recette reçoit les commandes par le véritable relais. Il produit localement une petite archive de fichiers texte, sans exécutable ni accès aux dossiers personnels. Le test ne valide donc pas un téléchargement GitHub public. Pour les notifications sur iOS, autoriser Web Push uniquement dans l’icône de recette, puis effectuer le contrôle sur l’appareil. Révoquer l’accès de test à la fin.

### Essai avec arrêt physique du PC

1. Dans l’assistant de recette, cliquer sur **Lancer le test à la prochaine connexion**. Le bouton devient **Annuler le lancement unique**. Seule cette action explicite inscrit une commande de test sous RunOnce pour le compte Windows courant. Aucun mot de passe ni code QR dans la commande.
2. Sur l’iPhone, activer Web Push dans **Test RT 7.1**, laisser les alertes actives et le mode silencieux désactivé. Fermer le client de recette. Enregistrer ses travaux et arrêter le PC seulement lorsque les autres transferts sont terminés.
3. Une fois le PC éteint, choisir **Réglages → Essai PC éteint dans 2 min**. Fermer l’app. Une alarme du relais de test adresse la bannière à cet appareil. Si la bannière n’arrive pas, contrôler le diagnostic de la PWA et les réglages de concentration iOS. Le relais mesure la dernière présence réseau. Seul l’utilisateur peut confirmer l’extinction physique.
4. Toucher la bannière, vérifier la fiche fictive et les notes en français. Demander le ZIP une seule fois. La commande reste valide six heures. Rallumer le PC dans ce délai et ouvrir la session. Une seule fenêtre **Démarrage unique** doit apparaître. Vérifier la fin de l’extraction et la confirmation. Si la fenêtre ne s’ouvre pas, conserver le constat et relancer l’assistant manuellement.
5. Le profil de test reste autonome. Vérifier la fermeture de l’assistant de laboratoire et l’absence de lancement de test en attente.

### Coûts et limites

- Le [palier gratuit de Workers AI](https://developers.cloudflare.com/workers-ai/platform/pricing/) couvre 10 000 neurones par jour pour le compte. Le [modèle de traduction par lots](https://developers.cloudflare.com/workers-ai/models/llama-3.3-70b-instruct-fp8-fast/) reçoit uniquement les passages à traduire, sans profil, catalogue ou moyen d’accès. Le relais limite les réservations à 18 lots par jour UTC, 1 800 octets de données par lot et 1 152 jetons de sortie par appel. Ce plafond local ne mesure pas les neurones. Les autres applications du compte partagent les plafonds. Rester sur l’offre gratuite.
- Les [limites Workers](https://developers.cloudflare.com/workers/platform/limits/) et [Durable Objects SQLite](https://developers.cloudflare.com/durable-objects/platform/pricing/) sont distinctes. Les plafonds quotidiens incluent 100 000 requêtes Workers, 100 000 requêtes Durable Objects, cinq millions de lignes lues et 100 000 lignes écrites. Le stockage SQLite gratuit total est limité à 5 Go. Un contrôle réserve au plus 46 requêtes GitHub et avatar. Un PC au repos appelle le relais environ 2 880 fois par jour. Chaque PWA affichée en permanence ajoute environ 9 600 lectures quotidiennes au repos. Les transferts et les interactions augmentent ces valeurs.
- La [liste GitHub des publications](https://docs.github.com/en/rest/releases/releases#list-releases) est demandée par pages de cent. Le relais construit les pages suivantes sur la même origine et refuse une réponse incomplète. Les nouveaux sujets et l’élargissement initial de l’historique ne déclenchent pas une rafale d’alertes. Les notes longues sont relues à l’ouverture de la fiche. Une première traduction complète peut prendre plusieurs contrôles en cas de quota limité.
- Web Push utilise [Urgency](https://www.rfc-editor.org/rfc/rfc8030.html#section-5.3) et une file prioritaire pour les favoris. Le mode silencieux est respecté. Une priorité réseau n’impose aucune dérogation au mode Concentration d’iOS.

### Traductions et écran verrouillé

Au prochain contrôle, le relais reprend également les anciennes notes en attente, même si GitHub signale une réponse inchangée. Les traductions validées sont réutilisées par phrase. Les fiches prioritaires passent devant le rattrapage. Une erreur de traduction conserve le passage original et programme un nouvel essai. Après épuisement du budget, la reprise intervient le jour UTC suivant. Les deux clients lisent les mêmes notes dans la base du relais. Conserver l’original comme référence pour les consignes importantes.

Dans **Réglages → Notifications → Écran verrouillé**, choisir **Détaillées** pour afficher le dépôt, les versions et la date de Paris, **Compactes** pour le nom et un bref état ou **Confidentielles** pour masquer le contenu. Le premier mode est celui par défaut. Les informations visibles peuvent être lues par une personne ayant vue sur le téléphone. La présentation est choisie avant le chiffrement Web Push. Le relais attend au plus 1,5 seconde pour ajouter un extrait français à une publication. iOS garde la main sur le nom de l’application, le regroupement et la troncature.

Dans le laboratoire isolé, le bouton **Tester 4 alertes dans 25 s** réserve quatre notifications à l’appareil qui le touche. Il faut une référence préparée et traduite et un abonnement actif. La série simule une version stable, une préversion, une extraction et un échec. Elle ne lance aucun téléchargement. Après l’actualisation, rouvrir l’icône existante, sans supprimer l’application ni renouveler son association.

### Autorisation et historique

Le PC reçoit le catalogue des ajouts et retraits, même si les commandes ne sont pas autorisées. Pour accorder les téléchargements depuis un appareil, comparer son empreinte dans les réglages de la PWA et de Windows. Le choix reste local et désactivé par défaut. Le PC contrôle le propriétaire, le nom, l’identifiant public, la publication et les métadonnées du ZIP auprès de GitHub. Les dépôts ainsi autorisés ne bénéficient pas de l’ouverture distante d’URL. Les fichiers téléchargés ne sont jamais exécutés.

L’historique complet est consultable en ligne sur les deux appareils. Les événements V6 entrent par lots idempotents, sans texte libre, URL, code ntfy ni chemin. Une copie complète du journal d’origine reste disponible sur le PC. Le tableau de bord utilise une fenêtre courte et les statistiques résumées. Les événements déjà purgés avant migration ne sont pas reconstructibles.

## Sauvegarde des profils et essai de récupération

Avant tout changement, exécuter la vérification en lecture seule et conserver le fichier `profils-*.dpapi` ainsi que le relevé de validation. Contrôler le contenu depuis le même compte Windows. La commande `python -B profile71.py --restore-copy <chemin-du-fichier-dpapi>` accepte uniquement une sauvegarde sous `.local/backups`. Elle vérifie les noms, limites et CRC, puis restitue les fichiers dans un nouveau dossier privé sous ce répertoire. Elle ne modifie aucun profil actif et ne lance aucun des fichiers. Les copies incluent des données privées et des fichiers de configuration. Ne jamais les publier ni les utiliser comme un moyen de réactiver une association.

L’import de données conserve un original chiffré de la configuration V6 et du journal dans le profil Windows. Après migration, les alertes et transferts V6 restent consultables depuis **Paramètres → Autres paramètres de Windows**. Les chemins d’installation ne sont pas transmis. Les anciennes destinations de téléchargement sont contrôlées avant réutilisation. Si la sélection change entre le contrôle et l’écriture, effectuer un nouveau rapprochement avant toute reprise.

## Distribution Windows

Le contrôle automatique ne fonctionne qu’avec un profil de production rattaché à Unified. Le canal stable requiert une publication explicitement autorisée du propriétaire. Ne pas publier de manifeste sur main pendant la recette.

1. Préparer une version corrective supérieure dans `updater71.VERSION`, vérifier les dépendances épinglées et exécuter toute la suite. Utiliser les octets Git de la révision destinée à la diffusion, avec les mêmes fins de ligne que sur le serveur.
2. Exécuter `python -B updater71.py --manifest` dans une copie propre. Vérifier la liste fermée de fichiers et les empreintes. Le manifeste attendu se nomme `mobile/release71.json`. Le code et ce manifeste doivent correspondre à un commit du propriétaire dont GitHub confirme la signature.
3. Le PC télécharge les fichiers à la révision du manifeste, vérifie les contenus puis prépare Qt dans un répertoire distinct. Une sonde invisible vérifie les imports. Le candidat ne prend effet qu’au prochain lancement.
4. Si le nouveau processus quitte avant le signal de santé pendant les 45 premières secondes, le lanceur retente immédiatement le paquet précédent ou la version de départ. Un processus lent reste seul. Un test non confirmé est réexaminé à l’ouverture suivante. **Version précédente** permet de retirer un candidat ou de revenir au paquet antérieur. Conserver les anciens répertoires et le lanceur de départ.

## Validation

Suivre les [contrôles de livraison](README.md) dans un profil de test. Le relais planifié assure la surveillance. L’exploitation ne nécessite pas de réactiver les déclencheurs historiques.
