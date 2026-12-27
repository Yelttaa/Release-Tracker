# V7 Mobile · recette privée sur iPhone

Ce guide prépare la première installation de test. L’adresse de démonstration sur le PC reste inaccessible à l’iPhone. Aucun déploiement ne fait partie des tests automatisés. La publication du code sur la branche Git n’active ni le Worker ni le client.

## Si l’app est déjà associée

Fermer uniquement la PWA dans le sélecteur d’apps, puis la rouvrir depuis son icône avec Internet. L’adresse et le stockage restent identiques. Ne pas effacer les données du site. Dans **Réglages**, la présence de **Désactiver Web Push** confirme que le relais connaît l’abonnement de cette session.

1. Toucher **Tester une notification** une fois, puis verrouiller ou quitter l’app pour observer la bannière. Le test vise uniquement cet appareil et privilégie la dernière version stable. Le mode silencieux peut retarder le test. Le titre attendu est **[TEST V7] Release Tracker**.
2. Toucher la notification. La fiche de la publication doit s’ouvrir dans la PWA. Si le réseau est indisponible, la fiche est redemandée à la reconnexion. **Réglages → Diagnostic** indique le dernier résultat connu du service Push. Une acceptation par Apple ne prouve pas l’affichage sur le téléphone. Si l’abonnement a expiré, le réactiver depuis le même appareil.
3. Vérifier le fichier et la taille, puis toucher **Télécharger sur PC** une seule fois. La commande apparaît dans **Transferts**. Si le PC est déconnecté, vérifier le délai affiché. La commande peut être retirée avant sa transmission. Une fois acceptée, les commandes de pause ou d’annulation du transfert deviennent disponibles selon son état.
4. Attendre **Extraction terminée** et vérifier le nombre de fichiers, l’intégrité et le statut du ZIP. **Ouvrir le dossier sur PC** n’exécute aucun fichier. **Ouvrir sur PC** depuis la fiche ouvre la publication GitHub après contrôle de la cible. Aucun lien de téléchargement direct ne figure sur la bannière iOS.
5. Pour vérifier le mode hors connexion, activer explicitement le cache de 24 h dans les réglages, consulter une fiche puis couper momentanément la connexion du téléphone. Les modifications doivent être indisponibles. Rétablir la connexion, puis désactiver le cache pour supprimer la copie locale.

## Première installation sur un nouveau compte de test

