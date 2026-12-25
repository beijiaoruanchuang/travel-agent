"""Resolve public Beijing endpoints and discover experiences near the origin."""
import time
from datetime import datetime

from .city_walk import shortlist
from .experience_graph import canonical
from .outing_intent import TAGS
from .place_search import SearchError, search_page, text
from .transit import BEIJING

TYPES = {"bookstore": {"书店"}, "cafe": {"咖啡厅", "咖啡馆", "咖啡店"},
         "park": {"公园", "城市公园", "综合公园"}, "museum": {"博物馆"},
         "gallery": {"美术馆"}, "tea": {"茶艺馆", "茶馆", "茶室"}}


def beijing(row):
    code = str(row.get("adcode", ""))
    return len(code) == 6 and code.startswith("11") and code.isdecimal()


def resolve(name, key, *, details=False):
    time.sleep(1.1)
    rows = search_page("北京市", name, key, details=details, size=25)
    matches = {r["id"]: r for r in rows if r.get("id") and beijing(r)
               and canonical(name) in (canonical(r.get("name")),
                                       canonical(r.get("adname")) + canonical(r.get("name")))}
    if len(matches) != 1:
        return dict(reason="ambiguous" if matches else "unmatched", name=name,
                    options=[dict(name=p.get("name"), district=p.get("adname"), address=p.get("address"))
                             for p in list(matches.values())[:3]])
    pid, row = next(iter(matches.items()))
    try:
        lon, lat = map(float, row["location"].split(","))
        if not (115 < lon < 118 and 39 < lat < 42):
            raise ValueError
    except (KeyError, ValueError, AttributeError):
        return dict(reason="invalid_location", name=name)
    tags = set((text(row.get("type")) or "").split(";"))
    business = row.get("business")
    return dict(id=pid, point=dict(crs="GCJ-02", lon=lon, lat=lat),
                hours=text(business.get("opentime_today")) if isinstance(business, dict) else None,
                hoursDate=datetime.now(BEIJING).date().isoformat(),
                place=text(row.get("name")), district=text(row.get("adname")), address=text(row.get("address")),
                kind=next((k for k, labels in TYPES.items() if tags & labels), "place"),
                rail="火车站" in (row.get("type") or "").split(";"))


def nearby(intent, key):
    origin = intent.get("origin", "万宁桥")
    destination = intent.get("destination", "北京南站")
    try:
        start = resolve(origin, key)
        if "reason" in start:
            return start
        end = resolve(destination, key)
        if "reason" in end:
            return end
    except SearchError as error:
        return dict(reason="search_failed", error=str(error))
    if start["id"] == end["id"]:
        return dict(reason="same_endpoint")
    requested = [k for k in TAGS if intent.get(k) in ("must", "wish")]
    kinds = requested or [k for k in ("bookstore", "cafe") if intent.get(k) != "avoid"]
    if len(kinds) > 2:
        raise ValueError("too many categories")
    items, reserves, errors, holds = {}, {}, [], []
    count = 0
    day = datetime.now(BEIJING).date()
    for kind in kinds:
        time.sleep(1.1)
        try:
            rows = search_page("北京市", TAGS[kind], key, center=start["point"], size=25)
        except SearchError as error:
            errors.append(str(error))
            continue
        count += len(rows)
        rows = [r for r in rows if beijing(r) and r.get("id") not in (start["id"], end["id"])]
        choices = shortlist(rows, {"start": start["point"]}, {kind: TYPES[kind]},
                            hours_date=day.isoformat(), holds=holds)
        for pid, item in choices.items():
            if pid in items or pid in reserves:
                continue
            target = reserves if any(v["kind"] == kind for v in items.values()) else items
            target[pid] = item
    return dict(anchors=dict(start=start["point"], station=end["point"]), items=items, reserves=reserves,
                endpointIds=(start["id"], end["id"]),
                origin=origin, destination=destination, rail=end["rail"], searchRows=count,
                searchErrors=errors, needsReview=holds, now=datetime.now(BEIJING))
