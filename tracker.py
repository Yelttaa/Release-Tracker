"""Publish release notifications. Only encrypted checkpoints leave the runner."""
import base64
import hashlib
import hmac
import io
import json
import os
import re
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

from cryptography.fernet import Fernet

FILE = Path("checkpoints.json")
BACKUP = "rt-checkpoint-v2"
GH = "https://api.github.com/repos/"
DAY = 86400
PARIS = ZoneInfo("Europe/Paris")


class SameHost(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, url):
        dest = urlsplit(url)
        if req.get_method() == "GET" and dest.scheme == "https" and dest.netloc == req.host:
            return super().redirect_request(req, fp, code, msg, headers, url)
        return None


http = build_opener(SameHost)


def get(path, binary=False):
    """Only send GitHub credentials to the GitHub API. Never log request data."""
    req = Request(GH + path, headers={"Accept": "application/vnd.github+json",
                                    "Authorization": "Bearer " + os.environ["GH_TOKEN"],
                                    "User-Agent": "release-tracker"})
    for attempt in range(2):
        try:
            with http.open(req, timeout=9) as res:
                return res.read(4_000_000) if binary else json.load(res)
        except HTTPError as exc:
            if binary and exc.code == 302:
                dest = exc.headers["Location"]
                if urlsplit(dest).scheme != "https":
                    raise ValueError()
                # Signed download, no Authorization header.
                with http.open(Request(dest), timeout=12) as res:
                    return res.read(4_000_000)
            if exc.code < 500 or attempt:
                raise
        except (URLError, TimeoutError):
            if attempt:
                raise
        time.sleep(1)


def desktop_action(topic, link):
    raw = topic.encode("ascii")
    channel = hmac.digest(raw, b"release-tracker/pc/channel/v1", "sha256").hex()[:48]
    key = hmac.digest(raw, b"release-tracker/pc/signature/v1", "sha256")
    text = f"rt1|{int(time.time())}|{link}"
    sig = hmac.digest(key, text.encode(), "sha256").hex()
    return {"action": "http", "label": "Ouvrir sur mon PC", "method": "POST",
            "url": "https://ntfy.sh/rtpc-" + channel, "body": text + "|" + sig}


def push(title, text, link=None, archive=None, priority=3):
    body = {"topic": os.environ["NTFY_TOPIC"].strip(), "title": title[:140],
            "message": text[:900], "priority": priority}
    if link:
        if not link.startswith("https://github.com/"):
            raise ValueError()
        # A normal tap opens the topic. The link stays available in the message.
        body["message"] += "\n\n" + link
        if re.fullmatch(r"https://github[.]com/[A-Za-z0-9-]+/[A-Za-z0-9_.-]+/releases/tag/[A-Za-z0-9_+./%~-]+", link) and len(link) <= 650:
            body["actions"] = [desktop_action(body["topic"], link)]
    if archive:
        body.setdefault("actions", []).append({"action": "view", "label": "Télécharger le ZIP", "url": archive})
    req = Request("https://ntfy.sh/", data=json.dumps(body).encode(),
                  headers={"Content-Type": "application/json"})
    with http.open(req, timeout=12) as res:
        if not json.load(res).get("id"):
            raise ValueError()


def details(row):
    # Local, conservative cues. Never forward release prose to a translation service.
    heading = (row.get("name") or "")[:250]
    text = (heading + "\n" + (row.get("body") or "")[:1800]).lower()
    text = re.split(r"\n#+\s*(?:previous release|older versions|historique|précédemment)", text)[0]
    crash = any(re.search(r"crash|plantage|segfault", line) and
                re.search(r"fix|corrig|résolu|resolve|prevent|correctif|repair", line) and
                not re.search(r"not fixed|unfixed|known issue|unresolved|still crash", line)
                for line in text.splitlines())
    hints = []
    if crash:
        hints.append("Correctif de plantage signalé")
    elif re.search(r"\bhot[ -]?fix\b|correctif urgent", text):
        hints.append("Correctif rapide")
    for pattern, label in [
        (r"breaking change|incompatib|migration required", "Compatibilité à vérifier"),
        (r"backup|back up|sauvegardez", "Sauvegarde mentionnée"),
        (r"reinstall|réinstall|clean install|installing or updating", "Consignes d’installation"),
        (r"\bperformance|optimi[sz]|stutter|frame rate|\bfps\b", "Performances"),
        (r"\bnew features?\b|\badded\b|nouveaut|ajout", "Nouveautés"),
        (r"bug ?fix|\bfixed\b|corrections?|\bfixes\b", "Corrections"),
    ]:
        if re.search(pattern, text) and not (hints and label == "Corrections"):
            hints.append(label)
    return " · ".join(hints[:2]) or "Ouvre la release pour voir les changements.", crash


def assets(row):
    return [a for a in row.get("assets", []) if a.get("state") == "uploaded"]


def archive_url(row):
    options = [a for a in assets(row) if a["name"].lower().endswith(".zip")]
    if len(options) == 1:
        address = options[0].get("browser_download_url", "")
        if re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+/releases/download/[^\s]+", address):
            return address
    return None


