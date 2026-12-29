# Comprendre et valider une installation en 7.2

Ce guide concerne la branche de développement. Pour un premier essai, préparer un profil Windows de test, une racine vide et des téléchargements fictifs. Laisser le profil stable, les dossiers de jeu et le navigateur habituel en dehors de cet essai.

## Choisir le type de dépôt

Dans la fiche du dépôt, contrôler **Type de dépôt** sur le PC ou l’iPhone. Le type choisi est partagé entre les deux appareils. Il détermine quelles opérations peuvent être proposées. La surveillance, les favoris et les notes de publication restent indépendants de ce choix.

| Type | Opération à envisager |
| --- | --- |
| À confirmer | Consulter la publication ou télécharger ses fichiers. Vérifier la nature du projet avant de choisir une destination. |
| Mod LMB | Analyser ou adopter des fichiers dans une racine choisie sur Windows. Examiner les règles de copie. |
| Extension de navigateur | Préparer un dossier permanent distinct. Lire le manifeste, les permissions et leurs changements sur le PC. Recharger ensuite l’extension soi-même dans le navigateur concerné. |
| Logiciel Windows | Examiner la copie dans un dossier dédié. L’installation d’un logiciel nécessitant un assistant reste manuelle. |
| Scripts et outils, Autre | Conserver les fichiers à part et consulter le guide de l’éditeur. |
| Surveillance uniquement | Suivre les publications sans déclencher de transfert. |

Une recommandation de type ne vaut jamais autorisation d’écrire. Seul le mode **Mod LMB** utilise la racine des mods. Ne jamais sélectionner un profil de navigateur, un dossier système ou le dossier des téléchargements comme destination permanente.

## Distinguer une correspondance d’une installation vérifiée

1. Sur le PC, dans **Gestion des installations**, choisir la racine de test. Utiliser les chemins relatifs `mods`, `bin/plugins` et `bin/scripts`. Le profil garde les chemins absolus sur Windows. Un changement de racine demande une nouvelle vérification et laisse les fichiers de l’ancienne racine à leur place.
2. Choisir **Analyser mon installation**. L’analyse rapide réutilise les empreintes des fichiers dont les métadonnées sont inchangées. Préférer l’analyse complète après une restauration ou une modification manuelle. Le scanner se limite aux sous-dossiers prévus.
3. Vérifier les correspondances avec les téléchargements encore disponibles, y compris les versions antérieures. L’absence de fichiers de référence peut empêcher d’identifier la version. Un nom identique, une date ou une déclaration manuelle ne prouve pas l’identité du contenu.
4. Si les fichiers correspondent exactement et sans ambiguïté, contrôler la version et les destinations avant **Adopter cette installation**. L’adoption revérifie les fichiers, les sauvegarde et enregistre leur appartenance au dépôt. L’autorisation des mises à jour ultérieures reste une décision distincte.

Laisser les correspondances probables, les installations partielles, les fichiers partagés et les conflits en attente d’examen. Une configuration personnalisée peut différer du modèle fourni par l’éditeur. Conserver les valeurs locales et examiner séparément les ajouts proposés. Préserver les données de progression.

## Examiner la méthode proposée

Le client compare les notes de publication, les guides publics accessibles pour la version, les fichiers réellement préparés et les destinations déjà attribuées. Les instructions en français et en anglais sont recherchées par règles. L’analyse reste partielle pour les images, les vidéos, les liens externes, les autres langues et les formulations inhabituelles. Un guide de la branche courante peut différer de la version téléchargée.

**Traiter les textes et fichiers de tiers comme des données non fiables.** Relire la citation originale, sa source et sa version. Un chemin figurant dans le texte ne suffit pas à autoriser une écriture. Une empreinte SHA-256 permet de comparer deux contenus. Elle ne garantit ni la provenance ni l’innocuité d’un programme. Aucun fichier téléchargé ne doit être lancé automatiquement.

