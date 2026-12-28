# Release Tracker V7 Mobile · progression de la recette

## Reprise

Travailler dans `mobile/` sur `v7-unified`. Les étapes historiques de V7 Mobile restent documentées ci-dessous. La comparaison est clôturée et ne doit pas être relancée. Conserver la version stable, ses données et sa surveillance. Ne pas initialiser de nouvelle identité, écraser le profil, publier les fichiers de `.local/` ou réassocier un appareil qui fonctionne. Le guide [DEPLOIEMENT.md](DEPLOIEMENT.md) décrit le renouvellement, les vérifications et le retour arrière.

## V7.1 · dernière recette

- Sur le même iPhone, la perte du cookie déclenche une récupération automatique par Web Push si l’abonnement et l’association sont encore valides. Les tests isolés couvrent la livraison chiffrée, les réponses perdues, les refus d’accès, la révocation, l’expiration et l’ouverture de l’interface dans Chromium et WebKit. La vérification sur l’iPhone physique doit se faire en rouvrant l’icône de recette, sans effacer ses données.

- Le laboratoire privé utilise Workers AI, SQLite, des données fictives et une fiche de référence publique fournie en privé. Son domaine et ses secrets sont indépendants. Il reste sans cron ni clé GitHub. La branche conserve le déclencheur de trente minutes pour la future migration.
- Le relais a traduit la référence avec le client de recette hors ligne. La file, la reprise après quota, les trois formats et la réception déchiffrée dans le service worker sont testés. La série de quatre bannières est disponible sur l’icône de recette déjà associée. La validation visuelle de l’écran verrouillé par le propriétaire reste à faire. Aucune migration.
- La lecture étendue à cent publications, le stockage séparé des notes, l’historique paginé, l’autorisation optionnelle par appareil, la priorité des favoris et le bilan de Paris sont implémentés. Les tests de charge et de réouverture utilisent des données fictives.
- Le manifeste Windows est préparé sur cette branche. Les restaurations automatiques sur échec de démarrage ont été vérifiées. Aucune publication stable ni migration. Les détails matériels et les conditions du retour arrière se trouvent dans [UNIFIED.md](UNIFIED.md).
- Il reste à observer sur le matériel du propriétaire la bannière de recette après extinction, la remise du ZIP au réveil, la confirmation et l’ouverture de session. Le guide de parité précise les différences résiduelles. Une publication stable nécessite un commit vérifié autorisé par le propriétaire.

## Contrôles effectués le 27 décembre 2026

- Déploiement HTTPS sur le Worker gratuit existant, planifié toutes les 30 minutes. Le client Windows V7 est indépendant. Aucun port entrant nécessaire.
- Lecture dédiée installée par le propriétaire dans l’invite masquée de Wrangler. Le diagnostic du relais a confirmé la présence du secret et la date d’échéance fournie par GitHub. Le jeton, les références des dépôts, les identifiants des appareils et les horodatages d’échéance réels restent hors du dépôt.
- Contrôle manuel authentifié réussi, quatre fiches et avatar récupérés sans doublon. Le quota anonyme partagé avait précédemment empêché ces contrôles.
- Deux contrôles Cloudflare successifs ont réussi à 1 800 secondes d’intervalle. Le journal du relais a enregistré le client Windows V7 hors ligne aux deux passages. Le client de test a fonctionné entre les deux pour traiter la commande de l’iPhone. Aucun déclenchement manuel à ces deux créneaux.
- Trois rappels de renouvellement à J−30, J−7 et J−1 et alerte à l’expiration. Le rappel est enregistré au plus une fois par seuil, écarte les anciens rappels en cas de rotation et respecte la plage silencieuse. Les notifications nécessitent une association encore valide.
- Web Push reçu sur l’iPhone avec l’application fermée. L’utilisateur a confirmé l’ouverture de la fiche stable attendue, l’envoi de la commande et la réception de la confirmation de fin. Le relais avait une seule commande en attente avant relance du client Windows V7.
- L’import local, les résumés, la liste et les favoris ont été contrôlés dans un profil de test. Aucune reprise de la liste de production. Une version locale inconnue ne donne plus lieu à une indication trompeuse.
- Une seule opération de transfert enregistrée. L’empreinte des fichiers extraits et l’absence du ZIP ont été contrôlées directement en profil V7 isolé. Aucun fichier extrait n’a été exécuté. Après redémarrage du seul client V7 corrigé, l’empreinte reste conforme, la file est vide et la confirmation de fin n’a pas été réémise. Le compte rendu détaillé demeure local.

