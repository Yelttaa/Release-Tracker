# Release Tracker

Checks public GitHub repositories for newly published releases and sends a notification with the version and release link through ntfy.

## Configuration

In **Settings → Secrets and variables → Actions**, add two repository secrets.

- `WATCH_LIST` contains whitespace-separated `owner/repository` pairs.
- `NTFY_TOPIC` contains a long, random topic name on ntfy.sh. Anyone who knows an unprotected topic can read and post messages.

## Operation

The workflow checks every five minutes, subject to GitHub scheduling delays. Run **Release Tracker** manually from the Actions tab to check the configuration. The first successful scan establishes a baseline without replaying older releases. Subsequent checks include published pre-releases and ignore drafts, plain tags and commits.

The workflow uses a read-only GitHub token. The cache holds keyed fingerprints for duplicate detection. Keep both configuration values out of the repository, issues and workflow logs.
