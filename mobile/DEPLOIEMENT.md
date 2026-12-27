# V7 Mobile · recette privée sur iPhone

Ce guide prépare la première installation de test. L’adresse de démonstration sur le PC reste inaccessible à l’iPhone. Aucun déploiement ne fait partie des tests automatisés. La publication du code sur la branche Git n’active ni le Worker ni le client.

## Ce qui demandera ton intervention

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

Sans `--open`, l’agent refuse les actions d’ouverture. Avec ce paramètre, seuls la page GitHub vérifiée et le dossier extrait contrôlé peuvent être ouverts sur demande. Ajouter `--keep` pour conserver les ZIP. Le processus reste dans le terminal et ne crée aucune entrée de démarrage. Un verrou empêche une deuxième instance sur le même profil. Dans un second terminal placé dans `mobile`, après installation de l’icône sur l’iPhone, lancer la commande suivante.

```powershell
python -B windows.py pair
```

Edge affiche le QR local temporaire. Ne pas le partager. Sa valeur est placée dans le fragment de l’adresse et retirée par la PWA avant la demande d’association. Le serveur stocke une empreinte et délivre une session individuelle HttpOnly, Secure et SameSite strict pour 28 jours. La révocation retire les commandes non traitées de cet appareil. La copie hors ligne des données connectées est facultative par appareil. Si elle est activée, le navigateur conserve une copie locale lisible des données du profil. Au rechargement hors ligne, l’application vérifie une ancienneté maximale de 24 h. Une révocation à distance ne peut effacer un appareil déconnecté avant son retour en ligne.

## Limites et vérifications à faire avant tout usage quotidien

- La recette connectée interroge uniquement les publications publiques. Elle examine jusqu’à quatre publications récentes par dépôt, y compris les préversions, sur un maximum de 20 dépôts. L’état initial n’envoie pas d’anciennes alertes. Les nouveaux contrôles sont indépendants du PC. Les contrôles manuels sont limités à un toutes les 30 minutes en plus du contrôle planifié.
- Un seul ZIP compatible, au maximum 1 Gio, est retenu par publication. Les noms et les tags non pris en charge sont ignorés. Le client demande de nouveau les métadonnées à GitHub, vérifie l’identité, la taille et la somme SHA-256 si elle existe. Le CRC et le contenu du dossier sont vérifiés avant suppression. Les transferts restent dans `.local/pc/files` avec un sous-dossier par opération. Aucun exécutable extrait ne démarre. Ne jamais utiliser un répertoire de jeu comme espace de recette.
- Le PC interroge le relais toutes les 30 secondes au repos et environ chaque seconde pendant un transfert. Après 75 secondes sans contact le relais le signale déconnecté. Les commandes restent valides six heures. Un transfert interrompu par la fermeture du client peut nécessiter **Réessayer**. Les archives partielles sont conservées. La reprise d’une pause en cours de session ne redémarre pas le transfert.
- Les notes originales sont limitées à 5 000 caractères. Le client traduit localement les versions en attente des dépôts autorisés avec le moteur du projet et le modèle disponible. La qualité dépend du texte et du modèle installé. Si le PC est éteint, l’original reste lisible et la traduction attend la reconnexion. La notification système reste générique par confidentialité. Son contenu Web Push chiffré se limite à l’identifiant et au compteur.
- Confirmer sur le vrai iPhone le clavier, les zones réservées, le badge, la réception Wi-Fi puis 5G, le geste tactile, l’ouverture à froid, le comportement PC arrêté et la livraison après remise en ligne. Tester la révocation avec un deuxième navigateur de recette. Contrôler les erreurs GitHub, la charge de stockage du profil et les quotas du compte gratuit. Le profil du relais a une limite applicative de 1,65 Mo par utilisateur. Les mesures locales ne garantissent pas la capacité distante.
- Pour interrompre la recette, arrêter le client autonome avec Ctrl+C, révoquer les sessions mobiles, puis suspendre le déclencheur du Worker et son accès public dans le compte de recette. Conserver les données de secours jusqu’à validation. Aucun changement de la surveillance Windows existante ou de ntfy n’est nécessaire.
