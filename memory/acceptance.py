"""B · Independent 22-case acceptance replay for the Agent API.

The product baseline references a ``docs/途拾记-v6-验收样例.json`` fixture
that is not present in this repository.  These 22 synthetic cases cover the
B-owned requirements that *are* written down (capture, OCR post-processing,
reservation/cancellation, no-GPS, duplicates, same-name branches, evidence
types, correction, undo, async version checks, forgetting and privacy) and
print their interface results.  They are intentionally counted separately
from the missing v6 fixture.

Run from the repository root::

    python -m memory.acceptance
"""

from __future__ import annotations

import copy
import json
import sys
from typing import Any, Callable

from . import AgentError, AgentService, visits

CLOCK = "2026-12-20T10:00:00+08:00"


def _svc(**kwargs: Any) -> AgentService:
    return AgentService(clock=lambda: CLOCK, **kwargs)


def _text(service: AgentService, op: str, base: int, text: str, **extra: Any) -> dict:
    payload = {
        "operationId": op,
        "baseRevision": base,
        "owner": "u",
        "tripId": "demo",
        "rawText": text,
    }
    payload.update(extra)
    return service.execute("capture", payload)


def _image(
    service: AgentService,
    op: str,
    base: int,
    *,
    hash_value: str = "h1",
    source_type: str = "screenshot",
    raw_text: str | None = None,
    observed_at: str = "2026-12-20T09:50:00+08:00",
) -> dict:
    payload: dict[str, Any] = {
        "operationId": op,
        "baseRevision": base,
        "owner": "u",
        "tripId": "demo",
        "sourceType": source_type,
        "assets": [
            {
                "kind": "image",
                "uri": "cache://" + hash_value,
                "hash": hash_value,
                "observedAt": observed_at,
                "sizeBytes": 10,
            }
        ],
    }
    if raw_text is not None:
        payload["rawText"] = raw_text
    return service.execute("capture", payload)


def _reconstruct(
    service: AgentService,
    op: str,
    base: int,
    source_ids: list[str],
    **extra: Any,
) -> dict:
    payload = {
        "operationId": op,
        "baseRevision": base,
        "owner": "u",
        "tripId": "demo",
        "sourceIds": source_ids,
    }
    payload.update(extra)
    return service.execute("reconstruct", payload)


def _seed_visited(service: AgentService) -> dict[str, Any]:
    first = _image(service, "op-capture", 0, source_type="image", raw_text="旧书店 B 窗边好看")
    source_id = first["data"]["source"]["sourceId"]
    second = service.execute(
        "reconstruct",
        {
            "operationId": "op-reconstruct",
            "baseRevision": 1,
            "owner": "u",
            "tripId": "demo",
            "sourceIds": [source_id],
            "proposals": [
                {
                    "place": "湖边书屋",
                    "assetId": "asset-1",
                    "statusHint": "visited",
                    "claims": [
                        {
                            "field": "place",
                            "value": "湖边书屋",
                            "evidence": [
                                {"kind": "quote", "sourceId": source_id,
                                 "snippet": "旧书店 B 窗边好看"}
                            ],
                        },
                        {
                            "field": "activity",
                            "value": "看书",
                            "evidence": [
                                {"kind": "image", "assetId": "asset-1"}
                            ],
                        },
                    ],
                }
            ],
        },
    )
    episode_id = second["data"]["episodes"][0]["episodeId"]
    claims = [claim["claimId"] for claim in second["data"]["claims"]]
    evidence = [item["evidenceId"] for item in second["data"]["evidence"]]
    service.execute(
        "correct",
        {
            "operationId": "op-correct",
            "baseRevision": 2,
            "owner": "u",
            "targetType": "episode",
            "targetId": episode_id,
            "changes": {
                "status": "visited",
                "share": True,
                "tip": "傍晚窗边光线很好",
                "privateNote": "陪朋友去",
            },
        },
    )
    return {
        "source": source_id,
        "asset": "asset-1",
        "episode": episode_id,
        "claims": claims,
        "evidence": evidence,
        "revision": 3,
    }


