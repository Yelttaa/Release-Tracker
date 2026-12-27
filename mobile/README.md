# Release Tracker V7 Mobile

Cette démonstration tourne en local avec 15 dépôts fictifs, dont 14 favoris. Elle utilise sa propre base SQLite. Elle ne lit ni le profil Windows, ni les jetons, ni le sujet ntfy. Les ouvertures de page sur le PC, transferts et extractions sont simulés. Le seul lien externe proposé dans les fiches mène à GitHub à la demande. Les adresses de démonstration peuvent ne correspondre à aucune publication réelle.

## Essayer la V7

1. Dans **Réglages**, choisir **Simuler une publication**, puis toucher la bannière. La fiche présente la traduction, les versions et l’archive. Si l’exemple existe déjà, choisir **Voir la publication simulée**. **Tester une notification** permet de revoir une bannière sans créer une autre version.
2. Pour observer une commande en attente, désactiver **Réglages → Appareils associés → PC Windows simulé**. Ouvrir une fiche avec archive puis choisir **Télécharger sur PC**. Le transfert apparaît dans **Transferts**. Réactiver le PC depuis l’icône en haut à droite. Essayer pause, reprise et annulation.
3. Depuis **Dépôts**, chercher un nom, changer un favori ou retirer le suivi. L’onglet **Retirés** permet de le réactiver. Utiliser uniquement des URL fictives pour les ajouts.
4. Dans **Alertes**, toucher une publication pour la lire, la rappeler dans 24 heures ou l’ignorer. Tirer une page vers le bas pour actualiser les données.
5. Pour associer un second navigateur local, demander un code dans **Appareils associés**. Ouvrir la même adresse dans un profil séparé sur ce PC. Le code est utilisable une fois pendant deux minutes. Le premier navigateur peut révoquer le second.

## Lancement local

Depuis le dossier `mobile` sur la branche `v7-mobile`, avec Node.js 24.14 ou plus récent et npm, installer les dépendances lors de la première utilisation. La fenêtre déjà ouverte se met à jour sans redémarrage manuel.

```powershell
npm.cmd ci --ignore-scripts
npm.cmd run dev
```

