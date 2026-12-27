# Progression de Release Tracker V7 Mobile

## Cadre de la recette

Branche exclusive `v7-mobile`. Le profil V7, son agent Windows et son relais de test sont indépendants. Aucun changement de la version stable, de ses paramètres, de ses notifications ou du contrôle toutes les 30 minutes. Ne jamais embarquer de profil privé, de contenu de publication réel, de code d’association ou de capture authentifiée dans Git.

## Dernière étape vérifiée

- Déploiement HTTPS de test sur Workers Free avec Durable Object SQLite. Autorisation Cloudflare et validation du compte effectuées.
- Installation sur l’écran d’accueil et autorisation des notifications confirmées par le propriétaire. Une association mobile en plus de la session de contrôle. PC joignable et quatre publications publiques importées sans alerte, trois avec des sections traduites.
- Le premier contrôle distant n’a pas abouti. L’import du PC ne prouve pas le fonctionnement autonome PC éteint. Diagnostiquer le prochain contrôle planifié.
- Correctif de la barre et accord du compteur déployés. WebKit installé simulé sur quatre géométries, Chrome et WebKit tactiles sur quatre tailles, rechargement et gestes validés.
- Contrôle npm sans vulnérabilité connue signalée. Le test Push cible l’appareil demandeur. Une réponse d’acceptation du service de transport est distincte de la réception sur le téléphone. La fiche de la dernière stable est choisie en priorité.
- Vérification GitHub du nom, de la taille et de la présence du SHA-256 de l’archive stable. Lecture partielle confirmée par HTTP 206. ZIP synthétique réellement extrait sur Windows dans le test local.
- Le moteur de résumé V7 traite désormais un titre abrégé de type 2.3 pour 2.3.0. Les quatre fiches donnent des groupes de notes localement. Agent V7 de recette mis à jour en dehors de tout transfert. Le relais confirme les quatre résumés et l’autorisation du PC.

- Deuxième déploiement des corrections de notification et de résumé. Le relais authentifié confirme un appareil et un abonnement. La réception physique doit encore être testée.
- Téléchargement réel dans un profil Windows éphémère, vérification, extraction, contrôle de l’empreinte du contenu, suppression du ZIP et dédoublonnage réussis. Aucun fichier exécuté. La file distante du téléphone reste vierge.
- Quatorze tests Python réussis, dont les reprises après une rupture, les refus de plage, les contenus corrompus, les collisions et le manque de place.

- Le Worker compilé passe le test d’alarme avec un transport Apple simulé. Une lecture fréquente pouvait repousser l’alarme. La correction conserve la première échéance. Le cache conditionnel HTTP est testé sur l’état mobile et la lecture GitHub.
- Tests tactiles et visuels terminés, captures fictives disponibles localement. Le serveur de rechargement répond. La visibilité du deuxième écran après le départ reste à contrôler.

## À poursuivre

1. Vérifier les cinq onglets en WebKit et Chrome, y compris avec une hauteur de fenêtre réduite en mode installé.
2. Examiner synchronisation, files hors ligne, reprise, notifications, traduction, sécurité et performances. Relancer les tests, contrôler les différences et la confidentialité avant chaque publication.
3. Déployer uniquement dans l’environnement de test existant, conserver les clés et associations. Vérifier l’accès HTTPS et le rejet des requêtes anonymes.
4. Mettre à jour la documentation et le bilan de recette avec les captures fictives.

## À valider physiquement au retour

Relancer l’icône existante, contrôler la position de la barre et tester la réception iOS, le toucher de la bannière et le téléchargement sur le PC de test. Ne pas réinstaller ni réassocier un appareil qui fonctionne. Ne pas interrompre la surveillance stable.
