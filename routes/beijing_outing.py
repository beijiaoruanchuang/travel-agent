"""End-to-end Beijing preview. Live public map data and explicit demo assumptions."""
import argparse
import getpass
import json
import os
import re
import sys
import time
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from itertools import permutations

from .beijing_mixed import station
from .beijing_places import nearby
from .city_walk import business_window, discover
from .experience_graph import GRAPH
from .personalized import _resolve, transport
from .route_view import disruption
from .providers import instant
from .transit import BEIJING, BeijingModes
from .outing_intent import TAGS, Clarify, extract, timing
from .outing_evidence import add_options, notes, reviewer

REQUEST = "明天下午想在什刹海附近逛逛，四点前赶到北京南站"


def schedule(sentence, now):
    """Narrow demo grammar. Do not silently discard extra user constraints."""
    match = re.fullmatch(r"(今天|明天)下午想在什刹海附近逛逛[，,]([一二三四五六]|1[3-8]|[1-6])点前赶到北京南站[。！]?",
                         sentence.strip())
    if not match:
        raise ValueError("unsupported_request")
    day, hour = match.groups()
    value = int(hour) if hour.isdecimal() else "一二三四五六".index(hour) + 1
    start = (now + timedelta(days=int(day == "明天"))).replace(hour=14, minute=0, second=0, microsecond=0)
    deadline = start.replace(hour=value + 12 if value < 12 else value)
    if day == "今天":
        start = max(start, now.replace(second=0, microsecond=0) + timedelta(minutes=1))
    if start >= deadline:
        raise ValueError("departure_after_deadline")
    return start, deadline


class LocalWalk:
    """Only the final station leg considers motorized transport."""
    def __init__(self, provider):
        self.provider = provider
        self.source = provider.source

    def choices(self, a, b, at):
        return self.provider.choices(a, b, at, walking_only=b != "station")


def preview(plan, context, items, provider, hypotheses, bindings, *, intent=None):
    intent = intent or {}
    must = {k for k in (*TAGS, "place") if intent.get(k) == "must"}
    wishes = {k for k in (*TAGS, "place") if intent.get(k) == "wish"}
    prefer = intent.get("prefer")
    features = _resolve(plan, context, hypotheses, bindings)
    start = instant(plan["departure"])
    evidence = {k: GRAPH.lookup(item, start.date()) for k, item in items.items()}
    keys = [k for k in items if not evidence[k]["hold"] and intent.get(items[k]["kind"]) != "avoid"]
    if len(keys) > 3:
        raise ValueError("最多支持三个中途站。")
    pool, trials = [], []
    for n in range(len(keys) + 1):
        for group in permutations(keys, n):
            kinds = {items[k]["kind"] for k in group}
            if not must <= kinds or not set(context.get("retain", ())).issubset(group):
                continue
            if context.get("sequence") and tuple(context["sequence"]) != group:
                continue
            order = [context.get("originId", "start"), *group, "station"]
            result = transport(dict(plan, order=order), LocalWalk(provider), context, hypotheses, bindings,
                               prefer=None if prefer == "none" else prefer, max_walk=context.get("maxWalk"))
            choice = result["suggestion"]
            names = [intent.get("origin", "万宁桥"), *(items[k]["place"] for k in group),
                     intent.get("destination", "北京南站")]
            trial = dict(names=names, rejected=result["rejected"])
            trials.append(trial)
            if not choice:
                trial["reason"] = result["reason"]
                continue
            route = choice["route"]
            trial["slack"] = route["slack"]
            tags = {items[k]["kind"] for k in group}
            tags.update(edge["feature"] for k in group for edge in evidence[k]["evidence"])
            matches = sorted(tags & features.keys())
            # Prioritize a local visit, then supported interests. Avoid adding a
            # second stop merely to fill spare time.
            priority = result["decision"]["preference"]
            metric = {"fast": -route["slack"], "less_walk": choice["walkMeters"],
                      "few_transfers": choice["transfers"]}[priority]
            first_match = next((i for i, k in enumerate(group)
                                if items[k]["kind"] in features or any(
                                    e["feature"] in features for e in evidence[k]["evidence"])), len(keys))
            rank = (not group, -len(wishes & kinds), -len(matches), metric,
                    -route["slack"], choice["walkMeters"], first_match, group)
            if context.get("repair"):
                rank = (metric, *rank)
            elif context.get("previous"):
                loss = disruption(context["previous"], group)
                rank = (*rank[:3], loss[0], loss[1], metric, loss[2], *rank[4:])
            visits = [dict(place=items[k]["place"], category=items[k]["kind"],
                           sourceId=k, evidence=evidence[k]["evidence"],
                           reference=GRAPH.reference(items[k], start.date()),
                           requested=intent.get(items[k]["kind"], "none")) for k in group]
            pool.append((rank, dict(names=names, visits=visits, **choice,
                                    decision=result["decision"], basis=[features[t] for t in matches],
                                    arrival=route["timeline"][-1]["arrival"],
                                    reason="direct_return" if not group else
                                    "confirmed_interest" if matches else "local_visit")))
    pool.sort(key=lambda row: row[0])
    selected = {v["category"] for v in pool[0][1]["visits"]} if pool else set()
    return dict(status="preview_only", suggestion=pool[0][1] if pool else None,
                unmetWishes=sorted(wishes - selected),
                unmetRequired=sorted(must) if not pool else [],
                alternative=pool[1][1] if len(pool) > 1 else None, trials=trials)


