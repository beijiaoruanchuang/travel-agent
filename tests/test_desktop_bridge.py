import json
import threading
import unittest
from unittest.mock import patch
from routes.outing_replay import demo_session
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from routes.desktop_bridge import Handler


class DesktopBridge(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:%d" % self.server.server_port

    def tearDown(self):
        self.server.shutdown()
        self.thread.join(timeout=2)
        self.server.server_close()

    def test_health_is_local_and_read_only(self):
        with urlopen(self.base + "/health", timeout=2) as response:
            body = json.load(response)
        self.assertEqual(body["service"], "c-route-bridge")
        self.assertTrue(body["ok"])

    def test_map_assets(self):
        for path in ("/map", "/map.css", "/map.js", "/art.js"):
            with urlopen(self.base + path, timeout=3) as response:
                self.assertGreater(len(response.read()), 200)

    def test_map_drag_updates_and_undo(self):
        def post(action, **payload):
            body = dict(owner="map", tripId="test", **payload)
            req = Request(self.base + "/api/route/" + action, data=json.dumps(body).encode())
            with urlopen(req, timeout=4) as r:
                return json.load(r)["data"]

        with patch("routes.desktop_bridge.create_session", return_value=demo_session()):
            old = post("preview")
        req = dict(order=["museum", "books"], revision=0, operationId="drag")
        changed = post("edit", **req)
        self.assertEqual(changed, post("edit", **req))
        self.assertTrue(changed["canUndo"])
        self.assertEqual(changed["suggestion"]["map"]["markers"][1]["stopId"], "museum")
        with self.assertRaises(HTTPError):
            post("edit", order=["books","books"], revision=1, operationId="invalid")
        restored = post("edit", text="撤销", revision=1, operationId="undo")
        self.assertEqual(old["suggestion"]["names"], restored["suggestion"]["names"])
        self.assertFalse(restored["canUndo"])

    def test_morning_and_noon(self):
        from routes.outing_intent import timing
        from routes.providers import instant
        start, end = timing(dict(start="09:00", deadline="12:00", clock24=True, day="明天"),
                            instant("2026-12-27T14:00+08:00"))
        self.assertEqual((start.hour, end.hour), (9, 12))

    def test_invalid_scope_does_not_create_session(self):
        request = Request(self.base + "/api/route/preview", data=b"{}",
                          headers={"Content-Type": "application/json"}, method="POST")
        with self.assertRaises(HTTPError) as raised:
            urlopen(request, timeout=2)
        self.assertEqual(raised.exception.code, 400)
        self.assertIn("INVALID_SCOPE", raised.exception.read().decode("utf-8"))

    def test_unknown_endpoint(self):
        request = Request(self.base + "/api/route/unknown", data=b"{}", method="POST")
        with self.assertRaises(HTTPError) as raised:
            urlopen(request, timeout=2)
        self.assertEqual(raised.exception.code, 404)
