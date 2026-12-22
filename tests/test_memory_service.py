import json
import unittest
from pathlib import Path

from creative import guide
from memory import AgentError, AgentService, visits

CLOCK = "2026-12-20T10:00:00+08:00"


def make_service(**kwargs):
    return AgentService(clock=lambda: CLOCK, **kwargs)


def capture(
    service,
    operation_id,
    base_revision,
    *,
    text="旧书店 B 窗边好看",
    hash_value="h1",
    uri="cache://shot1",
    assets=None,
    owner="u",
    trip="demo",
    source_type=None,
):
    payload = {
        "operationId": operation_id,
        "baseRevision": base_revision,
        "owner": owner,
        "tripId": trip,
        "rawText": text,
        "receivedAt": CLOCK,
    }
    if source_type is not None:
        payload["sourceType"] = source_type
    if assets is not None:
        payload["assets"] = assets
    elif uri is not None:
        payload["assets"] = [
            {"kind": "image", "uri": uri, "hash": hash_value, "sizeBytes": 10}
        ]
    return service.execute("capture", payload)


def reconstruct_episode(
    service,
    operation_id,
    base_revision,
    source_id,
    asset_id,
    *,
    place="湖边书屋",
    hint="visited",
    owner="u",
    trip="demo",
):
    return service.execute(
        "reconstruct",
        {
            "operationId": operation_id,
            "baseRevision": base_revision,
            "owner": owner,
            "tripId": trip,
            "sourceIds": [source_id],
            "proposals": [
                {
                    "place": place,
                    "assetId": asset_id,
                    "statusHint": hint,
                    "claims": [
                        {
                            "field": "place",
                            "value": place,
                            "evidence": [
                                {
                                    "kind": "quote",
                                    "sourceId": source_id,
                                    "snippet": "旧书店 B 窗边好看",
                                }
                            ],
                        },
                        {
                            "field": "activity",
                            "value": "看书",
                            "evidence": [
                                {
                                    "kind": "image",
                                    "sourceId": source_id,
                                    "assetId": asset_id,
                                }
                            ],
                        },
                    ],
                }
            ],
        },
    )


def confirm_episode(
    service,
    operation_id,
    base_revision,
    episode_id,
    *,
    share=True,
    tip="傍晚窗边光线很好",
    private_note="陪朋友去",
    owner="u",
):
    return service.execute(
        "correct",
        {
            "operationId": operation_id,
            "baseRevision": base_revision,
            "owner": owner,
            "targetType": "episode",
            "targetId": episode_id,
            "changes": {
                "status": "visited",
                "share": share,
                "tip": tip,
                "privateNote": private_note,
            },
        },
    )


def seed_visited(service):
    first = capture(service, "op-capture", 0)
    source_id = first["data"]["source"]["sourceId"]
    asset_id = first["data"]["assets"][0]["assetId"]
    second = reconstruct_episode(
        service, "op-reconstruct", 1, source_id, asset_id
    )
    episode_id = second["data"]["episodes"][0]["episodeId"]
    claims = [claim["claimId"] for claim in second["data"]["claims"]]
    evidence = [item["evidenceId"] for item in second["data"]["evidence"]]
    third = confirm_episode(
        service, "op-correct", 2, episode_id
    )
    return {
        "source": source_id,
        "asset": asset_id,
        "episode": episode_id,
        "claims": claims,
        "evidence": evidence,
        "revision": third["revision"],
    }


