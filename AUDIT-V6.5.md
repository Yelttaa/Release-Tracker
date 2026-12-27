# Audit de Release Tracker 6.5

**Décision de recette** — La branche `v6` est utilisable en aperçu et en recette isolée. Garder la 5.4 en production jusqu’à validation des scénarios réels ci-dessous.

## Contrôles effectués

Les 140 tests locaux ont réussi sous Windows. Les essais utilisent des identifiants fictifs, un profil temporaire et des doubles pour les services externes. Le contrôle complémentaire de la suite interdit les connexions réseau, le lancement de fichiers et les modifications des valeurs de démarrage depuis le processus de test.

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

## Validation encore requise

1. Sur un compte Windows de recette, confirmer le lancement automatique après ouverture de session, l’icône native, son double-clic, la reconnexion, puis le retour arrière décrit dans le [guide](MIGRATION-V6.5.md). Vérifier que le démarrage antérieur reste identique.
2. Sur un canal de recette indépendant, confirmer un cycle GitHub Actions, ntfy, iPhone et Windows avec réception effective, appuis répétés, PC arrêté puis rallumé et transfert complet. Éviter un deuxième planificateur sur les données de production.
3. Vérifier la distribution avec une version supérieure signée et autorisée, la mise à jour depuis un poste sans Qt, puis le démarrage de la version installée à la session suivante. Mesurer la mémoire et le CPU pendant une session prolongée.
4. Obtenir la validation de la bascule avant toute opération sur la branche stable ou l’installation active. Le retour arrière local ne restaure pas l’état du moniteur distant.
