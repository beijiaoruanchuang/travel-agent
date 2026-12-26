"""User-declared progress in a single outing. Does not write visit history to B."""
import re
from datetime import timedelta

from .outing_intent import TAGS
from .providers import instant


def progress_command(text):
    parts = re.split(r"[，,]", text.strip().rstrip("。"))
    head = parts.pop(0).strip()
    absolute = re.fullmatch(r"([01]?\d|2[0-3])[:：]([0-5]\d)离开(.+)", head)
    relative = re.fullmatch(r"(?:我)?(?:已经|已)?(?:逛完|离开|参观完)(.+?)了?", head)
    if not (absolute or relative):
        return None
    if absolute:
        name = absolute[3]
        time = int(absolute[1]), int(absolute[2])
        offset = None
    else:
        name = relative[1]
        time = None
        shift = parts.pop(0).strip() if parts else ""
        delay = re.fullmatch(r"(?:比预计)?(晚了?|早了?)(\d{1,3})分钟", shift)
        if not delay and shift != "准时":
            raise ValueError("请给出离开时间，例如“15:20离开博物馆”或“逛完博物馆，晚了20分钟”。")
        offset = int(delay[2]) * (1 if delay[1].startswith("晚") else -1) if delay else 0
    prefer = None
    if parts:
        prefer = {"有点累": "less_walk", "现在有点累": "less_walk", "少走路": "less_walk",
                  "少换乘": "few_transfers", "最快到达": "fast"}.get(parts[0].strip())
        if len(parts) > 1 or not prefer:
            raise ValueError("离站时可同时指定少走路、少换乘或最快到达。")
    return name, time, offset, prefer


def advance(draft, command):
    name, time, offset, prefer = command
    pick = draft["pick"]
    if pick.get("blocked") or not pick["visits"]:
        raise ValueError("当前没有可完成的中途站。")
    visit = pick["visits"][0]
    pid, kind = visit["sourceId"], visit["category"]
    if name not in (visit["place"], TAGS.get(kind), "第一站", "这一站"):
        raise ValueError(f"请按当前顺序确认离站，下一站为{visit['place']}。")
    expected = instant(pick["route"]["timeline"][0]["departure"])
    actual = (expected.replace(hour=time[0], minute=time[1]) if time
              else expected + timedelta(minutes=offset))
    if actual <= draft["start"] or actual.date() != draft["start"].date():
        raise ValueError("离站时间须在上次出发之后且在同一天。")
    draft["progress"].append(dict(sourceId=pid, place=visit["place"], departure=actual.isoformat(),
                                  delayMinutes=int((actual - expected).total_seconds() / 60)))
    draft["start"] = actual
    draft["intent"].update(origin=visit["place"], **{kind: "none"})
    if prefer:
        draft["intent"]["prefer"] = prefer
    draft["active"].remove(pid)
    draft["excluded"].add(pid)
    draft["sequence"] = tuple(k for k in draft["sequence"] if k != pid)
    draft["stays"].pop(kind, None)
    for field in ("hours", "bookings", "queues"):
        draft[field].pop(pid, None)
    # A walking cap covers the whole outing. Debit the planned leg until measured data exists.
    if draft["maxWalk"] is not None:
        draft["maxWalk"] = max(0, draft["maxWalk"] - pick["route"]["legs"][0]["walkMeters"])


def direct_return(draft, confirmed):
    protected = [v["place"] for v in draft["pick"]["visits"]
                 if v["sourceId"] in draft["bookings"] or draft["intent"].get(v["category"]) == "must"]
    if protected and not confirmed:
        raise ValueError("会跳过" + "、".join(protected) + "。输入“确认直接返程”继续，实际预约不会取消。")
    draft["bookings"].clear()
    draft["sequence"] = ()
    draft["active"] = []
    for key in (*TAGS, "place"):
        draft["intent"][key] = "none"
