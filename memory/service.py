"""B · In-memory Agent API with deterministic offline post-processing.

An in-memory, dependency-free implementation of the nine internal commands
``capture / reconstruct / suggest / revisePlan / correct / undo / learn /
forget / compose`` plus the async version check.  It is deliberately *fake*:

* no OCR engine, speech, image or language model is called; ``reconstruct``
  can however post-process supplied OCR chunks and build a rule-based local
  draft (see ``memory.ocr`` / ``memory.extract``);
* nothing is persisted (member A owns the inbox / SQLite storage);
* routes, budgets and plan adoption are not calculated (member C owns them);
* a composed Work is only a placeholder draft, export is reported as not
  connected instead of pretending success.

Everything else mirrors the shared protocol: every write carries an
``operationId`` and ``baseRevision``; repeated operation ids are idempotent;
stale async results are discarded; user corrections win over model output;
models may only propose candidates and never enable a long-term preference by
themselves.
"""

from __future__ import annotations

import copy
from functools import wraps
from threading import RLock
import json
import os
from pathlib import Path
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Callable, Mapping

from .extract import extract_draft
from .models import (
    ASSET_KINDS,
    CLAIM_FIELDS,
    CLAIM_STATUSES,
    EPISODE_STATUSES,
    EVIDENCE_KINDS,
    EVIDENCE_STANCES,
    FEEDBACK_ACTIONS,
    FEEDBACK_SCOPES,
    FEEDBACK_TARGETS,
    HYPOTHESIS_STATUSES,
    INTENT_STATUSES,
    LOCATION_PRECISIONS,
    SCOPE_VALUES,
    SOURCE_ASSET_STATUSES,
    SOURCE_TYPES,
    TIME_ROLES,
    WORK_AUDIENCES,
    WORK_FORMATS,
    evidence_can_support,
    is_location,
    normalize_url,
    parse_iso,
    sha256_text,
    stable_digest,
)

_OBJECT_TYPES = (
    "sources",
    "assets",
    "intents",
    "episodes",
    "claims",
    "evidence",
    "hypotheses",
    "feedbacks",
    "works",
)
_DIFF_TYPES = _OBJECT_TYPES + ("jobs",)
_SINGULAR = {
    "sources": "source",
    "assets": "asset",
    "intents": "intent",
    "episodes": "episode",
    "claims": "claim",
    "evidence": "evidence",
    "hypotheses": "hypothesis",
    "feedbacks": "feedback",
    "works": "work",
    "jobs": "job",
}
_READ_ONLY_COMMANDS = {"suggest", "revisePlan"}

_CORRECTABLE_FIELDS = {
    "episode": {
        "place",
        "status",
        "share",
        "tip",
        "privateNote",
        "startAt",
        "endAt",
        "timezone",
        "intentIds",
        "assetId",
        "tripId",
        "placeCandidates",
    },
    "claim": {"value", "status", "field"},
    "intent": {
        "statement",
        "conditions",
        "purpose",
        "status",
        "scope",
        "tripId",
        "validUntil",
    },
    "hypothesis": {
        "statement",
        "useScope",
        "companionScope",
        "status",
        "scope",
        "validUntil",
        "confirmed",
        "basisClaimIds",
        "evidenceIds",
        "alternatives",
    },
}
_TARGET_COLLECTIONS = {
    "episode": "episodes",
    "claim": "claims",
    "intent": "intents",
    "hypothesis": "hypotheses",
    "source": "sources",
    "asset": "assets",
    "work": "works",
}


class AgentError(Exception):
    """Structured failure for every fake API command."""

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