def snapshot(row):
    files = sorted((a["name"], a["id"], a["size"], a.get("digest")) for a in assets(row))
    return {"tag": row["tag_name"][:100], "beta": bool(row["prerelease"]),
            "files": hashlib.sha256(json.dumps(files).encode()).hexdigest(),
            "published": row["published_at"]}


def identify(row, old, current):
    if old is None:
        return "Préversion" if current["beta"] else "Version stable"
    if old["beta"] != current["beta"]:
        return "Passage en préversion" if current["beta"] else "Passage en stable"
    if old["tag"] != current["tag"]:
        return "Version renommée"
    if old["files"] != current["files"]:
        return "Fichiers mis à jour"
    return None


def remember(state, now, line):
    state["history"] = (state.get("history", []) + [[now, line]])[-80:]


def scan(state, source, name, rows, now, send, legacy=None):
    """First sight seeds a source. Persist each successful delivery independently."""
    entries = state.setdefault("sources", {})
    key = source.lower()
    fresh = key not in entries
    item = entries.setdefault(key, {"versions": {}, "start": now, "failures": 0})
    versions = item["versions"]
    if item["failures"] >= 3:
        send("Suivi rétabli", name + " est de nouveau accessible.")
    item["failures"] = 0
    rows = sorted((r for r in rows if not r["draft"] and r.get("published_at")),
                  key=lambda r: (r["published_at"], r["id"]))
    last = item.get("last")
    if not last and versions:
        last = max(versions.values(), key=lambda v: v["published"])["tag"]
    if fresh and legacy:
        item["start"] = legacy["start"]
    for row in rows:
        rid = str(row["id"])
        old = versions.get(rid)
        current = snapshot(row)
        event = identify(row, old, current)
        when = int(datetime.fromisoformat(row["published_at"].replace("Z", "+00:00")).timestamp())
        baseline = (fresh and not legacy) or (old is None and when < item["start"])
        if fresh and legacy and rid in legacy["seen"]:
            baseline = True
        if event and not baseline:
            before, after = old["tag"] if old else last, current["tag"]
            transition = f"{before} → {after}" if before and before != after else after
            summary, crash = details(row)
            if event == "Fichiers mis à jour":
                summary, crash = "Les pièces jointes de cette version ont changé.", False
            line = f"{name} · {event} · {transition}"
            send(name, f"{event} · {transition}\n{summary}", row["html_url"],
                 archive_url(row), 4 if crash else 3)
            remember(state, now, line)
        versions[rid] = current
        if old is None and (not baseline or fresh):
            last = current["tag"]
            item["last"] = last
        elif old and old["tag"] == last:
            last = current["tag"]
            item["last"] = last
    # Keep a generous window for reordered or withdrawn releases.
    if len(versions) > 250:
        keep = sorted(versions, key=lambda rid: versions[rid]["published"])[-250:]
        item["versions"] = {rid: versions[rid] for rid in keep}
        item["start"] = max(item["start"], int(datetime.fromisoformat(
            versions[keep[0]]["published"].replace("Z", "+00:00")).timestamp()))


def unavailable(state, source, name, send):
    item = state.setdefault("sources", {}).setdefault(source.lower(), {
        "versions": {}, "start": int(time.time()), "failures": 0})
    n = item["failures"]
    if n == 2:
        send("Dépôt inaccessible", f"{name} · Trois contrôles ont échoué. Les autres suivis continuent.")
    item["failures"] = min(n + 1, 3)


def legacy_entry(data, sources, topic, source, rows):
    if not data:
        return None
    key = hmac.digest(topic.encode(), " ".join(sorted(sources)).encode(), "sha256")

    def mark(value):
        return hmac.new(key, value.encode(), hashlib.sha256).hexdigest()

    prev = data.get(mark("source/" + source))
    if prev:
        return {"start": int(datetime.fromisoformat(prev["start"].replace("Z", "+00:00")).timestamp()),
                "seen": {str(r["id"]) for r in rows if mark(f"{source}/{r['id']}") in prev["seen"]}}


def restore(cipher, repo, cached=None, verify=False):
    old = {}
    if cached and not verify:
        if cached.startswith(b"{"):
            old = json.loads(cached)
        else:
            print("Encrypted checkpoint restored.")
            return json.loads(cipher.decrypt(cached)), {}, False
    info = get(f"{repo}/actions/artifacts?name={BACKUP}&per_page=30")
    choices = [a for a in info["artifacts"] if not a["expired"] and a["name"] == BACKUP]
    if choices:
        latest = max(choices, key=lambda a: a["id"])
        blob = get(f"{repo}/actions/artifacts/{latest['id']}/zip", binary=True)
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            if archive.getinfo(FILE.name).file_size > 3_000_000:
                raise ValueError()
            data = json.loads(cipher.decrypt(archive.read(FILE.name)))
            print("Encrypted backup verified.")
            return data, {}, True
    if verify:
        raise ValueError()
    return {"schema": 2, "sources": {}, "history": []}, old, False


