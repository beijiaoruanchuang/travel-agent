"""B · Offline draft extraction from captured text and OCR blocks.

This is the deterministic fallback that runs when no vision/language model is
available.  It never invents a place without a text snippet, never treats a
reservation screenshot as a confirmed visit, and never turns a suggestion
into a booking.  The output uses the same proposal/intent shapes consumed by
``AgentService.reconstruct`` so the normal validation, source-ownership and
candidate-only rules still apply.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any, Mapping

from .ocr import normalize_ocr_text, postprocess_ocr

_URL_RE = re.compile(r"https?://[^\s，。；、！？!?）)】\]>]+", re.I)

_PLACE_SUFFIXES = (
    "咖啡馆",
    "咖啡店",
    "图书馆",
    "博物馆",
    "美术馆",
    "展览馆",
    "纪念馆",
    "体育馆",
    "电影院",
    "小吃店",
    "工作室",
    "书店",
    "书屋",
    "书馆",
    "茶室",
    "茶馆",
    "公园",
    "广场",
    "市场",
    "商场",
    "餐厅",
    "饭店",
    "食堂",
    "酒店",
    "民宿",
    "书院",
    "画室",
    "码头",
    "车站",
    "机场",
    "古镇",
    "古城",
    "教堂",
    "寺",
    "庙",
    "观",
    "湖",
    "河",
    "江",
    "街",
    "路",
    "巷",
    "弄",
    "桥",
    "山",
    "岛",
    "村",
    "镇",
    "园",
    "店",
    "馆",
    "院",
)

_GENERIC_CATEGORIES = {
    "书店",
    "旧书店",
    "新书店",
    "咖啡馆",
    "咖啡店",
    "咖啡",
    "茶馆",
    "茶室",
    "茶",
    "餐厅",
    "饭店",
    "食堂",
    "小吃店",
    "公园",
    "博物馆",
    "美术馆",
    "展览馆",
    "图书馆",
    "电影院",
    "影院",
    "酒店",
    "民宿",
    "商场",
    "市场",
    "景点",
    "古镇",
    "街区",
    "海边",
    "山上",
}

_REJECT_PLACES = {
    "路上",
    "街上",
    "桥上",
    "山上",
    "湖边",
    "湖边附近",
    "这里",
    "那里",
    "这边",
    "那边",
    "附近",
    "旁边",
    "门口",
    "里面",
    "外面",
    "地方",
    "景点",
    "好玩的地方",
}

_MARKERS = (
    "去了趟",
    "去了",
    "去到",
    "到达",
    "来到",
    "走进",
    "前往",
    "刚到",
    "逛了",
    "游览了",
    "参观了",
    "参观",
    "游览",
    "打卡了",
    "打卡",
    "经过了",
    "经过",
    "推荐",
    "建议去",
    "值得去",
    "地址",
    "位置",
    "位于",
    "坐落于",
    "在",
    "到",
    "去",
    "从",
)
_MARKER_RE = re.compile(
    "(?:" + "|".join(re.escape(word) for word in _MARKERS) + r")\s*[:：]?\s*"
    r"([^\s，,。；;！!？?、|｜\n]{2,24})"
)
_ENTITY_RE = re.compile(
    r"([\u4e00-\u9fffA-Za-z0-9·]{2,24}(?:" + "|".join(
        sorted(_PLACE_SUFFIXES, key=len, reverse=True)
    ) + r"))"
)
_STOP_AFTER_PLACE_RE = re.compile(
    r"(?:和|与|及|以及|、|附近|旁边|一带|那边|这里|那里|这边|门口|里面|外面|"
    r"的时候|之后|以后|之前|看看|逛逛|坐坐|拍照|看书|喝茶|喝咖啡|吃饭|看展|"
    r"逛展|散步|听雨|打卡|买|吃|喝|玩|的)"
)
_LEADING_RE = re.compile(
    r"^(?:上午|下午|中午|晚上|早上|傍晚|今天|明天|后天|大后天|昨天|"
    r"周[一二三四五六日天]|星期[一二三四五六日天]|下周[一二三四五六日天]|"
    r"这次|下次|上次|最近|周末|先|再|也|还|就|都|然后|接着|我们|我|"
    r"朋友|室友|家人|父母|一起|想|要|打算|准备|计划|建议|推荐|"
    r"预约已取消|预约成功|已预约|已预订|预订成功|已取消|预约|预订|"
    r"去|到|在|从|逛|游|参观|游览|吃|喝|住|拍|看|听|买|找|留给|经过|打卡|了|过|的)+"
)
_TRAILING_RE = re.compile(
    r"(?:附近|旁边|一带|那边|这里|那里|这边|门口|里面|外面|的时候|之后|以后|之前|"
    r"预约已取消|预约成功|已预约|已预订|预订成功|已取消|预约|预订|"
    r"看看|逛逛|坐坐|一下|一会|待会|吧|呢|呀|啊|的)+$"
)

_SENTENCE_SPLIT_RE = re.compile(r"[。！？!?；;\n]+")
_CLAUSE_SPLIT_RE = re.compile(r"[，,、｜|]+")

_NEGATION_RE = re.compile(r"没去|没去成|没到|未到|未去|不去|不去过|没去趟|跳过|没开门|没开放|未开门")
_CANCEL_RE = re.compile(r"已取消|取消预约|取消订单|订单取消|预约取消|退票|退款|作废|门票已退|未使用")
_BOOKING_RE = re.compile(
    r"已预约|预约成功|预约了|预约|预订|预定|订票|订了|已订|订单号|已购票|购票成功|"
    r"出票成功|已支付|待使用|凭票入场|入场码|检票|车票.*已购|门票.*已购|已经预约"
)
_SUGGESTION_RE = re.compile(
    r"建议|推荐|攻略|作者|可以去|值得去|值得|有人说|据说|听说|提前预约|记得预约|可以预约|"
    r"最佳时间|机位"
)
_EXPERIENCE_RE = re.compile(
    r"去了|到了|到过|去过|打卡|吃过|喝了|逛了|住了|拍过|拍了|看了|听了|玩了|体验了|路过"
)
_WISH_RE = re.compile(r"想|希望|想要|打算|计划|下次|喜欢|偏爱|钟爱|期待|留白")
_NEGATIVE_WISH_RE = re.compile(r"不想|不要|不去|不打算|没想|别去")
_TIME_RE = re.compile(
    r"(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|"
    r"\d{1,2}月\d{1,2}[日号]|"
    r"(?:今天|明天|后天|大后天|周[一二三四五六日天]|星期[一二三四五六日天]|下周[一二三四五六日天])|"
    r"(?:上午|下午|中午|晚上|早上|傍晚|凌晨)?\s*\d{1,2}[:：]\d{2}|"
    r"(?:上午|下午|中午|晚上|早上|傍晚|凌晨)?\s*\d{1,2}\s*点(?:半|\d{1,2}\s*分)?|"
    r"(?:上午|下午|中午|晚上|早上|傍晚|凌晨)?\s*[一二两三四五六七八九十]{1,2}\s*点(?:半|[一二三四五六七八九十]{1,2}\s*分)?)"
)

_ACTIVITY_WORDS = (
    "看书",
    "读书",
    "喝茶",
    "喝咖啡",
    "吃饭",
    "喝汤",
    "逛展",
    "看展",
    "拍照",
    "摄影",
    "散步",
    "听雨",
    "做手工",
    "手工",
    "骑行",
    "购物",
    "买书",
    "写生",
    "看日落",
    "看雪",
)

_CONDITION_WORDS = (
    "窗边光",
    "自然光",
    "光线",
    "阳光",
    "窗边",
    "安静",
    "听雨",
    "拍照",
    "摄影",
    "毕业照",
    "合照",
    "看展",
    "展览",
    "手工",
    "骑行",
    "散步",
    "留白",
    "少走路",
    "别太赶",
    "朋友",
    "室友",
    "家人",
    "父母",
    "咖啡",
    "茶",
    "书店",
)

_CITY_RE = re.compile(r"^\s*([\u4e00-\u9fff]{2,8})\s*[｜|·]\s*")


def _segments(text: str, splitter: re.Pattern[str]) -> list[tuple[int, int, str]]:
    results: list[tuple[int, int, str]] = []
    position = 0
    for match in splitter.finditer(text):
        if match.start() > position:
            results.append((position, match.start(), text[position:match.start()]))
        position = match.end()
    if position < len(text):
        results.append((position, len(text), text[position:]))
    # Keep punctuation out of segments but preserve real character offsets.
    return [(start, end, value.strip()) for start, end, value in results if value.strip()]


def _clause_at(text: str, offset: int) -> tuple[int, int, str]:
    for start, end, value in _segments(text, _CLAUSE_SPLIT_RE):
        if start <= offset < end or start <= offset <= end:
            return start, end, value
    return 0, len(text), text.strip()


def _clean_place(candidate: str, *, allow_generic: bool = False) -> str | None:
    value = candidate.strip(" 　·:：,，.。")
    value = _STOP_AFTER_PLACE_RE.split(value)[0].strip()
    for _ in range(3):
        cleaned = _LEADING_RE.sub("", value).strip(" 　·")
        cleaned = _TRAILING_RE.sub("", cleaned).strip(" 　·")
        if cleaned == value:
            break
        value = cleaned
    if len(value) < 2 or len(value) > 24:
        return None
    if value in _REJECT_PLACES:
        return None
    if value in _GENERIC_CATEGORIES and not allow_generic:
        return None
    if _TIME_RE.fullmatch(value) or value.startswith("http"):
        return None
    if any(ch.isdigit() for ch in value) and not any(
        value.endswith(suffix) for suffix in _PLACE_SUFFIXES
    ):
        return None
    return value


def extract_place_mentions(text: str) -> list[tuple[str, int, int]]:
    """Find explicit, source-grounded place mentions in reading order."""
    found: list[tuple[str, int, int]] = []
    seen_places: set[str] = set()
    clauses = _segments(text, _CLAUSE_SPLIT_RE)

    def allow_generic_at(offset: int) -> bool:
        for start, end, value in clauses:
            if start <= offset < end:
                # A bare category ("书店") is not a destination, but on a
                # booking ticket ("展览馆 预约成功") or a cancellation /
                # experience line it is the only place the user gave us.
                return bool(
                    _BOOKING_RE.search(value)
                    or _CANCEL_RE.search(value)
                    or _EXPERIENCE_RE.search(value)
                    or _NEGATION_RE.search(value)
                )
        return False

    def add(raw: str, start: int, end: int) -> None:
        place = _clean_place(raw, allow_generic=allow_generic_at(start))
        if place is None or place in seen_places:
            return
        seen_places.add(place)
        found.append((place, start, end))

    for match in _MARKER_RE.finditer(text):
        raw = match.group(1)
        raw_start = match.start(1)
        # Trim the captured chunk at the same boundary used by _clean_place so
        # the snippet offset points at the place.
        raw = _STOP_AFTER_PLACE_RE.split(raw)[0]
        add(raw, raw_start, raw_start + len(raw))
    for match in _ENTITY_RE.finditer(text):
        add(match.group(1), match.start(1), match.end(1))
    found.sort(key=lambda item: item[1])
    return found


def _has_any(pattern: re.Pattern[str], text: str) -> bool:
    return bool(pattern.search(text))


def _activity(text: str) -> str | None:
    for word in _ACTIVITY_WORDS:
        if word in text:
            return word
    return None


def _conditions(text: str) -> list[str]:
    found: list[str] = []
    if "窗边" in text and "光" in text:
        found.append("窗边光")
    for word in _CONDITION_WORDS:
        if word == "窗边" and "窗边光" in found:
            continue
        if word in text and word not in found:
            found.append(word)
    return found


def _purpose(text: str) -> str:
    if any(word in text for word in ("拍照", "摄影", "照片", "构图", "合照", "毕业照", "机位", "光", "拍一张", "想拍")):
        return "photography"
    if any(word in text for word in ("看展", "展览", "博物馆", "美术馆")):
        return "visit"
    if any(word in text for word in ("咖啡", "喝茶", "茶", "吃", "喝")):
        return "food"
    return "experience"


def _string_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, (list, tuple)):
        return [item.strip() for item in value if isinstance(item, str) and item.strip()]
    return []


def _primary_asset(
    source: Mapping[str, Any], assets: Mapping[str, Mapping[str, Any]], preferred: str | None
) -> str | None:
    if preferred and preferred in assets:
        return preferred
    ordered = [assets[aid] for aid in source.get("assetIds", []) if aid in assets]
    for asset in ordered:
        if asset.get("kind") == "image":
            return asset["assetId"]
    return ordered[0]["assetId"] if ordered else None


def _evidence_for_segment(
    segment: Mapping[str, Any],
    clause_start: int,
    clause_end: int,
    snippet: str,
    *,
    kind: str | None = None,
    focus_start: int | None = None,
    focus_end: int | None = None,
) -> dict[str, Any]:
    evidence_kind = kind or segment["kind"]
    evidence: dict[str, Any] = {
        "kind": evidence_kind,
        "sourceId": segment["sourceId"],
        "snippet": snippet,
        "stance": "supports",
    }
    if segment.get("assetId"):
        evidence["assetId"] = segment["assetId"]
    target_start = clause_start if focus_start is None else focus_start
    target_end = clause_end if focus_end is None else focus_end
    if segment["kind"] == "ocr":
        blocks = segment.get("blocks") or []
        chosen = None
        best_overlap = -1
        for block in blocks:
            overlap = min(target_end, block["end"]) - max(target_start, block["start"])
            if overlap > best_overlap:
                best_overlap = overlap
                chosen = block
        evidence["locator"] = {
            "page": segment.get("page"),
            "box": list(chosen["box"]) if chosen else None,
            "text": (chosen.get("text") if chosen else snippet) or snippet,
        }
        if chosen and chosen.get("confidence") is not None:
            evidence["confidence"] = chosen["confidence"]
    else:
        evidence["locator"] = {
            "start": segment["offset"] + target_start,
            "end": segment["offset"] + target_end,
        }
    return evidence


def extract_draft(
    sources: list[Mapping[str, Any]],
    assets: Mapping[str, Mapping[str, Any]],
    *,
    ocr_chunks: Any = None,
    place_hints: Any = None,
) -> dict[str, Any]:
    """Build reconstruct proposals/intents from captured text and OCR.

    Parameters
    ----------
    sources:
        Source records selected for this reconstruction.
    assets:
        Mapping ``assetId -> asset record`` visible to the current owner.
    ocr_chunks:
        Optional raw OCR chunks (see :func:`memory.ocr.postprocess_ocr`).
    place_hints:
        Optional mapping ``place -> [branch candidates]`` supplied by a
        trusted place lookup.  When several candidates exist the episode keeps
        them as unlocated candidates instead of silently picking a branch.
    """
    ocr_result = postprocess_ocr(ocr_chunks) if ocr_chunks is not None else None
    hints: dict[str, list[str]] = {}
    if isinstance(place_hints, Mapping):
        for name, candidates in place_hints.items():
            if isinstance(name, str) and name.strip():
                hints[name.strip()] = _string_list(candidates)
    elif isinstance(place_hints, list):
        for item in place_hints:
            if isinstance(item, Mapping) and isinstance(item.get("place"), str):
                hints[item["place"].strip()] = _string_list(item.get("candidates"))

    blocks_by_source: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for block in (ocr_result or {}).get("blocks", []):
        source_id = block.get("sourceId")
        if isinstance(source_id, str) and source_id:
            blocks_by_source[source_id].append(block)

    proposals: list[dict[str, Any]] = []
    intents: list[dict[str, Any]] = []
    intents_seen: set[str] = set()
    unknowns: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    city_hints: list[dict[str, Any]] = []
    bookmark_only = True
    metadata_time_reported: set[str] = set()

    for source in sources:
        source_id = source.get("sourceId")
        if not isinstance(source_id, str) or not source_id:
            continue
        raw_text = source.get("rawText")
        if not isinstance(raw_text, str):
            raw_text = ""
        segments: list[dict[str, Any]] = []
        if raw_text.strip():
            segments.append(
                {
                    "text": raw_text,
                    "sourceId": source_id,
                    "kind": "quote",
                    "assetId": None,
                    "offset": 0,
                    "page": None,
                    "box": None,
                    "normalized": normalize_ocr_text(raw_text),
                }
            )
        # OCR blocks on the same screenshot page are read as one document so a
        # booking word and its time on adjacent lines are considered together.
        grouped: dict[tuple[str | None, int | None], list[dict[str, Any]]] = defaultdict(list)
        for block in blocks_by_source.get(source_id, []):
            grouped[(block.get("assetId"), block.get("page"))].append(block)
        for (asset_id, page), group in grouped.items():
            parts: list[str] = []
            spans: list[dict[str, Any]] = []
            cursor = 0
            for block in sorted(group, key=lambda b: (b["box"][1], b["box"][0])):
                raw = block.get("rawText", block.get("text", ""))
                if not isinstance(raw, str) or not raw.strip():
                    continue
                if parts:
                    cursor += 1  # single space between OCR lines
                piece = raw.strip()
                start = cursor
                parts.append(piece)
                cursor += len(piece)
                spans.append(
                    {
                        "start": start,
                        "end": cursor,
                        "box": list(block["box"]),
                        "text": block.get("text") or piece,
                    }
                )
            if not parts:
                continue
            combined = " ".join(parts)
            segments.append(
                {
                    "text": combined,
                    "sourceId": source_id,
                    "kind": "ocr",
                    "assetId": asset_id,
                    "offset": 0,
                    "page": page,
                    "blocks": spans,
                    "normalized": normalize_ocr_text(combined),
                }
            )
        if not segments:
            asset_records = [
                assets[aid] for aid in source.get("assetIds", []) if aid in assets
            ]
            if asset_records:
                unknowns.append(
                    {
                        "type": "draft",
                        "id": source_id,
                        "field": "text",
                        "reason": "图片已保存但未读到文字，保留为待处理素材，不猜店名",
                    }
                )
            bookmark_only = False
            continue

        city_match = _CITY_RE.match(raw_text) if raw_text else None
        city = city_match.group(1) if city_match else None
        if city:
            city_hints.append({"sourceId": source_id, "city": city})

        # Per-source accumulators: one candidate episode per place per source.
        place_state: dict[str, dict[str, Any]] = {}
        source_has_real_text = False
        for segment in segments:
            text = segment["text"]
            if not isinstance(text, str) or not text.strip():
                continue
            without_urls = _URL_RE.sub(" ", text).strip()
            if without_urls:
                source_has_real_text = True
            else:
                continue
            for sent_start, sent_end, sentence in _segments(text, _SENTENCE_SPLIT_RE):
                sentence_flags = {
                    "cancel": _has_any(_CANCEL_RE, sentence),
                    "booking": _has_any(_BOOKING_RE, sentence),
                    "suggestion": _has_any(_SUGGESTION_RE, sentence),
                    "experience": _has_any(_EXPERIENCE_RE, sentence),
                }
                # "建议提前预约" is advice, not a confirmed booking.
                confirmed_booking = (
                    sentence_flags["booking"]
                    and not sentence_flags["cancel"]
                    and not (sentence_flags["suggestion"] and not re.search(
                        r"已预约|预约成功|已预订|订单号|已购票|已支付|出票成功", sentence
                    ))
                )
                sentence_cancel = sentence_flags["cancel"]
                sentence_suggestion = sentence_flags["suggestion"]
                sentence_experience = sentence_flags["experience"]
                sentence_activity = _activity(sentence)
                time_matches = [
                    match for match in _TIME_RE.finditer(sentence)
                    if match.group(0).strip()
                ]
                sentence_time = " ".join(
                    dict.fromkeys(match.group(0).strip() for match in time_matches)
                ) or None
                time_span = (
                    (time_matches[0].start(), time_matches[0].end())
                    if time_matches
                    else None
                )
                booking_match = _CANCEL_RE.search(sentence) or _BOOKING_RE.search(sentence)
                booking_span = (
                    (booking_match.start(), booking_match.end())
                    if booking_match
                    else None
                )
                mentions = extract_place_mentions(sentence)
                for place, mention_start, mention_end in mentions:
                    clause_start, clause_end, clause = _clause_at(sentence, mention_start)
                    clause = clause.strip()
                    clause_flags = {
                        "cancel": _has_any(_CANCEL_RE, clause),
                        "booking": _has_any(_BOOKING_RE, clause),
                        "suggestion": _has_any(_SUGGESTION_RE, clause),
                        "wish": _has_any(_WISH_RE, clause) and not _has_any(_NEGATIVE_WISH_RE, clause),
                        "negated": _has_any(_NEGATION_RE, clause),
                        "experience": _has_any(_EXPERIENCE_RE, clause),
                    }
                    cancellation = sentence_cancel or clause_flags["cancel"]
                    suggestion = sentence_suggestion or clause_flags["suggestion"]
                    booking = confirmed_booking or (
                        clause_flags["booking"]
                        and not cancellation
                        and not suggestion
                        and not (suggestion and not re.search(
                            r"已预约|预约成功|已预订|订单号|已购票|已支付|出票成功", clause
                        ))
                    )
                    if clause_flags["negated"] and not cancellation:
                        excluded.append(
                            {
                                "type": "place",
                                "place": place,
                                "reason": "negated",
                                "snippet": clause,
                                "sourceId": source_id,
                            }
                        )
                        continue
                    # A wish such as "想去书店" becomes an Intent, not a visit.
                    if clause_flags["wish"] and not (
                        cancellation or booking or clause_flags["experience"] or suggestion
                    ):
                        continue
                    if not (cancellation or booking or clause_flags["experience"] or suggestion or place):
                        continue
                    state = place_state.setdefault(
                        place,
                        {
                            "place": place,
                            "cancel": False,
                            "booking": False,
                            "suggestion": False,
                            "experience": False,
                            "activity": None,
                            "time": None,
                            "evidence": None,
                            "snippet": clause,
                            "sourceType": source.get("sourceType", "other"),
                        },
                    )
                    state["cancel"] = state["cancel"] or cancellation
                    state["booking"] = state["booking"] or booking
                    state["suggestion"] = state["suggestion"] or suggestion
                    state["experience"] = state["experience"] or clause_flags["experience"]
                    if sentence_activity and state["activity"] is None:
                        state["activity"] = sentence_activity
                    if sentence_time and state["time"] is None:
                        state["time"] = sentence_time
                        state["time_evidence"] = _evidence_for_segment(
                            segment,
                            sent_start + clause_start,
                            sent_start + clause_end,
                            clause,
                            focus_start=sent_start + time_span[0],
                            focus_end=sent_start + time_span[1],
                        )
                    if cancellation or (booking and state.get("booking_evidence") is None):
                        state["booking_evidence"] = _evidence_for_segment(
                            segment,
                            sent_start + clause_start,
                            sent_start + clause_end,
                            clause,
                            focus_start=sent_start + booking_span[0]
                            if booking_span else sent_start + mention_start,
                            focus_end=sent_start + booking_span[1]
                            if booking_span else sent_start + mention_end,
                        )
                    # Prefer the most informative clause as the evidence snippet.
                    informative = cancellation or booking or clause_flags["experience"]
                    if state["evidence"] is None or (
                        informative and not state.get("informative")
                    ):
                        state["evidence"] = _evidence_for_segment(
                            segment,
                            sent_start + clause_start,
                            sent_start + clause_end,
                            clause,
                            focus_start=sent_start + mention_start,
                            focus_end=sent_start + mention_end,
                        )
                        state["snippet"] = clause
                        state["informative"] = informative
                # Intent extraction: every clause that expresses a wish or a
                # condition, independent of whether a place was named.
                for clause_start, clause_end, clause in _segments(sentence, _CLAUSE_SPLIT_RE):
                    if not clause or _has_any(_NEGATION_RE, clause):
                        continue
                    if not _has_any(_WISH_RE, clause) or _has_any(_NEGATIVE_WISH_RE, clause):
                        continue
                    statement = clause.strip()
                    if not statement or statement in intents_seen:
                        continue
                    intents_seen.add(statement)
                    intents.append(
                        {
                            "statement": statement,
                            "sourceIds": [source_id],
                            "conditions": _conditions(clause),
                            "purpose": _purpose(clause),
                            "scope": "this_trip",
                        }
                    )
        if not source_has_real_text:
            if _URL_RE.search(raw_text) or source.get("normalizedUrl"):
                unknowns.append(
                    {
                        "type": "draft",
                        "id": source_id,
                        "field": "body",
                        "reason": "只收好链接，未获取正文；可补截图再提取地点",
                    }
                )
            bookmark_only = False if blocks_by_source.get(source_id) else bookmark_only
        else:
            bookmark_only = False

        source_asset_records = [
            assets[aid] for aid in source.get("assetIds", []) if aid in assets
        ]
        source_type = source.get("sourceType", "other")
        # Photo metadata can supply a time, but screenshot/ticket timestamps
        # are import/capture times, not travel times.
        for state in place_state.values():
            place = state["place"]
            primary = _primary_asset(source, assets, state["evidence"].get("assetId"))
            claims: list[dict[str, Any]] = [
                {"field": "place", "value": place, "evidence": [state["evidence"]]}
            ]
            if state["activity"]:
                claims.append(
                    {
                        "field": "activity",
                        "value": state["activity"],
                        "evidence": [state["evidence"]],
                    }
                )
            if state["time"]:
                claims.append(
                    {
                        "field": "time",
                        "value": state["time"],
                        "evidence": [state.get("time_evidence") or state["evidence"]],
                    }
                )
            if state["cancel"] or state["booking"]:
                evidence = dict(state.get("booking_evidence") or state["evidence"])
                if state["booking"] and not state["cancel"] and source_type == "ticket":
                    evidence["kind"] = "order"
                claims.append(
                    {
                        "field": "booking",
                        "value": "已取消" if state["cancel"] else (state["time"] or "已预约"),
                        "evidence": [evidence],
                    }
                )
            status_hint = (
                "cancelled"
                if state["cancel"]
                else "planned"
                if state["booking"]
                else "candidate"
            )
            proposal: dict[str, Any] = {
                "place": place,
                "assetId": primary,
                "statusHint": status_hint,
                "claims": claims,
            }
            if source_type == "image" and primary is not None:
                asset = assets.get(primary, {})
                observed = asset.get("observedAt") or source.get("observedAt")
                if observed and not state["time"]:
                    evidence = {
                        "kind": "metadata",
                        "sourceId": source_id,
                        "assetId": primary,
                        "snippet": str(observed),
                        "stance": "supports",
                        "locator": {"field": "observedAt", "assetId": primary},
                    }
                    claims.append({"field": "time", "value": observed, "evidence": [evidence]})
                    proposal["startAt"] = observed
                    if isinstance(source.get("timezone"), str):
                        proposal["timezone"] = source["timezone"]
            elif source_type in ("screenshot", "ticket"):
                observed = None
                for asset in source_asset_records:
                    observed = observed or asset.get("observedAt")
                if observed and source_id not in metadata_time_reported:
                    metadata_time_reported.add(source_id)
                    unknowns.append(
                        {
                            "type": "draft",
                            "id": source_id,
                            "field": "time",
                            "reason": "截图/票据的保存时间不作为出行时间",
                        }
                    )
            if place in hints and len(hints[place]) > 1:
                proposal["placeCandidates"] = list(hints[place])
                unknowns.append(
                    {
                        "type": "draft",
                        "id": place,
                        "field": "place",
                        "reason": "存在同名分店/同名地点候选，先作为未定位候选，不自动选择分支",
                    }
                )
            elif any(word in state["snippet"] for word in ("分店", "同名", "哪家店", "两家店")):
                proposal["placeCandidates"] = [place]
                unknowns.append(
                    {
                        "type": "draft",
                        "id": place,
                        "field": "place",
                        "reason": "文本提到分店/同名地点，需确认具体分支",
                    }
                )
            proposals.append(proposal)

        # No text at all for an image source was reported above.

    if not proposals and not intents and all(
        isinstance(source.get("rawText"), str)
        and _URL_RE.search(source.get("rawText") or "")
        and not _URL_RE.sub("", source.get("rawText") or "").strip()
        for source in sources
    ):
        bookmark_only = True
    if not proposals and not intents:
        if not unknowns:
            unknowns.append(
                {
                    "type": "draft",
                    "id": None,
                    "field": "content",
                    "reason": "本次资料没有可回指的文字或 OCR，未生成经历草稿",
                }
            )
    return {
        "proposals": proposals,
        "intents": intents,
        "unknowns": unknowns,
        "excluded": excluded,
        "cityHints": city_hints,
        "bookmarkOnly": bookmark_only,
        "ocr": ocr_result,
    }
