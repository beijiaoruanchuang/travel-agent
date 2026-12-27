"""B · Pure OCR post-processing.

The Android client or a future OCR adapter supplies raw text blocks.  This
module does the deterministic part only:

* normalizes whitespace / full-width text while keeping the recognized
  original snippet;
* restores page coordinates for long screenshots that were OCR-ed in
  overlapping chunks;
* merges lines recognized twice in the overlapping area;
* sorts blocks in reading order and builds line groups.

No OCR engine, model or network call happens here.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Mapping

_CONTROL_SPACE = re.compile(r"[ \t\u3000]+")


def normalize_ocr_text(text: str) -> str:
    """Normalize OCR text for matching while preserving line structure."""
    if not isinstance(text, str):
        raise ValueError("OCR text must be a string")
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = []
    for line in text.split("\n"):
        cleaned = _CONTROL_SPACE.sub(" ", line).strip()
        if cleaned:
            lines.append(cleaned)
    return "\n".join(lines).strip()


def _box(value: Any) -> list[float]:
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise ValueError("OCR box must be [x0, y0, x1, y1]")
    if any(type(v) not in (int, float) for v in value):
        raise ValueError("OCR box coordinates must be numbers")
    x0, y0, x1, y1 = (float(v) for v in value)
    if x0 > x1:
        x0, x1 = x1, x0
    if y0 > y1:
        y0, y1 = y1, y0
    if x1 == x0 or y1 == y0:
        raise ValueError("OCR box must have positive width and height")
    return [x0, y0, x1, y1]


def _overlap(a: list[float], b: list[float]) -> tuple[float, float, float, float]:
    width = min(a[2], b[2]) - max(a[0], b[0])
    height = min(a[3], b[3]) - max(a[1], b[1])
    return max(0.0, width), max(0.0, height), a[2] - a[0], a[3] - a[1]


def _confidence(value: Any) -> float | None:
    if value is None:
        return None
    if type(value) not in (int, float):
        raise ValueError("confidence must be a number or null")
    if not 0 <= value <= 1:
        raise ValueError("confidence must be between 0 and 1")
    return float(value)


def _texts_match(a: str, b: str) -> bool:
    if not a or not b:
        return False
    if a == b:
        return True
    return a in b or b in a


def _merge_blocks(first: Mapping[str, Any], second: Mapping[str, Any]) -> dict[str, Any]:
    # Keep the more complete text; if both are complete keep the higher
    # confidence one.  The raw snippet always comes from the same source.
    if len(second["text"]) > len(first["text"]):
        text, raw, confidence = second["text"], second["rawText"], second.get("confidence")
    elif len(first["text"]) >= len(second["text"]):
        text, raw, confidence = first["text"], first["rawText"], first.get("confidence")
    if first.get("confidence") is not None and second.get("confidence") is not None:
        if len(first["text"]) == len(second["text"]):
            if second.get("confidence") > first.get("confidence"):
                text, raw, confidence = second["text"], second["rawText"], second["confidence"]
            else:
                text, raw, confidence = first["text"], first["rawText"], first["confidence"]
        else:
            confidence = max(first["confidence"], second["confidence"])
    elif confidence is None:
        confidence = second.get("confidence") or first.get("confidence")
    merged = dict(first)
    merged.update(
        {
            "text": text,
            "rawText": raw,
            "box": [
                min(first["box"][0], second["box"][0]),
                min(first["box"][1], second["box"][1]),
                max(first["box"][2], second["box"][2]),
                max(first["box"][3], second["box"][3]),
            ],
            "confidence": confidence,
        }
    )
    if first.get("sourceId") is None and second.get("sourceId") is not None:
        merged["sourceId"] = second["sourceId"]
    if first.get("assetId") is None and second.get("assetId") is not None:
        merged["assetId"] = second["assetId"]
    return merged


def postprocess_ocr(
    chunks: Any,
    *,
    overlap_ratio: float = 0.5,
    line_tolerance: float = 0.5,
    min_confidence: float = 0.0,
) -> dict[str, Any]:
    """Restore coordinates from OCR chunks and merge overlapping lines.

    ``chunks`` is a list of objects::

        {"sourceId": "source-1", "assetId": "asset-1", "page": 1,
         "offsetX": 0, "offsetY": 0,
         "blocks": [{"text": "北山街", "box": [10, 20, 180, 50],
                     "rawText": "北山街", "confidence": 0.92}]}

    A chunk's block coordinates are relative to that chunk.  ``offsetY`` is
    the position of the chunk in the whole long image; the restored absolute
    box is kept on every block.  Blocks recognized twice in the overlap area
    are merged if their boxes overlap vertically and their normalized text is
    equal or one contains the other.  The original snippet (``rawText``),
    page number and box are preserved for evidence locators.
    """
    if not isinstance(chunks, list):
        raise ValueError("OCR chunks must be a list")
    if not 0 <= overlap_ratio <= 1 or not 0 <= line_tolerance <= 1:
        raise ValueError("overlap thresholds must be between 0 and 1")
    blocks: list[dict[str, Any]] = []
    for chunk_index, chunk in enumerate(chunks):
        if not isinstance(chunk, Mapping):
            raise ValueError(f"OCR chunk #{chunk_index} must be an object")
        raw_blocks = chunk.get("blocks")
        if not isinstance(raw_blocks, list):
            raise ValueError(f"OCR chunk #{chunk_index} blocks must be a list")
        page = chunk.get("page", 1)
        if type(page) is not int or page < 1:
            raise ValueError("OCR page must be a positive integer")
        offset_x = chunk.get("offsetX", 0)
        offset_y = chunk.get("offsetY", 0)
        if type(offset_x) not in (int, float) or type(offset_y) not in (int, float):
            raise ValueError("OCR chunk offsets must be numbers")
        source_id = chunk.get("sourceId")
        asset_id = chunk.get("assetId")
        if source_id is not None and not isinstance(source_id, str):
            raise ValueError("OCR sourceId must be a string or null")
        if asset_id is not None and not isinstance(asset_id, str):
            raise ValueError("OCR assetId must be a string or null")
        for block_index, block in enumerate(raw_blocks):
            if not isinstance(block, Mapping):
                raise ValueError(f"OCR block #{block_index} must be an object")
            raw_text = block.get("rawText", block.get("text"))
            if not isinstance(raw_text, str):
                raise ValueError("OCR block text must be a string")
            normalized = normalize_ocr_text(raw_text)
            if not normalized:
                continue
            confidence = _confidence(block.get("confidence"))
            if confidence is not None and confidence < min_confidence:
                continue
            box = _box(block.get("box"))
            restored = [
                round(box[0] + offset_x, 3),
                round(box[1] + offset_y, 3),
                round(box[2] + offset_x, 3),
                round(box[3] + offset_y, 3),
            ]
            blocks.append(
                {
                    "text": normalized,
                    "rawText": raw_text,
                    "box": restored,
                    "page": page,
                    "confidence": confidence,
                    "sourceId": source_id,
                    "assetId": asset_id,
                    "blockId": block.get("blockId"),
                }
            )
    blocks.sort(key=lambda item: (item["page"], item["box"][1], item["box"][0]))

    # Merge overlapping duplicates until stable (a merge can join a third
    # block that overlapped either original).
    changed = True
    while changed:
        changed = False
        merged: list[dict[str, Any]] = []
        for block in blocks:
            target = None
            for index, existing in enumerate(merged):
                if existing["page"] != block["page"]:
                    continue
                if (
                    existing.get("assetId") is not None
                    and block.get("assetId") is not None
                    and existing.get("assetId") != block.get("assetId")
                ):
                    continue
                width, height, wa, ha = _overlap(existing["box"], block["box"])
                if width <= 0 or height <= 0:
                    continue
                if height / min(ha, block["box"][3] - block["box"][1]) < overlap_ratio:
                    continue
                if width / min(wa, block["box"][2] - block["box"][0]) < 0.25:
                    continue
                if not _texts_match(existing["text"], block["text"]):
                    continue
                merged[index] = _merge_blocks(existing, block)
                target = index
                changed = True
                break
            if target is None:
                merged.append(dict(block))
        blocks = sorted(merged, key=lambda item: (item["page"], item["box"][1], item["box"][0]))

    # Group blocks that sit on the same visual line (useful for document
    # parsing and for showing one OCR line at a time).
    lines: list[dict[str, Any]] = []
    for block in blocks:
        matched = None
        for line in lines:
            if line["page"] != block["page"]:
                continue
            if (
                line.get("assetId") is not None
                and block.get("assetId") is not None
                and line.get("assetId") != block.get("assetId")
            ):
                continue
            _width, height, _wa, hb = _overlap(line["box"], block["box"])
            if height / min(hb, block["box"][3] - block["box"][1]) >= line_tolerance:
                matched = line
                break
        if matched is None:
            lines.append(
                {
                    "text": block["text"],
                    "rawText": block["rawText"],
                    "box": list(block["box"]),
                    "page": block["page"],
                    "confidence": block.get("confidence"),
                    "sourceId": block.get("sourceId"),
                    "assetId": block.get("assetId"),
                    "_raw": [block["rawText"]],
                    "_text": [block["text"]],
                    "_confidence": [block.get("confidence")],
                }
            )
            continue
        matched["_raw"].append(block["rawText"])
        matched["_text"].append(block["text"])
        matched["_confidence"].append(block.get("confidence"))
        matched["rawText"] = " ".join(matched["_raw"])
        matched["text"] = normalize_ocr_text(" ".join(matched["_text"]))
        matched["box"] = [
            min(matched["box"][0], block["box"][0]),
            min(matched["box"][1], block["box"][1]),
            max(matched["box"][2], block["box"][2]),
            max(matched["box"][3], block["box"][3]),
        ]
        known = [value for value in matched["_confidence"] if value is not None]
        matched["confidence"] = min(known) if known else None
    for line in lines:
        line.pop("_raw", None)
        line.pop("_text", None)
        line.pop("_confidence", None)
    lines.sort(key=lambda item: (item["page"], item["box"][1], item["box"][0]))
    return {"blocks": blocks, "lines": lines, "chunkCount": len(chunks)}
