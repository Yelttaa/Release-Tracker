# Release Tracker · inventaire V6.5.1 et préparation de la V7.1

Ce document décrit la branche de développement. Il ne valide ni une bascule ni le retrait d’un client. Les données, rapports et captures de l’utilisateur restent hors du dépôt.

## Périmètre et méthode

La référence est le client stable Windows 6.5.1, son moniteur et son protocole de notifications. Les parcours ont été rapprochés des modules du récepteur, du modèle Qt, des transferts, des archives, des migrations, des notes et du suivi GitHub. Les essais distinguent la régression du code commun, les contrôles du nouveau relais et les gestes qui restent à faire sur le matériel du propriétaire.

| Parcours de la V6.5.1 | Correspondance en V7.1 | Limite ou preuve |
|---|---|---|
| Fenêtre sombre en français, thème, marges, icônes et tableaux | Qt réemploie le modèle Windows. La PWA propose cinq onglets. | Rendus hors écran Qt et WebKit. Les couleurs communes sont des préréglages. L’accent personnalisé d’origine reste disponible dans la copie privée. |
| Recherche, tri, filtres, favoris, catégories, sélection multiple et alias | Liste Windows, fiche et favoris communs. Alias locaux, catégories partagées. | Essais aller-retour et conflits. Les menus diffèrent selon l’appareil. |
| Ajout, pause, reprise et édition du suivi | Ajout public, retrait réversible et réactivation. Autorisation distincte des commandes sur le PC. | Unified limite à 20 actifs et 80 entrées conservées. Un appareil distant ne peut autoriser un chemin. |
| Version locale, manifeste, version disponible, date et statut | Déclaration, preuve de fichiers ou téléchargement seul avec provenance. Vue groupée dans Mes dépôts → Installations. | Comparaison des tailles et contenus attendus sans déplacement d’installation. Une différence retire la preuve et préserve une déclaration indépendante. |
| Préversions, version ignorée, rappel de 24 h et lecture | Champs partagés, rappel et lecture via le relais. | La fiche iPhone gère le rappel et le retrait d’une alerte. |
| Tableau de bord, dernières publications, contrôles et erreurs | Deux projections du catalogue, tri identique des trois dernières publications, compteurs calculés dans versions.js. | Une coupure, la désactivation de l’actualisation ou le délai entre deux lectures peuvent produire un décalage. |
| Statistiques UTC sur 7 ou 30 jours, volume, classement | Même calcul des échecs, volumes, transferts et classement pour Qt et la PWA. Courbe Windows avec jours manquants distincts des zéros. | Les mesures V6 comblent les jours absents sans doubler une journée V7. |
| Historique, recherches, filtres et export | Chronologie commune, recherche et filtres sur Windows, export local chiffré. Consultation de la copie V6 dans les paramètres Windows après migration. | Le relais garde les événements récents, 40 transferts détaillés et jusqu’à 500 lignes de synthèse. Import de 200 transferts V6 vérifiés au maximum. Le texte privé V6 reste sur le PC. |
| Contrôle planifié toutes les 30 minutes, contrôle à la demande | Worker et Durable Object SQLite autonomes. Vérifier maintenant demande le contrôle, Synchroniser relit les données. | Le contrôle manuel partage une limite de 30 minutes entre PC et mobile. Le laboratoire ne lit pas GitHub. |
| Amorçage sans alerte historique, suivi des nouveautés | Lecture conditionnelle, identification GitHub, métadonnées de version et de fichiers. | Le relais demande quatre publications par dépôt contre une fenêtre V6 de cent. Une rafale plus importante reste une limite. |
| Changement d’archive, promotion, retrait et rétablissement | Empreinte des fichiers et vérification de la stabilité. Trois résultats complets successifs avant de signaler un retrait. | Aucune disparition déduite d’une page pleine. Les anciennes archives sur le PC sont conservées. |
| Dépôt indisponible, retour à la normale, limites API et erreurs réseau | État par dépôt, avertissement au troisième échec, rétablissement, reprise temporisée et respect des limites. | Les contrôles et la chronologie remplacent une partie des diagnostics propres aux workflows V6. |
| Traduction française, résumé, notes originales et versions | Résumé local, conservation du texte d’origine, paramétrage par dépôt. | Les nouvelles traductions nécessitent le client Windows. Tant qu’il est éteint les notes d’origine restent accessibles. |
| ntfy, priorité des favoris, silence et notifications de fin ou d’échec | Abonnement Web Push révocable, bannière discrète, fiche détaillée, plages communes et par dépôt, confirmation et erreurs configurables. | La priorité native ntfy et le récapitulatif quotidien de la V6 ne sont pas reproduits à l’identique. La livraison réelle iOS doit être vérifiée pour cette révision. |
| Actions iPhone répétables, lien GitHub et ZIP sur PC | Commandes depuis la fiche PWA, lien GitHub, nouvelle copie sur confirmation, marqueur d’association. | Les boutons natifs ntfy restent propres à la V6. Les commandes en attente expirent après six heures. |
| Téléchargements simples, sélection de ZIP et lots | ZIP seul, extraction, file, pause, reprise, annulation et nouvel essai. Jusqu’à 12 ZIP admissibles par publication dans le relais. | Le fichier choisi est contrôlé sur GitHub par le PC. En ZIP seul le dossier peut s’ouvrir, le fichier n’est pas lancé automatiquement. |
| Progression, débit, temps restant, simultanéité | États communs, 1 à 4 transferts, limite globale réglable, reprise par plage sur réponse vérifiable. | Après arrêt brutal, une archive complète est contrôlée ou le transfert est signalé en erreur. La nouvelle tentative vise un nom neuf. |
| Intégrité, extraction temporaire, suppression et ouverture | CRC, SHA-256 lorsque disponible, contrôle des noms, liens, volume et espace libre. Suppression limitée au ZIP géré et vérifié. | Pas d’analyse antivirus personnalisée. Ne jamais exécuter le contenu téléchargé. |
| Destination, conservation et rangement | Nom du dépôt puis tiret puis tag. Suffixe de copie en cas de collision. Les versions antérieures comparables et intactes peuvent rejoindre _Archives. | Les anciennes sorties ne sont pas renommées. Windows peut imposer une abréviation du nom ou la neutralisation d’un caractère final. |
| Préparation assistée, fichiers personnels et restauration | Même contrôle de conflits, sauvegarde préalable et création d’une copie séparée, après validation. | Fonctions Windows uniquement. Les essais utilisent des fichiers fictifs et ne modifient aucun jeu. |
| Démarrage réduit, icône native, double-clic, fermeture et instance unique | Registre séparé, verrou du profil, icône native et chargement différé de Qt. | Test sur une clé temporaire. Une ouverture de session réelle reste nécessaire. |
| Mise à jour du logiciel, préparation de Qt et retour | Vérification quotidienne après migration. Manifeste d’un commit vérifié du propriétaire, fichiers épinglés, dépendances contrôlées et essai Qt invisible. | Essai sur version fictive. Le canal stable requiert encore une publication signée autorisée. Aucun changement de main. |
| Jetons, profil et confidentialité | Profil et journal local DPAPI, identités indépendantes et association révocable. Le jeton de lecture GitHub reste dans le relais. | Les identifiants ntfy et le jeton de déclenchement Actions ne sont jamais transformés en identifiants Web Push. |
| Conservation des réglages et retour arrière | Sauvegarde chiffrée, contrôle SQLite, copie privée V6, import sur révision précise, double exécution sans doublon. | Un désaccord de suivi ou de favoris bloque la préparation définitive. Les fichiers d’installation et les sorties volumineuses restent en place. |