1. Autoriser expressément l’hébergement de recette, puis ouvrir ou choisir un compte Cloudflare gratuit. Te connecter toi-même dans le navigateur pour l’autorisation Wrangler. Ne transmettre aucun mot de passe ni jeton dans le chat.
2. Choisir les dépôts **publics de test** autorisés, sans reprendre la liste de production. Laisser le profil de test vide au départ est possible.
3. Sur l’iPhone, ouvrir l’adresse HTTPS de la recette dans Safari, utiliser **Partager → Sur l’écran d’accueil**, activer l’ouverture comme app web si proposée et valider l’ajout. [Guide Apple pour l’iPhone](https://support.apple.com/fr-fr/guide/iphone/iph42ab2f3a7/ios).
4. Lancer l’icône, puis demander un QR depuis le PC. Scanner le code avec l’appareil photo. Si Safari s’ouvre, toucher **Copier le code**, revenir dans l’app installée, coller et valider. Le code expire au bout de deux minutes. Il est à usage unique et un nouveau QR invalide le précédent.
5. Dans **Réglages**, toucher **Activer Web Push**, accepter la permission système et vérifier le test sur écran verrouillé. Vérifier également l’ouverture de la fiche par appui sur la notification. Les boutons personnalisés sont dans la PWA. [WebKit](https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados/) indique la prise en charge dès iOS 16.4 pour les apps de l’écran d’accueil, sans abonnement développeur Apple. La permission est liée à une action de l’utilisateur. Le badge dépend du réglage iOS.

## Préparation technique

Utiliser la branche `v7-mobile`, dans `mobile`, avec Node.js, npm, Chrome, Microsoft Edge pour l’affichage du QR et Python 3.11 ou supérieur sous Windows. Conserver le répertoire parent du projet pour les modules d’archives et de traduction. La commande de vérification se limite aux profils temporaires. La première installation de WebKit et des dépendances nécessite un accès aux registres publics.

```powershell
npm.cmd ci --ignore-scripts
.\node_modules\.bin\playwright.cmd install webkit
$env:WRANGLER_SEND_METRICS="false"
$env:WRANGLER_WRITE_LOGS="false"
$env:WRANGLER_LOG_SANITIZE="true"
$env:RT_RENDER="1"
npm.cmd run verify
```

**Attendre l’autorisation d’hébergement avant les étapes suivantes.** Utiliser un espace gratuit dédié et vérifier qu’aucun Worker de même nom n’existe. Le fichier `wrangler.jsonc` contient les fichiers statiques, l’API, la migration SQLite et le contrôle toutes les 30 minutes. Ne jamais exposer le port de développement ni charger le dossier parent en tant que site. Le contenu statique de la PWA sera joignable par son URL. L’API exige une session ou une authentification PC.

```powershell
.\node_modules\.bin\wrangler.cmd login
.\node_modules\.bin\wrangler.cmd deploy
```

Le premier déploiement laisse l’API fermée. Relever son origine HTTPS exacte, sans chemin ni barre oblique finale. La saisir dans le terminal, puis vérifier le domaine avant de continuer. Ce déploiement ne doit jamais utiliser une origine indiquée par un tiers.

```powershell
$origine = Read-Host "Origine HTTPS de ton Worker"
python -B windows.py init $origine
python -B windows.py configure --confirm-upload
```

L’initialisation génère des clés VAPID et un secret aléatoire du PC puis les conserve dans `.local/pc/identity.bin` sous DPAPI Windows. Elle refuse d’écraser une identité existante. La commande de configuration envoie à Wrangler par l’entrée standard l’empreinte du secret PC, l’origine, le sujet VAPID et la paire de clés VAPID. Elle ne requiert aucun jeton GitHub. Vérifier le succès de Wrangler avant d’associer un appareil.

## Mise à jour d’une recette existante

Ne jamais relancer l’initialisation sur un appareil déjà configuré. Depuis le répertoire `mobile` de la branche vérifiée, confirmer l’origine et le compte de recette, puis utiliser le même Worker et les mêmes clés. Lancer les tests avant tout envoi. L’option `--keep-vars` conserve les variables distantes. Conserver le nom du Worker, la liaison SQLite et ses migrations.

```powershell
npm.cmd run verify
if ($LASTEXITCODE -ne 0) { throw "Recette incomplète" }
.\node_modules\.bin\wrangler.cmd deploy --keep-vars
```

Le déploiement ne démarre pas le client Windows. Au besoin, relancer uniquement le client V7 après avoir vérifié l’absence d’opération en cours. Les contrôles planifiés sont exécutés par le relais et le client ne publie aucun port. L’agent de recette ne modifie ni le démarrage Windows ni une installation existante.

## Profil Windows de recette

Renseigner uniquement le fichier local ignoré `.local/pc/sources.json`. Les valeurs ci-dessous sont fictives.

```json
[
  {"repo": "demo/atlas", "star": true, "local": "v1.0.0"}
]
```

Le champ `local` est une indication manuelle facultative. Aucune lecture des installations personnelles. La liste limite l’ouverture et le téléchargement sur le PC. L’ajout d’un dépôt public depuis le mobile active sa surveillance côté relais. Il faut aussi autoriser cette source côté PC et relancer ce client pour ses commandes. Les favoris et le suivi modifiés dans la PWA prennent ensuite le pas sur les valeurs initiales et sont copiés dans la table SQLite locale `sources`. Le profil V6.5.1 n’est jamais employé.

```powershell
python -B windows.py run --open
```

Sans `--open`, l’agent refuse les actions d’ouverture. Avec ce paramètre, seuls la page GitHub vérifiée et le dossier extrait contrôlé peuvent être ouverts sur demande. Ajouter `--keep` pour conserver les ZIP. Le processus reste dans le terminal et ne crée aucune entrée de démarrage. Toute commande relative à un transfert doit correspondre au dépôt et à la publication enregistrés localement. Un dossier dont l’empreinte a changé depuis l’extraction ne peut plus être ouvert à distance. Un verrou empêche une deuxième instance sur le même profil. Dans un second terminal placé dans `mobile`, après installation de l’icône sur l’iPhone, lancer la commande suivante.

```powershell
python -B windows.py pair
```

Edge affiche le QR local temporaire. Ne pas le partager. Sa valeur est placée dans le fragment de l’adresse et retirée par la PWA avant la demande d’association. Le serveur stocke une empreinte et délivre une session individuelle HttpOnly, Secure et SameSite strict pour 28 jours. La révocation retire les commandes non traitées de cet appareil. La copie hors ligne des données connectées est facultative par appareil. Si elle est activée, le navigateur conserve une copie locale lisible des données du profil. Au rechargement hors ligne, l’application vérifie une ancienneté maximale de 24 h. Une révocation à distance ne peut effacer un appareil déconnecté avant son retour en ligne.

## Limites et vérifications à faire avant tout usage quotidien

- La recette connectée interroge uniquement les publications publiques. Elle examine jusqu’à quatre publications récentes par dépôt, y compris les préversions, sur un maximum de 20 dépôts. L’état initial n’envoie pas d’anciennes alertes. Les nouveaux contrôles sont indépendants du PC. Les contrôles manuels sont limités à un toutes les 30 minutes en plus du contrôle planifié.
- Un seul ZIP compatible, au maximum 1 Gio, est retenu par publication. Les noms et les tags non pris en charge sont ignorés. Le client demande de nouveau les métadonnées à GitHub, vérifie l’identité, la taille et la somme SHA-256 si elle existe. Le CRC et le contenu du dossier sont vérifiés avant suppression. Les transferts restent dans `.local/pc/files` avec un sous-dossier par opération. Aucun exécutable extrait ne démarre. Ne jamais utiliser un répertoire de jeu comme espace de recette.
- Le PC interroge le relais toutes les 30 secondes au repos et environ chaque seconde pendant un transfert. Après 75 secondes sans contact le relais le signale déconnecté. Les commandes restent valides six heures. Un transfert interrompu par la fermeture du client peut nécessiter **Réessayer**. En cas de rupture réseau pendant le téléchargement, le client limite la réception à trois tentatives. Une reprise à partir des octets déjà reçus exige un SHA-256 publié et une réponse HTTP 206 dont la plage est strictement conforme. Un refus ne déclenche pas de contournement. Les archives partielles sont conservées. **Réessayer** après arrêt complet utilise un fichier neuf. La reprise d’une pause en cours de session ne redémarre pas le transfert.
- Les notes originales sont limitées à 5 000 caractères. Le client traduit localement les versions en attente des dépôts autorisés avec le moteur du projet et le modèle disponible. La qualité dépend du texte et du modèle installé. Si le PC est éteint, l’original reste lisible et la traduction attend la reconnexion. La notification système reste générique par confidentialité. Son contenu Web Push chiffré se limite à l’identifiant de la publication, au compteur et au type d’événement. Les noms et les notes restent absents des bannières système.
- Confirmer sur le vrai iPhone le clavier, les zones réservées, le badge, la réception Wi-Fi puis 5G, le geste tactile, l’ouverture à froid, le comportement PC arrêté et la livraison après remise en ligne. Tester la révocation avec un deuxième navigateur de recette. Contrôler les erreurs GitHub, la charge de stockage du profil et les quotas du compte gratuit. Le profil du relais a une limite applicative de 1,65 Mo par utilisateur. Les mesures locales ne garantissent pas la capacité distante.
- Pour interrompre la recette, arrêter le client autonome avec Ctrl+C, révoquer les sessions mobiles, puis suspendre le déclencheur du Worker et son accès public dans le compte de recette. Conserver les données de secours jusqu’à validation. Aucun changement de la surveillance Windows existante ou de ntfy n’est nécessaire.

## Diagnostic et retour à l’état précédent

| Symptôme | Vérification |
| --- | --- |
| PC déconnecté | Vérifier que le PC est éveillé, que le client indépendant est lancé une seule fois et que le réseau est disponible. L’agent augmente progressivement le délai de reconnexion jusqu’à 60 secondes. |
| Quota GitHub atteint | Attendre le prochain créneau autorisé. Le relais tient compte du délai imposé par GitHub et ne modifie pas le rythme de 30 minutes. Ne pas réutiliser une clé de production. |
| Version locale inconnue | Aucun contrôle de dossier de jeu n’est lancé. Renseigner une version manuelle dans le profil V7 uniquement si elle est connue. |
| Pas de bannière | Vérifier les réglages iOS, le mode de concentration, les heures silencieuses et l’état de l’abonnement. Le service retente les échecs temporaires. Un rejet 404 ou 410 invalide l’abonnement concerné. |
| Téléchargement en échec | Contrôler la disponibilité du ZIP, l’espace libre et les autorisations du dossier de test. Une archive douteuse ne doit être ni lancée ni extraite manuellement. |
| Retour arrière | Rétablir la dernière version vérifiée du Worker sur le même compte, en conservant la base et ses secrets. Relancer le client V7 compatible depuis une copie de travail séparée. Ne jamais réinitialiser une identité ou une base pour contourner une erreur. |

Le journal de reprise est dans [PROGRESSION-V7.md](PROGRESSION-V7.md). Les captures de recette sont locales et contiennent exclusivement des données fictives.

## Lecture GitHub et renouvellement

Le relais accepte une identité distincte, limitée à la lecture des dépôts publics. En son absence il utilise l’accès anonyme. Les appels publics ont une [limite de 60 requêtes par heure et par adresse IP](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api). Sur un hébergement partagé, cette limite peut être atteinte même si le profil surveille peu de dépôts. Le message sur l’accueil indique une nouvelle tentative automatique au créneau autorisé. Les fiches déjà présentes restent consultables. Aucun changement de fréquence et aucune relance forcée ne sont nécessaires.

Le secret de la recette se nomme `V7_PUBLIC_GITHUB_READ`. Sur GitHub, utiliser un jeton à durée limitée, indépendant de la production, en choisissant la lecture seule des dépôts publics. L’API [Lister les publications](https://docs.github.com/en/rest/releases/releases#list-releases) ne nécessite aucun accès en écriture. Ne pas donner accès à un dépôt privé, aux workflows ou à l’administration. Ne pas réutiliser le jeton du poste, de l’outil Git ou de l’automatisation stable.

Dans le compte Cloudflare de test, sélectionner le Worker de recette, puis ajouter une variable de **type Secret** sous ce nom selon le [guide des secrets Workers](https://developers.cloudflare.com/workers/configuration/secrets/). Saisir la valeur directement dans le formulaire sécurisé. Ne jamais la placer dans un message, le terminal en clair, un fichier suivi, le code de la PWA ou une URL. Enregistrer et attendre le contrôle normal. Si ce secret est retiré, le relais revient aux lectures publiques. Le client ne le reçoit jamais. Cette option ne doit pas servir à ignorer un délai de reprise imposé par GitHub.

### Renouveler sans interrompre les contrôles

1. Dans GitHub, créer un jeton à granularité fine pour son compte personnel, limité à **Public repositories (read-only)**, sans ajouter de droit. Choisir une durée finie. Consulter le [guide officiel](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens). Ne copier aucune valeur dans une conversation.
2. Sur le même Worker de test, remplacer uniquement `V7_PUBLIC_GITHUB_READ` via le formulaire Cloudflare ou l’invite interactive masquée de Wrangler. Ne passer aucune valeur dans les arguments d’une commande, un fichier ou une variable du frontend. Ne pas modifier les secrets de l’agent ni la paire VAPID.
3. Vérifier **Réglages → Diagnostic** après le prochain contrôle. Quand GitHub renvoie l’en-tête d’expiration, son horodatage prévaut sur toute indication de secours. Vérifier la nouvelle date et la réussite du contrôle avant de révoquer l’ancien jeton dédié. Les contrôles se déclenchent aux minutes 00 et 30, indépendamment de Windows. La fin de la lecture réseau peut survenir quelques secondes plus tard.
4. Si l’échéance est inconnue, vérifier la date directement chez GitHub. La variable facultative `V7_GITHUB_EXPIRES_AT` au format ISO UTC peut servir de date indicative à actualiser à chaque rotation. Un rejet du jeton ne doit jamais provoquer un emprunt des accès de production.

Le relais évalue les seuils de 30 jours, 7 jours et 1 jour avant l’expiration, ainsi que l’expiration elle-même. Une seule alerte est créée par seuil pour la même identité. Une reprise tardive signale le seuil le plus proche. Un remplacement écarte les rappels différés de l’ancienne identité. L’activité est conservée dans le profil privé et Web Push respecte les préférences et la plage de silence. La notification ouvre les réglages. La livraison nécessite un appareil encore associé, une permission et un abonnement valides. Une session expire au bout de 28 jours et peut alors nécessiter un nouveau QR.

### Interpréter le diagnostic

Le dernier passage planifié et la dernière lecture complète réussie sont distincts. Seul l’agent authentifié peut lire les résultats agrégés des 48 derniers créneaux, sans nom de dépôt. Chaque entrée précise si le client V7 répondait. Un contrôle réussi hors connexion de l’agent vérifie l’autonomie du relais. Aucune commande ne peut s’exécuter sur Windows tant que son agent est arrêté.

Le test à distance déclenché par le client Windows est limité à une publication stable déjà connue, munie d’une archive et autorisée par le PC. Il requiert une seule association abonnée et ne déclenche aucun téléchargement. Le téléphone initie explicitement la commande depuis la fiche. L’acceptation d’un envoi par Apple ne prouve ni l’affichage de la bannière ni son ouverture.
