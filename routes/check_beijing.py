"""Opt-in live smoke check. Uses public POIs only. No API responses persisted."""
import getpass
import json
import os
import sys
from datetime import datetime, timezone
from http.client import HTTPSConnection, HTTPException
from urllib.parse import urlencode

from .amap import AmapWalking


def locate(name, key):
    conn = HTTPSConnection("restapi.amap.com", timeout=8)
    try:
        params = {"key": key, "keywords": name, "region": "北京市",
                  "city_limit": "true", "page_size": 10}
        conn.request("GET", "/v5/place/text?" + urlencode(params))
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("HTTP_ERROR")
        data = json.loads(response.read(1_000_000))
    finally:
        conn.close()
    if data["status"] != "1":
        code = str(data.get("infocode", ""))
        print("POI_ERROR", code if code.isdecimal() else "unknown")
        return None
    matches = [p for p in data["pois"] if p["name"] == name and p["adcode"] == "110102"]
    if name == "烟袋斜街":
        matches = [p for p in matches if "特色商业街" in p.get("type", "")]
    if name == "银锭桥" and len(matches) > 1:
        matches = [p for p in matches if "风景名胜" in p.get("type", "")]
    if len(matches) != 1:
        print("NO_UNIQUE_XICHENG_MATCH", name, len(matches))
        for p in matches:
            print(p.get("type"), p.get("address"))
        return None
    lon, lat = map(float, matches[0]["location"].split(","))
    if not (116.36 < lon < 116.42 and 39.92 < lat < 39.96):
        print("OUTSIDE_PILOT_AREA", name)
        return None
    return {"crs": "GCJ-02", "lon": lon, "lat": lat}


def check(key):
    names = ("烟袋斜街", "广福观", "银锭桥")
    points = {}
    for name in names:
        point = locate(name, key)
        if point is None:
            return False
        points[name] = point
        print("MATCH", name)
    provider = AmapWalking(points, key)
    for a, b in zip(names, names[1:]):
        leg = provider.query(a, b, "walk", datetime.now(timezone.utc))
        if "reason" in leg:
            print("WALK_ERROR", leg["reason"])
            return False
        print(a, b, leg["meters"], "m", leg["minutes"], "min", leg["queriedAt"])
    return True


if __name__ == "__main__":
    secret = os.getenv("AMAP_WEB_KEY")
    if not secret and sys.stdin.isatty():
        secret = getpass.getpass("AMap Web key: ")
    if not secret:
        sys.exit("missing key")
    try:
        sys.exit(0 if check(secret.strip()) else 1)
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError) as error:
        sys.exit(type(error).__name__)