def case_01_link_only_keeps_bookmark(service: AgentService) -> dict[str, Any]:
    first = _text(service, "op-1", 0, "https://example.invalid/note",
                  sourceType="link")
    result = _reconstruct(service, "op-2", 1, [first["data"]["source"]["sourceId"]])
    assert result["data"]["bookmarkOnly"] is True
    assert result["data"]["episodes"] == []
    assert any("链接" in item["reason"] for item in result["unknowns"])
    assert service.revision == 1
    return {"revision": service.revision, "bookmarkOnly": True,
            "job": first["data"]["jobId"]}


def case_02_duplicate_share_is_folded(service: AgentService) -> dict[str, Any]:
    first = _text(service, "op-1", 0, "旧书店 B 窗边好看")
    second = _text(service, "op-2", 1, "旧书店 B 窗边好看")
    assert second["revision"] == 1
    assert second["data"]["deduped"] is True
    assert second["data"]["jobId"] is None
    assert service.snapshot("demo", owner="u")["assets"] == ["asset-1"]
    return {"revision": second["revision"], "deduped": True}


def case_03_append_screenshots_reuses_source(service: AgentService) -> dict[str, Any]:
    first = _text(service, "op-1", 0, "书签")
    source_id = first["data"]["source"]["sourceId"]
    second = service.execute(
        "capture",
        {
            "operationId": "op-2",
            "baseRevision": 1,
            "owner": "u",
            "sourceId": source_id,
            "assets": [
                {"kind": "image", "uri": "cache://a", "hash": "ha"},
                {"kind": "image", "uri": "cache://b", "hash": "hb"},
            ],
        },
    )
    assert second["data"]["source"]["sourceId"] == source_id
    assert second["data"]["source"]["assetIds"] == ["asset-1", "asset-2", "asset-3"]
    return {"source": source_id, "assets": second["data"]["source"]["assetIds"]}


def case_04_storage_full_is_atomic(service: AgentService) -> dict[str, Any]:
    limited = _svc(storage_limit_bytes=5)
    try:
        _image(limited, "op-1", 0)
        raise AssertionError("capture should fail when storage is full")
    except AgentError as error:
        assert error.code == "STORAGE_FULL"
    assert limited.revision == 0
    assert limited.snapshot("demo", owner="u")["assets"] == []
    return {"revision": limited.revision, "error": "STORAGE_FULL"}


def case_05_invalid_asset_is_listed(service: AgentService) -> dict[str, Any]:
    result = service.execute(
        "capture",
        {
            "operationId": "op-1",
            "baseRevision": 0,
            "owner": "u",
            "tripId": "demo",
            "assets": [
                {"kind": "image", "uri": "cache://lost", "hash": "h1",
                 "status": "missing"}
            ],
        },
    )
    assert result["data"]["saved"] is False
    assert result["data"]["assets"] == []
    assert result["data"]["invalid"][0]["reason"] == "missing"
    assert result["data"]["jobId"] is None
    return {"saved": False, "invalid": result["data"]["invalid"]}


