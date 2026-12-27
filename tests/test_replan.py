import unittest

from routes.providers import FixtureProvider
from routes.replan import RouteSession
from test_providers import sample


class Replan(unittest.TestCase):
    def setUp(self):
        self.data = sample()
        self.plan = self.data["plan"]
        self.c = self.plan["stops"][1]
        self.c["queue"] = 40

    def session(self):
        return RouteSession(self.plan, FixtureProvider(self.data))

    def test_preview_adopt_retry_undo(self):
        session = self.session()
        proposal = session.preview()
        self.assertEqual(proposal["candidate"]["affected"], ["C", "station"])
        self.assertEqual(session.preview()["before"]["order"], ["B", "C", "station"])
        result = session.adopt("a", proposal)
        self.assertEqual(result["order"], ["B", "station"])
        self.assertEqual(result["buffered"], "2026-12-19T16:45:00+08:00")
        self.assertEqual(result["slack"], 45)
        self.assertEqual(session.adopt("a", proposal), result)
        with self.assertRaisesRegex(ValueError, "OPERATION_ID_REUSED"):
            session.undo("a", 1, "a")
        session.observe_queue("q", 1, "C", 50)
        restored = session.undo("u", 2, "a")
        self.assertEqual(restored["slack"], -40)
        self.assertEqual(restored["baseRevision"], 3)
        self.assertEqual(session.adopt("a", proposal), result)
        self.assertEqual(session.preview()["before"], restored)

    def test_protected(self):
        self.plan["completed"] = ["A"]
        self.plan["stops"].append({"stopId":"A"})
        for flags in [dict(locked=True), dict(locked=False, appointment="2026-12-19T16:30+08:00")]:
            self.c.update(flags)
            p = self.session().preview()
            self.assertIsNone(p["candidate"])
            self.assertEqual(p["blocked"], [{"stopId":"C", "reason":"protected"}])

    def test_gap(self):
        self.data["legs"].pop()
        p = self.session().preview()
        self.assertIsNone(p["candidate"])
        self.assertEqual(p["blocked"][0]["unknowns"][0]["reason"], "missing_leg")

    def test_stale_and_tampered(self):
        session = self.session()
        proposal = session.preview()
        proposal["candidate"]["after"]["order"].reverse()
        with self.assertRaisesRegex(ValueError, "INVALID_PROPOSAL"):
            session.adopt("a", proposal)
        proposal = session.preview()
        session.observe_queue("q", 0, "C", 41)
        with self.assertRaisesRegex(ValueError, "REVISION_CONFLICT"):
            session.adopt("a", proposal)
        with self.assertRaisesRegex(ValueError, "UNDO_CONFLICT"):
            session.undo("u", 1, "a")
        self.assertEqual(session.preview()["before"]["baseRevision"], 1)
