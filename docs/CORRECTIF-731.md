# Préparation de la 7.3.1 et retour à la 7.3.0

Cette procédure ne s’exécute pas au lancement. Le passage sur le canal stable nécessite une autorisation distincte. La migration 7.2 vers 7.3 ne doit pas être rejouée pour ce correctif.

## Avant la publication

1. Relever en privé la référence signée du canal 7.3.0, les empreintes des fichiers Windows, le lanceur, son environnement, le profil chiffré, le démarrage, la version du Worker et son espace SQLite. Garder les anciennes sauvegardes. Créer une nouvelle [sauvegarde cohérente](SAUVEGARDE-73.md) et essayer sa restauration dans un profil hors ligne, sous le même compte Windows. Ne jamais déposer les exports dans Git.
2. Comparer les identifiants des dépôts, favoris, commandes et transferts, les versions déclarées, les préférences, l’historique, les originaux et le cache. Vérifier la file séparément. La première mutation 7.3.1 retire le rattrapage historique et marque la transition par `queue731`. Les demandes explicites, les nouveautés récentes et une réservation encore active sont préservées. Un indicateur de lecture ne prouve pas une consultation.
3. Vérifier le manifeste `mobile/release73.json`, la liste fermée des fichiers, le démarrage Qt isolé et les tests. La publication sur le canal signé peut déclencher une mise à jour automatique. La préparer seulement quand le relais et le retour arrière sont prêts.

## Bascule après autorisation

1. Déployer d’abord le relais validé sur la même origine avec les mêmes liaisons, le même stockage, les mêmes clés et le déclencheur de trente minutes. Écarter toute configuration de laboratoire. Vérifier la lecture avec l’ancien client et l’absence de renvoi historique.
2. Publier le manifeste par le canal signé habituel et vérifier sa signature. Vérifier que le client authentifie la révision, télécharge le seul paquet autorisé, contrôle chaque empreinte et signale son démarrage. Contrôler une seule instance et la même entrée de démarrage. Conserver le paquet précédent.
3. Rouvrir la PWA existante en ligne. Vérifier l’association et le nouveau cache sans effacer les données du site. Comparer les mêmes compteurs, puis ouvrir une archive sur les deux appareils. Contrôler l’original immédiat, la révision commune et la réutilisation des notes sans deuxième inférence. Ne pas déclencher de vrais transferts ou de notifications de test sans accord.

Seuls les nouveaux transferts avec un reçu local 7.3.1 peuvent devenir éligibles à la Corbeille. La préférence existante reste applicable. Un refus de la Corbeille laisse le dossier en place. Ne jamais attribuer un reçu aux anciens transferts.

## Retour arrière

En cas d’erreur de signature, de divergence de données ou de dysfonctionnement critique, arrêter la bascule. Conserver un instantané supplémentaire de l’état récent, empêcher une nouvelle proposition du paquet défectueux et sélectionner le dernier paquet local vérifié. Contrôler son démarrage avant de reprendre les commandes. Ne jamais contourner la vérification des versions en modifiant le manifeste.

Rétablir si nécessaire le déploiement précédent du Worker en gardant la même origine, les mêmes clés et le même espace SQLite. Le code 7.3.0 peut reconstruire la file historique. Une restauration du code ne restaure pas les données. Ne restaurer une base endommagée qu’après comparaison isolée et rapprochement des écritures postérieures à l’instantané, en particulier les commandes déjà exécutées. Vérifier à nouveau les profils, les transferts, les alertes, l’association et le prochain contrôle. Ne jamais réactiver les anciens déclencheurs en parallèle.
