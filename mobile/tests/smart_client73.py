"""Vrai client isolé. Le seul transport est le canal standard avec le test Node."""
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
from unittest.mock import patch
from zipfile import ZipFile

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))


def no_network(event, data):
    if event in {"socket.connect", "socket.getaddrinfo", "os.startfile", "os.system", "subprocess.Popen"}:
        raise AssertionError("Effet externe interdit")


sys.addaudithook(no_network)
import windows
import unified71
import modservice72 as mods


def exchange(**body):
    print(json.dumps(body), flush=True)
    return json.loads(input())


repo = "demo/atelier"
module = b"contenu synthetique sans code"
archive = io.BytesIO()
with ZipFile(archive, "w") as z:
    z.writestr("plugins/module.asi", module)
raw = archive.getvalue()
assets = [
    dict(id=102, name="atelier-v2-source.zip", size=125),
    dict(id=103, name="atelier-v2.zip", size=len(raw), digest="sha256:" + hashlib.sha256(raw).hexdigest()),
]


class Pipes:
    def open(self, request, timeout):
        url = request.full_url
        if url == "https://relay.invalid/api/pc":
            result = exchange(body=json.loads(request.data), auth=request.get_header("Authorization"))
        elif url == "https://api.github.com/repos/" + repo:
            result = dict(id=300, private=False, disabled=False, full_name=repo,
                          visibility="public", html_url="https://github.com/" + repo)
        elif url == "https://api.github.com/repos/" + repo + "/releases/12":
            result = dict(id=12, tag_name="v2", assets=assets, draft=False)
        elif url == "https://github.com/" + repo + "/releases/download/v2/atelier-v2.zip":
            result = None
        else:
            raise AssertionError("URL inattendue")
        stream = io.BytesIO(json.dumps(result).encode() if result is not None else raw)
        stream.status = 200
        stream.geturl = lambda: url
        return stream


def run():
    settings = exchange(assets=assets)
    api = windows.Transport("https://relay.invalid", settings["key"])
    # La racine de jeu synthétique doit rester distincte du dossier applicatif.
    folder = BASE.parent / ".local"
    folder.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        home = Path(temp)
        game = home / "Laboratoire-1.0"
        game.mkdir()
        agent = windows.Agent(home / "client", api, [], settings={"trusted71":settings["trusted"]})
        client = unified71.Client(agent, threading.Event())
        service = mods.service(client)
        try:
            service.set_root(game)
            for _ in range(8):
                agent.poll()
                for worker in agent.workers.values():
                    worker.join(timeout=3)
                    assert not worker.is_alive()
                client.review()
                if (game / "bin/plugins/module.asi").is_file():
                    break
            row = client.load()["repos"][0]
            assert len(agent.jobs) == 1, (row.get("approved"), row.get("repoType"),
                bool(agent.trusted_smart), len(service.views), len(client.load()["commands"]))
            job = next(iter(agent.jobs.values()))
            assert job["command"]["publicId"] == 300
            assert job["command"]["install72"]["smartInstall"] is True
            assert job["state"] == "done" and job["verified"] and job["extracted"]
            assert mods.local72.verified_payload(job)
            assert (agent.folder(job)/"plugins/module.asi").read_bytes()==module
            status = client.load()["repos"][0]
            assert status.get("verifiedTag") == "v2", status.get("installState", {}).get("reason")
            assert (game / "bin/plugins/module.asi").read_bytes() == module
            agent.poll()
            client.review()
            assert not service.queue
            assert len(agent.jobs) == 1
        finally:
            agent.db.close()


doc = dict(releaseId=12, complete=True, wikiComplete=True, release="New module.",
           files=[a["name"] for a in assets], published={a["name"]:[a["id"],a["size"]] for a in assets},
           docs={"README.md":"Copy the plugin into bin/plugins."})
if os.name != "nt":
    windows.protect = lambda data, *args: data
with patch.object(windows,"build_opener",return_value=Pipes()), \
     patch.object(mods.guide,"fetch",return_value=doc), \
     patch.object(mods.local72,"detect_roots",return_value=[]), \
     patch.object(mods.engine,"game_running",return_value=False):
    run()
