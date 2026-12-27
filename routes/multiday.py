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
from .route_risks import DelayCheck
from .transit import BeijingModes


def optimize(data, *, provider=None, memory=None):
    days = data["days"]
    if not 1 <= len(days) <= 7:
        raise ValueError("expected 1–7 days")
    cap = natural(data["budgetFen"])
    snapshot = memory.read() if memory else None
    reasons = Counter()
    conflicts = {}

    def conflict(kind, stop, excess, **details):
        key = start.date().isoformat(), stop, kind
        if key not in conflicts or conflicts[key]["excess"] > excess:
            conflicts[key] = dict(date=key[0], stopId=stop, kind=kind, excess=excess, **details)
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
            if row.get("cancelled") is True:
                reasons["cancelled"] += 1
                continue
            leave = instant(row["departure"]) if "departure" in row else at
            if leave >= at + timedelta(minutes=natural(row.get("buffer", 0))):
                yield row
            else:
                reasons["missed_connection"] += 1
                conflict("missed_connection", a, row.get("buffer", 0) - int((leave-at).total_seconds()//60),
                         destination=b, departure=leave.isoformat())
        if provider and (a, b) not in schedules:
            for row in provider.choices(a, b, at):
                yield dict(row, source=provider.source)

    def rank(s):
        return (-len(required & s["seen"]), -s["value"], s["objective"], s["spent"], s["walk"], s["minutes"])

    states = [dict(seen=frozenset(), spent=0, value=0, objective=(), walk=0, minutes=0, days=[])]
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
        mandatory = {v["id"] for v in visits if v.get("must") or v.get("appointment") or v.get("selectedDate")}
        arrangement = day.get("arrangement")
        mode = arrangement["mode"] if arrangement else "auto"
        if arrangement:
            selected = tuple(arrangement["ids"])
            if mode not in ("manual", "fast", "less_walk") or len(selected) != len(set(selected)):
                raise ValueError("INVALID_ARRANGEMENT")
            mandatory.update(selected)
            options = {k: options[k] for k in selected if k in options}
        variants = []
        for count in range(min(3, len(options)) + 1):
            for group in permutations(options, count):
                if not mandatory.issubset(group) or mode == "manual" and group != selected:
                    continue
                paths = [(start, fixed + natural(day.get("incurredFen", 0)),
                          natural(day.get("walkedMeters", 0)), [])]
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
                            if "departure" in leg:
                                step.update(connectionMargin=int((leave-at).total_seconds()//60)-leg.get("buffer", 0))
                            if b in options:
                                v = options[b]
                                price += natural(v["feeFen"])
                                opens, closes = instant(v["opensAt"]), instant(v["closesAt"])
                                begin = max(arrive, opens) + timedelta(minutes=natural(v["queue"]))
                                if v.get("appointment"):
                                    first, last = map(instant, v["appointment"])
                                    if last < first:
                                        raise ValueError("invalid appointment")
                                    begin = max(first, begin)
                                    step["appointmentMargin"] = int((last-begin).total_seconds()//60)
                                    if begin > last:
                                        conflict("appointment", b, -step["appointmentMargin"], latest=last.isoformat())
                                        reasons["appointment"] += 1
                                        continue
                                finish = begin + timedelta(minutes=natural(v["stay"]))
                                if finish > closes:
                                    conflict("closing", b, -int((closes-finish).total_seconds()//60))
                                    reasons["closing"] += 1
                                    continue
                                step.update(place=v["place"], entry=begin.isoformat(), visitFen=v["feeFen"],
                                            finish=finish.isoformat(), matched=v["matches"],
                                            wait=int((begin-arrive).total_seconds()//60)-v["queue"],
                                            closingMargin=int((closes-finish).total_seconds()//60))
                            if price > limit or walking > day.get("maxWalk", float("inf")):
                                if price > limit:
                                    conflict("budgetFen", b, price-limit)
                                if walking > day.get("maxWalk", float("inf")):
                                    conflict("walkMeters", b, walking-day["maxWalk"])
                                reasons["day_limit"] += 1
                                continue
                            if finish + timedelta(minutes=buffer) > end:
                                conflict("deadline", b, buffer-int((end-finish).total_seconds()//60))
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
                if paths and mode not in ("fast", "less_walk"):
                    paths = [min(paths, key=lambda p: (p[1], p[2], p[0]))]
                for finish, price, walked, trace in paths:
                    variants.append((frozenset(group), sum(options[k]["score"] for k in group),
                                     dict(date=start.date().isoformat(), start=day["start"], end=day["end"],
                                          buffer=buffer, fixedFen=fixed, spentFen=price,
                                          walkMeters=walked, minutes=int((finish-start).total_seconds()//60),
                                          slack=int((end-finish).total_seconds()//60)-buffer, steps=trace)))
        best = {}
        for s in states:
            for group, score, route in variants:
                if group & s["seen"]:
                    continue
                total = s["spent"] + route["spentFen"]
                if total > cap:
                    conflict("tripBudgetFen", day["to"], total-cap)
                    reasons["trip_budget"] += 1
                    continue
                seen = group | s["seen"]
                entry = dict(seen=seen, spent=total, value=s["value"] + score,
                             objective=s["objective"] + (route["minutes"] if mode == "fast" else
                                                         route["walkMeters"] if mode == "less_walk" else 0,),
                             walk=s["walk"] + route["walkMeters"], minutes=s["minutes"] + route["minutes"],
                             days=s["days"] + [route])
                # Keep cheaper paths even if a different day yielded a better interest score.
                signature = seen, entry["value"], entry["objective"]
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
        for day in best["days"]:
            risk = DelayCheck()
            for step in day["steps"]:
                pid = step["destination"]
                if "connectionMargin" in step:
                    risk.add(step["origin"], "connection", step["connectionMargin"])
                    # Check subsequent delays independently from this departure.
                    risk.wait = 0
                risk.wait += step.get("wait", 0)
                for kind in ("appointment", "closing"):
                    if kind+"Margin" in step:
                        risk.add(pid, kind, step[kind+"Margin"])
            risk.add(pid, "return", day["slack"])
            day["risk"] = risk.report()
        result.update(status="preview_only", days=best["days"], spentFen=best["spent"],
                      remainingFen=cap-best["spent"], walkMeters=best["walk"], score=best["value"])
    elif conflicts:
        result["conflictHints"] = list(conflicts.values())[:12]
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("--beijing", action="store_true", help="Use AMap for missing Beijing links")
    parser.add_argument("--memory-file", type=Path)
    parser.add_argument("--owner")
    parser.add_argument("--trip-id")
    parser.add_argument("--trip-db", type=Path, help="Review and explicitly adopt the dated proposal")
    events = parser.add_mutually_exclusive_group()
    events.add_argument("--leave-stop", nargs=2, metavar=("STOP_ID", "DEPARTURE"))
    events.add_argument("--finish-day", nargs=3, metavar=("ANCHOR_ID", "ARRIVAL", "TOTAL_FEN"))
    parser.add_argument("--variable-fen", type=int, help="Cumulative today, excluding fixed charges")
    parser.add_argument("--walked-meters", type=int)
    parser.add_argument("--visited", nargs="*", default=[])
    parser.add_argument("--ready-at")
    parser.add_argument("--operation-id")
    args = parser.parse_args()
    if (args.leave_stop or args.finish_day) and not (args.trip_db and args.operation_id):
        parser.error("progress requires --trip-db and a reusable --operation-id")
    if (args.variable_fen is not None or args.walked_meters is not None) and not args.leave_stop:
        parser.error("variable costs and walking apply to --leave-stop")
    if (args.ready_at or args.visited) and not args.finish_day:
        parser.error("ready time and visited stops apply to --finish-day")
    data = json.loads(args.input.read_text(encoding="utf-8-sig"))
    if (args.memory_file or args.trip_db) and not (args.owner and args.trip_id):
        parser.error("memory or storage requires --owner and --trip-id")
    token = key("AMAP_WEB_KEY") if args.beijing else None
    def factory():
        return BeijingModes(data["points"], token, limit=48) if args.beijing else None
    memory = FileMemory(args.memory_file, args.owner, args.trip_id) if args.memory_file else None
    if not args.trip_db:
        print(json.dumps(optimize(data, provider=factory(), memory=memory), ensure_ascii=False, indent=2))
        return
    from uuid import uuid4
    from .agent_runtime import agent_type
    from .trip_cli import TripCommands, summary
    from .trip_store import TripStore
    with agent_type() as Service:
        service = Service()
        agent = TripCommands.multiday(service, TripStore(args.trip_db), args.owner, args.trip_id,
                                      data, memory=memory, provider_factory=factory)
        scope = dict(owner=args.owner, tripId=args.trip_id, baseRevision=service.revision,
                     tripRevision=agent.current()["revision"])
        if args.leave_stop or args.finish_day:
            current = agent.current()
            trip = current["trip"]
            if not trip or trip.get("kind") != "multiday":
                parser.error("no saved multi-day itinerary")
            if current.get("operationId") == args.operation_id:
                parser.error("此操作已保存，重开时请去掉进度参数。")
            if trip["status"] == "finished":
                parser.error("行程已结束。")
            request = dict(scope, operationId=args.operation_id)
            if args.leave_stop:
                request.update(stopId=args.leave_stop[0], departure=args.leave_stop[1])
                if args.variable_fen is not None:
                    request["variableFen"] = args.variable_fen
                if args.walked_meters is not None:
                    request["walkMeters"] = args.walked_meters
                agent.execute("leaveStop", request)
            else:
                day = trip["route"]["days"][len(trip["progress"])]
                anchor, arrival, total = args.finish_day
                request.update(date=day["date"], anchor=anchor, arrival=arrival,
                               spentFen=natural(int(total)), visited=args.visited)
                if args.ready_at:
                    request["readyAt"] = args.ready_at
                agent.execute("finishDay", request)
            current = agent.current()
            print(summary(current))
            if current["trip"]["status"] == "finished":
                return
            scope["tripRevision"] = current["revision"]
        result = agent.execute("suggest", dict(scope, operationId=uuid4().hex))["data"]
        proposal = result["proposal"]
        print(json.dumps(proposal["route"], ensure_ascii=False, indent=2))
        from .day_edits import describe, parse_edit, explain, ERROR_MESSAGES
        if not result["canAdopt"]:
            print("无法继续排程，已报告的进度保留。", explain(proposal["route"]))
        while result["canAdopt"]:
            print(*describe(proposal["route"], result["dayChanges"]), sep="\n")
            try:
                text = input("输入第1天省时、第1天少走路、第1天第1站移到第2天第2站、恢复自动排序、确认采纳或退出 > ").strip()
            except EOFError:
                break
            if not text or text == "退出":
                break
            req = dict(scope, operationId=uuid4().hex, proposalId=proposal["proposalId"])
            if text == "确认采纳":
                agent.execute("revisePlan", dict(req, adopt=True, confirmationId=proposal["confirmationId"]))
                print(summary(agent.current()))
                break
            try:
                edits = parse_edit(text, proposal["route"])
                preview = agent.execute("revisePlan", dict(req, arrange=edits))["data"]
            except ValueError as exc:
                print("未修改", ERROR_MESSAGES.get(str(exc), str(exc)))
                continue
            if not preview["canAdopt"]:
                rejected = preview["rejectedEdit"]
                print("无法按要求调整，保留原方案。", explain(rejected))
                continue
            result, proposal = preview, preview["proposal"]


if __name__ == "__main__":
    main()
