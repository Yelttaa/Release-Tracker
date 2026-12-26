# Release Tracker

Get a notification through ntfy when a public GitHub project publishes a release. The tracker checks every five minutes, subject to GitHub Actions scheduling delays. It runs on GitHub, so your computer can stay off.

## What triggers an alert

The first successful scheduled check covering all configured projects sends a one-time confirmation with a link to the run. Manual tests do not count.

- A published release or pre-release, a promotion to stable, or a renamed version.
- A change to the files attached to a release. The tracker compares file names, asset IDs, sizes and available digests. Editing release notes alone is silent.
- Three consecutive failed checks for a project, followed by one recovery notice when it responds again.

Tap an alert to see the release on GitHub. If exactly one uploaded ZIP is available, the notification includes a download action for clients that support it. Nothing is installed automatically. The previous tag comes from the last observed publication. The tracker cannot see what is installed on a device.

French labels flag possible crash fixes, compatibility issues, installation notes and other common changes. They use local keyword matching on release notes. Open the original notes for the full details.

## Run a check

Open **Actions → Release Tracker → Run workflow** on the default branch.

| Mode | Result |
| --- | --- |
| Check | Check for updates. Remain silent when nothing changed. |
| Test | Check for updates and send one test message. |
| History | Send the ten most recent release events, without changing the checkpoints. |
| Verify backup | Download and authenticate the latest encrypted backup, compare it with the cache when available and send no notification. |

To receive a daily summary when updates have occurred, set the Actions **variable** `DAILY_DIGEST` to `true`. The first run after 20:00 in Europe/Paris sends up to ten entries. This option is off by default.

## Configuration

Under **Settings → Secrets and variables → Actions**, create repository **secrets**. Never put their values in code, logs, screenshots or issues.

| Secret | Value |
| --- | --- |
| `WATCH_LIST` | Space-separated public repository names in `owner/repository` format. |
| `NTFY_TOPIC` | A long, random topic name on ntfy.sh. Anyone who knows an unprotected topic can read and post to it. |
| `STATE_KEY` | An independent random 32-byte key, encoded as 64 hexadecimal characters. Keep this value stable. Existing backups require it. |
| `DISPLAY_NAMES` | Optional aliases, one `owner/repository=Display name` entry per line. |

Initial checks establish a baseline without replaying old releases. Adding a source preserves other checkpoints. Each run inspects up to 100 release records per repository. Drafts, plain tags and commits are ignored. A failed delivery is retried on a later check. A lost acknowledgement can cause a repeat notification.

## Storage and maintenance

The read-only workflow uses a GitHub Actions cache and encrypted artifact backups retained for up to 90 days. Both store authenticated ciphertext. The tracker keeps up to 80 recent release events, plus per-source checkpoints. Only aggregate counts and source positions appear in the logs. A missing cache triggers a backup lookup. If all copies expire, the next scan creates a fresh baseline.

GitHub can delay or skip scheduled runs and disables schedules on public repositories after 60 days of inactivity. A reminder based on the last push is sent after 50 days if the workflow is still running. Check the Actions tab if alerts stop.

Run the offline regression suite with `python3 -m unittest -v test_tracker` in an environment with the Python cryptography package.
