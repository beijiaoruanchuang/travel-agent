import unittest
from unittest.mock import patch

from routes.beijing_preview import WalkingSnapshot
from routes.city_walk import generate, shortlist


class Legs:
    source = "fixture"

    def query(self, a, b, mode, at):
        duration = {("start", "end"): 5, ("b", "a"): 1, ("a", "b"): 12}.get((a, b), 5)
        return dict(minutes=duration, meters=60 * duration, feeFen=0,
                    queriedAt="2026-12-23T12:00+08:00")


class CityWalk(unittest.TestCase):
    def setUp(self):
        self.items = {"a": dict(place="A", kind="bookstore"), "b": dict(place="B", kind="cafe")}
        self.ctx = dict(owner="demo", tripId="trip", at="2026-12-23T12:00+08:00",
                        use="walk", companions="solo", goals=["bookstore", "cafe"], wishIds=[])
        self.provider = Legs()

    def preview(self, minutes=55):
        return generate(self.provider, self.items, self.ctx, [], [],
                        deadline=f"2026-12-23T12:{minutes}:00+08:00", stay=10, buffer=5)

    def test_distinct_branches(self):
        p = dict(name="书房", type="购物服务;书店", id="one", location="116.39,39.94")
        rows = [p, p, dict(p, id="two"), dict(p, id="three", location="bad"),
                dict(p, id="four", location="116,40"), dict(p, id="five", name="书房(暂停营业)")]
        anchors = dict(start=dict(lon=116.39, lat=39.94), end=dict(lon=116.40, lat=39.94))
        result = shortlist(rows, anchors, {"bookstore": {"书店"}})
        self.assertEqual(set(result), {"poi-one", "poi-two"})

    def test_two_directions(self):
        result = self.preview()
        self.assertEqual(len(result["trials"]), 4)
        route = result["suggestion"]["route"]
        self.assertEqual(route["order"], ["start", "b", "a", "end"])
        self.assertEqual(route["slack"], 19)
        self.assertEqual(route["status"], "unknown")

    def test_drop_optional_stop(self):
        self.assertEqual(len(self.preview(30)["suggestion"]["visits"]), 1)
        self.assertIsNone(self.preview(20)["suggestion"])
        self.ctx["maxDetour"] = 4
        self.assertIsNone(self.preview()["suggestion"])

    def test_gap(self):
        self.provider.query = lambda *args: {"reason": "timeout"}
        self.assertEqual(self.preview()["reason"], "missing_direct")

    @patch("routes.beijing_preview.time.sleep")
    def test_maximum_queries(self, sleep):
        self.items.update(c=dict(place="C", kind="bookstore"), d=dict(place="D", kind="cafe"))
        self.provider = WalkingSnapshot(self.provider, limit=17)
        self.assertEqual(len(self.preview()["trials"]), 12)
        self.assertEqual(len(self.provider.rows), 17)

    def test_no_pool(self):
        self.items.clear()
        self.assertEqual(self.preview()["reason"], "no_eligible_option")

    def test_closing_rejects_visit(self):
        self.items["a"].update(hoursDate="2026-12-23", hours="08:00-12:14")
        result = self.preview()
        self.assertEqual(result["trials"][0]["reason"], "closing")
        self.assertEqual(result["suggestion"]["place"], "B")

    def test_opening_wait(self):
        self.items.pop("b")
        self.items["a"].update(hoursDate="2026-12-23", hours="12:15-20:00")
        route = self.preview()["suggestion"]["route"]
        self.assertEqual(route["timeline"][0]["wait"], 10)
        self.assertEqual(route["status"], "unknown")

    def test_unverified_windows(self):
        self.items.pop("b")
        for hours, day in [("08:00-12:00 13:00-17:00", "23"), ("10:00-11:00", "22"),
                           ("23:00-02:00", "23")]:
            self.items["a"].update(hoursDate="2026-12-" + day, hours=hours)
            route = self.preview()["suggestion"]["route"]
            self.assertEqual(route["status"], "unknown")
            self.assertEqual(route["timeline"][0]["wait"], 0)

    def test_memory_breaks_tie_for_single_visit(self):
        ref = dict(owner="demo", hypothesisId="h", revision=1)
        h = dict(ref, scope="this_trip", tripId="trip", useScope="walk", companionScope="solo",
                 confirmed=True, status="enabled", evidenceIds=["fixture"])
        result = generate(self.provider, self.items, self.ctx, [h],
                          [dict(ref, feature="cafe", label="咖啡")],
                          deadline="2026-12-23T12:30+08:00", stay=10, buffer=5)
        self.assertEqual(result["suggestion"]["place"], "B")

    def test_duplicate_hours(self):
        self.items["a"].update(hoursDate="2026-12-23", hours="08:00-12:14 08:00-12:14")
        self.assertEqual(self.preview()["trials"][0]["reason"], "closing")
