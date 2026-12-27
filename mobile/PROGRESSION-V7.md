# Release Tracker V7 Mobile · progression de la recette

## Reprise

Travailler exclusivement dans `mobile/` sur `v7-mobile`. Conserver la version stable, ses données et sa surveillance. Ne pas initialiser de nouvelle identité, écraser le profil, publier les fichiers de `.local/` ou réassocier un appareil qui fonctionne. Le guide [DEPLOIEMENT.md](DEPLOIEMENT.md) décrit le renouvellement, les vérifications et le retour arrière.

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

Les 12 ressources publiques du déploiement `9f67ad3` correspondent aux fichiers locaux vérifiés. Les derniers changements portent sur le client Windows de recette, les tests et la documentation. Aucune nouvelle publication du Worker n’est nécessaire. Maintenir la production et ses notifications séparées. La recette vérifie l’absence du client Windows, sans arrêter le PC.
