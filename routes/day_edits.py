"""Apply explicit calendar edits to trusted options and compare dated previews."""
from collections import Counter
import re


ERROR_MESSAGES = {
    "INVALID_POSITION": "请核对原站序和目标站序。",
    "INVALID_OR_COMPLETED_DAY": "请选行程中尚未结束的一天。",
    "INVALID_DAY_ORDER": "每天最多安排三个中途站，请先移出一站。",
    "UNAVAILABLE_OR_LOCKED_DATE": "有锁定站或缺少目标日期的地点资料，请保留原日期或补齐资料。",
    "TRIP_REVISION_CONFLICT": "行程已更新，请重新打开后再改。",
    "UNKNOWN_OR_STALE_PROPOSAL": "预览已失效，请重新规划。",
}


def explain(rejected):
    hints = rejected.get("conflictHints", [])
    if not hints:
        if "unknown_price" in rejected.get("rejected", {}):
            return "缺少可核验的费用，请先补齐票价或门票。"
        return "没有找到可行组合，请核对站间交通和时间限制。"
    hint = hints[0]
    kind, excess = hint["kind"], hint["excess"]
    if kind in ("budgetFen", "tripBudgetFen"):
        detail = f"超出预算 {excess/100:g} 元"
    elif kind == "walkMeters":
        detail = f"超出步行限制 {excess} 米"
    else:
        label = {"appointment": "预约入场", "closing": "闭馆", "deadline": "返程",
                 "missed_connection": "换乘"}[kind]
        detail = f"{label}时间不足，还差 {excess} 分钟"
    return f"试排中发现 {hint['date']} 的 {hint['stopId']} {detail}。"


def stops(day):
    return [step["destination"] for step in day["steps"] if "place" in step]


def drag(route, source, position, target, index):
    """One-based final positions as displayed by the itinerary."""
    days = route["days"]
    if not all(type(n) is int and n > 0 for n in (source, position, target, index)):
        raise ValueError("INVALID_POSITION")
    if not all(route.get("completedDays", 0) < n <= len(days) for n in (source, target)):
        raise ValueError("INVALID_OR_COMPLETED_DAY")
    selected = {n: stops(days[n-1]) for n in (source, target)}
    if position > len(selected[source]):
        raise ValueError("INVALID_POSITION")
    pid = selected[source].pop(position-1)
    if index > len(selected[target])+1:
        raise ValueError("INVALID_POSITION")
    selected[target].insert(index-1, pid)
    return [dict(date=days[n-1]["date"], ids=items) for n, items in selected.items()]


def parse_edit(text, route):
    if text == "恢复自动排序":
        return "reset"
    match = re.fullmatch(r"第([1-7])天(省时|少走路)", text)
    if match and int(match[1]) <= len(route["days"]):
        day = route["days"][int(match[1])-1]
        return [dict(date=day["date"], mode="fast" if match[2] == "省时" else "less_walk")]
    match = re.fullmatch(r"第([1-7])天第([1-3])站移到第([1-7])天第([1-3])站", text)
    if match:
        return drag(route, *map(int, match.groups()))
    raise ValueError("请按示例填写天数和站序。")


