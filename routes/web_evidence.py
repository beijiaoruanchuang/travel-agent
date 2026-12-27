"""Public-source probes and a credential-optional search adapter. No raw page storage."""
import getpass
import json
import os
import re
import sys
from html import unescape
from http.client import HTTPSConnection, HTTPException
from pathlib import Path
from urllib.parse import urlsplit

SOURCES = json.loads(Path(__file__).with_name("experience_sources.json").read_text(encoding="utf-8"))
FEATURES = {"窗边自然光": "window_light", "落地窗": "window", "文创": "craft",
            "山门": "architecture", "古建筑": "architecture", "大殿": "architecture",
            "展览": "exhibition", "文化展": "exhibition", "展陈": "exhibition",
            "匾额": "lettering", "题字": "lettering", "石刻": "carving",
            "石门额": "lettering", "住宿服务": "lodging", "闭馆": "closure"}


def extract(place, content):
    """Keep nearby terms as leads only, including ambiguous or negative mentions."""
    lines = re.split(r"[。！？\n]", content)
    return sorted({feature for line in lines if place in line and len(line) <= 350
                   for word, feature in FEATURES.items() if word in line})


class SearchFailure(Exception):
    """Only stable error labels, never provider response bodies."""


def request(host, path, body=None, token=None):
    conn = HTTPSConnection(host, timeout=25 if path.endswith("/chat/completions") else 8)
    try:
        headers = {"Content-Type": "application/json", "Authorization": "Bearer " + token} if token else {}
        conn.request("POST" if body else "GET", path, body, headers)
        response = conn.getresponse()
        if response.status != 200:
            if token:
                raise SearchFailure(f"http_{response.status}")
            return None
        raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            return None
        return raw.decode(response.headers.get_content_charset() or "utf-8")
    except (OSError, HTTPException, ValueError, LookupError) as exc:
        if token:
            raise SearchFailure(type(exc).__name__) from None
        return None
    finally:
        conn.close()


def probe(source, cache=None):
    if source not in SOURCES:
        raise ValueError("unregistered source")
    url = urlsplit(source["url"])
    cache = {} if cache is None else cache
    if source["url"] not in cache:
        cache[source["url"]] = request(url.hostname, url.path)
    page = cache[source["url"]]
    if not page:
        return {"status": "unavailable", "place": source["place"]}
    page = re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    content = re.sub(r"\s+", "", unescape(re.sub(r"<[^>]*>", "", page)))
    targets = [source["place"], source["address"], *source["markers"]]
    sections = [content]
    if "pnidpv32pnpagenumpv" in url.path:
        sections = [re.sub(r"\s+", "", unescape(re.sub(r"<[^>]*>", "", row)))
                    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", page, re.I | re.S)]
    found = any(all(x in section for x in targets) for section in sections)
    return {"status": "markers_found" if found else "needs_review", "place": source["place"],
            "url": source["url"], "leads": extract(source["place"], content)}


def search_references(city, place, token, *, experience=False, recent=False, category=None):
    """Only pass a public city and public venue name. Never follow result URLs."""
    if not token:
        return {"status": "missing_key", "leads": []}
    if not all(isinstance(x, str) and 0 < len(x.strip()) <= 60 for x in (city, place)):
        raise ValueError("invalid public query")
    suffix = "探店 亲测 排队 座位 体验" if experience else "特色体验 开放公告"
    if experience:
        suffix = {"park": "公园 散步", "museum": "展览 参观 预约", "gallery": "展览 参观",
                  "bookstore": "阅读 书店", "tea": "茶馆 座位"}.get(category, suffix)
    query = {"messages": [{"role": "user", "content": f"{city} {place} {suffix}"}]}
    if recent:
        query["search_recency_filter"] = "month"
    body = json.dumps(query).encode()
    try:
        raw = request("qianfan.baidubce.com", "/v2/ai_search/web_search", body, token.strip())
        payload = json.loads(raw or "{}")
        if isinstance(payload, dict) and (payload.get("error_code") or
                                          ("references" not in payload and payload.get("code"))):
            code = str(payload.get("error_code") or payload["code"])
            raise SearchFailure(code if code.isdecimal() and len(code) <= 10 else "provider_error")
        refs = payload["references"]
        if not isinstance(refs, list):
            raise ValueError
    except SearchFailure as error:
        return {"status": "unavailable", "reason": str(error), "leads": []}
    except (TypeError, ValueError, KeyError):
        return {"status": "unavailable", "reason": "invalid_response", "leads": []}
    return {"refs": refs}


def search_public(city, place, token):
    result = search_references(city, place, token)
    if "refs" not in result:
        return result
    refs = result["refs"]
    leads = []
    for ref in refs:
        if not isinstance(ref, dict):
            continue
        url = ref.get("url")
        if not isinstance(url, str) or not re.fullmatch(r"https://[\w.-]+/[^\s]*", url):
            continue
        title, snippet = str(ref.get("title") or ""), str(ref.get("snippet") or "")
        matches = extract(place, title + "\n" + snippet)
        if place in title:
            matches = sorted(set(matches) | {feature for word, feature in FEATURES.items()
                                             if word in snippet})
        if matches:
            leads.append(dict(url=url, features=matches, date=ref.get("date")))
    status = "review_required" if leads else "no_match" if refs else "empty"
    return {"status": status, "referenceCount": len(refs), "leads": leads}


if __name__ == "__main__":
    if sys.argv[1:] == ["--probe"]:
        cache = {}
        result = [probe(s, cache) for s in SOURCES]
    elif sys.argv[1:2] == ["--prompt"] and len(sys.argv) == 4 and sys.stdin.isatty():
        result = search_public(*sys.argv[2:], getpass.getpass("Qianfan API key: "))
    elif len(sys.argv) == 3:
        result = search_public(*sys.argv[1:], os.getenv("QIANFAN_API_KEY"))
    else:
        sys.exit("use --probe or CITY PUBLIC_PLACE")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if isinstance(result, dict) and result["status"] in ("missing_key", "unavailable"):
        sys.exit(1)
