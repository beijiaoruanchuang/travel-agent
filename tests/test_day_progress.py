import unittest

import test_route_p1 as p1
from routes.trip_cli import TripCommands, summary
from routes.trip_store import TripStore


class Progress(unittest.TestCase):
    def setUp(self):
        self.c = c = p1.Dated()
        c.setUp()
        self.addCleanup(c.doCleanups)
        self.data = c.agent.data
        self.data["days"][0]["visits"][0]["must"] = True
        link = next(l for l in self.data["legs"] if l["from"] == "park")
        link.update(departure="2026-12-27T11:00+08:00", buffer=10)
        self.data["legs"].append(dict(link, departure="2026-12-27T12:00+08:00", feeFen=600))
        c.confirm(c.propose())
        self.event = dict(c.scope, tripRevision=1, operationId="leave", stopId="park",
                          departure="2026-12-27T10:55+08:00")

    def restart(self):
        c = self.c
        c.agent = TripCommands.multiday(c.service, TripStore(c.path), "u", "t", self.data)
        c.scope["tripRevision"] = c.agent.current()["revision"]
        return c.agent.execute("suggest", dict(c.scope, operationId="restart"))["data"]

    def adopt(self, data):
        p = data["proposal"]
        return self.c.agent.execute("revisePlan", dict(self.c.scope, operationId="adopt-again",
            proposalId=p["proposalId"], confirmationId=p["confirmationId"], adopt=True))

    def test_leave_restart_and_catch_later(self):
        a = self.c.agent
        r = a.execute("leaveStop", self.event)
        self.assertEqual(a.execute("leaveStop", self.event), r)
        self.assertIn("已离开", summary(a.current()))
        data = self.restart()
        self.assertEqual(data["dayChanges"][0]["connections"][0]["after"][11:16], "12:00")
        route = data["proposal"]["route"]
        self.assertEqual(route["spentFen"], 19600)
        day = route["days"][0]
        self.assertEqual(day["steps"][0]["origin"], "park")
        self.assertTrue(day["reportedStops"][0]["variableFenEstimated"])
        self.assertEqual(day["walkMeters"], 400)
        self.adopt(data)
        self.c.agent.execute("finishDay", dict(self.c.scope, tripRevision=3, operationId="finish",
            date=day["date"], anchor="hotel", arrival="2026-12-27T13:00+08:00", visited=[], spentFen=14100))
        self.assertEqual(self.c.agent.current()["trip"]["progress"][0]["visited"], ["park"])
        self.assertEqual(self.restart()["proposal"]["route"]["spentFen"], 19600)

    def test_actual_totals_and_undo_boundary(self):
        self.c.agent.execute("leaveStop", dict(self.event, variableFen=1100, walkMeters=300))
        data = self.restart()
        self.assertEqual(data["proposal"]["route"]["spentFen"], 19200)
        self.assertEqual(data["proposal"]["route"]["days"][0]["walkMeters"], 500)
        self.adopt(data)
        a = self.c.agent
        a.execute("undoTrip", dict(self.c.scope, tripRevision=3, operationId="u", target="adopt-again"))
        self.assertEqual(a.current()["trip"]["dayProgress"][0]["variableFen"], 1100)
        with self.assertRaisesRegex(ValueError, "UNDO_CONFLICT"):
            a.execute("undoTrip", dict(self.c.scope, tripRevision=4, operationId="u2", target="u"))

    def test_wrong_stop_time_and_replay(self):
        a = self.c.agent
        for fields in (dict(stopId="museum"), dict(departure="2026-12-27T08:00+08:00"), dict(variableFen=-1)):
            with self.assertRaises(ValueError):
                a.execute("leaveStop", dict(self.event, **fields))
        a.execute("leaveStop", self.event)
        with self.assertRaisesRegex(ValueError, "OPERATION_ID_REUSED"):
            a.execute("leaveStop", dict(self.event, variableFen=60))
        with self.assertRaisesRegex(ValueError, "REPLAN"):
            a.execute("leaveStop", dict(self.event, operationId="again", tripRevision=2))

    def test_cancelled_alternative_and_no_route(self):
        self.c.agent.execute("leaveStop", self.event)
        self.data["legs"][-1]["cancelled"] = True
        data = self.restart()
        self.assertFalse(data["canAdopt"])
        route = data["proposal"]["route"]
        self.assertIn("cancelled", route["rejected"])
        self.assertEqual(route["conflictHints"][0]["excess"], 5)
        self.assertEqual(self.c.agent.current()["revision"], 2)

    def test_departure_after_deadline_keeps_fact(self):
        self.c.agent.execute("leaveStop", dict(self.event, departure="2026-12-27T18:30+08:00"))
        self.assertFalse(self.restart()["canAdopt"])
        self.assertIn("18:30", summary(self.c.agent.current()))

    def test_fixed_charges_and_daily_caps(self):
        self.c.agent.execute("leaveStop", dict(self.event, walkMeters=450))
        self.data["days"][0]["maxWalk"] = 600
        self.assertFalse(self.restart()["canAdopt"])
