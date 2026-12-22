import unittest

from memory import models


class ModelDefinitionTests(unittest.TestCase):
    def test_required_objects_are_defined(self):
        for name in (
            "Source",
            "Asset",
            "Intent",
            "Evidence",
            "Claim",
            "Episode",
            "Hypothesis",
            "Feedback",
            "Work",
            "Job",
        ):
            self.assertTrue(hasattr(models, name), name)

    def test_episode_status_vocabulary_matches_shared_contract(self):
        self.assertEqual(
            models.EPISODE_STATUSES,
            ("planned", "candidate", "visited", "unknown", "cancelled", "skipped"),
        )

    def test_evidence_support_is_limited_by_kind(self):
        self.assertTrue(models.evidence_can_support("order", "booking"))
        self.assertFalse(models.evidence_can_support("order", "feeling"))
        self.assertFalse(models.evidence_can_support("image", "amount"))
        self.assertTrue(models.evidence_can_support("quote", "feeling"))

    def test_url_normalization_drops_tracking_and_fragment(self):
        self.assertEqual(
            models.normalize_url(
                "HTTPS://Example.COM/note?utm_source=x&b=2&a=1#frag"
            ),
            "https://example.com/note?a=1&b=2",
        )
        with self.assertRaises(ValueError):
            models.normalize_url("not a url")

    def test_iso_and_digest_helpers(self):
        self.assertEqual(models.parse_iso("2026-12-20T10:00:00+08:00").hour, 10)
        with self.assertRaises(ValueError):
            models.parse_iso("明天下午")
        self.assertEqual(
            models.stable_digest({"b": 1, "a": 2}),
            models.stable_digest({"a": 2, "b": 1}),
        )


if __name__ == "__main__":
    unittest.main()
