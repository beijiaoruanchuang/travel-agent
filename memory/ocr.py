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

import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
from pathlib import Path
from typing import Any, Mapping

_CONTROL_SPACE = re.compile(r"[ \t\u3000]+")
MAX_OCR_IMAGE_BYTES = 32 * 1024 * 1024


class OcrEngineError(RuntimeError):
    """Stable error for the optional local OCR engine adapter."""

    def __init__(self, code: str, message: str, details: Any = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details

    def to_dict(self) -> dict[str, Any]:
        error: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.details is not None:
            error["details"] = self.details
        return {"ok": False, "error": error}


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


def find_tesseract() -> str | None:
    """Find a local Tesseract executable without downloading anything."""
    configured = os.environ.get("TESSERACT_CMD")
    if configured and Path(configured).is_file():
        return str(Path(configured))
    discovered = shutil.which("tesseract")
    if discovered:
        return discovered
    local_tools = (
        Path(__file__).resolve().parents[1] / ".tools" / "Tesseract-OCR" / "tesseract.exe"
    )
    candidates = [
        local_tools,
        Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
        Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Tesseract-OCR" / "tesseract.exe",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def _join_ocr_tokens(parts: list[str]) -> str:
    result = ""
    punctuation = set("，。！？；：、,.!?;:")
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if not result:
            result = part
            continue
        if (
            result[-1] in punctuation
            or part[0] in punctuation
            or "\u4e00" <= result[-1] <= "\u9fff"
            or "\u4e00" <= part[0] <= "\u9fff"
        ):
            result += part
        else:
            result += " " + part
    return result


class TesseractOcr:
    """Optional real local OCR using the Tesseract command line.

    The caller passes already-selected image bytes; the adapter writes only a
    short-lived temporary file and returns chunks accepted by
    ``AgentService.reconstruct(ocrChunks=...)``.  No network or model key is
    involved.  Language data must already be installed (``chi_sim+eng`` by
    default); a missing language fails explicitly instead of silently using a
    different model.
    """

    def __init__(
        self,
        command: str | None = None,
        *,
        lang: str = "chi_sim+eng",
        psm: int = 6,
        timeout: float = 60.0,
        check_lang: bool = True,
    ):
        self.command = command or find_tesseract()
        if not self.command:
            raise OcrEngineError(
                "OCR_ENGINE_MISSING",
                "Tesseract was not found; install it or set TESSERACT_CMD",
            )
        if not isinstance(lang, str) or not lang.strip():
            raise ValueError("lang must be a non-empty string")
        if type(psm) is not int or not 0 <= psm <= 13:
            raise ValueError("psm must be an integer between 0 and 13")
        if type(timeout) not in (int, float) or timeout <= 0:
            raise ValueError("timeout must be a positive number")
        self.lang = lang.strip()
        self.psm = psm
        self.timeout = float(timeout)
        self._languages: set[str] | None = None
        if check_lang:
            self._require_languages()

    def available_languages(self) -> set[str]:
        if self._languages is None:
            completed = subprocess.run(
                [self.command, "--list-langs"],
                capture_output=True,
                timeout=self.timeout,
                check=False,
            )
            if completed.returncode != 0:
                raise OcrEngineError(
                    "OCR_ENGINE_FAILED", "Tesseract could not list languages"
                )
            output = completed.stdout.decode("utf-8", "replace") + completed.stderr.decode(
                "utf-8", "replace"
            )
            self._languages = {
                line.strip()
                for line in output.splitlines()
                if line.strip() and not line.lower().startswith("list of available")
            }
        return self._languages

    def _require_languages(self) -> None:
        requested = [part for part in self.lang.split("+") if part]
        available = self.available_languages()
        missing = [part for part in requested if part not in available]
        if missing:
            raise OcrEngineError(
                "OCR_LANG_MISSING",
                "Tesseract language data is missing: " + ", ".join(missing),
                {"missing": missing, "available": sorted(available)},
            )

    def read_chunks(
        self,
        image: bytes,
        *,
        source_id: str | None = None,
        asset_id: str | None = None,
        page: int = 1,
        offset_x: float = 0,
        offset_y: float = 0,
    ) -> list[dict[str, Any]]:
        if not isinstance(image, (bytes, bytearray)) or not image:
            raise OcrEngineError("INVALID_IMAGE", "image bytes are required")
        if len(image) > MAX_OCR_IMAGE_BYTES:
            raise OcrEngineError("INVALID_IMAGE", "image is too large")
        if type(page) is not int or page < 1:
            raise ValueError("page must be a positive integer")
        if type(offset_x) not in (int, float) or type(offset_y) not in (int, float):
            raise ValueError("offsets must be numbers")
        suffix = ".png"
        handle, path = tempfile.mkstemp(prefix="tushiji-ocr-", suffix=suffix)
        try:
            with os.fdopen(handle, "wb") as output:
                output.write(bytes(image))
            completed = subprocess.run(
                [
                    self.command,
                    path,
                    "stdout",
                    "-l",
                    self.lang,
                    "--psm",
                    str(self.psm),
                    "tsv",
                ],
                capture_output=True,
                timeout=self.timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise OcrEngineError("OCR_TIMEOUT", "Tesseract timed out") from exc
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass
        if completed.returncode != 0:
            raise OcrEngineError("OCR_FAILED", "Tesseract failed on the selected image")
        text = completed.stdout.decode("utf-8", "replace")
        rows = text.splitlines()
        if not rows:
            return []
        words: dict[tuple[str, str, str, str], list[dict[str, Any]]] = {}
        for line in rows[1:]:
            columns = line.split("\t", 11)
            if len(columns) < 12 or columns[0].strip() != "5":
                continue
            token = columns[11].strip()
            if not token:
                continue
            try:
                left, top, width, height = (
                    float(columns[6]), float(columns[7]),
                    float(columns[8]), float(columns[9]),
                )
                confidence = float(columns[10])
            except ValueError:
                continue
            key = (columns[1], columns[2], columns[3], columns[4])
            words.setdefault(key, []).append(
                {
                    "text": token,
                    "box": [left, top, left + width, top + height],
                    "confidence": max(0.0, min(1.0, confidence / 100.0)),
                }
            )
        blocks: list[dict[str, Any]] = []
        for key in sorted(
            words,
            key=lambda k: (
                int(k[0]) if k[0].isdigit() else 0,
                min(item["box"][1] for item in words[k]),
                min(item["box"][0] for item in words[k]),
            ),
        ):
            group = words[key]
            raw = _join_ocr_tokens([item["text"] for item in group])
            box = [
                min(item["box"][0] for item in group),
                min(item["box"][1] for item in group),
                max(item["box"][2] for item in group),
                max(item["box"][3] for item in group),
            ]
            confidence = sum(item["confidence"] for item in group) / len(group)
            blocks.append(
                {
                    "rawText": raw,
                    "text": normalize_ocr_text(raw),
                    "box": [
                        round(box[0] + offset_x, 3),
                        round(box[1] + offset_y, 3),
                        round(box[2] + offset_x, 3),
                        round(box[3] + offset_y, 3),
                    ],
                    "confidence": round(confidence, 4),
                }
            )
        return [
            {
                "sourceId": source_id,
                "assetId": asset_id,
                "page": page,
                "offsetX": offset_x,
                "offsetY": offset_y,
                "blocks": blocks,
            }
        ]

    def recognize(
        self,
        image: bytes,
        *,
        source_id: str | None = None,
        asset_id: str | None = None,
        page: int = 1,
    ) -> dict[str, Any]:
        chunks = self.read_chunks(
            image, source_id=source_id, asset_id=asset_id, page=page
        )
        return {"chunks": chunks, "ocr": postprocess_ocr(chunks)}


def _rapidocr_class():
    try:
        from rapidocr_onnxruntime import RapidOCR
        return RapidOCR
    except ImportError:
        local = Path(__file__).resolve().parents[1] / ".tools" / "pylibs"
        if local.is_dir():
            import sys

            if str(local) not in sys.path:
                sys.path.insert(0, str(local))
            try:
                from rapidocr_onnxruntime import RapidOCR
                return RapidOCR
            except ImportError:
                pass
    raise OcrEngineError(
        "OCR_ENGINE_MISSING",
        "RapidOCR is not installed; install rapidocr_onnxruntime or use TesseractOcr",
    )


class RapidOcr:
    """Optional real local Chinese OCR through RapidOCR/ONNXRuntime.

    The package is an optional local dependency; the repository itself stays
    dependency-free.  Models run on-device (no network) and only explicitly
    selected image bytes are processed.
    """

    def __init__(self, engine: Any = None):
        if engine is None:
            engine_class = _rapidocr_class()
            try:
                engine = engine_class()
            except Exception as exc:  # model/runtime load failure
                raise OcrEngineError(
                    "OCR_ENGINE_FAILED", "RapidOCR could not initialise"
                ) from exc
        self._engine = engine

    def read_chunks(
        self,
        image: bytes,
        *,
        source_id: str | None = None,
        asset_id: str | None = None,
        page: int = 1,
        offset_x: float = 0,
        offset_y: float = 0,
    ) -> list[dict[str, Any]]:
        if not isinstance(image, (bytes, bytearray)) or not image:
            raise OcrEngineError("INVALID_IMAGE", "image bytes are required")
        if len(image) > MAX_OCR_IMAGE_BYTES:
            raise OcrEngineError("INVALID_IMAGE", "image is too large")
        if type(page) is not int or page < 1:
            raise ValueError("page must be a positive integer")
        if type(offset_x) not in (int, float) or type(offset_y) not in (int, float):
            raise ValueError("offsets must be numbers")
        try:
            import io

            import numpy as np
            from PIL import Image

            array = np.array(Image.open(io.BytesIO(bytes(image))).convert("RGB"))
        except Exception as exc:
            raise OcrEngineError("INVALID_IMAGE", "image could not be decoded") from exc
        try:
            result, _elapsed = self._engine(array)
        except Exception as exc:
            raise OcrEngineError("OCR_FAILED", "RapidOCR failed on the selected image") from exc
        blocks: list[dict[str, Any]] = []
        for item in result or []:
            try:
                box, raw_text, score = item[0], item[1], item[2]
                xs = [float(point[0]) for point in box]
                ys = [float(point[1]) for point in box]
                raw = str(raw_text)
                if not raw.strip():
                    continue
                blocks.append(
                    {
                        "rawText": raw,
                        "text": normalize_ocr_text(raw),
                        "box": [
                            round(min(xs) + offset_x, 3),
                            round(min(ys) + offset_y, 3),
                            round(max(xs) + offset_x, 3),
                            round(max(ys) + offset_y, 3),
                        ],
                        "confidence": round(max(0.0, min(1.0, float(score))), 4),
                    }
                )
            except (IndexError, TypeError, ValueError):
                continue
        blocks.sort(key=lambda item: (item["box"][1], item["box"][0]))
        return [
            {
                "sourceId": source_id,
                "assetId": asset_id,
                "page": page,
                "offsetX": offset_x,
                "offsetY": offset_y,
                "blocks": blocks,
            }
        ]

    def recognize(
        self,
        image: bytes,
        *,
        source_id: str | None = None,
        asset_id: str | None = None,
        page: int = 1,
    ) -> dict[str, Any]:
        chunks = self.read_chunks(
            image, source_id=source_id, asset_id=asset_id, page=page
        )
        return {"chunks": chunks, "ocr": postprocess_ocr(chunks)}
