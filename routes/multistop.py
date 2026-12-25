"""Bounded walking previews on a single static snapshot. No trip writes."""
from collections import Counter
from itertools import permutations

from .beijing_preview import WalkingSnapshot
from .identifiers import ids
from .placement import travel
from .planner import evaluate
from .providers import FixtureProvider


def options(middle, stops):
    """A locked or timed visit is a barrier even when a nearby stop is skipped."""
    blocks = [[]]
    anchors = []
    for key in middle:
        if stops[key]["locked"] or "appointment" in stops[key]:
            anchors.append(key)
            blocks.append([])
        else:
            blocks[-1].append(key)

    def expand(i, prefix):
        block = blocks[i]
        for size in range(len(block), -1, -1):
            for keys in permutations(block, size):
                if i == len(anchors):
                    yield prefix + keys
                else:
                    yield from expand(i + 1, prefix + keys + (anchors[i],))

    yield from expand(0, ())


def optimize(plan, provider, *, interests=()):
    """Return a primary preview and at most one alternative for 0–6 intermediate stops."""
    if plan["mode"] != "walk" or not isinstance(provider, (WalkingSnapshot, FixtureProvider)):
        raise ValueError("expected a static walking snapshot")
    order = plan["order"]
    if not 2 <= len(order) <= 8:
        raise ValueError("expected at most six intermediate stops")
    stops = {s["stopId"]: s for s in plan["stops"]}
    required = ids(plan.get("requiredIntentIds", []))
    before = evaluate(plan, provider)
    middle = order[1:-1]
    coverage = {k: ids(stops[k].get("intentIds", [])) for k in order[1:]}
    matches = {k: set(interests).intersection(ids(stops[k].get("features", [])))
               if interests and ids(stops[k].get("sourceIds", [])) else set() for k in middle}
    rejected = Counter()
    best = []
    examined = 0
    for keys in options(middle, stops):
        examined += 1
        candidate = [order[0], *keys, order[-1]]
        if required.difference(*(coverage[k] for k in candidate[1:])):
            rejected["required_intent"] += 1
            continue
        route = before if candidate == order else evaluate(dict(plan, order=candidate), provider)
        walking = travel(route)
        if walking is None:
            rejected[next(leg["reason"] for leg in route["legs"] if leg["status"] == "unknown")] += 1
            continue
        if route["conflicts"]:
            rejected[route["conflicts"][0]["reason"]] += 1
            continue
        skipped = [k for k in middle if k not in keys]
        # Do not trade a planned visit for a shorter walk unless time or cost demands it.
        matched = set().union(*(matches[k] for k in keys))
        rank = (len(skipped), route["status"] == "unknown", -len(matched), walking, -route["minSlack"],
                -route["slack"], candidate != order, keys)
        preview = dict(route=route, skipped=skipped, walkingMinutes=walking,
                       names=[stops[k].get("place", k) for k in candidate],
                       slackChange=route["slack"] - before["slack"] if before["slack"] is not None else None)
        if interests:
            preview["matches"] = {k: sorted(matches[k]) for k in keys if matches[k]}
        best.append((rank, preview))
        best.sort(key=lambda item: item[0])
        del best[2:]
    # A shorter fallback is only useful if it buys additional return time.
    if len(best) == 2:
        primary, other = (entry[1] for entry in best)
        if (len(other["skipped"]) > len(primary["skipped"])
                and other["route"]["slack"] <= primary["route"]["slack"]):
            best.pop()
    return dict(status="preview_only", before=before, examined=examined, rejected=dict(rejected),
                suggestion=best[0][1] if best else None,
                alternative=best[1][1] if len(best) > 1 else None)
