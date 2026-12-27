# Progression de Release Tracker V7 Mobile

## Cadre de la recette

Branche exclusive `v7-mobile`. Le profil V7, son agent Windows et son relais de test sont indépendants. Aucun changement de la version stable, de ses paramètres, de ses notifications ou du contrôle toutes les 30 minutes. Ne jamais embarquer de profil privé, de contenu de publication réel, de code d’association ou de capture authentifiée dans Git.

## Dernière étape vérifiée

Le 27 décembre 2026 à 14 h 01, la révision applicative `43aeda3` était déployée et vérifiée côté HTTPS. Un appareil associé, un abonnement et un PC en ligne. Files de commandes et de notifications vides. Ne pas basculer la production avant la validation d’un contrôle GitHub autonome et de la réception iOS.

- Déploiement HTTPS de test sur Workers Free avec Durable Object SQLite. Autorisation Cloudflare et validation du compte effectuées.
- Installation sur l’écran d’accueil et autorisation des notifications confirmées par le propriétaire. Une association mobile en plus de la session de contrôle. PC joignable et quatre publications publiques importées sans alerte, toutes avec des sections de résumé après la correction du moteur Windows.
- Le déclencheur du relais a bien tourné. Le contrôle manuel de 13 h 33 puis le contrôle automatique de 14 h ont rencontré le quota de lecture publique GitHub. À 14 h 01, aucun contrôle distant réussi n’était enregistré. Le prochain essai autorisé était prévu à 15 h. Les données disponibles proviennent de l’import Windows. La planification reste à 30 minutes.
- Correctif de la barre et accord du compteur déployés. WebKit installé simulé sur quatre géométries, Chrome et WebKit tactiles sur quatre tailles, rechargement et gestes validés.
- Contrôle npm sans vulnérabilité connue signalée. Le test Push cible l’appareil demandeur. Une réponse d’acceptation du service de transport est distincte de la réception sur le téléphone. La fiche de la dernière stable est choisie en priorité.
- Vérification GitHub du nom, de la taille et de la présence du SHA-256 de l’archive stable. Lecture partielle confirmée par HTTP 206. ZIP synthétique réellement extrait sur Windows dans le test local.
- Le moteur de résumé V7 traite désormais un titre abrégé de type 2.3 pour 2.3.0. Les quatre fiches donnent des groupes de notes localement. Agent V7 de recette mis à jour en dehors de tout transfert. Le relais confirme les quatre résumés et l’autorisation du PC.

- Deuxième déploiement des corrections de notification et de résumé. Le relais authentifié confirme un appareil et un abonnement. La réception physique doit encore être testée.
- Téléchargement réel dans un profil Windows éphémère, vérification, extraction, contrôle de l’empreinte du contenu, suppression du ZIP et dédoublonnage réussis. Aucun fichier exécuté. La file distante du téléphone reste vierge.
- Quatorze tests Python réussis, dont les reprises après une rupture, les refus de plage, les contenus corrompus, les collisions et le manque de place.

- Le Worker compilé passe le test d’alarme avec un transport Apple simulé. Une lecture fréquente pouvait repousser l’alarme. La correction conserve la première échéance. Le cache conditionnel HTTP est testé sur l’état mobile et la lecture GitHub.
- Tests tactiles et visuels terminés, captures fictives disponibles localement. Le serveur de rechargement répond. La fenêtre a signalé être masquée. La compétence de contrôle Windows n’a pas pu démarrer. Ne pas créer de seconde fenêtre pour compenser.

## Recette complète

La commande `npm.cmd run verify` passe les 27 tests Node, les 14 tests Python et l’intégration du Worker SQLite. Les parcours tactiles Chrome et WebKit, les quatre géométries d’iPhone installé, le chargement à froid après une coupure, le clavier et le rechargement à chaud ont été contrôlés. Voir [le guide](DEPLOIEMENT.md) et la galerie locale `.local/GALERIE-V7.html` de 20 captures fictives.

L’API de test refuse l’accès anonyme aux données, aux avatars et aux commandes. Les fichiers publics de la recette ont été comparés au code local. Vérifier de nouveau après tout déploiement. Le déclencheur s’est exécuté à la demi-heure mais le moteur du Worker refusait le mode de redirection des appels GitHub et Web Push. Reproduction dans workerd et correction en mode manuel avec rejet des redirections. Le test d’intégration construit maintenant chaque requête sortante dans le moteur avant de simuler la réponse. Le contrôle manuel après déploiement a ensuite atteint la limite de requêtes publiques GitHub, sans perte de fiche ni doublon. Le relais reporte la prochaine tentative au créneau autorisé. Le mode de lecture facultatif utilise un secret V7 séparé, non configuré. Voir le guide.

Les compteurs de favoris et de suivi du relais et du client V7 concordent. Les 45 fichiers contrôlés sont limités au dossier mobile. Le bilan détaillé est local dans `.local/BILAN-V7.md`.

## À valider physiquement au retour

Relancer l’icône existante, contrôler la position de la barre et tester la réception iOS, le toucher de la bannière et le téléchargement sur le PC de test. Ne pas réinstaller ni réassocier un appareil qui fonctionne. Ne pas interrompre la surveillance stable.

## Point qui dépend du propriétaire

Si la limite publique persiste, utiliser l’option de lecture dédiée décrite dans le guide de déploiement, avec un identifiant GitHub indépendant limité à la lecture des dépôts publics et saisi directement dans les **Secrets** du Worker de test. Ne transmettre aucune valeur dans une conversation. Aucun identifiant n’a été créé pour cette option. Vérifier ensuite que le **dernier contrôle réussi** s’actualise au prochain créneau autorisé. Le fonctionnement autonome sur une nouvelle publication, PC indisponible, reste à confirmer avant tout remplacement de la surveillance stable.
