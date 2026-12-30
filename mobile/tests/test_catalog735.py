"""Catalogue, autorisation et reprise, sans aucun compte ni réseau."""
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import windows
import unified71


class Catalogue(unittest.TestCase):
    def test_limit_contract(self):
        source=Path(windows.__file__).with_name("public").joinpath("versions.js").read_text("utf8")
        self.assertEqual(int(re.search(r"MAX_ACTIVE=(\d+)",source)[1]),windows.MAX_ACTIVE)
        self.assertEqual(windows.MAX_TOTAL,400)
        self.assertEqual(windows.MAX_ACTIVE,100)

    def test_restart_discovery_and_revocation(self):
        for size in (20,21,30,50,100):
            with self.subTest(size=size),tempfile.TemporaryDirectory() as folder:
                api=Mock()
                api.public_id.side_effect=lambda name:int(name.split("test")[-1])+1
                mark="f"*64
                rows=[dict(repo="demo/test"+str(i),active=True,star=True,addedBy=mark,pending=[]) for i in range(size)]
                data=dict(sources=rows,paired=[mark])
                api.send.return_value=data
                # Une ancienne autorisation suspendue n'occupe pas de place active.
                retired=dict(repo="demo/ancien",active=False,star=False,pending=[])
                rows.append(retired)
                for restart in range(2):
                    a=windows.Agent(Path(folder),api,[dict(repo=retired["repo"])],settings={"trusted71":mark})
                    try:
                        a.poll()
                        for _ in range(26):
                            if not a.pending_trust:break
                            a.poll()
                        self.assertEqual(len(a.automatic),size)
                        self.assertEqual(a.automatic[rows[size-1]["repo"]],(mark,size))
                        self.assertEqual(api.public_id.call_count,size)
                        a.poll()
                        self.assertEqual(len(api.send.call_args.kwargs["sources"]),size+1)
                        if restart:
                            a.reconcile_sources(dict(data,paired=[]))
                            self.assertFalse(a.automatic)
                            self.assertEqual(a.db.execute("SELECT COUNT(*) FROM public_pins735").fetchone()[0],0)
                    finally:a.db.close()

    def test_errors_are_explicit_and_never_reflect_arbitrary_text(self):
        api=windows.Transport("https://example.invalid","")
        for code,message,expected in [(422,windows.ACTIVE_LIMIT,windows.ACTIVE_LIMIT),
                (404,"Dépôt introuvable ou privé.","Dépôt introuvable ou privé."),
                (429,"Quota GitHub atteint.","Quota GitHub atteint."),
                (503,"texte confidentiel","Relais Cloudflare indisponible."),
                (400,["texte confidentiel"],"Erreur de synchronisation.")]:
            payload=json.dumps({"error":message}).encode()
            error=HTTPError("https://example.invalid",code,"",{},io.BytesIO(payload))
            with patch.object(windows,"build_opener") as build,self.assertRaises(HTTPError) as ctx:
                build.return_value.open.side_effect=error
                api.send(op="desktop")
            self.assertEqual(windows.error_message(ctx.exception),expected)
            self.assertTrue(error.closed)
        self.assertEqual(windows.error_message(URLError("détail confidentiel")),"Connexion Internet indisponible.")

    def test_capacity_rejection_does_not_block_the_next_offline_edit(self):
        client=Mock()
        client.pending=[dict(kind="change",target="r1"),dict(kind="change",target="r2")]
        client.store.side_effect=lambda queue:setattr(client,"pending",queue)
        client.api.send.side_effect=[HTTPError("",422,"",{},io.BytesIO()),None]
        with self.assertRaises(HTTPError):unified71.Client.flush(client)
        self.assertEqual(len(client.pending),1)
        unified71.Client.flush(client)
        self.assertFalse(client.pending)
