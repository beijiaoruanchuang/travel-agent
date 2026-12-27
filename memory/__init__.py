"""B · Normalize evidence-backed episodes at the integration boundary.

``visits`` is the original shared-contract helper used by the other domain
modules.  The week-1 data definitions and the in-memory fake Agent API are
re-exported so tests and the future adapter share one import point.
"""

from .models import (
    CLAIM_FIELDS,
    CLAIM_STATUSES,
    EPISODE_STATUSES,
    EVIDENCE_KINDS,
    HYPOTHESIS_STATUSES,
    INTENT_STATUSES,
    SOURCE_TYPES,
    WORK_AUDIENCES,
    WORK_FORMATS,
)
from .service import AgentError, AgentService

__all__ = [
    "visits",
    "AgentError",
    "AgentService",
    "CLAIM_FIELDS",
    "CLAIM_STATUSES",
    "EPISODE_STATUSES",
    "EVIDENCE_KINDS",
    "HYPOTHESIS_STATUSES",
    "INTENT_STATUSES",
    "SOURCE_TYPES",
    "WORK_AUDIENCES",
    "WORK_FORMATS",
]


def visits(trip):
    if type(trip["version"]) is not int or trip["version"] != 1:
        raise ValueError("unsupported contract")
    ids = trip["assets"]
    if not isinstance(ids, list) or not all(isinstance(i, str) and i.strip() for i in ids):
        raise ValueError("invalid assets")
    assets = set(ids)
    seen = set()
    result = []
    for event in trip["episodes"]:
        key = event["episodeId"]
        asset = event["assetId"]
        if event["status"] not in EPISODE_STATUSES:
            raise ValueError("invalid episode status")
        if (not isinstance(key, str) or not key.strip() or key in seen
                or (asset is not None and (not isinstance(asset, str) or asset not in assets))):
            raise ValueError("duplicate episode or missing evidence")
        seen.add(key)
        if event["status"] == "visited":
            result.append(event)
    return result
