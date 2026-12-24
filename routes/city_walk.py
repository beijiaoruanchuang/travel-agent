"""On-demand walking previews with one or two category stops, no POI persistence."""
import argparse
import getpass
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from itertools import permutations
from math import cos, hypot, radians

from .amap import AmapWalking
from .beijing_preview import WalkingSnapshot
from .check_beijing import locate
from .experience_graph import GRAPH
from .place_search import SearchError, search_page, text
from .placement import travel
from .planner import evaluate
from .providers import instant, natural
from .recommend import recommend
from .source_review import review_route
from .evidence_cli import add_options, configure


def distance(a, b):
    """Angular proxy for shortlisting only, never a travel estimate."""
    return hypot((a["lon"] - b["lon"]) * cos(radians(a["lat"])), a["lat"] - b["lat"])


def shortlist(rows, anchors, categories, *, hours_date=None, holds=None):
    if not 1 <= len(categories) <= 2:
        raise ValueError("expected one or two categories")
    groups = {tag: [] for tag in categories}
    seen = set()
    for row in rows:
        pid, name = text(row.get("id")), text(row.get("name"))
        tags = (text(row.get("type")) or "").split(";")
        kind = next((k for k, labels in categories.items() if set(tags).intersection(labels)), None)
        if not pid or pid in seen or not name or not kind:
            continue
        if any(label in name for label in ("暂停营业", "已关闭", "不对外开放", "停业装修")):
            continue
        try:
            lon, lat = map(float, row["location"].split(","))
        except (AttributeError, KeyError, ValueError):
            continue
        if not (-180 <= lon <= 180 and -90 <= lat <= 90):
            continue
        point = dict(lon=lon, lat=lat, crs="GCJ-02")
        cost = sum(distance(point, a) for a in anchors.values())
        if cost > 0.06:
            continue
        seen.add(pid)
        business = row.get("business")
        hours = text(business.get("opentime_today")) if isinstance(business, dict) else None
        item = dict(place=name, address=text(row.get("address")), district=text(row.get("adname")), kind=kind,
                    point=point, hours=hours, hoursDate=hours_date, providerId=pid)
        hold = GRAPH.lookup(item, datetime.now(timezone.utc).date())["hold"]
        if hold:
            if holds is not None:
                holds.append(dict(place=name, reason="category_review", sources=hold))
            continue
        groups[kind].append((cost, pid, item))
    return {"poi-" + pid: item for group in groups.values()
            for _, pid, item in sorted(group)[:2]}


def business_window(item, start):
    """Only use unambiguous, dated single intervals as advisory constraints."""
    if item.get("hoursDate") != start.date().isoformat():
        return {}
    intervals = set((item.get("hours") or "").split())
    if len(intervals) != 1:
        return {}
    match = re.fullmatch(r"([01]\d|2[0-3]):([0-5]\d)-([01]\d|2[0-3]):([0-5]\d)",
                         intervals.pop())
    if not match:
        return {}
    h1, m1, h2, m2 = map(int, match.groups())
    opens = start.replace(hour=h1, minute=m1)
    closes = start.replace(hour=h2, minute=m2)
    if closes <= opens:
        return {}
    return dict(opensAt=opens.isoformat(), closesAt=closes.isoformat())


def generate(provider, items, context, hypotheses, bindings, *, deadline, stay, buffer, graph=GRAPH):
    """Try all single visits and both orders of cross-category pairs."""
    cap = context.get("maxDetour")
    if cap is not None:
        natural(cap)
    stops = [{"stopId": "start"}, {"stopId": "end", "stay": 0, "queue": 0,
                                  "locked": True, "openingKnown": False, "feeFen": None}]
    start = instant(context["at"])
    items = {k: item for k, item in items.items() if not graph.lookup(item, start.date())["hold"]}
    stops.extend(dict(stopId=k, stay=natural(stay), queue=0, locked=False,
                      openingKnown=False, feeFen=None, **business_window(item, start))
                 for k, item in items.items())
    plan = dict(version=1, tripId=context["tripId"], baseRevision=0,
                departure=context["at"], deadline=deadline, buffer=buffer,
                mode="walk", origin="manual", budgetFen=context.get("budgetFen"),
                completed=[], stops=stops, order=["start", "end"])
    baseline = evaluate(plan, provider)
    direct = travel(baseline)
    out = dict(status="preview_only", source=provider.source, directMinutes=direct,
               trials=[], suggestion=None, assumptions=dict(stay=stay, queue=0, buffer=buffer,
                                                           departure=context["at"], deadline=deadline))
    if direct is None or baseline["conflicts"]:
        return dict(out, reason="missing_direct" if direct is None else "direct_conflict")
    pool, routes = [], {}
    orders = [(k,) for k in items]
    orders.extend((a, b) for a, b in permutations(items, 2) if items[a]["kind"] != items[b]["kind"])
    for index, keys in enumerate(orders):
        route = evaluate(dict(plan, order=["start", *keys, "end"]), provider)
        total = travel(route)
        trial = dict(stops=list(keys), minutes=total, slack=route["slack"])
        out["trials"].append(trial)
        if total is None or route["conflicts"]:
            trial["reason"] = "missing_leg" if total is None else route["conflicts"][0]["reason"]
            continue
        extra = max(0, total - direct)
        if cap is not None and extra > cap:
            trial["reason"] = "detour_limit"
            continue
        token = f"option-{index:02}"
        evidence = {k: graph.lookup(items[k], instant(t["departure"]).date())["evidence"]
                    for k, t in zip(keys, route["timeline"])}
        routes[token] = route, keys, evidence
        features = [items[k]["kind"] for k in keys]
        features.extend(e["feature"] for group in evidence.values() for e in group)
        pool.append(dict(candidateId=token, place=" → ".join(items[k]["place"] for k in keys),
                         sourceIds=list(keys), features=features,
                         intentIds=[], detour=extra, constraints="unknown"))
    pick = recommend(context, pool, hypotheses, bindings)["suggestion"]
    if not pick:
        return dict(out, reason="no_eligible_option")
    route, keys, evidence = routes[pick["candidateId"]]
    relevant = set(pick["goals"]) | {p["feature"] for p in pick["preferences"]}
    visits = []
    for k, stage in zip(keys, route["timeline"]):
        visit = {field: items[k].get(field) for field in ("place", "address", "hours", "kind")}
        if items[k].get("hoursDate") != stage["arrival"][:10]:
            visit["hours"] = None
        visit["evidence"] = [e for e in evidence[k] if e["feature"] in relevant]
        visits.append(visit)
    out["suggestion"] = dict(pick, visits=visits, route=route,
                             verify=["entrance", "opening", "fees", "queue"])
    return out