def confirm_schedule(state, count, repo):
    """Send a single receipt after the scheduler takes over."""
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and not state.get("auto_confirmed"):
        push("Release Tracker", f"Suivi automatique confirmé · {count}/{count} dépôts accessibles.",
             f"https://github.com/{repo}/actions/runs/{os.environ['GITHUB_RUN_ID']}")
        state["auto_confirmed"] = True


def report(state, now, daily=False):
    lines = []
    for stamp, title in reversed(state.get("history", [])):
        if not daily or stamp > state.get("digest_at", now - DAY):
            lines.append(datetime.fromtimestamp(stamp, PARIS).strftime("%d/%m %H:%M") + " · " + title)
    if lines or not daily:
        push("Récapitulatif" if daily else "Historique", "\n".join(lines[:10]) or "Aucune mise à jour enregistrée.")
    if daily:
        state["digest_at"] = now


def maintenance(state, repo, now):
    if now - state.get("status_at", 0) < DAY:
        return
    updated = get(repo)["pushed_at"]
    age = now - datetime.fromisoformat(updated.replace("Z", "+00:00")).timestamp()
    if age >= 50 * DAY and state.get("reminded") != updated:
        push("Vérifie la planification", "Ce dépôt approche de 60 jours sans changement. "
             "Vérifie le suivi dans Actions et actualise le dépôt si nécessaire.",
             "https://github.com/" + repo + "/actions")
        state["reminded"] = updated
    state["status_at"] = now


def run():
    env = os.environ
    sources = list(dict.fromkeys(env["WATCH_LIST"].split()))
    topic = env["NTFY_TOPIC"].strip()
    if not sources or not all(re.fullmatch(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+", s) for s in sources):
        raise SystemExit("Check WATCH_LIST.")
    if not re.fullmatch(r"[-_A-Za-z0-9]{1,64}", topic):
        raise SystemExit("Check NTFY_TOPIC.")
    names = {p.strip().lower(): v.strip()[:80] for p, sep, v in
             (line.partition("=") for line in env.get("DISPLAY_NAMES", "").splitlines()) if sep}
    cipher = Fernet(base64.urlsafe_b64encode(bytes.fromhex(env["STATE_KEY"])))
    mode = env.get("MODE") or "Check"
    now = int(time.time())
    repo = env["GITHUB_REPOSITORY"]
    blob = FILE.read_bytes() if FILE.exists() else None
    state, old, recovered = restore(cipher, repo, blob, mode == "Verify backup")
    if state["schema"] != 2:
        raise ValueError()
    if mode == "Verify backup":
        if blob and not blob.startswith(b"{") and state != json.loads(cipher.decrypt(blob)):
            raise SystemExit("Backup differs from the active checkpoint.")
        print("Backup check OK. No messages sent.")
        return
    if mode == "History":
        report(state, now)
        return
    before = json.dumps(state, sort_keys=True)
    total = available = errors = empty = 0
    for i, source in enumerate(sources, 1):
        name = names.get(source.lower()) or source.split("/")[1]
        try:
            rows = get(source + "/releases?per_page=100")
            if not isinstance(rows, list):
                raise ValueError()
        except Exception:
            print(f"::warning::Source {i} unavailable.")
            try:
                unavailable(state, source, name, push)
            except Exception:
                errors += 1
                print("::warning::Health alert failed.")
            continue
        available += 1
        empty += not bool(rows)
        try:
            prior = legacy_entry(old, sources, topic, source, rows)
            total += int(prior is not None)
            scan(state, source, name, rows, now, push, prior)
        except Exception:
            errors += 1
            print(f"::warning::Processing or delivery failed for source {i}. Will retry.")
    print(f"Accessible sources: {available}/{len(sources)}. Without releases: {empty}.")
    if old:
        print(f"Migrated checkpoints: {total}.")
    try:
        if not errors and available == len(sources):
            confirm_schedule(state, available, repo)
        if mode == "Test":
            push("Release Tracker", f"Test réussi · {available}/{len(sources)} dépôts accessibles.")
        if env.get("DAILY_DIGEST", "").lower() == "true":
            local = datetime.fromtimestamp(now, PARIS)
            prev = datetime.fromtimestamp(state.get("digest_at", 0), PARIS)
            if local.hour >= 20 and local.date() > prev.date():
                report(state, now, True)
        maintenance(state, repo, now)
    except Exception:
        errors += 1
        print("::warning::Optional notification or maintenance check failed.")
    if recovered or old or before != json.dumps(state, sort_keys=True):
        FILE.write_bytes(cipher.encrypt(json.dumps(state, sort_keys=True).encode()))
        with open(env["GITHUB_OUTPUT"], "a") as out:
            print("changed=true", file=out)
    if errors:
        raise SystemExit("Some checks failed. See anonymized warnings.")


if __name__ == "__main__":
    try:
        run()
    except Exception:
        sys.exit("Unable to validate configuration or recover the checkpoint. No secrets logged.")
