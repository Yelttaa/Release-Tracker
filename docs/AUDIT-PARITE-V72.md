# Audit fonctionnel de la 7.1.5 vers la 7.2

Comparaison locale de `main` (`a277799`, réorganisation suivant la 7.1.5 `789ebbb`) avec `v7.2` (`a074e56` et correctifs d’audit). Les numéros 65 et 71 dans les noms de modules correspondent à des chemins de compatibilité toujours utilisés.

**Portée.** La matrice indique les fonctions retrouvées dans le code, les changements et les limites observables. Les fichiers de test cités donnent les contrôles reproductibles dans `mobile/tests/`. Seuls les résultats explicitement indiqués ici sont attestés par cette comparaison. Une simulation ne prouve ni le contenu du profil de production, ni la réception sur un appareil, ni la signature d’un paquet à publier.

## Catalogue et usage quotidien

| Fonction en 7.1.5 | Comportement en 7.2 | Preuve et limite |
| --- | --- | --- |
| Vue d’ensemble, activité, mises à jour et compteurs | Conservés sur les deux appareils. Les graphiques distinguent jours inconnus et jours à zéro. | `public/versions.js`, `unified.test.mjs`. Comparer les périodes UTC après synchronisation. |
| Suivi, retrait réversible, ajout, catégories, favoris, tri et recherche | Conservés. Un type précise l’usage du dépôt. Le type « Surveillance uniquement » interdit les transferts. | `connected.mjs`, `domain.mjs`, `install72.test.mjs`. Limites de 20 dépôts actifs et 80 entrées au total. |
| Dernière version, versions antérieures et préversions | Conservées. Le drapeau GitHub ou un suffixe de préversion reconnu suffit pour le classement. Les tags non comparables ne prouvent aucune mise à jour. | `public/versions.js`, `unified.test.mjs`. Correction de cohérence entre vues, push et récapitulatif. |
| Lecture, marquage, publication ignorée, rappel et lien GitHub | Conservés avec consultation du texte original et des notes françaises. | `domain.mjs`, `public/pages.js`, `desk71.py`. Un retrait ou un remplacement d’asset peut rendre un ancien fichier indisponible. |
| Historique, statistiques et événements importés | Historique SQLite conservé, pagination par 100 événements, dédoublonnage par clé. | `history71.mjs`, `worker.spec.mjs`. Les listes courantes sont bornées, notamment 256 notifications et 500 rapports de transferts. Comparer les pages complètes séparément. |
| Préférences communes, réglages par dépôt et options locales | Conservés. Ajout de règles d’installation et de présentation des traductions. Les dossiers absolus restent sur le PC. | `desktop.mjs`, `unified71.py`, `test_parity71.py`. Une préférence locale ne doit pas être recopiée dans la PWA. |

## Relais et iPhone

| Fonction en 7.1.5 | Comportement en 7.2 | Preuve et limite |
| --- | --- | --- |
| Association par code unique, renouvellement et révocation | Conservés. Cookie sécurisé renouvelable de 28 jours et contrôle de l’identité PC. | `connected.mjs`, `test_trust71.py`. Préserver l’origine HTTPS, le stockage du relais, les identités et les clés Web Push. Le laboratoire reste distinct. |
| Contrôle automatique toutes les 30 minutes, contrôle manuel, PC éteint | Même planification du Worker et même stockage SQLite. Jusqu’à 100 publications par dépôt, requêtes conditionnelles et temporisation en cas de limitation. | `wrangler.jsonc`, `connected.mjs`, `cloud71.test.mjs`. La planification ne garantit pas la disponibilité de GitHub. |
| Alertes de disponibilité, retrait, retour et expiration du jeton | Conservées. Trois échecs avant indisponibilité et trois absences confirmées avant retrait. Une page partielle ne prouve aucun retrait. | `connected.mjs`, `unified.test.mjs`, `token-watch.test.mjs`. Les rappels datés nécessitent une échéance connue. |
| Web Push détaillé, compact ou confidentiel, favoris prioritaires, plages silencieuses, récapitulatif | Conservés. Les événements d’installation complètent les alertes de publication et de transfert. | `notifications71.mjs`, `alerts71.test.mjs`. Les tentatives d’envoi sont bornées. L’acceptation par le relais push ne prouve aucune lecture sur iOS. |
| Application installable, ouverture de la fiche depuis l’alerte, reprise après déconnexion | Conservées. Mise à jour du cache des ressources et ajout des pages d’installation et de traduction. | `public/sw.js`, `service-worker.test.mjs`, `reconnect71.test.mjs`. Vérifier sur l’icône existante lors d’une future bascule. |
| Traduction autonome, texte original et reprise après erreur | Mode automatique par défaut, intégral sous 1 500 caractères, simplifié entre 1 500 et 3 000 inclus, résumé au-delà. Seuils personnalisés prioritaires, consignes protégées, file prioritaire et nouvelles tentatives. | [Guide](TRADUCTIONS-V72.md), `queue72.test.mjs`, `summary72.test.mjs`. Quota et qualité du modèle variables. Toujours vérifier l’original avant une installation sensible. |

## Fichiers et installations

