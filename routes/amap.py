"""Opt-in AMap Web Service v5 walking queries. No persistent cache or location lookup."""
import json
from datetime import datetime, timezone
from http.client import HTTPSConnection, HTTPException
from urllib.parse import urlencode


def _request(params, *, transit=False):
    connection = HTTPSConnection("restapi.amap.com", timeout=5)
    try:
        path = "transit/integrated" if transit else "walking"
        connection.request("GET", "/v5/direction/" + path + "?" + urlencode(params))
        response = connection.getresponse()
        if response.status != 200:
            raise OSError("map request failed")
        return json.loads(response.read(2_000_000))
    finally:
        connection.close()


def _point(point):
    if not point or point.get("crs") != "GCJ-02":
        return None
    lon, lat = point.get("lon"), point.get("lat")
    if not all(type(v) in (int, float) and -limit <= v <= limit
               for v, limit in ((lon, 180), (lat, 90))):
        return None
    return f"{lon:.6f},{lat:.6f}"


def _number(value):
    if type(value) is int and value >= 0:
        return value
    if isinstance(value, str) and value.isascii() and value.isdecimal():
        return int(value)
    raise ValueError("invalid route measurement")


def polylines(steps):
    output = []
    for step in steps if isinstance(steps, list) else []:
        path = step.get("polyline") if isinstance(step, dict) else None
        if isinstance(path, dict):
            path = path.get("polyline") or path.get("value")
        if not isinstance(path, str):
            continue
        try:
            points = [tuple(map(float, pair.split(","))) for pair in path.split(";") if pair]
            if len(points) >= 2 and all(-180 <= x <= 180 and -90 <= y <= 90 for x, y in points):
                output.append(path)
        except ValueError:
            continue
    return output


class AmapWalking:
    source = "amap-walking-v5"

    def __init__(self, points, key, *, geometry=False):
        self.geometry = geometry
        self._points = {k: _point(v) for k, v in points.items()}
        self._key = key

    def add_point(self, pid, point):
        value = _point(point)
        if not value or self._points.get(pid, value) != value:
            raise ValueError("地点坐标无效或已变更。")
        self._points[pid] = value
        return value

    def query(self, start, end, mode, departure):
        # Walking duration is a current estimate, not a forecast at departure.
        if mode != "walk":
            return {"reason": "unsupported_mode"}
        if not self._key:
            return {"reason": "missing_key"}
        origin, destination = self._points.get(start), self._points.get(end)
        if not origin or not destination:
            return {"reason": "missing_gcj02"}
        stamp = datetime.now(timezone.utc).isoformat(timespec="minutes")
        try:
            data = _request({"key": self._key, "origin": origin,
                             "destination": destination, "show_fields": "cost,polyline" if self.geometry else "cost"})
            if data["status"] != "1":
                return {"reason": "provider_error", "queriedAt": stamp}
            paths = data["route"]["paths"]
            if paths == []:
                return {"reason": "no_route", "queriedAt": stamp}
            path = paths[0]
            meters = _number(path["distance"])
            seconds = _number(path["cost"]["duration"])
            if meters and not seconds:
                raise ValueError("missing walking time")
            return {"minutes": (seconds + 59) // 60, "meters": meters,
                    "feeFen": 0, "queriedAt": stamp,
                    **({"polylines": polylines(path.get("steps"))} if self.geometry else {})}
        except TimeoutError:
            reason = "timeout"
        except (OSError, HTTPException):
            reason = "network_error"
        except (KeyError, TypeError, ValueError, IndexError):
            reason = "invalid_response"
        return {"reason": reason, "queriedAt": stamp}
