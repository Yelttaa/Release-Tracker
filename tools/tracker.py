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
import zlib
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

from cryptography.fernet import Fernet, InvalidToken

if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import notes65 as notes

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


def watch_list(raw):
    sources, favorites = {}, set()
    for entry in raw.split():
        name = entry.lstrip("*").removeprefix("https://github.com/").rstrip("/").removesuffix(".git")
        if not re.fullmatch(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+", name) or name.split("/")[-1] in (".", ".."):
            raise ValueError("Invalid source")
        sources.setdefault(name.lower(), name)
        if entry.startswith("*"):
            favorites.add(name.lower())
    return list(sources.values()), favorites


def catalog(raw, state):
    base, stars = watch_list(raw)
    names = {s.lower(): s for s in base}
    for entry in state.get("added", []):
        additional, flags = watch_list(entry)
        for source in additional:
            if source.lower() not in names:
                names[source.lower()] = source
                stars.update(flags)
    for key, favorite in state.get("favorites", {}).items():
        if key in names:
            if favorite:
                stars.add(key)
            else:
                stars.discard(key)
    return list(names.values()), stars


def combined(raw, state):
    names, stars = catalog(raw, state)
    hidden = set(state.get("removed", []))
    return [n for n in names if n.lower() not in hidden], stars - hidden


def publish_list(raw, state, topic, now, dashboard=False):
    names, stars = catalog(raw, state)
    hidden = set(state.get("removed", []))
    rows = [[n, n.lower() in stars, n.lower() not in hidden] for n in names]
    if dashboard:
        for row in rows:
            item = state.get("sources", {}).get(row[0].lower(), {})
            rule = state.get("notifications", {}).get(row[0].lower(), {})
            row.append(dict(item.get("latest", {}), failed=bool(item.get("failures")), rule=rule,
                            days=item.get("days",{}), protocol=65))
    payload = zlib.compress(json.dumps(rows, separators=(",", ":")).encode())
    secret = topic.encode("ascii")
    version = b"v2" if dashboard else b"v1"
    channel = "rtlist-" + hmac.digest(secret, b"tracker/list/channel/"+version, "sha256").hex()[:48]
    key = hmac.digest(secret, b"tracker/list/key/"+version, "sha256")
    prefix = "dashboard" if dashboard else "list"
    fingerprint = hmac.digest(key, payload, "sha256").hex()
    if state.get(prefix+"_id") == fingerprint and now-state.get(prefix+"_at",0) < 10800:
        return
    token = Fernet(base64.urlsafe_b64encode(key)).encrypt_at_time(payload, now)
    parts = [token[i:i+3400] for i in range(0,len(token),3400)]
    if len(parts) > 32:
        raise ValueError()
    ident = hashlib.sha256(token).hexdigest()[:24]
    for i, part in enumerate(parts):
        packet = f"list1|{ident}|{i}|{len(parts)}|".encode()+part
        req = Request("https://ntfy.sh/"+channel, data=packet,
                      headers={"Content-Type":"text/plain", "Cache":"yes"})
        with http.open(req,timeout=12) as res:
            if not json.load(res).get("id"):
                raise OSError()
    state[prefix+"_id"], state[prefix+"_at"] = fingerprint, now
    print("Encrypted desktop list synchronized.")


def configured_sources():
    raw = os.environ["WATCH_LIST"]
    cipher = Fernet(base64.urlsafe_b64encode(bytes.fromhex(os.environ["STATE_KEY"])))
    cached = FILE.read_bytes() if FILE.exists() else None
    state, _, _ = restore(cipher, os.environ["GITHUB_REPOSITORY"], cached)
    return combined(raw, state)


def pending_additions(topic, now):
    secret = topic.encode("ascii")
    channel = "rtadd-" + hmac.digest(secret, b"tracker/add/channel/v1", "sha256").hex()[:48]
    key = hmac.digest(secret, b"tracker/add/key/v1", "sha256")
    box = Fernet(base64.urlsafe_b64encode(hmac.digest(secret, b"tracker/edit/v2", "sha256")))
    with http.open("https://ntfy.sh/" + channel + "/json?poll=1&since=6h", timeout=10) as stream:
        for i, line in enumerate(stream):
            if i >= 300:
                break
            try:
                obj = json.loads(line)
                if obj.get("topic") != channel or obj.get("event") != "message":
                    continue
                message = obj["message"]
                if not isinstance(message, str) or not message.isascii() or len(message)>800:
                    continue
                encrypted = message.startswith("edit2|")
                if encrypted:
                    try:
                        message = box.decrypt(message[6:].encode()).decode("ascii")
                    except InvalidToken:
                        continue
                body, sig = message.rsplit("|", 1)
                if not hmac.compare_digest(sig, hmac.digest(key, body.encode(), "sha256").hex()):
                    continue
                kind, timestamp, nonce, star, name = body.split("|")
                private = re.fullmatch(r"star2|prefs2:[01],\d{1,2},\d{1,2}(?:,[0-5](?:,[01])?)?|(?:ignore2|undo2|remind2):[0-9a-f]{64}",kind)
                if kind not in ("add1","remove1","restore1") and not (encrypted and private):
                    continue
                if not -300 <= now-int(timestamp) <= 21600:
                    continue
                if not re.fullmatch("[a-f0-9]{24}", nonce) or star not in ("0","1"):
                    continue
                if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[a-zA-Z0-9_.-]{1,100}", name) or name.split("/")[-1] in (".",".."):
                    continue
                yield nonce, name, star=="1", kind
            except (TypeError, ValueError, KeyError, AttributeError):
                continue


def apply_additions(state, raw, topic, now):
    known = {name.lower() for name in catalog(raw,state)[0]}
    done = state.get("add_receipts", {})
    count = 0
    for nonce, name, star, kind in pending_additions(topic, now):
        if nonce in done:
            continue
        if count >= 10:
            break
        key = name.lower()
        removed = set(state.get("removed", []))
        if ":" in kind:
            if key not in known or key in removed or not notification_edit(state,key,kind,now):
                continue
            result = "Préférences de notification enregistrées."
        elif kind == "star2":
            if key not in known:
                continue
            state.setdefault("favorites", {})[key] = star
            result = "Favoris mis à jour."
        elif kind == "remove1":
            clear_pending(state,key)
            if key in known and key not in removed:
                state["removed"] = sorted(removed | {key})
                result = "Retiré du suivi · " + name
            else:
                result = "Déjà hors suivi · " + name
        elif key in known and key in removed:
            clear_pending(state,key)
            state["removed"] = sorted(removed - {key})
            state.get("sources", {}).pop(key, None)
            result = "Suivi réactivé · " + name
        elif kind == "restore1" and key not in known:
            result = "Dépôt absent de la liste · " + name
        elif key in known:
            result = "Déjà suivi · " + name
        elif len(state.get("added", [])) >= 50:
            result = "Limite de 50 ajouts atteinte · " + name
        else:
            try:
                info = get(name)
            except HTTPError as exc:
                if exc.code!=404:
                    continue
                info = {}
            if info.get("private") is not False or info.get("disabled") or info.get("full_name","").lower()!=name.lower():
                result = "Ajout refusé · Dépôt privé ou indisponible · " + name
            else:
                state.setdefault("added", []).append(("*" if star else "") + name)
                known.add(key)
                state["removed"] = sorted(removed - {key})
                result = ("★ Favori ajouté · " if star else "Dépôt ajouté · ") + name
        result = result.removesuffix(" · " + name)
        count += 1
        done[nonce] = now
        state.setdefault("add_notices", {})[nonce] = [os.getenv("GITHUB_RUN_ID"), result]
        state["add_receipts"] = {k:v for k,v in done.items() if now-v < DAY}



def ack_additions():
    cipher = Fernet(base64.urlsafe_b64encode(bytes.fromhex(os.environ["STATE_KEY"])))
    state = json.loads(cipher.decrypt(FILE.read_bytes()))
    for run_id, text in state.get("add_notices", {}).values():
        if run_id == os.environ["GITHUB_RUN_ID"]:
            push("Release Tracker", text)


def desktop_action(topic, link, download=False):
    raw = topic.encode("ascii")
    channel = hmac.digest(raw, b"release-tracker/pc/channel/v1", "sha256").hex()[:48]
    key = hmac.digest(raw, b"release-tracker/pc/signature/v1", "sha256")
    kind = "zip1" if download else "rt1"
    text = f"{kind}|{int(time.time())}|{link}"
    sig = hmac.digest(key, text.encode(), "sha256").hex()
    return {"action": "http", "label": "📥 ZIP sur PC" if download else "🖥️ Ouvrir sur PC", "method": "POST", "clear": False,
            "url": "https://ntfy.sh/rtpc-" + channel, "body": text + "|" + sig}


def payload(topic,title,text,link=None,archive=None,priority=3):
    prefix="🔔 " if link and "/releases/tag/" in link and not title.startswith("[Simulation]") else ""
    body={"topic":topic,"title":prefix+title[:135],"priority":priority}
    if link:
        if not link.startswith("https://github.com/"):
            raise ValueError()
        if re.fullmatch(r"https://github[.]com/[A-Za-z0-9-]+/[A-Za-z0-9_.-]+/releases/tag/[A-Za-z0-9_+./%~-]+", link) and len(link) <= 650:
            body["actions"] = [desktop_action(body["topic"], link)]
            # Keep the native ntfy tap target. The separate GitHub link is included by notes.fit.
    if archive and "actions" in body and compatible_zip(archive) and archive.split("/")[:5]==link.split("/")[:5]:
        body["actions"].append(desktop_action(topic,archive,True))
    return notes.fit(body,text,link)


def push(title, text, link=None, archive=None, priority=3):
    body=payload(os.environ["NTFY_TOPIC"].strip(),title,text,link,archive,priority)
    req = Request("https://ntfy.sh/", data=notes.encode(body),
                  headers={"Content-Type": "application/json"})
    with http.open(req, timeout=12) as res:
        if not json.load(res).get("id"):
            raise ValueError()


def details(row,automatic=False):
    return notes.details(row,automatic)


def assets(row):
    return [a for a in row.get("assets", []) if a.get("state") == "uploaded"]


def compatible_zip(url):
    return (isinstance(url,str) and len(url)<=650
            and re.fullmatch(r"https://github[.]com/[A-Za-z0-9-]+/[A-Za-z0-9_.-]+/releases/download/[A-Za-z0-9_+./%~-]+/[A-Za-z0-9_+.~%()-]+[.]zip",url,re.I)
            and not any(p in (".","..") for p in url.split("/"))
            and not re.search(r"%(?![0-9A-Fa-f]{2})|%(?:0[0-9a-f]|1[0-9a-f]|7f|5c|2e)",url,re.I))


def archive_url(row):
    options=[a for a in assets(row) if 0<a.get("size",0)<=1024**3 and compatible_zip(a.get("browser_download_url"))]
    if len(options) == 1:
        return options[0]["browser_download_url"]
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


def clear_pending(state, key):
    state.get("deferred", {}).pop(key, None)
    state.get("notifications", {}).get(key, {}).pop("reminder", None)


def remember(state, now, line, key=None):
    # Keep two-field history rows for older readers. Keep source IDs in parallel.
    history = state.get("history", [])
    keys = state.get("history_sources", [])
    if len(keys) != len(history):
        keys = [None] * len(history)
    state["history_sources"] = (keys + [key])[-80:]
    state["history"] = (history + [[now, line]])[-80:]


def quiet_hours(start, end, now):
    hour = datetime.fromtimestamp(now, PARIS).hour
    return start <= hour < end if start <= end else hour >= start or hour < end


def schedule_notifications(state, source, now, send):
    key = source.lower()
    rule = state.get("notifications", {}).get(key, {})
    quiet = quiet_hours(rule.get("start",0),rule.get("end",0),now)
    queue = state.get("deferred", {}).get(key, [])
    if not rule.get("muted") and not quiet:
        while queue:
            send(*queue[0])
            queue.pop(0)
        reminder = rule.get("reminder")
        if reminder and now >= reminder[0]:
            send("Rappel de mise à jour", "Version " + reminder[1], reminder[2])
            rule.pop("reminder")

    def deliver(*args):
        if rule.get("muted"):
            return
        if quiet:
            waiting = state.setdefault("deferred", {}).setdefault(key, [])
            if list(args) not in waiting:
                waiting.append(list(args))
                del waiting[:-20]
        else:
            send(*args)
    return deliver


def notification_edit(state, key, kind, now):
    rule = state.setdefault("notifications", {}).setdefault(key, {})
    latest = state.get("sources", {}).get(key, {}).get("latest", {})
    action, _, value = kind.partition(":")
    if action=="prefs2":
        muted, start, end, *priority = map(int,value.split(","))
        if not 0<=start<24 or not 0<=end<24:
            return False
        rule.update(muted=bool(muted), start=start, end=end)
        if priority:
            rule["priority"] = priority[0]
        if len(priority)>1:rule["translate"]=bool(priority[1])
        if muted:
            state.get("deferred", {}).pop(key,None)
    elif latest.get("tag") and hashlib.sha256(latest["tag"].encode()).hexdigest() == value:
        if action=="ignore2":
            rule["ignore"] = latest["tag"]
            if rule.get("reminder",[None,None])[1]==latest["tag"]:
                rule.pop("reminder",None)
            waiting=state.get("deferred",{}).get(key,[])
            if latest.get("url"):
                waiting[:]=[item for item in waiting if len(item)<3 or item[2]!=latest["url"]]
        elif action=="undo2":
            rule.pop("ignore", None)
        elif action=="remind2":
            rule["reminder"] = [now+DAY, latest["tag"], latest.get("url")]
    else:
        return False
    return True


def observe(item, now, failed=False, publications=0):
    if item.get("observed_at")==now:
        return
    item["observed_at"]=now
    day=datetime.fromtimestamp(now,timezone.utc).date().isoformat()
    days=item.setdefault("days",{})
    counters=days.setdefault(day,[0,0,0])
    counters[0]+=1
    counters[1]+=int(failed)
    counters[2]+=publications
    for old in sorted(days)[:-90]:del days[old]


def scan(state, source, name, rows, now, send, legacy=None):
    """First sight seeds a source. Persist each successful delivery independently."""
    entries = state.setdefault("sources", {})
    key = source.lower()
    fresh = key not in entries
    item = entries.setdefault(key, {"versions": {}, "start": now, "failures": 0})
    versions = item["versions"]
    complete = len(rows) < 100
    _, stars = combined(os.environ.get("WATCH_LIST", ""), state)
    favorite = key in stars
    send = schedule_notifications(state,source,now,send)
    if item["failures"] >= 3:
        send("Suivi rétabli", name + " est de nouveau accessible.")
    item["failures"] = 0
    rows = sorted((r for r in rows if not r["draft"] and r.get("published_at")),
                  key=lambda r: (r["published_at"], r["id"]))
    item["latest"] = {"checked": now}
    published_count=0
    if rows:
        latest = rows[-1]
        item["latest"]["archives"]=[[a.get("browser_download_url"),a["size"]] for a in assets(latest)
                                     if a["name"].lower().endswith(".zip")][:32]
        item["latest"].update(tag=latest["tag_name"][:100], published=latest["published_at"],
                              beta=bool(latest["prerelease"]), archive=archive_url(latest),
                              url=latest.get("html_url"), summary=details(latest)[0][:650])
    missing = item.setdefault("missing", {})
    visible = {str(r["id"]) for r in rows}
    previous = set(item.get("visible", []))
    for rid in sorted((previous | set(missing)) - visible):
        if rid not in versions:
            missing.pop(rid, None)
            continue
        if not complete:
            missing.pop(rid, None)
            continue
        if missing.get(rid, 0) >= 2:
            tag = versions[rid]["tag"]
            send(name, f"Version retirée ou devenue privée · {tag}", None, None, 4 if favorite else 3)
            remember(state, now, f"{name} · Version retirée · {tag}", key)
            versions[rid]["withdrawn"] = True
            del missing[rid]
        else:
            missing[rid] = missing.get(rid, 0) + 1
    item["visible"] = sorted(visible)
    for rid in visible:
        missing.pop(rid, None)
    last = item.get("last")
    if not last and versions:
        last = max(versions.values(), key=lambda v: v["published"])["tag"]
    if fresh and legacy:
        item["start"] = legacy["start"]
    for row in rows:
        rid = str(row["id"])
        old = versions.get(rid)
        current = snapshot(row)
        event = "Version rétablie" if old and old.get("withdrawn") else identify(row, old, current)
        when = int(datetime.fromisoformat(row["published_at"].replace("Z", "+00:00")).timestamp())
        baseline = (fresh and not legacy) or (old is None and when < item["start"])
        if fresh and legacy and rid in legacy["seen"]:
            baseline = True
        ignored = state.get("notifications", {}).get(key, {}).get("ignore")==current["tag"]
        if not baseline and old is None:
            published_count+=1
        if event and not baseline and not ignored:
            before, after = old["tag"] if old else last, current["tag"]
            transition = f"{before} → {after}" if before and before != after else after
            rule=state.get("notifications",{}).get(key,{})
            summary, crash = details(row,rule.get("translate",True) and not rule.get("muted"))
            if event == "Fichiers mis à jour":
                summary, crash = "Les pièces jointes de cette version ont changé.", False
            files = assets(row)
            zip_link = archive_url(row)
            line = f"{name} · {event} · {transition}"
            published = datetime.fromtimestamp(when, PARIS).strftime("%d/%m/%Y à %H:%M")
            priority = state.get("notifications", {}).get(key, {}).get("priority")
            send(name,notes.message(row,event,transition,published,summary,zip_link),row["html_url"],
                 zip_link, priority or (4 if favorite or (crash and not stars) else 3))
            remember(state, now, line, key)
        versions[rid] = current
        if old is None and (not baseline or fresh):
            last = current["tag"]
            item["last"] = last
        elif old and old["tag"] == last:
            last = current["tag"]
            item["last"] = last
    observe(item,now,publications=published_count)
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
    damaged=False
    if cached is not None and not verify:
        try:
            if cached.startswith(b"{"):
                legacy=json.loads(cached)
                if not legacy or not all(re.fullmatch("[a-f0-9]{64}",key) and isinstance(v,dict)
                                         and "start" in v and "seen" in v for key,v in legacy.items()):
                    raise ValueError()
                old=legacy
            else:
                checkpoint=json.loads(cipher.decrypt(cached))
                if checkpoint.get("schema")!=2 or not isinstance(checkpoint.get("sources"),dict):
                    raise ValueError()
                print("Encrypted checkpoint restored.")
                return checkpoint, {}, False
        except (InvalidToken,ValueError,TypeError,AttributeError):
            damaged=True
            print("::warning::Checkpoint unreadable. Checking encrypted backup.")
    info = get(f"{repo}/actions/artifacts?name={BACKUP}&per_page=30")
    choices = [a for a in info["artifacts"] if not a["expired"] and a["name"] == BACKUP]
    if choices:
        latest = max(choices, key=lambda a: a["id"])
        blob = get(f"{repo}/actions/artifacts/{latest['id']}/zip", binary=True)
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            if archive.getinfo(FILE.name).file_size > 3_000_000:
                raise ValueError()
            data = json.loads(cipher.decrypt(archive.read(FILE.name)))
            if data.get("schema")!=2 or not isinstance(data.get("sources"),dict):
                raise ValueError("Invalid backup")
            print("Encrypted backup verified.")
            return data, {}, True
    if verify or damaged:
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
    history = state.get("history", [])
    if daily:
        excluded = set(state.get("removed", []))
        for key, rule in state.get("notifications", {}).items():
            if rule.get("muted") or quiet_hours(rule.get("start",0),rule.get("end",0),now):
                excluded.add(key)
        if excluded:
            keys = state.get("history_sources", [])
            # A legacy alias cannot be reliably mapped. Fail closed for the digest.
            history = [row for row,key in zip(history,keys) if key and key not in excluded] if len(history)==len(keys) else []
    for stamp, title in reversed(history):
        if not daily or stamp > state.get("digest_at", now - DAY):
            lines.append(datetime.fromtimestamp(stamp, PARIS).strftime("%d/%m %H:%M") + " · " + title)
    if lines or not daily:
        from collections import Counter
        counts = Counter(title.split(" · ")[0] for stamp, title in history if stamp >= now - 7 * DAY)
        top = " · ".join(f"{k[:32]} ({v})" for k, v in counts.most_common(3))
        text = ("Activité sur 7 jours · " + top + "\n" if top else "") + "\n".join(lines[:20])
        if len(text)>895:
            text=text[:840].rsplit("\n",1)[0]+"\n… Suite dans l’historique du PC."
        push((f"Récapitulatif · {len(lines)} événement(s)" if daily else "Historique"), text or "Aucune mise à jour enregistrée.")
    if daily:
        state["digest_at"] = now


def monitoring_runs(runs):
    # Older workflows did not give each mode a distinct title.
    return [r for r in runs if r.get("display_title") in (None,"Release Tracker","Release Tracker / Check")]


def check_gap(state, now, repo):
    try:
        runs = monitoring_runs(get(repo + "/actions/workflows/tracker.yml/runs?branch=main&status=success&per_page=30")["workflow_runs"])
        if not runs:
            return
        last = max(int(datetime.fromisoformat(r["updated_at"].replace("Z", "+00:00")).timestamp()) for r in runs)
        if now - last >= 2700 and last > state.get("gap", 0):
            push("Suivi rétabli", f"Intervalle de {(now-last)//60} min depuis le dernier succès. Contrôle terminé.")
            state["gap"] = now
    except Exception:
        print("::warning::Could not verify previous run.")


def run():
    env = os.environ
    sources, favorites = watch_list(env["WATCH_LIST"])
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
    if mode == "Test":
        active,_=combined(env["WATCH_LIST"],state)
        reachable=0
        for source in active:
            try:reachable+=int(isinstance(get(source+"/releases?per_page=100"),list))
            except Exception:continue
        push("[Simulation] [TEST V6.5] Release Tracker",f"Test d’accès · {reachable}/{len(active)} dépôts accessibles.")
        if reachable!=len(active):raise SystemExit("Some sources unavailable during test.")
        return
    if mode!="Check":raise ValueError("Unknown mode")
    errors=0
    before = json.dumps(state, sort_keys=True)
    if mode == "Check" and env.get("ACCEPT_ADDITIONS") == "true":
        state.pop("add_notices", None)
        try:
            apply_additions(state, env["WATCH_LIST"], topic, now)
        except Exception:
            errors += 1
            print("::warning::Could not process additions. Regular checks continue.")
    sources, favorites = combined(env["WATCH_LIST"], state)
    inactive = (set(state.get("notifications", {})) | set(state.get("deferred", {}))) - {s.lower() for s in sources}
    for key in inactive:
        clear_pending(state, key)
    total = available = empty = 0
    for i, source in enumerate(sources, 1):
        name = names.get(source.lower()) or source.split("/")[1]
        try:
            rows = get(source + "/releases?per_page=100")
            if not isinstance(rows, list):
                raise ValueError()
        except Exception:
            errors += 1
            print(f"::warning::Source {i} unavailable.")
            try:
                unavailable(state, source, name, schedule_notifications(state,source,now,push))
                observe(state["sources"][source.lower()],now,failed=True)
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
    print(f"Accessible sources: {available}/{len(sources)}. Without releases: {empty}. Favorites: {len(favorites)}.")
    if old:
        print(f"Migrated checkpoints: {total}.")
    try:
        if not errors and available == len(sources):
            confirm_schedule(state, available, repo)
            if mode == "Check" and env.get("GITHUB_RUN_ID"):
                check_gap(state, now, repo)
        if (env.get("DAILY_DIGEST") or "true").lower() == "true":
            local = datetime.fromtimestamp(now, PARIS)
            prev = datetime.fromtimestamp(state.get("digest_at", 0), PARIS)
            if local.hour >= 20 and local.date() > prev.date():
                report(state, now, True)
    except Exception:
        errors += 1
        print("::warning::Optional notification failed.")
    if mode == "Check" and env.get("ACCEPT_ADDITIONS") == "true":
        try:
            publish_list(env["WATCH_LIST"], state, topic, now)
            publish_list(env["WATCH_LIST"], state, topic, now, dashboard=True)
        except Exception:
            errors += 1
            print("::warning::Desktop list sync delayed. Will retry.")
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
