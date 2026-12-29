# Transition contrôlée et retour à la 7.1.5

Ce guide décrit une opération future, à réaliser uniquement après autorisation. La préparation ne change ni le démarrage Windows ni le relais en service.

## Avant la bascule

1. Relever en privé la révision du Worker, son origine HTTPS, la liaison vers le Durable Object SQLite, la planification, le lanceur Windows et la valeur de démarrage `ReleaseTrackerUnified71`. Relever les identifiants des derniers événements et commandes sans les publier.
2. Attendre la fin des transferts et des écritures. En cas de changement, refaire une sauvegarde cohérente au dernier moment. Conserver intégralement le lanceur, son environnement Python, les paquets, le lien DPAPI, le profil, la base SQLite sauvegardée avec son API, les préférences, l’historique paginé et les dossiers gérés. Conserver aussi la première sauvegarde. Relire le contenu, comparer ses empreintes, vérifier SQLite et faire un essai hors réseau sur une copie.
3. Vérifier la disponibilité de la [restauration ponctuelle SQLite de Cloudflare](https://developers.cloudflare.com/durable-objects/best-practices/access-durable-objects-storage/). Consigner le point de reprise exact et l’heure UTC avant écriture. Un export applicatif ne contient pas l’intégralité de la base distante ou des secrets. Préserver les clés, les sessions et le même espace de stockage.
4. Après publication autorisée, vérifier le commit signé du manifeste stable, son auteur, son intégrité et la correspondance avec les fichiers validés. Une signature de commit ne constitue pas une signature Authenticode. Interrompre en cas d’écart. Conserver `release71.json` et les sources du paquet précédent.
5. Depuis un environnement Python de confiance, lancer uniquement la préparation avec `python -B mobile/tools/transition72.py --prepare-only "<ancienne installation>/application/mobile/.local/updates71" "<nouvelle installation>"`. La destination doit être absente et son parent doit exister. Le lanceur installé en 7.1.5 ne connaît pas la nouvelle liste de fichiers. L’outil contrôle le paquet local de secours, les 31 fichiers du candidat et Qt hors écran. Il ne transfère aucune identité.

## Au moment de la bascule

1. Suspendre les nouvelles commandes pendant la vérification. Maintenir un seul déclencheur du relais à 30 minutes. Ne jamais associer le laboratoire au profil actif. Déployer le code approuvé sur la même origine avec les mêmes liaisons et secrets. Vérifier l’accès au catalogue avant tout changement du démarrage.
2. Quitter proprement l’ancien client et vérifier la libération de son verrou. Conserver son dossier et son environnement. Sous le même utilisateur Windows, dupliquer uniquement le lien chiffré `application/mobile/.local/pc/profile71.dpapi` vers la même position dans le nouveau dossier, sans écrasement. Vérifier qu’il désigne le profil initial. Ne pas dupliquer une file de commandes active.
3. Lancer le nouveau `application/mobile/unified71.py` avec l’interpréteur validé et `--background`. Vérifier l’instance unique, la version réelle, l’absence d’erreur et la fin de la phase de test du lanceur. Comparer les identifiants, favoris, préférences, versions, événements et transferts aux relevés. Vérifier l’icône existante sur l’iPhone, l’association, le cache et le retour d’une modification réversible.
4. Une fois ces vérifications réussies, enregistrer le même lanceur avec `--register`. Vérifier la valeur unique et les raccourcis. Contrôler le premier démarrage de session, un cycle autonome complet et la réception d’une seule alerte de validation autorisée. Garder les installations automatiques désactivées pour les règles non approuvées.

## Si un contrôle échoue

1. Arrêter la bascule. Conserver les fichiers, journaux et événements survenus depuis la sauvegarde. Ne pas rejouer une commande dont l’issue est inconnue. Quitter proprement le client candidat.
2. Si le nouveau processus quitte avant de confirmer son initialisation, le superviseur tente le paquet local de secours. Vérifier la version effectivement chargée. Pour un retour durable, rétablir le lanceur 7.1.5 d’origine, son interpréteur et l’ancienne valeur de démarrage. Ne pas lancer deux clients en parallèle.
3. En cas de défaut du relais, rétablir la révision précédente du Worker en préservant les données. Contrôler les liaisons, le déclencheur et l’accès mobile. Une restauration du code ne rembobine pas les données SQLite.
4. En cas de divergence des données, suspendre les écritures concernées et comparer les copies dans un dossier isolé. Restaurer les données uniquement après validation explicite et rapprochement des nouveaux événements. Une restauration ponctuelle de la base distante peut annuler des modifications récentes. Ne pas écraser le profil courant, supprimer les téléchargements ni modifier les dossiers de jeu.
5. Rapprocher de nouveau les deux catalogues et les historiques, vérifier la file, l’instance unique, les favoris et le prochain contrôle. Conserver les deux installations et toutes les sauvegardes jusqu’à confirmation du retour.
