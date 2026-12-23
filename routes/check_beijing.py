"""Opt-in live smoke check. Uses public POIs only. No API responses persisted."""
import getpass
import json
import os
import sys
import time
from contextlib import redirect_stdout
from datetime import datetime, timezone
from http.client import HTTPSConnection, HTTPException
from urllib.parse import urlencode

from .amap import AmapWalking


def search(name, key):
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
    return data["pois"]


ALIASES = {"北京鼓楼": "鼓楼", "北京钟楼": "钟楼", "郭沫若纪念馆": "郭沫若故居",
           "会贤堂": "会贤堂(不对外开放)", "恭王府": "恭王府博物馆"}


def locate(name, key, *, district="110102", inspect=False):
    rows = search(name, key)
    if rows is None:
        return None
    matches = [p for p in rows if p["adcode"] == district and
               (p["name"] == name or (p["name"] == ALIASES.get(name)
                                      and "风景名胜" in p.get("type", "")))]
    if name == "烟袋斜街":
        matches = [p for p in matches if "特色商业街" in p.get("type", "")]
    if name == "银锭桥" and len(matches) > 1:
        matches = [p for p in matches if "风景名胜" in p.get("type", "")]
    if len(matches) != 1:
        print("NO_UNIQUE_MATCH", name, len(matches))
        if inspect:
            for p in rows[:4]:
                print(p.get("name"), p.get("adcode"), p.get("type"))
        return None
    lon, lat = map(float, matches[0]["location"].split(","))
    if not (116.36 < lon < 116.42 and 39.92 < lat < 39.96):
        print("OUTSIDE_PILOT_AREA", name)
        return None
    return {"crs": "GCJ-02", "lon": lon, "lat": lat}


def resolve_catalog(key):
    from .experiences import beijing
    points = {}
    for row in beijing()["places"]:
        time.sleep(1.1)
        k = row["placeId"]
        district = "110101" if k in ("bj-bell", "bj-drum") else "110102"
        point = locate(row["place"], key, district=district, inspect=True)
        if point:
            points[k] = point
            print("MATCH", row["place"], "仅作地标" if k == "bj-hui" else "")
    return points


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
        if sys.argv[1:] in (["--catalog"], ["--preview"]):
            with redirect_stdout(sys.stderr):
                points = resolve_catalog(secret.strip())
                print("TOTAL", len(points))
            if sys.argv[1] == "--preview":
                from .beijing_preview import demo
                result = demo(points, secret.strip())
                result["matchedIds"] = sorted(points)
                print(json.dumps(result, ensure_ascii=False, indent=2))
                if not result["corrected"]:
                    sys.exit(1)
            else:
                print(json.dumps({"matchedIds": sorted(points)}))
            if len(points) != 12:
                sys.exit(2)
        else:
            sys.exit(0 if check(secret.strip()) else 1)
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError) as error:
        sys.exit(type(error).__name__)