def case_06_ocr_overlap_is_merged(service: AgentService) -> dict[str, Any]:
    first = _image(service, "op-1", 0)
    result = _reconstruct(
        service,
        "op-2",
        1,
        [first["data"]["source"]["sourceId"]],
        ocrChunks=[
            {
                "sourceId": "source-1",
                "assetId": "asset-1",
                "page": 1,
                "offsetY": 0,
                "blocks": [
                    {"rawText": "展览馆 预约成功", "box": [10, 90, 200, 120]},
                    {"rawText": "12月21日 14:00 入场", "box": [10, 130, 220, 160]},
                ],
            },
            {
                "sourceId": "source-1",
                "assetId": "asset-1",
                "page": 1,
                "offsetY": 100,
                "blocks": [
                    {"rawText": "展览馆 预约成功", "box": [10, 0, 200, 30]},
                ],
            },
        ],
    )
    assert len(result["data"]["ocr"]["blocks"]) == 2
    episode = result["data"]["episodes"][0]
    assert episode["place"] == "展览馆"
    claims = {item["field"]: item for item in result["data"]["claims"]}
    evidence = {item["evidenceId"]: item for item in result["data"]["evidence"]}
    place_evidence = evidence[claims["place"]["evidenceIds"][0]]
    assert place_evidence["locator"]["box"] == [10.0, 90.0, 200.0, 130.0]
    return {"episodes": 1, "ocrBlocks": len(result["data"]["ocr"]["blocks"]),
            "revision": result["revision"]}


def case_07_reservation_is_planned_not_visited(service: AgentService) -> dict[str, Any]:
    first = _image(service, "op-1", 0)
    result = _reconstruct(
        service,
        "op-2",
        1,
        [first["data"]["source"]["sourceId"]],
        ocrChunks=[{
            "sourceId": "source-1", "assetId": "asset-1", "page": 1,
            "blocks": [{"rawText": "展览馆 预约成功", "box": [10, 10, 200, 40]}],
        }],
    )
    episode = result["data"]["episodes"][0]
    assert episode["status"] == "planned"
    assert episode["share"] is False
    assert "booking" in [c["field"] for c in result["data"]["claims"]]
    assert visits(service.snapshot("demo", owner="u")) == []
    return {"episodeStatus": episode["status"], "share": episode["share"]}


def case_08_suggestion_is_not_booking(service: AgentService) -> dict[str, Any]:
    first = _text(service, "op-1", 0, "建议 14 点去 湖边书屋")
    result = _reconstruct(service, "op-2", 1, [first["data"]["source"]["sourceId"]])
    episode = result["data"]["episodes"][0]
    assert episode["status"] == "candidate"
    assert "booking" not in [c["field"] for c in result["data"]["claims"]]
    return {"episodeStatus": episode["status"],
            "claimFields": [c["field"] for c in result["data"]["claims"]]}


def case_09_cancelled_reservation_is_cancelled(service: AgentService) -> dict[str, Any]:
    first = _image(service, "op-1", 0)
    result = _reconstruct(
        service,
        "op-2",
        1,
        [first["data"]["source"]["sourceId"]],
        ocrChunks=[{
            "sourceId": "source-1", "assetId": "asset-1", "page": 1,
            "blocks": [{"rawText": "展览馆 预约已取消", "box": [10, 10, 200, 40]}],
        }],
    )
    episode = result["data"]["episodes"][0]
    assert episode["status"] == "cancelled"
    booking = next(c for c in result["data"]["claims"] if c["field"] == "booking")
    assert booking["value"] == "已取消"
    assert visits(service.snapshot("demo", owner="u")) == []
    return {"episodeStatus": episode["status"], "booking": booking["value"]}


def case_10_image_without_text_is_unprocessed(service: AgentService) -> dict[str, Any]:
    _image(service, "op-1", 0, hash_value="h-empty")
    result = _reconstruct(service, "op-2", 1, ["source-1"])
    assert result["revision"] == 1
    assert result["data"]["episodes"] == []
    assert any(item["field"] == "text" for item in result["unknowns"])
    return {"revision": result["revision"], "episodes": 0}


def case_11_photo_time_vs_screenshot_time(service: AgentService) -> dict[str, Any]:
    photo = _image(service, "op-1", 0, source_type="image",
                   raw_text="去了湖边书屋", hash_value="hp")
    result = _reconstruct(service, "op-2", 1, [photo["data"]["source"]["sourceId"]])
    episode = result["data"]["episodes"][0]
    assert episode["startAt"] == "2026-12-20T09:50:00+08:00"

    other = _svc()
    shot = _image(other, "op-1", 0, raw_text="去了湖边书屋", hash_value="hs")
    result = _reconstruct(other, "op-2", 1, [shot["data"]["source"]["sourceId"]])
    assert result["data"]["episodes"][0]["startAt"] is None
    assert any(item["field"] == "time" for item in result["unknowns"])
    return {"photoStartAt": episode["startAt"], "screenshotStartAt": None}


