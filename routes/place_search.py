"""One explicit public keyword search per call. Never sends personal context."""
import argparse
import getpass
import json
import os
import sys
from datetime import datetime, timezone
from http.client import HTTPSConnection, HTTPException
from urllib.parse import urlencode


class SearchError(Exception):
    pass


def text(value):
    return value.strip() or None if isinstance(value, str) else None


def search_page(city, keyword, key, *, page=1, size=10, details=True, center=None):
    if not text(key):
        raise SearchError("missing_key")
    if not text(city) or not text(keyword) or len(keyword) > 80:
        raise ValueError("invalid city or keyword")
    if type(page) is not int or not 1 <= page <= 100 or type(size) is not int or not 1 <= size <= 25:
        raise ValueError("invalid page or size")
    params = dict(key=key.strip(), keywords=keyword.strip(), region=city.strip(),
                  city_limit="true", page_size=size, page_num=page)
    endpoint = "text"
    if center is not None:
        from .amap import _point
        location = _point(center)
        if not location:
            raise ValueError("invalid search center")
        endpoint = "around"
        params = dict(key=key.strip(), location=location, radius=1800, keywords=keyword.strip(),
                      sortrule="distance", page_size=size, page_num=page)
    if details:
        params["show_fields"] = "business"
    conn = HTTPSConnection("restapi.amap.com", timeout=8)
    try:
        conn.request("GET", "/v5/place/" + endpoint + "?" + urlencode(params))
        response = conn.getresponse()
        if response.status != 200:
            raise SearchError("http_error")
        data = json.loads(response.read(1_000_000))
    except TimeoutError:
        raise SearchError("timeout") from None
    except (OSError, HTTPException):
        raise SearchError("network_error") from None
    except ValueError:
        raise SearchError("invalid_response") from None
    finally:
        conn.close()
    if not isinstance(data, dict):
        raise SearchError("invalid_response")
    if data.get("status") != "1":
        code = str(data.get("infocode", ""))
        raise SearchError(code if len(code) == 5 and code.isdecimal() else "provider_error")
    rows = data.get("pois")
    if not isinstance(rows, list) or not all(isinstance(p, dict) for p in rows):
        raise SearchError("invalid_response")
    return rows


def discover(city, keyword, key, *, page=1, size=10):
    rows = search_page(city, keyword, key, page=page, size=size)
    items = {}
    for p in rows:
        pid, name = text(p.get("id")), text(p.get("name"))
        if not pid or not name or pid in items:
            continue
        business = p.get("business")
        if not isinstance(business, dict):
            business = {}
        items[pid] = dict(providerId=pid, place=name, district=text(p.get("adname")),
                          address=text(p.get("address")), category=text(p.get("type")),
                          todayHours=text(business.get("opentime_today")),
                          weekHours=text(business.get("opentime_week")),
                          rating=text(business.get("rating")),
                          perPersonYuan=text(business.get("cost")))
    if rows and not items:
        raise SearchError("invalid_response")
    return dict(source="高德地图", status="candidates_only", page=page,
                queriedAt=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                items=list(items.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("city")
    parser.add_argument("keyword")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--size", type=int, default=10)
    parser.add_argument("--summary", action="store_true")
    args = parser.parse_args()
    secret = os.getenv("AMAP_WEB_KEY")
    if not secret and sys.stdin.isatty():
        secret = getpass.getpass("AMap Web key: ")
    try:
        result = discover(args.city, args.keyword, secret, page=args.page, size=args.size)
    except (SearchError, ValueError) as error:
        sys.exit(str(error))
    if args.summary:
        rows = result.pop("items")
        result["count"] = len(rows)
        result["available"] = {k: sum(row[k] is not None for row in rows)
                               for k in ("todayHours", "weekHours", "rating", "perPersonYuan")}
    print(json.dumps(result, ensure_ascii=False, indent=2))
