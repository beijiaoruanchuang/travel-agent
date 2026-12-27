"""Offline host scenarios with explicitly synthetic legs."""
import unittest
from copy import deepcopy

import test_route_p1 as p1
from routes.trip_cli import TripCommands
from routes.day_edits import parse_edit, describe, explain


class DayEdits(unittest.TestCase):
    def setUp(self):
        self.case = c = p1.Dated()
        c.setUp()
        self.addCleanup(c.doCleanups)
        self.agent = c.agent
        self.data = c.agent.data
        self.data["budgetFen"] = 30000
        self.first, self.second = self.data["days"]
        self.date = self.first["start"][:10]
        self.leg("park", "gallery", 50, 10, 200)
        self.leg("gallery", "park", 10, 400, 800)

    def leg(self, a, b, minutes, walk, price):
        self.data["legs"].append({"from": a, "to": b, "minutes": minutes, "walkMeters": walk,
                                  "feeFen": price, "source": "synthetic", "mode": "bus"})

    def edit(self, proposal, edits, **fields):
        return self.agent.execute("revisePlan", dict(self.case.scope, operationId="edit-"+proposal["proposalId"],
                                  proposalId=proposal["proposalId"], arrange=edits, **fields))["data"]

    def test_fast_then_walk_and_restore(self):
        p = self.case.propose()
        fast = self.edit(p, [dict(date=self.date, mode="fast")])
        change, = fast["dayChanges"]
        self.assertEqual(change["order"], ["gallery", "park"])
        self.assertEqual((change["slackMinutes"], change["walkMeters"], change["spentFen"]), (40, 390, 600))
        easy = self.edit(fast["proposal"], [dict(date=self.date, mode="less_walk")])
        self.assertEqual(easy["dayChanges"][0]["walkMeters"], -390)
        self.assertIsNone(self.agent.current()["trip"])
        self.case.confirm(easy["proposal"])
        c = self.case
        other = TripCommands.multiday(c.service, self.agent.store, "u", "t", self.data)
        r = other.execute("suggest", dict(c.scope, operationId="resume", tripRevision=1))
        self.assertEqual(r["data"]["dayChanges"], [])
        self.assertEqual(other.current()["trip"]["arrangements"][self.date]["mode"], "less_walk")

    def test_future_cost_prevents_faster_day(self):
        p = self.case.propose()
        result = self.edit(p, [dict(date=self.date, mode="fast")], budgetFen=p["route"]["spentFen"])
        self.assertTrue(result["canAdopt"])
        self.assertEqual(result["dayChanges"], [])

    def test_missing_and_duplicate(self):
        p = self.case.propose()
        for ids in (["park"], ["park", "park"], ["unknown"]):
            with self.assertRaises(ValueError):
                self.edit(p, [dict(date=self.date, ids=ids)])
        self.case.confirm(p)

    def test_manual_conflict_preserves_parent(self):
        self.first["visits"][0]["appointment"] = ["2026-12-27T09:30+08:00", "2026-12-27T10:00+08:00"]
        p = self.case.propose()
        blocked = self.edit(p, [dict(date=self.date, ids=["gallery", "park"])])
        self.assertFalse(blocked["canAdopt"])
        hint = blocked["rejectedEdit"]["conflictHints"][0]
        self.assertEqual((hint["kind"], hint["stopId"], hint["excess"]), ("appointment", "park", 55))
        self.assertIn("还差 55 分钟", explain(blocked["rejectedEdit"]))
        self.assertEqual(p, blocked["proposal"])
        self.case.confirm(p)

    def test_cross_day(self):
        park = deepcopy(self.first["visits"][0])
        for k in ("opensAt", "closesAt"):
            park[k] = park[k].replace("12-27", "12-28")
        self.second["visits"].append(park)
        self.leg("museum", "park", 30, 50, 900)
        self.leg("park", "station", 30, 50, 900)
        p = self.case.propose()
        edits = parse_edit("第1天第1站移到第2天第2站", p["route"])
        r = self.edit(p, edits)
        self.assertEqual([s["order"] for s in r["dayChanges"]], [e["ids"] for e in edits])
        self.case.confirm(r["proposal"])
        self.assertEqual(len(self.agent.current()["trip"]["arrangements"]), 2)

    def test_drag_within_day(self):
        p = self.case.propose()
        r = self.edit(p, parse_edit("第1天第2站移到第1天第1站", p["route"]))
        self.assertEqual(r["dayChanges"][0]["order"], ["gallery", "park"])
        self.assertIn("余量 +40 分钟", " ".join(describe(r["proposal"]["route"], r["dayChanges"])))
        with self.assertRaisesRegex(ValueError, "COMPLETED"):
            parse_edit("第1天第2站移到第1天第1站", dict(p["route"], completedDays=1))
