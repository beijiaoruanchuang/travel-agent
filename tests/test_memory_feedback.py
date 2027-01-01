import unittest

from memory import AgentError, AgentService

CLOCK = "2026-12-20T10:00:00+08:00"


def make_service(**kwargs):
    return AgentService(clock=lambda: CLOCK, **kwargs)


def seed_work(service):
    captured = service.execute(
        "capture",
        {
            "operationId": "op-capture",
            "baseRevision": 0,
            "owner": "u",
            "tripId": "demo",
            "sourceType": "image",
            "rawText": "旧书店 B 窗边好看",
            "assets": [
                {"kind": "image", "uri": "cache://shot1", "hash": "h1"}
            ],
        },
    )
    source_id = captured["data"]["source"]["sourceId"]
    result = service.execute(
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
                    "statusHint": "candidate",
                    "claims": [
                        {
                            "field": "place",
                            "value": "湖边书屋",
                            "evidence": [
                                {"kind": "quote", "sourceId": source_id,
                                 "snippet": "旧书店 B 窗边好看"}
                            ],
                        }
                    ],
                }
            ],
        },
    )
    episode_id = result["data"]["episodes"][0]["episodeId"]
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
    work = service.execute(
        "compose",
        {
            "operationId": "op-work",
            "baseRevision": 3,
            "owner": "u",
            "tripId": "demo",
            "audience": "private",
            "format": "zine",
        },
    )["data"]["work"]
    return {"episode": episode_id, "work": work["workId"], "revision": 4}


class FeedbackTests(unittest.TestCase):
    def test_current_work_feedback_requires_presented_candidates(self):
        service = make_service()
        ids = seed_work(service)
        result = service.execute(
            "feedback",
            {
                "operationId": "op-fb",
                "baseRevision": 4,
                "owner": "u",
                "targetType": "work",
                "targetId": ids["work"],
                "action": "replace",
                "reason": "想要更完整的合照",
                "before": "asset-1",
                "after": "asset-2",
                "presentedIds": ["asset-1", "asset-2"],
                "scope": "current_work",
            },
        )
        self.assertEqual(result["revision"], 5)
        feedback = result["data"]["feedback"]
        self.assertEqual(feedback["feedbackId"], "feedback-1")
        self.assertEqual(feedback["scope"], "current_work")
        self.assertEqual(feedback["before"], "asset-1")
        self.assertEqual(feedback["after"], "asset-2")
        self.assertTrue(any(item["field"] == "scope" for item in result["unknowns"]))
        # Feedback only records the choice; it does not enable a preference.
        self.assertEqual(service.snapshot("demo", owner="u")["episodes"][0]["status"],
                         "visited")
        with self.assertRaises(AgentError):
            service.get("hypotheses", "hypothesis-1", owner="u")

    def test_reject_and_replace_need_presented_ids(self):
        service = make_service()
        ids = seed_work(service)
        with self.assertRaises(AgentError) as raised:
            service.execute(
                "feedback",
                {
                    "operationId": "op-fb",
                    "baseRevision": 4,
                    "owner": "u",
                    "targetType": "work",
                    "targetId": ids["work"],
                    "action": "reject",
                },
            )
        self.assertEqual(raised.exception.code, "MISSING_PRESENTED_IDS")
        self.assertEqual(service.revision, 4)
        with self.assertRaises(AgentError) as raised:
            service.execute(
                "feedback",
                {
                    "operationId": "op-fb2",
                    "baseRevision": 4,
                    "owner": "u",
                    "targetType": "work",
                    "targetId": ids["work"],
                    "action": "replace",
                    "before": "not-shown",
                    "after": "asset-2",
                    "presentedIds": ["asset-1", "asset-2"],
                },
            )
        self.assertEqual(raised.exception.code, "NOT_PRESENTED")
        self.assertEqual(service.revision, 4)

    def test_global_rule_needs_explicit_user_directive(self):
        service = make_service()
        ids = seed_work(service)
        payload = {
            "operationId": "op-fb",
            "baseRevision": 4,
            "owner": "u",
            "targetType": "work",
            "targetId": ids["work"],
            "action": "keep",
            "presentedIds": ["asset-1"],
            "scope": "global",
        }
        with self.assertRaises(AgentError) as raised:
            service.execute("feedback", payload)
        self.assertEqual(raised.exception.code, "EXPLICIT_REQUIRED")
        self.assertEqual(service.revision, 4)
        accepted = service.execute("feedback", dict(payload, explicit=True))
        self.assertEqual(accepted["data"]["feedback"]["scope"], "global")
        self.assertEqual(accepted["nextActions"], ["learn"])

    def test_feedback_is_undoable_and_idempotent(self):
        service = make_service()
        ids = seed_work(service)
        payload = {
            "operationId": "op-fb",
            "baseRevision": 4,
            "owner": "u",
            "targetType": "work",
            "targetId": ids["work"],
            "action": "replace",
            "before": "asset-1",
            "after": "asset-2",
            "presentedIds": ["asset-1", "asset-2"],
        }
        first = service.execute("feedback", payload)
        again = service.execute("feedback", payload)
        self.assertEqual(first, again)
        self.assertEqual(service.revision, 5)
        feedback_id = first["data"]["feedback"]["feedbackId"]
        undone = service.execute(
            "undo",
            {
                "operationId": "op-undo",
                "baseRevision": 5,
                "owner": "u",
                "targetOperationId": "op-fb",
            },
        )
        self.assertEqual(undone["revision"], 6)
        with self.assertRaises(AgentError):
            service.get("feedbacks", feedback_id, owner="u")
        self.assertEqual(
            service.get("works", ids["work"], owner="u")["workId"], ids["work"]
        )

    def test_recommendation_feedback_is_opaque(self):
        service = make_service()
        result = service.execute(
            "feedback",
            {
                "operationId": "op-fb",
                "baseRevision": 0,
                "owner": "u",
                "targetType": "recommendation",
                "targetId": "candidate-1",
                "action": "reject",
                "presentedIds": ["candidate-1", "candidate-2"],
                "before": "candidate-1",
            },
        )
        self.assertEqual(result["revision"], 1)
        self.assertEqual(result["data"]["feedback"]["targetId"], "candidate-1")


if __name__ == "__main__":
    unittest.main()
