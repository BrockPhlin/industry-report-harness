"""The classroom replay must work in a fresh install without a model account."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from report_app.server import make_server
from report_app.service import Service
from report_app.store import Store


class PriceSampleTests(unittest.TestCase):
    def test_read_only_replay_and_downloads_match_confirmed_scope(self):
        with TemporaryDirectory() as tmp, make_server(Service(Store(Path(tmp) / "empty.db"), {}), port=0) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}/api"

                def get(route):
                    with urlopen(base + route, timeout=5) as response:
                        return response.read()

                sample = "/samples/module-prices"
                row = json.loads(get(sample))
                scope = json.loads(get(sample + "/scope"))
                self.assertTrue(row["archived"] and row["approved"])
                self.assertEqual(row["mode"], "live")
                self.assertEqual(row["question"], scope.pop("question"))
                self.assertEqual({key: row["spec"][key] for key in scope}, scope)
                md = get(sample + "/markdown")
                bundle = json.loads(get(sample + "/evidence.json"))
                self.assertEqual(md.decode(), row["markdown"])
                self.assertEqual(sha256(md).hexdigest(), bundle["markdown_sha256"])
                self.assertEqual(row["evidence"], bundle["evidence"])
                self.assertTrue(get(sample + "/pdf").startswith(b"%PDF-"))
                self.assertEqual(json.loads(get("/research")), [])
                with self.assertRaises(HTTPError) as rejected:
                    urlopen(Request(base + sample + "/write", data=b"{}"), timeout=5)
                self.assertEqual(rejected.exception.code, 404)
            finally:
                server.shutdown()
                thread.join()
