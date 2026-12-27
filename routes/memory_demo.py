"""Offline, synthetic replay. Both comparisons use unchanged travel measurements."""
import json
from itertools import permutations

from .personalized import transport, walk
from .providers import FixtureProvider

AT = "2026-12-25T14:00+08:00"
CONTEXT = dict(owner="fixture", tripId="example", at=AT, use="outing", companions="solo")
MEMORY = dict(hypothesisId="example-h", owner="fixture", revision=2, status="enabled",
              confirmed=True, evidenceIds=["synthetic"], scope="this_trip", tripId="example",
              useScope="outing", companionScope="solo")


def binding(tag):
    return dict(owner="fixture", hypothesisId="example-h", revision=2, feature=tag, label=tag)


def plan():
    stops = [dict(stopId=k, locked=False, queue=0, stay=20 if k in ("books", "light") else 0,
                  openingKnown=True, feeFen=0, features=[tag], sourceIds=["synthetic"])
             for k, tag in (("start", "start"), ("books", "bookstore"),
                            ("light", "window_light"), ("end", "end"))]
    return dict(version=1, owner="fixture", tripId="example", baseRevision=0, origin="manual",
                departure=AT, deadline="2026-12-25T14:50+08:00", buffer=10, mode="walk",
                budgetFen=None, completed=[], order=[s["stopId"] for s in stops], stops=stops)


class Modes:
    source = "fixture"

    def choices(self, a, b, at):
        return [dict(mode="transit", minutes=minutes, meters=4000, walkMeters=walked,
                     transfers=changes, feeFen=fee, lines=[], queriedAt=AT)
                for minutes, walked, changes, fee in ((20, 900, 1, 300), (25, 300, 2, 400),
                                                     (28, 600, 0, 200))]


def replay():
    data = plan()
    provider = FixtureProvider(dict(source="fixture", queriedAt=AT, legs=[
        {"from": a, "to": b, "mode": "walk", "minutes": 8 if "light" in (a, b) else 5,
         "meters": 500, "feeFen": 0} for a, b in permutations(data["order"], 2)]))
    mixed = dict(data, mode="mixed", order=["start", "end"])
    results = {}
    for key, h, tag in [("default", [], "fast"), ("less_walk", [MEMORY], "less_walk"),
                        ("few_transfers", [MEMORY], "few_transfers"),
                        ("revoked", [dict(MEMORY, status="disabled")], "less_walk")]:
        result = transport(mixed, Modes(), CONTEXT, h, [binding(tag)])
        results[key] = dict(choice=result["decision"], delta=result["versusFastest"],
                            walkMeters=result["suggestion"]["walkMeters"])
    for key, h in (("before", []), ("confirmed", [MEMORY]), ("undo", [dict(MEMORY, status="disabled")])):
        pick = walk(data, provider, CONTEXT, h, [binding("window_light")])["suggestion"]
        results[key] = dict(order=pick["route"]["order"], slack=pick["route"]["slack"],
                            basis=pick["basis"])
    return dict(source="fixture", results=results)


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
