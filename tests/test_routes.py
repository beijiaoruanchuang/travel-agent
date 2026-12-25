import unittest

from routes.planner import evaluate
from routes.providers import FixtureProvider
from test_providers import sample


class Planner(unittest.TestCase):
    def setUp(self):
        data = sample()
        self.provider = FixtureProvider(data)
        self.plan = data["plan"]
        self.c = self.plan["stops"][1]

    def check_plan(self):
        return evaluate(self.plan, self.provider)

    def test_normal_and_queue(self):
        result = self.check_plan()
        self.assertEqual(result["timeline"][-1]["arrival"], "2026-12-19T17:10:00+08:00")
        self.assertEqual(result["buffered"], "2026-12-19T17:20:00+08:00")
        self.assertEqual(result["slack"], 10)
        self.assertEqual(result["status"], "unknown")
        self.c["queue"] = 40
        result = self.check_plan()
        self.assertEqual(result["buffered"], "2026-12-19T18:00:00+08:00")
        self.assertEqual(result["slack"], -30)
        self.assertEqual(result["legs"][1]["departure"], "2026-12-19T17:25:00+08:00")

    def test_midnight_and_same_name(self):
        self.plan.update(departure="2026-12-19T23:00+08:00", deadline="2026-12-20T00:30+08:00")
        self.c["place"] = "车站"
        self.assertEqual(self.check_plan()["slack"], 10)

    def test_windows(self):
        self.c.update(opensAt="2026-12-19T16:19+08:00", appointment="2026-12-19T16:20+08:00",
                      closesAt="2026-12-19T16:49+08:00")
        result = self.check_plan()
        self.assertEqual(result["timeline"][0]["wait"], 5)
        self.assertEqual(result["minSlack"], -1)
        self.c["queue"] = 2
        self.assertEqual(self.check_plan()["conflicts"][0]["reason"], "appointment")

    def test_cost_and_unknown(self):
        self.plan["budgetFen"] = 0
        self.c["openingKnown"] = True
        self.assertEqual(self.check_plan()["unknowns"][0]["reason"], "fees")
        self.c["feeFen"] = 0
        self.assertEqual(self.check_plan()["status"], "within_constraints")
        self.c["feeFen"] = 1
        self.assertEqual(self.check_plan()["conflicts"][0]["excessFen"], 1)

    def test_gap(self):
        self.plan["origin"] = "denied"
        result = self.check_plan()
        self.assertIsNone(result["slack"])
        self.assertEqual(result["legs"][1]["reason"], "unknown_departure")

    def test_invalid(self):
        for field, value in [("departure", "2026-12-19T16:00"), ("buffer", True),
                             ("order", ["B", "B"]), ("order", ["B", "missing"])]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                evaluate(dict(self.plan, **{field: value}), self.provider)