def demo(key, sentence=REQUEST, *, intent=None, review=None):
    if intent:
        timing(intent, datetime.now(BEIJING))
    dynamic = intent and ("origin" in intent or any(k in intent for k in TAGS.keys() - {"bookstore", "cafe"}))
    discovery = nearby(intent, key) if dynamic else discover(key, quick=True)
    if "reason" in discovery:
        return discovery
    start, deadline = (timing(intent, discovery["now"]) if intent else schedule(sentence, discovery["now"]))
    if dynamic:
        end = discovery["anchors"]["station"]
    else:
        time.sleep(1.1)
        end = station(key)
    if not end:
        return dict(reason="unmatched_station", suggestion=None)
    items = discovery["items"]
    points = dict(start=discovery["anchors"]["start"], station=end)
    points.update({k: v["point"] for k, v in items.items()})
    provider = BeijingModes(points, key, limit=12)
    plan, context = outing_plan(discovery, items, start, deadline)
    memory = dict(owner="demo", tripId="outing", hypothesisId="synthetic-interest", status="enabled",
                  confirmed=True, revision=1, scope="this_trip", useScope="outing",
                  companionScope="solo", evidenceIds=["synthetic"])
    def run(tag=None, revoked=False):
        bindings = [dict(owner="demo", hypothesisId="synthetic-interest", revision=1,
                         feature=tag, label=tag)] if tag else []
        snapshot = [dict(memory, status="disabled" if revoked else "enabled")] if tag else []
        return preview(plan, context, items, provider, snapshot, bindings, intent=intent)

    base = run()
    if review:
        review.attach(base["suggestion"], items)
    comparisons = {t: run(t)["suggestion"] for t in ("bookstore", "cafe")}
    comparisons["revoked"] = run("bookstore", True)["suggestion"]
    return dict(**base, comparisons=comparisons, request=sentence, source=provider.source, intent=intent,
                searchRows=discovery["searchRows"], searchErrors=discovery["searchErrors"],
                shortlisted=len(items), queries=len(provider.cache), errors=sorted(provider.errors),
                assumptions=dict(syntheticMemory=True, departure=plan["departure"], deadline=plan["deadline"],
                                 stay=20, queue=0, stationBuffer=plan["buffer"],
                                 origin=discovery.get("origin", "万宁桥"),
                                 verify=["hours", "entrance", "fees", "queue", "station_access"]))


def outing_plan(discovery, items, start, deadline):
    stops = [dict(stopId=k, stay=20 if k in items else 0, queue=0, locked=k not in items,
                  openingKnown=False, feeFen=None, **business_window(items.get(k, {}), start))
             for k in ["start", *items, "station"]]
    context = dict(owner="demo", tripId="outing", use="outing", companions="solo", at=start.isoformat())
    plan = dict(version=1, owner="demo", tripId="outing", baseRevision=0, mode="mixed",
                origin="manual", departure=start.isoformat(), deadline=deadline.isoformat(),
                buffer=30 if discovery.get("rail", True) else 10, completed=[], stops=stops, budgetFen=None)
    return plan, context


