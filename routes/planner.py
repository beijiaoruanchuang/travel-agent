"""Evaluate the remaining itinerary without changing the plan or visit history."""
from datetime import timedelta

from .providers import instant, lookup, natural


def stamp(dt):
    return dt.isoformat() if dt else None


def minutes(delta):
    return int(delta.total_seconds() // 60)


def evaluate(plan, provider):
    order = plan["order"]
    ids = plan["completed"] + order
    stops = {s["stopId"]: s for s in plan["stops"]}
    if (plan["version"] != 1 or len(order) < 2 or len(set(ids)) != len(ids)
            or len(stops) != len(plan["stops"]) or not set(ids) <= stops.keys()
            or plan["origin"] not in ("manual", "location", "denied")
            or not all(isinstance(k, str) and k.strip() for k in
                       [*stops, plan["tripId"], plan["mode"]])):
        raise ValueError("invalid itinerary")
    natural(plan["baseRevision"])
    clock = instant(plan["departure"])
    deadline = instant(plan["deadline"])
    buffer = timedelta(minutes=natural(plan["buffer"]))
    legs, timeline, unknowns, conflicts, margins = [], [], [], [], []
    known = 0
    missing = []

    def charge(key, fee):
        nonlocal known
        if fee is None:
            missing.append(key)
        else:
            known += natural(fee)

    def constrain(key, kind, limit, actual):
        if actual is not None:
            slack = minutes(limit - actual)
            margins.append(slack)
            if slack < 0:
                conflicts.append({"stopId": key, "reason": kind, "slack": slack})

    for i, (start, key) in enumerate(zip(order, order[1:])):
        stop = stops[key]
        if any(type(stop[k]) is not bool for k in ("locked", "openingKnown")):
            raise ValueError("invalid stop flags")
        stay, queue = natural(stop["stay"]), natural(stop["queue"])
        leg = lookup(provider, start, key, plan["mode"], clock,
                     plan["origin"] if i == 0 else "manual")
        legs.append(leg)
        charge({"leg": i}, leg.get("feeFen"))
        charge({"stopId": key}, stop["feeFen"])
        if not stop["openingKnown"]:
            unknowns.append({"stopId": key, "reason": "opening"})
        if leg["status"] == "unknown":
            unknowns.append({"stopId": key, "reason": leg["reason"]})
            clock = None
        else:
            clock += timedelta(minutes=leg["minutes"])
        arrival = clock
        opens, appointment, closes = (
            instant(stop[k]) if k in stop else None
            for k in ("opensAt", "appointment", "closesAt"))
        if clock and opens:
            clock = max(clock, opens)
        if clock:
            clock += timedelta(minutes=queue)
        if appointment:
            constrain(key, "appointment", appointment, clock)
            if clock:
                clock = max(clock, appointment)
        begin = clock
        if clock:
            clock += timedelta(minutes=stay)
        if closes:
            constrain(key, "closing", closes, clock)
        timeline.append({"stopId": key, "arrival": stamp(arrival), "queue": queue,
                         "wait": minutes(begin - arrival) - queue if begin else None,
                         "begin": stamp(begin), "stay": stay, "departure": stamp(clock)})

    buffered = clock + buffer if clock else None
    constrain(order[-1], "deadline", deadline, buffered)
    cap = plan["budgetFen"]
    if cap is not None and known > natural(cap):
        conflicts.append({"reason": "budget", "excessFen": known - cap})
    if missing:
        unknowns.append({"reason": "fees", "items": missing})
    return {"tripId": plan["tripId"], "baseRevision": plan["baseRevision"],
            "source": provider.source, "order": list(order), "legs": legs,
            "timeline": timeline, "buffered": stamp(buffered),
            "slack": minutes(deadline - buffered) if buffered else None,
            "minSlack": min(margins) if buffered else None,
            "knownFen": known, "budgetFen": cap, "unknowns": unknowns,
            "conflicts": conflicts, "status": "conflict" if conflicts else
            "unknown" if unknowns else "within_constraints"}
