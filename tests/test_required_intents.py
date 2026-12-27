import unittest

from routes.providers import FixtureProvider
from routes.replan import RouteSession
from test_providers import sample


class RequiredIntents(unittest.TestCase):
    def setUp(self):
        self.data = sample()
        self.plan = self.data["plan"]
        self.plan["requiredIntentIds"] = ["portrait"]
        self.c = self.plan["stops"][1]
        self.c.update(queue=40, intentIds=["portrait"], openingKnown=True, feeFen=0)

    def session(self):
        return RouteSession(self.plan, FixtureProvider(self.data))

    def test_only_photo_stop(self):
        session = self.session()
        proposal = session.preview()
        self.assertIsNone(proposal["candidate"])
        self.assertEqual(proposal["blocked"], [
            {"stopId": "C", "reason": "required_intent", "intentIds": ["portrait"]}])
        with self.assertRaisesRegex(ValueError, "INVALID_PROPOSAL"):
            session.adopt("accept", proposal)
        self.assertEqual(session.preview(), proposal)

    def test_no_assumption_about_completed_or_unmapped(self):
        self.plan["completed"] = ["A"]
        self.plan["stops"].append({"stopId": "A", "intentIds": ["portrait"]})
        self.c["intentIds"] = []
        self.assertIsNone(self.session().preview()["candidate"])

    def test_multiple_stops_and_undo(self):
        self.plan["order"].insert(2, "D")
        other = dict(self.c, stopId="D", place="fixture D", queue=0, stay=30, intentIds=[])
        self.plan["stops"].append(other)
        self.data["legs"].extend(
            {"from": a, "to": b, "minutes": 5, "meters": 300, "feeFen": 0, "mode": "walk"}
            for a, b in [("B", "D"), ("C", "D"), ("D", "station")])
        self.c["queue"] = 5
        # Skipping C saves more time, but D cannot cover the portrait.
        session = self.session()
        self.assertEqual(session.preview()["candidate"]["skip"], "D")
        other["intentIds"] = ["portrait"]
        session = self.session()
        proposal = session.preview()
        self.assertEqual(proposal["candidate"]["skip"], "C")
        self.assertEqual(session.adopt("accept", proposal)["order"], ["B", "D", "station"])
        self.assertEqual(session.undo("undo", 1, "accept")["order"], self.plan["order"])

    def test_reject_string_ids(self):
        self.plan["requiredIntentIds"] = "portrait"
        with self.assertRaises(ValueError):
            self.session().preview()