def case_12_repeated_photo_same_place_folds(service: AgentService) -> dict[str, Any]:
    _image(service, "op-1", 0)
    proposal = {
        "place": "湖边书屋",
        "assetId": "asset-1",
        "claims": [{
            "field": "place",
            "value": "湖边书屋",
            "evidence": [{"kind": "quote", "sourceId": "source-1", "snippet": "窗边"}],
        }],
    }
    result = _reconstruct(
        service, "op-2", 1, ["source-1"], proposals=[proposal, copy.deepcopy(proposal)]
    )
    assert len(result["data"]["episodes"]) == 1
    assert len(result["data"]["duplicates"]) == 1
    return {"episodes": 1, "duplicates": 1}


def case_13_one_screenshot_multiple_places(service: AgentService) -> dict[str, Any]:
    first = _image(service, "op-1", 0)
    result = _reconstruct(
        service,
        "op-2",
        1,
        [first["data"]["source"]["sourceId"]],
        ocrChunks=[{
            "sourceId": "source-1", "assetId": "asset-1", "page": 1,
            "blocks": [
                {"rawText": "上午去北山街", "box": [10, 10, 200, 40]},
                {"rawText": "下午去灵隐寺", "box": [10, 50, 200, 80]},
            ],
        }],
    )
    places = [episode["place"] for episode in result["data"]["episodes"]]
    assert places == ["北山街", "灵隐寺"]
    assert result["data"]["duplicates"] == []
    return {"places": places}


def case_14_same_name_branches_are_candidates(service: AgentService) -> dict[str, Any]:
    first = _text(service, "op-1", 0, "去了湖边书屋")
    result = _reconstruct(
        service,
        "op-2",
        1,
        [first["data"]["source"]["sourceId"]],
        placeHints={"湖边书屋": ["湖边书屋(湖滨店)", "湖边书屋(南山店)"]},
    )
    episode = result["data"]["episodes"][0]
    assert episode["placeCandidates"] == ["湖边书屋(湖滨店)", "湖边书屋(南山店)"]
    assert any(item["field"] == "place" for item in result["unknowns"])
    return {"placeCandidates": episode["placeCandidates"]}


def case_15_evidence_types_and_rejection(service: AgentService) -> dict[str, Any]:
    first = _image(service, "op-1", 0)
    source_id = first["data"]["source"]["sourceId"]
    # An image cannot prove an amount.
    try:
        _reconstruct(
            service, "op-2", 1, [source_id],
            proposals=[{
                "place": "湖边书屋", "assetId": "asset-1",
                "claims": [{
                    "field": "amount", "value": 6800,
                    "evidence": [{"kind": "image", "assetId": "asset-1"}],
                }],
            }],
        )
        raise AssertionError("image evidence must not prove amount")
    except AgentError as error:
        assert error.code == "UNSUPPORTED_FACT"
    assert service.revision == 1
    # Payment supports an amount, but not a confirmed visit.
    result = _reconstruct(
        service, "op-2", 1, [source_id],
        proposals=[{
            "place": "湖边书屋", "assetId": "asset-1", "statusHint": "candidate",
            "claims": [
                {
                    "field": "place", "value": "湖边书屋",
                    "evidence": [{"kind": "quote", "sourceId": source_id,
                                  "snippet": "湖边书屋"}],
                },
                {
                    "field": "amount", "value": 6800,
                    "evidence": [{"kind": "payment", "sourceId": source_id,
                                  "snippet": "支付 68 元"}],
                },
            ],
        }],
    )
    episode = result["data"]["episodes"][0]
    assert episode["status"] == "candidate"
    assert episode["share"] is False
    return {"episodeStatus": episode["status"],
            "claims": [c["field"] for c in result["data"]["claims"]]}