class CaptureTests(unittest.TestCase):
    def test_capture_creates_source_asset_job_and_is_idempotent(self):
        service = make_service()
        payload = {
            "operationId": "op-1",
            "baseRevision": 0,
            "owner": "u",
            "tripId": "demo",
            "rawText": "旧书店 B 窗边好看",
            "url": "https://example.invalid/note?utm_source=x",
            "assets": [
                {
                    "kind": "image",
                    "uri": "cache://shot1",
                    "hash": "h1",
                    "observedAt": "2026-12-20T09:50:00+08:00",
                    "timeRole": "captured",
                    "sizeBytes": 100,
                }
            ],
        }
        first = service.execute("capture", payload)
        self.assertEqual(first["revision"], 1)
        self.assertEqual(first["data"]["source"]["sourceId"], "source-1")
        self.assertEqual([a["assetId"] for a in first["data"]["assets"]], ["asset-1"])
        self.assertEqual(first["data"]["jobId"], "job-1")
        self.assertTrue(first["data"]["saved"])
        self.assertEqual(first["data"]["source"]["normalizedUrl"],
                         "https://example.invalid/note")
        self.assertEqual(first["data"]["source"]["timeRole"], "unknown")
        self.assertEqual(first["data"]["assets"][0]["timeRole"], "captured")
        # Same operationId returns the stored result and does not write again.
        again = service.execute("capture", payload)
        self.assertEqual(again, first)
        self.assertEqual(service.revision, 1)
        # Same content under a new operationId is folded, not duplicated.
        second_payload = dict(payload)
        second_payload["operationId"] = "op-2"
        second_payload["baseRevision"] = 1
        second = service.execute("capture", second_payload)
        self.assertEqual(second["revision"], 1)
        self.assertTrue(second["data"]["deduped"])
        self.assertIsNone(second["data"]["jobId"])
        self.assertEqual(service.snapshot("demo", owner="u")["assets"], ["asset-1"])

    def test_capture_appends_screenshots_to_existing_source(self):
        service = make_service()
        first = capture(service, "op-a", 0, text="书签", uri=None)
        source_id = first["data"]["source"]["sourceId"]
        # A text-only share gets one traceable text asset.
        self.assertEqual([a["kind"] for a in first["data"]["assets"]], ["text"])
        second = service.execute(
            "capture",
            {
                "operationId": "op-b",
                "baseRevision": 1,
                "owner": "u",
                "sourceId": source_id,
                "assets": [
                    {"kind": "image", "uri": "cache://shot1", "hash": "h1"},
                    {"kind": "image", "uri": "cache://shot2", "hash": "h2"},
                ],
            },
        )
        self.assertEqual(second["revision"], 2)
        self.assertEqual(second["data"]["source"]["sourceId"], source_id)
        self.assertEqual(second["data"]["source"]["assetIds"],
                         ["asset-1", "asset-2", "asset-3"])
        self.assertEqual(
            [a["assetId"] for a in second["data"]["assets"]],
            ["asset-1", "asset-2", "asset-3"],
        )
        self.assertIsNotNone(second["data"]["jobId"])

    def test_invalid_asset_is_reported_without_claiming_saved(self):
        service = make_service()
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
        self.assertFalse(result["data"]["saved"])
        self.assertEqual(result["data"]["assets"], [])
        self.assertEqual(result["data"]["invalid"][0]["reason"], "missing")
        self.assertIsNone(result["data"]["jobId"])
        self.assertIn("retry_import", result["nextActions"])

    def test_storage_full_is_atomic(self):
        service = make_service(storage_limit_bytes=5)
        with self.assertRaises(AgentError) as raised:
            capture(service, "op-1", 0)
        self.assertEqual(raised.exception.code, "STORAGE_FULL")
        self.assertEqual(service.revision, 0)
        self.assertEqual(service.snapshot("demo", owner="u")["assets"], [])

    def test_operation_id_reuse_and_base_revision_are_checked(self):
        service = make_service()
        capture(service, "op-1", 0)
        with self.assertRaises(AgentError) as raised:
            capture(service, "op-1", 1, text="另一句话")
        self.assertEqual(raised.exception.code, "OPERATION_ID_REUSED")
        with self.assertRaises(AgentError) as raised:
            capture(service, "op-2", 0, text="另一句话")
        self.assertEqual(raised.exception.code, "REVISION_CONFLICT")
        with self.assertRaises(AgentError) as raised:
            service.execute("capture", {"baseRevision": 1})
        self.assertEqual(raised.exception.code, "INVALID_REQUEST")
        with self.assertRaises(AgentError) as raised:
            service.execute("capture", {"operationId": "op-3"})
        self.assertEqual(raised.exception.code, "INVALID_REQUEST")


