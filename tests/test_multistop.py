import unittest
from copy import deepcopy
from itertools import permutations
from unittest.mock import patch

from routes.beijing_multistop import demo
from routes.multistop import optimize
from routes.providers import FixtureProvider
from routes.replan import RouteSession


class MultiStop(unittest.TestCase):
    def setUp(self):
        self.keys = list("SABCDEFZ")
        self.stops = {k: dict(stopId=k, openingKnown=True, feeFen=0, locked=False,
                              queue=0, stay=0 if k == "Z" else 10) for k in self.keys}
        self.plan = dict(version=1, tripId="synthetic", baseRevision=4, origin="manual",
                         order=list("SABCZ"), completed=[], stops=list(self.stops.values()),
                         mode="walk", budgetFen=None, departure="2026-12-24T14:00+08:00",
                         deadline="2026-12-24T15:00+08:00", buffer=10)
        self.provider = FixtureProvider(dict(source="fixture", queriedAt=self.plan["departure"],
            legs=[dict(mode="walk", minutes=5, meters=300, feeFen=0, **{"from": a, "to": b})
                  for a, b in permutations(self.keys, 2)]))

    def run_plan(self):
        return optimize(self.plan, self.provider)

    def test_equal_deadline_and_tie(self):
        original = deepcopy(self.plan)
        result = self.run_plan()
        self.assertEqual(result["examined"], 16)
        self.assertEqual(result["suggestion"]["route"]["order"], original["order"])
        self.assertEqual(result["suggestion"]["route"]["slack"], 0)
        self.assertNotEqual(result["suggestion"], result["alternative"])
        self.assertEqual(self.plan, original)

    def test_closing_reorder_before_drop(self):
        self.stops["C"]["closesAt"] = "2026-12-24T14:15+08:00"
        result = self.run_plan()
        self.assertEqual(result["before"]["conflicts"][0]["reason"], "closing")
        self.assertEqual(result["suggestion"]["route"]["order"][1], "C")
        self.assertEqual(result["suggestion"]["skipped"], [])

    def test_queue_requires_two_skips(self):
        self.stops["B"].update(intentIds=["must"], queue=29)
        self.plan["requiredIntentIds"] = ["must"]
        choice = self.run_plan()["suggestion"]
        self.assertEqual(choice["skipped"], ["A", "C"])
        self.assertEqual(choice["route"]["slack"], 1)
        self.stops["B"]["queue"] = 31
        self.assertIsNone(self.run_plan()["suggestion"])

    def test_barriers_and_completed(self):
        self.plan["completed"] = ["D"]
        for flags in (dict(locked=True), dict(appointment="2026-12-24T14:20+08:00")):
            with self.subTest(flags=flags):
                self.stops["B"].update(flags)
                result = self.run_plan()
                self.assertEqual(result["examined"], 4)
                for key in ("suggestion", "alternative"):
                    self.assertIn("B", result[key]["route"]["order"])
                    self.assertNotIn("D", result[key]["route"]["order"])
                self.stops["B"]["locked"] = False

    def test_missing_and_budget(self):
        self.plan["budgetFen"] = 50
        self.stops["A"]["feeFen"] = 100
        self.stops["C"]["openingKnown"] = False
        del self.provider.rows["S", "B", "walk"]
        result = self.run_plan()
        self.assertEqual(result["suggestion"]["route"]["order"], list("SCBZ"))
        self.assertEqual(result["suggestion"]["route"]["status"], "unknown")
        self.plan["origin"] = "denied"
        self.assertIsNone(self.run_plan()["suggestion"])

    def test_six_stop_bound(self):
        self.plan.update(order=self.keys, deadline="2026-12-24T16:00+08:00")
        result = self.run_plan()
        self.assertEqual(result["examined"], 1957)
        self.assertEqual(result["suggestion"]["skipped"], [])
        self.plan["order"] = self.keys + ["extra"]
        with self.assertRaises(ValueError):
            self.run_plan()

    def test_remaining_trip_after_queue_observation(self):
        self.plan.update(completed=["S"], order=list("ABCZ"), requiredIntentIds=["core"])
        self.stops["B"]["intentIds"] = ["core"]
        session = RouteSession(self.plan, self.provider)
        original = session.preview_multistop()
        session.observe_queue("queue", 4, "B", 20)
        updated = session.preview_multistop()
        self.assertEqual(original["suggestion"]["skipped"], [])
        self.assertEqual(updated["suggestion"]["route"]["order"], list("ABZ"))
        self.assertEqual(updated["before"]["baseRevision"], 5)
        with self.assertRaisesRegex(ValueError, "INVALID_PROPOSAL"):
            session.adopt("adopt", updated)
        self.assertEqual(session.preview_multistop(), updated)

    @patch("routes.beijing_multistop.time.sleep")
    @patch("routes.beijing_multistop.locate", return_value={"crs": "GCJ-02"})
    @patch("routes.beijing_multistop.AmapWalking")
    def test_beijing_reuses_snapshot(self, walking, locate, sleep):
        walking.return_value.source = "mock"
        walking.return_value.query.return_value = dict(minutes=7, meters=400, feeFen=0,
                                                      queriedAt=self.plan["departure"])
        result = demo("fixture")
        self.assertLessEqual(walking.return_value.query.call_count, 13)
        self.assertEqual(result["delayed"]["before"]["order"],
                         result["initial"]["suggestion"]["route"]["order"])
        self.assertIn("bj-guang", result["delayed"]["suggestion"]["route"]["order"])
        self.assertTrue(result["delayed"]["suggestion"]["skipped"])