def summary(output):
    if "assumptions" not in output:
        if output.get("reason") == "ambiguous":
            hints = [" ".join(str(o[k]) for k in ("district", "address") if o[k]) for o in output["options"]]
            return f"{output['name']} 有多个同名地点，请在名称前加行政区或补充分店名。\n" + "\n".join(hints)
        if output.get("reason") == "search_failed":
            return "地点检索服务暂不可用，未生成路线。"
        return "未能确认起点或终点，请核对地图地点。"
    settings = output["assumptions"]
    source = "高德地图估时" if output["source"] == BeijingModes.source else "模拟交通数据"
    lines = [output["request"], f"北京演示 · {source}，模拟偏好与停留条件",
             f"{settings['origin']} {settings['departure'][11:16]} 出发，每站停留 20 分钟，假设无需排队，"
             f"预留 {settings['stationBuffer']} 分钟缓冲。"]
    base = output["suggestion"]
    if output.get("intent"):
        intent = output["intent"]
        labels = {"must": "必去", "avoid": "不去", "wish": "想去"}
        preferences = {"fast": "最快到达", "less_walk": "少走路", "few_transfers": "少换乘"}
        details = [labels[intent[k]] + word for k, word in TAGS.items() if intent.get(k) in labels]
        if intent["prefer"] in preferences:
            details.append(preferences[intent["prefer"]])
        lines.append("本次要求 · " + "、".join([settings["deadline"][:16].replace("T", " ") + " 前到站", *details]))
    if not base:
        if output.get("unmetRequired"):
            missing = "、".join(TAGS[k] for k in output["unmetRequired"])
            return "\n".join(lines + [f"没有找到既能去{missing}又满足到站时间的路线，已保留必去要求。"])
        return "\n".join(lines + ["目前没有查到满足时间要求的完整路线。"])
    for label, pick in [("默认", base), ("偏好书店", output["comparisons"]["bookstore"]),
                        ("偏好咖啡馆", output["comparisons"]["cafe"]),
                        ("撤销书店偏好", output["comparisons"]["revoked"])]:
        if output.get("intent") and label != "默认":
            continue
        if not pick:
            continue
        if label != "默认" and pick["names"] == base["names"]:
            lines.append(f"{label} · 与默认路线相同")
            continue
        lines.append(("推荐" if output.get("intent") else label) + " · " + " → ".join(pick["names"]))
        fare = "票价待核实" if pick["fareFen"] is None else f"预计交通费 {pick['fareFen']/100:g} 元"
        lines.append(f"预计 {pick['arrival'][11:16]} 到站，步行 {pick['walkMeters']} 米，"
                     f"{fare}，扣除缓冲还余 {pick['route']['slack']} 分钟。")
        for leg in pick["route"]["legs"]:
            for line in leg["lines"]:
                lines.append(f"  {line['line']} · {line['board']} → {line['alight']}")
    if output.get("unmetWishes"):
        missing = "、".join(TAGS[k] for k in output["unmetWishes"])
        lines.append(f"可选体验 {missing} 未能安排，当前候选中没有找到合适组合。")
    lines.extend(notes(base))
    if output["errors"] or output["searchErrors"]:
        lines.append("部分地图结果不可用，比较范围有限。")
    lines.append("营业、排队、入口及到达终点后的耗时需另行核实。")
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--request", default=REQUEST)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--understand", action="store_true", help="Send the request text to SiliconFlow")
    add_options(parser)
    args = parser.parse_args()
    intent = None
    model_key = None
    if args.understand:
        from .evidence_cli import key
        try:
            model_key = key("SILICONFLOW_API_KEY")
            intent = extract(args.request, model_key)
            timing(intent, datetime.now(BEIJING))
        except Clarify as exc:
            sys.exit(str(exc))
    review = reviewer(args, parser, model_key)
    token = os.getenv("AMAP_WEB_KEY") or (getpass.getpass("AMap Web key: ") if sys.stdin.isatty() else "")
    if not token.strip():
        sys.exit("missing key")
    try:
        with redirect_stdout(sys.stderr):
            output = demo(token.strip(), args.request, intent=intent, review=review)
    except ValueError as exc:
        sys.exit(str(exc))
    print(json.dumps(output, ensure_ascii=False, indent=2) if args.json else summary(output))
    if not output.get("suggestion"):
        sys.exit(1)