class ReconstructTests(unittest.TestCase):
    def test_photo_visit_hint_is_downgraded_to_candidate(self):
        service = make_service()
        first = capture(service, "op-1", 0)
        source_id = first["data"]["source"]["sourceId"]
        asset_id = first["data"]["assets"][0]["assetId"]
        result = reconstruct_episode(
            service, "op-2", 1, source_id, asset_id, hint="visited"
        )
        episode = result["data"]["episodes"][0]
        self.assertEqual(episode["status"], "candidate")
        self.assertFalse(episode["share"])
        self.assertTrue(any(item["field"] == "status" for item in result["unknowns"]))
        self.assertEqual(result["revision"], 2)

    def test_reservation_is_planned_not_visited(self):
        service = make_service()
        first = capture(
            service,
            "op-1",
            0,
            text="展览预约成功 12月21日 14:00 入场",
            uri=None,
            assets=[
                {
                    "kind": "text",
                    "text": "展览预约成功 12月21日 14:00 入场",
                    "hash": "t1",
                }
            ],
        )
        source_id = first["data"]["source"]["sourceId"]
        asset_id = first["data"]["assets"][0]["assetId"]
        result = service.execute(
            "reconstruct",
            {
                "operationId": "op-2",
                "baseRevision": 1,
                "owner": "u",
                "tripId": "demo",
                "sourceIds": [source_id],
                "proposals": [
                    {
                        "place": "展览馆",
                        "assetId": asset_id,
                        "statusHint": "visited",
                        "claims": [
                            {
                                "field": "booking",
                                "value": "12月21日 14:00",
                                "evidence": [
                                    {
                                        "kind": "order",
                                        "sourceId": source_id,
                                        "assetId": asset_id,
                                        "snippet": "预约成功 14:00 入场",
                                    }
                                ],
                            },
                            {
                                "field": "place",
                                "value": "展览馆",
                                "evidence": [
                                    {
                                        "kind": "ocr",
                                        "sourceId": source_id,
                                        "assetId": asset_id,
                                        "snippet": "展览馆",
                                        "locator": {"page": 1, "box": [0, 0, 1, 0.2]},
                                    }
                                ],
                            },
                        ],
                    }
                ],
            },
        )
        self.assertEqual(result["data"]["episodes"][0]["status"], "planned")
        self.assertNotIn("visited", [e["status"] for e in result["data"]["episodes"]])

    def test_cancel_message_is_cancelled(self):
        service = make_service()
        first = capture(
            service,
            "op-1",
            0,
            text="展览预约已取消，不去了",
            uri=None,
            assets=[
                {"kind": "text", "text": "展览预约已取消", "hash": "t1"}
            ],
        )
        source_id = first["data"]["source"]["sourceId"]
        asset_id = first["data"]["assets"][0]["assetId"]
        result = service.execute(
            "reconstruct",
            {
                "operationId": "op-2",
                "baseRevision": 1,
                "owner": "u",
                "tripId": "demo",
                "sourceIds": [source_id],
                "proposals": [
                    {
                        "place": "展览馆",
                        "assetId": asset_id,
                        "statusHint": "cancelled",
                        "claims": [
                            {
                                "field": "booking",
                                "value": "已取消",
                                "evidence": [
                                    {
                                        "kind": "quote",
                                        "sourceId": source_id,
                                        "snippet": "展览预约已取消",
                                    }
                                ],
                            }
                        ],
                    }
                ],
            },
        )
        self.assertEqual(result["data"]["episodes"][0]["status"], "cancelled")

    def test_visited_hint_without_media_is_unknown(self):
        service = make_service()
        first = capture(service, "op-1", 0, text="湖边长椅很安静", uri=None)
        source_id = first["data"]["source"]["sourceId"]
        asset_id = first["data"]["assets"][0]["assetId"]
        result = service.execute(
            "reconstruct",
            {
                "operationId": "op-2",
                "baseRevision": 1,
                "owner": "u",
                "tripId": "demo",
                "sourceIds": [source_id],
                "proposals": [
                    {
                        "place": "湖边长椅",
                        "assetId": asset_id,
                        "statusHint": "visited",
                        "claims": [
                            {
                                "field": "place",
                                "value": "湖边长椅",
                                "evidence": [
                                    {
                                        "kind": "quote",
                                        "sourceId": source_id,
                                        "snippet": "湖边长椅很安静",
                                    }
                                ],
                            }
                        ],
                    }
                ],
            },
        )
        self.assertEqual(result["data"]["episodes"][0]["status"], "unknown")

    def test_foreign_source_is_rejected_atomically(self):
        service = make_service()
        first = capture(service, "op-1", 0)
        source_id = first["data"]["source"]["sourceId"]
        asset_id = first["data"]["assets"][0]["assetId"]
        with self.assertRaises(AgentError) as raised:
            service.execute(
                "reconstruct",
                {
                    "operationId": "op-2",
                    "baseRevision": 1,
                    "owner": "u",
                    "tripId": "demo",
                    "sourceIds": [source_id],
                    "proposals": [
                        {
                            "place": "湖边书屋",
                            "assetId": asset_id,
                            "claims": [
                                {
                                    "field": "place",
                                    "value": "湖边书屋",
                                    "evidence": [
                                        {
                                            "kind": "quote",
                                            "sourceId": "source-999",
                                            "snippet": "不是本次输入",
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                },
            )
        self.assertEqual(raised.exception.code, "SOURCE_NOT_IN_INPUT")
        self.assertEqual(service.revision, 1)
        self.assertEqual(service.snapshot("demo", owner="u")["episodes"], [])

    def test_claim_requires_evidence_and_supported_fact(self):
        service = make_service()
        first = capture(service, "op-1", 0)
        source_id = first["data"]["source"]["sourceId"]
        asset_id = first["data"]["assets"][0]["assetId"]
        with self.assertRaises(AgentError) as raised:
            reconstruct_episode_with_claim(
                service, "op-2", 1, source_id, asset_id,
                {"field": "feeling", "value": "很开心", "evidence": [
                    {"kind": "image", "assetId": asset_id}
                ]}
            )
        self.assertEqual(raised.exception.code, "UNSUPPORTED_FACT")
        with self.assertRaises(AgentError) as raised:
            reconstruct_episode_with_claim(
                service, "op-2", 1, source_id, asset_id,
                {"field": "place", "value": "湖边书屋", "evidence": []}
            )
        self.assertEqual(raised.exception.code, "MISSING_EVIDENCE")
        self.assertEqual(service.revision, 1)

    def test_duplicate_photo_is_folded(self):
        service = make_service()
        first = capture(service, "op-1", 0)
        source_id = first["data"]["source"]["sourceId"]
        asset_id = first["data"]["assets"][0]["assetId"]
        proposal = {
            "place": "湖边书屋",
            "assetId": asset_id,
            "statusHint": "candidate",
            "claims": [
                {
                    "field": "place",
                    "value": "湖边书屋",
                    "evidence": [
                        {"kind": "quote", "sourceId": source_id, "snippet": "窗边"}
                    ],
                }
            ],
        }
        result = service.execute(
            "reconstruct",
            {
                "operationId": "op-2",
                "baseRevision": 1,
                "owner": "u",
                "tripId": "demo",
                "sourceIds": [source_id],
                "proposals": [proposal, dict(proposal)],
            },
        )
        self.assertEqual(len(result["data"]["episodes"]), 1)
        self.assertEqual(len(result["data"]["duplicates"]), 1)
        self.assertEqual(result["data"]["duplicates"][0]["duplicateOf"], "episode-1")

    def test_conflicting_stances_are_kept_as_conflict(self):
        service = make_service()
        first = capture(service, "op-1", 0)
        source_id = first["data"]["source"]["sourceId"]
        asset_id = first["data"]["assets"][0]["assetId"]
        result = service.execute(
            "reconstruct",
            {
                "operationId": "op-2",
                "baseRevision": 1,
                "owner": "u",
                "tripId": "demo",
                "sourceIds": [source_id],
                "proposals": [
                    {
                        "place": "湖边书屋",
                        "assetId": asset_id,
                        "claims": [
                            {
                                "field": "place",
                                "value": "湖边书屋",
                                "evidence": [
                                    {
                                        "kind": "quote",
                                        "sourceId": source_id,
                                        "snippet": "在湖边书屋",
                                        "stance": "supports",
                                    },
                                    {
                                        "kind": "quote",
                                        "sourceId": source_id,
                                        "snippet": "不在湖边书屋",
                                        "stance": "refutes",
                                    },
                                ],
                            }
                        ],
                    }
                ],
            },
        )
        self.assertEqual(result["data"]["claims"][0]["status"], "conflict")
        self.assertEqual(len(result["data"]["conflicts"]), 1)

    def test_invalid_time_is_rejected(self):
        service = make_service()
        first = capture(service, "op-1", 0)
        source_id = first["data"]["source"]["sourceId"]
        asset_id = first["data"]["assets"][0]["assetId"]
        with self.assertRaises(AgentError) as raised:
            service.execute(
                "reconstruct",
                {
                    "operationId": "op-2",
                    "baseRevision": 1,
                    "owner": "u",
                    "tripId": "demo",
                    "sourceIds": [source_id],
                    "proposals": [
                        {
                            "place": "湖边书屋",
                            "assetId": asset_id,
                            "startAt": "明天下午",
                            "claims": [
                                {
                                    "field": "place",
                                    "value": "湖边书屋",
                                    "evidence": [
                                        {"kind": "quote", "sourceId": source_id,
                                         "snippet": "窗边"}
                                    ],
                                }
                            ],
                        }
                    ],
                },
            )
        self.assertEqual(raised.exception.code, "INVALID_TIME")
        self.assertEqual(service.revision, 1)

    def test_intent_is_created_with_source_and_evidence(self):
        service = make_service()
        first = capture(service, "op-1", 0, text="想找个有窗边光的地方看书", uri=None)
        source_id = first["data"]["source"]["sourceId"]
        result = service.execute(
            "reconstruct",
            {
                "operationId": "op-2",
                "baseRevision": 1,
                "owner": "u",
                "tripId": "demo",
                "sourceIds": [source_id],
                "proposals": [],
                "intents": [
                    {
                        "statement": "想找个有窗边光的地方看书",
                        "sourceIds": [source_id],
                        "conditions": ["窗边光"],
                        "purpose": "photography",
                        "scope": "this_trip",
                    }
                ],
            },
        )
        intent = result["data"]["intents"][0]
        self.assertEqual(intent["status"], "open")
        self.assertEqual(intent["intentId"], "intent-1")
        self.assertEqual(intent["sourceIds"], [source_id])
        self.assertEqual(service.revision, 2)
        self.assertEqual(service.get("intents", "intent-1", owner="u")["conditions"],
                         ["窗边光"])


def reconstruct_episode_with_claim(
    service, operation_id, base_revision, source_id, asset_id, claim
):
    return service.execute(
        "reconstruct",
        {
            "operationId": operation_id,
            "baseRevision": base_revision,
            "owner": "u",
            "tripId": "demo",
            "sourceIds": [source_id],
            "proposals": [
                {
                    "place": "湖边书屋",
                    "assetId": asset_id,
                    "claims": [claim],
                }
            ],
        },
    )


class CorrectUndoTests(unittest.TestCase):
    def test_correct_confirms_visit_and_marks_work_for_review(self):
        service = make_service()
        ids = seed_visited(service)
        work_result = service.execute(
            "compose",
            {
                "operationId": "op-work",
                "baseRevision": 3,
                "owner": "u",
                "tripId": "demo",
                "audience": "private",
            },
        )
        work_id = work_result["data"]["work"]["workId"]
        corrected = service.execute(
            "correct",
            {
                "operationId": "op-c2",
                "baseRevision": 4,
                "owner": "u",
                "targetType": "episode",
                "targetId": ids["episode"],
                "changes": {"tip": "窗边光线很好"},
            },
        )
        self.assertEqual(corrected["revision"], 5)
        self.assertIn(work_id, corrected["data"]["affected"]["works"])
        self.assertIn("review_works", corrected["nextActions"])
        work = service.get("works", work_id, owner="u")
        self.assertTrue(work["needsReview"])
        self.assertEqual(work["reviewReason"], f"episode {ids['episode']} corrected")

    def test_claim_denial_disables_dependent_hypothesis(self):
        service = make_service()
        ids = seed_visited(service)
        learned = service.execute(
            "learn",
            {
                "operationId": "op-learn",
                "baseRevision": 3,
                "owner": "u",
                "statement": "喜欢窗边的光",
                "sourceIds": [ids["source"]],
                "basisClaimIds": [ids["claims"][0]],
                "evidenceIds": [ids["evidence"][0]],
                "explicit": True,
                "confirmed": True,
                "useScope": "photo_suggestion",
                "scope": "this_trip",
            },
        )
        hypothesis_id = learned["data"]["hypothesis"]["hypothesisId"]
        self.assertEqual(learned["data"]["hypothesis"]["status"], "enabled")
        corrected = service.execute(
            "correct",
            {
                "operationId": "op-c2",
                "baseRevision": 4,
                "owner": "u",
                "targetType": "claim",
                "targetId": ids["claims"][0],
                "changes": {"status": "denied"},
            },
        )
        self.assertIn(hypothesis_id, corrected["data"]["affected"]["hypotheses"])
        self.assertIn("recompute_suggestions", corrected["nextActions"])
        hypothesis = service.get("hypotheses", hypothesis_id, owner="u")
        self.assertEqual(hypothesis["status"], "disabled")
        self.assertFalse(hypothesis["confirmed"])
        self.assertEqual(
            service.get("claims", ids["claims"][0], owner="u")["status"], "denied"
        )
        # Evidence is preserved for audit; only the inference is disabled.
        self.assertEqual(
            service.get("evidence", ids["evidence"][0], owner="u")["evidenceId"],
            ids["evidence"][0],
        )

    def test_share_requires_visit_and_status_change_revokes_share(self):
        service = make_service()
        ids = seed_visited(service)
        service.execute(
            "compose",
            {
                "operationId": "op-work",
                "baseRevision": 3,
                "owner": "u",
                "tripId": "demo",
                "audience": "public",
            },
        )
        corrected = service.execute(
            "correct",
            {
                "operationId": "op-c2",
                "baseRevision": 4,
                "owner": "u",
                "targetType": "episode",
                "targetId": ids["episode"],
                "changes": {"status": "planned"},
            },
        )
        episode = service.get("episodes", ids["episode"], owner="u")
        self.assertEqual(episode["status"], "planned")
        self.assertFalse(episode["share"])
        work = service.get("works", "work-1", owner="u")
        self.assertTrue(work["blocked"])
        self.assertTrue(work["needsReview"])

        other = make_service()
        other_ids = seed_visited(other)
        with self.assertRaises(AgentError) as raised:
            other.execute(
                "correct",
                {
                    "operationId": "op-c2",
                    "baseRevision": 3,
                    "owner": "u",
                    "targetType": "episode",
                    "targetId": other_ids["episode"],
                    "changes": {"status": "planned", "share": True},
                },
            )
        self.assertEqual(raised.exception.code, "SHARE_REQUIRES_VISIT")
        self.assertEqual(other.revision, 3)

    def test_stale_async_result_is_discarded(self):
        service = make_service()
        first = capture(service, "op-1", 0)
        job_id = first["data"]["jobId"]
        source_id = first["data"]["source"]["sourceId"]
        asset_id = first["data"]["assets"][0]["assetId"]
        # A newer user action bumps the version before the model answers.
        capture(
            service,
            "op-2",
            1,
            text="新的一条",
            uri="cache://other",
            hash_value="h2",
        )
        applied = service.apply_async_result(
            {
                "operationId": "op-async",
                "baseRevision": 2,
                "owner": "u",
                "jobId": job_id,
                "proposals": [
                    {
                        "place": "湖边书屋",
                        "assetId": asset_id,
                        "claims": [
                            {
                                "field": "place",
                                "value": "湖边书屋",
                                "evidence": [
                                    {"kind": "quote", "sourceId": source_id,
                                     "snippet": "旧书店"}
                                ],
                            }
                        ],
                    }
                ],
            },
        )
        self.assertFalse(applied["data"]["accepted"])
        self.assertEqual(applied["data"]["reason"], "stale")
        self.assertEqual(service.revision, 2)
        self.assertEqual(service.get("jobs", job_id, owner="u")["status"], "discarded")
        self.assertEqual(service.snapshot("demo", owner="u")["episodes"], [])

    def test_current_async_result_is_applied(self):
        service = make_service()
        first = capture(service, "op-1", 0)
        job_id = first["data"]["jobId"]
        source_id = first["data"]["source"]["sourceId"]
        asset_id = first["data"]["assets"][0]["assetId"]
        applied = service.apply_async_result(
            {
                "operationId": "op-async",
                "baseRevision": 1,
                "owner": "u",
                "jobId": job_id,
                "proposals": [
                    {
                        "place": "湖边书屋",
                        "assetId": asset_id,
                        "statusHint": "candidate",
                        "claims": [
                            {
                                "field": "place",
                                "value": "湖边书屋",
                                "evidence": [
                                    {"kind": "quote", "sourceId": source_id,
                                     "snippet": "旧书店"}
                                ],
                            }
                        ],
                    }
                ],
            },
        )
        self.assertTrue(applied["data"]["accepted"])
        self.assertEqual(applied["revision"], 2)
        self.assertEqual(service.get("jobs", job_id, owner="u")["status"], "done")
        self.assertEqual(
            service.snapshot("demo", owner="u")["episodes"][0]["status"], "candidate"
        )

    def test_undo_restores_previous_version_and_keeps_new_capture(self):
        service = make_service()
        ids = seed_visited(service)
        capture(
            service,
            "op-new",
            3,
            text="后来新收的素材",
            uri="cache://new",
            hash_value="h9",
        )
        self.assertEqual(service.revision, 4)
        undone = service.execute(
            "undo",
            {
                "operationId": "op-undo",
                "baseRevision": 4,
                "owner": "u",
                "targetOperationId": "op-correct",
            },
        )
        self.assertEqual(undone["revision"], 5)
        episode = service.get("episodes", ids["episode"], owner="u")
        self.assertEqual(episode["status"], "candidate")
        self.assertFalse(episode["share"])
        # The later capture is not part of the undone operation and survives.
        snapshot = service.snapshot("demo", owner="u")
        self.assertIn("asset-2", snapshot["assets"])
        self.assertEqual(len(snapshot["episodes"]), 1)

    def test_undo_refuses_to_overwrite_newer_correction(self):
        service = make_service()
        ids = seed_visited(service)
        service.execute(
            "correct",
            {
                "operationId": "op-tip-a",
                "baseRevision": 3,
                "owner": "u",
                "targetType": "episode",
                "targetId": ids["episode"],
                "changes": {"tip": "第一次"},
            },
        )
        service.execute(
            "correct",
            {
                "operationId": "op-tip-b",
                "baseRevision": 4,
                "owner": "u",
                "targetType": "episode",
                "targetId": ids["episode"],
                "changes": {"tip": "第二次"},
            },
        )
        with self.assertRaises(AgentError) as raised:
            service.execute(
                "undo",
                {
                    "operationId": "op-undo",
                    "baseRevision": 5,
                    "owner": "u",
                    "targetOperationId": "op-tip-a",
                },
            )
        self.assertEqual(raised.exception.code, "UNDO_CONFLICT")
        self.assertEqual(service.revision, 5)
        self.assertEqual(
            service.get("episodes", ids["episode"], owner="u")["tip"], "第二次"
        )

    def test_undo_capture_removes_source_asset_and_job(self):
        service = make_service()
        first = capture(service, "op-1", 0)
        source_id = first["data"]["source"]["sourceId"]
        job_id = first["data"]["jobId"]
        service.execute(
            "undo",
            {
                "operationId": "op-undo",
                "baseRevision": 1,
                "owner": "u",
                "targetOperationId": "op-1",
            },
        )
        self.assertEqual(service.revision, 2)
        self.assertEqual(service.snapshot("demo", owner="u")["assets"], [])
        with self.assertRaises(AgentError):
            service.get("sources", source_id, owner="u")
        with self.assertRaises(AgentError):
            service.get("jobs", job_id, owner="u")


class LearnForgetTests(unittest.TestCase):
    def test_implicit_learning_is_candidate_and_explicit_confirmation_enables(self):
        service = make_service()
        first = capture(service, "op-1", 0, text="喜欢窗边的光", uri=None)
        source_id = first["data"]["source"]["sourceId"]
        implicit = service.execute(
            "learn",
            {
                "operationId": "op-2",
                "baseRevision": 1,
                "owner": "u",
                "statement": "喜欢窗边的光",
                "sourceIds": [source_id],
                "useScope": "photo_suggestion",
            },
        )
        self.assertEqual(implicit["data"]["hypothesis"]["status"], "candidate")
        self.assertFalse(implicit["data"]["hypothesis"]["confirmed"])
        self.assertTrue(implicit["unknowns"])
        explicit = service.execute(
            "learn",
            {
                "operationId": "op-3",
                "baseRevision": 2,
                "owner": "u",
                "statement": "以后拍照优先窗边光",
                "sourceIds": [source_id],
                "explicit": True,
                "confirmed": True,
                "useScope": "photo_suggestion",
                "scope": "global",
            },
        )
        hypothesis = explicit["data"]["hypothesis"]
        self.assertEqual(hypothesis["status"], "enabled")
        self.assertTrue(hypothesis["confirmed"])

    def test_learn_requires_basis(self):
        service = make_service()
        with self.assertRaises(AgentError) as raised:
            service.execute(
                "learn",
                {
                    "operationId": "op-1",
                    "baseRevision": 0,
                    "owner": "u",
                    "statement": "喜欢窗边",
                },
            )
        self.assertEqual(raised.exception.code, "MISSING_BASIS")
        self.assertEqual(service.revision, 0)

    def test_forget_hypothesis_denies_and_blocks_implicit_relearn(self):
        service = make_service()
        first = capture(service, "op-1", 0, text="喜欢窗边的光", uri=None)
        source_id = first["data"]["source"]["sourceId"]
        learned = service.execute(
            "learn",
            {
                "operationId": "op-2",
                "baseRevision": 1,
                "owner": "u",
                "statement": "喜欢窗边的光",
                "sourceIds": [source_id],
                "explicit": True,
                "confirmed": True,
            },
        )
        hypothesis_id = learned["data"]["hypothesis"]["hypothesisId"]
        forgotten = service.execute(
            "forget",
            {
                "operationId": "op-3",
                "baseRevision": 2,
                "owner": "u",
                "targetType": "hypothesis",
                "targetId": hypothesis_id,
            },
        )
        self.assertEqual(forgotten["revision"], 3)
        self.assertEqual(
            service.get("hypotheses", hypothesis_id, owner="u")["status"], "denied"
        )
        relearn = service.execute(
            "learn",
            {
                "operationId": "op-4",
                "baseRevision": 3,
                "owner": "u",
                "statement": "喜欢窗边的光",
                "sourceIds": [source_id],
            },
        )
        self.assertEqual(relearn["revision"], 3)
        self.assertTrue(relearn["data"]["deduped"])
        self.assertEqual(relearn["data"]["hypothesis"]["status"], "denied")
        purged = service.execute(
            "forget",
            {
                "operationId": "op-5",
                "baseRevision": 3,
                "owner": "u",
                "targetType": "hypothesis",
                "targetId": hypothesis_id,
                "purge": True,
            },
        )
        self.assertEqual(purged["revision"], 4)
        with self.assertRaises(AgentError):
            service.get("hypotheses", hypothesis_id, owner="u")

    def test_forget_source_cascades_and_cancels_job(self):
        service = make_service()
        ids = seed_visited(service)
        learned = service.execute(
            "learn",
            {
                "operationId": "op-learn",
                "baseRevision": 3,
                "owner": "u",
                "statement": "喜欢窗边的光",
                "sourceIds": [ids["source"]],
                "basisClaimIds": [ids["claims"][0]],
                "evidenceIds": [ids["evidence"][0]],
                "explicit": True,
                "confirmed": True,
            },
        )
        hypothesis_id = learned["data"]["hypothesis"]["hypothesisId"]
        service.execute(
            "compose",
            {
                "operationId": "op-work",
                "baseRevision": 4,
                "owner": "u",
                "tripId": "demo",
                "audience": "private",
            },
        )
        forgotten = service.execute(
            "forget",
            {
                "operationId": "op-forget",
                "baseRevision": 5,
                "owner": "u",
                "targetType": "source",
                "targetId": ids["source"],
            },
        )
        self.assertEqual(forgotten["revision"], 6)
        self.assertEqual(
            service.get("sources", ids["source"], owner="u")["status"], "deleted"
        )
        self.assertEqual(
            service.get("assets", ids["asset"], owner="u")["status"], "deleted"
        )
        for evidence_id in ids["evidence"]:
            with self.assertRaises(AgentError):
                service.get("evidence", evidence_id, owner="u")
        for claim_id in ids["claims"]:
            claim = service.get("claims", claim_id, owner="u")
            self.assertEqual(claim["status"], "denied")
            self.assertEqual(claim["evidenceIds"], [])
        self.assertEqual(
            service.get("hypotheses", hypothesis_id, owner="u")["status"], "disabled"
        )
        work = service.get("works", "work-1", owner="u")
        self.assertTrue(work["needsReview"])
        self.assertEqual(
            service.get("jobs", "job-1", owner="u")["status"], "cancelled"
        )
        self.assertIn("已导出的独立文件无法远程收回", forgotten["data"]["notes"])
        self.assertEqual(forgotten["data"]["cancelledJobs"], ["job-1"])
        # The shared snapshot still works for other modules.
        snapshot = service.snapshot("demo", owner="u")
        episodes = visits(snapshot)
        self.assertEqual(guide(episodes),
                         [{"place": "湖边书屋", "tip": "傍晚窗边光线很好"}])


    def test_forget_asset_cancels_job_and_keeps_other_evidence(self):
        service = make_service()
        ids = seed_visited(service)
        forgotten = service.execute(
            "forget",
            {
                "operationId": "op-forget",
                "baseRevision": 3,
                "owner": "u",
                "targetType": "asset",
                "targetId": ids["asset"],
            },
        )
        self.assertEqual(forgotten["revision"], 4)
        self.assertEqual(
            service.get("assets", ids["asset"], owner="u")["status"], "deleted"
        )
        self.assertEqual(
            service.get("jobs", "job-1", owner="u")["status"], "cancelled"
        )
        # The place claim was backed by a quote (not the asset) and survives.
        self.assertEqual(
            service.get("claims", ids["claims"][0], owner="u")["status"], "candidate"
        )
        # The activity claim loses its only image evidence.
        self.assertEqual(
            service.get("claims", ids["claims"][1], owner="u")["status"], "denied"
        )
        self.assertEqual(
            service.get("evidence", ids["evidence"][0], owner="u")["evidenceId"],
            ids["evidence"][0],
        )


class PlanTests(unittest.TestCase):
    def test_suggest_returns_unknown_route_and_does_not_write(self):
        service = make_service()
        first = capture(service, "op-1", 0)
        source_id = first["data"]["source"]["sourceId"]
        payload = {
            "operationId": "op-suggest",
            "baseRevision": 1,
            "owner": "u",
            "tripId": "demo",
            "candidates": [
                {"candidateId": "c1", "place": "湖边书屋",
                 "sourceIds": [source_id]},
                {"candidateId": "c2", "place": "桥头茶室"},
            ],
            "locks": ["c1"],
        }
        result = service.execute("suggest", payload)
        self.assertEqual(result["revision"], 1)
        proposal = result["data"]["proposal"]
        self.assertEqual(proposal["route"]["status"], "unknown")
        self.assertEqual([s["candidateId"] for s in proposal["stops"]], ["c1", "c2"])
        self.assertTrue(proposal["stops"][0]["locked"])
        self.assertEqual(proposal["stops"][0]["basis"]["status"], "known")
        self.assertEqual(proposal["stops"][1]["basis"]["status"], "unknown")
        reasons = {item.get("reason") for item in result["unknowns"]}
        self.assertTrue(any("未接入" in (reason or "") for reason in reasons))
        self.assertEqual(service.execute("suggest", payload), result)
        self.assertEqual(service.revision, 1)

    def test_revise_respects_locks_and_does_not_adopt_into_trip(self):
        service = make_service()
        first = capture(service, "op-1", 0)
        source_id = first["data"]["source"]["sourceId"]
        proposal = service.execute(
            "suggest",
            {
                "operationId": "op-suggest",
                "baseRevision": 1,
                "owner": "u",
                "tripId": "demo",
                "candidates": [
                    {"candidateId": "c1", "place": "湖边书屋",
                     "sourceIds": [source_id]},
                    {"candidateId": "c2", "place": "桥头茶室"},
                ],
                "locks": ["c1"],
            },
        )["data"]["proposalId"]
        with self.assertRaises(AgentError) as raised:
            service.execute(
                "revisePlan",
                {
                    "operationId": "op-r1",
                    "baseRevision": 1,
                    "owner": "u",
                    "proposalId": proposal,
                    "changes": [{"op": "remove", "candidateId": "c1"}],
                },
            )
        self.assertEqual(raised.exception.code, "LOCKED_STOP")
        revised = service.execute(
            "revisePlan",
            {
                "operationId": "op-r2",
                "baseRevision": 1,
                "owner": "u",
                "proposalId": proposal,
                "changes": [
                    {"op": "move", "candidateId": "c2", "before": "c1"},
                    {"op": "add", "candidate": {"candidateId": "c3",
                                                "place": "运河步道"}},
                ],
                "adopt": True,
            },
        )
        self.assertEqual(revised["revision"], 1)
        stops = revised["data"]["proposal"]["stops"]
        self.assertEqual([s["candidateId"] for s in stops], ["c2", "c1", "c3"])
        self.assertFalse(revised["data"]["adopted"])
        self.assertTrue(any(item.get("field") == "plan" for item in revised["unknowns"]))
        self.assertIn("apply_plan_in_trip_store", revised["nextActions"])


class ComposeTests(unittest.TestCase):
    def test_compose_filters_non_visited_and_unshared_and_private_notes(self):
        service = make_service()
        ids1 = seed_visited(service)
        second_capture = capture(
            service,
            "op-cap2",
            3,
            text="另一家店",
            uri="cache://shot2",
            hash_value="h2",
        )
        source2 = second_capture["data"]["source"]["sourceId"]
        asset2 = second_capture["data"]["assets"][0]["assetId"]
        second = reconstruct_episode(service, "op-rec2", 4, source2, asset2,
                                     place="桥头茶室")
        episode2 = second["data"]["episodes"][0]["episodeId"]
        confirm_episode(service, "op-c2", 5, episode2, share=False,
                        tip="只给自己看的建议", private_note="私密手记二")
        friends = service.execute(
            "compose",
            {
                "operationId": "op-friends",
                "baseRevision": 6,
                "owner": "u",
                "tripId": "demo",
                "audience": "friends",
                "format": "zine",
            },
        )
        work = friends["data"]["work"]
        self.assertNotIn('"assetId"', json.dumps(work["pages"]))
        page_episodes = [eid for page in work["pages"] for eid in page["episodeIds"]]
        self.assertEqual(page_episodes, [ids1["episode"]])
        serialized = json.dumps(work, ensure_ascii=False)
        self.assertNotIn("陪朋友去", serialized)
        self.assertNotIn("私密手记二", serialized)
        self.assertNotIn("桥头茶室", serialized)
        self.assertNotIn("只给自己看的建议", serialized)
        self.assertIn("傍晚窗边光线很好", serialized)
        private = service.execute(
            "compose",
            {
                "operationId": "op-private",
                "baseRevision": 7,
                "owner": "u",
                "tripId": "demo",
                "audience": "private",
                "format": "zine",
            },
        )
        private_work = private["data"]["work"]
        self.assertIn('"assetId"', json.dumps(private_work["pages"]))
        private_text = json.dumps(private_work, ensure_ascii=False)
        self.assertIn("陪朋友去", private_text)
        self.assertIn("私密手记二", private_text)
        self.assertEqual(
            [eid for page in private_work["pages"] for eid in page["episodeIds"]],
            [ids1["episode"], episode2],
        )

    def test_compose_requires_confirmed_visit(self):
        service = make_service()
        first = capture(service, "op-1", 0)
        source_id = first["data"]["source"]["sourceId"]
        asset_id = first["data"]["assets"][0]["assetId"]
        reconstruct_episode(service, "op-2", 1, source_id, asset_id)
        with self.assertRaises(AgentError) as raised:
            service.execute(
                "compose",
                {
                    "operationId": "op-3",
                    "baseRevision": 2,
                    "owner": "u",
                    "tripId": "demo",
                    "audience": "private",
                },
            )
        self.assertEqual(raised.exception.code, "NO_CONFIRMED_CONTENT")
        self.assertEqual(service.revision, 2)

    def test_compose_export_is_not_reported_as_success(self):
        service = make_service()
        seed_visited(service)
        result = service.execute(
            "compose",
            {
                "operationId": "op-work",
                "baseRevision": 3,
                "owner": "u",
                "tripId": "demo",
                "audience": "private",
                "export": True,
            },
        )
        self.assertEqual(result["revision"], 4)
        export = result["data"]["export"]
        self.assertEqual(export["status"], "not_connected")
        self.assertIsNone(export["file"])
        self.assertEqual(result["data"]["work"]["status"], "draft")


class ContractTests(unittest.TestCase):
    def test_snapshot_works_with_existing_consumers(self):
        service = make_service()
        ids = seed_visited(service)
        snapshot = service.snapshot("demo", owner="u")
        self.assertEqual(snapshot["version"], 1)
        self.assertEqual(snapshot["assets"], ["asset-1"])
        self.assertNotIn("privateNote", snapshot["episodes"][0])
        self.assertEqual(
            guide(visits(snapshot)),
            [{"place": "湖边书屋", "tip": "傍晚窗边光线很好"}],
        )
        owner_view = service.snapshot("demo", owner="u", include_private=True)
        self.assertEqual(owner_view["episodes"][0]["privateNote"], "陪朋友去")
        self.assertEqual(owner_view["episodes"][0]["episodeId"], ids["episode"])

    def test_fixture_replays_to_expected_interface_result(self):
        service = make_service()
        path = Path(__file__).resolve().parents[1] / "test-fixtures" / "agent-week1.json"
        fixture = json.loads(path.read_text(encoding="utf-8"))
        results = []
        for step in fixture["commands"]:
            results.append(service.execute(step["command"], step["payload"]))
        self.assertEqual([item["revision"] for item in results], [1, 2, 3, 4, 5])
        self.assertEqual(
            service.snapshot("demo", owner="u-demo")["episodes"][0]["status"], "visited"
        )
        self.assertEqual(
            service.get("hypotheses", "hypothesis-1", owner="u-demo")["status"],
            "enabled",
        )
        work = service.get("works", "work-1", owner="u-demo")
        self.assertTrue(work["pages"])
        serialized = json.dumps(work, ensure_ascii=False)
        self.assertIn("傍晚窗边光线很好", serialized)
        self.assertNotIn("陪朋友去", serialized)
        self.assertEqual(results[-1]["data"]["export"]["status"], "not_connected")
        self.assertEqual(
            guide(visits(service.snapshot("demo", owner="u-demo"))),
            [{"place": "湖边书屋", "tip": "傍晚窗边光线很好"}],
        )


class BoundaryTests(unittest.TestCase):
    def test_concurrent_retry(self):
        from concurrent.futures import ThreadPoolExecutor
        service = make_service()
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: capture(service, "retry", 0), range(16)))
        self.assertTrue(all(item == results[0] for item in results))
        self.assertEqual(service.revision, 1)

    def test_public_zine_deduplicates_and_excludes_evidence(self):
        service = make_service()
        episode = seed_visited(service)["episode"]
        work = service.execute("compose", {
            "operationId": "public", "baseRevision": service.revision,
            "owner": "u", "tripId": "demo", "audience": "public",
            "format": "zine", "episodeIds": [episode, episode]
        })["data"]["work"]
        self.assertEqual(len(work["pages"]), 1)
        self.assertNotIn('"assetId"', json.dumps(work["pages"]))


if __name__ == "__main__":
    unittest.main()
