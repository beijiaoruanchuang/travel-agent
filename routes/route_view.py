"""Public map and change projections. Geometry is only supplied by the transport provider."""
from urllib.parse import urlencode

from .amap import _point
from .providers import instant


def map_view(route, stops):
    markers, legs = [], []
    by_id = {s["stopId"]: s for s in stops}
    for index, key in enumerate(route.get("order", [])):
        stop = by_id[key]
        markers.append(dict(index=index, stopId=key, place=stop.get("place", key),
                            position=_point(stop.get("point")), locked=stop.get("locked", False)))
    for a, b, leg in zip(markers, markers[1:], route.get("legs", [])):
        mode = {"transit": "bus", "walk": "walk"}.get(leg.get("mode"))
        uri = None
        if mode and a["position"] and b["position"]:
            params = {"from": a["position"], "to": b["position"], "mode": mode, "coordinate": "gaode",
                      "src": "tushiji"}
            uri = "https://uri.amap.com/navigation?" + urlencode(params, safe=",")
        legs.append(dict(origin=a["stopId"], destination=b["stopId"], mode=mode, navigationUri=uri,
                         minutes=leg.get("minutes"), meters=leg.get("meters"), polylines=leg.get("polylines", [])))
    return dict(crs="GCJ-02", markers=markers, legs=legs)


def change_card(before, after, stops, dependencies=()):
    prior, current = before["order"][1:-1], after["order"][1:-1]
    names = {s["stopId"]: s.get("place", s["stopId"]) for s in stops}
    def walking(r):
        return sum(leg.get("walkMeters", leg["meters"]) for leg in r["legs"])
    def arrival(r):
        return instant(r["timeline"][-1]["arrival"])
    return dict(added=[names[k] for k in current if k not in prior],
                removed=[names[k] for k in prior if k not in current],
                reordered=[k for k in prior if k in current] != [k for k in current if k in prior],
                protected=[names[s["stopId"]] for s in stops if s["stopId"] in current
                           and (s.get("reserved") or s.get("locked") or s.get("appointment"))],
                walkMeters=walking(after) - walking(before),
                arrivalMinutes=int((arrival(after) - arrival(before)).total_seconds() // 60),
                slackMinutes=after["slack"] - before["slack"],
                knownFen=after["knownFen"] - before["knownFen"],
                feesIncomplete=any(u["reason"] == "fees" for r in (before, after) for u in r["unknowns"]),
                minSlack=after["minSlack"], memoryFeatures=sorted({d["feature"] for d in dependencies}))


def disruption(previous, group):
    """Prefer retaining selected visits, then preserving the order of retained visits."""
    common = [key for key in group if key in previous]
    inversions = sum(previous.index(a) > previous.index(b)
                     for i, a in enumerate(common) for b in common[i+1:])
    return (len(set(previous) - set(group)), len(set(group) - set(previous)), inversions)
