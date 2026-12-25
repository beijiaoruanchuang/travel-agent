"""Screen public reference metadata. Search hits never become graph facts here."""
import re
from collections import Counter
from datetime import date
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .experience_graph import canonical
from .opinions import interpret, sources
from .web_evidence import FEATURES, search_references

TERMS = {**FEATURES, "闭店": "closure", "暂停营业": "closure", "停业": "closure",
         "搬迁": "relocation", "迁址": "relocation", "预约": "reservation",
         "阅读区": "reading", "书展": "exhibition", "讲座": "talk"}
ALERTS = {"closure", "relocation", "reservation"}


def url_key(url):
    if not isinstance(url, str) or not re.fullmatch(r"https?://[a-zA-Z0-9.-]+/[^\s\\]*", url):
        return None
    parts = urlsplit(url)
    if not parts.hostname or "." not in parts.hostname:
        return None
    args = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if not k.lower().startswith("utm_") and k.lower() not in ("gclid", "fbclid")]
    return urlunsplit((parts.scheme, parts.hostname, parts.path, urlencode(sorted(args)), ""))


def mentions_branch(name, content):
    if name in content:
        return True
    branch = re.fullmatch(r"(.{2,})\((.{2,})\)", name)
    if not branch:
        return False
    brand, store = map(re.escape, branch.groups())
    return bool(re.search(brand + r"[·•\-—:：]?" + store + "|" + store + r"[·•\-—:：]?" + brand,
                          content))


def age_label(value, today):
    try:
        published = date.fromisoformat(str(value)[:10])
    except ValueError:
        return "undated"
    age = (today - published).days
    return "future" if age < 0 else "historical" if age > 90 else "recent"


def conflicting_branch(name, text):
    """Reject explicit competing branch markers in a chain listing."""
    branch = re.fullmatch(r"(.{2,})\((.{2,})\)", name)
    if not branch:
        return False
    brand, target = branch.groups()
    stores = re.findall(re.escape(brand) + r"\(([^()]{2,30}店)\)", text)
    return any(store != target for store in stores)


def screen(refs, visit, today):
    name = canonical(visit["place"])
    address = canonical(visit.get("address")).split("(")[0]
    seen, passages, leads = set(), set(), []
    duplicates = unmatched = invalid = 0
    for ref in refs:
        if not isinstance(ref, dict):
            invalid += 1
            continue
        key = url_key(ref.get("url"))
        if not key:
            invalid += 1
            continue
        title = canonical(str(ref.get("title") or ""))
        snippet = canonical(str(ref.get("snippet") or ""))
        content = title + "。" + snippet
        if not mentions_branch(name, content) or conflicting_branch(name, content):
            unmatched += 1
            continue
        if key in seen or (len(snippet) >= 40 and snippet in passages):
            duplicates += 1
            continue
        seen.add(key)
        passages.add(snippet)
        # Require a full address, not just the same district or a matching chain.
        same_address = (len(address) >= 5 and
                        re.search(re.escape(address) + r"(?![0-9])", content) is not None)
        evidence = snippet if mentions_branch(name, title) else "。".join(
            s for s in re.split(r"[。！？]", snippet) if mentions_branch(name, s))
        if mentions_branch(name, title):
            evidence = title + "。" + evidence
        features = sorted({tag for word, tag in TERMS.items() if word in evidence})
        age = age_label(ref.get("date"), today)
        host = urlsplit(key).hostname
        secure = key.startswith("https://")
        leads.append(dict(url=ref["url"] if secure else None, host=host, government=host.endswith(".gov.cn"),
                          date=ref.get("date"), recency=age, features=features,
                          identity="name_address" if same_address else "name_only"))
    leads.sort(key=lambda x: (x["recency"] != "recent" or not x["url"], x["identity"] != "name_address",
                              not bool(ALERTS.intersection(x["features"])), not x["government"],
                              not bool(x["features"])))
    return dict(status="review_required" if leads else "no_match" if refs else "empty", invalidCount=invalid,
                referenceCount=len(refs), duplicateCount=duplicates, unmatchedCount=unmatched,
                uniqueMatches=len(leads), distinctHosts=len({x["host"] for x in leads}),
                recentHttpsMatches=sum(bool(x["url"]) and x["recency"] == "recent" for x in leads),
                reviewAlerts=sorted({feature for x in leads if x["identity"] == "name_address"
                                     and x["recency"] == "recent" and x["url"]
                                     for feature in x["features"] if feature in ALERTS}),
                leads=leads[:3])


def review_route(result, city, token, today, *, model=None, experience=False, recent=False,
                 approved_urls=None):
    """Return separate review data keyed by stop. Send only public names to search."""
    pick = result.get("suggestion")
    output = {"requests": 0, "stops": []}
    if not pick or not token:
        output["status"] = "no_route" if not pick else "missing_key"
        return output
    hits = {}
    if model:
        output["modelRequests"] = 0
    for stop, visit in zip(pick["sourceIds"], pick["visits"]):
        name = visit["place"]
        if not isinstance(name, str) or not 0 < len(name.strip()) <= 60:
            output["stops"].append({"stopId": stop, "status": "invalid_name"})
            continue
        if name not in hits:
            if output["requests"] >= 2:
                output["stops"].append({"stopId": stop, "status": "budget_exhausted"})
                continue
            output["requests"] += 1
            filters = {"experience": True} if model or experience else {}
            if filters and visit.get("kind"):
                filters["category"] = visit["kind"]
            if recent:
                filters["recent"] = True
            hits[name] = search_references(city, name, token, **filters)
        hit = hits[name]
        review = screen(hit["refs"], visit, today) if "refs" in hit else hit
        if model and "refs" in hit:
            leads = review["leads"]
            if approved_urls is not None:
                counts = Counter(r["url"] for r in hit["refs"]
                                 if isinstance(r, dict) and isinstance(r.get("url"), str))
                leads = [row for row in leads if row["identity"] == "name_address"
                         and row["url"] in approved_urls and counts[row["url"]] == 1]
            records = sources(hit["refs"], leads)
            if records and output["modelRequests"] >= 2:
                review["interpretation"] = {"status": "budget_exhausted", "observations": []}
            elif records:
                output["modelRequests"] += 1
                review["interpretation"] = interpret(name, records, model)
            else:
                review["interpretation"] = {"status": "no_evidence", "observations": []}
        output["stops"].append(dict(review, stopId=stop))
    output["status"] = "partial" if any(s["status"] not in ("review_required", "empty", "no_match")
                                         for s in output["stops"]) else "screened_only"
    return output
