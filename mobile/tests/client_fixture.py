"""Recette en boucle locale. Le transport factice ne peut joindre aucun serveur distant."""
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import threading
import time
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import windows

with io.BytesIO() as buf:
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        z.writestr("paquet/test.txt", "Essai de transfert")
        z.writestr("paquet/docs/sample.dat", b"v" * 2097152)
    raw = buf.getvalue()


class File(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        for i in range(0, len(raw), 65536):
            self.wfile.write(raw[i:i + 65536])
            time.sleep(.045)


class TestTransport(windows.Transport):
    def __init__(self, origin, credential):
        assert re.fullmatch(r"http://127\.0\.0\.1:\d+", origin)
        self.origin, self.credential = origin, credential

    def resolve(self, c):
        return "http://127.0.0.1:" + str(server.server_port), "sha256:" + hashlib.sha256(raw).hexdigest()

    def stream(self, url):
        return windows.build_opener(windows.NoRedirect()).open(url, timeout=5)


info = json.loads(input())
if sys.platform == "win32":
    data = b"fictive-session"
    assert windows.protect(windows.protect(data), True) == data
    with tempfile.TemporaryDirectory() as temporary:
        import contextlib
        windows.ROOT = Path(temporary)
        with contextlib.redirect_stdout(io.StringIO()):
            windows.setup("https://test.invalid")
        encrypted = (windows.ROOT / "identity.bin").read_bytes()
        restored = json.loads(windows.protect(encrypted, True))
        assert restored["credential"].encode() not in encrypted and len(restored["credential"]) == 43
        assert len(restored["vapid"]["publicKey"]) == 87
        assert (windows.ROOT / "sources.json").read_text().strip() == "[]"
with ThreadingHTTPServer(("127.0.0.1", 0), File) as server, tempfile.TemporaryDirectory() as work:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    api = TestTransport(**info)
    agent = windows.Agent(Path(work), api, [{"repo": "demo/atlas", "star": True}])
    print(len(raw), flush=True)
    for i in range(230):
        agent.poll()
        if agent.jobs and next(iter(agent.jobs.values()))["state"] == "done":
            agent.poll()
            job = next(iter(agent.jobs.values()))
            assert (agent.folder(job) / "paquet" / "docs" / "sample.dat").stat().st_size == 2097152
            assert not list(Path(work).rglob("*.zip"))
            assert agent.accept(job["command"])
            assert len(agent.jobs) == 1
            agent.db.close()
            other = windows.Agent(Path(work), api, [{"repo": "demo/atlas"}])
            assert other.accept(job["command"])
            assert len(other.jobs) == 1 and other.valid_folder(job)
            other.db.close()
            break
        if i == 229:
            raise TimeoutError("Aucun transfert terminé")
        time.sleep(.05)
    server.shutdown()
