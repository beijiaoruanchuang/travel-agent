"""Local visit constraints for pre-departure previews. No booking side effects."""
import re
from datetime import timedelta

from .city_walk import business_window
from .outing_intent import TAGS
from .providers import instant

CLOCK = r"(?:[01]?\d|2[0-3]):[0-5]\d"
EDIT = re.compile(
    rf"(.*?)(?:预约({CLOCK})(?:[-至到]({CLOCK}))?|营业({CLOCK})[-至到]({CLOCK})"
    r"|排队(增加|多了|减少)?(0|[1-9]\d{0,2})分钟|(解除预约限制|清除营业时间)|停留([1-9]\d{0,2})分钟)"
)


def visit_edit(text, state):
    match = EDIT.fullmatch(text.replace("：", ":"))
    if not match:
        return None
    name, first, last, opens, closes, delta, minutes, clear, stay = match.groups()
    if stay and not any(v["place"].replace(" ", "") == name for v in state["pick"]["visits"]):
        return None
    visits = state["pick"]["visits"]
    exact = [v for v in visits if v["place"].replace(" ", "") == name]
    candidates = exact or [v for v in visits if not name or TAGS.get(v["category"]) == name
                           or (v["category"] == "cafe" and name == "咖啡馆")]
    if len(candidates) != 1:
        raise ValueError("请指明当前路线中的一个地点。")
    pid = candidates[0]["sourceId"]
    if stay:
        kind = candidates[0]["category"]
        state["stays"][kind] = int(stay)
        return "stay:" + kind

    def stamp(clock):
        h, m = map(int, clock.split(":"))
        return state["start"].replace(hour=h, minute=m, second=0, microsecond=0)

    if clear:
        field = "bookings" if clear == "解除预约限制" else "hours"
        if pid not in state[field]:
            raise ValueError("没有对应的手动时间限制。")
        del state[field][pid]
    elif minutes is not None:
        field = "queues"
        queue = int(minutes)
        if delta:
            queue = state[field].get(pid, 0) + (-queue if delta == "减少" else queue)
        if not 0 <= queue <= 999:
            raise ValueError("请核对排队时长。")
        state[field][pid] = queue
    else:
        field = "bookings" if first else "hours"
        start, end = stamp(first or opens), stamp(last or closes or first)
        if end < start or (opens and start == end):
            raise ValueError("请提供同一天内有效的时间段。")
        state[field][pid] = (start, end)
    return field + ":" + pid


def apply_window(stop, state):
    """Compile earliest/latest admission to v1 bounds for a fixed queue and stay."""
    pid = stop["stopId"]
    stop["queue"] = state["queues"].get(pid, 0)
    if pid in state["hours"]:
        opens, closes = state["hours"][pid]
        stop.update(opensAt=opens.isoformat(), closesAt=closes.isoformat())
    if pid not in state["bookings"]:
        return
    start, end = state["bookings"][pid]
    stop["admission"] = [start.isoformat(), end.isoformat()]
    stop["venueClosesAt"] = stop.get("closesAt")
    if pid in state["hours"]:
        stop["manualHours"] = [t.isoformat() for t in state["hours"][pid]]
    if start == end:
        stop["appointment"] = start.isoformat()
        return
    # begin = max(arrival + queue, opening + queue, start).
    # departure <= end + stay is equivalent to begin <= end.
    lower = start - timedelta(minutes=stop["queue"])
    upper = end + timedelta(minutes=stop["stay"])
    if "opensAt" in stop:
        lower = max(lower, instant(stop["opensAt"]))
    if "closesAt" in stop:
        upper = min(upper, instant(stop["closesAt"]))
    stop.update(opensAt=lower.isoformat(), closesAt=upper.isoformat())


def visit_details(visit, item, state, stage):
    pid = visit["sourceId"]
    if pid in state["bookings"]:
        first, last = state["bookings"][pid]
        visit["admission"] = [first.strftime("%H:%M"), last.strftime("%H:%M")]
        visit["entryMargin"] = int((last - instant(stage["begin"])).total_seconds() // 60)
    if pid in state["hours"]:
        first, last = state["hours"][pid]
        visit["hoursSource"] = "手动填写"
    else:
        hours = business_window(item, state["start"])
        if not hours:
            return
        first, last = instant(hours["opensAt"]), instant(hours["closesAt"])
        visit["hoursSource"] = "地图当日参考"
    visit["openingHours"] = [first.strftime("%H:%M"), last.strftime("%H:%M")]