## Validation en une séance

1. Garder la V6 et la V7 Mobile existantes en service. Ouvrir l’assistant de recette avec le raccourci local **Tester iPhone 7.1**.
2. Sur l’iPhone, utiliser Safari pour le premier QR. Choisir **Partager → Sur l’écran d’accueil**, puis ouvrir **Test RT 7.1**. Générer le second QR seulement à ce moment. Le code est valable deux minutes et ne doit pas être partagé.
3. Ouvrir le client de recette Windows depuis l’assistant. Comparer les compteurs, basculer un favori sur chaque appareil et vérifier qu’une saisie de version hors connexion est répercutée après le retour du réseau.
4. Activer Web Push dans l’application de recette. Choisir une publication fictive avec ZIP, lancer le transfert et fermer la PWA. Vérifier la confirmation sur l’iPhone puis rouvrir la fiche. Une déclaration après extraction ne constitue pas une preuve par fichiers.
5. Contrôler le mode ZIP seul et le dossier de l’archive. La recette n’ouvre pas l’Explorateur et ne lance aucun fichier. Révoquer l’accès de test à la fin.
6. La validation d’une ouverture de session et d’une vraie distribution Windows se fait ultérieurement après autorisation. Ne pas redémarrer le PC ni modifier le démarrage de production pendant cette séance.

Voir [le guide de migration et de retour arrière](UNIFIED.md).
