"""Réception d'une archive V7 dans un fichier neuf, reprise par plage et contrôle final obligatoire."""
from http.client import IncompleteRead
import os
import time
from urllib.error import HTTPError, URLError


def receive(api, url, reference, total, path, tick, progress, remember, throttle=None):
    # Le descripteur reste ouvert pendant les reprises. Ne jamais rouvrir ni tronquer un fichier tiers.
    received = 0
    with path.open("xb") as file:
        remember(path)
        since, last = time.monotonic(), 0
        for attempt in range(3):
            tick()
            try:
                stream = api.stream(url, received) if received else api.stream(url)
                with stream:
                    if received:
                        expected = f"bytes {received}-{total-1}/{total}"
                        if stream.status != 206 or stream.headers.get("Content-Range") != expected:
                            raise ValueError("Reprise non confirmée")
                    elif stream.status != 200:
                        raise ValueError("Réponse incomplète")
                    while received < total:
                        tick()
                        block = stream.read(min(131072, total-received+1))
                        if not block:
                            raise IncompleteRead(b"")
                        if received + len(block) > total:
                            raise ValueError("Archive trop grande")
                        if throttle:throttle(len(block))
                        file.write(block)
                        received += len(block)
                        elapsed = time.monotonic()-since
                        if elapsed >= .4:
                            progress(received, (received-last)/elapsed)
                            since, last = time.monotonic(), received
                    if stream.read(1):
                        raise ValueError("Taille inattendue")
                file.flush()
                os.fsync(file.fileno())
                return received
            except HTTPError:
                # Ne pas réessayer un refus, y compris les limites de requêtes.
                raise
            except (IncompleteRead, ConnectionError, URLError, TimeoutError):
                if attempt == 2 or received == total or (received and not reference):
                    raise
                progress(received, 0)
                for _ in range(10 * (attempt+1)):
                    tick()
                    time.sleep(.1)
                since, last = time.monotonic(), received