def case_16_confirmation_and_share_are_separate(service: AgentService) -> dict[str, Any]:
    first = _image(service, "op-1", 0, source_type="image", raw_text="去了湖边书屋")
    result = _reconstruct(service, "op-2", 1, [first["data"]["source"]["sourceId"]])
    episode_id = result["data"]["episodes"][0]["episodeId"]
    confirmed = service.execute(
        "correct",
        {
            "operationId": "op-3", "baseRevision": 2, "owner": "u",
            "targetType": "episode", "targetId": episode_id,
            "changes": {"status": "visited"},
        },
    )
    assert confirmed["data"]["target"]["share"] is False
    assert visits(service.snapshot("demo", owner="u"))[0]["share"] is False
    shared = service.execute(
        "correct",
        {
            "operationId": "op-4", "baseRevision": 3, "owner": "u",
            "targetType": "episode", "targetId": episode_id,
            "changes": {"share": True, "tip": "光线很好"},
        },
    )
    assert shared["data"]["target"]["share"] is True
    snapshot = service.snapshot("demo", owner="u")
    assert visits(snapshot)[0]["share"] is True
    return {"visited": True, "share": True, "revision": shared["revision"]}


def case_17_correction_disables_dependent_preference(service: AgentService) -> dict[str, Any]:
    ids = _seed_visited(service)
    learned = service.execute(
        "learn",
        {
            "operationId": "op-learn", "baseRevision": 3, "owner": "u",
            "statement": "喜欢窗边的光",
            "sourceIds": [ids["source"]],
            "basisClaimIds": [ids["claims"][0]],
            "evidenceIds": [ids["evidence"][0]],
            "explicit": True, "confirmed": True,
            "useScope": "photo_suggestion",
        },
    )
    hypothesis_id = learned["data"]["hypothesis"]["hypothesisId"]
    corrected = service.execute(
        "correct",
        {
            "operationId": "op-c2", "baseRevision": 4, "owner": "u",
            "targetType": "claim", "targetId": ids["claims"][0],
            "changes": {"status": "denied"},
        },
    )
    assert hypothesis_id in corrected["data"]["affected"]["hypotheses"]
    assert service.get("hypotheses", hypothesis_id, owner="u")["status"] == "disabled"
    assert service.get("claims", ids["claims"][0], owner="u")["status"] == "denied"
    assert service.get("evidence", ids["evidence"][0], owner="u")
    return {"hypothesisStatus": "disabled", "evidencePreserved": True}


def case_18_companion_scope_does_not_leak(service: AgentService) -> dict[str, Any]:
    first = _text(service, "op-1", 0, "独自出门想少走路，和朋友可以多走一点")
    source_id = first["data"]["source"]["sourceId"]
    solo = service.execute(
        "learn",
        {
            "operationId": "op-2", "baseRevision": 1, "owner": "u",
            "statement": "独自出行少走路", "sourceIds": [source_id],
            "explicit": True, "confirmed": True,
            "useScope": "outing", "companionScope": "solo",
        },
    )["data"]["hypothesis"]
    friends = service.execute(
        "learn",
        {
            "operationId": "op-3", "baseRevision": 2, "owner": "u",
            "statement": "和朋友可以多走一点", "sourceIds": [source_id],
            "explicit": True, "confirmed": True,
            "useScope": "outing", "companionScope": "with_friends",
        },
    )["data"]["hypothesis"]
    service.execute(
        "forget",
        {
            "operationId": "op-4", "baseRevision": 3, "owner": "u",
            "targetType": "hypothesis", "targetId": solo["hypothesisId"],
        },
    )
    assert service.get("hypotheses", solo["hypothesisId"], owner="u")["status"] == "denied"
    remaining = service.get("hypotheses", friends["hypothesisId"], owner="u")
    assert remaining["status"] == "enabled"
    assert remaining["companionScope"] == "with_friends"
    return {"solo": "denied", "friends": remaining["status"]}


