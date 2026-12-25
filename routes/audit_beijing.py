"""Bounded live pilot. Structured public requests, not a citywide success estimate."""
import json
from datetime import datetime, timedelta
from time import monotonic

from .beijing_outing import outing_plan, preview
from .beijing_places import nearby
from .evidence_cli import key
from .transit import BEIJING, BeijingModes

CASES = (("望京SOHO", "北京朝阳站", ("park", "cafe")),
         ("国家大剧院", "北京南站", ("museum", "gallery")),
         ("西单大悦城", "北京西站", ("bookstore", "tea")))


def audit(token, start):
    for origin, destination, categories in CASES:
        began = monotonic()
        request = dict(origin=origin, destination=destination, prefer="fast")
        discovery = nearby(dict(request, **dict.fromkeys(categories, "wish")), token)
        result = dict(origin=origin, destination=destination, departure=start.isoformat(),
                      cases=[], assumptions=dict(stay=20, queue=0, buffer=30, window=180))
        if "reason" in discovery:
            yield dict(result, reason=discovery["reason"], blocked=list(categories))
            continue
        result.update(searchRows=discovery["searchRows"], searchErrors=discovery["searchErrors"])
        points = dict(discovery["anchors"])
        points.update({k: v["point"] for k, v in discovery["items"].items()})
        provider = BeijingModes(points, token, limit=6)
        for kind in categories:
            items = {k: v for k, v in discovery["items"].items() if v["kind"] == kind}
            row = dict(category=kind, backup=any(v["kind"] == kind for v in discovery["reserves"].values()))
            result["cases"].append(row)
            if not items:
                row["status"] = "no_candidate" if not discovery["searchErrors"] else "incomplete_search"
                continue
            row["place"] = next(iter(items.values()))["place"]
            plan, context = outing_plan(discovery, items, start, start + timedelta(minutes=180))
            result["assumptions"]["buffer"] = plan["buffer"]
            trial = preview(plan, context, items, provider, [], [], intent=dict(request, **{kind: "must"}))
            pick = trial["suggestion"]
            if not pick:
                row.update(status="no_route", trials=trial["trials"])
                continue
            visit = pick["visits"][0]
            row.update(status=pick["route"]["status"], walkMeters=pick["walkMeters"],
                       feeFen=pick["fareFen"], slack=pick["route"]["slack"],
                       reviewed=bool(visit["evidence"]), check=bool(visit["reference"]),
                       unknowns=sorted({x["reason"] for x in pick["route"]["unknowns"]}))
        yield dict(result, routeRequests=len(provider.cache), errors=sorted(provider.errors),
                   seconds=round(monotonic() - began, 1))


if __name__ == "__main__":
    token = key("AMAP_WEB_KEY")
    if not token:
        raise SystemExit("missing key")
    start = (datetime.now(BEIJING) + timedelta(days=1)).replace(hour=14, minute=0, second=0, microsecond=0)
    for report in audit(token, start):
        print(json.dumps(report, ensure_ascii=False), flush=True)
