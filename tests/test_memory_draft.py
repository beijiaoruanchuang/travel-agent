import unittest

from creative import guide
from memory import AgentError, AgentService, visits

CLOCK = "2026-12-20T10:00:00+08:00"


def make_service():
    return AgentService(clock=lambda: CLOCK)


def capture_text(service, operation_id, base_revision, text, *, source_type="text"):
    return service.execute(
        "capture",
        {
            "operationId": operation_id,
            "baseRevision": base_revision,
            "owner": "u",
            "tripId": "demo",
            "sourceType": source_type,
            "rawText": text,
        },
    )


def capture_image(service, operation_id, base_revision, *, hash_value="h1"):
    return service.execute(
        "capture",
        {
            "operationId": operation_id,
            "baseRevision": base_revision,
            "owner": "u",
            "tripId": "demo",
            "sourceType": "screenshot",
            "assets": [
                {
                    "kind": "image",
                    "uri": "cache://" + hash_value,
                    "hash": hash_value,
                    "observedAt": "2026-12-20T09:50:00+08:00",
                }
            ],
        },
    )


class LocalDraftIntegrationTests(unittest.TestCase):
    def test_reconstruct_from_text_shares_quote_evidence(self):
        service = make_service()
        captured = capture_text(
            service, "op-1", 0,
            "杭州｜上午去北山街，灵隐寺这次没去，下午留给书店",
        )
        source_id = captured["data"]["source"]["sourceId"]
        result = service.execute(
            "reconstruct",
            {
                "operationId": "op-2",
                "baseRevision": 1,
                "owner": "u",
                "tripId": "demo",
                "sourceIds": [source_id],
            },
        )
        self.assertEqual(result["revision"], 2)
        self.assertEqual(
            [(episode["place"], episode["status"]) for episode in result["data"]["episodes"]],
            [("北山街", "candidate")],
        )
        claim = result["data"]["claims"][0]
        evidence = result["data"]["evidence"][0]
        self.assertEqual(claim["field"], "place")
        self.assertEqual(evidence["kind"], "quote")
        self.assertEqual(evidence["sourceId"], source_id)
        self.assertEqual(result["data"]["excluded"][0]["place"], "灵隐寺")
        self.assertEqual(result["data"]["cityHints"][0]["city"], "杭州")
        # A candidate is not yet a confirmed visit, so it is absent from the
        # public projection until the user confirms it.
        self.assertEqual(guide(visits(service.snapshot("demo", owner="u"))), [])

    def test_text_only_episode_can_have_null_asset(self):
        service = make_service()
        captured = capture_text(service, "op-1", 0, "湖边长椅很安静")
        source_id = captured["data"]["source"]["sourceId"]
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
                        "assetId": None,
                        "statusHint": "candidate",
                        "claims": [
                            {
                                "field": "place",
                                "value": "湖边长椅",
                                "evidence": [
                                    {"kind": "quote", "sourceId": source_id,
                                     "snippet": "湖边长椅很安静"}
                                ],
                            }
                        ],
                    }
                ],
            },
        )
        episode = result["data"]["episodes"][0]
        self.assertIsNone(episode["assetId"])
        self.assertEqual(episode["status"], "candidate")
        episode_id = episode["episodeId"]
        service.execute(
            "correct",
            {
                "operationId": "op-3",
                "baseRevision": 2,
                "owner": "u",
                "targetType": "episode",
                "targetId": episode_id,
                "changes": {"status": "visited", "share": True, "tip": "很安静"},
            },
        )
        snapshot = service.snapshot("demo", owner="u")
        self.assertEqual(snapshot["episodes"][0]["assetId"], None)
        self.assertEqual(
            guide(visits(snapshot)),
            [{"place": "湖边长椅", "tip": "很安静"}],
        )

    def test_reconstruct_from_ocr_chunks_restores_boxes_and_planned_booking(self):
        service = make_service()
        captured = capture_image(service, "op-1", 0)
        result = service.execute(
            "reconstruct",
            {
                "operationId": "op-2",
                "baseRevision": 1,
                "owner": "u",
                "tripId": "demo",
                "sourceIds": ["source-1"],
                "ocrChunks": [
                    {
                        "sourceId": "source-1",
                        "assetId": "asset-1",
                        "page": 1,
                        "blocks": [
                            {"rawText": "展览馆 预约成功", "box": [10, 10, 200, 40]},
                            {"rawText": "12月21日 14:00 入场",
                             "box": [10, 50, 200, 80]},
                        ],
                    }
                ],
            },
        )
        episode = result["data"]["episodes"][0]
        self.assertEqual(episode["status"], "planned")
        self.assertFalse(episode["share"])
        self.assertIsNone(episode.get("startAt"))
        claims = {item["field"]: item for item in result["data"]["claims"]}
        self.assertIn("booking", claims)
        self.assertIn("time", claims)
        evidence = {item["evidenceId"]: item for item in result["data"]["evidence"]}
        time_evidence = evidence[claims["time"]["evidenceIds"][0]]
        self.assertEqual(time_evidence["kind"], "ocr")
        self.assertEqual(time_evidence["locator"]["page"], 1)
        self.assertEqual(time_evidence["locator"]["box"], [10.0, 50.0, 200.0, 80.0])
        self.assertEqual(len(result["data"]["ocr"]["blocks"]), 2)
        self.assertTrue(any("截图/票据的保存时间" in item["reason"]
                            for item in result["unknowns"]))
        self.assertEqual(guide(visits(service.snapshot("demo", owner="u"))), [])

    def test_one_screenshot_can_support_multiple_places(self):
        service = make_service()
        capture_image(service, "op-1", 0)
        result = service.execute(
            "reconstruct",
            {
                "operationId": "op-2",
                "baseRevision": 1,
                "owner": "u",
                "tripId": "demo",
                "sourceIds": ["source-1"],
                "ocrChunks": [
                    {
                        "sourceId": "source-1",
                        "assetId": "asset-1",
                        "page": 1,
                        "blocks": [
                            {"rawText": "上午去北山街", "box": [10, 10, 200, 40]},
                            {"rawText": "下午去灵隐寺", "box": [10, 50, 200, 80]},
                        ],
                    }
                ],
            },
        )
        self.assertEqual(
            [episode["place"] for episode in result["data"]["episodes"]],
            ["北山街", "灵隐寺"],
        )
        self.assertEqual(result["data"]["duplicates"], [])
        self.assertEqual({e["assetId"] for e in result["data"]["episodes"]}, {"asset-1"})

    def test_same_asset_same_place_is_still_folded(self):
        service = make_service()
        capture_image(service, "op-1", 0)
        proposal = {
            "place": "湖边书屋",
            "assetId": "asset-1",
            "statusHint": "candidate",
            "claims": [
                {
                    "field": "place",
                    "value": "湖边书屋",
                    "evidence": [
                        {"kind": "quote", "sourceId": "source-1", "snippet": "窗边"}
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
                "sourceIds": ["source-1"],
                "proposals": [proposal, dict(proposal)],
            },
        )
        self.assertEqual(len(result["data"]["episodes"]), 1)
        self.assertEqual(result["data"]["duplicates"][0]["place"], "湖边书屋")

    def test_same_name_branches_are_unlocated_candidates(self):
        service = make_service()
        captured = capture_text(service, "op-1", 0, "去了湖边书屋")
        result = service.execute(
            "reconstruct",
            {
                "operationId": "op-2",
                "baseRevision": 1,
                "owner": "u",
                "tripId": "demo",
                "sourceIds": [captured["data"]["source"]["sourceId"]],
                "placeHints": {
                    "湖边书屋": ["湖边书屋(湖滨店)", "湖边书屋(南山店)"]
                },
            },
        )
        episode = result["data"]["episodes"][0]
        self.assertEqual(
            episode["placeCandidates"],
            ["湖边书屋(湖滨店)", "湖边书屋(南山店)"],
        )
        self.assertTrue(any(item["field"] == "place" for item in result["unknowns"]))
        # The user can confirm one branch later; the candidate list is editable.
        corrected = service.execute(
            "correct",
            {
                "operationId": "op-3",
                "baseRevision": 2,
                "owner": "u",
                "targetType": "episode",
                "targetId": episode["episodeId"],
                "changes": {"placeCandidates": ["湖边书屋(湖滨店)"]},
            },
        )
        self.assertEqual(
            corrected["data"]["target"]["placeCandidates"], ["湖边书屋(湖滨店)"]
        )

    def test_image_without_text_stays_unprocessed(self):
        service = make_service()
        capture_image(service, "op-1", 0, hash_value="h-empty")
        result = service.execute(
            "reconstruct",
            {
                "operationId": "op-2",
                "baseRevision": 1,
                "owner": "u",
                "tripId": "demo",
                "sourceIds": ["source-1"],
            },
        )
        self.assertEqual(result["revision"], 1)
        self.assertEqual(result["data"]["episodes"], [])
        self.assertTrue(any(item["field"] == "text" for item in result["unknowns"]))

    def test_async_result_can_be_applied_from_ocr_chunks(self):
        service = make_service()
        captured = capture_image(service, "op-1", 0)
        job_id = captured["data"]["jobId"]
        result = service.apply_async_result(
            {
                "operationId": "op-async",
                "baseRevision": 1,
                "owner": "u",
                "jobId": job_id,
                "ocrChunks": [
                    {
                        "sourceId": "source-1",
                        "assetId": "asset-1",
                        "page": 1,
                        "blocks": [
                            {"rawText": "展览馆 预约成功", "box": [10, 10, 200, 40]}
                        ],
                    }
                ],
            },
        )
        self.assertTrue(result["data"]["accepted"])
        self.assertEqual(result["revision"], 2)
        self.assertEqual(result["data"]["episodes"][0]["status"], "planned")

    def test_reconstruct_wish_creates_intent_only(self):
        service = make_service()
        captured = capture_text(service, "op-1", 0, "想找个地方听雨")
        result = service.execute(
            "reconstruct",
            {
                "operationId": "op-2",
                "baseRevision": 1,
                "owner": "u",
                "tripId": "demo",
                "sourceIds": [captured["data"]["source"]["sourceId"]],
            },
        )
        self.assertEqual(result["revision"], 2)
        self.assertEqual(result["data"]["episodes"], [])
        intent = result["data"]["intents"][0]
        self.assertEqual(intent["statement"], "想找个地方听雨")
        self.assertIn("听雨", intent["conditions"])
        self.assertEqual(intent["scope"], "this_trip")
        self.assertEqual(
            service.get("intents", intent["intentId"], owner="u")["purpose"],
            "experience",
        )

    def test_ocr_source_must_belong_to_this_input(self):
        service = make_service()
        capture_image(service, "op-1", 0)
        with self.assertRaises(AgentError) as raised:
            service.execute(
                "reconstruct",
                {
                    "operationId": "op-2",
                    "baseRevision": 1,
                    "owner": "u",
                    "tripId": "demo",
                    "sourceIds": ["source-1"],
                    "ocrChunks": [
                        {"sourceId": "source-999", "page": 1,
                         "blocks": [{"text": "展览馆", "box": [0, 0, 10, 10]}]}
                    ],
                },
            )
        self.assertEqual(raised.exception.code, "SOURCE_NOT_IN_INPUT")
        self.assertEqual(service.revision, 1)

    def test_evidence_confidence_is_preserved_internally(self):
        service = make_service()
        captured = capture_image(service, "op-1", 0)
        result = service.execute(
            "reconstruct",
            {
                "operationId": "op-2",
                "baseRevision": 1,
                "owner": "u",
                "tripId": "demo",
                "sourceIds": [captured["data"]["source"]["sourceId"]],
                "proposals": [
                    {
                        "place": "湖边书屋",
                        "assetId": "asset-1",
                        "statusHint": "candidate",
                        "claims": [
                            {
                                "field": "place",
                                "value": "湖边书屋",
                                "evidence": [
                                    {"kind": "quote",
                                     "sourceId": captured["data"]["source"]["sourceId"],
                                     "snippet": "旧书店 B 窗边好看",
                                     "confidence": 0.8}
                                ],
                            }
                        ],
                    }
                ],
            },
        )
        evidence = result["data"]["evidence"][0]
        claim = result["data"]["claims"][0]
        self.assertEqual(evidence["confidence"], 0.8)
        self.assertEqual(claim["confidence"], 0.8)
        other = make_service()
        capture_image(other, "op-1", 0)
        with self.assertRaises(AgentError) as raised:
            other.execute(
                "reconstruct",
                {
                    "operationId": "op-2",
                    "baseRevision": 1,
                    "owner": "u",
                    "tripId": "demo",
                    "sourceIds": ["source-1"],
                    "proposals": [
                        {
                            "place": "湖边书屋",
                            "assetId": "asset-1",
                            "claims": [
                                {
                                    "field": "place",
                                    "value": "湖边书屋",
                                    "evidence": [
                                        {"kind": "quote", "sourceId": "source-1",
                                         "snippet": "窗边", "confidence": 1.5}
                                    ],
                                }
                            ],
                        }
                    ],
                },
            )
        self.assertEqual(raised.exception.code, "INVALID_EVIDENCE")
        self.assertEqual(other.revision, 1)

    def test_bad_ocr_payload_is_rejected_without_writes(self):
        service = make_service()
        capture_image(service, "op-1", 0)
        with self.assertRaises(AgentError) as raised:
            service.execute(
                "reconstruct",
                {
                    "operationId": "op-2",
                    "baseRevision": 1,
                    "owner": "u",
                    "tripId": "demo",
                    "sourceIds": ["source-1"],
                    "ocrChunks": [
                        {"sourceId": "source-1", "blocks": [{"text": "x",
                                                             "box": [0, 0, 0, 1]}]}
                    ],
                },
            )
        self.assertEqual(raised.exception.code, "INVALID_OCR")
        self.assertEqual(service.revision, 1)


if __name__ == "__main__":
    unittest.main()
