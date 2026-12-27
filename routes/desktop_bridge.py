"""Local desktop bridge for the Android preview.

This is a development-only adapter. It keeps sessions in memory, never stores
keys, and only returns routes produced by the existing C planner. The Android
emulator reaches the host through 10.0.2.2.
"""
import argparse
import json
import os
import threading
from pathlib import Path
from http.client import HTTPSConnection, HTTPException
from urllib.parse import parse_qs, urlsplit, urlencode
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import app_update
from .app_api import AppHost
from .beijing_places import nearby
from .outing_chat import OutingSession
from .providers import natural
from .transit import BeijingModes


SESSIONS = {}
LOCK = threading.RLock()
APP = None


def app_host():
    global APP
    with LOCK:
        if APP is None:
            APP = AppHost()
        return APP


def _intent(data):
    fields = ("day", "start", "deadline", "origin", "destination", "prefer")
    if not all(isinstance(data.get(k), str) and data[k].strip() for k in fields):
        raise ValueError("INVALID_INTENT")
    intent = {k: data[k].strip() for k in fields}
    for kind in ("bookstore", "cafe", "park", "museum", "gallery", "tea"):
        value = data.get(kind, "none")
        if value not in ("must", "wish", "avoid", "none"):
            raise ValueError("INVALID_INTENT")
        intent[kind] = value
    if intent["prefer"] not in ("none", "less_walk", "few_transfers", "fast"):
        raise ValueError("INVALID_INTENT")
    intent["clock24"] = True
    return intent


def create_session(data):
    # A background bridge must never prompt for a secret on stdin.
    token = os.environ.get("AMAP_WEB_KEY", "")
    if not token.strip():
        raise ValueError("MISSING_AMAP_WEB_KEY")
    intent = _intent(data)
    discovery = nearby(intent, token.strip())
    if "reason" in discovery:
        raise ValueError(discovery.get("reason", "PLACE_DISCOVERY_FAILED"))
    points = dict(discovery["anchors"])
    for group in ("items", "reserves"):
        points.update({key_: row["point"] for key_, row in discovery[group].items()})
    session = OutingSession(discovery, intent, BeijingModes(points, token.strip(), limit=32))
    return session


def _key(data):
    owner, trip = data.get("owner"), data.get("tripId")
    if not all(isinstance(v, str) and v.strip() for v in (owner, trip)):
        raise ValueError("INVALID_SCOPE")
    return owner, trip


class Handler(BaseHTTPRequestHandler):
    server_version = "TushijiCBridge/1"

    def log_message(self, *_):
        return

    def _write(self, status, payload):
        raw = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _local(self):
        return self.client_address[0] in ("127.0.0.1", "::1")

    def _update(self):
        meta = app_update.latest(app_update.FOLDER)
        if meta is None:
            return self._write(404, {"ok": False, "error": "NO_UPDATE_PUBLISHED"})
        if self.path == "/api/update/latest":
            return self._write(200, {"ok": True, "data": meta})
        self._asset((app_update.FOLDER / "app.apk").read_bytes(), "application/vnd.android.package-archive")

    def do_OPTIONS(self):
        if not self._local():
            return self.send_error(403)
        self.send_response(204)
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.end_headers()

    def _asset(self, raw, kind):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _basemap(self, query):
        token = os.getenv("AMAP_WEB_KEY", "").strip()
        if not token:
            return self.send_error(503)
        conn = HTTPSConnection("restapi.amap.com", timeout=6)
        try:
            args = parse_qs(query)
            x, y = float(args["x"][0]), float(args["y"][0])
            z, w, h = (int(args[k][0]) for k in ("z", "w", "h"))
            if not (115 < x < 118 and 39 < y < 42 and 7 <= z <= 17 and 1 <= w <= 1024 and 1 <= h <= 1024):
                raise ValueError
            params = dict(location=f"{x:.6f},{y:.6f}", zoom=z, size=f"{w}*{h}", key=token)
            conn.request("GET", "/v3/staticmap?" + urlencode(params))
            res = conn.getresponse()
            kind = res.getheader("Content-Type", "").split(";")[0]
            if res.status != 200 or kind not in ("image/png", "image/jpeg"):
                return self.send_error(502)
            self._asset(res.read(5000000), kind)
        except (ValueError, KeyError, IndexError):
            self.send_error(400)
        except (HTTPException, OSError):
            self.send_error(502)
        finally:
            conn.close()

    def do_GET(self):
        if self.path in ("/api/update/latest", "/api/update/apk"):
            return self._update()
        # Everything else is unauthenticated private data: this computer only.
        if not self._local():
            return self.send_error(403)
        url = urlsplit(self.path)
        pages = {"/": ("index.html", "text/html"), "/map": ("index.html", "text/html"),
                 "/art.js": ("art.js", "text/javascript"),
                 "/map.js": ("map.js", "text/javascript"), "/map.css": ("map.css", "text/css")}
        if url.path in pages:
            name, kind = pages[url.path]
            return self._asset((Path(__file__).parent / "map_ui" / name).read_bytes(), kind+"; charset=utf-8")
        if url.path == "/api/route/basemap":
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                return self.send_error(403)
            return self._basemap(url.query)
        if self.path == "/health":
            self._write(200, {"ok": True, "service": "c-route-bridge", "sessions": len(SESSIONS)})
            return
        self._write(404, {"ok": False, "error": "NOT_FOUND"})

    def do_POST(self):
        if not self._local():
            return self.send_error(403)
        try:
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                return self.send_error(403)
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 64 * 1024:
                raise ValueError("INVALID_BODY")
            data = json.loads(self.rfile.read(size).decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("INVALID_BODY")
            if self.path.startswith("/api/app/"):
                self._write(*app_host().handle(self.path, data))
                return
            if self.path == "/api/route/preview":
                scope = _key(data)
                with LOCK:
                    session = create_session(data)
                    SESSIONS[scope] = session
                    if len(SESSIONS) > 32:
                        SESSIONS.pop(next(iter(SESSIONS)))
                    result = session.current()
                    result["canUndo"] = False
                self._write(200, {"ok": True, "data": result})
                return
            if self.path == "/api/route/edit":
                scope = _key(data)
                with LOCK:
                    session = SESSIONS.get(scope)
                    if session is None:
                        raise ValueError("SESSION_NOT_FOUND")
                    text = data.get("text", "")
                    result = session.edit(text, natural(data.get("revision")),
                                          data.get("operationId", ""), order=data.get("order"))
                    result["canUndo"] = bool(session.history)
                self._write(200, {"ok": True, "data": result})
                return
            self._write(404, {"ok": False, "error": "NOT_FOUND"})
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
            self._write(400, {"ok": False, "error": str(error)})
        except Exception:
            self._write(503, {"ok": False, "error": "ROUTE_UNAVAILABLE"})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--lan-update", action="store_true",
                        help="also let phones on this network check and download app updates")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        raise SystemExit("invalid port")
    if args.lan_update:
        args.host = "0.0.0.0"
        threading.Thread(target=app_update.answer_discovery, args=(args.port,), daemon=True).start()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"C route bridge listening on http://{args.host}:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
