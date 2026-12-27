"""Brief, source-linked visit notes and optional session-local web screening."""
from datetime import date, datetime
from functools import partial

from .evidence_cli import DEFAULT_MODEL, key
from .opinions import public_tips, siliconflow
from .source_review import review_route
from .transit import BEIJING

TOPICS = dict(quiet="安静程度", seats="座位", queue="排队", light="采光", photos="拍照",
              access="进出", service="服务", price="价格")
ALERTS = dict(closure="营业状态", relocation="地址", reservation="预约要求")


def attach_tips(pick, read_contributions, today):
    """Project a fresh consent snapshot onto a response copy, never session state."""
    if not read_contributions:
        return
    try:
        rows = read_contributions()
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ValueError
        rows = sorted(rows, key=lambda row: str(row.get("observedOn", "")), reverse=True)
        for visit in pick["visits"]:
            tips = public_tips(rows, visit["sourceId"], today)
            visit["tips"] = [dict(observedOn=date.fromisoformat(t["observedOn"]).isoformat(),
                                  tip=t["tip"]) for t in tips
                             if "【隐去】" not in t["tip"] and t["tip"].isprintable()]
    except (OSError, TypeError, ValueError):
        for visit in pick["visits"]:
            visit.pop("tips", None)
            visit["tipsUnavailable"] = True


class VisitReview:
    """Cache only projected review metadata, not snippets. One session, two searches."""
    def __init__(self, token, *, model=None, approved_urls=()):
        self.token = token
        self.model = model
        self.approved = frozenset(approved_urls)
        self.cache = {}

    def attach(self, pick, catalog):
        if not pick:
            return
        today = datetime.now(BEIJING).date()
        for visit in pick["visits"]:
            pid = visit["sourceId"]
            item = catalog[pid]
            identity = (pid, item["place"], item.get("district"), item.get("address"), today)
            if identity not in self.cache:
                if len(self.cache) >= 2:
                    visit["web"] = dict(status="budget_exhausted")
                    continue
                trip = dict(suggestion=dict(sourceIds=[pid], visits=[item]))
                result = review_route(trip, "北京市", self.token, today, experience=True,
                                      model=self.model if self.approved else None,
                                      approved_urls=self.approved)
                self.cache[identity] = (result["stops"][0] if result["stops"] else
                                        dict(status=result["status"]))
            visit["web"] = self.cache[identity]


def add_options(parser):
    parser.add_argument("--web", action="store_true", help="Screen public venue names via Qianfan")
    parser.add_argument("--allow-model-url", action="append", default=[],
                        help="Exact HTTPS source URL authorized for SiliconFlow processing. Requires --web.")


def reviewer(args, parser, model_key=None):
    if args.allow_model_url and not args.web:
        parser.error("--allow-model-url requires --web")
    if not args.web:
        return None
    model = None
    if args.allow_model_url:
        model = partial(siliconflow, model_key or key("SILICONFLOW_API_KEY"), DEFAULT_MODEL)
    return VisitReview(key("QIANFAN_API_KEY"), model=model, approved_urls=args.allow_model_url)


def notes(pick):
    for visit in pick["visits"]:
        label = {"must": "本次指定必去", "wish": "符合本次想去的类别"}.get(visit["requested"], "附近候选")
        if any(b["feature"] == visit.get("category") for b in pick.get("basis", [])):
            label += "，符合当前同行情境的已确认偏好"
        yield f"{visit['place']} · {label}"
        for review in visit.get("reviews", []):
            label = "历史点评" if review["historical"] else "公开点评"
            yield f"  携程{label}摘要 · {review['published']} · {review['summary']}"
        if visit.get("reviews"):
            yield "  " + visit["reviews"][0]["url"]
        if visit.get("tipsUnavailable"):
            yield "  暂时无法核对投稿授权。"
        elif "tips" in visit:
            if not visit["tips"]:
                yield "  暂无近期可展示的同店到访短评。"
            for tip in visit["tips"][:2]:
                yield f"  到访投稿 · {tip['observedOn']} · {tip['tip']}"
        verified = visit["evidence"]
        matching = {b["feature"] for b in pick.get("basis", [])}
        if verified:
            row = next((e for e in verified if e["feature"] in matching), verified[0])
            why = "符合已确认偏好" if row["feature"] in matching else "可尝试"
            yield f"  {why} · {row['activity']}（资料核对日 {row['reviewed']}）"
            yield "  " + row["url"]
        elif visit.get("reference"):
            row = visit["reference"]
            yield f"  待核对 · {row['activity']}"
            yield "  " + row["url"]
        else:
            yield "  暂无核实到这个地点的具体玩法。"
        yield from web_notes(visit)


def web_notes(visit):
    web = visit.get("web")
    if web:
        if visit.get("sources", {}).get("verify"):
            yield "  出发前请复核" + "、".join(ALERTS[k] for k in visit["sources"]["verify"])
        if web["status"] in ("unavailable", "missing_key", "budget_exhausted"):
            yield "  本次未能核对在线资料。"
            return
        recent = [r for r in web.get("leads", []) if r["identity"] == "name_address"
                  and r["recency"] == "recent" and r["url"]]
        if not recent:
            yield "  未找到近期名称和地址都匹配的网页。"
            return
        for row in recent[:1]:
            alerts = [ALERTS[tag] for tag in row["features"] if tag in ALERTS]
            hint = "请复核" + "、".join(alerts) if alerts else "网页线索，非到访证明"
            yield f"  {hint} · {row['date']} {row['url']}"
        analysis = web.get("interpretation", {})
        if analysis.get("status") == "unavailable":
            yield "  模型未能解析授权资料。"
        for item in analysis.get("observations", [])[:1]:
            topic = TOPICS[item["topic"]]
            when = item["when"]
            if item["topic"] in analysis["mixedTopics"]:
                yield f"  资料对{topic}说法不一，请查看原文。"
            else:
                yield f"  模型标注待核对 · 原文涉及{when}{topic}，不代表现场情况。"
            yield "  " + item["url"]
