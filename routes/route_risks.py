"""Deterministic delay stress test. Hold travel durations fixed, consume scheduled waits."""
from .providers import instant


def minutes(end, start):
    return int((instant(end) - instant(start)).total_seconds() // 60)


class DelayCheck:
    def __init__(self):
        self.wait = 0
        self.checks = []

    def add(self, stop, kind, margin):
        capacity = self.wait + margin if margin >= 0 else margin
        self.checks.append(dict(stopId=stop, kind=kind, margin=margin, delayCapacity=capacity,
                                lateBy={str(d): max(0, d-capacity) for d in (10, 20, 30)}))

    def report(self):
        first = min(self.checks, key=lambda x: x["delayCapacity"])
        limit = first["delayCapacity"]
        return dict(method="fixed_duration_delay", checks=self.checks, critical=first,
                    level="conflict" if limit < 0 else "tight" if limit < 10 else
                    "watch" if limit < 30 else "clear")


def forecast(route, stops):
    if route.get("slack") is None:
        return dict(level="unknown", checks=[])
    by_id = {s["stopId"]: s for s in stops}
    risk = DelayCheck()
    for stage in route["timeline"]:
        pid = stage["stopId"]
        stop = by_id[pid]
        risk.wait += stage["wait"]
        slot = stop.get("admission")
        last = slot[-1] if slot else stop.get("appointment")
        if last:
            risk.add(pid, "appointment", minutes(last, stage["begin"]))
        hours = stop.get("manualHours")
        close = hours[-1] if hours else stop.get("venueClosesAt", stop.get("closesAt"))
        if close:
            risk.add(pid, "closing", minutes(close, stage["departure"]))
    risk.add(route["order"][-1], "return", route["slack"])
    return risk.report()
