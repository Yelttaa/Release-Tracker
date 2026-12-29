# Transition vers Release Tracker 7.3

Cette procédure est réservée à une bascule autorisée. Un envoi sur la branche de développement ne l’exécute pas.

## Versions et téléchargements

| Événement | Téléchargée | Installée |
| --- | --- | --- |
| Fichier direct vérifié et publié sur le PC | Nouvelle version | Déclarée automatiquement |
| Archive extraite et vérifiée | Nouvelle version | Déclarée automatiquement |
| Archive seule, y compris si le lecteur manque | Nouvelle version | Inchangée |
| Demande en attente, interruption ou échec | Inchangée | Inchangée |
| Correction manuelle ou effacement | Inchangée | Choix de l’utilisateur |
| Corbeille ou relecture du même compte rendu | Inchangée | Inchangée |

Une déclaration ne garantit ni la présence ni le fonctionnement du mod en jeu. Le client ouvre le dossier selon les préférences et n’exécute aucun fichier. Les dossiers des jeux ne doivent jamais être choisis pour les téléchargements. Dans un lot, chaque fichier est contrôlé séparément. La version téléchargée reflète le dernier transfert réussi. La déclaration d’installation attend la vérification de tous les fichiers demandés ensemble et l’extraction complète de leurs archives. Un résultat tardif de la même demande n’annule pas une correction manuelle plus récente.

## Conservation

Le délai de nettoyage est désactivable globalement et par dépôt. Une durée de 48 heures se compte à partir de la fin du dernier transfert d’un même dossier. Le PC doit autoriser le nettoyage. Le téléphone peut demander de conserver un dossier ou de prolonger le délai. Aucun ordre du téléphone ne supprime un fichier.

Seuls les nouveaux dossiers temporaires placés sous le répertoire géré du profil sont candidats. Le client vérifie l’identité du dossier, le dépôt actif, le contenu complet et les empreintes des fichiers. Les anciens téléchargements, les emplacements personnalisés, les dossiers épinglés, les autres types de dépôt, les extensions et les arborescences comportant un `manifest.json` sont protégés. Sans validation ou sans Corbeille Windows disponible, le client conserve les fichiers.

## Préparation en environnement séparé

1. Relever les compteurs des deux appareils, la version du client, le démarrage Windows, la version du Worker et le prochain contrôle. Attendre la fin des écritures et des transferts.
2. Conserver une copie chiffrée et restaurable du profil Windows complet, des réglages, du registre des transferts, des identités et des historiques. Inclure les protections locales et les anciennes sauvegardes. Une copie de préférences seule ne suffit pas. Conserver les dossiers de téléchargement séparément. Vérifier la réouverture de la copie sous le compte Windows d’origine.
3. Vérifier une sauvegarde restaurable du relais, de son stockage et de sa configuration. Conserver l’origine HTTPS, la même classe Durable Object, la liaison SQLite, la clé Web Push et les associations. Ne pas transférer ces données dans un site de démonstration.
4. Tester sur copie le passage au modèle 73 et sa répétition. Comparer les dépôts, favoris, catégories, réglages indépendants, versions, activités et transferts. Les anciens ordres d’installation et leurs autorisations ne sont pas repris. La 7.3 ne récupère de l’ancienne politique Windows que les exclusions de dossiers et d’extensions.
5. Après publication stable autorisée, vérifier la signature GitHub du commit du manifeste `mobile/release73.json`. Le lanceur 7.2 vérifie une autre liste de fichiers. Préparer un dossier neuf avec `python -B mobile/tools/transition72.py --prepare-only "<ancienne installation>/application/mobile/.local/updates71" "<nouvelle installation>"`. Vérifier les empreintes et le démarrage Qt isolé. L’outil n’active ni le client ni le relais.

## Bascule et retour arrière

Lors de la bascule autorisée, fermer proprement l’ancien client et vérifier son verrou. Déployer la révision validée du relais, préserver la planification toutes les 30 minutes et rattacher le nouveau client au profil vérifié. Contrôler une instance unique, l’accès depuis l’iPhone existant, le lancement automatique et la synchronisation. Tester une archive et un fichier direct. Vérifier la correction manuelle, la file hors ligne, l’unicité des confirmations et la conservation des données. Garder la 7.2 désactivée et ses sauvegardes.

En cas d’écart, suspendre les nouvelles commandes. Garder une copie de l’état postérieur, arrêter le candidat, puis rétablir ensemble le relais et le client précédents à partir des copies vérifiées. Avant de reconnecter une ancienne version, contrôler séparément les anciens ordres et les autorisations automatiques. Ne pas restaurer une file contenant une opération d’installation susceptible de s’exécuter. Rapprocher les nouveaux événements sans rejouer les transferts. Vérifier le catalogue, les associations, le démarrage et le contrôle suivant avant de reprendre.
