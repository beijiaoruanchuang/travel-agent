import unittest
from unittest.mock import Mock

from routes.memory_demo import CONTEXT, MEMORY, Modes, binding, plan, replay
from routes.personalized import transport, walk
from routes.providers import FixtureProvider


class Personalization(unittest.TestCase):
    def setUp(self):
        self.plan = dict(plan(), mode="mixed", order=["start", "end"])
        self.binding = binding("less_walk")

    def pick(self, h=MEMORY, context=CONTEXT, **kwargs):
        return transport(self.plan, Modes(), context, [h], [self.binding], **kwargs)

    def test_fixed_replay(self):
        results = replay()["results"]
        self.assertEqual(results["less_walk"]["delta"],
                         dict(extraMinutes=5, metersSaved=600, transfersSaved=-1, extraFen=100))
        self.assertEqual(results["few_transfers"]["delta"]["transfersSaved"], 1)
        self.assertEqual(results["default"], results["revoked"])
        self.assertEqual(results["before"], results["undo"])
        self.assertIn("light", results["confirmed"]["order"])
        self.assertIn("books", results["before"]["order"])

    def test_scopes_and_revision(self):
        for change in (dict(owner="other"), dict(scope="once"), dict(confirmed=1),
                       dict(revision=3), dict(status="denied"), dict(evidenceIds=[]),
                       dict(companionScope="family"), dict(tripId="other"), dict(useScope="other"),
                       dict(validUntil="2026-12-25T13:59+08:00")):
            with self.subTest(change=change):
                self.assertEqual(self.pick(dict(MEMORY, **change))["decision"]["source"], "default")

    def test_expiry_after_decision_before_departure(self):
        result = self.pick(dict(MEMORY, validUntil="2026-12-25T13:59+08:00"),
                           dict(CONTEXT, at="2026-12-25T13:00+08:00"))
        self.assertEqual(result["decision"]["source"], "default")

    def test_explicit_and_hard_constraints(self):
        self.assertEqual(self.pick(prefer="fast")["decision"]["source"], "explicit")
        self.assertEqual(self.pick(max_transfers=0)["suggestion"]["walkMeters"], 600)
        self.assertIsNone(self.pick(max_walk=250)["suggestion"])
        self.plan["budgetFen"] = 300
        self.assertEqual(self.pick()["suggestion"]["fareFen"], 200)

    def test_private_text_is_not_in_decision_or_query(self):
        provider = Mock(wraps=Modes(), source="fixture")
        result = transport(self.plan, provider, CONTEXT, [dict(MEMORY, statement="secret")],
                           [dict(self.binding, label="secret")])
        self.assertNotIn("secret", str(result))
        self.assertNotIn("secret", str(provider.choices.call_args))
        self.assertEqual(len(provider.choices.call_args.args), 3)

    def test_mismatched_owner_prevents_request(self):
        provider = Mock()
        with self.assertRaises(ValueError):
            transport(self.plan, provider, dict(CONTEXT, owner="other"), [MEMORY], [self.binding])
        provider.choices.assert_not_called()

    def test_conflicting_features(self):
        result = transport(self.plan, Modes(), CONTEXT, [MEMORY],
                           [self.binding, binding("few_transfers")])
        self.assertEqual(result["decision"]["source"], "conflict_default")
        self.assertIsNone(result["decision"]["basis"])

    def test_sourced_features_and_intent(self):
        data = plan()
        rows = [{"from": a, "to": b, "mode": "walk", "minutes": 5, "meters": 300, "feeFen": 0}
                for a in data["order"] for b in data["order"] if a != b]
        provider = FixtureProvider(dict(source="fixture", queriedAt=data["departure"], legs=rows))

        def pick():
            return walk(data, provider, CONTEXT, [MEMORY], [binding("window_light")])["suggestion"]

        data["stops"][2]["sourceIds"] = []
        self.assertEqual(pick()["basis"], [])
        data["stops"][2]["sourceIds"] = ["fixture"]
        data["stops"][1]["intentIds"] = ["must"]
        data["requiredIntentIds"] = ["must"]
        self.assertEqual(pick()["skipped"], ["light"])
