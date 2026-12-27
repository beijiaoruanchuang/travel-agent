import json
import unittest
from copy import deepcopy
from pathlib import Path

from routes.placement import place
from routes.providers import FixtureProvider


class Placement(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "test-fixtures/route-placement.json"
        self.d = json.loads(path.read_text(encoding="utf-8"))
        self.plan = self.d["plan"]
        self.light = self.plan["stops"][-1]

    def preview(self, replace=None):
        d = self.d
        return place(self.plan, FixtureProvider(d), d["context"], d["candidates"],
                     d["hypotheses"], d["bindings"], replace=replace)

    def test_replay(self):
        self.d["candidates"][0]["detour"] = 999
        original = deepcopy(self.d)
        result = self.preview()
        self.assertEqual(original, self.d)
        self.assertEqual([(t["travelDelta"], t["slack"]) for t in result["trials"]],
                         [(4, 21), (9, 16)])
        self.assertEqual(result["candidate"]["stopId"], "stop-light")
        self.d["hypotheses"] = []
        self.assertEqual(self.preview()["candidate"]["suggestion"]["detour"], 4)

    def test_windows_and_budget(self):
        self.light["closesAt"] = "2026-12-19T16:38+08:00"
        result = self.preview()
        self.assertEqual(result["trials"][1]["conflicts"][0]["reason"], "closing")
        self.assertEqual(result["candidate"]["stopId"], "stop-books")
        self.plan["budgetFen"] = 0
        self.plan["stops"][-2]["feeFen"] = 1
        self.assertIsNone(self.preview()["candidate"])

    def test_unknown_baseline_and_leg(self):
        self.d["legs"].pop()
        self.assertEqual(self.preview()["candidate"]["stopId"], "stop-books")
        self.d["legs"].pop(2)
        self.assertIsNone(self.preview()["candidate"])

    def test_replace(self):
        self.plan["order"].insert(1, "C")
        self.d["hypotheses"] = []
        result = self.preview("C")
        self.assertEqual(result["candidate"]["travelDelta"], -1)
        self.assertEqual(result["candidate"]["after"]["order"], ["B", "stop-books", "station"])
        self.plan["requiredIntentIds"] = ["photo"]
        self.assertIsNone(self.preview("C")["candidate"])
        self.light["intentIds"] = self.d["candidates"][1]["intentIds"] = ["photo"]
        self.assertEqual(self.preview("C")["candidate"]["stopId"], "stop-light")

    def test_protected(self):
        self.plan["order"].insert(1, "C")
        self.plan["stops"][1]["appointment"] = "2026-12-19T16:20+08:00"
        for k in ["C", "B", "station"]:
            with self.assertRaisesRegex(ValueError, "PROTECTED_STOP"):
                self.preview(k)

    def test_multiple_gaps(self):
        self.plan["order"].insert(1, "C")
        self.plan["stops"][1].update(stay=1, appointment="2026-12-19T16:20+08:00")
        for a, b in [("C", "stop-light"), ("stop-light", "C")]:
            self.d["legs"].append({"from": a, "to": b, "mode": "walk",
                                   "minutes": 3, "meters": 180, "feeFen": 0})
        result = self.preview()
        self.assertEqual(result["candidate"]["index"], 2)
        self.assertEqual(result["trials"][2]["conflicts"][0]["reason"], "appointment")

    def test_external_block(self):
        self.d["candidates"][1]["constraints"] = "fail"
        self.d["candidates"][0]["sourceIds"] = []
        self.assertIsNone(self.preview()["candidate"])

    def test_adopt_and_undo(self):
        from routes.replan import RouteSession
        inputs = {k: self.d[k] for k in ("context", "candidates", "hypotheses", "bindings")}
        for target in (None, "C"):
            if target:
                self.plan["order"].insert(1, target)
            session = RouteSession(self.plan, FixtureProvider(self.d), placement_inputs=inputs)
            p = session.preview_edit(target)
            receipt = session.adopt("a", p)
            self.assertEqual(receipt["order"], ["B", "stop-light", "station"])
            self.assertEqual(session.adopt("a", p), receipt)
            session.observe_queue("q", 1, "C", 40)
            self.assertEqual(session.undo("u", 2, "a")["order"], self.plan["order"])
            with self.assertRaisesRegex(ValueError, "REVISION_CONFLICT"):
                session.adopt("b", p)

    def test_live_preview_only(self):
        from routes.replan import RouteSession
        inputs = {k: self.d[k] for k in ("context", "candidates", "hypotheses", "bindings")}
        provider = FixtureProvider(self.d)
        provider.source = "dynamic-test"
        session = RouteSession(self.plan, provider, placement_inputs=inputs)
        with self.assertRaisesRegex(ValueError, "PREVIEW_ONLY"):
            session.adopt("a", session.preview_edit())
