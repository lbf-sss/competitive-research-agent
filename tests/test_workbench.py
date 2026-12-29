"""Regression coverage for the workbench and keyless replay."""
import json
from pathlib import Path
import tempfile
from threading import Thread
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from serve import Handler, ThreadingHTTPServer, Workbench


class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.app = Workbench(root / "runs", root / "missing.key")
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        host = f"127.0.0.1:{server.server_port}"
        self.base = "http://" + host
        server.hosts = {host}
        server.origins = {self.base}
        server.app = self.app
        self.addCleanup(server.server_close)
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(server.shutdown)

    def get(self, path):
        with urlopen(self.base + path, timeout=5) as response:
            return json.load(response)

    def post(self, body, origin):
        request = Request(
            self.base + "/api/runs", json.dumps(body).encode(),
            {"Content-Type": "application/json", "Origin": origin},
        )
        with urlopen(request, timeout=5) as response:
            return json.load(response)

    def test_keyless_workbench_replay(self):
        seed = self.get("/api/runs/baseline")["audit"]
        job = self.post({"previous": "baseline", "sources": list(seed["source_records"].values())}, self.base)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            status = self.get("/api/jobs/" + job["id"])["state"]
            if status != "running":
                break
            time.sleep(0.1)
        self.assertEqual(status, "complete")
        output = self.get("/api/runs/" + job["id"])["audit"]
        self.assertEqual(output["validated"], seed["validated"])
        self.assertEqual(output["usage"], [])
        self.assertEqual(len(output["refresh"]["reuse"]), 23)

    def test_untrusted_origin_cannot_start_a_run(self):
        with self.assertRaises(HTTPError) as error:
            self.post({}, "https://example.com")
        self.assertEqual(error.exception.code, 403)

    def test_required_shop_evidence_cannot_be_removed(self):
        seed = self.get("/api/runs/baseline")["audit"]["source_records"]
        rows = [row for key, row in seed.items() if key != "S12"]
        with self.assertRaises(HTTPError) as error:
            self.post({"previous": "baseline", "sources": rows}, self.base)
        self.assertEqual(error.exception.code, 400)
