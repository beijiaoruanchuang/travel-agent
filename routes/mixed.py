"""Compare transport choices for a fixed remaining itinerary, without editing it."""
from collections import Counter

from .identifiers import ids
from .planner import evaluate
from .providers import instant, natural


class _Selection:
    def __init__(self, source, order, legs):
        self.source = source
        self.rows = dict(zip(zip(order, order[1:]), legs))

    def query(self, start, end, mode, departure):
        return self.rows[start, end]


def compare_modes(plan, provider, *, max_walk=None, max_transfers=None, prefer="fast"):
    """Keep early and low-walk prefixes, plus low-cost or low-transfer options when needed."""
    order = plan["order"]
    if (not 2 <= len(order) <= 8 or plan["mode"] != "mixed"
            or prefer not in ("fast", "less_walk", "few_transfers")):
        raise ValueError("invalid mixed itinerary")
    for limit in (max_walk, max_transfers):
        if limit is not None:
            natural(limit)
    rejected = Counter()
    result = dict(status="preview_only", suggestion=None, alternative=None, rejected=rejected,
                  preference=prefer, pruned=0)
    if plan["origin"] == "denied":
        return dict(result, reason="location_denied")
    if (plan["origin"] not in ("manual", "location") or
            len(set(order + plan["completed"])) != len(order + plan["completed"])):
        raise ValueError("invalid origin or repeated stop")
    stops = {s["stopId"]: s for s in plan["stops"]}
    if ids(plan.get("requiredIntentIds", [])).difference(
            *(ids(stops[k].get("intentIds", [])) for k in order[1:])):
        return dict(result, reason="required_intent")

    def rank(item, priority=prefer):
        route = item["route"]
        time = -route["slack"]
        walk = item["walkMeters"]
        if priority == "few_transfers":
            return (item["transfers"], time, walk, item["fareFen"] is None, route["knownFen"])
        return ((walk, time) if priority == "less_walk" else (time, walk)) + (
            item["transfers"], item["fareFen"] is None, route["knownFen"])

    frontier = [([], instant(plan["departure"]))]
    for index, (a, b) in enumerate(zip(order, order[1:]), 1):
        candidates = []
        prefix = order[:index + 1]
        for prior, at in frontier:
            for row in provider.choices(a, b, at):
                legs = prior + [row]
                walk = sum(x["walkMeters"] for x in legs)
                changes = sum(x["transfers"] for x in legs)
                if max_walk is not None and walk > max_walk:
                    rejected["walk_limit"] += 1
                    continue
                if max_transfers is not None and changes > max_transfers:
                    rejected["transfer_limit"] += 1
                    continue
                route = evaluate(dict(plan, order=prefix), _Selection(provider.source, prefix, legs))
                if route["slack"] is None:
                    rejected["missing_leg"] += 1
                    continue
                if route["conflicts"]:
                    rejected[route["conflicts"][0]["reason"]] += 1
                    continue
                if plan["budgetFen"] is not None and any(x["reason"] == "fees" for x in route["unknowns"]):
                    rejected["unverified_budget"] += 1
                    continue
                for leg, selected in zip(route["legs"], legs):
                    if selected.get("polylines"):
                        leg["polylines"] = selected["polylines"]
                    for field in ("mode", "walkMeters", "transfers", "lines"):
                        leg[field] = selected[field]
                fare = None if any(x["feeFen"] is None for x in legs) else sum(x["feeFen"] for x in legs)
                candidates.append(dict(route=route, walkMeters=walk, transfers=changes, fareFen=fare))
        if not candidates:
            return dict(result, reason="no_verified_option", blockedAt=b)
        candidates.sort(key=rank)
        if index == len(order) - 1:
            result["suggestion"] = candidates[0]
            fastest = min(candidates, key=lambda c: rank(c, "fast"))
            chosen = candidates[0]
            result["versusFastest"] = dict(
                extraMinutes=fastest["route"]["slack"] - chosen["route"]["slack"],
                metersSaved=fastest["walkMeters"] - chosen["walkMeters"],
                transfersSaved=fastest["transfers"] - chosen["transfers"],
                extraFen=(chosen["fareFen"] - fastest["fareFen"]
                          if None not in (chosen["fareFen"], fastest["fareFen"]) else None))
            result["alternative"] = next((c for c in candidates[1:] if rank(c) != rank(candidates[0])),
                                         None)
            return result
        # Preserve one early arrival and one low-walking route where possible.
        early = max(candidates, key=lambda c: c["route"]["slack"])
        easy = min(candidates, key=lambda c: c["walkMeters"])
        keep = [early] if easy is early else [early, easy]
        if prefer == "few_transfers" or max_transfers is not None:
            direct = min(candidates, key=lambda c: rank(c, "few_transfers"))
            if direct not in keep:
                keep.append(direct)
        if plan["budgetFen"] is not None:
            cheapest = min(candidates, key=lambda c: c["route"]["knownFen"])
            if cheapest not in keep:
                keep.append(cheapest)
        result["pruned"] += len(candidates) - len(keep)
        frontier = [(c["route"]["legs"], instant(c["route"]["timeline"][-1]["departure"])) for c in keep]