def describe(route, changes):
    for i, day in enumerate(route["days"], 1):
        places = [s["place"] for s in day["steps"] if "place" in s]
        order = " → ".join(places) if places else "直达终点"
        if day.get("reportedStops"):
            last = day["reportedStops"][-1]
            yield f"已于 {last['departure'][11:16]} 离开{last['place']}，下列站序仅列剩余行程。"
            if last["variableFenEstimated"] or last["walkMetersEstimated"]:
                yield "  当天未填的已用费用或步行距离沿用计划估算。"
        if i <= route.get("completedDays", 0):
            yield f"第{i}天 已结束，原计划 {order}"
            continue
        yield (f"第{i}天 {day['date']}  {order}  {day['steps'][-1]['arrive'][11:16]} 到终点，"
               f"余量 {day['slack']} 分钟，步行 {day['walkMeters']} 米，预计 {day['spentFen']/100:g} 元")
        for change in changes:
            if day["date"] == change["date"]:
                for service in change["connections"]:
                    yield (f"  {service['origin']} → {service['destination']} 建议班次由 "
                           f"{service['before'][11:16]} 改为 {service['after'][11:16]}，请自行核对余票。")
                yield (f"  余量 {change['slackMinutes']:+} 分钟，步行 {change['walkMeters']:+} 米，"
                       f"费用 {change['spentFen']/100:+g} 元")
        risk = day["risk"]["critical"]
        if risk["delayCapacity"] < 30:
            label = {"connection": "换乘", "return": "返程", "appointment": "预约", "closing": "闭馆"}[risk["kind"]]
            yield f"  留意{label}，可承受延误 {risk['delayCapacity']} 分钟。"
    yield f"总计 {route['spentFen']/100:g} 元，预算剩余 {route['remainingFen']/100:g} 元"


def arrange(data, route, edits, completed):
    if not isinstance(edits, list) or not edits or not route.get("days"):
        raise ValueError("REVIEW_DAYS_FIRST")
    days = {day["start"][:10]: day for day in data["days"][completed:]}
    existing = {day["date"]: stops(day) for day in route["days"][completed:]}
    updates = {}
    for edit in edits:
        if not isinstance(edit, dict) or set(edit) - {"date", "mode", "ids"}:
            raise ValueError("INVALID_DAY_EDIT")
        date, mode = edit.get("date"), edit.get("mode", "manual")
        if not isinstance(date, str) or date not in days or date in updates:
            raise ValueError("INVALID_OR_COMPLETED_DAY")
        if mode not in ("manual", "fast", "less_walk"):
            raise ValueError("INVALID_DAY_MODE")
        ids = edit.get("ids", existing[date])
        if not isinstance(ids, list) or len(ids) > 3 or not all(isinstance(k, str) for k in ids):
            raise ValueError("INVALID_DAY_ORDER")
        available = {v["id"] for v in days[date]["visits"]}
        locked = {v["id"] for v in days[date]["visits"] if v.get("appointment") or v.get("must")}
        locked.difference_update(s["stopId"] for day in route["days"] if day["date"] == date
                                 for s in day.get("reportedStops", []))
        if not locked.issubset(ids) or not set(ids) <= available:
            raise ValueError("UNAVAILABLE_OR_LOCKED_DATE")
        updates[date] = dict(mode=mode, ids=ids)
    if Counter(k for d in updates for k in existing[d]) != Counter(
            k for item in updates.values() for k in item["ids"]):
        raise ValueError("DAY_EDIT_LOST_OR_DUPLICATED_STOP")
    for date, edit in updates.items():
        days[date]["arrangement"] = edit
        for visit in days[date]["visits"]:
            visit.pop("selectedDate", None)


def impact(before, after):
    result = []
    for a, b in zip(before.get("days", []), after.get("days", [])):
        if a == b:
            continue
        reported = {e["stopId"] for e in b.get("reportedStops", [])}
        old = {(s["origin"], s["destination"]): s["depart"] for s in a["steps"] if "connectionMargin" in s}
        connections = []
        for step in b["steps"]:
            origin, dest = step["origin"], step["destination"]
            prior = old.get((origin, dest))
            if prior and "connectionMargin" in step and prior != step["depart"]:
                connections.append(dict(origin=origin, destination=dest, before=prior, after=step["depart"]))
        result.append(dict(date=b["date"], previous=[k for k in stops(a) if k not in reported],
                           order=stops(b), connections=connections,
                           arrivalBefore=a["steps"][-1]["arrive"], arrivalAfter=b["steps"][-1]["arrive"],
                           walkMeters=b["walkMeters"]-a["walkMeters"], spentFen=b["spentFen"]-a["spentFen"],
                           slackMinutes=b["slack"]-a["slack"], riskBefore=a["risk"]["level"],
                           riskAfter=b["risk"]["level"]))
    return result
