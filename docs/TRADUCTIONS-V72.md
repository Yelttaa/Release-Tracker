# Traduction et résumés depuis la 7.2

Le relais peut préparer la lecture en français pendant que le PC est éteint. L’original reste la référence. Une traduction ou un résumé s’affiche dans l’interface et peut alimenter l’aperçu d’une notification. Le texte original reste consultable pour les instructions de l’auteur. Les notes ne déclenchent aucune action sur les fichiers.

## Choisir une présentation

Le mode automatique compte les caractères des notes brutes avant le retrait du balisage. Les seuils par défaut sont réglables.

| Longueur | Traitement |
| --- | --- |
| Moins de 1 500 caractères | Traduction intégrale des changements |
| De 1 500 à 3 000 inclus | Traduction détaillée en français plus simple |
| Plus de 3 000 | Résumé directement en français |

Un seuil déjà enregistré reste prioritaire, y compris si sa valeur correspond à un ancien réglage par défaut. Les paramètres propres à un dépôt prennent le pas sur les paramètres généraux.

Il est aussi possible de privilégier la traduction intégrale, le résumé ou le texte original. Le mode **Texte original** ne déclenche aucun appel au modèle. Une publication sans description ne reçoit aucune note inventée.

Le niveau de détail **Court**, **Équilibré** ou **Détaillé** agit sur le regroupement des passages descriptifs et la longueur demandée au modèle. Les changements proches d’un même thème peuvent partager une puce. Une note brève ne nécessite pas huit sections. Seules les rubriques alimentées apparaissent.

## Retrouver les informations critiques

Les instructions, les changements de compatibilité, les avertissements et les problèmes connus détectés restent séparés des passages à condenser. Une consigne conditionnelle reconnue peut être accompagnée de son extrait original. Contrôler particulièrement les versions intermédiaires, les paramètres, les sauvegardes et la différence entre un remplacement et une réinstallation.

Le relais masque les noms techniques reconnus, les chemins, les nombres et les versions avant l’appel. Il vérifie ensuite les marqueurs, leur ordre, les négations et certaines obligations. Il contrôle notamment les indications de minimum, les exceptions et les termes qui imposent un ordre aux étapes. Une réponse incomplète ou incohérente peut être refusée. Les traductions valides restent réutilisables lors d’une nouvelle tentative. Un passage trop long ou non traduit peut rester dans sa langue d’origine. Un passage susceptible de contenir une donnée sensible ou une tentative de détournement est écarté de l’envoi et de la synthèse. Consulter alors l’original.

Dans un résumé, les références chiffrées et les noms de fichiers détectés qui ne figurent plus dans une phrase descriptive sont repris à côté de cette phrase. Les instructions et les avertissements reconnus imposent toujours la conservation complète des marqueurs. Le contrôle distingue notamment le chargement d’une sauvegarde de son enregistrement et refuse une affirmation de gratuité sans indication de prix dans l’original.

Ces contrôles sont des heuristiques. Une abréviation inhabituelle, une dépendance décrite uniquement par une image ou un guide externe, une formule ambiguë ou une traduction incorrecte peuvent leur échapper. Le modèle ne reçoit aucun accès au système de fichiers du PC. Il ne dispose d’aucun outil d’exécution. Les résultats restent du texte non fiable.

## Interpréter la durée et la consommation

En 7.3.1, la file traite les nouveautés, puis les publications ouvertes, puis les reprises après erreur. Parmi les demandes de même priorité arrivées à échéance, les favoris peuvent passer d’abord. Le relais choisit le prochain lot à la fin de chaque inférence. Une alerte part sans attendre une traduction. Une ancienne publication importée ou marquée comme lue ne déclenche aucun calcul à elle seule.

Les fiches ouvertes utilisent une révision du contenu et une révision de la traduction pour éviter de redemander les mêmes textes. Le relais conserve les variantes et les passages validés. Voir le [choix du modèle et les motifs de refus](MOTEUR-FR-731.md).

Le relais regroupe les passages et demande au maximum une inférence par lot. Les notes longues avancent par étapes. Un résultat partiel ne prouve pas qu’un modèle est encore en cours d’exécution. Un cache de passages permet de réutiliser les réponses validées entre versions. Les résumés de niveau de détail différent et les traductions intégrales sont séparés. Les consignes traduites intégralement peuvent être partagées.

Le moteur de lots utilise Llama 3.3 70B Instruct FP8 Fast sur Workers AI. Les messages sérialisés ont un plafond interne de 9 000 octets, instructions comprises. Le plafond de sortie est ajusté au lot, jusqu’à 3 072 jetons. Ces deux valeurs servent à limiter la taille d’une demande. Elles ne décrivent ni le quota quotidien ni une consommation observée.

Le calcul des neurones utilise les volumes de jetons d’entrée et de sortie renvoyés par le fournisseur lorsqu’ils sont disponibles. Sinon, le moteur estime ces volumes à partir des octets échangés. Cette estimation n’est ni une mesure de facturation ni le solde réel d’un compte. Une erreur sans réponse exploitable ne justifie pas de compter toute la réserve comme consommée.

Une limitation HTTP 429 isolée ou un manque temporaire de capacité appelle une nouvelle tentative différée. Seule une indication explicite d’épuisement journalier justifie d’attendre le prochain budget. Les délais réels dépendent de la disponibilité de Workers AI, des autres tâches du relais et du budget interne.

## Vérification hors production

Depuis `mobile/`, exécuter `node --test tests/summary72.test.mjs`. Les notes, les réponses et les défauts du fournisseur y sont simulés. Le scénario long vérifie le passage d’un lot au suivant et la conservation des dernières consignes. Comparer les résultats avec le texte original, puis relancer avec la même mémoire pour vérifier l’absence de nouvel appel.

Un essai réel requiert un relais de laboratoire autorisé, un budget disponible et une association d’essai indépendante. Observer le résultat du relais avec le client Windows arrêté, puis contrôler la fiche sur l’iPhone. Ne pas confondre l’acceptation d’une notification par le service d’envoi avec sa réception effective sur l’appareil.

Dans le laboratoire isolé, éteindre le PC puis ouvrir **Réglages → Essai PC éteint dans 2 min** sur le téléphone déjà associé. Fermer l’application et verrouiller le téléphone. À l’échéance, le relais enregistre l’état de la connexion et envoie une seule alerte de test. L’envoi n’attend pas la traduction.

Lors du premier essai hors connexion uniquement, si la traduction est activée et si la fiche fictive **azur v1.2.0** est intacte, le relais ajoute au texte de démonstration une phrase anglaise sur un plantage à l’ouverture du menu des profils. Vérifier la phrase française et l’original. Toucher le badge du PC sur l’accueil et contrôler la mention **Dernier essai différé → PC hors ligne**. Un nouvel essai peut réutiliser le texte déjà traduit et ne prouve donc pas une nouvelle inférence. Aucune commande de téléchargement n’est nécessaire.
