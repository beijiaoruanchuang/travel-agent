"""Dated editorial notes from public reviews. Never treat them as current facts."""
from datetime import date

from .experience_graph import canonical, street

REVIEWS = {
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
