import unittest

from memory import AgentError, AgentService
from memory.creative import (
    describe_features,
    enable_zine_preference,
    forget_zine_preference,
    record_zine_feedback,
    zine_preferences,
)

CLOCK = "2026-12-20T10:00:00+08:00"


def make_service(**kwargs):
    return AgentService(clock=lambda: CLOCK, **kwargs)


class CreativeBridgeTests(unittest.TestCase):
    def test_describe_features_matches_zine_labels(self):
        self.assertEqual(
            describe_features({"light": 90, "warm": 20, "ratio": 1}),
            "低明度、暖色、方图",
        )
        self.assertEqual(
            describe_features({"light": 160, "warm": 0, "ratio": 1.5}),
            "明亮、中性色、横图",
        )
        self.assertEqual(
            describe_features({"light": 120, "warm": -20, "ratio": 0.75}),
            "中等明度、冷色、竖图",
        )
        with self.assertRaises(AgentError):
            describe_features({"light": 120, "warm": 0})

    def test_work_feedback_is_work_scoped_and_explicit(self):
        service = make_service()
        response = record_zine_feedback(
            service,
            "bj-two-days-zine",
            [
                {
                    "scope": "private/zine",
                    "feedbackId": "c-fb-1",
                    "layer": "0-0",
                    "action": "replace",
                    "from": "wall",
                    "to": "light",
                    "presentedIds": ["wall", "light"],
                    "reason": "喜欢窗边的光",
                }
            ],
            owner="u",
        )
        self.assertEqual(len(response), 1)
        feedback = response[0]["data"]["feedback"]
        self.assertEqual(feedback["feedbackId"], "feedback-1")
        self.assertEqual(feedback["targetId"], "bj-two-days-zine")
        self.assertEqual(feedback["scope"], "current_work")
        self.assertEqual(feedback["context"]["layer"], "0-0")
        self.assertEqual(feedback["context"]["feedbackId"], "c-fb-1")
        self.assertEqual(zine_preferences(service, owner="u"), [])
        # The same creative feedback id is idempotent when replayed.
        replay = record_zine_feedback(
            service,
            "bj-two-days-zine",
            [{
                "scope": "private/zine",
                "feedbackId": "c-fb-1",
                "layer": "0-0",
                "action": "replace",
                "from": "wall",
                "to": "light",
                "reason": "喜欢窗边的光",
            }],
            owner="u",
        )
        self.assertEqual(replay[0]["data"]["feedback"]["feedbackId"], "feedback-1")
        self.assertEqual(service.revision, 1)

    def test_highlight_and_missing_presented_candidates(self):
        service = make_service()
        record = {
            "feedbackId": "c-highlight",
            "action": "highlight",
            "pageId": "p2",
        }
        result = record_zine_feedback(
            service, "local-work", [record], owner="u"
        )
        self.assertEqual(result[0]["data"]["feedback"]["action"], "highlight")
        self.assertEqual(result[0]["data"]["feedback"]["context"]["pageId"], "p2")
        # from/to are derived into presentedIds when both are present.
        derived = record_zine_feedback(
            service,
            "local-work",
            [{"feedbackId": "derived", "action": "replace",
              "from": "a", "to": "b"}],
            owner="u",
        )
        self.assertEqual(
            derived[0]["data"]["feedback"]["presentedIds"], ["a", "b"]
        )
        # Without presented ids and without from/to, replacement is rejected.
        with self.assertRaises(AgentError) as raised:
            record_zine_feedback(
                service,
                "local-work",
                [{"feedbackId": "bad", "action": "replace"}],
                owner="u",
            )
        self.assertEqual(raised.exception.code, "MISSING_PRESENTED_IDS")

    def test_preference_requires_explicit_enable_and_uses_feedback_basis(self):
        service = make_service()
        responses = record_zine_feedback(
            service,
            "local-work",
            [{
                "feedbackId": "c-1",
                "action": "replace",
                "from": "wall",
                "to": "light",
                "presentedIds": ["wall", "light"],
            }],
            owner="u",
        )
        feedback_id = responses[0]["data"]["feedback"]["feedbackId"]
        preference = {
            "id": "c-1",
            "workId": "local-work",
            "source": "窗边的光",
            "scope": "private/zine",
            "features": {"light": 120, "warm": 20, "ratio": 1},
        }
        hypothesis = enable_zine_preference(
            service, preference, owner="u", feedback_id=feedback_id
        )
        self.assertEqual(hypothesis["status"], "enabled")
        self.assertTrue(hypothesis["confirmed"])
        self.assertEqual(hypothesis["scope"], "global")
        self.assertEqual(hypothesis["useScope"], "private_zine")
        self.assertEqual(hypothesis["feedbackIds"], [feedback_id])
        self.assertIn("窗边的光", hypothesis["statement"])
        self.assertIn("暖色", hypothesis["statement"])
        self.assertEqual(len(zine_preferences(service, owner="u")), 1)
        forgotten = forget_zine_preference(
            service, hypothesis["hypothesisId"], owner="u"
        )
        self.assertEqual(forgotten["revision"], service.revision)
        self.assertEqual(
            zine_preferences(service, owner="u")[0]["status"], "denied"
        )
        purged = forget_zine_preference(
            service, hypothesis["hypothesisId"], owner="u", purge=True
        )
        self.assertEqual(purged["revision"], service.revision)
        self.assertEqual(zine_preferences(service, owner="u"), [])

    def test_external_target_only_for_work_or_recommendation(self):
        service = make_service()
        with self.assertRaises(AgentError) as raised:
            service.execute(
                "feedback",
                {
                    "operationId": "op-1",
                    "baseRevision": 0,
                    "owner": "u",
                    "targetType": "episode",
                    "targetId": "e1",
                    "externalTarget": True,
                    "action": "keep",
                    "presentedIds": ["e1"],
                },
            )
        self.assertEqual(raised.exception.code, "INVALID_REQUEST")

    def test_snapshot_exposes_revision_for_zine_binding(self):
        from memory.creative import creative_snapshot

        service = make_service()
        service.execute(
            "capture",
            {
                "operationId": "op-1",
                "baseRevision": 0,
                "owner": "u",
                "tripId": "demo",
                "rawText": "旧书店 B 窗边好看",
            },
        )
        snapshot = service.snapshot("demo", owner="u")
        self.assertEqual(snapshot["revision"], 1)
        self.assertEqual(snapshot["version"], 1)
        media = [
            {"id": "asset-1", "episodeId": "episode-1", "label": "窗边",
             "kind": "photo", "available": True, "tag": "日常", "quality": 96}
        ]
        creative = creative_snapshot(
            service, "demo", owner="u", city="杭州", media=media,
            blocked=False, needs_review=False,
        )
        self.assertEqual(creative["revision"], 1)
        self.assertEqual(creative["media"], media)
        self.assertEqual(creative["city"], "杭州")
        self.assertFalse(creative["blocked"])
        self.assertFalse(creative["needsReview"])
        with self.assertRaises(AgentError):
            creative_snapshot(service, "demo", owner="u", media="not-a-list")


if __name__ == "__main__":
    unittest.main()
