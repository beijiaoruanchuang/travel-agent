import unittest

from creative import guide


class PublicFields(unittest.TestCase):
    row = dict(place="样例书店", status="visited", tip="可读书", share=True,
               privateNote="不公开", assetId="private", owner="fixture")

    def test_reject_nested_payloads(self):
        for key in ("tip", "place"):
            for value in (None, {"privateNote": "不公开"}, ["private"], 1):
                with self.subTest(key=key, value=value):
                    self.assertEqual(guide([dict(self.row, **{key: value})]), [])

    def test_rebuild_after_revocation(self):
        row = self.row.copy()
        self.assertEqual(guide([row]), [{"place": "样例书店", "tip": "可读书"}])
        for value in (False, 1, "true", None):
            row["share"] = value
            self.assertFalse(guide([row]))
        del row["share"]
        self.assertFalse(guide([row]))

    def test_visited_and_text_only(self):
        self.assertTrue(guide([dict(place="样例", share=True, status="visited")]))
        for status in ("candidate", "planned", "unknown", "cancelled", "skipped"):
            self.assertFalse(guide([dict(self.row, status=status)]))
