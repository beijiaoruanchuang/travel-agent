import unittest

from routes.experiences import beijing, discover, recall


class Beijing(unittest.TestCase):
    def setUp(self):
        self.data = beijing()
        self.ctx = {"owner": "demo", "tripId": "fixture", "at": "2026-12-23T14:00+08:00",
                    "use": "photography", "companions": "solo",
                    "goals": ["architecture", "lettering"], "wishIds": []}
        self.args = dict(owner="demo", at=self.ctx["at"], place_id="bj-guang", origin="manual")
        self.saved = {"owner": "demo", "savedId": "one", "sourceId": "fixture",
                      "placeId": "bj-guang", "kind": "viewpoint", "active": True,
                      "allowRecall": True, "action": "看山门题字", "privateNote": "private",
                      "from": self.ctx["at"], "until": "2026-12-23T15:00+08:00"}

    def test_sources(self):
        self.assertEqual(len(self.data["places"]), 12)
        for source in self.data["sources"].values():
            self.assertTrue(source["url"].startswith("https://"))
        for row in self.data["places"]:
            self.assertFalse(row["openingKnown"])
            self.assertIsNone(row["point"])
            self.assertIsNone(row["feeRangeFen"])

    def test_discovery(self):
        lead = discover(self.data, self.ctx, [], [], zone="鼓楼")
        self.assertEqual(lead["place"], "广福观")
        self.assertEqual(lead["status"], "research_only")
        self.assertIn("route", lead["unknowns"])
        self.assertNotIn("stopId", lead)

    def test_no_invented_light(self):
        self.ctx["goals"] = ["window_light"]
        self.assertIsNone(discover(self.data, self.ctx, [], []))

    def test_manual_and_projection(self):
        hint = recall(self.data, [self.saved], **self.args)
        self.assertEqual(set(hint), {"savedId", "sourceId", "kind", "action"})
        self.assertIsNone(recall(self.data, [self.saved], dismissed=["one"], **self.args))
        self.args["origin"] = "denied"
        self.assertIsNone(recall(self.data, [self.saved], **self.args))

    def test_privacy(self):
        for diff in [dict(owner="other"), dict(allowRecall=1), dict(active=False),
                     dict(placeId="bj-bell"), dict(sourceId=""), dict(kind="note")]:
            with self.subTest(diff=diff):
                self.assertIsNone(recall(self.data, [dict(self.saved, **diff)], **self.args))

    def test_end_exclusive(self):
        self.args["at"] = self.saved["until"]
        self.assertIsNone(recall(self.data, [self.saved], **self.args))

    def test_one_action(self):
        other = dict(self.saved, savedId="two", kind="pose")
        other["from"] = "2026-12-23T13:00+08:00"
        self.args["origin"] = "location"
        for items in ([other, self.saved], [self.saved, other]):
            self.assertEqual(recall(self.data, items, **self.args)["savedId"], "one")