Ouvrir [l’aperçu local](http://127.0.0.1:4777/) dans un profil dédié. Le serveur écoute uniquement sur la boucle locale. Il n’est donc pas accessible depuis l’iPhone. Le premier navigateur initialise la démonstration. Si le dernier accès a été révoqué, exécuter `node dev.mjs --pair` depuis un autre terminal. Le fichier local `.local/association.txt` contient alors un code temporaire. Garder le terminal ouvert jusqu’à son effacement.

Le serveur surveille `public/` et contrôle la syntaxe JavaScript, le manifeste JSON et la présence des ressources avant de remplacer la version servie. La fenêtre garde son emplacement. La navigation, la recherche, les filtres et les fiches de consultation sont restaurés. Les formulaires en cours de saisie et les confirmations sensibles sont exclus. Un changement du code serveur demande de relancer uniquement le serveur de développement.

## Tests reproductibles

Chrome doit être disponible. Installer WebKit de Playwright une fois.

```powershell
.\node_modules\.bin\playwright.cmd install webkit
npm.cmd test
npm.cmd run test:ui
```

Les tests utilisent des ports aléatoires sur la boucle locale, des profils jetables et des bases indépendantes. Les captures restent dans `.local/`, hors Git. Les quatre formats contrôlent les onglets, les fiches et les débordements. Les scénarios longs couvrent Chrome 402 × 889 et WebKit 390 × 844. Les formats WebKit 320 × 568 et 430 × 932 complètent le contrôle visuel. Le geste d’actualisation, la coupure réseau, le cache après rechargement et le retour en ligne sont vérifiés dans Chrome. Le scénario de rechargement écrit une erreur volontaire dans une copie temporaire de l’interface et vérifie que la correction rétablit la fiche ouverte.

## Architecture de la démonstration

- `monitor.py` produit `sample.json` à partir de notes fictives avec le module partagé `notes65.py`. L’exemple français est déjà fourni. `assets.py` extrait le logo Qt de `art65.py` et génère les icônes avec PySide6. Ces scripts sont facultatifs pour lancer la PWA.
- `dev.mjs` sert les fichiers publics et l’API sur une même origine. `relay.mjs` conserve les données de démonstration dans `.local/demo.sqlite`. Les changements sont transactionnels. Le cookie de session HttpOnly et SameSite strict est limité à l’API. Les codes et les sessions sont stockés sous forme d’empreintes. La première association automatique est réservée à cette démonstration locale.
- `domain.mjs` applique les règles de suivi et simule le PC. Les commandes ciblent des identifiants de publication ou de transfert. Elles expirent après six heures et sont revérifiées avant exécution. La révocation retire les commandes en attente de l’appareil. Les identifiants de requête empêchent le rejeu, même après redémarrage du relais. Aucune commande ne fournit de chemin ou de programme à exécuter.
- `public/sw.js` garde les ressources de la PWA hors connexion. L’API est exclue du cache HTTP. Le navigateur conserve séparément une copie de consultation des données fictives, sans appareils, codes, sessions ni commandes. Au rechargement hors ligne, cette copie est admise pendant 24 heures après le dernier contact. La révocation prend effet sur le client au prochain contrôle connecté.
- `push.mjs` prépare et chiffre une requête Web Push avec une identité éphémère et un abonnement factice. Seuls un identifiant de publication et un compteur figurent dans la charge utile. La requête est jetée. La bannière de démonstration reste interne à l’application. Le service worker traite séparément le clic système et ouvre la fiche correspondante, y compris au lancement.

Le PC fictif peut être arrêté dans les réglages pendant que le relais continue de traiter rappels et publications. Éteindre le PC physique arrête le serveur local. Ce prototype ne remplace aucun composant de la V6.5.1.

## Hébergement envisagé pour un seul PC et un iPhone

Je propose **Workers avec Static Assets et D1**. Le serveur local n’est pas destiné à être exposé. L’hébergement prévu regrouperait la PWA et l’API privée sur une même origine HTTPS. Les [ressources statiques de Workers](https://developers.cloudflare.com/workers/static-assets/) suffisent pour cette interface sans compilation. Pages reste possible mais ajouterait un second mode de publication sans avantage identifié ici.

| Offre gratuite | Limites vérifiées | Conséquence |
| --- | --- | --- |
| [Pages](https://developers.cloudflare.com/pages/platform/limits/) | 500 compilations par mois, 20 000 fichiers par site | Largement suffisant pour les fichiers publics. Il faudrait aussi un traitement dynamique pour les commandes. |
| [Workers](https://developers.cloudflare.com/workers/platform/pricing/) et [limites par version](https://developers.cloudflare.com/workers/platform/limits/) | 100 000 requêtes dynamiques par jour, 10 ms de CPU par appel HTTP, 20 000 fichiers par version | Les fichiers statiques servis directement sont gratuits et illimités en nombre de requêtes. Prévoir des mesures du coût CPU de l’authentification et du chiffrement. |
| [D1](https://developers.cloudflare.com/d1/platform/pricing/) et [limites par base](https://developers.cloudflare.com/d1/platform/limits/) | 5 millions de lignes lues et 100 000 écrites par jour, 5 Go par compte et 500 Mo par base gratuite | Indexer les recherches, comptabiliser les écritures d’index, limiter l’historique, purger les commandes périmées et exclure les ZIP. |

### Ordre de grandeur

Une réponse initiale de l’API de démonstration a mesuré **5 971 octets** pour un navigateur associé. Une compression gzip effectuée séparément sur ce corps a donné **1 698 octets**. Une nouvelle lecture sans changement a donné HTTP 304 avec zéro octet de corps grâce à ETag. Les en-têtes et le transport restent à compter. Ce résultat varie avec le contenu et l’historique.

Pour estimer le coût journalier futur, supposons un PC disponible 24 h, une heure de consultation au premier plan et dix minutes de transferts.

| Activité hypothétique | Requêtes par jour |
| --- | ---: |
| PC sortant toutes les 30 secondes | 2 880 |
| Point de synchronisation du moniteur toutes les 30 minutes | 48 |
| Téléphone toutes les 15 secondes pendant une heure | 240 |
| Progression supplémentaire pendant dix minutes, une émission et une lecture par seconde | 1 200 |
| Actions diverses | 50 |
| **Total estimé** | **4 418** |

Ces hypothèses représentent environ **4,42 %** du quota de requêtes Workers. Avec huit lignes lues et quatre écrites par requête en moyenne, index compris, cela donnerait 35 344 lectures et 17 672 écritures. Si chaque réponse transportait la taille de l’exemple compressé, les corps représenteraient environ 7,5 Mo par jour. Il s’agit d’un scénario de dimensionnement. Les réponses inchangées seront plus courtes et la volumétrie des publications, les reconnexions, les éventuelles autres applications du compte et les échanges Web Push restent à mesurer. La route de développement `/live` est exclue. Vérifier les quotas avant tout déploiement.

### Passage à l’iPhone, sous réserve d’autorisation

1. Préparer un relais HTTPS distinct sans aucun accès aux secrets de production. Remplacer le premier accès implicite par un appairage initié sur un PC déjà identifié. Utiliser des sessions Secure révocables et des droits distincts par appareil. Remplacer la copie d’état SQLite par des tables D1 indexées et des mises à jour atomiques. Vérifier le traitement des doublons et des accusés de réception après interruption.
2. Prévoir un moniteur indépendant du PC capable de livrer des publications traduites au relais. La surveillance doit garder sa cadence de 30 minutes. Ne pas exécuter la traduction ni transférer les archives dans le Worker. Les connexions du PC partiront uniquement vers le relais et vers les sources autorisées, sans ouverture de port sur la box. Le futur client de test devra vérifier la cible et l’état local avant d’accepter une commande et réutiliser les contrôles de transfert et d’extraction du projet. Aucune installation automatique.
3. Sur un [contexte sécurisé](https://developer.mozilla.org/en-US/docs/Web/Security/Defenses/Secure_Contexts), tester l’ajout à l’écran d’accueil depuis Safari, l’inscription volontaire aux notifications, le badge, la reprise à froid et les clics sur Wi-Fi et réseau mobile. [WebKit](https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados/) documente Web Push pour les applications de l’écran d’accueil à partir d’iOS 16.4, sur action explicite et sans inscription payante au programme développeur Apple. Les actions personnalisées restent dans la fiche de la PWA.
4. Avant toute donnée réelle, valider la confidentialité du stockage hors ligne et la suppression des données après révocation sur un appareil reconnecté. Vérifier la réception des alertes PC éteint et le traitement unique des commandes à son retour. Garder la V6.5.1 et ntfy indépendants.

Aucun compte créé, aucune infrastructure provisionnée et aucun déploiement dans cette étape.
