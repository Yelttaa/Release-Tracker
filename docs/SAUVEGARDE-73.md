# Sauvegarde et reprise de la 7.2 avant la 7.3

Cette liste complète la [procédure de transition](TRANSITION-73.md). Un changement de version Windows, un changement de Worker et une restauration de données sont trois opérations distinctes. Ne les lancer qu’après autorisation.

## Contenu du point de reprise

| Élément | À conserver en privé | Contrôle indépendant |
| --- | --- | --- |
| Client Windows | Lanceur, paquet actif, précédent paquet de secours, manifeste d’origine, environnement Python et Qt | Vérifier les empreintes des fichiers contre le manifeste signé de référence. Confirmer le lancement hors ligne dans un profil de test. |
| Profil Windows | Liaison vers le profil, identité, sources approuvées, réglages, protections locales et historique des transferts | Rouvrir sous le même compte Windows, vérifier le déchiffrement DPAPI, les états terminaux et la concordance des identifiants. |
| Démarrage | Commande du client unique, raccourci et emplacement de l’environnement | Relever la commande avant la bascule. Conserver le lanceur précédent désactivé sur le disque. |
| Relais | Identifiant du déploiement, origine HTTPS, espace de stockage, classe, déclencheur et liaisons | Vérifier que la révision reçoit tout le trafic et que le contrôle a lieu toutes les 30 minutes. Ne jamais copier de secrets dans un rapport. |
| Données distantes | Export natif récent du bon objet, base SQLite, journal WAL éventuel et marqueur de restauration | Refuser un export incomplet. Vérifier l’archive, le journal et l’intégrité SQLite sur une copie. Rouvrir les données et les notes puis comparer les événements et les appareils. |

Conserver hors du dépôt les sauvegardes chiffrées, les empreintes et le lecteur de secours. La protection DPAPI dépend des clés du compte Windows d’origine. Un autre profil ne suffit pas pour garantir la reprise. Ne pas déplacer ni effacer les anciens dossiers, les téléchargements ou les fichiers des utilisateurs.

## Quand interrompre la bascule

1. Attendre la fin des opérations en cours. Fermer proprement le client et vérifier la libération du verrou. Limiter les commandes nouvelles pendant la prise des deux images. Garder la surveillance active.
2. Prendre deux lectures locales stables. Vérifier l’absence de transfert ou de mise à jour en attente. Consigner en privé l’heure UTC de chaque copie et la version du client et du relais. Ne pas confondre une ancienne copie intègre avec l’état actuel.
3. Contrôler sur copie les dépôts actifs, les favoris, les versions, les réglages, les événements, les transferts, les notifications en attente et les abonnements. Comparer les identifiants et les états des transferts sur la période commune. Les volumes locaux et distants peuvent différer par ancienneté, importation ou rétention. Expliquer tout écart avant de poursuivre.
4. Si une lecture échoue, si une copie manque, si un état change pendant la capture ou si le point de restauration n’est plus disponible, reporter la migration. Ne jamais remplacer une sauvegarde validée par une tentative incomplète.

## Si un retour est nécessaire

1. Suspendre les commandes nouvelles. Conserver séparément les données postérieures et les événements encore à rapprocher. Quitter le candidat et vérifier qu’aucun autre client ne consomme la file.
2. Rétablir en environnement isolé une paire compatible de versions du Worker et du profil. La conversion 7.3 retire d’anciens champs et ordres. Un retour du seul code ne recrée pas ces données. Écarter les anciennes autorisations d’installation, les commandes obsolètes et tout envoi déjà confirmé. Garder les automatismes de modification de fichiers et de nettoyage désactivés.
3. Préférer les originaux intacts lorsque c’est possible. Si une restauration distante est indispensable, vérifier le marqueur, sa disponibilité et les écritures ultérieures à préserver avant toute action autorisée. Un export SQLite vérifié localement ne garantit pas la disponibilité du mécanisme de restauration distant.
4. Après validation, remettre en service le relais compatible avec le même nom d’hôte, les mêmes liaisons et la même clé Web Push. Reconnecter uniquement le client précédent et rétablir son enregistrement de démarrage. Contrôler l’association iPhone, la version Windows, le catalogue, les réglages, les historiques et le contrôle autonome suivant. Ne réactiver aucune ancienne automatisation parallèle.
