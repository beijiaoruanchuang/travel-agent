"""Opt-in live validation with public locations; no secrets or raw responses logged."""
from time import perf_counter
from datetime import timedelta
from .multiday import optimize

from .beijing_places import nearby
from .evidence_cli import key
from .outing_chat import OutingSession
from .outing_intent import extract
from .outing_evidence import VisitReview
from .transit import BeijingModes


def run():
    amap, model, search = (key(k) for k in ("AMAP_WEB_KEY", "SILICONFLOW_API_KEY", "QIANFAN_API_KEY"))
    sentence = "明天下午两点从国家大剧院出发，必须去博物馆，想去美术馆，五点前到北京南站"
    start = perf_counter()
    try:
        intent = extract(sentence, model)
        print("initial model OK", intent, flush=True)
    except ValueError:
        print("initial extraction failed, testing map with structured intent", flush=True)
        intent = dict(day="明天", start="两点", deadline="五点", prefer="none", origin="国家大剧院",
                      destination="北京南站", museum="must", gallery="wish")
    discovery = nearby(intent, amap)
    print("discovery", discovery.get("reason", "ok"), discovery.get("searchRows"), flush=True)
    if "reason" in discovery:
        return
    points = dict(discovery["anchors"])
    for group in ("items", "reserves"):
        points.update({k: v["point"] for k, v in discovery[group].items()})
    modes = BeijingModes(points, amap, limit=32)
    session = OutingSession(discovery, intent, modes, follow_model=model,
                            review=VisitReview(search) if search else None)

    def report(view):
        nonlocal start
        pick = view["suggestion"]
        print("v", view["revision"], round(perf_counter() - start, 2), "s", view["queries"],
              "cached", view["errors"], pick["names"] if pick else view["blocked"],
              (pick["arrival"][11:16], pick["walkMeters"]) if pick else view["direct"], flush=True)
        start = perf_counter()

    first = session.current()
    report(first)
    for v in first["suggestion"]["visits"]:
        web = v.get("web", {})
        print(v["place"], "web", web.get("status"), v["sources"], flush=True)
    try:
        session.edit("今天腿有点酸，帮我挑个省体力的走法吧", 0, "semantic")
    except ValueError as exc:
        print(str(exc), flush=True)
    if session.proposal == "少走路":
        report(session.edit("确认修改", session.revision, "confirm"))
    report(session.edit("返程延后半小时", session.revision, "delay"))
    report(session.edit("逛完第一站，晚了15分钟", session.revision, "progress"))
    remaining = session.current()
    if remaining["suggestion"] and remaining["suggestion"]["visits"]:
        report(session.edit("确认直接返程", session.revision, "return"))
    else:
        report(remaining)
    print("last cache hits / retries", modes.hits, modes.retries)
    # Explicit test windows and fee assumptions, not venue information.
    days = []
    for i, (pid, item) in enumerate(list(discovery["items"].items())[:2]):
        base = (discovery["now"] + timedelta(days=i + 1)).replace(hour=14, minute=0, second=0, microsecond=0)
        start, end = base.isoformat(), (base + timedelta(hours=3)).isoformat()
        visit = dict(item, id=pid, opensAt=start, closesAt=end, stay=20, queue=0, feeFen=0, must=True)
        days.append(dict(start=start, end=end, fixedFen=0, buffer=30, visits=[visit], maxWalk=4000,
                         **{"from": "station" if i else "start", "to": "start" if i else "station"}))
    if len(days) == 2:
        plan = optimize(dict(days=days, budgetFen=2000, source="simulated constraints, real AMap"),
                        provider=BeijingModes(points, amap, limit=32))
        print("two-day map", plan["status"], plan.get("spentFen"), plan["errors"],
              [[(s["mode"], s["fareFen"]) for s in d["steps"]] for d in plan.get("days", [])])


if __name__ == "__main__":
    run()