def case_19_undo_keeps_later_capture(service: AgentService) -> dict[str, Any]:
    ids = _seed_visited(service)
    _text(service, "op-new", 3, "后来新收的素材")
    undone = service.execute(
        "undo",
        {
            "operationId": "op-undo", "baseRevision": 4, "owner": "u",
            "targetOperationId": "op-correct",
        },
    )
    assert undone["revision"] == 5
    assert service.get("episodes", ids["episode"], owner="u")["status"] == "candidate"
    snapshot = service.snapshot("demo", owner="u")
    assert "asset-2" in snapshot["assets"]
    return {"revision": undone["revision"], "newCapturePreserved": True}


def case_20_stale_async_result_is_discarded(service: AgentService) -> dict[str, Any]:
    first = _image(service, "op-1", 0)
    job_id = first["data"]["jobId"]
    _text(service, "op-2", 1, "新的一条")
    applied = service.apply_async_result(
        {
            "operationId": "op-async", "baseRevision": 2, "owner": "u",
            "jobId": job_id,
            "ocrChunks": [{
                "sourceId": "source-1", "assetId": "asset-1", "page": 1,
                "blocks": [{"rawText": "展览馆 预约成功",
                            "box": [10, 10, 200, 40]}],
            }],
        },
    )
    assert applied["data"]["accepted"] is False
    assert applied["data"]["reason"] == "stale"
    assert service.revision == 2
    assert service.get("jobs", job_id, owner="u")["status"] == "discarded"
    assert service.snapshot("demo", owner="u")["episodes"] == []
    return {"accepted": False, "revision": service.revision}


def case_21_forget_source_cascades(service: AgentService) -> dict[str, Any]:
    ids = _seed_visited(service)
    learned = service.execute(
        "learn",
        {
            "operationId": "op-learn", "baseRevision": 3, "owner": "u",
            "statement": "喜欢窗边的光", "sourceIds": [ids["source"]],
            "basisClaimIds": [ids["claims"][0]],
            "evidenceIds": [ids["evidence"][0]],
            "explicit": True, "confirmed": True,
        },
    )
    hypothesis_id = learned["data"]["hypothesis"]["hypothesisId"]
    service.execute(
        "compose",
        {
            "operationId": "op-work", "baseRevision": 4, "owner": "u",
            "tripId": "demo", "audience": "private",
        },
    )
    forgotten = service.execute(
        "forget",
        {
            "operationId": "op-forget", "baseRevision": 5, "owner": "u",
            "targetType": "source", "targetId": ids["source"],
        },
    )
    assert service.get("sources", ids["source"], owner="u")["status"] == "deleted"
    assert service.get("assets", ids["asset"], owner="u")["status"] == "deleted"
    for evidence_id in ids["evidence"]:
        try:
            service.get("evidence", evidence_id, owner="u")
            raise AssertionError("derived evidence should be removed")
        except AgentError:
            pass
    for claim_id in ids["claims"]:
        assert service.get("claims", claim_id, owner="u")["status"] == "denied"
    assert service.get("hypotheses", hypothesis_id, owner="u")["status"] == "disabled"
    assert service.get("works", "work-1", owner="u")["needsReview"] is True
    assert service.get("jobs", "job-1", owner="u")["status"] == "cancelled"
    assert "已导出的独立文件无法远程收回" in forgotten["data"]["notes"]
    return {"claims": "denied", "hypothesis": "disabled", "job": "cancelled",
            "revision": forgotten["revision"]}


