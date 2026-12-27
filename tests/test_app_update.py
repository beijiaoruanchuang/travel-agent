import json
import socket
import tempfile
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from routes import app_update, desktop_bridge


class Remote(desktop_bridge.Handler):
    """Behaves as if the request came from another device."""

    def _local(self):
        return False


class AppUpdate(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder = self.root / "update"
        patcher = patch.object(app_update, "FOLDER", self.folder)
        patcher.start()
        self.addCleanup(patcher.stop)

    def build(self, code):
        (self.root / "app.apk").write_bytes(b"apk%d" % code)
        (self.root / "output-metadata.json").write_text(
            json.dumps({"elements": [{"versionCode": code, "versionName": "0.%d" % code}]}))
        return self.root / "app.apk"

    def serve(self, handler):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}"

    def test_publish_requires_newer_version(self):
        app_update.publish(self.build(2), "first", self.folder)
        with self.assertRaises(ValueError):
            app_update.publish(self.build(2), "again", self.folder)
        app_update.publish(self.build(3), "next", self.folder)
        self.assertEqual(app_update.latest(self.folder)["versionCode"], 3)

    def test_remote_gets_update_only(self):
        app_update.publish(self.build(2), "说明", self.folder)
        base = self.serve(Remote)
        with urlopen(base + "/api/update/latest", timeout=10) as response:
            meta = json.load(response)["data"]
        with urlopen(base + "/api/update/apk", timeout=10) as response:
            self.assertEqual(len(response.read()), meta["size"])
        for request in (base + "/health", base + "/map",
                        Request(base + "/api/app/memory/state", data=b"{}")):
            with self.assertRaises(HTTPError) as caught:
                urlopen(request, timeout=10)
            self.assertEqual(caught.exception.code, 403)

    def test_discovery_reply(self):
        stop = Event()
        worker = Thread(target=app_update.answer_discovery, args=(8787, stop), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(stop.set)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
            client.settimeout(0.5)
            for _ in range(10):
                client.sendto(app_update.QUESTION, ("127.0.0.1", app_update.DISCOVERY_PORT))
                try:
                    self.assertEqual(client.recvfrom(64)[0], b"TUSHIJI_UPDATE 8787")
                    return
                except OSError:
                    continue
        self.fail("no discovery reply")


if __name__ == "__main__":
    unittest.main()
