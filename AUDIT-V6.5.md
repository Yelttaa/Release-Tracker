# Audit de Release Tracker 6.5

**Décision de recette** — La préparation de la migration est validée. Conserver la 5.4 jusqu’à l’autorisation explicite de la bascule. Vérifier séparément le démarrage du client installé et la compatibilité du moniteur lors de la mise en service.

## Contrôles effectués

Les 149 tests locaux ont réussi sous Windows. Les essais utilisent des identifiants fictifs, un profil temporaire et des doubles pour les services externes. Le contrôle complémentaire de la suite interdit les connexions réseau, le lancement de fichiers par l’Explorateur et les modifications des valeurs de démarrage depuis le processus de test.

| Domaine | Résultat et portée |
| --- | --- |
| Interface | Qt est la seule interface graphique. Les neuf pages de l’aperçu ont été rendues dans deux tailles, dont 975 × 724. Le client configuré a été testé séparément sur les neuf pages et les dix rubriques de paramètres. |
| Dialogues | Vérification hors écran des fiches, transferts, options, ajouts, notifications, préférences par dépôt, conflits, journal et annulation des saisies sensibles. Les polices chargées doivent couvrir les caractères français. |
| Démarrage | Test du verrou de session entre processus, de l’ouverture différée de Qt, de la fenêtre de messages Windows sans icône supplémentaire et de la fermeture suivie d’une réouverture. Le rechargement a conservé le processus et la géométrie de l’aperçu. |
| Migration | Essai complémentaire à partir du code historique 5.4 sur données fictives. DPAPI Windows réel, profil, jeton fictif, historique et éditions en attente conservés. Une liste synthétique de 15 sources avec 14 favoris est reprise sans notification en double. La valeur de démarrage a été simulée. |
| Synchronisation | Le moniteur, le message ntfy et la réception Windows communiquent en mémoire. Vérifications des deux actions mobiles, des appuis répétés, de la déduplication d’une livraison, des favoris, du retour de liste chiffré et du bouton ZIP du client. Vérification du YAML et compilation des trois scripts Python intégrés. |
| Transferts | Archives normales, corruption, empreinte erronée, noms et liens dangereux, limites, volume libre, doublons, pause, reprise HTTP, interruption pendant et après extraction, annulation et refus de suppression d’un fichier substitué. |
| Mise à jour | Installation privée de Qt depuis les deux paquets Windows x64 téléchargés, import depuis le dossier isolé et démarrage du paquet de contrôle. Une mauvaise empreinte empêche l’installation. Des réponses GitHub simulées vérifient le refus des versions non validées et la préservation du programme précédent. |
| Confidentialité | Vérification des exports, du chiffrement des fichiers de profil et de la liste synchronisée, du filtrage de l’historique, des messages de diagnostic et des fichiers ajoutés à Git. Le texte des notifications est transmis au service ntfy choisi pour leur livraison. |

## Principales corrections

- Le tableau de bord du client configuré appelle désormais le diagnostic du récepteur. Ce défaut ne se manifestait pas en démonstration.
- Le mode de test du moniteur laisse les versions et l’historique intacts. Les nouveaux tests et simulations sont exclus du calcul du dernier contrôle réussi. Une erreur partielle est signalée après enregistrement des résultats valides.
- Une sauvegarde chiffrée permet de reprendre après une corruption du cache. Si le cache présent est illisible et qu’aucune sauvegarde fiable ne peut être récupérée, le contrôle s’arrête.
- Les commandes ZIP différées ou refusées par une file pleine restent à confirmer. Les commandes enregistrées sont dédupliquées. La disponibilité des anciennes demandes reste limitée par le cache ntfy et la durée de validité.
- Un ZIP dont l’empreinte est refusée reste à part sous le suffixe `.zip.refuse`. Une interruption réseau peut conserver le téléchargement partiel en pause si le serveur fournit une empreinte et si des octets ont été reçus. Une file chiffrée endommagée ne démarre aucun transfert.
- La migration prépare un profil séparé. La vérification des modules Qt et des empreintes précède toute activation. Le client Windows et les outils du moniteur ont des listes de dépendances distinctes.

## Mesures au repos

Médianes de trois processus neufs par version, par phases d’environ quatre secondes. Le scénario de `bench65.py` utilise une fenêtre Qt fictive hors écran de 975 × 724. Il exclut l’icône, le réseau, les téléchargements et le processus de l’atelier. La référence est la V6.5 avant retrait de l’ancienne interface. La 5.4 active n’a pas été mesurée.

| Mémoire résidente moyenne par phase | Avant | Après |
| --- | ---: | ---: |
| Récepteur importé, avant Qt | 25,22 Mio | 24,43 Mio |
| Vue Qt rendue | 87,09 Mio | 86,57 Mio |
| Fenêtre masquée | 86,93 Mio | 86,42 Mio |

Le CPU mesuré sur un cœur s’affiche à 0,0 % sur les deux séries. La durée et la résolution de ces mesures ne permettent pas de conclure à une baisse de CPU. Les écarts de mémoire sont faibles. Une fenêtre masquée conserve Qt en mémoire.

## Essais complémentaires sur appareils réels