## Sécurité et performances

Les tests HTTP de la recette refusent les accès anonymes aux données, les commandes non authentifiées et les requêtes provenant d’une autre origine. Les réponses privées utilisent `no-store`. L’état inchangé renvoie HTTP 304. Les fichiers publics et les données renvoyées à la session n’ont pas exposé les secrets dans les vérifications effectuées. Une alarme déjà planifiée ne peut pas être retardée indéfiniment par des lectures répétées.

Le client vérifie désormais que chaque commande de suivi correspond au dépôt et à la publication du transfert initial. L’essai qui reproduisait l’ouverture possible d’un autre dossier autorisé est passé après le correctif. Toute modification du contenu après extraction bloque également l’ouverture.

Les 52 tests passent, dont 34 tests Node, 16 tests Python et 2 intégrations du Worker compilé avec SQLite. Le second scénario utilise le déclencheur planifié sans agent Windows. Il vérifie l’import silencieux, un déclenchement répété, une publication fictive, une seule notification et la réponse conditionnelle HTTP 304. Les transports de ces tests sont locaux. Les parcours tactiles Chrome et WebKit, les quatre géométries d’iPhone installé, le chargement à froid après une coupure, le clavier et le rechargement à chaud ont aussi été contrôlés. L’audit npm ne signale aucune vulnérabilité connue. La galerie locale `.local/GALERIE-V7.html` comprend 20 captures à données fictives.

Un essai local du Worker compilé avec 15 dépôts fictifs, 14 favoris et 60 notes de 5 000 caractères a validé deux contrôles. Les 21 lectures conditionnelles suivantes ont toutes renvoyé un corps vide (HTTP 304). Les résultats de charge ne remplacent pas une validation du profil complet sur l’hébergement distant.

Les 12 ressources publiques du déploiement `9f67ad3` correspondent aux fichiers locaux vérifiés. Ce déploiement a ensuite été remplacé par la version de migration progressive. Maintenir la production et ses notifications séparées. La recette vérifie l’absence du client Windows, sans arrêter le PC.

## Migration progressive du 27 décembre 2026