| Fonction en 7.1.5 | Comportement en 7.2 | Preuve et limite |
| --- | --- | --- |
| Téléchargements locaux et distants, PC hors ligne, progression, refus des doublons et nouvelle copie explicite | Conservés avec sélection de plusieurs fichiers. Les commandes de téléchargement expirent après 6 h. Pause, reprise et annulation dépendent de l’état du transfert. | `domain.mjs`, `test_transfers.py`, `assets712.test.mjs`. Ne pas rejouer sans contrôle une commande dont l’issue est inconnue. |
| ZIP, RAR, 7Z, ASI, DLL, INI, JSON et XML | Conservés. Ajout de Lua, Luau, PAK et TXT. Les archives de code source générées par GitHub restent exclues. | `public/assets.js`, `test_assets712.py`. Contrôler la relecture des anciennes publications sans alerte historique. |
| Intégrité, « Nom - version », nom original des fichiers, extraction facultative et ouverture du dossier | Conservés. Aucune exécution automatique. Les fichiers individuels ne sont jamais extraits. | `test_transfers.py`, `test_installation71.py`. L’extraction RAR et 7Z dépend des outils disponibles. Une empreinte identique ne garantit pas l’innocuité. |
| Version téléchargée, déclarée ou vérifiée, association de dossier et sélection manuelle | Conservées. Inventaire par empreintes et adoption après contrôle. L’extraction seule dépend de la règle de déclaration. | `test_inventory72.py`, `test_modservice72.py`. Une correspondance ambiguë reste manuelle. |
| Sauvegarde, restauration et préparation assistée des mises à jour | Ajout des installations gérées. Demande depuis l’iPhone, validation des règles et destinations sur Windows. Vérification des fichiers et sauvegarde avant remplacement. | [Guide](INSTALLATIONS-V72.md), `test_modengine72.py`, `test_updateplan72.py`. Les guides externes et les fichiers modifiés exigent une revue. |
| Conservation des anciennes versions et des configurations | Nouveau nettoyage différé des dossiers gérés, délai par défaut de 48 h. Exclusions pour les extensions et les fichiers protégés. Mise à la corbeille uniquement. | `cleanup72.py`, `test_cleanup72.py`, `test_extensions72.py`. Le délai ne suffit jamais à lui seul. Vérifier les exclusions et la restauration dans un répertoire isolé. |

## Windows et distribution

| Fonction en 7.1.5 | Comportement en 7.2 | Preuve et limite |
| --- | --- | --- |
| Interface Qt, zone de notification native, réduction, instance unique et ouverture de session | Contrôles conservés. Nouveaux dialogues d’inventaire et de validation. | `unified71.py`, `test_runtime71.py`, `test_modui72.py`. La clé de démarrage `ReleaseTrackerUnified71` devra viser le bon lanceur. Un lancement isolé ne démontre aucun redémarrage réel. |
| Profil DPAPI, identité, sources approuvées, réglages et état de mise à jour | Même base de profil et mêmes chemins historiques. Ajout de données locales d’inventaire et de restauration. | `profile71.py`, `test_trust71.py`. Sauvegarder le profil complet sous le même compte Windows, y compris les bases locales et les sauvegardes des fichiers gérés. |
| Mise à jour vérifiée et récupération | La 7.1.5 lit `release71.json` avec une liste stricte de 21 fichiers. La 7.2 utilise `release72.json` et 31 fichiers. L’outil de transition prépare une seconde installation et conserve le paquet local 7.1.5 pour le repli. | `test_distribution71.py`, `test_updater71.py`. Une fusion seule ne met pas à niveau le lanceur existant. [Préparation et repli](RETOUR-ARRIERE-V72.md). |

## Contrôle ciblé de l’audit

Le parcours d’une publication dont le tag indique une préversion malgré un drapeau GitHub désactivé reproduisait des résultats divergents. Le relais utilise désormais le même classement pour les deux appareils, la notification, le récapitulatif et la promotion en version stable. Le drapeau brut reste intact. Le test couvre également une oscillation du drapeau sans fausse promotion.

Les contrôles suivants complètent la matrice.

- Les anciens index GitHub sont relus une fois avec les formats ajoutés. Une réponse HTTP 304 ultérieure conserve les informations. Une ancienne traduction intégrale reste consultable après création d’un résumé.
- Une mise à jour automatique exige une autorisation à la commande et au moment de la copie. Le comparatif porte sur les transferts lus. Un groupe incomplet attend son dernier fichier. L’état de lecture ou la progression de la traduction ne modifient pas les autorisations. Un changement des fichiers disponibles interrompt la copie.
- Une violation temporaire de partage Windows lors d’un remplacement autorise trois nouvelles tentatives au maximum. Chaque tentative revérifie la fermeture du jeu et les empreintes des fichiers. Les autres erreurs interrompent le remplacement.
- Le nettoyage vérifie de nouveau le dossier, la preuve d’installation et les exclusions après réservation. Il conserve les téléchargements sans preuve, même anciens. La mise à la corbeille reste dépendante de Windows.
- La répétition isolée valide la sélection du candidat puis le repli local. Le serveur GitHub est simulé pour cet essai. La signature de la publication stable devra être contrôlée séparément.

Pour reproduire les contrôles avec les dépendances installées, utiliser `python -B -m unittest discover -s tests -p test_*.py` à la racine puis `npm run verify` dans `mobile/`, avec `QT_QPA_PLATFORM=offscreen` et `RT71_FULL_CLOCK=1`. Les tests du relais local utilisent des réponses contrôlées pour les services externes.

Avant bascule, vérifier séparément l’égalité du catalogue et des favoris par identifiant, les préférences et versions par dépôt, les historiques paginés, les commandes en cours, la restauration de la copie privée et la signature du paquet final. Les essais du laboratoire ne remplacent pas ces contrôles.
