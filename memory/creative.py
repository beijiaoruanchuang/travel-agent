"""B · Bridge from the creative zine's local feedback to B memory.

The browser/Android zine keeps its Work in local IndexedDB, so B does not own
that Work object.  This adapter records only the user's actual choices
(replace/highlight) as Work-scoped Feedback and, only when the user explicitly
chooses "以后私册也推荐类似光色", creates a global private-zine Hypothesis.
No raw private note or image is copied into the hypothesis.
"""

from __future__ import annotations

from typing import Any, Mapping

from . import AgentError, AgentService


def describe_features(features: Mapping[str, Any]) -> str:
    """Describe light/warm/ratio features without copying user prose."""
    if not isinstance(features, Mapping):
        raise AgentError("INVALID_REQUEST", "features must be an object")
    light = features.get("light")
    warm = features.get("warm")
    ratio = features.get("ratio")
    if type(light) not in (int, float) or type(warm) not in (int, float):
        raise AgentError("INVALID_REQUEST", "features.light/warm must be numeric")
    if type(ratio) not in (int, float) or ratio <= 0:
        raise AgentError("INVALID_REQUEST", "features.ratio must be positive")
    light_label = "低明度" if light < 105 else "明亮" if light > 156 else "中等明度"
    warm_label = "暖色" if warm > 15 else "冷色" if warm < -15 else "中性色"
    ratio_label = "方图" if ratio == 1 else "横图" if ratio > 1 else "竖图"
    return f"{light_label}、{warm_label}、{ratio_label}"


def _feedback_payload(
    work_id: str,
    record: Mapping[str, Any],
    *,
    owner: str,
    base_revision: int,
    operation_id: str | None = None,
) -> dict[str, Any]:
    if not isinstance(work_id, str) or not work_id.strip():
        raise AgentError("INVALID_REQUEST", "workId is required")
    if not isinstance(record, Mapping):
        raise AgentError("INVALID_REQUEST", "each zine feedback record must be an object")
    action = record.get("action")
    if not isinstance(action, str) or not action:
        raise AgentError("INVALID_REQUEST", "feedback action is required")
    before = record.get("from")
    after = record.get("to")
    presented = record.get("presentedIds")
    if presented is None and action == "replace" and before is not None and after is not None:
        presented = [before, after]
    context_keys = ("scope", "layer", "pageId", "tag", "at", "feedbackId")
    context = {key: record[key] for key in context_keys if key in record}
    return {
        "operationId": operation_id
        or f"zine-fb-{work_id}-{record.get('feedbackId') or after or action}",
        "baseRevision": base_revision,
        "owner": owner,
        "targetType": "work",
        "targetId": work_id,
        "externalTarget": True,
        "action": action,
        "reason": record.get("reason", ""),
        "before": before,
        "after": after,
        "presentedIds": presented or [],
        "scope": "current_work",
        "context": context,
    }


def record_zine_feedback(
    service: AgentService,
    work_id: str,
    records: Any,
    *,
    owner: str,
    operation_id_prefix: str | None = None,
) -> list[dict[str, Any]]:
    """Record one or more local zine choices as Work-scoped Feedback.

    Returns the service responses (including ``data.feedback.feedbackId`` for
    the host to keep).  No long-term preference is created here.
    """
    if not isinstance(records, list):
        raise AgentError("INVALID_REQUEST", "records must be a list")
    results: list[dict[str, Any]] = []
    for index, record in enumerate(records):
        operation_id = None
        if operation_id_prefix is not None:
            operation_id = f"{operation_id_prefix}-{index}"
        payload = _feedback_payload(
            work_id,
            record,
            owner=owner,
            base_revision=service.revision,
            operation_id=operation_id,
        )
        stored = service.get_operation(payload["operationId"])
        if stored is not None:
            results.append(stored)
            continue
        results.append(service.execute("feedback", payload))
    return results


def enable_zine_preference(
    service: AgentService,
    preference: Mapping[str, Any],
    *,
    owner: str,
    feedback_id: str,
    operation_id: str | None = None,
) -> dict[str, Any]:
    """Create an enabled private-zine Hypothesis after explicit confirmation.

    ``preference`` is the creative zine's local rule
    ``{id, workId, source, scope: 'private/zine', features}``.  ``feedback_id``
    is the B Feedback id returned by :func:`record_zine_feedback` for the
    replacement that the user is extending beyond this work.
    """
    if not isinstance(preference, Mapping):
        raise AgentError("INVALID_REQUEST", "preference must be an object")
    source = preference.get("source")
    if not isinstance(source, str) or not source.strip():
        raise AgentError("INVALID_REQUEST", "preference.source is required")
    if not isinstance(feedback_id, str) or not feedback_id:
        raise AgentError("INVALID_REQUEST", "feedback_id is required")
    description = describe_features(preference.get("features", {}))
    work_id = preference.get("workId")
    statement = f"私人小册优先采用与「{source.strip()}」相近的光色与比例（{description}）"
    payload = {
        "operationId": operation_id
        or f"zine-pref-{work_id or 'local'}-{preference.get('id') or feedback_id}",
        "baseRevision": service.revision,
        "owner": owner,
        "statement": statement,
        "feedbackIds": [feedback_id],
        "explicit": True,
        "confirmed": True,
        "useScope": "private_zine",
        "companionScope": "any",
        "scope": "global",
        "alternatives": ["只是这次使用"],
    }
    stored = service.get_operation(payload["operationId"])
    if stored is not None:
        return stored["data"]["hypothesis"]
    return service.execute("learn", payload)["data"]["hypothesis"]


def forget_zine_preference(
    service: AgentService,
    hypothesis_id: str,
    *,
    owner: str,
    operation_id: str | None = None,
    purge: bool = False,
) -> dict[str, Any]:
    operation = operation_id or (
        f"zine-forget-{hypothesis_id}-{'purge' if purge else 'deny'}"
    )
    stored = service.get_operation(operation)
    if stored is not None:
        return stored
    return service.execute(
        "forget",
        {
            "operationId": operation,
            "baseRevision": service.revision,
            "owner": owner,
            "targetType": "hypothesis",
            "targetId": hypothesis_id,
            "purge": purge,
        },
    )


def zine_preferences(service: AgentService, *, owner: str) -> list[dict[str, Any]]:
    return [
        hypothesis
        for hypothesis in service.list_objects("hypotheses", owner=owner)
        if hypothesis.get("useScope") == "private_zine"
    ]


def creative_snapshot(
    service: AgentService,
    trip_id: str,
    *,
    owner: str,
    city: str = "",
    media: Any = None,
    include_private: bool = False,
    blocked: bool = False,
    needs_review: bool = False,
) -> dict[str, Any]:
    """Build the v1 trip shape consumed by the creative zine Studio.

    ``revision`` and ``media`` are included; media entries are supplied by the
    host's authorized local index (the zine never sees paths or notes here).
    """
    snapshot = service.snapshot(
        trip_id, owner=owner, city=city, include_private=include_private
    )
    if media is not None:
        if not isinstance(media, list) or not all(
            isinstance(item, Mapping) for item in media
        ):
            raise AgentError("INVALID_REQUEST", "media must be a list of objects")
        snapshot["media"] = [dict(item) for item in media]
    snapshot["blocked"] = bool(blocked)
    snapshot["needsReview"] = bool(needs_review)
    return snapshot