def discover(key, *, quick=False):
    anchors = {}
    for k, name in [("start", "万宁桥"), ("end", "银锭桥")]:
        time.sleep(1.1)
        point = locate(name, key)
        if not point:
            return dict(reason="unmatched_anchor", suggestion=None)
        anchors[k] = point
    rows, errors = [], []
    local = timezone(timedelta(hours=8))
    lookup_day = datetime.now(local).date()
    for keyword in ("什刹海 书店", "什刹海 咖啡"):
        time.sleep(1.1)
        try:
            rows.extend(search_page("北京市", keyword, key, size=25))
        except SearchError as error:
            errors.append(str(error))
    categories = {"bookstore": {"书店"}, "cafe": {"咖啡厅", "咖啡馆", "咖啡店"}}
    now = datetime.now(local).replace(second=0, microsecond=0)
    hours_date = lookup_day.isoformat() if now.date() == lookup_day else None
    holds = []
    items = shortlist(rows, anchors, categories, hours_date=hours_date, holds=holds)
    if quick:
        first = {}
        for k, item in items.items():
            first.setdefault(item["kind"], k)
        items = {k: items[k] for k in first.values()}
    return dict(anchors=anchors, items=items, now=now, hoursDate=hours_date,
                searchRows=len(rows), searchErrors=errors, needsReview=holds)


def demo(key, *, tomorrow=False, quick=False):
    discovery = discover(key, quick=quick)
    if "reason" in discovery:
        return discovery
    anchors, items, now = discovery["anchors"], discovery["items"], discovery["now"]
    if tomorrow:
        now = (now + timedelta(days=1)).replace(hour=14, minute=0)
    points = {**anchors, **{k: v["point"] for k, v in items.items()}}
    snapshot = WalkingSnapshot(AmapWalking(points, key), limit=7 if quick else 17)
    ctx = dict(owner="demo", tripId="walk-demo", at=now.isoformat(), companions="solo",
               use="walk", goals=["bookstore", "cafe"], wishIds=[], maxDetour=35)
    result = generate(snapshot, items, ctx, [], [], deadline=(now + timedelta(minutes=90)).isoformat(),
                      stay=20, buffer=10)
    return dict(result, scenario="synthetic timing and goals", anchors=["万宁桥", "银锭桥"],
                hoursDate=discovery["hoursDate"], quick=quick,
                searchRows=discovery["searchRows"], searchErrors=discovery["searchErrors"],
                shortlisted=len(items), walkingQueries=len(snapshot.rows), needsReview=discovery["needsReview"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--web", action="store_true")
    add_options(parser)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--tomorrow", action="store_true")
    args = parser.parse_args()
    token, model = configure(parser, args)
    secret = os.getenv("AMAP_WEB_KEY")
    if not secret and sys.stdin.isatty():
        secret = getpass.getpass("AMap Web key: ")
    if not secret:
        sys.exit("missing key")
    from contextlib import redirect_stdout
    with redirect_stdout(sys.stderr):
        result = demo(secret.strip(), tomorrow=args.tomorrow, quick=args.quick)
    if args.web:
        today = datetime.now(timezone(timedelta(hours=8))).date()
        result["webReview"] = review_route(result, "北京市", token, today, model=model)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result["suggestion"] else 1)
