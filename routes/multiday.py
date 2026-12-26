"""Bounded itinerary search over dated visit options, priced legs and overnight anchors."""
import argparse
import json
from collections import Counter
from datetime import timedelta
from itertools import permutations
from pathlib import Path

from .evidence_cli import key
from .experience_graph import GRAPH
from .outing_memory import FileMemory
from .providers import instant, natural
from .recommend import confirmed_features
from .transit import BeijingModes


def optimize(data, *, provider=None, memory=None):
    days = data["days"]
    if not 1 <= len(days) <= 7:
        raise ValueError("expected 1–7 days")
    cap = natural(data["budgetFen"])
    snapshot = memory.read() if memory else None
    reasons = Counter()
    bounded = False
    required = set(data.get("required", []))
    schedules = {}
    for leg in data.get("legs", []):
        if not leg["source"].strip() or not leg["mode"].strip():
            raise ValueError("missing leg source")
        schedules.setdefault((leg["from"], leg["to"]), []).append(leg)

    def choices(a, b, at):
        if a == b:
            yield dict(source="same_point", mode="stay", minutes=0, feeFen=0, walkMeters=0)
            return
        for row in schedules.get((a, b), []):
            leave = instant(row["departure"]) if "departure" in row else at
            if leave >= at + timedelta(minutes=natural(row.get("buffer", 0))):
                yield row
        if provider and (a, b) not in schedules:
            for row in provider.choices(a, b, at):
                yield dict(row, source=provider.source)

    def rank(s):
        return (-len(required & s["seen"]), -s["value"], s["spent"], s["walk"], s["minutes"])

    states = [dict(seen=frozenset(), spent=0, value=0, walk=0, minutes=0, days=[])]
    previous = None
    for day in days:
        start, end = instant(day["start"]), instant(day["end"])
        if (end <= start or start.date() != end.date() or start.utcoffset() != end.utcoffset()
                or previous and (start <= previous[0] or start.date() <= previous[0].date()
                                 or previous[1] != day["from"])):
            raise ValueError("invalid day or disconnected overnight anchor")
        previous = end, day["to"]
        visits = day["visits"]
        if len(visits) > 6 or len({v["id"] for v in visits}) != len(visits):
            raise ValueError("up to six distinct candidates per day")
        fixed = natural(day["fixedFen"])
        buffer = natural(day["buffer"])
        limit = natural(day.get("budgetFen", cap))
        features = {}
        if snapshot:
            context = dict(owner=snapshot.owner, tripId=snapshot.trip_id, use="outing",
                           companions=day.get("companions", "solo"), at=start.isoformat())
            features = confirmed_features(context, snapshot.hypotheses, snapshot.bindings)
        options = {}
        for v in visits:
            if v["id"] in (day["from"], day["to"]):
                raise ValueError("use distinct visit and endpoint ids")
            graph = GRAPH.lookup(v, start.date())
            if graph["hold"] or v["feeFen"] is None:
                reasons["review" if graph["hold"] else "unknown_price"] += 1
                continue
            tags = {v["kind"], *(e["feature"] for e in graph["evidence"])}
            matches = sorted(tags.intersection(features))
            options[v["id"]] = dict(v, matches=matches, score=natural(v.get("value", 1)) + len(matches))
        mandatory = {v["id"] for v in visits if v.get("must") or v.get("appointment")}
        variants = []
        for count in range(min(3, len(options)) + 1):
            for group in permutations(options, count):
                if not mandatory.issubset(group):
                    continue
                paths = [(start, fixed, 0, [])]
                a = day["from"]
                for b in (*group, day["to"]):
                    expanded = []
                    for at, cost, walked, trace in paths:
                        for leg in choices(a, b, at):
                            if leg.get("feeFen") is None:
                                reasons["unknown_price"] += 1
                                continue
                            leave = instant(leg["departure"]) if "departure" in leg else at
                            arrive = leave + timedelta(minutes=natural(leg["minutes"]))
                            finish = arrive
                            price = cost + natural(leg["feeFen"])
                            walking = walked + natural(leg["walkMeters"])
                            step = dict(origin=a, destination=b, mode=leg["mode"], source=leg["source"],
                                        depart=leave.isoformat(), arrive=arrive.isoformat(),
                                        fareFen=leg["feeFen"], walkMeters=leg["walkMeters"])
                            if b in options:
                                v = options[b]
                                price += natural(v["feeFen"])
                                opens, closes = instant(v["opensAt"]), instant(v["closesAt"])
                                begin = max(arrive, opens) + timedelta(minutes=natural(v["queue"]))
                                if v.get("appointment"):
                                    first, last = map(instant, v["appointment"])
                                    begin = max(first, begin)
                                    if begin > last:
                                        reasons["appointment"] += 1
                                        continue
                                finish = begin + timedelta(minutes=natural(v["stay"]))
                                if finish > closes:
                                    reasons["closing"] += 1
                                    continue
                                step.update(place=v["place"], entry=begin.isoformat(), visitFen=v["feeFen"],
                                            finish=finish.isoformat(), matched=v["matches"])
                            if price > limit or walking > day.get("maxWalk", float("inf")):
                                reasons["day_limit"] += 1
                                continue
                            if finish + timedelta(minutes=buffer) > end:
                                reasons["deadline"] += 1
                                continue
                            expanded.append((finish, price, walking, trace + [step]))
                    if not expanded:
                        reasons["no_feasible_leg"] += 1
                        paths = []
                        break
                    expanded.sort(key=lambda x: (x[1], x[0], x[2]))
                    bounded |= len(expanded) > 64
                    paths, a = expanded[:64], b
                if paths:
                    finish, price, walked, trace = min(paths, key=lambda p: (p[1], p[2], p[0]))
                    variants.append((frozenset(group), sum(options[k]["score"] for k in group),
                                     dict(date=start.date().isoformat(), fixedFen=fixed, spentFen=price,
                                          walkMeters=walked, minutes=int((finish-start).total_seconds()//60),
                                          slack=int((end-finish).total_seconds()//60)-buffer, steps=trace)))
        best = {}
        for s in states:
            for group, score, route in variants:
                if group & s["seen"]:
                    continue
                total = s["spent"] + route["spentFen"]
                if total > cap:
                    reasons["trip_budget"] += 1
                    continue
                seen = group | s["seen"]
                entry = dict(seen=seen, spent=total, value=s["value"] + score,
                             walk=s["walk"] + route["walkMeters"], minutes=s["minutes"] + route["minutes"],
                             days=s["days"] + [route])
                # Keep cheaper paths even if a different day yielded a better interest score.
                signature = seen, entry["value"]
                if signature not in best or rank(entry) < rank(best[signature]):
                    best[signature] = entry
        bounded |= len(best) > 512
        states = sorted(best.values(), key=rank)[:512]
    if memory and memory.read() != snapshot:
        raise ValueError("MEMORY_CHANGED")
    feasible = [s for s in states if required <= s["seen"]]
    result = dict(status="blocked", bounded=bounded or "query_limit" in getattr(provider, "errors", ()),
                  source=data.get("source", "manual"), rejected=dict(reasons), budgetFen=cap,
                  errors=sorted(provider.errors) if provider else [])
    if feasible:
        best = min(feasible, key=rank)
        result.update(status="preview_only", days=best["days"], spentFen=best["spent"],
                      remainingFen=cap-best["spent"], walkMeters=best["walk"], score=best["value"])
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("--beijing", action="store_true", help="Use AMap for missing Beijing links")
    parser.add_argument("--memory-file", type=Path)
    parser.add_argument("--owner")
    parser.add_argument("--trip-id")
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8-sig"))
    provider = BeijingModes(data["points"], key("AMAP_WEB_KEY"), limit=48) if args.beijing else None
    if args.memory_file and not (args.owner and args.trip_id):
        parser.error("--memory-file requires --owner and --trip-id")
    memory = FileMemory(args.memory_file, args.owner, args.trip_id) if args.memory_file else None
    print(json.dumps(optimize(data, provider=provider, memory=memory), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