def _serialized(method):
    """Keep revision checks, rollback and readers atomic within one instance."""
    @wraps(method)
    def guarded(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return guarded


class AgentService:
    """In-memory fake of member B's agent service.

    Parameters
    ----------
    clock:
        Callable returning an ISO-8601 string; injectable for deterministic
        tests.
    storage_limit_bytes:
        Optional fake storage budget.  A capture that would exceed it fails
        with ``STORAGE_FULL`` and writes nothing.
    storage_path:
        Optional private JSON file for host-side persistence.  When set,
        every successful write is saved atomically before it is reported;
        a save failure rolls the command back and raises ``PERSISTENCE_FAILED``.
        Read-only proposals are not persisted and must be recomputed after a
        restart.  A corrupt file fails closed instead of being overwritten.
    """

    def __init__(
        self,
        *,
        clock: Callable[[], str] | None = None,
        storage_limit_bytes: int | None = None,
        storage_path: str | Path | None = None,
    ):
        if storage_limit_bytes is not None and (
            type(storage_limit_bytes) is not int or storage_limit_bytes < 0
        ):
            raise ValueError("storage_limit_bytes must be a nonnegative integer")
        if storage_path is not None and (
            not isinstance(storage_path, (str, Path)) or not str(storage_path).strip()
        ):
            raise ValueError("storage_path must be a non-empty path or null")
        self._clock = clock or (
            lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
        )
        self._storage_limit_bytes = storage_limit_bytes
        self._storage_path = str(storage_path) if storage_path is not None else None
        self._lock = RLock()
        self._revision = 0
        self._objects: dict[str, dict[str, dict[str, Any]]] = {
            name: {} for name in _OBJECT_TYPES
        }
        self._jobs: dict[str, dict[str, Any]] = {}
        self._proposals: dict[str, dict[str, Any]] = {}
        self._operations: dict[str, dict[str, Any]] = {}
        self._counters: dict[str, int] = defaultdict(int)
        self._load_state()
        self._handlers = {
            "capture": self._capture,
            "reconstruct": self._reconstruct,
            "suggest": self._suggest,
            "revisePlan": self._revise_plan,
            "correct": self._correct,
            "undo": self._undo,
            "learn": self._learn,
            "forget": self._forget,
            "feedback": self._feedback,
            "compose": self._compose,
            "applyAsync": self._apply_async,
        }

    # ------------------------------------------------------------------
    # Public entry points
    # ------------------------------------------------------------------
    @property
    @_serialized
    def revision(self) -> int:
        return self._revision

    @_serialized
    def execute(self, command: str, payload: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Run one command atomically and return the shared response envelope."""
        if not isinstance(command, str) or command not in self._handlers:
            raise AgentError("UNKNOWN_COMMAND", f"unknown command: {command}")
        if payload is None:
            payload = {}
        if not isinstance(payload, Mapping):
            raise AgentError("INVALID_REQUEST", "payload must be an object")
        payload = copy.deepcopy(dict(payload))
        operation_id = payload.get("operationId")
        if not isinstance(operation_id, str) or not operation_id.strip():
            raise AgentError("INVALID_REQUEST", "operationId is required")
        digest = self._operation_digest(command, payload)
        prior = self._operations.get(operation_id)
        if prior is not None:
            if prior["digest"] != digest:
                raise AgentError(
                    "OPERATION_ID_REUSED",
                    "operationId was already used with a different command or payload",
                    {"operationId": operation_id},
                )
            return copy.deepcopy(prior["result"])

        snapshot = self._snapshot()
        before_objects = copy.deepcopy(self._objects)
        before_jobs = copy.deepcopy(self._jobs)
        before_operations = (
            copy.deepcopy(self._operations) if self._storage_path else None
        )
        try:
            outcome = self._handlers[command](payload)
        except BaseException:
            self._restore(snapshot)
            raise
        after_objects = self._objects
        after_jobs = self._jobs
        before_map, after_map = self._diff(
            before_objects, after_objects, before_jobs, after_jobs
        )
        changed = []
        for typ in _DIFF_TYPES:
            for object_id, record in after_map.get(typ, {}).items():
                changed.append(
                    {
                        "type": _SINGULAR[typ],
                        "id": object_id,
                        "revision": self._record_version(record),
                    }
                )
        result = {
            "ok": True,
            "command": command,
            "operationId": operation_id,
            "revision": self._revision,
            "changed": changed,
            "unknowns": copy.deepcopy(outcome.get("unknowns", [])),
            "nextActions": copy.deepcopy(outcome.get("nextActions", [])),
            "data": copy.deepcopy(outcome.get("data", {})),
        }
        self._operations[operation_id] = {
            "operationId": operation_id,
            "command": command,
            "digest": digest,
            "result": copy.deepcopy(result),
            "before": before_map,
            "after": after_map,
            "revisionBefore": self._revision if command in _READ_ONLY_COMMANDS else snapshot[3],
            "revisionAfter": self._revision,
            "undone": False,
        }
        if command not in _READ_ONLY_COMMANDS and self._storage_path:
            try:
                self._persist()
            except Exception as exc:
                self._restore(snapshot)
                self._operations = before_operations or {}
                raise AgentError(
                    "PERSISTENCE_FAILED",
                    "state was not saved; the command was rolled back",
                ) from exc
        return result

    def apply_async_result(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """Apply a model result only if its base version is still current.

        A stale result is discarded (``accepted`` is false) and cannot
        overwrite a newer user correction.  This is an internal seam, not one
        of the nine public commands.
        """
        return self.execute("applyAsync", payload)

    @_serialized
    def snapshot(self, trip_id: str, *, owner: str = "local", city: str = "",
                 include_private: bool = False) -> dict[str, Any]:
        """Project stored B objects back to the shared trip v1 shape.

        ``privateNote`` is omitted unless the caller explicitly asks for the
        owner-only view.  Paths never appear in ``assets`` (IDs only).
        """
        episodes = []
        episode_assets: set[str] = set()
        for episode in self._objects["episodes"].values():
            if episode.get("owner") != owner or episode.get("tripId") != trip_id:
                continue
            item = {
                "episodeId": episode["episodeId"],
                "place": episode["place"],
                "status": episode["status"],
                "assetId": episode["assetId"],
                "share": episode["share"],
                "tip": episode["tip"],
            }
            if include_private:
                item["privateNote"] = episode["privateNote"]
            if episode.get("startAt") is not None:
                item["startAt"] = episode["startAt"]
            if episode.get("endAt") is not None:
                item["endAt"] = episode["endAt"]
            if episode.get("timezone") is not None:
                item["timezone"] = episode["timezone"]
            if episode.get("placeCandidates"):
                item["placeCandidates"] = list(episode["placeCandidates"])
            if episode["assetId"] is not None:
                episode_assets.add(episode["assetId"])
            episodes.append(item)
        assets = set(episode_assets)
        for asset_id, asset in self._objects["assets"].items():
            if asset.get("owner") == owner and (
                asset.get("tripId") == trip_id or asset_id in episode_assets
            ):
                assets.add(asset_id)
        assets = sorted(assets)
        return {
            "version": 1,
            "tripId": trip_id,
            "revision": self._revision,
            "city": city,
            "assets": assets,
            "episodes": episodes,
        }

    @_serialized
    def get_operation(self, operation_id: str, *, owner: str = "local") -> dict[str, Any] | None:
        """Return a stored operation result for an idempotent adapter replay."""
        record = self._operations.get(operation_id)
        if record is None:
            return None
        stored = record.get("result", {})
        # Results do not carry owner; the operation id is per-owner namespace
        # in practice, and the adapter only looks up ids it generated.
        if not isinstance(stored, dict):
            return None
        return copy.deepcopy(stored)

    @_serialized
    def list_objects(self, collection: str, *, owner: str = "local") -> list[dict[str, Any]]:
        """Return copies of one collection visible to the owner."""
        if collection == "jobs":
            return [
                copy.deepcopy(record)
                for record in self._jobs.values()
                if record.get("owner", "local") == owner
            ]
        if collection not in self._objects:
            raise AgentError("INVALID_REQUEST", f"unknown collection: {collection}")
        return [
            copy.deepcopy(record)
            for record in self._objects[collection].values()
            if record.get("owner", "local") == owner
        ]

    @_serialized
    def get(self, collection: str, object_id: str, *, owner: str = "local") -> dict[str, Any]:
        """Return a copy of one stored object (owner-only view)."""
        if collection == "jobs":
            record = self._jobs.get(object_id)
            if record is None or record.get("owner", "local") != owner:
                raise AgentError("NOT_FOUND", f"object not found: {object_id}")
            return copy.deepcopy(record)
        if collection not in self._objects:
            raise AgentError("INVALID_REQUEST", f"unknown collection: {collection}")
        return copy.deepcopy(self._get(collection, object_id, owner))

    # ------------------------------------------------------------------
    # Command: capture
    # ------------------------------------------------------------------
    def _capture(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        self._require_base(payload)
        owner = self._owner(payload)
        received_at = payload.get("receivedAt") or self._now()
        self._check_iso(received_at, "receivedAt")
        raw_text = payload.get("rawText", payload.get("shareText"))
        if raw_text is not None and not isinstance(raw_text, str):
            raise AgentError("INVALID_REQUEST", "rawText must be a string")
        url = payload.get("url")
        normalized_url = None
        if url is not None:
            try:
                normalized_url = normalize_url(url)
            except ValueError as exc:
                raise AgentError("INVALID_URL", str(exc)) from exc
        source_type = payload.get("sourceType") or (
            "link" if url else "text" if raw_text is not None else "other"
        )
        if source_type not in SOURCE_TYPES:
            raise AgentError("INVALID_REQUEST", f"unsupported sourceType: {source_type}")
        time_role = payload.get("timeRole") or "unknown"
        if time_role not in TIME_ROLES:
            raise AgentError("INVALID_REQUEST", f"unsupported timeRole: {time_role}")
        timezone_name = payload.get("timezone")
        if timezone_name is not None and not isinstance(timezone_name, str):
            raise AgentError("INVALID_REQUEST", "timezone must be a string")
        location = payload.get("location")
        if location is not None and not is_location(location):
            raise AgentError("INVALID_LOCATION", "location needs lat/lng and optional accuracyM")
        precision = payload.get("locationPrecision") or ("precise" if location else "none")
        if precision not in LOCATION_PRECISIONS:
            raise AgentError("INVALID_REQUEST", f"unsupported locationPrecision: {precision}")
        if location is None and precision != "none":
            raise AgentError("INVALID_LOCATION", "locationPrecision requires a location")
        trip_id = payload.get("tripId")
        if trip_id is not None and (not isinstance(trip_id, str) or not trip_id.strip()):
            raise AgentError("INVALID_REQUEST", "tripId must be a non-empty string or null")
        batch_id = payload.get("batchId")
        if batch_id is not None and not isinstance(batch_id, str):
            raise AgentError("INVALID_REQUEST", "batchId must be a string")
        observed_at = payload.get("observedAt")
        self._check_iso(observed_at, "observedAt")
        if payload.get("scope", "private") != "private":
            raise AgentError("INVALID_SCOPE", "first version stores captures privately by default")
        source_uri = payload.get("uri")
        if source_uri is not None and not isinstance(source_uri, str):
            raise AgentError("INVALID_REQUEST", "uri must be a string")

        existing_source = None
        requested_source_id = payload.get("sourceId")
        if requested_source_id is not None:
            if not isinstance(requested_source_id, str) or not requested_source_id.strip():
                raise AgentError("INVALID_REQUEST", "sourceId must be a non-empty string")
            existing_source = self._objects["sources"].get(requested_source_id)
            if existing_source is not None:
                self._check_owner(existing_source, owner)
                if existing_source.get("status") == "deleted":
                    raise AgentError("SOURCE_UNAVAILABLE", "source was forgotten")
                if trip_id is not None and existing_source.get("tripId") not in (None, trip_id):
                    raise AgentError("TRIP_MISMATCH", "source belongs to another trip")
                if trip_id is None:
                    trip_id = existing_source.get("tripId")

        raw_assets = payload.get("assets") or []
        if not isinstance(raw_assets, list):
            raise AgentError("INVALID_REQUEST", "assets must be a list")
        accepted: list[dict[str, Any]] = []
        invalid: list[dict[str, Any]] = []
        for index, item in enumerate(raw_assets):
            if not isinstance(item, Mapping):
                invalid.append({"index": index, "reason": "not_an_object"})
                continue
            kind = item.get("kind", "image")
            if kind not in ASSET_KINDS:
                invalid.append({"index": index, "assetId": item.get("assetId"),
                                "reason": "unsupported_kind"})
                continue
            status = item.get("status", "available")
            if status not in SOURCE_ASSET_STATUSES:
                invalid.append({"index": index, "assetId": item.get("assetId"),
                                "reason": "invalid_status"})
                continue
            uri = item.get("uri")
            text = item.get("text")
            if uri is not None and not isinstance(uri, str):
                invalid.append({"index": index, "assetId": item.get("assetId"),
                                "reason": "invalid_uri"})
                continue
            if text is not None and not isinstance(text, str):
                invalid.append({"index": index, "assetId": item.get("assetId"),
                                "reason": "invalid_text"})
                continue
            if status != "available":
                invalid.append({"index": index, "assetId": item.get("assetId"),
                                "reason": status})
                continue
            if kind == "text" and text is None and uri is None:
                invalid.append({"index": index, "assetId": item.get("assetId"),
                                "reason": "missing_text"})
                continue
            if kind != "text" and uri is None:
                invalid.append({"index": index, "assetId": item.get("assetId"),
                                "reason": "missing_uri"})
                continue
            hash_value = item.get("hash")
            if hash_value is None:
                basis = uri if uri is not None else text
                hash_value = sha256_text(str(basis))
            if not isinstance(hash_value, str) or not hash_value.strip():
                invalid.append({"index": index, "assetId": item.get("assetId"),
                                "reason": "invalid_hash"})
                continue
            size_bytes = item.get("sizeBytes", 0)
            if type(size_bytes) is not int or size_bytes < 0:
                invalid.append({"index": index, "assetId": item.get("assetId"),
                                "reason": "invalid_size"})
                continue
            observed = item.get("observedAt")
            self._try_check_iso(observed)
            item_role = item.get("timeRole") or time_role
            if item_role not in TIME_ROLES:
                invalid.append({"index": index, "assetId": item.get("assetId"),
                                "reason": "invalid_time_role"})
                continue
            item_location = item.get("location")
            if item_location is not None and not is_location(item_location):
                invalid.append({"index": index, "assetId": item.get("assetId"),
                                "reason": "invalid_location"})
                continue
            item_precision = item.get("locationPrecision") or (
                "precise" if item_location else "none"
            )
            if item_precision not in LOCATION_PRECISIONS:
                invalid.append({"index": index, "assetId": item.get("assetId"),
                                "reason": "invalid_location_precision"})
                continue
            if item_location is None and item_precision != "none":
                invalid.append({"index": index, "assetId": item.get("assetId"),
                                "reason": "location_precision_without_location"})
                continue
            requested_asset_id = item.get("assetId")
            if requested_asset_id is not None and (
                not isinstance(requested_asset_id, str) or not requested_asset_id.strip()
            ):
                invalid.append({"index": index, "reason": "invalid_asset_id"})
                continue
            accepted.append(
                {
                    "index": index,
                    "assetId": requested_asset_id,
                    "kind": kind,
                    "uri": uri,
                    "text": text,
                    "hash": hash_value,
                    "mime": item.get("mime"),
                    "width": item.get("width"),
                    "height": item.get("height"),
                    "durationMs": item.get("durationMs"),
                    "sizeBytes": size_bytes,
                    "observedAt": observed,
                    "timeRole": item_role,
                    "timezone": item.get("timezone") if isinstance(item.get("timezone"), str) else None,
                    "location": item_location,
                    "locationPrecision": item_precision,
                }
            )

        # A source with a link/text but no media still needs a traceable
        # text asset so episodes always point at one primary evidence.
        needs_text_asset = not accepted and not (
            existing_source and existing_source.get("assetIds")
        ) and (raw_text is not None or normalized_url is not None)
        if needs_text_asset:
            text_value = raw_text if raw_text is not None else normalized_url
            accepted.append(
                {
                    "index": -1,
                    "assetId": None,
                    "kind": "text",
                    "uri": None,
                    "text": text_value,
                    "hash": sha256_text(text_value or ""),
                    "mime": "text/plain",
                    "width": None,
                    "height": None,
                    "durationMs": None,
                    "sizeBytes": 0,
                    "observedAt": observed_at,
                    "timeRole": time_role,
                    "timezone": timezone_name,
                    "location": location,
                    "locationPrecision": precision,
                }
            )

        # Deduplicate assets by owner + kind + content hash; reuse first.
        existing_by_hash: dict[tuple[str, str], dict[str, Any]] = {}
        for asset in self._objects["assets"].values():
            if asset.get("owner") != owner:
                continue
            if asset.get("status") != "available":
                continue
            key = (asset.get("kind", ""), asset.get("hash") or "")
            existing_by_hash[key] = asset
        planned_new: list[dict[str, Any]] = []
        planned_assets: list[tuple[dict[str, Any], dict[str, Any] | None]] = []
        seen_hashes: set[tuple[str, str]] = set()
        for spec in accepted:
            key = (spec["kind"], spec["hash"])
            existing = existing_by_hash.get(key)
            if existing is not None:
                planned_assets.append((spec, existing))
                seen_hashes.add(key)
                continue
            if key in seen_hashes:
                # Same content twice inside one capture: reuse the first new one.
                planned_assets.append((spec, None))
                continue
            seen_hashes.add(key)
            planned_new.append(spec)
            planned_assets.append((spec, None))
        for spec in planned_new:
            requested = spec.get("assetId")
            if requested:
                existing = self._objects["assets"].get(requested)
                if existing is not None:
                    raise AgentError(
                        "ASSET_ID_CONFLICT",
                        f"assetId already exists: {requested}",
                        {"assetId": requested},
                    )

        # Fake storage budget: checked before any write so failure is atomic.
        if self._storage_limit_bytes is not None:
            used = sum(
                asset.get("sizeBytes", 0)
                for asset in self._objects["assets"].values()
                if asset.get("owner") == owner
            )
            incoming = sum(spec["sizeBytes"] for spec in planned_new)
            if used + incoming > self._storage_limit_bytes:
                raise AgentError(
                    "STORAGE_FULL",
                    "not enough storage; nothing was saved",
                    {
                        "usedBytes": used,
                        "requiredBytes": incoming,
                        "limitBytes": self._storage_limit_bytes,
                    },
                )

        # Source dedupe: same owner/type/link/text/asset fingerprints collapse,
        # while the same media with different original words stays separate.
        deduped_source = False
        if existing_source is None and requested_source_id is None:
            asset_fingerprint = stable_digest(sorted({s["hash"] for s in accepted}))
            for candidate_source in self._objects["sources"].values():
                if candidate_source.get("owner") != owner:
                    continue
                if candidate_source.get("status") == "deleted":
                    continue
                if (
                    candidate_source.get("sourceType") == source_type
                    and candidate_source.get("normalizedUrl") == normalized_url
                    and candidate_source.get("rawText") == raw_text
                    and self._source_fingerprint(candidate_source) == asset_fingerprint
                ):
                    existing_source = candidate_source
                    deduped_source = True
                    break

        # Decide whether anything actually changes.
        existing_asset_ids = set(
            existing_source.get("assetIds", []) if existing_source else []
        )
        new_asset_specs = []
        for spec, existing in planned_assets:
            if existing is not None:
                if existing["assetId"] not in existing_asset_ids:
                    new_asset_specs.append((spec, None))
                continue
            if spec.get("assetId") is None or spec["assetId"] not in existing_asset_ids:
                new_asset_specs.append((spec, None))
        source_will_exist = existing_source is not None
        writes = (
            existing_source is None
            or bool(new_asset_specs)
            or (source_will_exist and existing_source.get("status") == "missing")
        )
        if not writes:
            job = None
            source = existing_source
            assets = [
                copy.deepcopy(self._objects["assets"][aid])
                for aid in source.get("assetIds", [])
                if aid in self._objects["assets"]
            ]
            saved = source.get("status") == "available"
            return {
                "data": {
                    "source": copy.deepcopy(source),
                    "assets": assets,
                    "invalid": invalid,
                    "jobId": None,
                    "job": None,
                    "deduped": True,
                    "saved": saved,
                },
                "unknowns": [
                    {"type": "asset", "id": item.get("index"), "field": "status",
                     "reason": item.get("reason", "invalid")}
                    for item in invalid
                ],
                "nextActions": ["retry_import"] if invalid else [],
            }

        revision = self._bump()
        created_assets: list[dict[str, Any]] = []
        if existing_source is None:
            source_id = requested_source_id or self._next_id("source")
            if source_id in self._objects["sources"]:
                raise AgentError("SOURCE_ID_CONFLICT", f"sourceId already exists: {source_id}")
            source_hash = payload.get("hash") or (
                sha256_text(raw_text)
                if raw_text is not None
                else sha256_text(normalized_url) if normalized_url is not None else None
            )
            source = {
                "sourceId": source_id,
                "owner": owner,
                "sourceType": source_type,
                "uri": source_uri,
                "normalizedUrl": normalized_url,
                "rawText": raw_text,
                "hash": source_hash,
                "receivedAt": received_at,
                "observedAt": observed_at,
                "timeRole": time_role,
                "timezone": timezone_name,
                "location": copy.deepcopy(location),
                "locationPrecision": precision,
                "tripId": trip_id,
                "scope": "private",
                "status": "available"
                if (raw_text is not None or normalized_url is not None or accepted)
                else "missing",
                "batchId": batch_id,
                "assetIds": [],
                "duplicateOf": None,
                "revision": revision,
            }
            self._objects["sources"][source_id] = source
        else:
            source = existing_source
            if payload.get("rawText") is not None and source.get("rawText") is None:
                source["rawText"] = payload.get("rawText")
            if trip_id is not None and source.get("tripId") is None:
                source["tripId"] = trip_id
            source["revision"] = revision

        def resolve_existing_asset(spec: dict[str, Any]) -> dict[str, Any] | None:
            for asset in self._objects["assets"].values():
                if asset.get("owner") != owner:
                    continue
                if asset.get("status") != "available":
                    continue
                if asset.get("kind") == spec["kind"] and asset.get("hash") == spec["hash"]:
                    return asset
            return None

        for spec, _existing in planned_assets:
            asset = resolve_existing_asset(spec)
            if asset is None:
                asset_id = spec.get("assetId") or self._next_id("asset")
                asset = {
                    "assetId": asset_id,
                    "sourceId": source["sourceId"],
                    "owner": owner,
                    "kind": spec["kind"],
                    "uri": spec["uri"],
                    "text": spec.get("text"),
                    "hash": spec["hash"],
                    "mime": spec.get("mime"),
                    "width": spec.get("width"),
                    "height": spec.get("height"),
                    "durationMs": spec.get("durationMs"),
                    "sizeBytes": spec["sizeBytes"],
                    "observedAt": spec.get("observedAt"),
                    "timeRole": spec["timeRole"],
                    "timezone": spec.get("timezone"),
                    "location": copy.deepcopy(spec.get("location")),
                    "locationPrecision": spec["locationPrecision"],
                    "status": "available",
                    "tripId": trip_id,
                    "scope": "private",
                    "duplicateOf": None,
                    "revision": revision,
                }
                self._objects["assets"][asset_id] = asset
                created_assets.append(asset)
            if asset["assetId"] not in source["assetIds"]:
                source["assetIds"].append(asset["assetId"])
                source["revision"] = revision
            if asset.get("tripId") is None and trip_id is not None:
                asset["tripId"] = trip_id
                asset["revision"] = revision

        # Update travel association on existing assets whose source moved.
        if source.get("assetIds") and source.get("status") == "missing":
            source["status"] = "available"
            source["revision"] = revision
        if trip_id is not None:
            for asset_id in source["assetIds"]:
                asset = self._objects["assets"].get(asset_id)
                if asset is not None and asset.get("tripId") is None:
                    asset["tripId"] = trip_id
                    asset["revision"] = revision

        job = None
        if created_assets or new_asset_specs:
            job_id = self._next_id("job")
            asset_hashes = sorted(
                self._objects["assets"][aid].get("hash") or ""
                for aid in source["assetIds"]
                if aid in self._objects["assets"]
            )
            job = {
                "jobId": job_id,
                "kind": "recognize",
                "operationId": payload["operationId"],
                "inputDigest": stable_digest(
                    {
                        "owner": owner,
                        "tripId": trip_id,
                        "step": "recognize",
                        "version": 1,
                        "sourceIds": [source["sourceId"]],
                        "assetIds": list(source["assetIds"]),
                        "assetHashes": asset_hashes,
                        "sourceHash": source.get("hash"),
                        "rawTextHash": sha256_text(raw_text)
                        if raw_text is not None
                        else None,
                        "normalizedUrl": normalized_url,
                    }
                ),
                "baseRevision": revision,
                "status": "queued",
                "attempts": 0,
                "createdRevision": revision,
                "owner": owner,
                "sourceIds": [source["sourceId"]],
                "assetIds": list(source["assetIds"]),
                "tripId": trip_id,
                "error": None,
            }
            self._jobs[job_id] = job

        assets = [
            copy.deepcopy(self._objects["assets"][aid])
            for aid in source["assetIds"]
            if aid in self._objects["assets"]
        ]
        return {
            "data": {
                "source": copy.deepcopy(source),
                "assets": assets,
                "invalid": invalid,
                "jobId": job["jobId"] if job else None,
                "job": copy.deepcopy(job),
                "deduped": deduped_source and not created_assets,
                "saved": source.get("status") == "available",
            },
            "unknowns": [
                {"type": "asset", "id": item.get("index"), "field": "status",
                 "reason": item.get("reason", "invalid")}
                for item in invalid
            ],
            "nextActions": (["recognize"] if job else [])
            + (["retry_import"] if invalid else []),
        }

    # ------------------------------------------------------------------
    # Command: reconstruct (and async result application)
    # ------------------------------------------------------------------
    def _reconstruct(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        self._require_base(payload)
        owner = self._owner(payload)
        source_ids = payload.get("sourceIds")
        if not isinstance(source_ids, list) or not source_ids:
            raise AgentError("INVALID_REQUEST", "sourceIds must be a non-empty list")
        proposals = payload.get("proposals")
        ocr_chunks = payload.get("ocrChunks")
        draft = None
        if proposals is None:
            draft = self._local_draft(
                owner=owner,
                source_ids=source_ids,
                trip_id=payload.get("tripId"),
                requested_asset_ids=payload.get("assetIds"),
                ocr_chunks=ocr_chunks,
                place_hints=payload.get("placeHints"),
            )
            proposals = draft["proposals"]
            intents = payload.get("intents", draft["intents"])
        else:
            if not isinstance(proposals, list):
                raise AgentError("INVALID_REQUEST", "proposals must be a list")
            intents = payload.get("intents")
        outcome = self._apply_reconstruct(
            owner=owner,
            source_ids=source_ids,
            proposals=proposals,
            trip_id=payload.get("tripId"),
            requested_asset_ids=payload.get("assetIds"),
            intents=intents,
        )
        if draft is not None:
            outcome["data"]["ocr"] = copy.deepcopy(draft["ocr"])
            outcome["data"]["excluded"] = copy.deepcopy(draft["excluded"])
            outcome["data"]["cityHints"] = copy.deepcopy(draft["cityHints"])
            outcome["data"]["bookmarkOnly"] = draft["bookmarkOnly"]
            outcome["unknowns"] = copy.deepcopy(draft["unknowns"]) + outcome["unknowns"]
        elif ocr_chunks is not None:
            # Explicit proposals may still supply raw OCR for the response and
            # locator layer; results are not applied twice.
            from .ocr import postprocess_ocr

            try:
                outcome["data"]["ocr"] = postprocess_ocr(ocr_chunks)
            except ValueError as exc:
                raise AgentError("INVALID_OCR", str(exc)) from exc
        return outcome

    def _local_draft(
        self,
        *,
        owner: str,
        source_ids: list[Any],
        trip_id: Any,
        requested_asset_ids: Any,
        ocr_chunks: Any,
        place_hints: Any,
    ) -> dict[str, Any]:
        """Load selected sources and run the deterministic offline extractor."""
        sources: list[dict[str, Any]] = []
        for source_id in source_ids:
            if not isinstance(source_id, str) or not source_id:
                raise AgentError("INVALID_REQUEST", "sourceIds must be strings")
            source = self._objects["sources"].get(source_id)
            if source is None or source.get("owner") != owner:
                raise AgentError(
                    "SOURCE_NOT_IN_INPUT",
                    f"source does not belong to this input: {source_id}",
                    {"sourceId": source_id},
                )
            if source.get("status") in ("deleted", "missing", "unreadable"):
                raise AgentError(
                    "SOURCE_UNAVAILABLE", f"source is not readable: {source_id}",
                    {"sourceId": source_id},
                )
            if trip_id is not None and source.get("tripId") not in (None, trip_id):
                raise AgentError("SOURCE_TRIP_MISMATCH", "a source belongs to another trip")
            sources.append(source)
        assets: dict[str, dict[str, Any]] = {}
        for source in sources:
            for asset_id in source.get("assetIds", []):
                asset = self._objects["assets"].get(asset_id)
                if (
                    asset is not None
                    and asset.get("owner") == owner
                    and asset.get("status") == "available"
                ):
                    assets[asset_id] = asset
        if requested_asset_ids is not None:
            if not isinstance(requested_asset_ids, list):
                raise AgentError("INVALID_REQUEST", "assetIds must be a list")
            requested = set(requested_asset_ids)
            for asset_id in requested:
                if asset_id not in assets:
                    raise AgentError(
                        "ASSET_NOT_IN_INPUT",
                        f"asset is not part of this input: {asset_id}",
                        {"assetId": asset_id},
                    )
            assets = {aid: asset for aid, asset in assets.items() if aid in requested}
        chunks = copy.deepcopy(ocr_chunks) if isinstance(ocr_chunks, list) else ocr_chunks
        if isinstance(chunks, list):
            source_set = {s.get("sourceId") for s in sources}
            for chunk in chunks:
                if not isinstance(chunk, Mapping):
                    continue
                if chunk.get("sourceId") is None and len(sources) == 1:
                    chunk["sourceId"] = sources[0].get("sourceId")
                chunk_source = chunk.get("sourceId")
                if chunk_source is not None and chunk_source not in source_set:
                    raise AgentError(
                        "SOURCE_NOT_IN_INPUT",
                        f"OCR chunk source is not part of this input: {chunk_source}",
                    )
                chunk_asset = chunk.get("assetId")
                if chunk_asset is not None and chunk_asset not in assets:
                    raise AgentError(
                        "ASSET_NOT_IN_INPUT",
                        f"OCR chunk asset is not part of this input: {chunk_asset}",
                    )
                if chunk.get("assetId") is None and isinstance(chunk_source, str):
                    source = next(
                        (s for s in sources if s.get("sourceId") == chunk_source), None
                    )
                    if source is not None:
                        image_assets = [
                            aid for aid in source.get("assetIds", [])
                            if assets.get(aid, {}).get("kind") == "image"
                        ]
                        if len(image_assets) == 1:
                            chunk["assetId"] = image_assets[0]
        try:
            return extract_draft(
                sources,
                assets,
                ocr_chunks=chunks,
                place_hints=place_hints,
            )
        except ValueError as exc:
            raise AgentError("INVALID_OCR", str(exc)) from exc

    def _apply_async(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        self._require_base(payload)
        owner = self._owner(payload)
        job_id = payload.get("jobId")
        if not isinstance(job_id, str) or not job_id:
            raise AgentError("INVALID_REQUEST", "jobId is required")
        job = self._jobs.get(job_id)
        if job is None or job.get("owner", "local") != owner:
            raise AgentError("NOT_FOUND", f"job not found: {job_id}")
        if job.get("status") == "discarded":
            return {
                "data": {"accepted": False, "reason": "already_discarded", "jobId": job_id},
                "unknowns": [],
                "nextActions": [],
            }
        if job.get("status") == "cancelled":
            raise AgentError("JOB_CANCELLED", "job was cancelled")
        if job.get("status") == "done":
            raise AgentError("JOB_ALREADY_DONE", "job result was already applied")
        if job.get("status") == "failed":
            raise AgentError("JOB_FAILED", "job failed; retry the failed batch")
        # Stale: the user changed something after this job was created.  Drop
        # the late model result and do not touch any memory object.
        if job.get("baseRevision") != self._revision or payload.get("baseRevision") != self._revision:
            job["status"] = "discarded"
            job["attempts"] = job.get("attempts", 0) + 1
            job["error"] = "stale_result"
            return {
                "data": {
                    "accepted": False,
                    "reason": "stale",
                    "jobId": job_id,
                    "currentRevision": self._revision,
                    "jobBaseRevision": job.get("baseRevision"),
                },
                "unknowns": [
                    {"type": "job", "id": job_id, "field": "status",
                     "reason": "旧模型结果基于过期版本，已丢弃，不覆盖新纠正"}
                ],
                "nextActions": [],
            }
        proposals = payload.get("proposals")
        draft = None
        job_trip = payload.get("tripId", job.get("tripId"))
        job_sources = list(job.get("sourceIds", []))
        if proposals is None:
            draft = self._local_draft(
                owner=owner,
                source_ids=job_sources,
                trip_id=job_trip,
                requested_asset_ids=None,
                ocr_chunks=payload.get("ocrChunks"),
                place_hints=payload.get("placeHints"),
            )
            proposals = draft["proposals"]
            intents = payload.get("intents", draft["intents"])
        else:
            if not isinstance(proposals, list):
                raise AgentError("INVALID_REQUEST", "proposals must be a list")
            intents = payload.get("intents")
        outcome = self._apply_reconstruct(
            owner=owner,
            source_ids=job_sources,
            proposals=proposals,
            trip_id=job_trip,
            requested_asset_ids=None,
            intents=intents,
        )
        if draft is not None:
            outcome["data"]["ocr"] = copy.deepcopy(draft["ocr"])
            outcome["data"]["excluded"] = copy.deepcopy(draft["excluded"])
            outcome["data"]["cityHints"] = copy.deepcopy(draft["cityHints"])
            outcome["data"]["bookmarkOnly"] = draft["bookmarkOnly"]
            outcome["unknowns"] = copy.deepcopy(draft["unknowns"]) + outcome["unknowns"]
        job["status"] = "done"
        job["attempts"] = job.get("attempts", 0) + 1
        job["error"] = None
        outcome["data"]["accepted"] = True
        outcome["data"]["jobId"] = job_id
        return outcome

    def _apply_reconstruct(
        self,
        *,
        owner: str,
        source_ids: list[Any],
        proposals: list[Any],
        trip_id: Any,
        requested_asset_ids: Any,
        intents: Any = None,
    ) -> dict[str, Any]:
        if not isinstance(source_ids, list) or not source_ids:
            raise AgentError("INVALID_REQUEST", "sourceIds must be a non-empty list")
        if len(set(map(str, source_ids))) != len(source_ids):
            raise AgentError("INVALID_REQUEST", "sourceIds contains duplicates")
        sources: list[dict[str, Any]] = []
        for source_id in source_ids:
            if not isinstance(source_id, str) or not source_id:
                raise AgentError("INVALID_REQUEST", "sourceIds must be strings")
            source = self._objects["sources"].get(source_id)
            if source is None or source.get("owner") != owner:
                raise AgentError(
                    "SOURCE_NOT_IN_INPUT",
                    f"source does not belong to this input: {source_id}",
                    {"sourceId": source_id},
                )
            if source.get("status") in ("deleted", "missing", "unreadable"):
                raise AgentError(
                    "SOURCE_UNAVAILABLE",
                    f"source is not readable: {source_id}",
                    {"sourceId": source_id},
                )
            sources.append(source)
        source_id_set = set(source_ids)
        if trip_id is not None and (not isinstance(trip_id, str) or not trip_id.strip()):
            raise AgentError("INVALID_REQUEST", "tripId must be a non-empty string or null")
        source_trips = {s.get("tripId") for s in sources if s.get("tripId")}
        if trip_id is not None:
            if any(s.get("tripId") not in (None, trip_id) for s in sources):
                raise AgentError(
                    "SOURCE_TRIP_MISMATCH", "a source belongs to another trip",
                    {"tripId": trip_id}
                )
        else:
            if len(source_trips) > 1:
                raise AgentError(
                    "SOURCE_TRIP_MISMATCH", "sources belong to different trips"
                )
            trip_id = next(iter(source_trips), None)

        available_assets: dict[str, dict[str, Any]] = {}
        ordered_assets: list[str] = []
        for source in sources:
            for asset_id in source.get("assetIds", []):
                asset = self._objects["assets"].get(asset_id)
                if asset is None or asset.get("owner") != owner:
                    continue
                if asset.get("status") != "available":
                    continue
                if asset_id not in available_assets:
                    available_assets[asset_id] = asset
                    ordered_assets.append(asset_id)
        if requested_asset_ids is not None:
            if not isinstance(requested_asset_ids, list):
                raise AgentError("INVALID_REQUEST", "assetIds must be a list")
            for asset_id in requested_asset_ids:
                if asset_id not in available_assets:
                    raise AgentError(
                        "ASSET_NOT_IN_INPUT",
                        f"asset is not part of this input: {asset_id}",
                        {"assetId": asset_id},
                    )
            requested_set = set(requested_asset_ids)
            ordered_assets = [aid for aid in ordered_assets if aid in requested_set]
            available_assets = {
                aid: asset for aid, asset in available_assets.items() if aid in requested_set
            }

        # A repeated photo with the same place is a duplicate experience.  A
        # screenshot that mentions several different places is *not* a
        # duplicate: the same asset may support more than one candidate.
        used_assets: dict[tuple[str | None, str], str] = {}
        for episode in self._objects["episodes"].values():
            if episode.get("owner") != owner:
                continue
            if episode.get("assetId") is None:
                continue
            if trip_id is not None and episode.get("tripId") != trip_id:
                continue
            if trip_id is None and episode.get("tripId") is not None:
                continue
            used_assets.setdefault(
                (episode["assetId"], episode.get("place", "")), episode["episodeId"]
            )

        planned_episodes: list[dict[str, Any]] = []
        planned_claims: list[dict[str, Any]] = []
        planned_evidence: list[dict[str, Any]] = []
        planned_ids: set[str] = set()
        ungrouped: list[dict[str, Any]] = []
        duplicates: list[dict[str, Any]] = []
        conflicts: list[dict[str, Any]] = []
        planned_intents: list[dict[str, Any]] = []

        def choose_primary_asset() -> str | None:
            for asset_id in ordered_assets:
                if available_assets[asset_id].get("kind") == "image":
                    return asset_id
            return ordered_assets[0] if ordered_assets else None

        for proposal_index, proposal in enumerate(proposals):
            if not isinstance(proposal, Mapping):
                raise AgentError(
                    "INVALID_PROPOSAL",
                    f"proposal #{proposal_index} must be an object",
                    {"proposalIndex": proposal_index},
                )
            place = proposal.get("place")
            if place is not None and (not isinstance(place, str) or not place.strip()):
                raise AgentError(
                    "INVALID_PROPOSAL", "place must be a non-empty string or null",
                    {"proposalIndex": proposal_index}
                )
            if place is not None:
                place = place.strip()
            timezone_name = proposal.get("timezone")
            if timezone_name is not None and not isinstance(timezone_name, str):
                raise AgentError("INVALID_PROPOSAL", "timezone must be a string",
                                 {"proposalIndex": proposal_index})
            start_at = proposal.get("startAt")
            end_at = proposal.get("endAt")
            self._check_iso(start_at, "startAt")
            self._check_iso(end_at, "endAt")
            try:
                if start_at is not None and end_at is not None:
                    if parse_iso(end_at) < parse_iso(start_at):
                        raise AgentError(
                            "INVALID_TIME", "endAt is earlier than startAt",
                            {"proposalIndex": proposal_index}
                        )
            except ValueError as exc:
                if isinstance(exc, AgentError):
                    raise
                raise AgentError("INVALID_TIME", str(exc),
                                 {"proposalIndex": proposal_index}) from exc
            status_hint = proposal.get("statusHint", "unknown")
            if status_hint not in EPISODE_STATUSES:
                raise AgentError(
                    "INVALID_PROPOSAL", f"unsupported statusHint: {status_hint}",
                    {"proposalIndex": proposal_index}
                )
            if "assetId" in proposal:
                # An explicit null keeps a text-only experience without
                # inventing a primary media asset.
                primary_asset = proposal.get("assetId")
            else:
                primary_asset = choose_primary_asset()
            if primary_asset is not None and primary_asset not in available_assets:
                raise AgentError(
                    "ASSET_NOT_IN_INPUT",
                    f"asset is not part of this input: {primary_asset}",
                    {"proposalIndex": proposal_index, "assetId": primary_asset},
                )
            place_candidates = proposal.get("placeCandidates")
            if place_candidates is not None:
                if not isinstance(place_candidates, list) or not all(
                    isinstance(item, str) and item.strip() for item in place_candidates
                ):
                    raise AgentError(
                        "INVALID_PROPOSAL",
                        "placeCandidates must be a list of non-empty strings",
                        {"proposalIndex": proposal_index},
                    )
                place_candidates = list(dict.fromkeys(item.strip() for item in place_candidates))
            claims = proposal.get("claims") or []
            if not isinstance(claims, list):
                raise AgentError("INVALID_PROPOSAL", "claims must be a list",
                                 {"proposalIndex": proposal_index})
            if not claims:
                if place is None:
                    ungrouped.append(
                        {"proposalIndex": proposal_index, "place": None,
                         "reason": "no_place_or_claim"}
                    )
                    continue
                raise AgentError(
                    "MISSING_EVIDENCE",
                    "a place without a claim has no backing source snippet",
                    {"proposalIndex": proposal_index},
                )
            # Keep different original words even when the same photo is shared
            # twice: collapse only identical (asset, place) proposals.
            duplicate_key = (primary_asset, place) if primary_asset is not None else None
            if duplicate_key is not None and duplicate_key in used_assets:
                duplicates.append(
                    {
                        "proposalIndex": proposal_index,
                        "assetId": primary_asset,
                        "place": place,
                        "duplicateOf": used_assets[duplicate_key],
                    }
                )
                continue
            episode_id = proposal.get("episodeId")
            if episode_id is not None:
                if not isinstance(episode_id, str) or not episode_id.strip():
                    raise AgentError("INVALID_PROPOSAL", "episodeId must be a string",
                                     {"proposalIndex": proposal_index})
                if episode_id in self._objects["episodes"] or episode_id in planned_ids:
                    raise AgentError(
                        "DUPLICATE_EPISODE", f"episodeId already exists: {episode_id}",
                        {"episodeId": episode_id}
                    )
            else:
                episode_id = self._next_id("episode")
            planned_ids.add(episode_id)

            episode_claim_ids: list[str] = []
            episode_evidence_ids: list[str] = []
            episode_source_ids: set[str] = set()
            episode_claim_records: list[dict[str, Any]] = []
            evidence_kinds: list[str] = []
            has_media_support = False
            stances_by_field: dict[str, set[str]] = defaultdict(set)
            has_booking_evidence = False
            for claim_index, claim in enumerate(claims):
                if not isinstance(claim, Mapping):
                    raise AgentError(
                        "INVALID_PROPOSAL",
                        f"claim #{claim_index} must be an object",
                        {"proposalIndex": proposal_index, "claimIndex": claim_index},
                    )
                field = claim.get("field")
                if field not in CLAIM_FIELDS:
                    raise AgentError(
                        "CLAIM_FIELD_INVALID", f"unsupported claim field: {field}",
                        {"proposalIndex": proposal_index, "claimIndex": claim_index},
                    )
                if "value" not in claim:
                    raise AgentError(
                        "INVALID_PROPOSAL", "claim value is required",
                        {"proposalIndex": proposal_index, "claimIndex": claim_index},
                    )
                value = claim.get("value")
                if field == "place" and (not isinstance(value, str) or not value.strip()):
                    raise AgentError(
                        "INVALID_PROPOSAL", "place claim value must be a non-empty string",
                        {"proposalIndex": proposal_index, "claimIndex": claim_index},
                    )
                if field == "amount" and type(value) not in (int, float):
                    raise AgentError(
                        "INVALID_PROPOSAL", "amount claim value must be numeric",
                        {"proposalIndex": proposal_index, "claimIndex": claim_index},
                    )
                evidence_items = claim.get("evidence") or []
                if not isinstance(evidence_items, list) or not evidence_items:
                    raise AgentError(
                        "MISSING_EVIDENCE",
                        "each claim needs at least one source-bound evidence item",
                        {"proposalIndex": proposal_index, "claimIndex": claim_index},
                    )
                claim_evidence_ids: list[str] = []
                claim_confidences: list[float] = []
                claim_source_ids: set[str] = set()
                claim_id = claim.get("claimId")
                if claim_id is not None:
                    if not isinstance(claim_id, str) or not claim_id.strip():
                        raise AgentError("INVALID_PROPOSAL", "claimId must be a string",
                                         {"proposalIndex": proposal_index})
                    if claim_id in self._objects["claims"] or claim_id in planned_ids:
                        raise AgentError(
                            "DUPLICATE_CLAIM", f"claimId already exists: {claim_id}",
                            {"claimId": claim_id}
                        )
                else:
                    claim_id = self._next_id("claim")
                planned_ids.add(claim_id)
                for evidence_index, evidence in enumerate(evidence_items):
                    if not isinstance(evidence, Mapping):
                        raise AgentError(
                            "INVALID_PROPOSAL",
                            f"evidence #{evidence_index} must be an object",
                            {"proposalIndex": proposal_index, "claimIndex": claim_index},
                        )
                    kind = evidence.get("kind")
                    if kind not in EVIDENCE_KINDS:
                        raise AgentError(
                            "INVALID_EVIDENCE", f"unsupported evidence kind: {kind}",
                            {"proposalIndex": proposal_index, "claimIndex": claim_index},
                        )
                    stance = evidence.get("stance", "supports")
                    if stance not in EVIDENCE_STANCES:
                        raise AgentError(
                            "INVALID_EVIDENCE", f"unsupported stance: {stance}",
                            {"proposalIndex": proposal_index},
                        )
                    if not evidence_can_support(kind, field):
                        raise AgentError(
                            "UNSUPPORTED_FACT",
                            f"{kind} evidence cannot support claim field {field}",
                            {"field": field, "evidenceKind": kind},
                        )
                    snippet = evidence.get("snippet", "")
                    if snippet is None:
                        snippet = ""
                    if not isinstance(snippet, str):
                        raise AgentError("INVALID_EVIDENCE", "snippet must be a string",
                                         {"proposalIndex": proposal_index})
                    locator = evidence.get("locator") or {}
                    if not isinstance(locator, Mapping):
                        raise AgentError("INVALID_EVIDENCE", "locator must be an object",
                                         {"proposalIndex": proposal_index})
                    evidence_source_id = evidence.get("sourceId")
                    evidence_asset_id = evidence.get("assetId")
                    if evidence_asset_id is not None:
                        if evidence_asset_id not in available_assets:
                            raise AgentError(
                                "ASSET_NOT_IN_INPUT",
                                f"evidence asset is not part of this input: {evidence_asset_id}",
                                {"assetId": evidence_asset_id},
                            )
                        if evidence_source_id is None:
                            evidence_source_id = available_assets[evidence_asset_id].get("sourceId")
                    if evidence_source_id is None:
                        raise AgentError(
                            "MISSING_SOURCE",
                            "evidence needs sourceId or assetId",
                            {"proposalIndex": proposal_index},
                        )
                    if evidence_source_id not in source_id_set:
                        raise AgentError(
                            "SOURCE_NOT_IN_INPUT",
                            f"evidence source is not part of this input: {evidence_source_id}",
                            {"sourceId": evidence_source_id},
                        )
                    observed = evidence.get("observedAt")
                    self._try_check_iso(observed)
                    if kind in ("quote", "user_statement", "ocr") and not snippet.strip():
                        raise AgentError(
                            "MISSING_SOURCE_SNIPPET",
                            "text evidence needs the original snippet",
                            {"kind": kind, "proposalIndex": proposal_index},
                        )
                    if kind == "ocr" and (evidence_asset_id is None or not locator):
                        raise AgentError(
                            "INVALID_EVIDENCE",
                            "OCR evidence needs an asset and a box locator",
                            {"proposalIndex": proposal_index},
                        )
                    if kind in ("image", "frame") and evidence_asset_id is None:
                        raise AgentError(
                            "INVALID_EVIDENCE", f"{kind} evidence needs assetId",
                            {"proposalIndex": proposal_index},
                        )
                    if kind == "audio" and evidence_asset_id is None:
                        raise AgentError(
                            "INVALID_EVIDENCE", "audio evidence needs assetId",
                            {"proposalIndex": proposal_index},
                        )
                    if kind in ("order", "payment") and (
                        evidence_asset_id is None and not snippet.strip()
                    ):
                        raise AgentError(
                            "INVALID_EVIDENCE", f"{kind} evidence needs an asset or snippet",
                            {"proposalIndex": proposal_index},
                        )
                    evidence_confidence = evidence.get("confidence")
                    if evidence_confidence is not None:
                        if (
                            type(evidence_confidence) not in (int, float)
                            or not 0 <= evidence_confidence <= 1
                        ):
                            raise AgentError(
                                "INVALID_EVIDENCE",
                                "confidence must be between 0 and 1",
                            )
                    evidence_id = evidence.get("evidenceId")
                    if evidence_id is not None:
                        if evidence_id in self._objects["evidence"] or evidence_id in planned_ids:
                            raise AgentError(
                                "DUPLICATE_EVIDENCE",
                                f"evidenceId already exists: {evidence_id}",
                            )
                    else:
                        evidence_id = self._next_id("evidence")
                    planned_ids.add(evidence_id)
                    evidence_record = {
                        "evidenceId": evidence_id,
                        "owner": owner,
                        "sourceId": evidence_source_id,
                        "assetId": evidence_asset_id,
                        "kind": kind,
                        "locator": copy.deepcopy(dict(locator)),
                        "snippet": snippet,
                        "stance": stance,
                        "observedAt": observed,
                        "confirmation": "candidate",
                        "revision": 0,
                    }
                    if evidence_confidence is not None:
                        evidence_record["confidence"] = float(evidence_confidence)
                        claim_confidences.append(float(evidence_confidence))
                    planned_evidence.append(evidence_record)
                    claim_evidence_ids.append(evidence_id)
                    claim_source_ids.add(evidence_source_id)
                    episode_source_ids.add(evidence_source_id)
                    episode_evidence_ids.append(evidence_id)
                    evidence_kinds.append(kind)
                    stances_by_field[field].add(stance)
                    if kind in ("image", "frame") and stance == "supports":
                        has_media_support = True
                    if field == "booking" and kind == "order" and stance == "supports":
                        has_booking_evidence = True
                claim_confidence = claim.get("confidence")
                if claim_confidence is not None:
                    if type(claim_confidence) not in (int, float) or not 0 <= claim_confidence <= 1:
                        raise AgentError(
                            "INVALID_PROPOSAL",
                            "claim confidence must be between 0 and 1",
                        )
                elif claim_confidences:
                    claim_confidence = min(claim_confidences)
                claim_record = {
                    "claimId": claim_id,
                    "owner": owner,
                    "episodeId": episode_id,
                    "field": field,
                    "value": copy.deepcopy(value),
                    "evidenceIds": claim_evidence_ids,
                    "sourceIds": sorted(claim_source_ids),
                    "status": "candidate",
                    "revision": 0,
                }
                if claim_confidence is not None:
                    claim_record["confidence"] = float(claim_confidence)
                planned_claims.append(claim_record)
                episode_claim_records.append(claim_record)
                episode_claim_ids.append(claim_id)

            # Status is derived by the program, not trusted from the model.
            if status_hint == "cancelled":
                status = "cancelled"
            elif status_hint == "skipped":
                status = "skipped"
            elif has_booking_evidence:
                status = "planned"
            elif status_hint == "visited":
                status = "candidate" if has_media_support else "unknown"
            elif status_hint in ("planned", "candidate", "unknown"):
                status = status_hint
            else:
                status = "unknown"
            for field, stances in stances_by_field.items():
                if len(stances) > 1:
                    conflicts.append(
                        {"episodeId": episode_id, "field": field,
                         "reason": "supports_and_refutes"}
                    )
                    for claim_record in episode_claim_records:
                        if claim_record["field"] == field:
                            claim_record["status"] = "conflict"
            if place is None:
                place_claim = next(
                    (c for c in episode_claim_records if c["field"] == "place"), None
                )
                if place_claim is not None and isinstance(place_claim["value"], str):
                    place = place_claim["value"].strip()
            if place is None:
                place = ""
            episode_record = {
                "episodeId": episode_id,
                "owner": owner,
                "tripId": trip_id,
                "place": place,
                "assetId": primary_asset,
                "status": status,
                "share": False,
                "tip": "",
                "privateNote": "",
                "startAt": start_at,
                "endAt": end_at,
                "timezone": timezone_name,
                "claimIds": episode_claim_ids,
                "sourceIds": sorted(episode_source_ids),
                "intentIds": [],
                "duplicateGroup": None,
                "revision": 0,
            }
            if place_candidates:
                episode_record["placeCandidates"] = place_candidates
            planned_episodes.append(episode_record)
            if duplicate_key is not None:
                used_assets[duplicate_key] = episode_id

        if intents is not None:
            if not isinstance(intents, list):
                raise AgentError("INVALID_REQUEST", "intents must be a list")
            planned_evidence_ids = {ev["evidenceId"] for ev in planned_evidence}
            for intent_index, item in enumerate(intents):
                if not isinstance(item, Mapping):
                    raise AgentError("INVALID_PROPOSAL", "each intent must be an object")
                statement = item.get("statement")
                if not isinstance(statement, str) or not statement.strip():
                    raise AgentError("INVALID_PROPOSAL", "intent statement is required")
                intent_source_ids = item.get("sourceIds") or []
                intent_evidence_ids = item.get("evidenceIds") or []
                if not isinstance(intent_source_ids, list) or not all(
                    isinstance(sid, str) for sid in intent_source_ids
                ):
                    raise AgentError("INVALID_REQUEST", "intent sourceIds must be a list of ids")
                if not isinstance(intent_evidence_ids, list) or not all(
                    isinstance(eid, str) for eid in intent_evidence_ids
                ):
                    raise AgentError("INVALID_REQUEST", "intent evidenceIds must be a list of ids")
                for sid in intent_source_ids:
                    if sid not in source_id_set:
                        raise AgentError(
                            "SOURCE_NOT_IN_INPUT",
                            f"intent source is not part of this input: {sid}",
                        )
                for eid in intent_evidence_ids:
                    evidence_record = self._objects["evidence"].get(eid)
                    if eid in planned_evidence_ids:
                        continue
                    if evidence_record is None or evidence_record.get("owner") != owner:
                        raise AgentError("NOT_FOUND", f"intent evidence not found: {eid}")
                if not (intent_source_ids or intent_evidence_ids):
                    raise AgentError(
                        "MISSING_BASIS",
                        "an intent needs at least one source or evidence id",
                        {"intentIndex": intent_index},
                    )
                conditions = item.get("conditions") or []
                if not isinstance(conditions, list) or not all(
                    isinstance(c, str) for c in conditions
                ):
                    raise AgentError("INVALID_REQUEST", "intent conditions must be strings")
                purpose = item.get("purpose", "general")
                if not isinstance(purpose, str) or not purpose.strip():
                    raise AgentError("INVALID_REQUEST", "intent purpose must be a string")
                intent_status = item.get("status", "open")
                if intent_status not in INTENT_STATUSES:
                    raise AgentError("INVALID_REQUEST", f"unsupported intent status: {intent_status}")
                intent_scope = item.get("scope", "this_trip")
                if intent_scope not in SCOPE_VALUES:
                    raise AgentError("INVALID_SCOPE", f"unsupported scope: {intent_scope}")
                valid_until = item.get("validUntil")
                self._check_iso(valid_until, "validUntil")
                intent_trip = item.get("tripId", trip_id)
                if intent_trip is not None and not isinstance(intent_trip, str):
                    raise AgentError("INVALID_REQUEST", "intent tripId must be a string or null")
                intent_id = item.get("intentId")
                if intent_id is not None:
                    if not isinstance(intent_id, str) or not intent_id.strip():
                        raise AgentError("INVALID_PROPOSAL", "intentId must be a string")
                    if intent_id in self._objects["intents"] or intent_id in planned_ids:
                        raise AgentError("DUPLICATE_INTENT", f"intentId already exists: {intent_id}")
                else:
                    intent_id = self._next_id("intent")
                planned_ids.add(intent_id)
                planned_intents.append(
                    {
                        "intentId": intent_id,
                        "owner": owner,
                        "statement": statement.strip(),
                        "sourceIds": list(intent_source_ids),
                        "evidenceIds": list(intent_evidence_ids),
                        "conditions": list(conditions),
                        "purpose": purpose.strip(),
                        "tripId": intent_trip,
                        "status": intent_status,
                        "scope": intent_scope,
                        "validUntil": valid_until,
                        "createdRevision": 0,
                        "revision": 0,
                    }
                )

        if not planned_episodes and not planned_intents:
            unknowns = []
            if ungrouped:
                unknowns.append(
                    {"type": "reconstruct", "id": trip_id, "field": "ungrouped",
                     "reason": "有提案缺少地点和陈述，未写入记忆"}
                )
            if duplicates:
                unknowns.append(
                    {"type": "reconstruct", "id": trip_id, "field": "duplicates",
                     "reason": "重复照片已折叠，未生成重复经历"}
                )
            return {
                "data": {
                    "episodes": [],
                    "claims": [],
                    "evidence": [],
                    "intents": [],
                    "ungrouped": ungrouped,
                    "duplicates": duplicates,
                    "conflicts": conflicts,
                },
                "unknowns": unknowns,
                "nextActions": ["review_unassigned"] if (ungrouped or duplicates) else [],
            }

        revision = self._bump()
        for record in planned_episodes + planned_claims + planned_evidence:
            record["revision"] = revision
        for record in planned_intents:
            record["revision"] = revision
            record["createdRevision"] = revision
        for record in planned_episodes:
            self._objects["episodes"][record["episodeId"]] = record
        for record in planned_claims:
            self._objects["claims"][record["claimId"]] = record
        for record in planned_evidence:
            self._objects["evidence"][record["evidenceId"]] = record
        for record in planned_intents:
            self._objects["intents"][record["intentId"]] = record

        unknowns = []
        for episode in planned_episodes:
            if episode["status"] in ("candidate", "unknown"):
                unknowns.append(
                    {
                        "type": "episode",
                        "id": episode["episodeId"],
                        "field": "status",
                        "reason": "到访状态仅为候选/未知，需用户确认，未写成已到访",
                    }
                )
            elif episode["status"] == "planned":
                unknowns.append(
                    {
                        "type": "episode",
                        "id": episode["episodeId"],
                        "field": "status",
                        "reason": "预约/计划不等于到访，保留为 planned",
                    }
                )
            if len(episode.get("placeCandidates", [])) > 1:
                unknowns.append(
                    {
                        "type": "episode",
                        "id": episode["episodeId"],
                        "field": "place",
                        "reason": "同名地点/分店候选未定位，导航前需确认具体分支",
                    }
                )
        for conflict in conflicts:
            unknowns.append(
                {
                    "type": "episode",
                    "id": conflict["episodeId"],
                    "field": conflict["field"],
                    "reason": "证据同时支持与反驳，保留冲突等待复核",
                }
            )
        if ungrouped:
            unknowns.append(
                {"type": "reconstruct", "id": trip_id, "field": "ungrouped",
                 "reason": "有提案缺少地点和陈述，未写入记忆"}
            )
        if duplicates:
            unknowns.append(
                {"type": "reconstruct", "id": trip_id, "field": "duplicates",
                 "reason": "重复照片已折叠，未生成重复经历"}
            )
        return {
            "data": {
                "episodes": copy.deepcopy(planned_episodes),
                "claims": copy.deepcopy(planned_claims),
                "evidence": copy.deepcopy(planned_evidence),
                "intents": copy.deepcopy(planned_intents),
                "ungrouped": ungrouped,
                "duplicates": duplicates,
                "conflicts": conflicts,
            },
            "unknowns": unknowns,
            "nextActions": (
                ["review_episode", "confirm_status"] if planned_episodes else ["review_intent"]
            ),
        }

    # ------------------------------------------------------------------
    # Commands: suggest / revisePlan (proposal only; no route calculation)
    # ------------------------------------------------------------------
    def _suggest(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        self._require_base(payload)
        owner = self._owner(payload)
        trip_id = payload.get("tripId")
        if trip_id is not None and (not isinstance(trip_id, str) or not trip_id.strip()):
            raise AgentError("INVALID_REQUEST", "tripId must be a non-empty string or null")
        candidates = payload.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            raise AgentError("NO_CANDIDATES", "suggest needs at least one candidate")
        demand = payload.get("demand") or {}
        if not isinstance(demand, Mapping):
            raise AgentError("INVALID_REQUEST", "demand must be an object")
        self._check_demand(demand)
        intent_ids = payload.get("intentIds") or []
        self._validate_ref_list("intents", intent_ids, owner, "intentIds")
        locks = self._parse_locks(payload.get("locks"))
        stops: list[dict[str, Any]] = []
        seen_candidates: set[str] = set()
        unknowns: list[dict[str, Any]] = []
        for index, candidate in enumerate(candidates):
            stop = self._build_stop(candidate, owner, index, locks, unknowns)
            if stop["candidateId"] in seen_candidates:
                raise AgentError(
                    "DUPLICATE_CANDIDATE",
                    f"duplicate candidateId: {stop['candidateId']}",
                )
            seen_candidates.add(stop["candidateId"])
            stops.append(stop)
        lock_ids = sorted(locks | {s["candidateId"] for s in stops if s.get("locked")})
        unknown_locks = set(lock_ids) - seen_candidates
        if unknown_locks:
            raise AgentError(
                "UNKNOWN_LOCK",
                "locks reference unknown candidates",
                {"candidateIds": sorted(unknown_locks)},
            )
        proposal_id = self._next_id("proposal")
        proposal = {
            "proposalId": proposal_id,
            "owner": owner,
            "tripId": trip_id,
            "status": "proposal",
            "baseRevision": self._revision,
            "stops": stops,
            "locks": lock_ids,
            "route": {"status": "unknown", "reason": "route_service_not_connected"},
            "budget": {"status": "unknown", "reason": "route_service_not_connected"},
            "context": {"intentIds": list(intent_ids), "demand": copy.deepcopy(dict(demand))},
            "createdAt": self._now(),
            "parentProposalId": None,
        }
        self._proposals[proposal_id] = copy.deepcopy(proposal)
        unknowns.append(
            {
                "type": "route",
                "id": trip_id,
                "field": "travelTime",
                "reason": "地图/路线服务与成员 C 的地点数据未接入，不判断是否来得及",
            }
        )
        return {
            "data": {"proposalId": proposal_id, "proposal": copy.deepcopy(proposal)},
            "unknowns": unknowns,
            "nextActions": ["review_proposal", "revisePlan"],
        }

    def _revise_plan(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        self._require_base(payload)
        owner = self._owner(payload)
        parent_id = payload.get("proposalId")
        proposal: dict[str, Any] | None = None
        if parent_id is not None:
            if not isinstance(parent_id, str) or not parent_id:
                raise AgentError("INVALID_REQUEST", "proposalId must be a string")
            base = self._proposals.get(parent_id)
            if base is None or base.get("owner") != owner:
                raise AgentError("NOT_FOUND", f"proposal not found: {parent_id}")
            proposal = copy.deepcopy(base)
        elif isinstance(payload.get("proposal"), Mapping):
            proposal = copy.deepcopy(dict(payload["proposal"]))
            proposal.setdefault("owner", owner)
            if proposal.get("owner") != owner:
                raise AgentError("NOT_FOUND", "proposal belongs to another owner")
            if not isinstance(proposal.get("stops"), list):
                raise AgentError("INVALID_REQUEST", "proposal.stops must be a list")
        else:
            raise AgentError("INVALID_REQUEST", "proposalId or proposal is required")
        if payload.get("tripId") is not None and proposal.get("tripId") != payload.get("tripId"):
            raise AgentError("TRIP_MISMATCH", "proposal belongs to another trip")
        changes = payload.get("changes") or []
        if isinstance(changes, Mapping):
            changes = [changes]
        if not isinstance(changes, list):
            raise AgentError("INVALID_REQUEST", "changes must be a list")
        stops = copy.deepcopy(proposal.get("stops", []))
        for change in changes:
            if not isinstance(change, Mapping):
                raise AgentError("INVALID_REQUEST", "each change must be an object")
            self._apply_plan_change(stops, change, owner)
        for index, stop in enumerate(stops):
            stop["order"] = index + 1
        lock_ids = sorted({s["candidateId"] for s in stops if s.get("locked")} | {
            s["candidateId"] for s in stops if s["candidateId"] in set(proposal.get("locks", []))
        })
        new_id = self._next_id("proposal")
        new_proposal = {
            "proposalId": new_id,
            "owner": owner,
            "tripId": proposal.get("tripId"),
            "status": "proposal",
            "baseRevision": self._revision,
            "stops": stops,
            "locks": lock_ids,
            "route": {"status": "unknown", "reason": "route_service_not_connected"},
            "budget": {"status": "unknown", "reason": "route_service_not_connected"},
            "context": copy.deepcopy(proposal.get("context", {})),
            "createdAt": self._now(),
            "parentProposalId": parent_id,
        }
        self._proposals[new_id] = copy.deepcopy(new_proposal)
        unknowns = [
            {
                "type": "route",
                "id": new_proposal.get("tripId"),
                "field": "travelTime",
                "reason": "地图/路线服务与成员 C 的地点数据未接入，不判断是否来得及",
            }
        ]
        next_actions = ["review_proposal", "revisePlan"]
        adopted = False
        if payload.get("adopt") is True:
            adopted = False
            unknowns.append(
                {
                    "type": "trip",
                    "id": new_proposal.get("tripId"),
                    "field": "plan",
                    "reason": "行程存储由成员 A/C 维护，尚未接入；本接口不直接写入路线",
                }
            )
            next_actions = ["apply_plan_in_trip_store"]
        return {
            "data": {
                "proposalId": new_id,
                "proposal": copy.deepcopy(new_proposal),
                "adopted": adopted,
            },
            "unknowns": unknowns,
            "nextActions": next_actions,
        }

    def _build_stop(
        self,
        candidate: Any,
        owner: str,
        index: int,
        locks: set[str],
        unknowns: list[dict[str, Any]],
    ) -> dict[str, Any]:
        if not isinstance(candidate, Mapping):
            raise AgentError("INVALID_REQUEST", f"candidate #{index} must be an object")
        candidate_id = candidate.get("candidateId")
        if not isinstance(candidate_id, str) or not candidate_id.strip():
            raise AgentError("INVALID_REQUEST", "candidateId is required")
        place = candidate.get("place")
        if not isinstance(place, str) or not place.strip():
            raise AgentError("INVALID_REQUEST", "candidate place is required")
        source_ids = candidate.get("sourceIds") or []
        intent_ids = candidate.get("intentIds") or []
        hypothesis_ids = candidate.get("hypothesisIds") or []
        self._validate_ref_list("sources", source_ids, owner, "sourceIds")
        self._validate_ref_list("intents", intent_ids, owner, "intentIds")
        self._validate_ref_list("hypotheses", hypothesis_ids, owner, "hypothesisIds")
        stay_minutes = candidate.get("stayMinutes")
        if stay_minutes is not None and (
            type(stay_minutes) is not int or stay_minutes < 0
        ):
            raise AgentError("INVALID_REQUEST", "stayMinutes must be a nonnegative integer")
        locked = bool(candidate.get("locked")) or candidate_id in locks
        if candidate.get("locked") is not None and type(candidate.get("locked")) is not bool:
            raise AgentError("INVALID_REQUEST", "locked must be a boolean")
        has_basis = bool(source_ids or intent_ids or hypothesis_ids or locked)
        if not has_basis:
            unknowns.append(
                {
                    "type": "candidate",
                    "id": candidate_id,
                    "field": "basis",
                    "reason": "候选地点没有来源，仅按未知处理，不编造推荐理由",
                }
            )
        return {
            "order": index + 1,
            "candidateId": candidate_id,
            "place": place.strip(),
            "locked": locked,
            "stayMinutes": stay_minutes,
            "basis": {
                "sourceIds": list(source_ids),
                "intentIds": list(intent_ids),
                "hypothesisIds": list(hypothesis_ids),
                "status": "known" if has_basis else "unknown",
            },
        }

    def _apply_plan_change(
        self, stops: list[dict[str, Any]], change: Mapping[str, Any], owner: str
    ) -> None:
        op = change.get("op", change.get("type"))
        if op == "order":
            order = change.get("candidateIds")
            if not isinstance(order, list) or sorted(map(str, order)) != sorted(
                s["candidateId"] for s in stops
            ):
                raise AgentError("INVALID_REQUEST", "order must list every candidate once")
            by_id = {s["candidateId"]: s for s in stops}
            new_stops = [by_id[cid] for cid in order]
            locked_before = [s["candidateId"] for s in stops if s.get("locked")]
            locked_after = [s["candidateId"] for s in new_stops if s.get("locked")]
            if locked_before != locked_after:
                raise AgentError("LOCKED_STOP", "locked stops cannot be reordered")
            stops[:] = new_stops
            return
        if op in ("lock", "unlock"):
            candidate_id = change.get("candidateId")
            target = next((s for s in stops if s["candidateId"] == candidate_id), None)
            if target is None:
                raise AgentError("NOT_FOUND", f"stop not found: {candidate_id}")
            target["locked"] = op == "lock"
            return
        if op == "move":
            candidate_id = change.get("candidateId")
            index = next(
                (i for i, s in enumerate(stops) if s["candidateId"] == candidate_id), None
            )
            if index is None:
                raise AgentError("NOT_FOUND", f"stop not found: {candidate_id}")
            if stops[index].get("locked"):
                raise AgentError("LOCKED_STOP", "locked stops cannot be moved")
            item = stops.pop(index)
            if "toIndex" in change:
                to_index = change["toIndex"]
                if type(to_index) is not int or not 0 <= to_index <= len(stops):
                    raise AgentError("INVALID_REQUEST", "toIndex out of range")
            elif "before" in change or "after" in change:
                anchor = change.get("before", change.get("after"))
                anchor_index = next(
                    (i for i, s in enumerate(stops) if s["candidateId"] == anchor), None
                )
                if anchor_index is None:
                    raise AgentError("NOT_FOUND", f"anchor stop not found: {anchor}")
                to_index = anchor_index if "before" in change else anchor_index + 1
            else:
                raise AgentError("INVALID_REQUEST", "move needs toIndex, before or after")
            stops.insert(to_index, item)
            return
        if op == "remove":
            candidate_id = change.get("candidateId")
            target = next((s for s in stops if s["candidateId"] == candidate_id), None)
            if target is None:
                raise AgentError("NOT_FOUND", f"stop not found: {candidate_id}")
            if target.get("locked"):
                raise AgentError("LOCKED_STOP", "locked stops cannot be removed")
            stops.remove(target)
            return
        if op == "add":
            candidate = change.get("candidate")
            unknown: list[dict[str, Any]] = []
            stop = self._build_stop(candidate, owner, len(stops), set(), unknown)
            if any(s["candidateId"] == stop["candidateId"] for s in stops):
                raise AgentError("DUPLICATE_CANDIDATE", "candidate already in proposal")
            if "toIndex" in change:
                to_index = change["toIndex"]
                if type(to_index) is not int or not 0 <= to_index <= len(stops):
                    raise AgentError("INVALID_REQUEST", "toIndex out of range")
                stops.insert(to_index, stop)
            else:
                stops.append(stop)
            return
        if op == "replace":
            candidate_id = change.get("candidateId")
            index = next(
                (i for i, s in enumerate(stops) if s["candidateId"] == candidate_id), None
            )
            if index is None:
                raise AgentError("NOT_FOUND", f"stop not found: {candidate_id}")
            if stops[index].get("locked"):
                raise AgentError("LOCKED_STOP", "locked stops cannot be replaced")
            stop = self._build_stop(change.get("candidate"), owner, index, set(), [])
            if any(
                s["candidateId"] == stop["candidateId"] and i != index
                for i, s in enumerate(stops)
            ):
                raise AgentError("DUPLICATE_CANDIDATE", "candidate already in proposal")
            stops[index] = stop
            return
        raise AgentError("INVALID_REQUEST", f"unsupported plan change: {op}")

    # ------------------------------------------------------------------
    # Command: correct
    # ------------------------------------------------------------------
    def _correct(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        self._require_base(payload)
        owner = self._owner(payload)
        target_type = payload.get("targetType")
        target_id = payload.get("targetId")
        if target_type not in _CORRECTABLE_FIELDS:
            raise AgentError("INVALID_REQUEST", f"unsupported targetType: {target_type}")
        if not isinstance(target_id, str) or not target_id:
            raise AgentError("INVALID_REQUEST", "targetId is required")
        changes = payload.get("changes")
        if not isinstance(changes, Mapping) or not changes:
            raise AgentError("INVALID_REQUEST", "changes must be a non-empty object")
        record = self._get(_TARGET_COLLECTIONS[target_type], target_id, owner)
        allowed = _CORRECTABLE_FIELDS[target_type]
        unknown_fields = set(changes) - allowed
        if unknown_fields:
            raise AgentError(
                "INVALID_REQUEST",
                f"fields cannot be corrected on {target_type}: {sorted(unknown_fields)}",
            )
        new_values = copy.deepcopy(dict(changes))
        scope = payload.get("scope")
        if scope is not None:
            if scope not in SCOPE_VALUES:
                raise AgentError("INVALID_REQUEST", f"unsupported scope: {scope}")
            if target_type in ("hypothesis", "intent"):
                new_values["scope"] = scope
        self._validate_correction_values(target_type, record, new_values, owner)
        if target_type == "hypothesis" and "status" in new_values and "confirmed" not in new_values:
            # Enabling a hypothesis is itself the user's explicit confirmation;
            # disabling/denying it must never leave confirmed=true behind.
            if new_values["status"] == "enabled":
                new_values["confirmed"] = True
            elif new_values["status"] in ("disabled", "denied"):
                new_values["confirmed"] = False
        if target_type == "episode":
            new_status = new_values.get("status", record["status"])
            new_share = new_values.get("share", record["share"])
            if new_share and new_status != "visited":
                if "share" not in new_values:
                    new_values["share"] = False
                else:
                    raise AgentError(
                        "SHARE_REQUIRES_VISIT",
                        "share can only be true for a visited episode",
                    )
        old_values = {key: copy.deepcopy(record.get(key)) for key in new_values}
        if all(record.get(key) == value for key, value in new_values.items()):
            return {
                "data": {
                    "targetType": target_type,
                    "targetId": target_id,
                    "applied": False,
                    "target": copy.deepcopy(record),
                    "affected": {"claims": [], "hypotheses": [], "works": [],
                                 "episodes": [], "intents": []},
                    "recompute": [],
                },
                "unknowns": [],
                "nextActions": [],
            }
        revision = self._bump()
        for key, value in new_values.items():
            record[key] = value
        record["revision"] = revision
        affected = {"claims": [], "hypotheses": [], "works": [], "episodes": [], "intents": []}
        recompute: list[dict[str, Any]] = []
        unknowns: list[dict[str, Any]] = []

        if target_type == "episode":
            status_changed = (
                "status" in new_values and old_values.get("status") != new_values["status"]
            )
            old_status = old_values.get("status", record.get("status"))
            episode_claim_ids = set(record.get("claimIds", []))
            evidence_ids: set[str] = set()
            for claim_id in episode_claim_ids:
                claim = self._objects["claims"].get(claim_id)
                if claim is not None:
                    evidence_ids.update(claim.get("evidenceIds", []))
            block = record["status"] != "visited" or record["share"] is not True
            works = self._mark_works_for_episode(
                owner, target_id, revision, f"episode {target_id} corrected", block_public=block
            )
            affected["works"].extend(works)
            if status_changed:
                for hypothesis in self._objects["hypotheses"].values():
                    if hypothesis.get("owner") != owner:
                        continue
                    if hypothesis.get("status") not in ("candidate", "enabled"):
                        continue
                    if (
                        set(hypothesis.get("basisClaimIds", [])) & episode_claim_ids
                        or set(hypothesis.get("evidenceIds", [])) & evidence_ids
                    ):
                        hypothesis["status"] = "disabled"
                        hypothesis["confirmed"] = False
                        hypothesis["disabledReason"] = f"episode {target_id} corrected"
                        hypothesis["revision"] = revision
                        affected["hypotheses"].append(hypothesis["hypothesisId"])
                        recompute.append(
                            {
                                "type": "hypothesis",
                                "id": hypothesis["hypothesisId"],
                                "reason": "basis episode status corrected",
                            }
                        )
                        unknowns.append(
                            {
                                "type": "hypothesis",
                                "id": hypothesis["hypothesisId"],
                                "field": "status",
                                "reason": "依据被纠正，已停用等待重算",
                            }
                        )
            affected["episodes"].append(target_id)

        elif target_type == "claim":
            episode_id = record.get("episodeId")
            episode = self._objects["episodes"].get(episode_id)
            final_field = new_values.get("field", record.get("field"))
            final_value = new_values.get("value", record.get("value"))
            final_status = new_values.get("status", record.get("status"))
            invalidated = (
                final_status in ("denied", "conflict")
                or "value" in new_values
                or "field" in new_values
            )
            if "field" in new_values:
                for evidence_id in record.get("evidenceIds", []):
                    evidence = self._objects["evidence"].get(evidence_id)
                    if evidence is None:
                        continue
                    if not evidence_can_support(evidence.get("kind", ""), final_field):
                        raise AgentError(
                            "UNSUPPORTED_FACT",
                            f"{evidence.get('kind')} evidence cannot support {final_field}",
                        )
            if final_field == "place" and isinstance(final_value, str) and final_value.strip():
                if episode is not None:
                    episode["place"] = final_value.strip()
                    episode["revision"] = revision
                    affected["episodes"].append(episode_id)
            if invalidated:
                for hypothesis in self._objects["hypotheses"].values():
                    if hypothesis.get("owner") != owner:
                        continue
                    if hypothesis.get("status") not in ("candidate", "enabled"):
                        continue
                    if (
                        target_id in hypothesis.get("basisClaimIds", [])
                        or set(hypothesis.get("evidenceIds", []))
                        & set(record.get("evidenceIds", []))
                    ):
                        hypothesis["status"] = "disabled"
                        hypothesis["confirmed"] = False
                        hypothesis["disabledReason"] = f"claim {target_id} corrected"
                        hypothesis["revision"] = revision
                        affected["hypotheses"].append(hypothesis["hypothesisId"])
                        recompute.append(
                            {
                                "type": "hypothesis",
                                "id": hypothesis["hypothesisId"],
                                "reason": "basis claim corrected",
                            }
                        )
                        unknowns.append(
                            {
                                "type": "hypothesis",
                                "id": hypothesis["hypothesisId"],
                                "field": "status",
                                "reason": "依据被纠正，已停用等待重算",
                            }
                        )
            if episode is not None:
                block = episode.get("status") != "visited" or episode.get("share") is not True
                affected["works"].extend(
                    self._mark_works_for_episode(
                        owner, episode_id, revision,
                        f"claim {target_id} corrected", block_public=block
                    )
                )
            affected["claims"].append(target_id)
            affected["intents"].extend(self._intents_for_claim(record))

        elif target_type == "hypothesis":
            affected["hypotheses"].append(target_id)
            if record.get("status") in ("disabled", "denied"):
                recompute.append(
                    {
                        "type": "hypothesis",
                        "id": target_id,
                        "reason": "hypothesis disabled by user correction",
                    }
                )

        elif target_type == "intent":
            affected["intents"].append(target_id)

        next_actions = []
        if affected["works"]:
            next_actions.append("review_works")
        if recompute:
            next_actions.append("recompute_suggestions")
        return {
            "data": {
                "targetType": target_type,
                "targetId": target_id,
                "applied": True,
                "target": copy.deepcopy(record),
                "affected": affected,
                "recompute": recompute,
            },
            "unknowns": unknowns,
            "nextActions": next_actions,
        }

    def _validate_correction_values(
        self,
        target_type: str,
        record: dict[str, Any],
        values: dict[str, Any],
        owner: str,
    ) -> None:
        if target_type == "episode":
            if "place" in values and (
                not isinstance(values["place"], str) or not values["place"].strip()
            ):
                raise AgentError("INVALID_REQUEST", "place must be a non-empty string")
            if "status" in values and values["status"] not in EPISODE_STATUSES:
                raise AgentError("INVALID_REQUEST", f"unsupported status: {values['status']}")
            if "share" in values and type(values["share"]) is not bool:
                raise AgentError("INVALID_REQUEST", "share must be a boolean")
            if "tip" in values and not isinstance(values["tip"], str):
                raise AgentError("INVALID_REQUEST", "tip must be a string")
            if "privateNote" in values and not isinstance(values["privateNote"], str):
                raise AgentError("INVALID_REQUEST", "privateNote must be a string")
            for key in ("startAt", "endAt"):
                if key in values:
                    self._check_iso(values[key], key)
            if "startAt" in values or "endAt" in values:
                start = values.get("startAt", record.get("startAt"))
                end = values.get("endAt", record.get("endAt"))
                if start is not None and end is not None:
                    try:
                        if parse_iso(end) < parse_iso(start):
                            raise AgentError("INVALID_TIME", "endAt is earlier than startAt")
                    except ValueError as exc:
                        raise AgentError("INVALID_TIME", str(exc)) from exc
            if "timezone" in values and values["timezone"] is not None and not isinstance(
                values["timezone"], str
            ):
                raise AgentError("INVALID_REQUEST", "timezone must be a string or null")
            if "intentIds" in values:
                self._validate_ref_list("intents", values["intentIds"], owner, "intentIds")
            if "assetId" in values and values["assetId"] is not None:
                self._get("assets", values["assetId"], owner)
            if "placeCandidates" in values:
                candidates = values["placeCandidates"]
                if not isinstance(candidates, list) or not all(
                    isinstance(item, str) and item.strip() for item in candidates
                ):
                    raise AgentError(
                        "INVALID_REQUEST",
                        "placeCandidates must be a list of non-empty strings",
                    )
                values["placeCandidates"] = list(dict.fromkeys(
                    item.strip() for item in candidates
                ))
            if "tripId" in values and values["tripId"] is not None and not isinstance(
                values["tripId"], str
            ):
                raise AgentError("INVALID_REQUEST", "tripId must be a string or null")
        elif target_type == "claim":
            if "field" in values and values["field"] not in CLAIM_FIELDS:
                raise AgentError("INVALID_REQUEST", f"unsupported field: {values['field']}")
            if "status" in values and values["status"] not in CLAIM_STATUSES:
                raise AgentError("INVALID_REQUEST", f"unsupported status: {values['status']}")
            if "value" in values:
                field = values.get("field", record.get("field"))
                value = values["value"]
                if field == "place" and (not isinstance(value, str) or not value.strip()):
                    raise AgentError("INVALID_REQUEST", "place value must be a non-empty string")
                if field == "amount" and type(value) not in (int, float):
                    raise AgentError("INVALID_REQUEST", "amount value must be numeric")
        elif target_type == "intent":
            if "statement" in values and (
                not isinstance(values["statement"], str) or not values["statement"].strip()
            ):
                raise AgentError("INVALID_REQUEST", "statement must be a non-empty string")
            if "conditions" in values:
                if not isinstance(values["conditions"], list) or not all(
                    isinstance(c, str) for c in values["conditions"]
                ):
                    raise AgentError("INVALID_REQUEST", "conditions must be a list of strings")
            if "purpose" in values and not isinstance(values["purpose"], str):
                raise AgentError("INVALID_REQUEST", "purpose must be a string")
            if "status" in values and values["status"] not in INTENT_STATUSES:
                raise AgentError("INVALID_REQUEST", f"unsupported status: {values['status']}")
            if "scope" in values and values["scope"] not in SCOPE_VALUES:
                raise AgentError("INVALID_SCOPE", f"unsupported scope: {values['scope']}")
            if "tripId" in values and values["tripId"] is not None and not isinstance(
                values["tripId"], str
            ):
                raise AgentError("INVALID_REQUEST", "tripId must be a string or null")
            if "validUntil" in values:
                self._check_iso(values["validUntil"], "validUntil")
        elif target_type == "hypothesis":
            if "statement" in values and (
                not isinstance(values["statement"], str) or not values["statement"].strip()
            ):
                raise AgentError("INVALID_REQUEST", "statement must be a non-empty string")
            for key in ("useScope", "companionScope"):
                if key in values and (
                    not isinstance(values[key], str) or not values[key].strip()
                ):
                    raise AgentError("INVALID_REQUEST", f"{key} must be a non-empty string")
            if "status" in values and values["status"] not in HYPOTHESIS_STATUSES:
                raise AgentError("INVALID_REQUEST", f"unsupported status: {values['status']}")
            if "scope" in values and values["scope"] not in SCOPE_VALUES:
                raise AgentError("INVALID_SCOPE", f"unsupported scope: {values['scope']}")
            if "validUntil" in values:
                self._check_iso(values["validUntil"], "validUntil")
            if "confirmed" in values and type(values["confirmed"]) is not bool:
                raise AgentError("INVALID_REQUEST", "confirmed must be a boolean")
            if "basisClaimIds" in values:
                self._validate_ref_list("claims", values["basisClaimIds"], owner, "basisClaimIds")
            if "evidenceIds" in values:
                self._validate_ref_list("evidence", values["evidenceIds"], owner, "evidenceIds")
            if "alternatives" in values:
                if not isinstance(values["alternatives"], list) or not all(
                    isinstance(a, str) for a in values["alternatives"]
                ):
                    raise AgentError("INVALID_REQUEST", "alternatives must be a list of strings")

    # ------------------------------------------------------------------
    # Command: undo
    # ------------------------------------------------------------------
    def _undo(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        self._require_base(payload)
        owner = self._owner(payload)
        target_operation = payload.get("targetOperationId")
        if not isinstance(target_operation, str) or not target_operation:
            raise AgentError("INVALID_REQUEST", "targetOperationId is required")
        prior = self._operations.get(target_operation)
        if prior is None:
            raise AgentError("NOT_FOUND", f"operation not found: {target_operation}")
        before = prior.get("before") or {}
        after = prior.get("after") or {}
        if not after and not before:
            raise AgentError("NOTHING_TO_UNDO", "this operation changed nothing")
        if prior.get("undone"):
            raise AgentError("ALREADY_UNDONE", "operation was already undone")
        for collection in (_OBJECT_TYPES, ("jobs",)):
            for typ in collection:
                for record in list(before.get(typ, {}).values()) + list(
                    after.get(typ, {}).values()
                ):
                    if record is not None and record.get("owner", "local") != owner:
                        raise AgentError("NOT_FOUND", "operation belongs to another owner")
        conflicts: list[dict[str, Any]] = []
        # Jobs are internal bookkeeping: their status may change asynchronously
        # (done/discarded) and must not block undoing the user's own operation.
        for typ in _OBJECT_TYPES:
            for object_id, after_record in after.get(typ, {}).items():
                current = self._current_record(typ, object_id)
                if after_record is None:
                    if current is not None:
                        conflicts.append({"type": _SINGULAR[typ], "id": object_id})
                elif current is None or current != after_record:
                    conflicts.append({"type": _SINGULAR[typ], "id": object_id})
        if conflicts:
            raise AgentError(
                "UNDO_CONFLICT",
                "object changed after that operation; refuse to overwrite newer work",
                {"conflicts": conflicts, "currentRevision": self._revision},
            )
        revision = self._bump()
        for typ in _DIFF_TYPES:
            for object_id, before_record in before.get(typ, {}).items():
                if before_record is None:
                    self._remove_record(typ, object_id)
                else:
                    record = copy.deepcopy(before_record)
                    if typ != "jobs":
                        record["revision"] = revision
                    self._put_record(typ, object_id, record)
        prior["undone"] = True
        prior["undoneByOperationId"] = payload["operationId"]
        return {
            "data": {
                "undoneOperationId": target_operation,
                "restoredOperation": prior.get("command"),
            },
            "unknowns": [],
            "nextActions": [],
        }

    # ------------------------------------------------------------------
    # Command: learn / forget
    # ------------------------------------------------------------------
    def _learn(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        self._require_base(payload)
        owner = self._owner(payload)
        statement = payload.get("statement")
        if not isinstance(statement, str) or not statement.strip():
            raise AgentError("INVALID_REQUEST", "statement is required")
        statement = statement.strip()
        source_ids = payload.get("sourceIds") or []
        evidence_ids = payload.get("evidenceIds") or []
        basis_claim_ids = payload.get("basisClaimIds") or []
        feedback_ids = payload.get("feedbackIds") or []
        self._validate_ref_list("sources", source_ids, owner, "sourceIds")
        self._validate_ref_list("evidence", evidence_ids, owner, "evidenceIds")
        self._validate_ref_list("claims", basis_claim_ids, owner, "basisClaimIds")
        self._validate_ref_list("feedbacks", feedback_ids, owner, "feedbackIds")
        if not (source_ids or evidence_ids or basis_claim_ids or feedback_ids):
            raise AgentError(
                "MISSING_BASIS",
                "a hypothesis needs at least one source, evidence, claim or feedback",
            )
        scope = payload.get("scope", "this_trip")
        if scope not in SCOPE_VALUES:
            raise AgentError("INVALID_SCOPE", f"unsupported scope: {scope}")
        use_scope = payload.get("useScope", "general")
        if not isinstance(use_scope, str) or not use_scope.strip():
            raise AgentError("INVALID_REQUEST", "useScope must be a non-empty string")
        companion_scope = payload.get("companionScope", "any")
        if not isinstance(companion_scope, str) or not companion_scope.strip():
            raise AgentError("INVALID_REQUEST", "companionScope must be a non-empty string")
        alternatives = payload.get("alternatives") or []
        if not isinstance(alternatives, list) or not all(
            isinstance(item, str) for item in alternatives
        ):
            raise AgentError("INVALID_REQUEST", "alternatives must be a list of strings")
        valid_until = payload.get("validUntil")
        self._check_iso(valid_until, "validUntil")
        explicit = payload.get("explicit", False)
        confirmed = payload.get("confirmed", False)
        if type(explicit) is not bool or type(confirmed) is not bool:
            raise AgentError("INVALID_REQUEST", "explicit/confirmed must be booleans")
        trip_id = payload.get("tripId")

        def matching_hypothesis(status: str) -> dict[str, Any] | None:
            for hypothesis in self._objects["hypotheses"].values():
                if hypothesis.get("owner") != owner:
                    continue
                if hypothesis.get("status") != status:
                    continue
                if hypothesis.get("statement", "").strip() == statement:
                    return hypothesis
            return None

        # Do not auto-write back a judgement the user already denied.
        if not (explicit and confirmed):
            denied = matching_hypothesis("denied")
            if denied is not None:
                return {
                    "data": {"hypothesis": copy.deepcopy(denied), "deduped": True,
                             "relearned": False},
                    "unknowns": [
                        {"type": "hypothesis", "id": denied["hypothesisId"],
                         "field": "status",
                         "reason": "该判断已被用户否认，隐式学习不得自动写回"}
                    ],
                    "nextActions": [],
                }
        enabled = explicit and confirmed
        status = "enabled" if enabled else "candidate"
        duplicate = matching_hypothesis(status)
        if duplicate is not None:
            return {
                "data": {"hypothesis": copy.deepcopy(duplicate), "deduped": True,
                         "relearned": False},
                "unknowns": [],
                "nextActions": [],
            }
        revision = self._bump()
        hypothesis_id = self._next_id("hypothesis")
        hypothesis = {
            "hypothesisId": hypothesis_id,
            "owner": owner,
            "statement": statement,
            "useScope": use_scope.strip(),
            "companionScope": companion_scope.strip(),
            "evidenceIds": list(evidence_ids),
            "basisClaimIds": list(basis_claim_ids),
            "alternatives": list(alternatives),
            "status": status,
            "tripId": trip_id,
            "scope": scope,
            "validUntil": valid_until,
            "confirmed": enabled,
            "disabledReason": None,
            "feedbackIds": list(feedback_ids),
            "revision": revision,
        }
        self._objects["hypotheses"][hypothesis_id] = hypothesis
        unknowns = []
        if not enabled:
            unknowns.append(
                {
                    "type": "hypothesis",
                    "id": hypothesis_id,
                    "field": "status",
                    "reason": "默认只提出候选理解，等待用户明确确认后才启用",
                }
            )
        return {
            "data": {"hypothesis": copy.deepcopy(hypothesis), "deduped": False,
                     "relearned": True},
            "unknowns": unknowns,
            "nextActions": ["confirm_hypothesis"] if not enabled else [],
        }

    def _forget(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        self._require_base(payload)
        owner = self._owner(payload)
        target_type = payload.get("targetType")
        target_id = payload.get("targetId")
        if target_type not in _TARGET_COLLECTIONS:
            raise AgentError("INVALID_REQUEST", f"unsupported targetType: {target_type}")
        if not isinstance(target_id, str) or not target_id:
            raise AgentError("INVALID_REQUEST", "targetId is required")
        purge = payload.get("purge", False)
        if type(purge) is not bool:
            raise AgentError("INVALID_REQUEST", "purge must be a boolean")
        collection = _TARGET_COLLECTIONS[target_type]
        record = self._get(collection, target_id, owner)
        revision = self._bump()
        affected = {"claims": [], "hypotheses": [], "works": [], "episodes": [],
                    "sources": [], "assets": [], "intents": []}
        cancelled_jobs: list[str] = []
        notes: list[str] = []
        evidences_to_remove: set[str] = set()
        invalidated_evidence_ids: set[str] = set()
        affected_claim_ids: set[str] = set()

        def disable_hypotheses(reason: str) -> None:
            for hypothesis in self._objects["hypotheses"].values():
                if hypothesis.get("owner") != owner:
                    continue
                if hypothesis.get("status") not in ("candidate", "enabled"):
                    continue
                if (
                    set(hypothesis.get("basisClaimIds", [])) & affected_claim_ids
                    or set(hypothesis.get("evidenceIds", [])) & invalidated_evidence_ids
                ):
                    hypothesis["status"] = "disabled"
                    hypothesis["confirmed"] = False
                    hypothesis["disabledReason"] = reason
                    hypothesis["revision"] = revision
                    affected["hypotheses"].append(hypothesis["hypothesisId"])

        def recalc_claims_from_evidence() -> None:
            for claim in self._objects["claims"].values():
                if claim.get("owner") != owner:
                    continue
                if not (set(claim.get("evidenceIds", [])) & evidences_to_remove):
                    continue
                claim["evidenceIds"] = [
                    eid for eid in claim.get("evidenceIds", []) if eid not in evidences_to_remove
                ]
                claim["revision"] = revision
                if not claim["evidenceIds"]:
                    claim["status"] = "denied"
                affected_claim_ids.add(claim["claimId"])
                affected["claims"].append(claim["claimId"])

        def mark_episodes_for_claims(reason: str, block_public: bool) -> None:
            episode_ids: set[str] = set()
            for claim_id in affected_claim_ids:
                claim = self._objects["claims"].get(claim_id)
                if claim is not None:
                    episode_ids.add(claim.get("episodeId"))
            for episode_id in episode_ids:
                if not episode_id:
                    continue
                affected["episodes"].append(episode_id)
                affected["works"].extend(
                    self._mark_works_for_episode(
                        owner, episode_id, revision, reason, block_public=block_public
                    )
                )

        def cancel_jobs(source_id: str, asset_ids: set[str] | None = None) -> None:
            for job in self._jobs.values():
                if job.get("owner", "local") != owner:
                    continue
                if job.get("status") != "queued":
                    continue
                job_assets = set(job.get("assetIds", []))
                if source_id in job.get("sourceIds", []) or (
                    asset_ids and job_assets & asset_ids
                ):
                    job["status"] = "cancelled"
                    job["error"] = "source forgotten"
                    cancelled_jobs.append(job["jobId"])

        if target_type == "hypothesis":
            if purge:
                del self._objects["hypotheses"][target_id]
            else:
                record["status"] = "denied"
                record["confirmed"] = False
                record["disabledReason"] = "forgotten"
                record["revision"] = revision
            affected["hypotheses"].append(target_id)
        elif target_type == "claim":
            if purge:
                episode = self._objects["episodes"].get(record.get("episodeId", ""))
                if episode is not None:
                    episode["claimIds"] = [
                        cid for cid in episode.get("claimIds", []) if cid != target_id
                    ]
                    episode["revision"] = revision
                    affected["works"].extend(
                        self._mark_works_for_episode(
                            owner, episode["episodeId"], revision,
                            f"claim {target_id} forgotten", block_public=True
                        )
                    )
                del self._objects["claims"][target_id]
            else:
                record["status"] = "denied"
                record["revision"] = revision
                affected["works"].extend(
                    self._mark_works_for_episode(
                        owner, record.get("episodeId"), revision,
                        f"claim {target_id} forgotten", block_public=True
                    )
                )
            affected["claims"].append(target_id)
            affected_claim_ids.add(target_id)
            invalidated_evidence_ids.update(record.get("evidenceIds", []))
            disable_hypotheses(f"claim {target_id} forgotten")
        elif target_type == "intent":
            if purge:
                del self._objects["intents"][target_id]
            else:
                record["status"] = "abandoned"
                record["revision"] = revision
            affected["intents"].append(target_id)
        elif target_type == "source":
            cancel_jobs(target_id)
            source_asset_ids = list(record.get("assetIds", []))
            other_refs = {
                aid
                for source in self._objects["sources"].values()
                if source.get("owner") == owner
                and source.get("sourceId") != target_id
                and source.get("status") != "deleted"
                for aid in source.get("assetIds", [])
            }
            removed_asset_ids = set()
            for asset_id in source_asset_ids:
                if asset_id in other_refs:
                    continue
                asset = self._objects["assets"].get(asset_id)
                if asset is None or asset.get("owner") != owner:
                    continue
                removed_asset_ids.add(asset_id)
                affected["assets"].append(asset_id)
                if purge:
                    del self._objects["assets"][asset_id]
                else:
                    asset["status"] = "deleted"
                    asset["revision"] = revision
            cancel_jobs(target_id, removed_asset_ids)
            for evidence in list(self._objects["evidence"].values()):
                if evidence.get("owner") != owner:
                    continue
                if evidence.get("sourceId") == target_id or evidence.get("assetId") in removed_asset_ids:
                    evidences_to_remove.add(evidence["evidenceId"])
            for evidence_id in evidences_to_remove:
                self._objects["evidence"].pop(evidence_id, None)
            invalidated_evidence_ids.update(evidences_to_remove)
            recalc_claims_from_evidence()
            disable_hypotheses(f"source {target_id} forgotten")
            mark_episodes_for_claims(
                f"source {target_id} forgotten", block_public=True
            )
            # Episodes whose primary asset disappeared also need review.
            for episode in list(self._objects["episodes"].values()):
                if episode.get("owner") != owner:
                    continue
                if episode.get("assetId") in removed_asset_ids:
                    affected["episodes"].append(episode["episodeId"])
                    affected["works"].extend(
                        self._mark_works_for_episode(
                            owner, episode["episodeId"], revision,
                            f"asset for {episode['episodeId']} forgotten",
                            block_public=True
                        )
                    )
            if purge:
                del self._objects["sources"][target_id]
            else:
                record["status"] = "deleted"
                record["revision"] = revision
            affected["sources"].append(target_id)
        elif target_type == "asset":
            asset = record
            cancel_jobs("", {target_id})
            if purge:
                del self._objects["assets"][target_id]
            else:
                asset["status"] = "deleted"
                asset["revision"] = revision
            affected["assets"].append(target_id)
            for evidence in list(self._objects["evidence"].values()):
                if evidence.get("owner") == owner and evidence.get("assetId") == target_id:
                    evidences_to_remove.add(evidence["evidenceId"])
            for evidence_id in evidences_to_remove:
                self._objects["evidence"].pop(evidence_id, None)
            invalidated_evidence_ids.update(evidences_to_remove)
            recalc_claims_from_evidence()
            disable_hypotheses(f"asset {target_id} forgotten")
            mark_episodes_for_claims(f"asset {target_id} forgotten", block_public=True)
            for episode in self._objects["episodes"].values():
                if episode.get("owner") == owner and episode.get("assetId") == target_id:
                    affected["episodes"].append(episode["episodeId"])
                    affected["works"].extend(
                        self._mark_works_for_episode(
                            owner, episode["episodeId"], revision,
                            f"asset for {episode['episodeId']} forgotten",
                            block_public=True
                        )
                    )
        elif target_type == "episode":
            episode_claim_ids = set(record.get("claimIds", []))
            affected["works"].extend(
                self._mark_works_for_episode(
                    owner, target_id, revision, f"episode {target_id} forgotten",
                    block_public=True
                )
            )
            for claim_id in episode_claim_ids:
                claim = self._objects["claims"].get(claim_id)
                if claim is not None and claim.get("owner") == owner:
                    evidence_ids = set(claim.get("evidenceIds", []))
                    invalidated_evidence_ids.update(evidence_ids)
                    del self._objects["claims"][claim_id]
                    affected["claims"].append(claim_id)
                    for evidence_id in evidence_ids:
                        used_elsewhere = any(
                            evidence_id in other.get("evidenceIds", [])
                            for other in self._objects["claims"].values()
                        )
                        if not used_elsewhere:
                            self._objects["evidence"].pop(evidence_id, None)
                    affected_claim_ids.add(claim_id)
            disable_hypotheses(f"episode {target_id} forgotten")
            affected["episodes"].append(target_id)
            del self._objects["episodes"][target_id]
        elif target_type == "work":
            del self._objects["works"][target_id]
            affected["works"].append(target_id)
            notes.append("已导出的独立文件无法远程收回")

        notes_list = []
        if affected["works"]:
            notes_list.append("已导出的独立文件无法远程收回")
        notes_list.extend(notes)
        unknowns = []
        if affected["hypotheses"]:
            for hyp_id in affected["hypotheses"]:
                unknowns.append(
                    {"type": "hypothesis", "id": hyp_id, "field": "status",
                     "reason": "依据已遗忘，相关理解已停用"}
                )
        next_actions = []
        if affected["works"]:
            next_actions.append("review_works")
        if affected["hypotheses"] or affected["claims"]:
            next_actions.append("recompute_suggestions")
        return {
            "data": {
                "forgotten": {"type": target_type, "id": target_id, "purged": purge},
                "affected": {key: sorted(set(value)) for key, value in affected.items()},
                "cancelledJobs": sorted(cancelled_jobs),
                "notes": sorted(set(notes_list)),
            },
            "unknowns": unknowns,
            "nextActions": next_actions,
        }

    # ------------------------------------------------------------------
    # Command: feedback
    # ------------------------------------------------------------------
    def _feedback(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """Record only what the user was actually shown or chose.

        Feedback is scoped to the current work by default.  Cross-work rules
        need an explicit user directive; no long-term Hypothesis is enabled
        merely because a work was edited.
        """
        self._require_base(payload)
        owner = self._owner(payload)
        target_type = payload.get("targetType")
        if target_type not in FEEDBACK_TARGETS:
            raise AgentError("INVALID_REQUEST", f"unsupported targetType: {target_type}")
        target_id = payload.get("targetId")
        if not isinstance(target_id, str) or not target_id:
            raise AgentError("INVALID_REQUEST", "targetId is required")
        external_target = payload.get("externalTarget", False)
        if type(external_target) is not bool:
            raise AgentError("INVALID_REQUEST", "externalTarget must be a boolean")
        if external_target and target_type not in ("work", "recommendation"):
            raise AgentError(
                "INVALID_REQUEST",
                "externalTarget is only for host-side work/recommendation ids",
            )
        if target_type == "recommendation" or (external_target and target_type == "work"):
            # The creative zine keeps its Work in browser/IndexedDB and sends
            # the user's actual choice here; the id is opaque but owner-scoped.
            target_record = None
        else:
            target_record = self._get(_TARGET_COLLECTIONS[target_type], target_id, owner)
        action = payload.get("action")
        if action not in FEEDBACK_ACTIONS:
            raise AgentError("INVALID_REQUEST", f"unsupported action: {action}")
        reason = payload.get("reason", "")
        if not isinstance(reason, str):
            raise AgentError("INVALID_REQUEST", "reason must be a string")
        presented_ids = payload.get("presentedIds") or []
        if not isinstance(presented_ids, list) or not all(
            isinstance(item, str) for item in presented_ids
        ):
            raise AgentError("INVALID_REQUEST", "presentedIds must be a list of ids")
        if action in ("reject", "replace") and not presented_ids:
            raise AgentError(
                "MISSING_PRESENTED_IDS",
                "只能拒绝/替换已被展示过的候选；presentedIds 不能为空",
            )
        before = payload.get("before")
        after = payload.get("after")
        for value in (before, after):
            if isinstance(value, str) and presented_ids and value not in presented_ids:
                raise AgentError(
                    "NOT_PRESENTED",
                    f"candidate was not presented to the user: {value}",
                    {"value": value},
                )
        scope = payload.get("scope", "current_work")
        if scope not in FEEDBACK_SCOPES:
            raise AgentError("INVALID_SCOPE", f"unsupported scope: {scope}")
        explicit = payload.get("explicit", False)
        if type(explicit) is not bool:
            raise AgentError("INVALID_REQUEST", "explicit must be a boolean")
        if scope == "global" and not explicit:
            raise AgentError(
                "EXPLICIT_REQUIRED",
                "跨作品规则需要用户明确说“以后都这样”",
            )
        revision = self._bump()
        feedback_id = self._next_id("feedback")
        feedback = {
            "feedbackId": feedback_id,
            "owner": owner,
            "targetType": target_type,
            "targetId": target_id,
            "action": action,
            "reason": reason,
            "before": copy.deepcopy(before),
            "after": copy.deepcopy(after),
            "presentedIds": list(dict.fromkeys(presented_ids)),
            "scope": scope,
            "operationId": payload["operationId"],
            "undone": False,
            "revision": revision,
        }
        if target_record is not None and "revision" in target_record:
            feedback["targetRevision"] = target_record["revision"]
        context = payload.get("context")
        if context is not None:
            if not isinstance(context, Mapping):
                raise AgentError("INVALID_REQUEST", "context must be an object")
            feedback["context"] = copy.deepcopy(dict(context))
        self._objects["feedbacks"][feedback_id] = feedback
        unknowns: list[dict[str, Any]] = []
        if scope == "current_work":
            unknowns.append(
                {
                    "type": "feedback",
                    "id": feedback_id,
                    "field": "scope",
                    "reason": "仅影响当前作品，不形成长期偏好",
                }
            )
        elif scope == "candidate_understanding":
            unknowns.append(
                {
                    "type": "feedback",
                    "id": feedback_id,
                    "field": "scope",
                    "reason": "仅为候选理解依据，需用户再次确认后才能启用",
                }
            )
        return {
            "data": {"feedback": copy.deepcopy(feedback)},
            "unknowns": unknowns,
            "nextActions": ["learn"] if scope == "global" else [],
        }

    # ------------------------------------------------------------------
    # Command: compose
    # ------------------------------------------------------------------
    def _compose(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        self._require_base(payload)
        owner = self._owner(payload)
        trip_id = payload.get("tripId")
        if not isinstance(trip_id, str) or not trip_id.strip():
            raise AgentError("INVALID_REQUEST", "tripId is required")
        audience = payload.get("audience", "private")
        if audience not in WORK_AUDIENCES:
            raise AgentError("INVALID_REQUEST", f"unsupported audience: {audience}")
        work_format = payload.get("format", "zine")
        if work_format not in WORK_FORMATS:
            raise AgentError("INVALID_REQUEST", f"unsupported format: {work_format}")
        selected_ids = payload.get("episodeIds")
        if selected_ids is not None:
            if not isinstance(selected_ids, list) or not all(isinstance(i, str) for i in selected_ids):
                raise AgentError("INVALID_REQUEST", "episodeIds must be a list")
            selected: list[dict[str, Any]] = []
            for episode_id in dict.fromkeys(selected_ids):
                episode = self._get("episodes", episode_id, owner)
                if episode.get("tripId") != trip_id:
                    raise AgentError("TRIP_MISMATCH", f"episode belongs to another trip: {episode_id}")
                selected.append(episode)
        else:
            selected = [
                episode
                for episode in self._objects["episodes"].values()
                if episode.get("owner") == owner and episode.get("tripId") == trip_id
            ]
        eligible: list[dict[str, Any]] = []
        excluded: list[dict[str, Any]] = []
        for episode in selected:
            if episode.get("status") != "visited":
                excluded.append({"episodeId": episode["episodeId"],
                                 "reason": "not_visited"})
                continue
            if audience != "private" and episode.get("share") is not True:
                excluded.append({"episodeId": episode["episodeId"],
                                 "reason": "not_shared"})
                continue
            eligible.append(episode)
        if not eligible:
            raise AgentError(
                "NO_CONFIRMED_CONTENT",
                "no confirmed visit (and share permission for public content) to compose",
                {"excluded": excluded},
            )
        locks = payload.get("locks") or []
        if not isinstance(locks, list):
            raise AgentError("INVALID_REQUEST", "locks must be a list")
        pages: list[dict[str, Any]] = []
        unknowns: list[dict[str, Any]] = []
        if work_format == "zine":
            for index, episode in enumerate(eligible):
                # Sharing a place and tip never authorizes its underlying evidence.
                asset = (self._objects["assets"].get(episode.get("assetId"))
                         if audience == "private" else None)
                layers: list[dict[str, Any]] = []
                if asset is not None and asset.get("owner") == owner and asset.get("status") == "available":
                    layers.append(
                        {
                            "id": "photo",
                            "type": "image",
                            "assetId": asset["assetId"],
                            "rect": [0.08, 0.1, 0.84, 0.55],
                            "fit": "contain",
                            "lock": [],
                        }
                    )
                elif audience == "private" and episode.get("assetId") is not None:
                    unknowns.append(
                        {"type": "episode", "id": episode["episodeId"],
                         "field": "assetId",
                         "reason": "主证据不可用，页面保留文字或留白"}
                    )
                title = episode["place"] or ""
                if title:
                    layers.append(
                        {
                            "id": "title",
                            "type": "text",
                            "rect": [0.08, 0.68, 0.84, 0.1],
                            "lock": [],
                            "text": title,
                            "style": "title",
                        }
                    )
                if audience == "private":
                    text = episode.get("privateNote") or episode.get("tip") or ""
                    style = "quote" if episode.get("privateNote") else "caption"
                else:
                    # Public/friends projection only carries place + explicitly
                    # shared tip; privateNote never leaves the owner view.
                    text = episode.get("tip") or ""
                    style = "caption"
                if text:
                    layers.append(
                        {
                            "id": "text",
                            "type": "text",
                            "rect": [0.08, 0.78, 0.84, 0.14],
                            "lock": [],
                            "text": text,
                            "style": style,
                        }
                    )
                pages.append(
                    {
                        "id": f"p{index + 1}",
                        "role": "cover" if index == 0 else "single",
                        "episodeIds": [episode["episodeId"]],
                        "layers": layers,
                    }
                )
        else:
            lines = []
            for episode in eligible:
                line = episode["place"] or ""
                tip = episode.get("tip") or ""
                if tip:
                    line = f"{line}：{tip}" if line else tip
                lines.append(line)
            pages.append(
                {
                    "id": "p1",
                    "role": "guide",
                    "episodeIds": [episode["episodeId"] for episode in eligible],
                    "layers": [
                        {
                            "id": "text",
                            "type": "text",
                            "rect": [0.08, 0.08, 0.84, 0.84],
                            "lock": [],
                            "text": "\n".join(lines),
                            "style": "body",
                        }
                    ],
                }
            )
        revision = self._bump()
        work_id = self._next_id("work")
        work = {
            "schema": 2,
            "workId": work_id,
            "owner": owner,
            "tripId": trip_id,
            "revision": revision,
            "graphRevision": revision,
            "audience": audience,
            "format": work_format,
            "pageMm": [148, 210],
            "pages": pages,
            "locks": copy.deepcopy(locks),
            "status": "draft",
            "needsReview": False,
            "reviewReason": None,
            "blocked": False,
            "blockReason": None,
            "createdRevision": revision,
        }
        self._objects["works"][work_id] = work
        export = None
        next_actions = ["review_work"]
        if payload.get("export") is True:
            export = {
                "status": "not_connected",
                "reason": "成员 C 的排版/渲染导出尚未接入，未生成导出文件",
                "file": None,
            }
            next_actions.append("connect_renderer")
            unknowns.append(
                {"type": "work", "id": work_id, "field": "export",
                 "reason": "导出未连接，草稿保留可继续编辑"}
            )
        unknowns.append(
            {"type": "work", "id": work_id, "field": "layout",
             "reason": "第 1 周仅生成占位可编辑页，正式版式由成员 C 适配"}
        )
        return {
            "data": {
                "work": copy.deepcopy(work),
                "export": export,
                "excluded": excluded,
            },
            "unknowns": unknowns,
            "nextActions": next_actions,
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _state_payload(self) -> dict[str, Any]:
        return {
            "schema": 1,
            "revision": self._revision,
            "objects": self._objects,
            "jobs": self._jobs,
            "proposals": self._proposals,
            "operations": self._operations,
            "counters": dict(self._counters),
        }

    def _load_state(self) -> None:
        if not self._storage_path:
            return
        path = Path(self._storage_path)
        if not path.exists():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError(f"cannot read persisted memory state: {exc}") from exc
        if not isinstance(data, dict) or data.get("schema") != 1:
            raise ValueError("invalid persisted memory state schema")
        revision = data.get("revision")
        objects = data.get("objects")
        jobs = data.get("jobs")
        proposals = data.get("proposals")
        operations = data.get("operations")
        counters = data.get("counters", {})
        if type(revision) is not int or revision < 0:
            raise ValueError("invalid persisted revision")
        if not isinstance(objects, dict) or any(
            name not in objects or not isinstance(objects[name], dict)
            for name in _OBJECT_TYPES
        ):
            raise ValueError("invalid persisted object collections")
        if any(not isinstance(collection, dict) for collection in objects.values()):
            raise ValueError("invalid persisted object collection")
        if not isinstance(jobs, dict) or not isinstance(proposals, dict) or not isinstance(operations, dict):
            raise ValueError("invalid persisted runtime collections")
        if not isinstance(counters, dict) or any(
            not isinstance(key, str) or type(value) is not int or value < 0
            for key, value in counters.items()
        ):
            raise ValueError("invalid persisted counters")
        self._revision = revision
        self._objects = {
            name: copy.deepcopy(objects.get(name, {})) for name in _OBJECT_TYPES
        }
        for name in _OBJECT_TYPES:
            if any(
                not isinstance(object_id, str) or not isinstance(record, dict)
                for object_id, record in self._objects[name].items()
            ):
                raise ValueError(f"invalid persisted records in {name}")
        self._jobs = copy.deepcopy(jobs)
        self._proposals = copy.deepcopy(proposals)
        self._operations = copy.deepcopy(operations)
        self._counters = defaultdict(int, {key: int(value) for key, value in counters.items()})

    def _persist(self) -> None:
        if not self._storage_path:
            return
        path = Path(self._storage_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + ".tmp")
        try:
            with temporary.open("w", encoding="utf-8") as handle:
                json.dump(
                    self._state_payload(),
                    handle,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                )
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        except Exception:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
            raise

    def _now(self) -> str:
        return str(self._clock())

    def _next_id(self, prefix: str) -> str:
        self._counters[prefix] += 1
        return f"{prefix}-{self._counters[prefix]}"

    def _bump(self) -> int:
        self._revision += 1
        return self._revision

    def _require_base(self, payload: Mapping[str, Any]) -> None:
        base = payload.get("baseRevision")
        if type(base) is not int:
            raise AgentError("INVALID_REQUEST", "baseRevision must be an integer")
        if base != self._revision:
            raise AgentError(
                "REVISION_CONFLICT",
                f"baseRevision {base} does not match current revision {self._revision}",
                {"currentRevision": self._revision, "baseRevision": base},
            )

    def _owner(self, payload: Mapping[str, Any]) -> str:
        owner = payload.get("owner", "local")
        if not isinstance(owner, str) or not owner.strip():
            raise AgentError("INVALID_REQUEST", "owner must be a non-empty string")
        return owner

    def _get(self, collection: str, object_id: Any, owner: str) -> dict[str, Any]:
        if not isinstance(object_id, str) or not object_id.strip():
            raise AgentError("INVALID_REQUEST", "object ID must be a non-empty string")
        record = self._objects[collection].get(object_id)
        if record is None or record.get("owner", "local") != owner:
            raise AgentError("NOT_FOUND", f"object not found: {object_id}")
        return record

    @staticmethod
    def _check_owner(record: dict[str, Any], owner: str) -> None:
        if record.get("owner", "local") != owner:
            raise AgentError("NOT_FOUND", "object belongs to another owner")

    @staticmethod
    def _check_iso(value: Any, field: str) -> None:
        if value is None:
            return
        try:
            parse_iso(value)
        except ValueError as exc:
            raise AgentError("INVALID_TIME", f"{field} must be ISO-8601: {exc}") from exc

    @staticmethod
    def _try_check_iso(value: Any) -> None:
        if value is None:
            return
        try:
            parse_iso(value)
        except ValueError as exc:
            raise AgentError("INVALID_TIME", f"invalid ISO-8601 timestamp: {value}") from exc

    def _validate_ref_list(
        self, collection: str, values: Any, owner: str, field: str
    ) -> None:
        if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
            raise AgentError("INVALID_REQUEST", f"{field} must be a list of ids")
        for value in values:
            record = self._objects[collection].get(value)
            if record is None or record.get("owner", "local") != owner:
                raise AgentError("NOT_FOUND", f"{field} references unknown id: {value}")

    @staticmethod
    def _parse_locks(value: Any) -> set[str]:
        if value is None:
            return set()
        if not isinstance(value, list):
            raise AgentError("INVALID_REQUEST", "locks must be a list")
        result: set[str] = set()
        for item in value:
            if isinstance(item, str):
                result.add(item)
            elif isinstance(item, Mapping) and isinstance(item.get("candidateId"), str):
                result.add(item["candidateId"])
            else:
                raise AgentError("INVALID_REQUEST", "each lock must be a candidateId")
        return result

    @staticmethod
    def _check_demand(demand: Mapping[str, Any]) -> None:
        for key in ("startAt", "endAt"):
            if demand.get(key) is not None:
                try:
                    parse_iso(demand[key])
                except ValueError as exc:
                    raise AgentError("INVALID_TIME", f"demand.{key}: {exc}") from exc

    def _source_fingerprint(self, source: Mapping[str, Any]) -> str:
        hashes = []
        for asset_id in source.get("assetIds", []):
            asset = self._objects["assets"].get(asset_id)
            if asset is not None:
                hashes.append(asset.get("hash") or "")
        return stable_digest(sorted(hashes))

    @staticmethod
    def _operation_digest(command: str, payload: Mapping[str, Any]) -> str:
        try:
            return stable_digest({"command": command, "payload": payload})
        except (TypeError, ValueError) as exc:
            raise AgentError("INVALID_REQUEST", f"payload is not JSON-serializable: {exc}") from exc

    @staticmethod
    def _record_version(record: dict[str, Any] | None) -> int | None:
        if record is None:
            return None
        return record.get("revision", record.get("createdRevision"))

    def _snapshot(self) -> tuple[Any, Any, Any, int, Any]:
        return (
            copy.deepcopy(self._objects),
            copy.deepcopy(self._jobs),
            copy.deepcopy(self._proposals),
            self._revision,
            copy.deepcopy(self._counters),
        )

    def _restore(self, snapshot: tuple[Any, Any, Any, int, Any]) -> None:
        self._objects, self._jobs, self._proposals, self._revision, self._counters = snapshot

    @staticmethod
    def _diff(
        before_objects: dict[str, dict[str, Any]],
        after_objects: dict[str, dict[str, Any]],
        before_jobs: dict[str, dict[str, Any]],
        after_jobs: dict[str, dict[str, Any]],
    ) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
        before_map: dict[str, dict[str, Any]] = {}
        after_map: dict[str, dict[str, Any]] = {}
        all_before = dict(before_objects)
        all_before["jobs"] = before_jobs
        all_after = dict(after_objects)
        all_after["jobs"] = after_jobs
        for typ in _DIFF_TYPES:
            before_collection = all_before.get(typ, {})
            after_collection = all_after.get(typ, {})
            for object_id, after_record in after_collection.items():
                before_record = before_collection.get(object_id)
                if before_record is None:
                    before_map.setdefault(typ, {})[object_id] = None
                    after_map.setdefault(typ, {})[object_id] = copy.deepcopy(after_record)
                elif before_record != after_record:
                    before_map.setdefault(typ, {})[object_id] = copy.deepcopy(before_record)
                    after_map.setdefault(typ, {})[object_id] = copy.deepcopy(after_record)
            for object_id, before_record in before_collection.items():
                if object_id not in after_collection:
                    before_map.setdefault(typ, {})[object_id] = copy.deepcopy(before_record)
                    after_map.setdefault(typ, {})[object_id] = None
        return before_map, after_map

    def _current_record(self, typ: str, object_id: str) -> dict[str, Any] | None:
        if typ == "jobs":
            return self._jobs.get(object_id)
        return self._objects[typ].get(object_id)

    def _put_record(self, typ: str, object_id: str, record: dict[str, Any]) -> None:
        if typ == "jobs":
            self._jobs[object_id] = record
        else:
            self._objects[typ][object_id] = record

    def _remove_record(self, typ: str, object_id: str) -> None:
        if typ == "jobs":
            self._jobs.pop(object_id, None)
        else:
            self._objects[typ].pop(object_id, None)

    def _mark_works_for_episode(
        self,
        owner: str,
        episode_id: str | None,
        revision: int,
        reason: str,
        *,
        block_public: bool,
    ) -> list[str]:
        if not episode_id:
            return []
        affected: list[str] = []
        for work in self._objects["works"].values():
            if work.get("owner") != owner:
                continue
            episode_ids = {
                eid
                for page in work.get("pages", [])
                for eid in page.get("episodeIds", [])
            }
            if episode_id not in episode_ids:
                continue
            work["needsReview"] = True
            work["reviewReason"] = reason
            work["revision"] = revision
            if block_public and work.get("audience") != "private":
                work["blocked"] = True
                work["blockReason"] = reason
            affected.append(work["workId"])
        return affected

    def _intents_for_claim(self, claim: Mapping[str, Any]) -> list[str]:
        # Week 1 intents are not linked to claims directly; nothing to return.
        return []
