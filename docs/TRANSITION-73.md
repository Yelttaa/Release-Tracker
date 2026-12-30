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

Le délai de nettoyage est réglable globalement et par dépôt. Pour **15 minutes**, Windows attend une première ouverture du nouveau dossier dans l’Explorateur après vérification du fichier direct ou extraction vérifiée. Si la demande d’ouverture échoue ou reste désactivée, Release Tracker conserve le dossier jusqu’à une ouverture réussie depuis l’application. Réouvrir le dossier ne réinitialise pas le délai.

Les dossiers déjà terminés avant la 7.3.3 ne disposent pas d’heure d’ouverture. Ils utilisent l’heure de fin vérifiée, comme pour le délai de 48 heures. Un délai plus court peut donc rendre d’anciens dossiers admissibles dès le prochain contrôle. Le dernier fichier du dossier détermine son échéance. Le PC doit autoriser le nettoyage. Le téléphone peut demander la conservation ou un report.

Le client vérifie le reçu du transfert, l’identité du dossier temporaire, le dépôt actif et la stabilité du contenu. À 15 minutes, il accepte aussi les dossiers entièrement vidés. Le réglage local **À 15 min, inclure les dossiers modifiés** autorise la mise à la Corbeille du dossier complet, y compris les fichiers personnels ajoutés depuis le téléchargement. Il est désactivé par défaut. Pour les autres délais et pour l’archivage, les empreintes doivent toujours correspondre à celles d’origine.

Un verrou Windows suspend le déplacement. Une fois le verrou libéré, le client vérifie à nouveau les protections lors d’un prochain échange avec le relais. Les téléchargements sans reçu admissible, les destinations personnalisées, les dossiers d’installation ou épinglés, les extensions et les arborescences comportant un `manifest.json` restent protégés. Sans Corbeille Windows disponible, le client conserve les fichiers.

## Préparation en environnement séparé

1. Relever les compteurs des deux appareils, la version du client, le démarrage Windows, la version du Worker et le prochain contrôle. Attendre la fin des écritures et des transferts.
2. Conserver une copie chiffrée et restaurable du profil Windows complet, des réglages, du registre des transferts, des identités et des historiques. Inclure les protections locales et les anciennes sauvegardes. Une copie de préférences seule ne suffit pas. Conserver les dossiers de téléchargement séparément. Vérifier la réouverture de la copie sous le compte Windows d’origine.
3. Vérifier une sauvegarde restaurable du relais, de son stockage et de sa configuration. Conserver l’origine HTTPS, la même classe Durable Object, la liaison SQLite, la clé Web Push et les associations. Ne pas transférer ces données dans un site de démonstration.
4. Tester sur copie le passage au modèle 73 et sa répétition. Comparer les dépôts, favoris, catégories, réglages indépendants, versions, activités et transferts. Les anciens ordres d’installation et leurs autorisations ne sont pas repris. La 7.3 ne récupère de l’ancienne politique Windows que les exclusions de dossiers et d’extensions.
5. Attendre la publication stable autorisée et utiliser une copie propre de la révision signée qui publie `mobile/release73.json`. La 7.2 vérifie exclusivement la liste de fichiers de `mobile/release72.json`. Son contrôle quotidien ne peut donc pas activer ce changement de génération. Le manifeste 7.2 et les installations existantes restent intacts.

## Préparation du nouveau lanceur

Depuis la racine de cette copie et sous le compte Windows d’origine, choisir un dossier neuf, hors des installations existantes et des dossiers de jeu. Remplacer les chemins entre chevrons. L’ancienne instance peut rester active tant qu’aucun transfert ni aucune mise à jour ne sont en cours.

```powershell
python -I -B mobile/tools/transition72.py --prepare-only "<ancienne installation>/application/mobile/.local/updates71" "<nouvelle installation>"
python -I -B mobile/tools/transition72.py --verify-only "<nouvelle installation>"
```

La première commande contrôle le propriétaire, le signataire et le statut de signature vérifié par GitHub sur le commit du manifeste stable de `main`. Elle exige la concordance du manifeste avec la copie locale, récupère les fichiers à ce commit précis et vérifie chaque SHA-256. Elle vérifie aussi la version 7.2 par son empreinte connue, prépare Qt et essaie le démarrage des modules dans un processus isolé sans fenêtre. Aucun profil n’est lié et aucune entrée de démarrage n’est créée.

Le dossier `application` contient le lanceur et le candidat 7.3. Le dossier voisin `retour` contient une copie vérifiée du paquet précédent, séparée du chemin d’import Python. Le profil et les données du relais doivent toujours être sauvegardés séparément. La seconde commande vérifie de nouveau le candidat, le lanceur, son environnement Qt, l’absence de profil actif et la copie de secours. Elle lit le numéro de commit enregistré sous DPAPI lors de la préparation. Comparer ce numéro à la révision signée attendue avant de poursuivre. Cette vérification locale ne sollicite pas GitHub. Si une étape échoue, conserver l’ancienne installation et renoncer à la bascule.

## Bascule et retour arrière

Lors de la bascule autorisée, fermer proprement l’ancien client et vérifier son verrou. Déployer la révision validée du relais, préserver la planification toutes les 30 minutes et rattacher le nouveau client au profil vérifié. Contrôler une instance unique, l’accès depuis l’iPhone existant, le lancement automatique et la synchronisation. Tester une archive et un fichier direct. Vérifier la correction manuelle, la file hors ligne, l’unicité des confirmations et la conservation des données. Garder la 7.2 désactivée et ses sauvegardes.

Après la première activation, le contrôle quotidien paramétrable utilise le canal 7.3. Une corrective est préparée en parallèle et essayée au prochain lancement. Si elle s’arrête avant le signal de santé, le lanceur revient au paquet 7.3 validé précédent et bloque la révision fautive. Un client encore vivant n’est jamais doublé ou arrêté de force. Si le premier lancement de la génération 7.3 échoue, le lanceur s’arrête et le retour majeur est manuel. Il ne faut jamais démarrer le moteur 7.2 sur le profil et le relais 7.3.

En cas d’écart, suspendre les nouvelles commandes. Garder une copie de l’état postérieur, arrêter le candidat, puis rétablir ensemble le relais et le client précédents à partir des copies vérifiées. Avant de reconnecter une ancienne version, contrôler séparément les anciens ordres et les autorisations automatiques. Ne pas restaurer une file contenant une opération d’installation susceptible de s’exécuter. Rapprocher les nouveaux événements sans rejouer les transferts. Vérifier le catalogue, les associations, le démarrage et le contrôle suivant avant de reprendre.
