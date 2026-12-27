import json
import unittest
from pathlib import Path

from routes.recommend import compare, recommend


class Recommendation(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "test-fixtures/route-memory.json"
        self.data = json.loads(path.read_text(encoding="utf-8"))
        self.ctx = self.data["context"]
        self.items = self.data["candidates"]
        self.h = self.data["hypotheses"][0]
        self.b = self.data["bindings"][0]

    def pick(self):
        return recommend(self.ctx, self.items, [self.h], [self.b])["suggestion"]

    def test_controlled_replay(self):
        result = compare(self.data)
        self.assertEqual([result[k]["candidateId"] for k in
                          ("before", "corrected", "undo", "otherCompanions")],
                         ["books", "light", "books", "books"])
        self.assertFalse(result["before"]["preferences"])
        self.assertEqual(result["corrected"]["preferences"][0]["label"], "窗边自然光")
        self.assertNotIn(self.h["statement"], json.dumps(result, ensure_ascii=False))

    def test_scopes_and_invalidation(self):
        original = self.h
        for changes in (dict(owner="other"), dict(confirmed=1), dict(status="candidate"),
                        dict(scope="once"), dict(useScope="food"), dict(tripId="other"),
                        dict(validUntil=self.ctx["at"]), dict(evidenceIds=[]), dict(revision=3)):
            with self.subTest(changes=changes):
                self.h = dict(original, **changes)
                self.assertEqual(self.pick()["candidateId"], "books")
        self.h = original
        self.b["owner"] = "other"
        self.assertFalse(self.pick()["preferences"])

    def test_priorities(self):
        self.ctx["wishIds"] = ["w"]
        self.items[0]["intentIds"] = ["w"]
        self.assertEqual(self.pick()["candidateId"], "books")
        self.items[0]["features"] = ["bookstore"]
        self.assertEqual(self.pick()["candidateId"], "light")
        self.items[1]["constraints"] = "unknown"
        self.assertEqual(self.pick()["candidateId"], "books")

    def test_missing_info(self):
        self.items[0]["constraints"] = "fail"
        self.items[1].update(sourceIds=[], detour=None)
        result = self.pick()
        self.assertEqual(result["unknowns"], ["source", "detour"])
        self.assertFalse(result["preferences"])
        self.items[1]["constraints"] = "fail"
        self.assertIsNone(self.pick())

    def test_stable_tie(self):
        self.h["status"] = "denied"
        self.items[0]["detour"] = 9
        first = self.pick()
        self.items.reverse()
        self.assertEqual(self.pick(), first)

    def test_duplicate(self):
        self.items.append(self.items[0])
        with self.assertRaises(ValueError):
            self.pick()

    def test_handoff_to_replan(self):
        from routes.providers import FixtureProvider
        from routes.replan import propose
        from test_providers import sample

        self.ctx["requiredIntentIds"] = ["portrait"]
        self.assertIsNone(self.pick())
        self.items[0]["intentIds"] = ["portrait"]
        choice = self.pick()
        self.assertEqual(choice["candidateId"], "books")
        data = sample()
        plan = data["plan"]
        plan["requiredIntentIds"] = self.ctx["requiredIntentIds"]
        plan["stops"][1].update(intentIds=choice["intentIds"], queue=40)
        decision = propose(plan, FixtureProvider(data))
        self.assertEqual(decision["blocked"][0]["reason"], "required_intent")
