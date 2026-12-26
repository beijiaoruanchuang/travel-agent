"""Dated editorial notes from public reviews. Never treat them as current facts."""
from datetime import date

from .experience_graph import canonical, street

REVIEWS = {
    ("北海公园", "西城区", "文津街1号"): ("232", [
        ("2026-10-06", "一位游客喜欢湖面上的白塔倒影，也提到夏荷和水鸟。")]),
    ("恭王府", "西城区", "前海西街17号"): ("5174", [
        ("2026-10-11", "一位游客觉得带图讲解有助于理解王府建筑布局和历史。"),
        ("2026-09-07", "另一位游客喜欢庭院的布局，尤其记得花园和福字碑。")]),
    ("广福观", "西城区", "烟袋斜街37号"): ("132934", [
        ("2023-04-16", "一位游客把这里当作了解什刹海历史的窗口。"),
        ("2022-08-07", "另一位游客逛烟袋斜街时意外发现了里面的文化展示中心。")]),
    ("什刹海风景区", "西城区", "地安门西大街49号"): ("140172", [
        ("2026-10-31", "一位偏爱清静的游客喜欢湖景，但觉得人多、推销和酒吧灯光影响散步。")]),
    ("中国国家博物馆", "东城区", "东长安街16号"): ("62722", [
        ("2026-12-03", "一位游客顺着年代看展，印象最深的是在展柜里看到课本上的青铜器。"),
        ("2026-11-10", "一位游客提到亲友尝试多天才约上，出发前请自行核对预约。")]),
    ("中国钱币博物馆", "西城区", "西交民巷17号"): ("1414225", [
        ("2024-11-28", "一位游客特别提到贝币、刀币与早期纸币，适合沿货币形态变化看展。"),
        ("2023-05-03", "一位五一到访者提醒，周边人流和通行管制影响了当天的体验。")]),
    ("景山公园", "西城区", "景山西街44号"): ("5170", [
        ("2026-12-03", "有游客从万春亭向南看，最印象深刻的是故宫建筑的对称布局。"),
        ("2026-11-30", "另一位游客觉得登山轻松，也喜欢园内古树；体力感受因人而异。")]),
}


def public_reviews(item, today):
    district = canonical(item.get("district"))
    address = street(item.get("address")).removeprefix("北京市").removeprefix(district)
    match = REVIEWS.get((canonical(item["place"]), district, address))
    if not match:
        return []
    page, rows = match
    return [dict(published=when, summary=note, historical=(today - date.fromisoformat(when)).days > 90,
                 url=f"https://you.ctrip.com/sight/beijing1/{page}.html")
            for when, note in rows if date.fromisoformat(when) <= today]


def fusion(visit):
    leads = visit.get("web", {}).get("leads", [])
    links = {r["url"] for r in leads if r.get("url") and r.get("identity") == "name_address"
             and r.get("recency") == "recent"}
    reviews = visit.get("reviews", [])
    return dict(verifiedActivities=len(visit["evidence"]), publicReviews=len(reviews),
                historicalReviews=sum(r["historical"] for r in reviews),
                authorizedTips=len(visit.get("tips", [])), recentLinks=len(links),
                verify=sorted({tag for r in leads if r.get("url") in links
                               for tag in r.get("features", []) if tag in ("closure", "reservation", "relocation")}))
