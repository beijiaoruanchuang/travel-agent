"""One outdoor stop between two landmarks. Planning estimates only."""
import time
from datetime import datetime, timedelta, timezone

from .amap import AmapWalking
from .experiences import beijing
from .placement import travel
from .planner import evaluate
from .providers import natural
from .recommend import recommend


class WalkingSnapshot:
    """For current AMap walking estimates only, never traffic forecasts."""

    def __init__(self, provider, *, limit=5):
        self.provider = provider
        self.source = provider.source
        self.rows = {}
        self.limit = natural(limit)

    def query(self, start, end, mode, departure):
        key = start, end, mode
        if key not in self.rows:
            if len(self.rows) >= self.limit:
                return {"reason": "query_limit"}
            time.sleep(1.1)
            self.rows[key] = self.provider.query(start, end, mode, departure)
        return self.rows[key]


def preview(provider, matched, context, hypotheses, bindings, *, deadline, stay, buffer):
    catalog = {p["placeId"]: p for p in beijing()["places"]}
    cap = context.get("maxDetour")
    if cap is not None:
        natural(cap)
    start, end = "bj-wan", "bj-silver"
    result = {"source": provider.source, "status": "preview_only", "directMinutes": None,
              "trials": [], "suggestion": None}
    if not {start, end} <= set(matched):
        return dict(result, reason="unmatched_anchor")

    def stop(k):
        return {"stopId": k, "place": catalog[k]["place"], "source": "research",
                "locked": k in (start, end), "stay": 0 if k in (start, end) else stay,
                "queue": 0, "openingKnown": False, "feeFen": None}

    plan = {"version": 1, "tripId": context["tripId"], "baseRevision": 0,
            "departure": context["at"], "deadline": deadline, "buffer": buffer,
            "mode": "walk", "origin": "manual", "budgetFen": None, "completed": [],
            "order": [start, end], "stops": [stop(start), stop(end)]}
    direct = travel(evaluate(plan, provider))
    result["directMinutes"] = direct
    if direct is None:
        return dict(result, reason="missing_baseline")
    pool, routes = [], {}
    for k in ("bj-guang", "bj-lotus"):
        row = catalog[k]
        if k not in matched:
            result["trials"].append({"place": row["place"], "reason": "unmatched"})
            continue
        route = evaluate(dict(plan, order=[start, k, end], stops=plan["stops"] + [stop(k)]), provider)
        total = travel(route)
        trial = {"place": row["place"], "minutes": total, "slack": route["slack"]}
        result["trials"].append(trial)
        if total is None or route["conflicts"]:
            trial["reason"] = "missing_leg" if total is None else "conflict"
            continue
        trial["detour"] = max(0, total - direct)
        if cap is not None and trial["detour"] > cap:
            trial["reason"] = "detour_limit"
            continue
        routes[k] = route
        pool.append(dict(candidateId=k, place=row["place"], features=row["features"],
                         sourceIds=row["sourceIds"], intentIds=[], constraints="unknown",
                         detour=trial["detour"]))
    pick = recommend(context, pool, hypotheses, bindings)["suggestion"]
    if pick:
        k = pick["candidateId"]
        route = routes[k]
        result["suggestion"] = dict(pick, action=catalog[k]["action"], route=route,
                                    names=[catalog[i]["place"] for i in route["order"]],
                                    verify=["entrance", "opening", "fees", "queue"])
    return result


def demo(points, key):
    now = datetime.now(timezone(timedelta(hours=8))).replace(second=0, microsecond=0)
    ctx = {"owner": "demo", "tripId": "pilot", "at": now.isoformat(), "use": "walk",
           "companions": "solo", "goals": ["lettering"], "wishIds": []}
    binding = {"owner": "demo", "hypothesisId": "demo-craft", "revision": 1,
               "feature": "craft", "label": "文创细节"}
    h = {"owner": "demo", "hypothesisId": "demo-craft", "revision": 1,
         "status": "enabled", "confirmed": True, "scope": "this_trip", "tripId": "pilot",
         "useScope": "walk", "companionScope": "solo", "evidenceIds": ["synthetic"]}
    provider = WalkingSnapshot(AmapWalking(points, key))
    limits = dict(deadline=(now + timedelta(minutes=60)).isoformat(), stay=15, buffer=10)
    before = preview(provider, points, ctx, [], [], **limits)
    after = preview(provider, points, ctx, [h], [binding], **limits)
    extra = None
    if before["suggestion"] and after["suggestion"]:
        extra = travel(after["suggestion"]["route"]) - travel(before["suggestion"]["route"])
    return {"scenario": "synthetic preferences and timing, zero queue assumed",
            "status": "preview_only", "extraWalkVsBefore": extra,
            "start": ctx["at"], **limits, "source": provider.source,
            "directMinutes": before["directMinutes"], "trials": before["trials"],
            "before": before["suggestion"] and before["suggestion"]["place"],
            "corrected": after["suggestion"], "requests": len(provider.rows)}