- La liste chiffrée du moniteur en production a été lue dans un profil de recette isolé. Les publications ont été recoupées avec GitHub. Le moniteur de la branche de développement n’a pas été activé sur ces données.
- Sur iPhone, un appui sur la bannière de test ouvre ntfy. Le lien GitHub reste distinct. Les deux commandes signées ont ouvert la publication sur le PC et déclenché un seul transfert. La traduction automatique a été relue et corrigée pour cet essai.
- Le transfert réel a été vérifié, le dossier ouvert et l’archive téléchargée supprimée. Un autre ZIP livré dans l’archive a été conservé. Le banc de test a envoyé la confirmation après vérification séparée de cette distinction. Un test local couvre ce cas dans le gestionnaire automatique.
- Le profil reste lisible et ses paramètres sont conservés après redémarrage. Le lancement automatique de la recette n’a pas été constaté. Le registre local et le fournisseur système ont donné des résultats différents. Les inscriptions temporaires ont été retirées. La V6 vérifie désormais les deux lectures et signale les divergences sans valider le réglage. Ce contrôle ne prouve pas l’exécution à la prochaine session.

## Dernière recette isolée

La [recette GitHub Actions du commit 08cd42d](https://github.com/Yelttaa/Release-Tracker/actions/runs/52091102581) a réussi sur Windows Server 2025. Elle récupère le commit public sans authentification. Les tests fonctionnels utilisent des identifiants aléatoires éphémères, une liste fictive et des réponses HTTP en mémoire. Aucun planificateur, état, secret ou canal de notification de production n’est utilisé. Les dépendances sont préparées avant les tests.

| Contrôle | Constat |
| --- | --- |
| Démarrage Windows | Dans la VM GitHub uniquement, la commande temporaire a été inscrite dans Run, relue par le fournisseur Windows, reconnue une seule fois dans Win32_StartupCommand et retirée. La commande a ensuite été rejouée sur un profil fictif. Le récepteur réduit a conservé son verrou et n’a ouvert aucune fenêtre Qt. La VM n’a pas rouvert de session. |
| Profil neuf | Quand la clé Run n’existe pas encore, son absence doit être confirmée par l’énumération de la clé parente et la lecture locale. Les erreurs d’accès et les divergences bloquent la validation. Le contrôle de registre local sur une clé temporaire indépendante a reproduit la divergence du poste de développement. Cette clé a été retirée. |
| Mise à jour fictive | Le contrôle automatique a préparé la version de test 651 à partir de 650, conservé le paquet précédent et refusé une deuxième préparation. Les deux paquets ont subi le contrôle des imports. Une restauration locale a conservé les données témoins. Un second essai dans un Python vierge a installé Qt 6.12.1 depuis les deux paquets locaux vérifiés par empreintes. L’API et la réponse de vérification de signature étaient simulées. |
| Traduction | La publication de référence archivée a produit dix points en français avec le modèle local, sans retouche ni envoi. Le contrôle a retrouvé les termes techniques, les avertissements et les deux actions. Les changements de version, les marqueurs manquants ou inversés et certaines pertes de négation ou d’ordre temporel entraînent un retour à la phrase source. Il reste impossible de garantir la qualité de toutes les traductions futures. |
| Régressions | Les dossiers temporaires de tests utilisent leur chemin Windows résolu. Les protections contre les liens et jonctions restent actives. Les neuf pages Qt ont été rendues hors écran. |

## Redémarrage réel de Windows

Un profil temporaire chiffré contenant uniquement des données fictives a été lancé par un raccourci indépendant du dossier Démarrage de l’utilisateur. Après redémarrage, l’Explorateur Windows a lancé une seule instance en arrière-plan. Un second processus a confirmé que le verrou de cette instance était déjà pris.

La barre des tâches a reconnu l’icône native. Un double-clic simulé sur le gestionnaire de cette icône a ouvert la fenêtre Qt. Sa fermeture a laissé le même processus actif. Le test excluait le récepteur réseau et la mise à jour automatique. La création de sockets Python était bloquée. Les contrôles avant et après ouverture de la fenêtre n’ont relevé aucune connexion TCP ni aucun point de terminaison UDP pour le processus.

Le processus a été arrêté normalement. Le raccourci et le profil de test ont été supprimés. L’inscription initiale est restée en place. Ce test prouve le lancement automatique **par raccourci**. L’installation définitive emploie la clé **Run**. L’inscription dans cette clé a été vérifiée sur le serveur Windows jetable. Son exécution à la prochaine session du poste reste à confirmer après activation.

## Validation encore requise

1. Après accord, vérifier la sauvegarde et l’inscription Run avant de lancer le client. Si la vue locale diffère de celle de Windows, suspendre la bascule. À l’ouverture de session suivante, confirmer le lancement unique du client installé. En cas d’échec, suivre le [guide de retour arrière](MIGRATION-V6.5.md).
2. À la bascule autorisée, contrôler le premier cycle réel du moniteur compatible, ntfy et le récepteur Windows, puis le deuxième contrôle à la cadence habituelle. Le test GitHub isolé ne contacte jamais le téléphone. Éviter tout deuxième planificateur sur les données de production.
3. Lors de la première diffusion d’une véritable version supérieure, contrôler la signature GitHub du commit attribué au propriétaire et le démarrage du nouveau paquet à la session suivante. Une version fictive ne doit pas être publiée pour ce contrôle.
4. Obtenir la validation de la bascule avant toute opération sur la branche stable ou l’installation active. Le retour arrière local ne restaure pas l’état du moniteur distant.
