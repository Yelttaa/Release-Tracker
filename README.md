# Release Tracker 7.1.4 Unified

Release Tracker suit les publications publiques GitHub depuis Windows et une application web installable sur iPhone. Les deux interfaces utilisent un catalogue commun. Le relais Cloudflare contrôle les publications toutes les 30 minutes, y compris quand le PC est éteint.

## Utilisation

- **Dépôts** permet de rechercher une source, de changer son suivi, ses favoris, ses préférences et la version locale. Une version téléchargée, déclarée ou vérifiée correspond à trois états distincts.
- **Publications et alertes** affichent les notes originales et leur traduction française lorsqu’elle est disponible. La PWA propose des notifications détaillées, compactes ou confidentielles.
- **Téléchargements** accepte les fichiers ASI, DLL, INI, JSON, XML, ZIP, RAR et 7Z publiés avec une version. Les archives de code source générées par GitHub sont exclues. Une commande distante attend la reconnexion du PC dans la limite de sa durée de validité.
- **Paramètres** permet de contrôler le comportement des transferts et du client Windows. La version active apparaît sur Windows et dans les réglages de la PWA.

Windows vérifie les fichiers reçus. Les fichiers individuels gardent leur nom dans un dossier « Nom - version ». L’extraction dépend du format, de sa prise en charge locale et des préférences. Aucun élément téléchargé ne doit être exécuté automatiquement. Choisir un dossier de réception distinct de tout dossier de jeu.

## Environnement de développement

Utiliser Windows x64, un Python compatible avec les roues Qt épinglées et Node.js 24.14 ou plus récent. Depuis la racine du dépôt, dans PowerShell, créer un environnement dédié.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --require-hashes -r requirements-windows.txt
python -m pip install -r requirements-dev.txt
python -I -B -X utf8 recette65.py --all
Set-Location mobile
npm ci
npx playwright install chromium webkit
npm run verify
node test/paired71.mjs
```

Pour une démonstration isolée, exécuter `node dev.mjs --unified` puis, dans un autre terminal du même environnement, `python -B preview71.py` depuis `mobile`. Utiliser un profil de navigateur réservé aux essais. Les transferts de démonstration sont simulés.

## Exploitation et retour arrière

- [Installation et maintenance](mobile/README.md)
- [Relais privé et association de l’iPhone](mobile/DEPLOIEMENT.md)
- [Client Windows, sauvegarde et récupération](mobile/UNIFIED.md)

Le client Windows utilise le manifeste versionné `mobile/release71.json` et vérifie la révision GitHub signée du propriétaire ainsi que les empreintes des fichiers. Pour revenir au paquet précédent, utiliser **Version précédente** dans les paramètres Windows et relancer le client. Sur Cloudflare, sélectionner le déploiement précédent en préservant la même origine, les liaisons et le stockage. Un retour de code ne restaure pas automatiquement les données.

Les modules historiques à la racine restent nécessaires à l’interface Qt, aux archives, à la lecture des anciens profils et aux tests de compatibilité. La surveillance Unified est planifiée dans `mobile/wrangler.jsonc`. Conserver hors de Git les profils, journaux, fichiers de test locaux, sauvegardes, URL privées, identifiants et codes d’association.