def case_22_public_projection_never_leaks(service: AgentService) -> dict[str, Any]:
    ids = _seed_visited(service)
    friends = service.execute(
        "compose",
        {
            "operationId": "op-friends", "baseRevision": 3, "owner": "u",
            "tripId": "demo", "audience": "friends", "format": "zine",
        },
    )["data"]["work"]
    serialized = json.dumps(friends, ensure_ascii=False)
    assert "陪朋友去" not in serialized
    assert '"assetId"' not in json.dumps(friends["pages"], ensure_ascii=False)
    assert "傍晚窗边光线很好" in serialized
    private = service.execute(
        "compose",
        {
            "operationId": "op-private", "baseRevision": 4, "owner": "u",
            "tripId": "demo", "audience": "private", "format": "zine",
        },
    )["data"]["work"]
    assert "陪朋友去" in json.dumps(private, ensure_ascii=False)
    assert "privateNote" not in service.snapshot("demo", owner="u")["episodes"][0]
    assert visits(service.snapshot("demo", owner="u"))[0]["episodeId"] == ids["episode"]
    return {"friendsLeaksPrivateNote": False, "friendsLeaksEvidence": False,
            "privateDraft": True}


CASES: list[tuple[str, str, Callable[[AgentService], dict[str, Any]]]] = [
    ("B-01", "只收好链接且不假称读取正文", case_01_link_only_keeps_bookmark),
    ("B-02", "重复分享折叠来源和素材", case_02_duplicate_share_is_folded),
    ("B-03", "补截图沿用同一来源", case_03_append_screenshots_reuses_source),
    ("B-04", "存储不足不显示已保存", case_04_storage_full_is_atomic),
    ("B-05", "失效素材逐项列出", case_05_invalid_asset_is_listed),
    ("B-06", "长图重叠 OCR 坐标还原并合并", case_06_ocr_overlap_is_merged),
    ("B-07", "预约不等于到访", case_07_reservation_is_planned_not_visited),
    ("B-08", "建议不等于预约", case_08_suggestion_is_not_booking),
    ("B-09", "取消预约不进入回忆", case_09_cancelled_reservation_is_cancelled),
    ("B-10", "无文字图片保留为待处理", case_10_image_without_text_is_unprocessed),
    ("B-11", "照片时间可用、截图时间不是出行时间", case_11_photo_time_vs_screenshot_time),
    ("B-12", "重复照片同一地点折叠", case_12_repeated_photo_same_place_folds),
    ("B-13", "一张截图多个地点不误折叠", case_13_one_screenshot_multiple_places),
    ("B-14", "同名分店保留为未定位候选", case_14_same_name_branches_are_candidates),
    ("B-15", "证据类型限制与付款不等于到访", case_15_evidence_types_and_rejection),
    ("B-16", "确认到访与公开分享分开", case_16_confirmation_and_share_are_separate),
    ("B-17", "纠正后依赖偏好停用、证据保留", case_17_correction_disables_dependent_preference),
    ("B-18", "同行情境不串用", case_18_companion_scope_does_not_leak),
    ("B-19", "撤销产生新版本且保留后来素材", case_19_undo_keeps_later_capture),
    ("B-20", "过期异步结果不覆盖新版本", case_20_stale_async_result_is_discarded),
    ("B-21", "遗忘来源清理派生证据并取消任务", case_21_forget_source_cascades),
    ("B-22", "公开投影不含私人手记和证据图", case_22_public_projection_never_leaks),
]


def run_acceptance() -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for case_id, name, case in CASES:
        service = _svc()
        try:
            detail = case(service)
            results.append({"id": case_id, "name": name, "ok": True, "result": detail})
        except Exception as exc:  # noqa: BLE001 - a replay should report every case
            results.append(
                {
                    "id": case_id,
                    "name": name,
                    "ok": False,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
    return results


def main() -> int:
    results = run_acceptance()
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0 if all(item["ok"] for item in results) else 1


if __name__ == "__main__":
    sys.exit(main())
