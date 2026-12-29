# Maintenance de Release Tracker Unified

Pour préparer un poste de développement, suivre le [guide du dépôt](../README.md). Pour configurer un nouveau relais, consulter le [guide de déploiement](DEPLOIEMENT.md). Sur une installation existante, conserver l’origine HTTPS, les identités et la base. La [procédure Windows](UNIFIED.md) décrit la récupération et le retour arrière.

## Branche de développement 7.2

Consulter le [guide des installations](INSTALLATIONS.md) pour la copie contrôlée, la gestion des configurations, les tests et la transition. Le [parcours de validation 7.2](INSTALLATIONS-V72.md) décrit les types de dépôts, l’inventaire, les choix de fichiers et les limites de l’analyse des guides. Le manifeste `mobile/release72.json` couvre les modules de développement, dont l’inventaire, la gestion des extensions et les opérations locales. Le manifeste 7.1 reste réservé aux lanceurs existants.

## Contrats de distribution

**Windows.** Le lanceur existant recherche la dernière révision signée modifiant `mobile/release71.json`. Il vérifie une liste fermée de 21 chemins et le contenu de chaque fichier. Ces chemins comprennent neuf modules Python et le verrou des dépendances Qt à la racine, ainsi que onze fichiers sous `mobile/`. Le canal historique cherche aussi directement `Receiver.py`. Un déplacement vers `desktop/` demanderait d’abord une transition des lanceurs. Un simple module de redirection ne suffirait pas puisque le téléchargeur n’installe que les fichiers du manifeste.

**PWA et relais.** Le site est servi depuis `mobile/public/`. Wrangler assemble le Worker depuis `mobile/worker.mjs`. Les jeux de données fictifs, le serveur local et le simulateur Web Push sont dans `mobile/demos/`. La commande de compilation utilise `mobile/tools/build-version.mjs` pour synchroniser la version affichée. Les tests contrôlent le contenu de la publication statique et les sources réellement incluses dans le Worker compilé.

**Compatibilité.** `translate_worker.py` conserve le chemin appelé par `notes65.py`. Le modèle facultatif se prépare avec `tools/fetch_model.py`. Le script `mobile/pair-preview.mjs` est le point d’entrée local attendu par l’aperçu Qt. Les outils de migration et de rapprochement servent encore aux sauvegardes et aux restaurations historiques. La surveillance courante est planifiée dans `mobile/wrangler.jsonc`. Aucun ancien déclencheur n’est à réactiver.

## Vérifications avant fusion

| Dossier | Commande | Contrôles |
| --- | --- | --- |
| Racine | `python -I -B -X utf8 tools/recette65.py --all` | Compatibilité, profils temporaires, réseau interdit |
| Racine | `python -I -B tools/recette_windows65.py` | Démarrage réduit et instance unique avec un profil fictif |
| `mobile/` | `npm run verify` | Node.js, Python Unified, assemblage à blanc, Worker local, interfaces WebKit et Chromium, synchronisation Qt |
| `mobile/` | `npm run test:paired` | Rejouer uniquement le scénario couplé Windows et PWA |

Le contrôle Windows facultatif `--registre-temporaire` compare une clé éphémère avec la vue du fournisseur WMI. L’exécuter dans une session où ces deux vues concordent. Un code 20 indique que la clé locale n’est pas visible du fournisseur. Ce contrôle ne modifie ni Run ni RunOnce.

Pour inclure le scénario différé de deux minutes dans la suite complète, définir `$env:RT71_FULL_CLOCK='1'` dans le terminal PowerShell avant `npm run verify`. Aucun déploiement n’est nécessaire. Les contrôles visuels couvrent notamment les petites surfaces, le zoom, les filtres Qt, les formulaires mobiles et les alertes.

Les essais avec un véritable iPhone et `mobile/tests/startup71.py` exigent un relais de laboratoire déjà configuré. Ils sont distincts des tests automatisés locaux. Les outils correspondants se trouvent dans `mobile/tools/lab/`. Réserver les essais réels à un profil isolé.

## Publication d’une nouvelle version

1. Pour une modification du paquet Windows, augmenter `updater71.VERSION`, synchroniser les métadonnées npm et régénérer le manifeste sur les octets Git de la révision destinée à la diffusion. Depuis `mobile/`, exécuter `node tools/build-version.mjs`.
2. Relancer les vérifications, inspecter les fichiers destinés à la distribution et contrôler la confidentialité du diff, la signature, le paquet et le retour arrière.
3. Après un déploiement autorisé, vérifier le refus d’accès sans association, la version publique, le catalogue, les transferts, l’instance Windows et la cadence de 30 minutes. Ne pas effacer les données de Safari pour actualiser la PWA.
