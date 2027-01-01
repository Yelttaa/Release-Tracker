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

Dans le candidat 7.3.6, le délai global ou propre au dépôt part de la fin vérifiée du transfert, extraction comprise. Pour plusieurs fichiers dans un même dossier, le dernier transfert réussi détermine l’échéance. Ouvrir le dossier, déplacer des fichiers ou quitter l’interface ne relance pas le compteur. Le client doit être actif en arrière-plan. Après un arrêt, il consulte les demandes du téléphone avant de traiter les échéances dépassées.

À **15 minutes**, Windows accepte un dossier temporaire vide, une arborescence vide et un sous-ensemble des fichiers reçus restés à leur emplacement et inchangés. Pour les nouvelles extractions, le client enregistre localement les chemins relatifs et empreintes au moment de la vérification. Il n’inspecte jamais la destination des fichiers déplacés. Pour les anciens reçus sans inventaire détaillé, un dossier d’archive partiellement vidé reste protégé si son contenu ne peut pas être authentifié. Les autres délais et l’archivage continuent d’exiger le contenu intégral d’origine.

L’ancienne option d’inclusion des modifications est ignorée. Un fichier ajouté ou modifié protège le lot entier. Les extensions, dossiers associés, destinations personnalisées, liens et dossiers remplacés restent exclus. Une source limitée au téléchargement nécessite aussi la même identité GitHub approuvée par le PC. Un délai initial nul ne se transforme pas rétroactivement en échéance automatique.

Dans l’historique, **Toujours conserver** empêche le nettoyage et **Nettoyer maintenant** avance la vérification sans lever les protections. Les commandes nécessitent une association valide. En cas de verrou, le PC réessaie en arrière-plan. Une simple fenêtre de l’Explorateur qui autorise le déplacement ne suffit pas à bloquer l’opération. Sans Corbeille Windows disponible, le client conserve le dossier. Un déplacement dont le résultat est incertain après un arrêt brutal n’est jamais rejoué automatiquement. L’opération laisse la version déclarée et l’historique intacts.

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
