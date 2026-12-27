"""Reported stop departures, kept separate from estimated route steps."""
from .providers import instant, natural


def leave_stop(trip, request):
    if not trip or trip.get("kind") != "multiday" or trip["status"] == "finished":
        raise ValueError("NO_ACTIVE_DAY")
    if trip["route"]["status"] == "refresh_required":
        raise ValueError("REPLAN_BEFORE_NEXT_STOP")
    day = trip["route"]["days"][len(trip.get("progress", []))]
    step = day["steps"][0]
    if "place" not in step or request["stopId"] != step["destination"]:
        raise ValueError("NOT_NEXT_STOP")
    at = instant(request["departure"])
    start = instant(day["start"])
    if at <= start or at.utcoffset() != start.utcoffset():
        raise ValueError("INVALID_STOP_DEPARTURE")
    log = trip.setdefault("dayProgress", [])
    previous = log[-1] if log else {}
    event = dict(stopId=step["destination"], place=step["place"], departure=request["departure"],
                 delayMinutes=int((at-instant(step["finish"])).total_seconds()//60))
    for key, estimate in (("variableFen", step["fareFen"] + step["visitFen"]),
                          ("walkMeters", step["walkMeters"])):
        prior = previous.get(key, 0)
        event[key] = natural(request.get(key, prior + estimate))
        if event[key] < prior and not previous.get(key+"Estimated"):
            raise ValueError("DECREASING_DAY_TOTAL")
        event[key+"Estimated"] = key not in request
    log.append(event)
    trip["status"] = "active"
    trip["route"]["status"] = "refresh_required"
    return trip


def resume_day(day, log):
    last = log[-1]
    day.update(start=last["departure"], **{"from": last["stopId"]})
    # Fixed charges are still counted exactly once. Include already consumed
    # time-independent costs and walking in daily and whole-trip limits.
    day["incurredFen"] = last["variableFen"]
    day["walkedMeters"] = last["walkMeters"]
    if "arrangement" in day:
        completed = {e["stopId"] for e in log}
        arrangement = day["arrangement"]
        arrangement["ids"] = [k for k in arrangement["ids"] if k not in completed]