- Le Worker et la PWA de migration sont déployés depuis la révision `298236e`. La comparaison porte sur les nouvelles publications et les préversions. Conserver les deux systèmes en parallèle. Aucune désactivation automatique en fin de fenêtre.
- L’import a conservé la référence de test qui se trouvait déjà dans les deux profils. Seuls les suivis et favoris absents ont été ajoutés. Toutes les dernières versions du catalogue correspondaient aux lectures publiques indépendantes avant la bascule. L’import n’a ajouté ni notification historique, ni ordre, ni transfert.
- L’association se renouvelle à la réouverture, avec rotation de l’identifiant et confirmation du nouveau cookie. L’expiration après 28 jours sans activité et la révocation restent effectives. La console GitHub n’était pas accessible au contrôle automatisé. La vérification indépendante des permissions reste à terminer.
- La suite vérifiée comprend 37 tests Node, 19 tests Python et deux intégrations SQLite, plus les parcours visuels. Deux simulations locales de 96 passages sur des profils fictifs ont permis de vérifier le retour au profil initial sans envoi historique. Elles ne constituent pas le résultat des 48 heures réelles.
- Reprendre avec `python -B migration7.py status` puis `python -B migration7.py audit` depuis `mobile`. Ne pas réinitialiser l’association ni le fichier de campagne protégé. Consulter le [guide de comparaison et de retour arrière](DEPLOIEMENT.md#migration-progressive-et-retour-arrière). Les résultats identifiants restent sur les appareils autorisés.
- Le premier contrôle Cloudflare après import a couvert toute la liste avec le client de recette indisponible. Les dernières versions V6 et V7 concordent sur tout le périmètre au premier rapprochement. Le client V7 est relancé. Le suivi local de comparaison est actif. Le plan du test avec arrêt physique et le compte rendu sont dans `.local/COMPARAISON-48H.md`.
- Le renouvellement HTTPS et la révocation de la session éphémère ont aussi été vérifiés sur le vrai relais après l’import. La session initiale et son abonnement ont été conservés. Une lecture conditionnelle inchangée a renvoyé HTTP 304. Les accès sans session et ceux d’origine étrangère ont été refusés.

## Mesure des écarts et client Windows

La surveillance conserve sa cadence de 30 minutes. La tâche de comparaison effectue une lecture toutes les 365 minutes sur le poste, ce qui laisse une marge pour le dernier contrôle au huitième passage. Elle n’ordonne jamais de vérification supplémentaire aux moniteurs. La commande `python -B migration7.py audit` collecte les instantanés authentifiés et produit le rapport local `.local/MESURES-48H.md`. Les preuves de campagne sont conservées sous DPAPI sur le poste. Le rapport compare les créneaux, les alertes, les délais d’acceptation, les textes et les écarts de synchronisation. Ne pas déduire une réception physique des horodatages serveur ni une erreur de traduction d’une simple différence de formulation.

Le client V7 avec `--open` affiche automatiquement le dossier de chaque nouvelle extraction vérifiée. Le dossier est résolu localement et son empreinte est vérifiée à nouveau. L’ouverture ne s’applique jamais à un fichier extrait ni à la relecture des anciennes opérations. Le mode sans ouverture conserve ses restrictions.

Les nouveaux ZIP et dossiers extraits reprennent le nom du mod et sa version. Le client conserve la casse du dépôt validé, évite l’écrasement et sait lire les anciens chemins. Les essais de cette révision couvrent 37 tests Node, 37 tests Python et deux intégrations SQLite. Le rapport chiffré de campagne et sa synthèse locale ont été vérifiés avec les deux versions en service.

Les relevés de traduction distinguent désormais les différences de formulation et les divergences sur les chiffres ou les noms de fichiers reconnus. Ils excluent du calcul de similarité les extraits à la limite du relais et ne stockent aucun texte de notification supplémentaire.

## V7.1 Unified · branche de préparation

Dossier de développement isolé sur `v7-unified`, issu de `v7-mobile` et des correctifs Windows 6.5.1. La comparaison de 48 heures reste dans le dossier V7 Mobile. Aucun basculement du relais ou du démarrage Windows. Le client Qt et la PWA de démonstration utilisent le même catalogue local. Les comptes, les chemins locaux et les jetons ne figurent pas dans les captures.

Le relais authentifié distingue les transferts terminés des installations. Les versions comparées, les favoris, la lecture, les catégories et les préférences sont partagés. Une nouvelle copie doit être explicitement demandée. Comparer les versions stables en priorité, avec choix des préversions par dépôt. Une extraction seule ne constitue pas une installation. Les deux aperçus ont été contrôlés en thème sombre. Tests réalisés sur des données fictives, dont les parcours Chrome, WebKit, les gestes et le rechargement. Poursuivre les essais de migration en lecture seule et la validation du client en arrière-plan avant de proposer un déploiement.

### V7.1 · validation locale de la reprise

Les deux aperçus restent liés au serveur de démonstration local. Le parcours combiné modifie un favori sur un écran puis sur l’autre, saisit une catégorie et une version, coupe le réseau, fait expirer le cache de consultation et vérifie la modification après reconnexion et réouverture. Le journal des modifications est séparé du cache. Une nouvelle association, une révocation ou une déconnexion explicite efface ce journal.

Les transferts horodatés gardent la date de réussite même si le rapport parvient plus tard au relais. Un dossier d’extraction historique fournit uniquement une date d’extraction. Le client transmet une liste fermée de champs. Les chemins et les preuves locales sont exclus. Un import incomplet ou concurrent ne doit pas écraser un choix récent.

Les contrôles ont réussi sur 52 tests Python V7, 48 tests JavaScript et deux intégrations SQLite locales. Les 152 tests Windows existants ont réussi avant les derniers ajustements du module Unified. La suite Qt et mobile couplée a été rejouée hors écran. La validation privée en lecture seule a produit une sauvegarde DPAPI vérifiée et un rapprochement local. Aucune valeur personnelle n’est reportée ici.

Pour la suite, consulter [le guide de validation, de migration et de retour arrière](UNIFIED.md). Ne pas lancer la migration avant le bilan de comparaison et l’autorisation. Le Worker Unified a seulement été compilé localement. Le contrôle final sur un appareil iOS associé, les mesures du relais réel et un redémarrage Windows autorisé restent à faire après déploiement.

### V7.1 · détection des installations et recette HTTPS

La fiche commune distingue une déclaration manuelle, une déclaration après extraction et une vérification par fichiers datée. Les associations et références restent sur le PC. Les dossiers choisis pour les transferts, l’ouverture du dossier, la conservation de l’archive et les préférences de notification par dépôt sont pris en compte. Le démarrage de fond charge Qt uniquement à l’ouverture de la fenêtre.

Le nouveau Worker de recette possède une base SQLite et une identité dédiées. Il ne planifie aucun contrôle. Les opérations d’import du catalogue réel et les lectures GitHub y sont bloquées. Le client de recette ne fournit que des fichiers texte fictifs. L’appairage à usage unique, la déconnexion, la persistance des préférences, la commande mobile et la lecture croisée du tag par Qt et WebKit ont été vérifiés. Les clients automatiques ont été déconnectés. L’assistant local se lance avec `pythonw -B iphone71.py` dans le dossier préparé.

Sur la même révision applicative, les 152 tests Windows, 62 tests Python V7, 52 tests JavaScript et deux intégrations SQLite ont réussi. Les parcours couplés, les gestes et les quatre configurations WebKit ont été rejoués. La sonde Windows a vérifié la commande d’autodémarrage dans une clé temporaire distincte, l’instance unique, l’initialisation de l’icône et le client de fond sur le relais fictif.

Reste à valider sur matériel physique la PWA installée, Web Push et une véritable ouverture de session Windows. Consulter les écarts de parité dans [le guide](UNIFIED.md). La recette est indépendante de la campagne en cours. Ne pas utiliser ses clés ni sa base pour une migration et ne pas retirer les services existants sans validation.

## V7.1 · clôture anticipée et compatibilité Windows

La campagne de comparaison a été clôturée sur demande en conservant le catalogue et les résultats. Le contrôle périodique du relais Mobile et celui de la V6 restent indépendants. Les suivis et favoris peuvent évoluer. Ne pas restaurer l’ancienne sélection. Le protocole `finish` et la reprise sur la sélection actuelle sont couverts par des tests.

La branche Unified ajoute le mode ZIP seul, le choix parmi plusieurs archives, les limites de débit et le classement des sorties vérifiées, les règles par dépôt, les compteurs communs et la confirmation groupée des versions. Elle reprend la sauvegarde et la création de copies de la V6. La mise à jour Windows utilise une révision vérifiée, une sonde Qt et un retour à la version précédente. Aucun manifeste stable Unified n’a été publié.

Le contrôle final a réuni 152 tests hérités, 75 tests Python, 60 tests JavaScript et deux intégrations SQLite. Les contrôles supplémentaires ont couvert la coupure pendant une saisie groupée, les instantanés répétés, le rendu des deux clients et la restauration dans un répertoire neuf. Le rapprochement local en mémoire n’a émis ni notification ni commande. Les chiffres réels et justificatifs du propriétaire restent hors du dépôt.

La [liste des différences et des essais matériels](PARITE-71.md) complète le [guide de migration](UNIFIED.md). La recette et le profil de production demeurent distincts. Aucune bascule définitive, modification du démarrage actif ou suppression d’un système de surveillance n’est autorisée à ce stade.
