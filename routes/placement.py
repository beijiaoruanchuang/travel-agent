"""Compare route edits against the same baseline, without changing trip state."""
from functools import lru_cache

from .identifiers import ids
from .planner import evaluate
from .recommend import recommend


class _Snapshot:
    """Reuse identical leg requests only within this comparison."""

    def __init__(self, provider):
        self.source = provider.source
        self.query = lru_cache(maxsize=256)(provider.query)


def travel(route):
    if any(leg["status"] != "known" for leg in route["legs"]):
        return None
    return sum(leg["minutes"] for leg in route["legs"])


def place(plan, provider, context, candidates, hypotheses, bindings, *, replace=None):
    """Try each insertion gap or one replacement. Candidate stops must be in the catalog."""
    if context["tripId"] != plan["tripId"]:
        raise ValueError("TRIP_MISMATCH")
    order = plan["order"]
    catalog = {s["stopId"]: s for s in plan["stops"]}
    if replace is not None:
        if (replace not in order[1:-1] or catalog[replace]["locked"]
                or "appointment" in catalog[replace]):
            raise ValueError("PROTECTED_STOP")
        positions = [order.index(replace)]
    else:
        positions = range(1, len(order))

    provider = _Snapshot(provider)
    before = evaluate(plan, provider)
    baseline = travel(before)
    required = ids(plan.get("requiredIntentIds", []))
    remaining = [k for k in order[1:] if k != replace]
    missing = required.difference(*(ids(catalog[k].get("intentIds", [])) for k in remaining))
    needed = missing | ids(context.get("requiredIntentIds", []))
    trials, feasible, edits = [], [], {}
    for item in candidates:
        key, stop_id = item["candidateId"], item["stopId"]
        if key in edits or stop_id in order or stop_id in plan["completed"]:
            raise ValueError("DUPLICATE_CANDIDATE")
        edits[key] = None
        if item.get("constraints", "pass") != "pass":
            trials.append({"candidateId": key, "reason": "external_constraint"})
            continue
        stop = catalog[stop_id]
        if stop["place"] != item["place"] or ids(stop.get("intentIds", [])) != ids(item["intentIds"]):
            raise ValueError("CANDIDATE_MISMATCH")
        if not ids(item["sourceIds"]) or not needed <= ids(item["intentIds"]):
            trials.append({"candidateId": key, "reason": "missing_source" if not item["sourceIds"]
                           else "required_intent"})
            continue
        choices = []
        for i in positions:
            updated = order[:i] + [stop_id] + order[i + int(replace is not None):]
            after = evaluate(dict(plan, order=updated), provider)
            total = travel(after)
            delta = None if baseline is None or total is None else total - baseline
            trial = {"candidateId": key, "index": i, "travelDelta": delta,
                     "status": after["status"], "slack": after["slack"],
                     "unknowns": after["unknowns"], "conflicts": after["conflicts"]}
            trials.append(trial)
            if after["status"] == "within_constraints" and delta is not None:
                choices.append((delta, -after["minSlack"], i, after))
        if choices:
            delta, _, index, after = min(choices)
            feasible.append(dict(item, constraints="pass", detour=baseline + delta))
            edits[key] = {"replace": replace, "stopId": stop_id, "index": index,
                          "travelDelta": delta, "after": after}

    ranked = recommend(context, feasible, hypotheses, bindings)
    pick = ranked["suggestion"]
    if pick:
        # Rank by total travel so two time-saving replacements remain distinguishable.
        pick["detour"] = max(0, pick["detour"] - baseline)
    return {"before": before, "trials": trials,
            "candidate": dict(edits[pick["candidateId"]], suggestion=pick) if pick else None}


if __name__ == "__main__":
    import json
    from pathlib import Path
    from .providers import FixtureProvider

    root = Path(__file__).resolve().parents[1] / "test-fixtures"
    data = json.loads((root / "route-placement.json").read_text(encoding="utf-8"))
    result = place(data["plan"], FixtureProvider(data), data["context"], data["candidates"],
                   data["hypotheses"], data["bindings"])
    print(json.dumps(result, indent=2))