- Sur un dépôt de mods confirmé, un ASI suggère généralement `bin/plugins`, un Luau `bin/scripts`. Un fichier Lua demande une confirmation du guide. Pour les bibliothèques et les ressources, contrôler la structure, les destinations documentées et l’inventaire existant.
- Examiner chaque sous-dossier et chaque exclusion. Éviter les préfixes répétés. Distinguer le composant principal, les fichiers de configuration et les compléments facultatifs. Si plusieurs destinations sont proposées, contrôler chaque correspondance relative sur le PC.
- Pour une publication à plusieurs fichiers, désigner un seul **Fichier principal**, ses **Compléments obligatoires**, les options, les variantes et les fichiers à ignorer. Seuls les compléments obligatoires et le principal entrent dans la sélection automatique. Un changement de nom inattendu, un fichier absent ou une nouvelle variante impose de revoir les choix. Une extension commune ne suffit pas à reconnaître un fichier.
- En cas d’installateur ou de script, vérifier les instructions et le contenu avant toute action manuelle. Les fichiers BAT et CMD peuvent se lire comme du texte. Une recommandation d’installateur ne déclenche aucune exécution.

### Quand plusieurs versions ont été sautées

Le client examine les publications intermédiaires connues dans l’ordre des dates, jusqu’à douze versions intermédiaires. Au-delà, ou si les bornes, les dates ou les guides manquent, contrôler manuellement les prérequis. Une publication retirée ou absente du catalogue peut rendre le parcours incomplet. Une consigne impérative trouvée dans une étape précédente reste pertinente même si les dernières notes sont brèves.

| Diagnostic | Vérification à effectuer |
| --- | --- |
| Remplacement | Contrôler les fichiers autorisés. Si l’éditeur limite la mise à jour à l’ASI, conserver les autres composants. |
| Fusion | Examiner les destinations et les sous-dossiers. Vérifier chaque collision avant d’accepter. |
| Configuration | Comparer les réglages personnels avec le modèle. Préserver les données locales. |
| Installation propre | Examiner la sauvegarde, les fichiers à ajouter, remplacer ou retirer et les éléments protégés. Donner un accord spécifique sur le PC. |
| Intervention manuelle ou méthode inconnue | Résoudre les prérequis, contradictions, étapes imposées et informations manquantes avant de poursuivre. |

Une réinitialisation des réglages, un changement de destination ou une migration peut exiger des opérations que le gestionnaire ne sait pas réaliser. Si le plan ne les traduit pas fidèlement, suspendre l’installation et conserver la sauvegarde. Une validation de méthode ne lève pas les protections sur les fichiers inconnus ou modifiés.

## Préserver un téléchargement nécessaire

Les réglages du dépôt peuvent remplacer le délai général. Le délai par défaut est de 48 heures après la fin du transfert. Choisir 24 heures, 7 jours ou une durée personnalisée de 1 à 8 760 heures. **Jamais** désactive le nettoyage concerné. Pour un dossier précis, utiliser **Toujours conserver** ou **Reporter de 24 h** sur Windows ou sur l’iPhone associé.

Seuls les dossiers de téléchargement gérés, complets et intacts ayant servi à une installation de mod vérifiée sont candidats à la Corbeille Windows. Un dossier permanent d’extension, une sauvegarde, un transfert encore nécessaire à une opération ou un dossier modifié reste protégé. Si un autre programme dépend d’un fichier téléchargé, choisir **Toujours conserver**. Le gestionnaire ne peut pas découvrir tous les usages externes. Le [guide de maintenance des installations](INSTALLATIONS.md) précise les contrôles et la restauration.

## Valider sans migrer

1. Utiliser les [outils de test isolés](README.md) avec des noms fictifs. Préparer deux dossiers distincts pour les téléchargements et la destination. Ne recopier aucun secret de production.
2. Comparer les deux interfaces après un changement de type et de sélection. Préparer un fichier individuel, une archive avec sous-dossiers et une publication avec plusieurs variantes. Vérifier les exclusions et les destinations avant de confirmer une copie dans le dossier d’essai.
3. Ajouter une configuration personnalisée, un fichier de progression et une bibliothèque inconnue. Vérifier leur préservation et le blocage des conflits. Modifier un guide intermédiaire pour demander une réinstallation et vérifier que la copie ordinaire est suspendue.
4. Couper la connexion du seul client d’essai, placer une demande depuis l’interface mobile de test et reconnecter ce client. Contrôler la reprise, l’absence de double copie et la cohérence des versions. Tester séparément la restauration et le refus de recycler un dossier modifié.
5. Pour une validation physique, utiliser une origine HTTPS et une association d’essai distinctes. Sur l’iPhone, contrôler les alertes, l’ouverture de la fiche et les états après reconnexion. Un essai WebKit simulé ne confirme pas la réception d’une notification sur l’appareil.

Conserver le paquet stable et préparer une sauvegarde complète, chiffrée et vérifiée avant toute future migration. Le passage en production demande une autorisation séparée.
