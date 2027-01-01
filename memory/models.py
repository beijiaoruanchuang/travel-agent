"""B · Week 1 data definitions for evidence-backed memory.

The records are plain JSON-serializable :class:`~typing.TypedDict` shapes so
that the Android client, the Python fake service and later HTTP adapters can
share one vocabulary.  The definitions follow docs/产品与开发方案-v6.0.md §07
and docs/开发Agent交互规格-v5.1.md §4/§6.1.

Only definitions and small pure helpers live here.  No model output and no
async result is written to long-term memory without going through
``memory.service.AgentService``.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any, NotRequired, TypedDict
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

SCHEMA_VERSION = 1

# Shared episode status vocabulary (contracts/README.md, v1).
EPISODE_STATUSES = (
    "planned",
    "candidate",
    "visited",
    "unknown",
    "cancelled",
    "skipped",
)
# Only an explicitly confirmed visit enters memories or public projections.
MEMORY_STATUS = "visited"

SOURCE_TYPES = (
    "share",
    "text",
    "link",
    "image",
    "screenshot",
    "ticket",
    "audio",
    "video",
    "other",
)
ASSET_KINDS = ("image", "audio", "video", "text")
TIME_ROLES = ("captured", "imported", "ordered", "event", "unknown")
LOCATION_PRECISIONS = ("none", "coarse", "precise")
SOURCE_ASSET_STATUSES = ("available", "missing", "unreadable", "revoked", "deleted")

INTENT_STATUSES = ("open", "paused", "completed", "abandoned")
SCOPE_VALUES = ("this_trip", "global", "once")

EVIDENCE_KINDS = (
    "quote",
    "ocr",
    "image",
    "frame",
    "audio",
    "metadata",
    "order",
    "payment",
    "user_statement",
)
EVIDENCE_STANCES = ("supports", "refutes")
CONFIRMATION_STATUSES = ("candidate", "confirmed", "denied")

CLAIM_FIELDS = (
    "time",
    "place",
    "activity",
    "amount",
    "feeling",
    "booking",
    "companion",
    "purpose",
)
CLAIM_STATUSES = ("candidate", "confirmed", "denied", "conflict")

# What a kind of evidence is allowed to support.  A photo does not prove who
# paid for a dish; an order proves a reservation, not a visit.
EVIDENCE_SUPPORTS: dict[str, frozenset[str]] = {
    "quote": frozenset(CLAIM_FIELDS),
    "ocr": frozenset(CLAIM_FIELDS),
    "audio": frozenset(CLAIM_FIELDS),
    "user_statement": frozenset(CLAIM_FIELDS),
    "image": frozenset({"place", "activity", "purpose"}),
    "frame": frozenset({"place", "activity", "purpose"}),
    "metadata": frozenset({"time", "place"}),
    "order": frozenset({"booking", "time", "place", "amount"}),
    "payment": frozenset({"amount", "time", "place"}),
}

HYPOTHESIS_STATUSES = ("candidate", "enabled", "disabled", "denied")
WORK_AUDIENCES = ("private", "friends", "public")
WORK_FORMATS = ("zine", "guide")
WORK_STATUSES = ("draft", "final")

FEEDBACK_TARGETS = ("work", "recommendation", "hypothesis", "episode", "claim")
FEEDBACK_ACTIONS = (
    "replace",
    "keep",
    "reject",
    "export",
    "edit",
    "remove",
    "highlight",
    "unhighlight",
)
FEEDBACK_SCOPES = ("current_work", "candidate_understanding", "global")

JOB_STATUSES = ("queued", "done", "discarded", "cancelled", "failed")


class Location(TypedDict):
    lat: float
    lng: float
    accuracyM: NotRequired[float]


class Source(TypedDict):
    """Original material.  URI is an internal reference, never public output."""

    sourceId: str
    owner: str
    sourceType: str
    uri: NotRequired[str | None]
    normalizedUrl: NotRequired[str | None]
    rawText: NotRequired[str | None]
    hash: NotRequired[str | None]
    receivedAt: NotRequired[str | None]
    observedAt: NotRequired[str | None]
    timeRole: str
    timezone: NotRequired[str | None]
    location: NotRequired[Location | None]
    locationPrecision: str
    tripId: NotRequired[str | None]
    scope: str
    status: str
    batchId: NotRequired[str | None]
    assetIds: list[str]
    duplicateOf: NotRequired[str | None]
    revision: int


class Asset(TypedDict):
    """One traceable material item (original or private import copy)."""

    assetId: str
    sourceId: str
    owner: str
    kind: str
    uri: NotRequired[str | None]
    text: NotRequired[str | None]
    hash: NotRequired[str | None]
    mime: NotRequired[str | None]
    width: NotRequired[int | None]
    height: NotRequired[int | None]
    durationMs: NotRequired[int | None]
    sizeBytes: NotRequired[int]
    observedAt: NotRequired[str | None]
    timeRole: str
    timezone: NotRequired[str | None]
    location: NotRequired[Location | None]
    locationPrecision: str
    status: str
    tripId: NotRequired[str | None]
    scope: str
    duplicateOf: NotRequired[str | None]
    revision: int


class Intent(TypedDict):
    """A wish / purpose kept separately from a planned stop."""

    intentId: str
    owner: str
    statement: str
    sourceIds: list[str]
    evidenceIds: list[str]
    conditions: list[str]
    purpose: str
    tripId: NotRequired[str | None]
    status: str
    scope: str
    validUntil: NotRequired[str | None]
    createdRevision: int
    revision: int


class Evidence(TypedDict):
    """A pointer back to the exact quote / OCR box / frame / audio segment."""

    evidenceId: str
    owner: str
    sourceId: NotRequired[str | None]
    assetId: NotRequired[str | None]
    kind: str
    locator: dict[str, Any]
    snippet: str
    stance: str
    observedAt: NotRequired[str | None]
    confirmation: str
    confidence: NotRequired[float | None]
    revision: int


class Claim(TypedDict):
    """One statement (time, place, activity, amount, feeling...) with evidence."""

    claimId: str
    owner: str
    episodeId: str
    field: str
    value: Any
    evidenceIds: list[str]
    sourceIds: list[str]
    status: str
    confidence: NotRequired[float | None]
    revision: int


class Episode(TypedDict):
    """A reconstructed experience; status is never inferred as visited."""

    episodeId: str
    owner: str
    tripId: NotRequired[str | None]
    place: str
    assetId: str | None
    status: str
    share: bool
    tip: str
    privateNote: str
    startAt: NotRequired[str | None]
    endAt: NotRequired[str | None]
    timezone: NotRequired[str | None]
    claimIds: list[str]
    sourceIds: list[str]
    intentIds: list[str]
    placeCandidates: NotRequired[list[str]]
    duplicateGroup: NotRequired[str | None]
    revision: int


class Hypothesis(TypedDict):
    """A candidate or enabled understanding, never created by a model as enabled."""

    hypothesisId: str
    owner: str
    statement: str
    useScope: str
    companionScope: str
    evidenceIds: list[str]
    basisClaimIds: list[str]
    alternatives: list[str]
    status: str
    tripId: NotRequired[str | None]
    scope: str
    validUntil: NotRequired[str | None]
    confirmed: bool
    disabledReason: NotRequired[str | None]
    feedbackIds: list[str]
    revision: int


class Feedback(TypedDict):
    """A user feedback record limited to what was actually shown or chosen."""

    feedbackId: str
    owner: str
    targetType: str
    targetId: str
    action: str
    reason: str
    before: Any
    after: Any
    presentedIds: list[str]
    scope: str
    operationId: str
    undone: bool
    targetRevision: NotRequired[int]
    context: NotRequired[dict[str, Any]]
    revision: int


class WorkLayer(TypedDict):
    id: str
    type: str
    assetId: NotRequired[str | None]
    rect: list[float]
    fit: NotRequired[str]
    lock: list[str]
    claimIds: NotRequired[list[str]]
    text: NotRequired[str]
    style: NotRequired[str]


class WorkPage(TypedDict):
    id: str
    role: str
    episodeIds: list[str]
    layers: list[WorkLayer]


class Work(TypedDict):
    schema: int
    workId: str
    owner: str
    tripId: str
    revision: int
    graphRevision: int
    audience: str
    format: str
    pageMm: list[int]
    pages: list[WorkPage]
    locks: list[Any]
    status: str
    needsReview: bool
    reviewReason: NotRequired[str | None]
    blocked: bool
    blockReason: NotRequired[str | None]
    createdRevision: int


class Job(TypedDict):
    jobId: str
    kind: str
    operationId: str
    inputDigest: str
    baseRevision: int
    status: str
    attempts: int
    createdRevision: int
    owner: NotRequired[str]
    sourceIds: list[str]
    assetIds: NotRequired[list[str]]
    tripId: NotRequired[str | None]
    error: NotRequired[str | None]


# ---------------------------------------------------------------------------
# Small pure helpers shared by the fake service and later adapters.
# ---------------------------------------------------------------------------

_TRACKING_QUERY_KEYS = {"spm", "from", "share_from", "share_token", "sharesource"}


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def stable_digest(value: Any) -> str:
    """Digest used for idempotency and async input fingerprints."""
    canonical = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def normalize_url(url: str) -> str:
    """Normalize an http(s) link: case-fold host, drop fragment/tracking params."""
    if not isinstance(url, str) or not url.strip():
        raise ValueError("url must be a non-empty string")
    parts = urlsplit(url.strip())
    if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
        raise ValueError("url must be http(s)")
    pairs = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith("utm_")
        and key.lower() not in _TRACKING_QUERY_KEYS
    ]
    pairs.sort()
    return urlunsplit(
        (
            parts.scheme.lower(),
            parts.netloc.lower(),
            parts.path or "/",
            urlencode(pairs),
            "",
        )
    )


def parse_iso(value: Any) -> datetime:
    """Parse an ISO-8601 timestamp; raises ValueError on bad input."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("expected an ISO-8601 timestamp")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    return datetime.fromisoformat(text)


def is_location(value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    lat = value.get("lat")
    lng = value.get("lng")
    accuracy = value.get("accuracyM")
    if type(lat) not in (int, float) or type(lng) not in (int, float):
        return False
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return False
    if accuracy is not None and (type(accuracy) not in (int, float) or accuracy < 0):
        return False
    return True


def evidence_can_support(kind: str, field: str) -> bool:
    return field in EVIDENCE_SUPPORTS.get(kind, frozenset())
