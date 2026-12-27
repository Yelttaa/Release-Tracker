# Release Tracker

> **Branche v6 · Release Tracker 6.5 en développement**
> Consulter le [guide de l’aperçu Windows, des contrôles et de la migration](V6.md). Ouvrir `Atelier-V6.pyw` pour le rechargement automatique ou `Apercu-V6.pyw` pour la démonstration simple après préparation de l’environnement virtuel.
>
> La documentation historique ci-dessous décrit la version 5. Elle ne sert pas à installer la V6.5.

This workflow checks releases on public GitHub repositories and sends private ntfy alerts. A single external scheduler requests a check every 30 minutes via workflow_dispatch. GitHub labels these API requests as manual runs. The scheduler and GitHub can both introduce delays.

## Manage repositories

On Windows, choose **Ajouter un dépôt…** in the tray menu, paste the public repository URL and select favorite if desired. The desktop validates it and sends an authenticated request via ntfy. Keep the ntfy topic private. Knowing it also allows someone to add, pause and restore monitoring. The next Check reads recent messages, validates public repository metadata and merges additions into the encrypted checkpoints. Confirmation follows the backup step. Existing entries keep their priority. The queue reads up to six hours of cached messages and processes up to ten requests per check. Retry if no confirmation arrives after an extended outage.

Choose **Mes dépôts…** to search the initial list and additions. **Retirer du suivi** requests a pause in one click. **Réactiver** resumes from a fresh release baseline with the original priority. Changes appear locally after sending and take effect on the server when the check runs. Pending changes are marked for up to six hours. Use **Actualiser** to reload.

For immediate dispatch, open **Synchro immédiate…** once. Create a fine-grained personal access token limited to this repository with Actions read and write. The app tests it with one Check and stores it using Windows DPAPI. The token is sent only to the GitHub API. Never share it. Renew it when it expires. Without this option or after a dispatch failure the 30-minute schedule still processes requests. GitHub may queue runs. The open list automatically refreshes for about 100 seconds after a change with immediate dispatch enabled. No GitHub repositories or secrets are edited by these controls.

Opening **Synchro immédiate…** checks authentication with a read-only GitHub request. **Tester la connexion** requests one real check to verify Actions access. **Remplacer le jeton** saves a replacement only after GitHub accepts the dispatch. **Oublier le jeton** removes the local copy. Revoke exposed tokens in GitHub settings.

The desktop reads a Fernet-encrypted snapshot on a separate ntfy channel, refreshed on changes and every three hours. It caches the encrypted copy locally and displays its timestamp. Use a long random topic because it protects both the list and the signed commands. The relay can see individual request names. Paused entries remain in the encrypted checkpoint and count toward the additions limit. Losing all checkpoints resets pauses.

The initial list remains separate. Up to 50 additional sources are held in the same encrypted cache and backups as release history. If all copies expire, those additions must be submitted again.

Open **Settings → Secrets and variables → Actions → WATCH_LIST**. Keep a private local copy. The form replaces the entire list and cannot display the old value.

- Enter one GitHub repository URL or owner/repository pair per line.
- Prefix a favorite with an asterisk directly before the URL to request high priority.
- Remove a line to stop watching that repository. Save the complete edited list.
- New sources start from the current release list. Older releases are not replayed.

Keep NTFY_TOPIC, WATCH_LIST, STATE_KEY and optional DISPLAY_NAMES in repository secrets. Use a random private topic name and a stable, independent 32-byte key encoded as 64 hex characters. Anyone who knows an unprotected topic can read and publish messages. Never include secret values in commits or logs.

## Checks and alerts

The tracker monitors up to 100 published releases per repository. It identifies promotions, tag changes and file replacements using asset identifiers, sizes, names and available digests. A missing release triggers an alert after three checks with complete lists. A full page of 100 results suppresses removal alerts to avoid false positives. A repository that fails three checks generates an availability alert and a recovery alert when accessible again.

French summaries use local rules for common changes. Consult the release notes for details. The first check after 20:00 Paris time sends a digest if anything changed, with a seven-day activity ranking based on the 80 most recent recorded events. History and digest messages may be abbreviated.

The Actions menu supports Check, Test, History, Status, Verify backup and Simulate. Simulation uses a source position starting at 1 and leaves the live release history intact. Encrypted checkpoints are cached and backed up as artifacts for up to 90 days. Run the tests with python3 -m unittest -v test_tracker and the cryptography package.

## Windows receiver

Install Receiver.py with Python 3.10 or later on Windows. The receiver registers itself for the current user's sign-in. It stores its profile and local alert history using Windows data protection. Use the tray icon for status, the last 20 alerts available locally, the download folder, logs and list settings. Run the script with --remove to remove its startup entry and profile.

The receiver accepts signed release actions for up to seven days. The PC must be online. Each new press can open the same link. A single compatible ZIP can be saved under Downloads/ReleaseTracker, up to 1 GiB. Never run untrusted content. The receiver does not extract or execute archives.

Once a day it checks this repository for a higher receiver version in an owner-authored commit verified by GitHub. Updates take effect at next sign-in. Create an empty no-update file in %LOCALAPPDATA%/ReleaseTrackerPC to opt out.

While online the receiver checks for a successful workflow every three minutes and alerts after a 45-minute gap. The next successful cloud check can report a past gap. External scheduler alerts cover rejected dispatch requests. An accepted dispatch alone does not establish a successful release scan.


## Download queue

Up to ten distinct ZIP requests can wait behind a transfer. The app retries transient errors twice, checks the size and compares the SHA-256 digest when supplied by GitHub. A matching local copy is reused. Windows opens the archive with its default viewer. Extraction and installation are left to the user. The tray menu shows download progress, the last successful workflow time and shortcuts to reopen the last archive and release page.
