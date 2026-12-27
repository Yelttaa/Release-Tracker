# Migration de la 5.4 vers la 6.5 et retour arrière

Ce guide décrit une bascule future, après accord explicite. La recette hors production utilise des dossiers et des commandes distincts. Ne jamais copier le profil de recette, ses téléchargements ou ses marqueurs de test dans les profils installés.

## 1. Décider de la bascule

| Contrôle | Condition de passage |
| --- | --- |
| Distribution | Révision du client identifiée et validée, modules complets, dépendances disponibles et version stable du moniteur compatible. |
| Windows | Profil précédent déchiffrable sous le même compte, un seul récepteur, essai après redémarrage concluant et sauvegarde restaurable. |
| Moniteur | Dernière exécution réussie, état chiffré vérifié, aucune exécution en cours et un seul déclencheur de 30 minutes. |
| Téléphone | Réception, ouverture dans ntfy, deux commandes signées et confirmation de fin testées. |
| Téléchargements | Espace suffisant, dossier indépendant des installations, aucun transfert en cours. |

Suspendre la bascule si une condition manque. Les commandes ci-dessous sont réservées à un poste Windows x64 et à un dossier de livraison de confiance. Conserver le même compte Windows pour DPAPI.

### Essais préalables sans installation

- La commande `.\.venv\Scripts\python.exe -I -B -X utf8 recette65.py` exécute la sélection de tests hors réseau. Les clés et les identifiants sont fictifs. L’API GitHub, les réponses ntfy et le changement de version sont simulés. Le client et les fichiers de test sont réels.
- La commande `.\.venv\Scripts\python.exe -I -B -X utf8 recette_windows65.py` rejoue la commande réduite du client sur un profil temporaire. Elle ne modifie aucune inscription au démarrage. La vérification utilise une fenêtre de messages Windows invisible et un verrou distinct de celui du client installé.
- Le contrôle GitHub Actions `Recette V6.5 hors production` est réservé à des changements ciblés de `v6`. Il vérifie le commit public exact dans une machine Windows jetable. Aucun secret de dépôt, cache de production, jeton de lecture ou planificateur n’est requis. Les droits du jeton de tâche sont désactivés avec [la déclaration de permissions GitHub](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#permissions). Seule cette machine jetable reçoit une inscription de test dans Run, retirée avant la fin du contrôle.
- Une entrée reconnue dans [la liste de démarrage Windows](https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-startupcommand) ne prouve pas à elle seule qu’une ouverture de session a exécuté le client. Pour ce dernier contrôle, utiliser un compte de recette ou une machine virtuelle séparée et un profil fictif. Démarrer une nouvelle session, attendre sans ouvrir le client, confirmer un seul récepteur et les paramètres attendus, puis tester le retour arrière. Ne pas modifier les règles d’isolation du poste pour rendre l’entrée visible.

## 2. Sécuriser le retour avant installation

1. Relever en privé la révision du moniteur, le dernier contrôle réussi, les totaux de suivi, les commandes en attente et l’état du démarrage avec Windows. Attendre la confirmation des modifications en attente.
2. Repérer le dernier artefact chiffré valide du moniteur. Vérifier sa cohérence avec le point de reprise actif via **Verify backup**. Conserver une copie privée et la référence de sa révision. Conserver la clé existante dans son coffre. Ne jamais exporter les secrets vers le dépôt.
3. Fermer la 5.4 avec **Quitter** au moment convenu. Fermer la recette. Ne pas utiliser les options de suppression ni effacer le profil. Ne plus appuyer sur les boutons de commande pendant la transition.
4. Sauvegarder le dossier complet de la 5.4, la présence et la valeur de son entrée de démarrage, ainsi que l’interpréteur Python utilisé. Utiliser un emplacement local privé hors du dépôt et hors synchronisation. Ne pas déplacer les originaux. L’export des seules préférences ne suffit pas pour restaurer le profil.

Exemple de sauvegarde locale à exécuter après fermeture. Le dossier contient des données privées. La vérification compare les empreintes des fichiers copiés sans en afficher les noms.

```powershell
$ErrorActionPreference = 'Stop'
$source = Join-Path $env:LOCALAPPDATA 'ReleaseTrackerPC'
$destination = Join-Path $env:LOCALAPPDATA ('RT-sauvegarde-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
if (-not (Test-Path -LiteralPath (Join-Path $source 'Receiver.pyw') -PathType Leaf)) { throw 'Installation absente' }
New-Item -ItemType Directory -Path $destination | Out-Null
$run = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$value = (Get-ItemProperty -LiteralPath $run).ReleaseTrackerPC
@{ present = ($null -ne $value); command = $value } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $destination 'demarrage.json') -Encoding UTF8
$copy = Join-Path $destination 'profil'
Copy-Item -LiteralPath $source -Destination $copy -Recurse -Force
Get-ChildItem -LiteralPath $source -File -Recurse -Force | ForEach-Object {
    $relative = $_.FullName.Substring($source.Length + 1)
    $a = (Get-FileHash -LiteralPath $_.FullName).Hash
    $b = (Get-FileHash -LiteralPath (Join-Path $copy $relative)).Hash
    if ($a -ne $b) { throw 'Sauvegarde incomplète' }
}
```

## 3. Préparer le client et le moniteur

1. Conserver un répertoire de livraison durable et distinct de l’atelier. Pour une livraison en archive, vérifier son empreinte avant extraction, puis extraire dans un dossier vide. Vérifier que Python 64 bits, pip et pythonw sont présents. Les commandes utilisent un environnement virtuel dédié. Ne jamais réutiliser l’environnement de la 5.4 pour installer Qt.
2. Vérifier le client hors écran. La liste de dépendances Windows est verrouillée par empreintes. En cas d’échec, conserver l’ancienne installation et arrêter la procédure.
3. Après autorisation de publication stable, déployer ensemble le workflow et ses modules compatibles. Garder les secrets, le cache chiffré et le planificateur existants. Éviter tout second planificateur ou nouvelle initialisation du suivi. Attendre le prochain contrôle normal et vérifier les deux formats de liste.

```powershell
python -m venv .venv
if ($LASTEXITCODE -ne 0) { throw 'Environnement indisponible' }
$sourceQt = @()
if (Test-Path -LiteralPath '.\wheels' -PathType Container) {
    $sourceQt = @('--no-index', '--find-links', '.\wheels')
}
.\.venv\Scripts\python.exe -I -m pip install @sourceQt --require-hashes --only-binary=:all: -r requirements-windows.txt
if ($LASTEXITCODE -ne 0) { throw 'Installation de Qt interrompue' }
.\.venv\Scripts\python.exe -I -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Dépendances incompatibles' }
.\.venv\Scripts\python.exe -I -B -c "from PySide6 import QtCore, QtWidgets, QtSvg; import shiboken6"
if ($LASTEXITCODE -ne 0) { throw 'Chargement de Qt impossible' }
```

## 4. Activer le client après validation

Depuis le dossier de livraison du client validé, sans autre récepteur actif, lancer la commande suivante une seule fois.

```powershell
.\.venv\Scripts\python.exe -I Receiver.py --install-v6
```

Le client prépare le paquet dans un répertoire temporaire, contrôle Qt et les fichiers chiffrés, puis crée le profil séparé `%LOCALAPPDATA%\ReleaseTrackerPC-V6`. Le profil précédent reste disponible. Le reçu `Activation.dat` permet de rétablir le démarrage précédent. Le démarrage désactivé reste désactivé. En cas d’interruption après préparation, relancer la même commande uniquement avec les mêmes fichiers et la même configuration. Un conflit de profil, d’empreinte ou de démarrage impose un diagnostic avant toute autre tentative.

Le contrôle du démarrage compare la valeur du registre avec celle que Windows lit via son fournisseur système. Il utilise Windows PowerShell et WMI en lecture seule. Si les lectures divergent ou si la vérification est indisponible, suspendre la bascule. En cas d’échec après écriture, le client tente de rétablir l’ancienne valeur uniquement si la sienne est toujours présente ou si la suppression attendue est toujours constatée. Vérifier le résultat avec la sauvegarde avant de relancer un client.

## 5. Contrôles de réception

La recette de redémarrage réel utilisait un raccourci temporaire indépendant. Ne pas le recréer pour la migration. Après la bascule, vérifier que Windows ne référence que la commande du client installé dans Run. En cas de divergence, interrompre la migration et contrôler le rétablissement du démarrage précédent avant toute relance.

- Confirmer une seule icône active, un double-clic ouvrant Qt, une fermeture qui masque la fenêtre et un second lancement qui réaffiche la même fenêtre.
- Vérifier le protocole 65 dans **Paramètres → Diagnostic**, l’état de ntfy, les favoris, le nombre de dépôts actifs, le dernier contrôle et les versions connues. Comparer aux relevés privés. Un résultat absent ou ancien demande une vérification du moniteur.
- Contrôler une notification identifiée comme test, les deux commandes, une seule extraction et une seule confirmation. Ne jamais lancer les fichiers téléchargés pendant ce contrôle.
- Si le démarrage est activé, vérifier après redémarrage et avant tout lancement manuel que le récepteur est actif. Contrôler le profil, les modifications et l’historique. Observer au moins deux cycles programmés. En cas de doublons, d’erreur de démarrage, de perte de suivi ou de confirmation absente, revenir à la procédure suivante.

## 6. Revenir à la 5.4

1. Arrêter les commandes sur le téléphone. Mettre les transferts en pause puis quitter la V6 par son icône. Conserver le profil V6 et les archives pour le diagnostic.
2. Depuis le même dossier de livraison et sous le même compte, exécuter la commande suivante.

```powershell
.\.venv\Scripts\python.exe -I Receiver.py --rollback-v6
```

3. Vérifier que l’entrée de démarrage a retrouvé sa valeur antérieure, y compris son absence initiale. La commande refuse de remplacer une entrée tierce. Si le reçu est illisible ou qu’une entrée a changé, ne rien écraser. Comparer en privé avec la sauvegarde et restaurer uniquement les éléments validés.
4. Relancer le récepteur 5.4 d’origine avec son interpréteur habituel, ou rouvrir la session si le démarrage était activé. Vérifier l’icône, le suivi, l’historique, les favoris et le prochain contrôle. Le profil antérieur n’intègre pas automatiquement les données locales créées depuis la bascule.
5. Le retour Windows est indépendant de GitHub. Si le moniteur compatible fournit toujours la liste historique et fonctionne, le conserver pendant le diagnostic. Si un retour distant est nécessaire, restaurer après autorisation la révision stable précédente sans réinitialiser les points de reprise. Conserver le dernier état valide compatible et contrôler les différences avant toute restauration d’une copie plus ancienne. Une copie trop ancienne peut renvoyer des alertes déjà livrées.
6. Confirmer le fonctionnement sur deux contrôles de 30 minutes. Préserver les deux profils et la sauvegarde jusqu’à validation finale. Ne pas fusionner automatiquement les fichiers d’historique ou les commandes.

## 7. Mise à jour ultérieure de la V6

Le client recherche une version supérieure sur la branche stable. Le commit doit être attribué au propriétaire et vérifié par GitHub. Le programme conserve le paquet précédent dans `Receiver.previous` et prépare les dépendances avant remplacement. Si Qt ou une empreinte échoue, vérifier l’espace disponible, l’interpréteur et le réseau avant un nouvel essai. Le précédent paquet V6 et le profil 5.4 sont deux mécanismes de récupération différents.
